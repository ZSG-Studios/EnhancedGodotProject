"""Download only the pinned standalone xmake client into CI generated data."""
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import urllib.request

RELEASE='3.1.3'
ASSETS={
 ('Linux','x86_64'):('linux.x86_64','7bafe5bfde5cd57bc961c4fd6fe1b8bc20b349ee02cdbc9b45d63f44daa621af'),
 ('Windows','amd64'):('win64.exe','f8171a7132e9a7f6bf00e587fc6709266b179d3ada80a5c23a6731eee1af6974'),
}

def main():
    root=Path(os.environ['GITHUB_WORKSPACE']).resolve();suffix,expected=ASSETS[(platform.system(),platform.machine().lower())]
    target=root/'.egp-data/cache/xmake/tool'/('xmake.exe' if platform.system()=='Windows' else 'xmake')
    url=f'https://github.com/xmake-io/xmake/releases/download/v{RELEASE}/xmake-bundle-v{RELEASE}.{suffix}'
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest()!=expected:
        urllib.request.urlretrieve(url,target)
    if hashlib.sha256(target.read_bytes()).hexdigest()!=expected:raise RuntimeError('Pinned xmake digest mismatch')
    target.chmod(target.stat().st_mode|0o100)
    with open(os.environ['GITHUB_ENV'],'a') as stream:stream.write(f'EGP_XMAKE_EXECUTABLE={target}\n')
    (target.parent/'ci-receipt.json').write_text(json.dumps({'url':url,'sha256':expected,'version':RELEASE},indent=2)+'\n')
    print('Pinned xmake client verified; no global installation')
if __name__=='__main__':main()
