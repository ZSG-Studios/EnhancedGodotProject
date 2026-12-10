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
        result = dict(schema='egp-vulkan-lifecycle-2', status='scene-pass', error=None, pid=123, driver='vulkan', method='forward_plus', display='synthetic-only', windows=windows,
                      cleanup=dict(childAClosed=True, ownedChildrenReleased=True), events=[dict(kind='a-native-removed', removedId=1, remaining=[0, 2], frame=75)], captures=[],
                      presentTest=dict(mode='off', chains=[], recreateSeen=0, stopSeen=0, otherSeen=0))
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
        off = copy.deepcopy(result['presentTest'])
        result['presentTest'] = dict(mode='fail', recreateSeen=8, stopSeen=3, otherSeen=0, chains=[
            dict(role='main', recreateSeen=2, stopSeen=1, frame=3), dict(role='a', recreateSeen=3, stopSeen=1, frame=7), dict(role='b', recreateSeen=3, stopSeen=1, frame=9)])
        save(); o.validate_scene(root); checks.append('positive present-failure scene')
        present_mutations = [
            ('present line after the last stop', lambda p: p.update(recreateSeen=9)),
            ('two stop lines in one swap chain', lambda p: p['chains'][1].update(stopSeen=2)),
            ('child with 4 recreation lines', lambda p: p['chains'][2].update(recreateSeen=4)),
            ('main with 4 recreation lines', lambda p: p['chains'][0].update(recreateSeen=4)),
            ('main with 1 recreation line', lambda p: (p['chains'][0].update(recreateSeen=1), p.update(recreateSeen=7))),
            ('window order', lambda p: p['chains'].reverse()),
            ('stop after the first capture', lambda p: p['chains'][2].update(frame=10)),
            ('other present line', lambda p: p.update(otherSeen=1)),
            ('missing swap chain', lambda p: p['chains'].pop()),
        ]
        for label, mutate in present_mutations:
            prior = copy.deepcopy(result); mutate(result['presentTest']); save()
            try: o.validate_scene(root)
            except ValueError: checks.append('reject ' + label)
            else: raise AssertionError('accepted ' + label)
            result = prior
        result['presentTest'] = off
        prior = copy.deepcopy(result); result['presentTest'].update(stopSeen=1); save()
        try: o.validate_scene(root)
        except ValueError: checks.append('reject present failure without the present test layer')
        else: raise AssertionError('accepted present failure without the present test layer')
        result = prior; save()
        stop = "ERROR: Couldn't present to Vulkan queue (VkResult error -5). It failed several times in a row: the swap chain is not recreated or reported again until a present works."
        at = '   at: command_queue_execute_and_present (drivers/vulkan/rendering_device_driver_vulkan.cpp:3399)'
        good = '\n'.join(['boot'] + ([o.RECREATE_LINE, at] * 3 + [stop, at, 'frame']) * 3 + ['VULKAN_LIFECYCLE_SCENE_PASS'])
        require_ok = o.present_lines(good, 'fail')
        if o.RECREATE_LINE in require_ok or stop in require_ok or o.runtime_diagnostic(require_ok) is not None:
            raise AssertionError('present lines left in the log')
        checks.append('positive present-failure log')
        bad_logs = [
            ('log with 2 recreation lines for a swap chain', good.replace(o.RECREATE_LINE + '\n' + at + '\n' + stop, stop, 1)),
            ('log with a fourth stop line', good + '\n' + stop),
            ('log with a recreation line after the last stop', good + '\n' + o.RECREATE_LINE),
            ('log with only 2 swap chains', good.split('frame', 1)[1]),
            ('log with another present error', good + "\nERROR: Couldn't present to Vulkan queue (VkResult error -4). The swap chain will be recreated."),
        ]
        for label, log in bad_logs:
            try: o.present_lines(log, 'fail')
            except ValueError: checks.append('reject ' + label)
            else: raise AssertionError('accepted ' + label)
        try: o.present_lines(good, 'off')
        except ValueError: checks.append('reject present failure log without the present test layer')
        else: raise AssertionError('accepted present failure log without the present test layer')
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
