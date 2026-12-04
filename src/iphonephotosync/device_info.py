"""Read-only, local device information. No remote serial-number lookup."""
from __future__ import annotations
import asyncio
from dataclasses import asdict, dataclass
from typing import Any

@dataclass(frozen=True)
class DeviceInfo:
    udid: str
    name: str = "iPhone"
    model: str = "Unknown model"
    product_type: str = "Not reported"
    serial_number: str = "Not reported"
    ios_version: str = "Not reported"
    build_version: str = "Not reported"
    model_number: str = "Not reported"
    hardware_model: str = "Not reported"
    device_class: str = "Not reported"
    capacity_bytes: int | None = None
    available_bytes: int | None = None
    battery_percent: int | None = None
    charging: bool | None = None

    def export(self, include_identifiers: bool = False) -> dict:
        result = asdict(self)
        if not include_identifiers:
            result.pop("udid")
            result.pop("serial_number")
        return result

def _text(value: Any, fallback: str = "Not reported") -> str:
    return str(value) if isinstance(value, (str, int)) and not isinstance(value, bool) and str(value) else fallback

def _integer(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None

def friendly_model(product_type: str) -> str:
    from pymobiledevice3.irecv_devices import IRECV_DEVICES
    return next((device.display_name for device in IRECV_DEVICES if device.product_type == product_type), product_type or "Unknown model")

def from_values(udid: str, values: dict, disk: dict | None = None, battery: dict | None = None) -> DeviceInfo:
    disk, battery = disk or {}, battery or {}
    product = _text(values.get("ProductType"), "")
    percentage = _integer(battery.get("BatteryCurrentCapacity"))
    return DeviceInfo(
        udid=udid, name=_text(values.get("DeviceName"), "iPhone"),
        model=friendly_model(product), product_type=product or "Not reported",
        serial_number=_text(values.get("SerialNumber")), ios_version=_text(values.get("ProductVersion")),
        build_version=_text(values.get("BuildVersion")), model_number=_text(values.get("ModelNumber")),
        hardware_model=_text(values.get("HardwareModel")), device_class=_text(values.get("DeviceClass")),
        capacity_bytes=_integer(disk.get("TotalDiskCapacity")), available_bytes=_integer(disk.get("TotalDataAvailable")),
        battery_percent=percentage if percentage is not None and percentage <= 100 else None,
        charging=battery.get("BatteryIsCharging") if isinstance(battery.get("BatteryIsCharging"), bool) else None,
    )

def masked(value: str) -> str:
    if value in {"Not reported", ""}:
        return "Not reported"
    return "•" * min(max(len(value) - 4, 4), 16) + value[-4:]

def format_bytes(value: int | None) -> str:
    return "Not reported" if value is None else f"{value / (1024 ** 3):.1f} GiB"

async def read_device_info(udid: str, *, pair: bool = True) -> DeviceInfo:
    from pymobiledevice3.lockdown import create_using_usbmux
    from pymobiledevice3.pair_records import create_pairing_records_cache_folder, get_local_pairing_record, get_itunes_pairing_record
    folder = create_pairing_records_cache_folder()
    record = get_local_pairing_record(udid, folder) or get_itunes_pairing_record(udid)
    client = await create_using_usbmux(serial=udid, connection_type="USB", autopair=pair,
                                     pair_timeout=30, pair_record=record, pairing_records_cache_folder=folder)
    try:
        values = dict(await client.get_value())
        async def optional(domain: str) -> dict:
            try:
                value = await asyncio.wait_for(client.get_value(domain=domain), timeout=5)
                return value if isinstance(value, dict) else {}
            except Exception:
                return {}
        disk = await optional("com.apple.disk_usage")
        battery = await optional("com.apple.mobile.battery")
        return from_values(udid, values, disk, battery)
    finally:
        await client.close()
