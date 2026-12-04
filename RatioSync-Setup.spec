from pathlib import Path
ROOT = Path(SPECPATH)
a = Analysis([str(ROOT/'scripts/setup-entry.py')], pathex=[str(ROOT/'src')], binaries=[],
    datas=[(str(ROOT/'build/installer-payload'),'payload'), (str(ROOT/'assets/RatioSync-logo-48.png'),'assets')], hiddenimports=[],
    excludes=['pymobiledevice3','pytest','IPython','PIL','rich'])
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],name='RatioSync-Setup',console=False,upx=False,
    icon=str(ROOT/'assets/RatioSync.ico'),version=str(ROOT/'assets/version-info.txt'))
