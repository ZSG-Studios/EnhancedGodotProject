#!/usr/bin/env python3
"""Independent raw Vulkan fixture oracle. Never launches an engine or opens a window."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

PHASES = ['2d-initial', '2d-resized', '2d-restored', '3d-off', '3d-on', '3d-restored']
HEAD, TAIL = 0xA5C31E77, 0x6BC8F209

def require(condition, message):
    if not condition:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def checked_file(root, name, expected):
    require(isinstance(name, str) and Path(name).name == name and name not in ('', '.', '..'), 'unsafe file name')
    path = root / name
    require(not path.is_symlink(), 'symlink evidence forbidden')
    data = path.read_bytes()
    require(digest(data) == expected, 'hash mismatch: ' + name)
    return data

def validate_scene(root):
    fixture = Path(__file__).parent
    manifest = load(fixture / 'source-manifest.json')
    for name, expected_hash in manifest['files'].items():
        checked_file(fixture, name, expected_hash)
    result = load(root / 'result.json')
    require(result['schema'] == 'egp-vulkan-core-1' and result['status'] == 'scene-pass' and result['error'] is None, 'scene failed')
    require(result['driver'] == 'vulkan' and result['method'] == 'forward_plus', 'wrong renderer')
    require(int(result['nativeHandle'], 16) != 0 and result['pid'] > 0, 'no native window/process')
    require(all(result['cleanup'].get(k) is True for k in ('ownSceneReleased', 'localDevicesReleased', 'resized', 'restored')), 'incomplete fixture cleanup')
    require([item['route'] for item in result['compute']] == ['spirv', 'bytecode'], 'compute routes/order')
    source = [HEAD, 5, 11, 17, 23, TAIL]
    expected = [HEAD] + [word * 7 + (i + 1) * 13 for i, word in enumerate(source[1:5])] + [TAIL]
    for item in result['compute']:
        require(item['bytecodeBytes'] > 0 if item['route'] == 'bytecode' else item['bytecodeBytes'] == 0, 'wrong bytecode route')
        for field, wanted in (('input', source), ('copy', source), ('output', expected)):
            data = checked_file(root, item[field + 'File'], item[field + 'Sha256'])
            require(len(data) == 24 and list(struct.unpack('<6I', data)) == wanted, item['route'] + ' ' + field + ' numerical/canary mismatch')
    require([c['phase'] for c in result['captures']] == PHASES, 'capture phases/order')
    images = {}
    names = set()
    for c in result['captures']:
        phase, w, h = c['phase'], c['width'], c['height']
        expected_size = (512, 320) if phase == '2d-resized' else ((384, 256) if phase.startswith('2d') else (128, 128))
        require((w, h) == expected_size, 'wrong capture extent: ' + phase)
        require(c['windowSize'] == ([512, 320] if phase == '2d-resized' else [384, 256]), 'window extent: ' + phase)
        for key in ('rawFile', 'pngFile'):
            require(c[key] not in names, 'duplicate capture file')
            names.add(c[key])
        raw = checked_file(root, c['rawFile'], c['sha256'])
        png = checked_file(root, c['pngFile'], c['pngSha256'])
        require(png.startswith(b'\x89PNG\r\n\x1a\n'), 'invalid PNG header')
        require(len(raw) == w * h * 4, 'raw size: ' + phase)
        require(all(abs(raw[i] - 255) <= 1 for i in range(3, len(raw), 4)), 'nonopaque capture: ' + phase)
        images[phase] = (w, h, raw)
        if phase.startswith('2d'):
            colors = ((0, 0, 255), (255, 255, 0)) if phase == '2d-resized' else ((255, 0, 255), (0, 255, 255))
            for y in range(h):
                for x in range(w):
                    target = (255, 255, 255) if x < 4 or y < 4 or x >= w - 4 or y >= h - 4 else colors[x >= w // 2]
                    offset = (y * w + x) * 4
                    require(all(abs(raw[offset + k] - target[k]) <= 2 for k in range(3)), f'{phase}: pixel {x},{y}')
    probes = [(x, y) for x in (48, 64, 80) for y in (48, 64, 80)]
    def rgb(phase, x, y):
        w, _, data = images[phase]
        i = (y * w + x) * 4
        return [channel / 255.0 for channel in data[i:i + 3]]
    for x, y in probes:
        off, on, restored = [rgb(phase, x, y) for phase in PHASES[3:]]
        require(max(off) <= .03 and max(restored) <= .03, 'unlit 3D probe not dark')
        require(min(on) >= .10 and min(b - a for a, b in zip(off, on)) >= .10, '3D light has no numerical contribution')
        require(max(abs(a - b) for a, b in zip(off, restored)) <= .02, '3D OFF/ON/OFF did not restore')
    for phase in PHASES[3:]:
        for x, y in ((8, 8), (8, 120), (120, 8), (120, 120)):
            require(max(rgb(phase, x, y)) <= .03, '3D background contaminated')
    return result

def validate_run(root, result, receipt_path):
    receipt = load(receipt_path)
    require(receipt['schema'] == 'egp-vulkan-core-run-1', 'wrong external run receipt')
    require(receipt['pid'] == result['pid'] and receipt['exitCode'] == 0, 'actual process exit/PID mismatch')
    require(receipt['timedOut'] is False and receipt['killed'] is False, 'forced process termination')
    require(receipt['guard']['qualified'] is True and receipt['guard']['noFocus'] is True and receipt['guard']['forbiddenSocketCount'] == 0, 'guard not qualified/clean')
    require(receipt['nativeValidation']['enabled'] is True and receipt['nativeValidation']['errorCount'] == 0, 'native Vulkan validation not clean')
    require(receipt['sourceManifestSha256'] == digest((Path(__file__).parent / 'source-manifest.json').read_bytes()), 'fixture source receipt mismatch')
    # Hash physical inputs; ownership/source matching is the producer contract, not inferred from names.
    for artifact in receipt['artifacts']:
        path = Path(artifact['path'])
        require(path.is_absolute() and digest(path.read_bytes()) == artifact['sha256'], 'physical producer artifact mismatch')
    require({a['role'] for a in receipt['artifacts']} >= {'editor', 'sdk', 'guard'}, 'missing matching editor/SDK/guard inputs')
    log = checked_file(root, receipt['logFile'], receipt['logSha256']).decode('utf-8', errors='replace')
    require('VULKAN_CORE_SCENE_PASS' in log, 'scene pass not in actual run log')
    require(not re.search(r'(?im)(?:^\s*(?:ERROR:|Validation Error:)|\bVULKAN_CORE_(?:FAIL|SCENE_FAIL|CLEANUP_FAIL)\b|(?:^|\s)ASSERT(?:ION)?(?:\s|:|$)|ObjectDB instances leaked|Resources still in use|segmentation fault|access violation|heap corruption|\bDEVICE_LOST\b)', log), 'runtime error/crash/leak diagnostic')
    trace = checked_file(root, receipt['teardownFile'], receipt['teardownSha256']).decode('utf-8', errors='replace')
    require(re.search(r'\bvkDestroyDevice\s*\(', trace) and re.search(r'\bvkDestroyInstance\s*\(', trace), 'positive native Vulkan device/instance teardown proof absent')
    require(receipt['teardownPid'] == result['pid'], 'teardown trace process mismatch')
    return receipt

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--run-receipt', type=Path, required=True, help='external owner receipt, never fixture self-attestation')
    args = parser.parse_args()
    try:
        result = validate_scene(args.output)
        validate_run(args.output, result, args.run_receipt)
        print('PASS: two compute routes, six raw captures, resize, actual clean guarded exit and Vulkan teardown')
        return 0
    except (OSError, ValueError, KeyError, TypeError, struct.error) as error:
        print('FAIL: ' + str(error), file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
