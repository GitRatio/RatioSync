"""Keep installed dependency notices and exact versions alongside RatioSync builds."""
from importlib.metadata import distributions
from pathlib import Path
import json
import re
import shutil
root = Path(__file__).resolve().parents[1]
folder = root / 'licenses'
folder.mkdir(exist_ok=True)
items = []
for dist in sorted(distributions(),key=lambda dist:dist.metadata['Name'].lower()):
    name = dist.metadata['Name']
    if name.lower() in {'isynclocal','ratiosync'}:
        continue
    safe = re.sub(r'[^A-Za-z0-9_.-]', '-', name)
    target = folder / safe
    target.mkdir(exist_ok=True)
    license_text = dist.metadata.get('License-Expression') or dist.metadata.get('License') or ''
    info = {'name':name,'version':dist.version,'license':license_text,'project_urls':dist.metadata.get_all('Project-URL') or [],
        'source_metadata':f'https://pypi.org/pypi/{name}/{dist.version}/json'}
    (target/'metadata.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
    count = 0
    for file in dist.files or []:
        path = Path(str(file))
        if any(word in path.name.upper() for word in ('LICENSE','COPYING','NOTICE')) and '..' not in path.parts:
            original=Path(dist.locate_file(file))
            if original.is_file():
                shutil.copy2(original,target/f'{count:02d}-{path.name}')
                count+=1
    items.append(info)
(folder/'inventory.json').write_text(json.dumps(items,indent=2),encoding='utf-8')
notices='''RatioSync 1.0.0
Copyright (c) 2026 RatioSync contributors.

RatioSync is free software under GPL-3.0-or-later and has no warranty.
You may copy, modify and redistribute it under that license. See COPYING.
The original iSyncLocal MIT notice is preserved in LICENSE-iSyncLocal.
Original source: https://github.com/pashza/isynclocal
Local RatioSync changes: branding, GUI, USB setup assistant, device information,
update channel separation, bounded workers, deterministic filename collisions,
atomic settings/state, cancellation, local speech, and user-local installer.

pymobiledevice3 and pygnuutils are GPL-3.0-or-later dependencies.
Dependency versions and original license texts are included in licenses/.
This inventory includes the build environment; not every listed module ships.
RatioSync source, build recipes, dependency source archives and a version lock
are included in RatioSync-source.zip alongside this binary distribution.

Apple components are NOT bundled or relicensed. The USB assistant downloads
Apple's official signed Windows iTunes installer directly from Apple only when
requested. That software remains separately licensed by Apple.
Apple license: https://www.apple.com/legal/sla/docs/iTunesWindows.pdf

Independent application. Apple and iPhone are trademarks of Apple Inc.
No Apple endorsement is claimed. Device identifiers are not uploaded.
'''
(root/'THIRD-PARTY-NOTICES.txt').write_text(notices,encoding='utf-8')
(root/'requirements-build-lock.txt').write_text('\n'.join(f"{item['name']}=={item['version']}" for item in items)+'\n',encoding='utf-8')
print(f'Preserved notices for {len(items)} build-environment packages')
