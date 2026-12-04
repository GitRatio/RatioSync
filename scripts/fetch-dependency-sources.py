"""Download source distributions for bundled GPL/LGPL dependencies with hash checks."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import urllib.request
root=Path(__file__).resolve().parents[1]
folder=root/'vendor-sources'
folder.mkdir(exist_ok=True)
items=json.loads((root/'licenses/inventory.json').read_text(encoding='utf-8'))
selected=[item for item in items if ('GPL' in item['license'] or 'General Public License' in item['license'] or 'GENERAL PUBLIC LICENSE' in item['license']) and item['name'] not in {'pyinstaller','pyinstaller-hooks-contrib'}]
def fetch(item):
    with urllib.request.urlopen(item['source_metadata'],timeout=30) as response:
        metadata=json.load(response)
    entry=next(entry for entry in metadata['urls'] if entry['packagetype']=='sdist')
    target=folder/Path(entry['filename']).name
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest()==entry['digests']['sha256']:
        return target.name
    with urllib.request.urlopen(entry['url'],timeout=45) as response:
        body=response.read(64*1024*1024+1)
    if len(body)>64*1024*1024 or hashlib.sha256(body).hexdigest()!=entry['digests']['sha256']:
        raise ValueError(f'Source hash mismatch: {item["name"]}')
    target.write_bytes(body)
    return target.name
with ThreadPoolExecutor(max_workers=4) as pool:
    for result in pool.map(fetch,selected):
        print(result,flush=True)
