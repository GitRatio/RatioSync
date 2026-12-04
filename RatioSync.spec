from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules
ROOT = Path(SPECPATH)
PKG = ROOT / 'src/iphonephotosync'
datas = collect_data_files('pymobiledevice3') + collect_data_files('xonsh')
datas += [(str(PKG / 'install-amds.ps1'),'iphonephotosync'), (str(ROOT / 'THIRD-PARTY-NOTICES.txt'),'.')]
datas += [(str(ROOT / 'licenses'),'licenses'), (str(ROOT/'assets/RatioSync-logo-48.png'),'assets')]
a = Analysis([str(PKG/'__main__.py')], pathex=[str(ROOT/'src')], binaries=[], datas=datas,
    hiddenimports=collect_submodules('xonsh'),
    excludes=['pymobiledevice3.cli','pymobiledevice3.__main__','av','pytest','IPython','jedi','fastapi','uvicorn'])
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],name='RatioSync',console=False,upx=False,
    icon=str(ROOT/'assets/RatioSync.ico'),version=str(ROOT/'assets/version-info.txt'))
