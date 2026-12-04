"""Incremental DCIM sync: index both sides, copy only the diff, resume on drops."""

from __future__ import annotations

import asyncio
import hashlib
from collections import Counter
import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from iphonephotosync.afc_client import AfcClient, RemoteFile, connect, is_transient_usb_error
from iphonephotosync.naming import dest_name_for_path


ProgressCallback = Callable[[str], None]
# (phase, current, total, message) — phase is "scan" | "copy" | "done" | "info"
StructuredProgress = Callable[[str, int, int, str], None]

STATE_DIR_NAME = ".iphonephotosync"
STATE_FILE_NAME = "state.json"


@dataclass
class SyncResult:
    device_name: str | None = None
    device_udid: str | None = None
    scanned: int = 0
    skipped: int = 0
    copied: int = 0
    failed: int = 0
    errors: list[str] = field(default_factory=list)


def scan_destination(destination: Path) -> dict[str, int]:
    """Index destination files as ``{filename: size}``.

    Never deletes existing complete files. Ignores ``.partial`` temps and dotfiles.
    """
    mapping: dict[str, int] = {}
    if not destination.is_dir():
        return mapping
    with os.scandir(destination) as entries:
        for entry in entries:
            if entry.name.endswith((".partial", ".part")) or entry.name.startswith("."):
                continue
            try:
                if entry.is_file():
                    mapping[entry.name] = entry.stat().st_size
            except OSError:
                continue
    return mapping


def plan_transfers(
    remote_files: list[RemoteFile],
    dest_sizes: dict[str, int],
) -> tuple[list[tuple[RemoteFile, str]], int]:
    """Return ``(to_copy, skipped_count)`` using expected dest name + size match."""
    to_copy: list[tuple[RemoteFile, str]] = []
    reserved: set[str] = set()
    skipped = 0

    counts = Counter(dest_name_for_path(remote.path, remote.mtime).casefold() for remote in remote_files)
    # Reserve names from the phone's stable path order, including skipped files.
    # Two DCIM folders can contain the same original basename and capture minute.
    for remote in sorted(remote_files, key=lambda item: str(item.path)):
        expected = dest_name_for_path(remote.path, remote.mtime)
        if counts[expected.casefold()] > 1:
            stem, extension = _split_name(expected)
            suffix = hashlib.blake2s(str(remote.path).encode(), digest_size=4).hexdigest()
            expected = f"{stem}_{suffix}{extension}"
        dest_name = _unique_name(expected, {}, reserved)
        reserved.add(dest_name)
        if dest_sizes.get(dest_name) == remote.size:
            skipped += 1
        else:
            to_copy.append((remote, dest_name))

    return to_copy, skipped


def state_path(destination: Path) -> Path:
    return destination / STATE_DIR_NAME / STATE_FILE_NAME


def save_sync_state(
    destination: Path,
    *,
    device_udid: str | None,
    device_name: str | None,
    pending: list[tuple[RemoteFile, str]],
    copied: int,
    skipped: int,
    failed: int,
    total: int,
) -> None:
    folder = destination / STATE_DIR_NAME
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "device_udid": device_udid,
        "device_name": device_name,
        "copied": copied,
        "skipped": skipped,
        "failed": failed,
        "total_to_copy": total,
        "pending_count": len(pending),
        "pending": [
            {
                "remote_path": str(remote.path),
                "dest_name": dest_name,
                "size": remote.size,
                "mtime_iso": remote.mtime.isoformat(),
            }
            for remote, dest_name in pending
        ],
    }
    temp_state = state_path(destination).with_suffix(".tmp")
    temp_state.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(temp_state, state_path(destination))


def clear_sync_state(destination: Path) -> None:
    path = state_path(destination)
    path.unlink(missing_ok=True)


def _unique_name(expected: str, dest_sizes: dict[str, int], reserved: set[str]) -> str:
    if expected not in dest_sizes and expected not in reserved:
        return expected
    stem, ext = _split_name(expected)
    n = 1
    while True:
        candidate = f"{stem}_{n}{ext}"
        if candidate not in dest_sizes and candidate not in reserved:
            return candidate
        n += 1


def _split_name(name: str) -> tuple[str, str]:
    if "." in name:
        stem, ext = name.rsplit(".", 1)
        return stem, f".{ext}"
    return name, ""


def _emit(
    on_progress: ProgressCallback | None,
    on_structured: StructuredProgress | None,
    phase: str,
    current: int,
    total: int,
    message: str,
) -> None:
    if on_structured is not None:
        on_structured(phase, current, total, message)
    elif on_progress is not None:
        if total > 0 and phase in {"scan", "copy"}:
            pct = int(100 * current / max(total, 1))
            on_progress(f"[{phase} {current}/{total} {pct}%] {message}")
        else:
            on_progress(message)


def _filter_still_needed(
    items: list[tuple[RemoteFile, str]],
    destination: Path,
) -> list[tuple[RemoteFile, str]]:
    still: list[tuple[RemoteFile, str]] = []
    for remote, dest_name in items:
        try:
            if (destination / dest_name).stat().st_size == remote.size:
                continue
        except OSError:
            pass
        still.append((remote, dest_name))
    return still


async def sync_to(
    destination: Path,
    *,
    udid: str | None = None,
    concurrency: int = 2,
    allow_wifi: bool = False,
    on_progress: ProgressCallback | None = None,
    on_structured: StructuredProgress | None = None,
) -> SyncResult:
    """Index phone + destination, copy only missing/wrong-size files.

    - Never wipes or deletes existing destination media.
    - Skips files that already exist with the matching size.
    - Writes resume state to ``destination/.iphonephotosync/state.json``.
    - On USB disconnect, reconnects and continues remaining files.
    """
    from iphonephotosync.windows_usbmux import ensure_usbmux_running

    destination = destination.expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)

    result = SyncResult()
    client: AfcClient | None = None

    def log(message: str, *, phase: str = "info", current: int = 0, total: int = 0) -> None:
        _emit(on_progress, on_structured, phase, current, total, message)

    try:
        remote_files = await _scan_phone(
            udid=udid,
            allow_wifi=allow_wifi,
            result=result,
            log=log,
        )
        udid = result.device_udid or udid
        result.scanned = len(remote_files)
        log(
            f"Found {result.scanned} media files on phone",
            phase="scan",
            current=result.scanned,
            total=result.scanned,
        )

        dest_sizes = scan_destination(destination)
        log(f"Destination index: {len(dest_sizes)} existing files (kept as-is)")

        to_copy, skipped = plan_transfers(remote_files, dest_sizes)
        result.skipped = skipped
        total_copy = len(to_copy)
        log(
            f"Diff only: {total_copy} to copy, {skipped} already present",
            phase="copy",
            current=0,
            total=max(total_copy, 1),
        )

        if not to_copy:
            clear_sync_state(destination)
            log("Nothing to copy — destination is up to date", phase="done")
            return result

        remaining = list(to_copy)
        save_sync_state(
            destination,
            device_udid=udid,
            device_name=result.device_name,
            pending=remaining,
            copied=0,
            skipped=skipped,
            failed=0,
            total=total_copy,
        )

        reconnect_attempts = 0
        while remaining:
            try:
                await asyncio.to_thread(ensure_usbmux_running)
                if client is None:
                    log("Connecting…" if reconnect_attempts == 0 else "Reconnecting to resume…")
                    client = await connect(udid=udid, allow_wifi=allow_wifi)
                    result.device_name = client.device_name
                    log(f"Connected: {client.device_name or client.udid}")

                # Drop anything finished during a previous partial run.
                before = len(remaining)
                remaining = _filter_still_needed(remaining, destination)
                newly_done = before - len(remaining)
                if newly_done:
                    result.copied += newly_done

                if not remaining:
                    break

                before = len(remaining)
                await _copy_batch(
                    client=client,
                    destination=destination,
                    remaining=remaining,
                    concurrency=concurrency,
                    result=result,
                    total_copy=total_copy,
                    log=log,
                )
                after = len(remaining)
                reconnect_attempts = 0
                # Permanent failures are removed from remaining inside _copy_batch.
                # If nothing was removed and work remains, stop (avoid infinite loop).
                if remaining and after >= before:
                    log(
                        f"Stopped with {len(remaining)} unfinished file(s) "
                        f"({result.failed} failed). Fix the error and sync again.",
                        phase="done",
                        current=result.copied,
                        total=total_copy,
                    )
                    save_sync_state(
                        destination,
                        device_udid=udid,
                        device_name=result.device_name,
                        pending=remaining,
                        copied=result.copied,
                        skipped=result.skipped,
                        failed=result.failed,
                        total=total_copy,
                    )
                    return result
            except Exception as exc:
                if not is_transient_usb_error(exc):
                    raise
                reconnect_attempts += 1
                log(
                    f"Connection dropped ({exc}). "
                    f"{len(_filter_still_needed(remaining, destination))} file(s) left — resuming…"
                )
                if client is not None:
                    try:
                        await client.close()
                    except Exception:
                        pass
                    client = None
                remaining = _filter_still_needed(remaining, destination)
                save_sync_state(
                    destination,
                    device_udid=udid,
                    device_name=result.device_name,
                    pending=remaining,
                    copied=result.copied,
                    skipped=result.skipped,
                    failed=result.failed,
                    total=total_copy,
                )
                if reconnect_attempts >= 8:
                    log(
                        f"Stopped after repeated disconnects. "
                        f"{len(remaining)} file(s) left — plug in and sync again to continue.",
                        phase="done",
                        current=result.copied,
                        total=total_copy,
                    )
                    return result
                await asyncio.sleep(min(2 * reconnect_attempts, 10))

        remaining = _filter_still_needed(remaining, destination)
        if remaining:
            save_sync_state(
                destination,
                device_udid=udid,
                device_name=result.device_name,
                pending=remaining,
                copied=result.copied,
                skipped=result.skipped,
                failed=result.failed,
                total=total_copy,
            )
            log(
                f"Finished with {len(remaining)} unfinished file(s). Sync again to resume.",
                phase="done",
                current=result.copied,
                total=total_copy,
            )
        else:
            clear_sync_state(destination)
            log(
                f"Done. copied={result.copied} skipped={result.skipped} failed={result.failed}",
                phase="done",
                current=result.copied,
                total=max(total_copy, 1),
            )
        return result
    finally:
        if client is not None:
            try:
                await client.close()
            except Exception:
                pass


async def _scan_phone(*, udid: str | None, allow_wifi: bool, result: SyncResult, log) -> list[RemoteFile]:
    from iphonephotosync.windows_usbmux import ensure_usbmux_running

    last_error: Exception | None = None
    for attempt in range(5):
        client: AfcClient | None = None
        try:
            await asyncio.to_thread(ensure_usbmux_running)
            log("Connecting…")
            client = await connect(udid=udid, allow_wifi=allow_wifi)
            result.device_name = client.device_name
            result.device_udid = client.udid
            log(f"Connected: {client.device_name or client.udid}")
            log("Indexing phone DCIM (size + date)…", phase="scan", current=0, total=0)

            def on_stat(n: int) -> None:
                if n % 50 == 0 or n == 1:
                    log(f"Indexed {n} files…", phase="scan", current=n, total=0)

            files = await client.list_dcim_files(on_progress=on_stat, stat_concurrency=4)
            await client.close()
            return files
        except asyncio.CancelledError:
            if client is not None:
                await client.close()
            raise
        except Exception as exc:
            last_error = exc
            if client is not None:
                try:
                    await client.close()
                except Exception:
                    pass
            if is_transient_usb_error(exc) and attempt + 1 < 5:
                log(f"USB dropped during index ({exc}). Retrying…")
                await asyncio.sleep(2)
                continue
            raise
    assert last_error is not None
    raise last_error


async def _copy_batch(
    *,
    client: AfcClient,
    destination: Path,
    remaining: list[tuple[RemoteFile, str]],
    concurrency: int,
    result: SyncResult,
    total_copy: int,
    log,
) -> None:
    """Copy current remaining list; mutates ``remaining`` to what's still needed.

    Permanent failures are dropped from ``remaining``. Transient USB errors raise
    after updating ``remaining`` so the caller can reconnect and resume.
    """
    concurrency = max(1, min(int(concurrency), 8))
    semaphore = asyncio.Semaphore(concurrency)
    lock = asyncio.Lock()
    work = list(remaining)
    transient: Exception | None = None
    permanently_failed: set[str] = set()

    async def one(remote: RemoteFile, dest_name: str) -> None:
        nonlocal transient
        async with semaphore:
            if transient is not None:
                return
            target = destination / dest_name
            try:
                if target.is_file() and target.stat().st_size == remote.size:
                    async with lock:
                        result.copied += 1
                    return

                temp = destination / f"{dest_name}.partial"
                async with lock:
                    done = result.copied
                log(
                    f"Copying {remote.path.name} → {dest_name}",
                    phase="copy",
                    current=done,
                    total=total_copy,
                )
                await _download_verified(client, remote, temp)
                os.utime(temp, (remote.mtime.timestamp(), remote.mtime.timestamp()))
                os.replace(temp, target)
                async with lock:
                    result.copied += 1
                    done = result.copied
                log(
                    f"Copied {dest_name}",
                    phase="copy",
                    current=min(done, total_copy),
                    total=total_copy,
                )
            except Exception as exc:
                temp = destination / f"{dest_name}.partial"
                temp.unlink(missing_ok=True)
                if is_transient_usb_error(exc):
                    async with lock:
                        transient = exc
                    return
                async with lock:
                    result.failed += 1
                    result.errors.append(f"{remote.path}: {exc}")
                    permanently_failed.add(dest_name)
                log(f"FAILED {remote.path}: {exc}")

    iterator = iter(work)
    async def worker() -> None:
        for remote, name in iterator:
            if transient is not None:
                return
            await one(remote, name)
    await asyncio.gather(*(worker() for _ in range(max(1, min(concurrency, len(work))))))
    still_needed = _filter_still_needed(work, destination)
    remaining[:] = [
        (remote, dest_name)
        for remote, dest_name in still_needed
        if dest_name not in permanently_failed
    ]
    save_sync_state(
        destination,
        device_udid=client.udid,
        device_name=client.device_name,
        pending=remaining,
        copied=result.copied,
        skipped=result.skipped,
        failed=result.failed,
        total=total_copy,
    )
    if transient is not None:
        raise transient


async def _download_verified(
    client: AfcClient,
    remote: RemoteFile,
    temp: Path,
    retries: int = 2,
) -> None:
    last_error: Exception | None = None
    for _ in range(retries + 1):
        try:
            await client.download(remote.path, temp)
            actual = temp.stat().st_size
            if actual != remote.size:
                temp.unlink(missing_ok=True)
                last_error = OSError(
                    f"incomplete download: got {actual} of {remote.size} bytes"
                )
                continue
            return
        except Exception as exc:
            temp.unlink(missing_ok=True)
            if is_transient_usb_error(exc):
                raise
            last_error = exc
    assert last_error is not None
    raise last_error
