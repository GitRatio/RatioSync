"""Windows helpers to ensure Apple's usbmux daemon (port 27015) is running."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path


USBMUX_HOST = ("127.0.0.1", 27015)

CLASSIC_SERVICE_NAME = "Apple Mobile Device Service"


def usbmux_reachable(timeout: float = 0.5) -> bool:
    """Return True if something is listening on the Apple usbmux TCP port."""
    try:
        with socket.create_connection(USBMUX_HOST, timeout=timeout):
            return True
    except OSError:
        return False


def classic_amds_service_installed() -> bool:
    """True when classic Apple Mobile Device Support binaries are on disk."""
    return any(p.is_file() for p in _classic_amds_paths())


def classic_amds_service_running() -> bool:
    if os.name != "nt":
        return False
    try:
        completed = subprocess.run(
            ["sc.exe", "query", CLASSIC_SERVICE_NAME],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return False
    return "RUNNING" in (completed.stdout or "")


def find_amds_msi() -> Path | None:
    """Locate AppleMobileDeviceSupport64.msi (often cached by Store iTunes)."""
    cache = Path(r"C:\ProgramData\Apple\Installer Cache")
    if cache.is_dir():
        matches = sorted(cache.rglob("AppleMobileDeviceSupport64.msi"), key=lambda p: p.stat().st_mtime, reverse=True)
        if matches:
            return matches[0]
    return None


def install_script_path() -> Path:
    """Path to install-amds.ps1 (repo, package data, or PyInstaller bundle)."""
    candidates: list[Path] = []

    # PyInstaller one-file / one-dir extract dir
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "iphonephotosync" / "install-amds.ps1")
        candidates.append(Path(meipass) / "install-amds.ps1")

    here = Path(__file__).resolve().parent
    candidates.append(here / "install-amds.ps1")
    # Editable checkout: repo/scripts/install-amds.ps1
    candidates.append(here.parents[1] / "scripts" / "install-amds.ps1")
    candidates.append(Path.cwd() / "scripts" / "install-amds.ps1")

    for path in candidates:
        if path.is_file():
            return path
    return candidates[0]


def install_classic_amds(*, interactive: bool = True, download_if_missing: bool = True, on_progress=None, force_download: bool = False) -> tuple[bool, str]:
    """Install classic Apple Mobile Device Support (elevated MSI).

    This provides a Windows service so USB works without opening iTunes.
    """
    if os.name != "nt":
        return False, "Classic AMDS install is Windows-only."

    if force_download or (download_if_missing and not classic_amds_service_installed() and find_amds_msi() is None):
        from iphonephotosync.usb_setup import install_from_apple
        return install_from_apple(on_progress)

    if classic_amds_service_installed() and classic_amds_service_running():
        return True, f"{CLASSIC_SERVICE_NAME} already installed and running"

    msi = find_amds_msi()
    script = install_script_path()

    if script.is_file():
        # Do not inherit PowerShell 7's module paths into Windows PowerShell 5.1.
        environment = os.environ.copy()
        environment.pop("PSModulePath", None)
        # Elevated PowerShell installer (UAC prompt).
        try:
            completed = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    (
                        "$ErrorActionPreference = 'Stop'; "
                        "$p = Start-Process -FilePath powershell -Verb RunAs -Wait -PassThru "
                        f"-ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"{str(script).replace(chr(39), chr(39)*2)}\"'; exit $p.ExitCode"
                    ),
                ],
                capture_output=True,
                text=True,
                check=False,
                env=environment,
            )
        except OSError as exc:
            return False, f"Failed to launch elevated installer: {exc}"

        if completed.returncode == 3010:
            return False, "Apple USB support installed; restart Windows to finish setup."
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "UAC cancelled or installer failed").strip()
            return False, f"USB setup failed ({completed.returncode}): {detail}"

        # Give the service a moment to come up.
        for _ in range(20):
            if usbmux_reachable() and classic_amds_service_installed():
                _start_classic_service()
                if usbmux_reachable():
                    return True, f"Installed/started {CLASSIC_SERVICE_NAME}"
            time.sleep(1)

        if classic_amds_service_installed():
            _start_classic_service()
            if usbmux_reachable():
                return True, f"Installed {CLASSIC_SERVICE_NAME}"
            return (
                False,
                f"Installed {CLASSIC_SERVICE_NAME}, but port 27015 is not open yet. "
                "Replug the iPhone or reboot once.",
            )

        detail = (completed.stderr or completed.stdout or "").strip()
        return False, f"AMDS install did not complete. {detail or f'See {script}'}"

    if msi is None:
        return (
            False,
            "AppleMobileDeviceSupport64.msi not found.\n"
            "Use RatioSync USB setup to download Apple support, then re-run:\n"
            "  iphonephotosync setup",
        )

    # Never run a cached installer without the signature-checking script.
    return False, "USB repair script is missing. Reinstall RatioSync before repairing Apple support."


def ensure_usbmux_running(wait_seconds: float = 15.0) -> tuple[bool, str]:
    """Make sure Apple usbmux is up — prefer classic Windows service (no iTunes)."""
    if os.name != "nt":
        if usbmux_reachable():
            return True, "usbmux reachable"
        return (
            False,
            "Cannot reach usbmuxd. On Linux install and start usbmuxd "
            "(e.g. `sudo systemctl start usbmuxd`).",
        )

    if usbmux_reachable() and classic_amds_service_installed():
        return True, f"{CLASSIC_SERVICE_NAME} providing usbmux (no iTunes needed)"

    if usbmux_reachable():
        return (
            True,
            "Apple usbmux already running on port 27015 "
            "(install classic AMDS with `iphonephotosync setup` to avoid needing iTunes)",
        )

    attempts: list[str] = []

    # 1) Classic service only — standalone path.
    if classic_amds_service_installed():
        try:
            _start_classic_service()
            attempts.append(f"started {CLASSIC_SERVICE_NAME}")
        except Exception as exc:
            attempts.append(f"{CLASSIC_SERVICE_NAME} failed: {exc}")
        else:
            deadline = time.time() + wait_seconds
            while time.time() < deadline:
                if usbmux_reachable():
                    return True, f"Started {CLASSIC_SERVICE_NAME} (standalone, no iTunes)"
                time.sleep(0.4)

        for candidate in _classic_amds_paths():
            try:
                subprocess.Popen(
                    [str(candidate)],
                    cwd=str(candidate.parent),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                attempts.append(f"launched {candidate.name}")
            except Exception as exc:
                attempts.append(f"{candidate.name} failed: {exc}")
                continue
            deadline = time.time() + wait_seconds
            while time.time() < deadline:
                if usbmux_reachable():
                    return True, f"Started {candidate.name} (standalone, no iTunes)"
                time.sleep(0.4)

        return (
            False,
            f"{CLASSIC_SERVICE_NAME} is installed but usbmux is not reachable.\n"
            "Try: Admin PowerShell → `Restart-Service 'Apple Mobile Device Service'`\n"
            "or reboot once after install.\n"
            f"Details: {'; '.join(attempts)}",
        )

    # 2) Not installed — tell user to run setup (do not silently depend on iTunes).
    msi = find_amds_msi()
    msi_line = f"\nMSI available at: {msi}" if msi else (
        "\nMSI not cached yet — RatioSync USB setup can download Apple support, "
        "or download Apple Mobile Device Support, then re-run setup."
    )
    return (
        False,
        "Standalone USB requires classic Apple Mobile Device Support "
        "(a Windows service — no iTunes window).\n\n"
        "Run once (accept the UAC prompt):\n"
        "  iphonephotosync setup\n"
        f"{msi_line}\n\n"
        "Until then, Store iTunes can temporarily provide usbmux while it is open, "
        "but that is not the intended mode.",
    )


def ensure_usbmux_running_with_itunes_fallback(wait_seconds: float = 15.0) -> tuple[bool, str]:
    """Like ensure_usbmux_running, but may start Store iTunes as a last resort."""
    ok, message = ensure_usbmux_running(wait_seconds=wait_seconds)
    if ok or classic_amds_service_installed():
        return ok, message

    # Last-resort fallback for first-run before setup.
    attempts: list[str] = []
    for label, starter in _itunes_starters():
        try:
            starter()
            attempts.append(f"started {label}")
        except Exception as exc:
            attempts.append(f"{label} failed: {exc}")
            continue
        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            if usbmux_reachable():
                return (
                    True,
                    f"Temporary usbmux via {label}. Run `iphonephotosync setup` "
                    "for standalone (no iTunes).",
                )
            time.sleep(0.4)

    return ok, message + f"\nFallback attempts: {'; '.join(attempts)}"


def _itunes_starters() -> list[tuple[str, Callable[[], object]]]:
    starters: list[tuple[str, Callable[[], object]]] = []
    for app_id, label in (
        ("AppleInc.iTunes_nzyj5cx40ttqa!iTunes", "Microsoft Store iTunes"),
        ("AppleInc.AppleDevices_*!App", "Apple Devices"),
    ):
        if "*" in app_id:
            resolved = _resolve_appx_app_id(app_id)
            if not resolved:
                continue
            app_id = resolved
            label = "Apple Devices"
        starters.append((label, lambda aid=app_id: _start_appx(aid)))
    return starters


def _start_classic_service() -> None:
    subprocess.run(
        ["sc.exe", "start", CLASSIC_SERVICE_NAME],
        capture_output=True,
        check=False,
    )


def _start_appx(app_user_model_id: str) -> None:
    subprocess.Popen(
        ["explorer.exe", f"shell:AppsFolder\\{app_user_model_id}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _resolve_appx_app_id(pattern: str) -> str | None:
    try:
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-StartApps | Where-Object { $_.AppID -like '*AppleDevices*' "
                "-or $_.Name -eq 'Apple Devices' } | Select-Object -First 1 -ExpandProperty AppID",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except Exception:
        return None
    value = (completed.stdout or "").strip()
    return value or None


def _classic_amds_paths() -> list[Path]:
    roots = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        / "Common Files"
        / "Apple"
        / "Mobile Device Support",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Common Files"
        / "Apple"
        / "Mobile Device Support",
    ]
    names = ("AppleMobileDeviceService.exe", "AppleMobileDeviceProcess.exe")
    found: list[Path] = []
    for root in roots:
        for name in names:
            path = root / name
            if path.is_file():
                found.append(path)
    return found
