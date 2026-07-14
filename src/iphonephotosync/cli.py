"""Command-line interface."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from iphonephotosync import __version__
from iphonephotosync.config import load_config, save_config
from iphonephotosync.sync import sync_to
from iphonephotosync.watch import watch_and_sync


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="iphonephotosync",
        description=(
            "Local iPhone camera-roll backup: plug in, index both sides, "
            "copy only the diff."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sync_p = sub.add_parser("sync", help="Sync once (diff only; resumes after disconnect)")
    sync_p.add_argument("--dest", type=Path, help="Destination folder (saved to config)")
    sync_p.add_argument("--udid", help="Device UDID when multiple phones are connected")
    sync_p.add_argument(
        "--wifi",
        action="store_true",
        help="Allow Apple Wi-Fi sync transport (must be enabled once via iTunes/Finder)",
    )

    watch_p = sub.add_parser("watch", help="Watch USB and sync when an iPhone connects")
    watch_p.add_argument("--dest", type=Path, help="Destination folder (saved to config)")
    watch_p.add_argument("--poll", type=float, default=2.0, help="USB poll interval seconds")
    watch_p.add_argument(
        "--wifi",
        action="store_true",
        help="Allow Apple Wi-Fi sync transport",
    )

    sub.add_parser("gui", help="Open the desktop UI")
    sub.add_parser("config", help="Show current config path and values")
    sub.add_parser(
        "setup",
        help="Install classic Apple Mobile Device Support (standalone USB, no iTunes)",
    )
    sub.add_parser("doctor", help="Check USB / usbmux prerequisites")

    args = parser.parse_args(argv)

    if args.command == "config":
        return _cmd_config()
    if args.command == "setup":
        return _cmd_setup()
    if args.command == "doctor":
        return asyncio.run(_cmd_doctor())
    if args.command == "gui":
        from iphonephotosync.gui import run_gui

        run_gui()
        return 0
    if args.command == "sync":
        return asyncio.run(_cmd_sync(args.dest, args.udid, args.wifi))
    if args.command == "watch":
        return asyncio.run(_cmd_watch(args.dest, args.poll, args.wifi))
    parser.error(f"Unknown command: {args.command}")
    return 2


def _cmd_config() -> int:
    from iphonephotosync.config import config_path

    cfg = load_config()
    print(f"config: {config_path()}")
    print(f"destination: {cfg.destination or '(not set)'}")
    print(f"watch: {cfg.watch}")
    return 0


def _cmd_setup() -> int:
    from iphonephotosync.windows_usbmux import (
        classic_amds_service_installed,
        classic_amds_service_running,
        find_amds_msi,
        install_classic_amds,
        usbmux_reachable,
    )

    print("Installing classic Apple Mobile Device Support (Windows service)…")
    print("This lets USB sync work without opening iTunes. Accept the UAC prompt.")
    msi = find_amds_msi()
    print(f"MSI: {msi or '(not found — install Store iTunes once to cache it)'}")
    ok, message = install_classic_amds()
    print(message)
    print(f"classic installed: {classic_amds_service_installed()}")
    print(f"classic running:   {classic_amds_service_running()}")
    print(f"usbmux port 27015: {usbmux_reachable()}")
    if not ok:
        return 1
    print("Done. You can close iTunes; sync should work standalone.")
    return 0


async def _cmd_doctor() -> int:
    from iphonephotosync.afc_client import list_connected_udids
    from iphonephotosync.windows_usbmux import (
        classic_amds_service_installed,
        classic_amds_service_running,
        ensure_usbmux_running,
        usbmux_reachable,
    )

    print(f"usbmux port 27015 open: {usbmux_reachable()}")
    print(f"classic AMDS installed: {classic_amds_service_installed()}")
    print(f"classic AMDS running:   {classic_amds_service_running()}")
    ok, message = await asyncio.to_thread(ensure_usbmux_running)
    print(f"usbmux ensure: {'OK' if ok else 'FAIL'}")
    print(message)
    if not ok:
        if not classic_amds_service_installed():
            print("Run: iphonephotosync setup")
        return 1

    udids: list[str] = []
    for _ in range(8):
        udids = await list_connected_udids()
        if udids:
            break
        await asyncio.sleep(0.75)

    if not udids:
        print("No iPhone listed by usbmux yet. Unlock, Trust, unplug/replug.")
        return 1
    print(f"Connected device UDID(s): {', '.join(udids)}")
    if classic_amds_service_installed():
        print("Standalone mode OK - iTunes does not need to be open.")
    return 0


def _resolve_dest(dest_arg: Path | None) -> Path:
    cfg = load_config()
    if dest_arg is not None:
        cfg.destination = dest_arg.expanduser().resolve()
        save_config(cfg)
        return cfg.destination
    return cfg.ensure_destination().expanduser().resolve()


async def _cmd_sync(dest_arg: Path | None, udid: str | None, wifi: bool) -> int:
    destination = _resolve_dest(dest_arg)
    print(f"Destination: {destination}")
    print("Mode: index both sides, copy diff only (existing files are never deleted)")

    try:
        from rich.progress import (
            BarColumn,
            Progress,
            SpinnerColumn,
            TaskProgressColumn,
            TextColumn,
            TimeElapsedColumn,
        )
    except ImportError:
        try:
            result = await sync_to(
                destination, udid=udid, allow_wifi=wifi, on_progress=print
            )
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        return 1 if result.failed else 0

    scan_task_id = None
    copy_task_id = None
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        transient=False,
    ) as progress:
        def on_structured(phase: str, current: int, total: int, message: str) -> None:
            nonlocal scan_task_id, copy_task_id
            if phase == "scan":
                if scan_task_id is None:
                    scan_task_id = progress.add_task("Indexing phone", total=max(total, 0) or None)
                if total > 0:
                    progress.update(scan_task_id, total=total, completed=current, description=message)
                else:
                    progress.update(scan_task_id, completed=current, description=message)
            elif phase == "copy":
                if copy_task_id is None:
                    copy_task_id = progress.add_task("Copying diff", total=max(total, 1))
                progress.update(
                    copy_task_id,
                    total=max(total, 1),
                    completed=min(current, max(total, 1)),
                    description=message[:60],
                )
            elif phase == "done":
                if copy_task_id is not None:
                    progress.update(copy_task_id, completed=max(total, current))
                progress.console.print(message)
            else:
                progress.console.print(message)

        try:
            result = await sync_to(
                destination,
                udid=udid,
                allow_wifi=wifi,
                on_structured=on_structured,
            )
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    return 1 if result.failed else 0


async def _cmd_watch(dest_arg: Path | None, poll: float, wifi: bool) -> int:
    destination = _resolve_dest(dest_arg)
    cfg = load_config()
    cfg.watch = True
    save_config(cfg)
    print(f"Destination: {destination}")
    print("Press Ctrl+C to stop watching.")
    try:
        await watch_and_sync(
            destination,
            poll_seconds=poll,
            allow_wifi=wifi,
            on_progress=print,
        )
    except KeyboardInterrupt:
        print("Stopped.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
