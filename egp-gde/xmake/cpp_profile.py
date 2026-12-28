"""Content-qualified, isolated EGP-CPP consumer artifacts; never execute fixtures."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode = True
from paths import data_root


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['plan', 'generate', 'receipt'])
    for name in ['root', 'data-root', 'name', 'profile', 'plat', 'arch', 'mode']:
        p.add_argument('--' + name, required=True)
    p.add_argument('--precision', default='single', choices=['single', 'double'])
    p.add_argument('--editor')
    p.add_argument('--api')
    p.add_argument('--archive')
    a = p.parse_args()
    root = Path(a.root).resolve()
    data = data_root(root, a.data_root)
    profile = Path(a.profile).resolve()
    if a.name not in ['tutorial', 'tests']:
        raise ValueError('Unknown isolated CPP consumer profile')
    cpp = root / 'egp-gde/godot-cpp'
    sources = [f for sub in ['src', 'include'] for f in (cpp / sub).rglob('*') if f.is_file()]
    sources += list(cpp.glob('*.py')) + [cpp / 'gdextension/gdextension_interface.json']
    sources += [Path(__file__), Path(__file__).with_name('generate.py'), Path(__file__).with_name('paths.py'), Path(__file__).with_name('cpp_profile.lua'), Path(__file__).with_name('cpp-consumers.lua')]
    hashes = {str(f.relative_to(root)): sha(f) for f in sorted(sources)}
    input_file = Path(a.api or a.editor).resolve() if a.api or a.editor else None
    available = bool(input_file and input_file.is_file())
    identity = {'schema': 1, 'profile': str(profile.relative_to(root)), 'profile_sha256': sha(profile),
                'sources': hashes, 'input_kind': 'api' if a.api else 'editor',
                'input_sha256': sha(input_file) if available else None,
                'plat': a.plat, 'arch': a.arch, 'mode': a.mode, 'precision': a.precision,
                'threads': True, 'crt': 'MT' if a.plat == 'windows' else None}
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:24]
    base = data / 'build/xmake' / a.plat / a.arch / a.mode / 'gde/cpp-profiles' / a.name / key
    gen = base / 'generated'
    result = {'name': a.name, 'key': key, 'base': str(base), 'generated': str(gen),
              'generated_include': str(gen / 'gen/include'), 'source_include': str(cpp / 'include'),
              'receipt': str(base / 'profile-receipt.json'), 'input_available': available}
    if a.action == 'plan':
        print(json.dumps(result))
        return
    if a.precision != 'single':
        raise ValueError('CPP consumer qualification currently requires single precision, threads enabled, and Windows MT CRT')
    if not available:
        raise ValueError('CPP profile requires --egp_editor=<matching packaged editor> or --egp_api=<matching engine API>; no native/SDK producer fallback')
    if a.action == 'generate':
        cmd = [sys.executable, str(Path(__file__).with_name('generate.py')), 'bindings', '--root', str(root),
               '--data-root', str(data), '--profile', str(profile), '--precision', a.precision,
               '--output', str(gen), '--api' if a.api else '--editor', str(input_file)]
        if a.name == 'tests':
            cmd += ['--optional-class', 'MultiplayerAPI', '--optional-class', 'MultiplayerPeer']
        subprocess.run(cmd, check=True)
        if a.name == 'tutorial' and not (gen / 'gen/include/godot_cpp/classes/sprite2d.hpp').is_file():
            raise ValueError('Tutorial profile did not generate required Sprite2D header')
        return
    archive = Path(a.archive).resolve() if a.archive else None
    if not archive or not archive.is_relative_to(base) or not archive.is_file():
        raise ValueError('Qualified CPP archive must exist beneath its isolated profile root')
    generation = gen / 'bindings-receipt.json'
    if not generation.is_file():
        raise ValueError('Profile generation receipt missing')
    api = json.loads((gen / 'extension_api.json').read_text())
    availability = json.loads((gen / 'profile-availability.json').read_text())
    result.update(identity=identity, archive=str(archive), archive_sha256=sha(archive),
                  generation_receipt=str(generation), generation_receipt_sha256=sha(generation),
                  engine_api=str(json.loads(generation.read_text())['api']),
                  generated_classes=sorted(c['name'] for c in api['classes']), availability=availability,
                  single_precision=True, threads=True, cpp_standard=17, runtime_tests_executed=False)
    Path(result['receipt']).write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
