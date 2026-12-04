"""Package auditable RatioSync source, a portable build and installer payload."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import shutil
ROOT=Path(__file__).resolve().parents[1]
RELEASE=ROOT/'release'
RELEASE.mkdir(exist_ok=True)
SOURCE=RELEASE/'RatioSync-source.zip'
DOCS=('README.md','LICENSE','COPYING','LICENSE-iSyncLocal','THIRD-PARTY-NOTICES.txt','BRANDING.md','START-HERE.txt','CHANGELOG.md','CONTRIBUTING.md','SECURITY.md','VALIDATION.md','requirements-build-lock.txt','pyproject.toml','RatioSync.spec','RatioSync-Setup.spec')
with ZipFile(SOURCE,'w',ZIP_DEFLATED) as archive:
    for directory in ('src','scripts','tests','assets','licenses','vendor-sources','.github'):
        for path in (ROOT/directory).rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix not in {'.pyc','.pyo'}:
                archive.write(path,path.relative_to(ROOT))
    for name in DOCS:
        archive.write(ROOT/name,name)
PAYLOAD=ROOT/'build/installer-payload'
PAYLOAD.mkdir(parents=True,exist_ok=True)
shutil.copy2(ROOT/'dist/RatioSync.exe',PAYLOAD/'RatioSync.exe')
for name in DOCS:
    shutil.copy2(ROOT/name,PAYLOAD/name)
shutil.copy2(SOURCE,PAYLOAD/SOURCE.name)
shutil.copytree(ROOT/'licenses',PAYLOAD/'licenses',dirs_exist_ok=True)
PORTABLE=RELEASE/'RatioSync-1.0.0-windows-x64.zip'
with ZipFile(PORTABLE,'w',ZIP_DEFLATED) as archive:
    for path in PAYLOAD.rglob('*'):
        if path.is_file():
            archive.write(path,path.relative_to(PAYLOAD))
print(f'Source ZIP: {SOURCE.name}')
print(f'Portable ZIP: {PORTABLE.name}')
