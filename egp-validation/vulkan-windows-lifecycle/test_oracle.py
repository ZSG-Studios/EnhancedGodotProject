#!/usr/bin/env python3
"""Synthetic oracle checks only. No Godot, native window, GPU, network or subprocess."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True
fixture = Path(__file__).parent
spec = importlib.util.spec_from_file_location('lifecycle_oracle', fixture / 'validate.py')
o = importlib.util.module_from_spec(spec); spec.loader.exec_module(o)

def run(parent):
    with tempfile.TemporaryDirectory(prefix='synthetic-lifecycle-', dir=parent) as tmp:
        root = Path(tmp)
        windows = [dict(role=role, id=i, handle=hex(100 + i)[2:], embedded=False, noFocus=True, forceNative=role != 'main') for i, role in enumerate(['main', 'a', 'b'])]
        result = dict(schema='egp-vulkan-lifecycle-1', status='scene-pass', error=None, pid=123, driver='vulkan', method='forward_plus', display='synthetic-only', windows=windows,
                      cleanup=dict(childAClosed=True, ownedChildrenReleased=True), events=[dict(kind='a-native-removed', removedId=1, remaining=[0, 2], frame=75)], captures=[])
        for index, (phase, role, w, h, left, right) in enumerate(o.CASES):
            raw = bytearray()
            for y in range(h):
                for x in range(w):
                    rgb = (255, 255, 255) if x < 4 or y < 4 or x >= w - 4 or y >= h - 4 else (left if x < w // 2 else right)
                    raw.extend((*rgb, 255))
            name, png = phase + '.rgba', phase + '.png'
            (root / name).write_bytes(raw); (root / png).write_bytes(b'\x89PNG\r\n\x1a\nSYNTHETIC_ONLY')
            win = next(w for w in windows if w['role'] == role)
            result['captures'].append(dict(phase=phase, role=role, windowId=win['id'], nativeHandle=win['handle'], noFocus=True, width=w, height=h, windowSize=[w, h], position=[32, 64], frame=(index + 1) * 10,
                                           rawFile=name, sha256=o.sha(raw), pngFile=png, pngSha256=o.sha((root / png).read_bytes())))
        def save(): (root / 'result.json').write_text(json.dumps(result))
        save(); o.validate_scene(root); checks = ['positive numerical/identity scene']
        mutations = [
            ('aliased handles', lambda r: r['windows'][2].update(handle=r['windows'][1]['handle'])),
            ('embedded child', lambda r: r['windows'][1].update(embedded=True)),
            ('focusable child', lambda r: r['windows'][1].update(noFocus=False)),
            ('unforced native child', lambda r: r['windows'][1].update(forceNative=False)),
            ('wrong survivor identity', lambda r: r['captures'][-1].update(windowId=1)),
            ('stale frames', lambda r: r['captures'][-1].update(frame=r['captures'][-2]['frame'])),
            ('retained closed child', lambda r: r['events'][0].update(remaining=[0, 1, 2])),
            ('close after survivor', lambda r: r['events'][0].update(frame=1000)),
            ('wrong resize extent', lambda r: r['captures'][3].update(windowSize=[256, 192])),
            ('phase reorder', lambda r: r['captures'].reverse()),
            ('cleanup missing', lambda r: r['cleanup'].update(ownedChildrenReleased=False)),
            ('alternate renderer', lambda r: r.update(driver='dummy')),
            ('unsafe path', lambda r: r['captures'][0].update(rawFile='../outside')),
        ]
        for label, mutate in mutations:
            prior = copy.deepcopy(result); mutate(result); save()
            try: o.validate_scene(root)
            except ValueError: checks.append('reject ' + label)
            else: raise AssertionError('accepted ' + label)
            result = prior
        for label, index, edit in [('wrong pixel/hash valid', 7, lambda b: b.__setitem__(0, 0)), ('nonopaque/hash valid', 8, lambda b: b.__setitem__(3, 0))]:
            capture = result['captures'][index]; path = root / capture['rawFile']; data = bytearray(path.read_bytes()); original = bytes(data); oldhash = capture['sha256']; edit(data); path.write_bytes(data); capture['sha256'] = o.sha(data); save()
            try: o.validate_scene(root)
            except ValueError: checks.append('reject ' + label)
            else: raise AssertionError('accepted ' + label)
            path.write_bytes(original); capture['sha256'] = oldhash
        return dict(scope='SYNTHETIC ONLY: no engine/native-window/GPU acceptance', passed=checks)

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--scratch', type=Path, required=True); args = parser.parse_args()
    print(json.dumps(run(args.scratch), indent=2))
