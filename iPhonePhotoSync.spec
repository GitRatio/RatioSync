# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for iPhone Photo Sync (Windows GUI EXE)."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH)
PKG = ROOT / "src" / "iphonephotosync"

block_cipher = None

p_datas, p_binaries, p_hidden = collect_all("pymobiledevice3")
hidden = list(collect_submodules("pymobiledevice3")) + list(p_hidden)
hidden += [
    "iphonephotosync",
    "iphonephotosync.gui",
    "iphonephotosync.cli",
    "iphonephotosync.sync",
    "iphonephotosync.afc_client",
    "iphonephotosync.windows_usbmux",
    "iphonephotosync.watch",
    "iphonephotosync.config",
    "iphonephotosync.naming",
    "construct",
    "asn1",
    "bpylist2",
    "pyasn1",
    "pyasn1_modules",
    "cryptography",
    "rich",
]

extra_datas = [
    (str(PKG / "install-amds.ps1"), "iphonephotosync"),
]

a = Analysis(
    [str(PKG / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=p_binaries,
    datas=p_datas + extra_datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="iSyncLocal",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
