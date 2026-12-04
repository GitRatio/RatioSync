"""Official-release update checks and verified, side-by-side portable downloads."""
from __future__ import annotations
import hashlib
import json
import re
import urllib.request
import zipfile
from pathlib import Path
from iphonephotosync import __version__

def validate_repository(repository: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", repository):
        raise ValueError("Set a RatioSync update repository as owner/repository in Settings.")
    if repository.lower() == "pashza/isynclocal":
        raise ValueError("RatioSync cannot install iSyncLocal releases. Configure your own RatioSync repository.")
    return repository

def release_prefix(repository: str) -> str:
    return f"https://github.com/{validate_repository(repository)}/releases/download/"


def version_tuple(value: str) -> tuple[int, int, int]:
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', value)
    if not match:
        raise ValueError(f'Unsupported release version: {value}')
    return tuple(map(int, match.groups()))

def latest_update(repository: str = "") -> dict | None:
    repository = validate_repository(repository)
    api = f"https://api.github.com/repos/{repository}/releases/latest"
    request = urllib.request.Request(api, headers={'User-Agent': 'RatioSync-update', 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(request, timeout=15) as response:
        release = json.load(response)
    if release.get('prerelease') or release.get('draft'):
        return None
    tag = release['tag_name']
    if version_tuple(tag) <= version_tuple(__version__):
        return None
    for asset in release.get('assets', []):
        if asset['name'] == f'RatioSync-{tag.removeprefix("v")}-windows-x64.zip':
            url = asset['browser_download_url']
            if not url.startswith(release_prefix(repository)):
                raise ValueError('Unexpected update download location')
            return {'tag': tag, 'url': url, 'digest': asset.get('digest'), 'size': asset['size'], 'repository': repository}
    raise ValueError('Latest release has no Windows x64 package')

def download_update(release: dict, folder: Path) -> Path:
    digest = release.get('digest') or ''
    if not re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest):
        raise ValueError('Release has no SHA-256 digest; automatic installation is unavailable.')
    version_tuple(release['tag'])
    if not release['url'].startswith(release_prefix(release.get('repository', ''))):
        raise ValueError('Unexpected update download location')
    folder = folder / release['tag']
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / 'update.zip.part'
    checksum = hashlib.sha256()
    size = 0
    try:
        request = urllib.request.Request(release['url'], headers={'User-Agent': 'RatioSync-update'})
        with urllib.request.urlopen(request, timeout=60) as response, archive.open('wb') as output:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > release['size'] or size > 512 * 1024 * 1024:
                    raise ValueError('Update exceeds expected size')
                checksum.update(chunk)
                output.write(chunk)
        if size != release['size'] or checksum.hexdigest() != digest.split(':')[1].lower():
            raise ValueError('Update checksum or size mismatch')
        target = folder / 'RatioSync.exe'
        with zipfile.ZipFile(archive) as package:
            entry = package.getinfo('RatioSync.exe')
            if entry.file_size > 512 * 1024 * 1024:
                raise ValueError('Unpacked update is too large')
            # Extract exactly one known filename; never trust archive paths.
            with package.open(entry) as source, target.with_suffix('.tmp').open('wb') as output:
                import shutil
                shutil.copyfileobj(source, output)
        target.with_suffix('.tmp').replace(target)
        return target
    finally:
        archive.unlink(missing_ok=True)

def install_update_on_exit(target: Path) -> None:
    """Replace the portable executable after this process exits, retaining a backup."""
    import base64
    import os
    import subprocess
    import sys
    if os.name != 'nt' or not getattr(sys, 'frozen', False):
        raise RuntimeError('Automatic replacement is available in the packaged Windows app only.')
    current = Path(sys.executable).resolve()
    target = target.resolve()
    def quote(path: Path) -> str:
        return "'" + str(path).replace("'", "''") + "'"
    script = f'''
$ErrorActionPreference = 'Stop'
$source = {quote(target)}
$destination = {quote(current)}
$backup = $destination + '.previous'
try {{
    Wait-Process -Id {os.getpid()} -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    Copy-Item -LiteralPath $destination -Destination $backup -Force
    Copy-Item -LiteralPath $source -Destination $destination -Force
    Start-Process -FilePath $destination
}} catch {{
    if (Test-Path -LiteralPath $backup) {{ Copy-Item -LiteralPath $backup -Destination $destination -Force }}
    $_ | Out-String | Set-Content -LiteralPath ($source + '.install-error.txt')
}}
'''
    encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
    subprocess.Popen(['powershell.exe', '-NoProfile', '-NonInteractive', '-EncodedCommand', encoded],
                     creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS,
                     close_fds=True)
