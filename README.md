# iSyncLocal

Local camera-roll backups from your iPhone to a folder on your PC.

Plug in every few days → index both sides → copy **only what is new**. No cloud, no PhotoSync Wi‑Fi dance, no wiping your existing archive.

```text
2026_07_03_19_36_IMG_0706.HEIC
2026_07_03_19_36_IMG_0705.MOV
2026_07_03_19_36_IMG_0706.AAE
```

## Why

Most “easy” options are either slow (Wi‑Fi photo apps), opaque (iTunes/Photos libraries), or fragile (Explorer MTP copy). iSyncLocal does one job well:

1. Talk to the phone over Apple’s USB stack (AFC)
2. List what is already in your destination folder
3. Copy the **diff** (missing or wrong-size files only)
4. Resume if the cable gets yanked mid-run

Existing files in the destination are **never deleted**.

## Features

- **Diff sync** — indexes phone DCIM + destination; skips name+size matches
- **Progress** — CLI progress bar and GUI progress bar
- **Resume** — reconnects after USB drops; state in `destination/.iphonephotosync/state.json`
- **Standalone USB** — classic Apple Mobile Device Service (no iTunes window required after one-time setup)
- **Watch mode** — auto-sync when you plug in
- **Optional Wi‑Fi** — Apple’s network usbmux transport (`--wifi`), if Wi‑Fi sync was enabled once via iTunes/Finder
- **Originals kept** — HEIC / MOV / AAE as on device (no forced JPEG conversion)

## Requirements (Windows)

| Need | Notes |
|------|--------|
| USB cable + Trust | Unlock phone, tap **Trust This Computer** once |
| Apple Mobile Device Support | One-time via **USB setup** in the app (UAC). Then iTunes can stay closed. |
| On-device photos | iCloud *Optimize iPhone Storage* originals that are not downloaded will not appear over USB |
| Python 3.11+ | Only if running from source — **not needed** for the EXE |

## Download (Windows EXE)

Grab the latest `iSyncLocal.exe` from [Releases](https://github.com/pashza/isynclocal/releases).

1. Double-click `iSyncLocal.exe`
2. **USB setup** once (accept UAC)
3. Pick a destination folder → **Save**
4. Plug in iPhone → **Sync now** (or **Start watching**)

Rebuild from source:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-exe.ps1
```

## Install from source (developers)

```powershell
git clone https://github.com/pashza/isynclocal.git
cd isynclocal
python -m pip install -e .
iphonephotosync setup
iphonephotosync doctor
```

## Usage

### GUI

```powershell
iphonephotosync gui
# or double-click iSyncLocal.exe
```

Pick a destination → **Sync now**, or **Start watching** for plug-and-sync.

### CLI

```powershell
# First sync (saves destination in config)
iphonephotosync sync --dest "D:\Photos\iPhone"

# Later: only the diff
iphonephotosync sync

# Auto when cable is plugged in
iphonephotosync watch --dest "D:\Photos\iPhone"

# Optional: allow Apple Wi-Fi sync transport
iphonephotosync sync --wifi
```

Config: `%USERPROFILE%\.iphonephotosync\config.toml`

## How the diff works

```text
Phone DCIM  ──index──┐
                     ├── compare name + size ──► copy only missing / corrupt
Destination folder ──┘
```

| Situation | Behavior |
|-----------|----------|
| File already in dest with same size | **Skip** |
| Missing from dest | **Copy** |
| Present but size 0 / wrong | **Re-copy** (replace bad file) |
| New empty destination | **Full export** |
| USB unplugged mid-run | Reconnect & **resume**; finished files stay skipped |

Resume metadata lives at:

```text
<destination>/.iphonephotosync/state.json
```

The destination folder itself is also the source of truth: anything already complete (correct size) is never re-copied.

## Wi‑Fi sync (optional)

Apple can expose the same usbmux channel over Wi‑Fi after you enable **Sync with this iPhone over Wi‑Fi** once in iTunes / Finder (USB pairing required the first time).

```powershell
iphonephotosync sync --wifi
```

Notes:

- Prefer USB for large / first backups (faster, more reliable)
- Phone and PC must be on the same network; phone unlocked helps
- This is **not** PhotoSync’s proprietary Wi‑Fi protocol — it is Apple’s own network usbmux

## What is copied

| Included | Notes |
|----------|--------|
| Photos / videos in `/DCIM` | HEIC, JPG, PNG, MOV, MP4, DNG, … |
| Live Photos | Still + `.MOV` (two files) |
| `.AAE` | Edit sidecars when present |
| Quality | Originals — no HEIC→JPEG / HEVC→H264 |

**Not included:** PhotoSync-style baked `_edited` renders (those need on-device Photos APIs). USB exposes DCIM originals (+ AAE).

## Troubleshooting

```powershell
iphonephotosync doctor
```

| Symptom | Fix |
|---------|-----|
| Needs iTunes open | Run **USB setup** / `iphonephotosync setup` once, then close iTunes |
| Trust every time | Accept Trust once; pair record under `%USERPROFILE%\.pymobiledevice3`. If stuck: iPhone → Reset Location & Privacy, Trust again |
| USB drop mid-copy | Replug and sync again — finished files are skipped |
| Missing recent shots | Open them on the phone so iCloud downloads originals |

## Development

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

## License

MIT — see [LICENSE](LICENSE).
