"""Generate isolated Wayland headers/code from exact vendored XML inputs."""
import argparse, hashlib, json, shutil, subprocess, tempfile
from pathlib import Path

def main():
    p=argparse.ArgumentParser();p.add_argument('--engine',type=Path,required=True);p.add_argument('--generated',type=Path,required=True);a=p.parse_args()
    scanner=shutil.which('wayland-scanner')
    if not scanner: p.error('wayland-scanner is required for enabled Wayland support')
    protocol=a.generated/'platform/linuxbsd/wayland/protocol';protocol.mkdir(parents=True,exist_ok=True)
    receipts=[]
    for name, source in json.loads(Path(__file__).with_name('wayland-protocols.json').read_text()):
        src=a.engine/source[1:] if source.startswith('#') else a.engine/'platform/linuxbsd/wayland'/source
        for mode, suffix in [('client-header','h'),('private-code','c')]:
            # Scanner versions may seek their output: use a regular isolated file.
            with tempfile.TemporaryDirectory(prefix='scanner-',dir=protocol) as temp:
                raw=Path(temp)/'output'
                result=subprocess.run([scanner,'-c',mode,str(src),str(raw)],capture_output=True)
                if result.returncode:
                    raise RuntimeError(f'{scanner} {mode} {src}: exit {result.returncode}: {result.stderr.decode(errors="replace")}')
                data=raw.read_bytes()
            data=data.replace(b'wayland-client-core.h',b'platform/linuxbsd/wayland/dynwrappers/wayland-client-core-so_wrap.h').replace(b'wayland-util.h',b'platform/linuxbsd/wayland/dynwrappers/wayland-client-core-so_wrap.h')
            dst=protocol/(name+'.gen.'+suffix)
            if not dst.exists() or dst.read_bytes()!=data: dst.write_bytes(data)
            receipts.append({'input':str(src),'input_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'output':str(dst),'output_sha256':hashlib.sha256(data).hexdigest()})
    (protocol/'receipt.json').write_text(json.dumps(receipts,indent=2)+'\n')
if __name__=='__main__':main()
