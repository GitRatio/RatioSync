"""USB attach watcher — sync whenever an iPhone connects."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

from iphonephotosync.afc_client import list_connected_udids
from iphonephotosync.sync import SyncResult, sync_to


ProgressCallback = Callable[[str], None]


async def watch_and_sync(
    destination: Path,
    *,
    poll_seconds: float = 2.0,
    allow_wifi: bool = False,
    on_progress: ProgressCallback | None = None,
    stop_event: asyncio.Event | None = None,
    concurrency: int = 2,
    device_udid: str | None = None,
) -> None:
    """Poll usbmux for device attach and run an incremental sync per device."""
    stop = stop_event or asyncio.Event()
    seen: set[str] = set()

    def log(message: str) -> None:
        if on_progress is not None:
            on_progress(message)

    log(f"Watching for iPhone… destination={destination}")
    while not stop.is_set():
        try:
            udids = set(await list_connected_udids(allow_wifi=allow_wifi))
            if device_udid:
                udids &= {device_udid}
        except Exception as exc:
            log(f"Device list error: {exc}")
            udids = set()

        for udid in sorted(udids - seen):
            if stop.is_set():
                break
            log("iPhone connected — starting sync")
            try:
                result: SyncResult = await sync_to(
                    destination,
                    udid=udid,
                    allow_wifi=allow_wifi,
                    on_progress=on_progress,
                    concurrency=concurrency,
                )
                log(
                    f"Sync finished for {result.device_name or udid}: "
                    f"copied={result.copied} skipped={result.skipped} failed={result.failed}"
                )
            except Exception as exc:
                log(f"Sync failed: {exc}")
            seen.add(udid)

        for udid in sorted(seen - udids):
            log("iPhone disconnected")
            seen.discard(udid)

        try:
            await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
        except TimeoutError:
            continue
