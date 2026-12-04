"""Integrated Apple prerequisite download; Apple binaries are never redistributed."""
from __future__ import annotations
import base64
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from iphonephotosync.brand import APPLE_DOWNLOAD
from iphonephotosync.config import config_dir

def _apple_url(url: str) -> bool:
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").lower()
    return parsed.scheme == "https" and not parsed.username and not parsed.password and parsed.port in (None, 443) and (
        host == "apple.com" or host.endswith(".apple.com") or host.endswith(".cdn-apple.com"))

class AppleRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _apple_url(newurl):
            raise ValueError("Apple installer redirected outside Apple's HTTPS download hosts.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def _powershell(script: str, *, timeout: float | None = 60) -> subprocess.CompletedProcess:
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    environment = os.environ.copy()
    environment.pop("PSModulePath", None)
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                          capture_output=True, text=True, timeout=timeout, env=environment,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)

def _quote(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"

def verify_apple_signature(path: Path) -> None:
    result = _powershell(
        "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; "
        "Import-Module (Join-Path $PSHOME 'Modules\\Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1') -ErrorAction Stop; "
        "$s = Get-AuthenticodeSignature -LiteralPath " + _quote(path) + "; "
        "@{valid=($s.Status -eq 'Valid'); publisher=$s.SignerCertificate.Subject} | ConvertTo-Json -Compress")
    if result.returncode:
        raise ValueError("Windows could not verify the Apple installer signature.")
    signature = json.loads(result.stdout.lstrip("\ufeff"))
    import re
    if signature.get("valid") is not True or not re.search(r"(?:^|,\s*)O=Apple Inc\.(?:,|$)", signature.get("publisher") or ""):
        raise ValueError("Installer does not have a valid Apple Inc. Authenticode signature.")

def _download_apple_installer_once(on_progress: Callable[[str], None] | None = None) -> Path:
    log = on_progress or (lambda message: None)
    folder = config_dir() / "prerequisites"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "Apple-iTunes64Setup.exe"
    temp = target.with_suffix(".part")
    opener = urllib.request.build_opener(AppleRedirects())
    total = 0
    last_report = 0.0
    try:
        log("Downloading Apple's USB support installer directly from Apple…")
        with opener.open(urllib.request.Request(APPLE_DOWNLOAD, headers={"User-Agent": "RatioSync/1.0"}), timeout=45) as response, temp.open("wb") as output:
            if not _apple_url(response.geturl()):
                raise ValueError("Unexpected Apple installer download location.")
            expected = int(response.headers.get("Content-Length", 0))
            reader = getattr(response, "read1", response.read)
            while chunk := reader(256 * 1024):
                total += len(chunk)
                if total > 512 * 1024 * 1024:
                    raise ValueError("Apple installer exceeded the download limit.")
                output.write(chunk)
                if time.monotonic() - last_report >= 0.5:
                    suffix = f" / {expected / 1048576:.0f} MB" if expected else " MB"
                    log(f"Apple installer: {total / 1048576:.0f}{suffix}")
                    last_report = time.monotonic()
        if total < 1024 * 1024 or (expected and expected != total):
            raise ValueError("Apple installer download is incomplete.")
        log("Checking Apple's digital signature…")
        verify_apple_signature(temp)
        temp.replace(target)
        return target
    finally:
        temp.unlink(missing_ok=True)

def download_apple_installer(on_progress: Callable[[str], None] | None = None) -> Path:
    log = on_progress or (lambda message: None)
    for attempt in range(3):
        try:
            return _download_apple_installer_once(log)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            if attempt == 2:
                raise
            log(f"Apple download interrupted. Retrying ({attempt + 2}/3)…")
            time.sleep(attempt + 1)
    raise RuntimeError("Apple download could not finish.")


def install_from_apple(on_progress: Callable[[str], None] | None = None) -> tuple[bool, str]:
    if os.name != "nt":
        return False, "Apple USB setup is available on Windows only."
    log = on_progress or (lambda message: None)
    try:
        installer = download_apple_installer(log)
        log("Apple's installer is opening. Review Apple's terms, complete installation and approve Windows UAC if asked.")
        # The official interactive installer owns licensing and administrator approval.
        result = _powershell("$ErrorActionPreference = 'Stop'; $p = Start-Process -FilePath " + _quote(installer) +
                             " -Verb RunAs -Wait -PassThru; exit $p.ExitCode", timeout=None)
        if result.returncode == 3010:
            return False, "Apple support was installed. Restart Windows to finish USB setup."
        if result.returncode:
            return False, f"Apple setup did not finish (exit {result.returncode}). It may have been cancelled."
        from iphonephotosync.windows_usbmux import classic_amds_service_installed, classic_amds_service_running
        for _ in range(15):
            if classic_amds_service_installed() and classic_amds_service_running():
                return True, "Apple USB service is running. Unlock your iPhone and tap Trust This Computer."
            time.sleep(1)
        return False, "Apple setup closed but the USB service is not running. Restart Windows, then run USB setup again."
    except Exception as exc:
        return False, f"Apple USB setup: {exc}"
