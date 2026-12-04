"""AFC connection helpers for reading the iPhone media partition."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import cast

from pymobiledevice3 import usbmux
from pymobiledevice3.exceptions import (
    ConnectionFailedToUsbmuxdError,
    DeviceNotFoundError,
    NoDeviceConnectedError,
)
from pymobiledevice3.lockdown import create_using_usbmux
from pymobiledevice3.pair_records import (
    create_pairing_records_cache_folder,
    get_itunes_pairing_record,
    get_local_pairing_record,
)
from pymobiledevice3.services.afc import MAXIMUM_READ_SIZE, AfcService

DCIM_PATH = PurePosixPath("/DCIM")

# Camera-roll media + AAE adjustment sidecars.
INCLUDE_EXTENSIONS = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".heic",
        ".heif",
        ".dng",
        ".tif",
        ".tiff",
        ".mov",
        ".mp4",
        ".m4v",
        ".aae",
    }
)

# Transient Windows USB / usbmux drops during long scans.
_TRANSIENT_WIN_ERRNOS = {64, 121, 232, 10054, 10053}


class MultipleDevicesError(Exception):
    def __init__(self, udids: list[str]):
        super().__init__(f"Multiple devices connected: {', '.join(udids)}")
        self.udids = udids


@dataclass(frozen=True)
class RemoteFile:
    path: PurePosixPath
    size: int
    mtime: datetime


class AfcClient:
    """Thin async wrapper around pymobiledevice3 AFC for DCIM import."""

    def __init__(self, afc: AfcService, device_name: str | None = None, udid: str | None = None):
        self._afc = afc
        self.device_name = device_name
        self.udid = udid

    async def list_dcim_files(
        self,
        on_progress: Callable[[int], None] | None = None,
        stat_concurrency: int = 4,
    ) -> list[RemoteFile]:
        """List media files under /DCIM with size and mtime."""
        candidates: list[PurePosixPath] = []
        async for entry in self._afc.dirlist(str(DCIM_PATH)):
            path = PurePosixPath(entry)
            if path.suffix.lower() in INCLUDE_EXTENSIONS:
                candidates.append(path)

        results = await _stat_all(self._afc, candidates, stat_concurrency, on_progress)
        files: list[RemoteFile] = []
        for path, stat in zip(candidates, results, strict=True):
            if stat is None:
                continue
            files.append(RemoteFile(path=path, size=stat[0], mtime=stat[1]))
        return files

    async def download(self, remote: PurePosixPath, local: Path) -> None:
        """Stream a remote file to a local path."""
        handle = await self._afc.fopen(str(remote), "r")
        try:
            local.parent.mkdir(parents=True, exist_ok=True)
            with local.open("wb") as fh:
                while True:
                    chunk = await self._afc.fread(handle, MAXIMUM_READ_SIZE)
                    if not chunk:
                        break
                    fh.write(chunk)
        finally:
            await self._afc.fclose(handle)

    async def close(self) -> None:
        try:
            await self._afc.__aexit__(None, None, None)
        finally:
            await self._afc.lockdown.close()


async def list_connected_udids(*, allow_wifi: bool = False) -> list[str]:
    try:
        devices = await usbmux.list_devices()
    except ConnectionFailedToUsbmuxdError:
        return []
    usb_serials = {d.serial for d in devices if getattr(d, "connection_type", "") == "USB"}
    if usb_serials:
        return sorted(usb_serials)
    if allow_wifi:
        return sorted({device.serial for device in devices})
    return []


def is_transient_usb_error(exc: BaseException) -> bool:
    """True for Windows USB drops like WinError 64 during AFC."""
    if isinstance(exc, OSError) and getattr(exc, "winerror", None) in _TRANSIENT_WIN_ERRNOS:
        return True
    if isinstance(exc, OSError) and getattr(exc, "errno", None) in _TRANSIENT_WIN_ERRNOS:
        return True
    text = str(exc).lower()
    return (
        "network name is no longer available" in text
        or "connection reset" in text
        or "broken pipe" in text
    )


async def connect(
    udid: str | None = None,
    retries: int = 3,
    *,
    allow_wifi: bool = False,
) -> AfcClient:
    """Connect to a single iPhone and open AFC (USB by default)."""
    from iphonephotosync.windows_usbmux import (
        classic_amds_service_installed,
        ensure_usbmux_running,
        ensure_usbmux_running_with_itunes_fallback,
    )

    # Prefer standalone classic AMDS. Only fall back to opening iTunes if
    # classic support is not installed yet.
    if classic_amds_service_installed():
        ok, mux_message = await asyncio.to_thread(ensure_usbmux_running)
    else:
        ok, mux_message = await asyncio.to_thread(ensure_usbmux_running_with_itunes_fallback)
    if not ok:
        raise ConnectionError(mux_message)

    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            return await _connect_once(udid, allow_wifi=allow_wifi)
        except MultipleDevicesError:
            raise
        except (
            ConnectionFailedToUsbmuxdError,
            NoDeviceConnectedError,
            DeviceNotFoundError,
        ) as exc:
            last_error = exc
            await asyncio.to_thread(ensure_usbmux_running)
            await asyncio.sleep(min(2**attempt + 1, 8))
        except Exception as exc:
            if is_transient_usb_error(exc) and attempt + 1 < retries:
                last_error = exc
                await asyncio.to_thread(ensure_usbmux_running)
                await asyncio.sleep(1.5)
                continue
            raise ConnectionError(f"Failed to connect to the device: {exc}") from exc

    hint = (
        f"{last_error!r}\n\n"
        "Phone is unlocked and Trusted, but Apple usbmux could not list it.\n"
        "Run `iphonephotosync setup` for standalone USB (no iTunes), unlock the phone, "
        "and replug the cable.\n"
        f"usbmux: {mux_message}"
    )
    raise ConnectionError(hint) from last_error


async def _connect_once(udid: str | None, *, allow_wifi: bool = False) -> AfcClient:
    if udid is None:
        serials = await list_connected_udids(allow_wifi=allow_wifi)
        if not serials:
            raise NoDeviceConnectedError(
                "No iPhone seen over Apple usbmux. "
                "Unlock the phone, tap Trust, and use USB "
                "(or enable Wi-Fi sync and pass --wifi)."
            )
        if len(serials) > 1:
            raise MultipleDevicesError(udids=serials)
        udid = serials[0]

    pair_folder = create_pairing_records_cache_folder()
    # Prefer OUR saved pair record first. iTunes' ProgramData record is tried by
    # pymobiledevice3 before local by default; if it is stale, every reconnect
    # re-pairs and the iPhone asks to Trust again.
    local_record = get_local_pairing_record(udid, pair_folder)
    itunes_record = get_itunes_pairing_record(udid)
    preferred = local_record or itunes_record

    lockdown = await _create_lockdown(
        udid, preferred, pair_folder, allow_wifi=allow_wifi
    )

    try:
        raw_name = lockdown.all_values.get("DeviceName")
        device_name = raw_name if isinstance(raw_name, str) else lockdown.display_name
        afc = AfcService(lockdown)
        await afc.__aenter__()
        return AfcClient(afc, device_name=device_name, udid=udid)
    except BaseException:
        await lockdown.close()
        raise


async def _create_lockdown(
    udid: str,
    preferred: dict | None,
    pair_folder: Path,
    *,
    allow_wifi: bool = False,
):
    """Create lockdown, preferring USB; optionally allow Network (Wi-Fi sync)."""

    async def attempt(pair_record: dict | None, connection_type: str | None):
        return await create_using_usbmux(
            serial=udid,
            autopair=True,
            connection_type=connection_type,
            pair_timeout=120,
            pair_record=pair_record,
            pairing_records_cache_folder=pair_folder,
        )

    connection_types: list[str | None] = ["USB", None] if allow_wifi else ["USB"]
    errors: list[Exception] = []
    for connection_type in connection_types:
        try:
            return await attempt(preferred, connection_type)
        except DeviceNotFoundError as exc:
            errors.append(exc)
            continue
        except Exception as first_exc:
            errors.append(first_exc)
            local_record = get_local_pairing_record(udid, pair_folder)
            itunes_record = get_itunes_pairing_record(udid)
            fallback = None
            if preferred is local_record and itunes_record is not None:
                fallback = itunes_record
            elif preferred is itunes_record and local_record is not None:
                fallback = local_record

            if fallback is not None:
                try:
                    return await attempt(fallback, connection_type)
                except Exception as exc:
                    errors.append(exc)

            try:
                return await attempt(None, connection_type)
            except Exception as exc:
                errors.append(exc)

    raise errors[-1] if errors else DeviceNotFoundError(udid)


async def _stat_all(
    afc: AfcService,
    paths: list[PurePosixPath],
    concurrency: int,
    on_progress: Callable[[int], None] | None,
) -> list[tuple[int, datetime] | None]:
    concurrency = max(1, min(int(concurrency), 8))
    semaphore = asyncio.Semaphore(concurrency)
    completed = 0
    lock = asyncio.Lock()

    async def one(path: PurePosixPath) -> tuple[int, datetime] | None:
        nonlocal completed
        async with semaphore:
            try:
                raw = cast(dict, await afc.stat(str(path)))
            except Exception:
                async with lock:
                    completed += 1
                    n = completed
                if on_progress is not None:
                    on_progress(n)
                return None
            if raw.get("st_ifmt") == "S_IFDIR":
                async with lock:
                    completed += 1
                    n = completed
                if on_progress is not None:
                    on_progress(n)
                return None
            size = int(raw["st_size"])
            mtime = raw["st_mtime"]
            if not isinstance(mtime, datetime):
                mtime = datetime.fromtimestamp(float(mtime))
            async with lock:
                completed += 1
                n = completed
            if on_progress is not None:
                on_progress(n)
            return size, mtime

    results: list[tuple[int, datetime] | None] = [None] * len(paths)
    iterator = iter(enumerate(paths))
    async def worker() -> None:
        for index, path in iterator:
            results[index] = await one(path)
    await asyncio.gather(*(worker() for _ in range(max(1, min(concurrency, len(paths))))))
    return results
