# iSyncLocal

**Fast local iPhone photo & video backup to Windows over USB.**

Plug in your iPhone → iSyncLocal indexes your phone **and** your backup folder → copies **only what’s new**. No cloud. No slow Wi‑Fi photo apps. No wiping your existing archive.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows-0078D6.svg)](https://github.com/pashza/isynclocal/releases)
[![Release](https://img.shields.io/github/v/release/pashza/isynclocal?include_prereleases)](https://github.com/pashza/isynclocal/releases)

```text
2026_07_03_19_36_IMG_0706.HEIC
2026_07_03_19_36_IMG_0705.MOV
2026_07_03_19_36_IMG_0706.AAE
```

## Who it’s for

You want a simple habit: plug the phone in every few days and get a **folder of originals** on disk — HEIC, MOV, Live Photos — named by capture time. You don’t want PhotoSync crawling Wi‑Fi forever, and you don’t want Window Explorer MTP hanging on a huge library.

## Quick start (Windows)

1. Download **`iSyncLocal.exe`** from [Releases](https://github.com/pashza/isynclocal/releases)
2. Double-click → **USB setup** once (accept UAC; then you can close iTunes)
3. Choose a destination folder → **Save**
4. Unlock the iPhone, tap **Trust This Computer** if asked
5. Click **Sync now** (or **Start watching** for auto-sync on plug-in)

That’s it. Next time, only the **diff** is copied.

## Why not …?

| Approach | Pain | iSyncLocal |
|----------|------|------------|
| PhotoSync / Wi‑Fi apps | Slow, flaky, always “checking” | USB (optional Apple Wi‑Fi later) |
| File Explorer MTP | Drops, 0-byte files, huge libraries hang | Apple AFC via Mobile Device Support |
| iTunes / Photos library | Opaque DB, hard to relocate files | Plain folder of files you own |
| Full re-copy tools | Waste time re-transferring everything | Indexes both sides; skips matches |

## Features

- **Diff backup** — indexes phone DCIM + destination; skips same name + size
- **Never deletes** your existing backup folder contents
- **Resume** — USB unplugged mid-run? Plug back in and continue
- **Progress** — GUI + CLI progress while indexing and copying
- **Watch mode** — sync automatically when the phone is connected
- **Standalone USB** — no iTunes window needed after one-time driver/service setup
- **Original quality** — keeps HEIC / MOV / AAE (no forced JPEG conversion)
- **Optional `--wifi`** — Apple’s own network usbmux (after enabling Wi‑Fi sync once in iTunes/Finder)

## How the diff works

```text
Phone DCIM  ──index──┐
                     ├── name + size compare ──► copy only missing / bad files
Backup folder ───────┘
```

| Situation | Result |
|-----------|--------|
| Already on disk, same size | Skip |
| Missing | Copy |
| Empty / wrong size | Re-copy |
| New empty folder | Full export |
| Cable yanked | Resume later; finished files stay skipped |

## What gets copied

Photos and videos from the iPhone **camera roll (`/DCIM`)**: HEIC, JPG, PNG, MOV, MP4, DNG, Live Photo pairs, and `.AAE` edit sidecars when present.

**Not included:** PhotoSync-style baked `_edited` renders (USB can’t run Photos APIs). iCloud-optimized photos that aren’t downloaded to the phone won’t appear over USB either.

## Install from source

```powershell
git clone https://github.com/pashza/isynclocal.git
cd isynclocal
python -m pip install -e .
iphonephotosync setup
iphonephotosync gui
```

### CLI

```powershell
iphonephotosync sync --dest "D:\Photos\iPhone"
iphonephotosync watch --dest "D:\Photos\iPhone"
iphonephotosync sync --wifi          # optional Apple Wi-Fi transport
iphonephotosync doctor               # USB / driver health check
```

Config: `%USERPROFILE%\.iphonephotosync\config.toml`

### Build the EXE yourself

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-exe.ps1
# → dist\iSyncLocal.exe
```

## Troubleshooting

| Problem | Fix |
|---------|-----|
| App can’t see the iPhone | Unlock phone, Trust PC, run **USB setup**, try another cable/port |
| Only works while iTunes is open | Run **USB setup** once (installs Apple Mobile Device Service) |
| Trust dialog every time | Trust once; if stuck: iPhone → Reset Location & Privacy, then Trust again |
| Missing recent photos | Open them on the phone so iCloud downloads originals onto the device |
| Transfer interrupted | Sync again — completed files are skipped automatically |

```powershell
iphonephotosync doctor
```

## Development

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

## License

MIT — free to use, fork, and share. See [LICENSE](LICENSE).

---

**Keywords:** iPhone photo transfer Windows, USB photo backup, HEIC backup, camera roll export, PhotoSync alternative, iTunes photo import alternative, local iPhone sync
