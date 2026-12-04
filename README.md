# RatioSync

<p align="center"><img src="assets/RatioSync-logo-256.png" width="150" alt="RatioSync violet R and mint sync loop logo"></p>

**Your iPhone. Your originals. Your drive.**

RatioSync is an independent Windows app for exporting original iPhone camera-roll
photos and videos to a folder you control. Includes a themed desktop dashboard,
automatic USB connection detection, local iPhone details and a guided Apple USB
setup assistant. No account or photo upload is required.

## Install

Download `RatioSync-Setup.exe` from [Releases](https://github.com/GitRatio/RatioSync/releases).
The installer copies RatioSync to your Windows user profile and creates a Start
menu shortcut. You can also extract the portable Windows ZIP and run `RatioSync.exe`.

1. Leave **Set up Apple USB support** selected if Apple support is missing.
2. Complete Apple's installer and approve administrator access if requested.
3. Connect your iPhone with a data-capable USB cable. Unlock it and tap **Trust**.
4. Open **My iPhone** to read device details. Choose a destination in **Backup**.
5. Click **Back up now**, or **Auto-sync on connect**.

Apple's proprietary binaries are not bundled. Setup downloads Apple's signed
Windows iTunes installer directly from Apple, verifies its digital signature, and
opens Apple's own installation flow. This installs iTunes as well as USB support;
it is not a driver-only download. Apple terms apply separately. Existing Apple
support is reused; a signed cached MSI can be repaired offline.

## What's included

- **Midnight / Daylight** themes, logo, backup totals and a bounded activity log.
- Original HEIC, JPG, MOV, MP4, Live Photo pairs and AAE sidecars.
- Filename-and-size comparison, size-verified writes and reconnect/resume.
- Bounded indexing and copy workers for large libraries; selectable 1–4 workers.
- Stable distinct names for duplicate camera filenames from different DCIM folders.
- Read-only local device details: model, product identifier, iOS/build, serial,
  model number, hardware model, storage and battery when reported by the phone.
- Serial/UDID masked by default. JSON export omits them unless explicitly revealed.
- Cancel backup, automatic sync on connection and atomic settings/resume-state files.
- Local Windows read-aloud for About, keyboard shortcuts and standard ttk controls.
- RatioSync-specific update channel, SHA-256-verified downloads, restart installation
  and a retained previous executable. It never installs old iSyncLocal releases.

## Limits and privacy

This exports the camera roll, not messages, apps, passwords or an iPhone system
backup. iCloud-only originals must be downloaded to the phone first. No image
conversion or rendered-edits export is performed. A filename/size match is not a
cryptographic integrity check. Completed archive files are not deleted by sync.
A wrong-size file at an expected destination can be replaced after download.

Phone identifiers and media are read locally. Network access is used only for
explicit Apple setup, enabled GitHub update checks/downloads and links you open.
Read-aloud uses installed Windows voices. No IBM credentials are bundled.
Some device properties are unavailable on certain iOS versions; those display
**Not reported**. Unknown models display their raw identifier rather than a guess.

Configuration: `%USERPROFILE%\.ratiosync\config.toml`. The previous
`.iphonephotosync` destination preference is read when no RatioSync config exists;
the old config is not overwritten. Existing backups can be reused.

## Develop and build (Windows, Python 3.13)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build-lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\python.exe -m pytest -q
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build-exe.ps1
```

The build also runs an offline self-test of the modules inside the packaged EXE.
Build outputs are in `dist/` and `release/`. The source ZIP includes the exact
application source, build recipe, license notices and GPL/LGPL dependency sources.
The build helper fetches those archives from PyPI and checks their published hashes.
Public Windows binaries are not code-signed in this first release.

## License, name and credits

RatioSync's combined distribution is **GPL-3.0-or-later**. See [LICENSE](LICENSE)
and [COPYING](COPYING). Original iSyncLocal code remains MIT, with its notice in
[LICENSE-iSyncLocal](LICENSE-iSyncLocal). Dependencies retain their own licenses.
The app contains no Apple software binaries and is not affiliated with Apple.

Please preserve the **RatioSync** name and credit when sharing it. Existing
copyright/license notices must remain under the applicable licenses; keeping the
app name on all forks is a request rather than a GPL restriction. See
[BRANDING.md](BRANDING.md).

Based on [iSyncLocal](https://github.com/pashza/isynclocal), base commit `882e672`.
RatioSync adds its own branding, interface, USB setup, device information,
performance fixes, installer, privacy controls and update channel.
