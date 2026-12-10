#!/usr/bin/env python3
"""Independent lifecycle pixel/identity/cleanup oracle; never launches a process."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

# Explicit test contract, not read from the scene's self-reported color values.
CASES = [
    ('main-initial', 'main', 384, 256, (255, 0, 255), (0, 255, 255)),
    ('a-initial', 'a', 256, 192, (255, 0, 0), (0, 255, 0)),
    ('b-initial', 'b', 256, 192, (0, 0, 255), (255, 255, 0)),
    ('a-resized', 'a', 320, 224, (255, 255, 0), (255, 0, 255)),
    ('main-after-resize', 'main', 384, 256, (0, 255, 255), (0, 0, 255)),
    ('b-after-resize', 'b', 256, 192, (0, 255, 0), (255, 0, 0)),
    ('a-restored', 'a', 256, 192, (0, 255, 255), (255, 0, 0)),
    ('main-survivor', 'main', 384, 256, (0, 0, 255), (255, 255, 0)),
    ('b-survivor', 'b', 256, 192, (255, 0, 255), (0, 255, 0)),
]

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def checked(root, name, expected):
    require(isinstance(name, str) and Path(name).name == name and name not in ('', '.', '..'), 'unsafe evidence path')
    path = root / name
    require(not path.is_symlink(), 'symlink evidence')
    data = path.read_bytes()
    require(sha(data) == expected, 'evidence hash: ' + name)
    return data

def validate_scene(root):
    fixture = Path(__file__).parent
    for name, digest in load(fixture / 'source-manifest.json')['files'].items():
        checked(fixture, name, digest)
    r = load(root / 'result.json')
    require(r['schema'] == 'egp-vulkan-lifecycle-2' and r['status'] == 'scene-pass' and r['error'] is None, 'scene failure')
    require(r['pid'] > 0 and r['driver'] == 'vulkan' and r['method'] == 'forward_plus' and r['display'] != 'headless', 'wrong process/graphics')
    require(r['cleanup'] == {'childAClosed': True, 'ownedChildrenReleased': True}, 'incomplete cleanup')
    require([w['role'] for w in r['windows']] == ['main', 'a', 'b'], 'window identities/order')
    windows = {w['role']: w for w in r['windows']}
    require(len({w['id'] for w in windows.values()}) == 3 and all(w['id'] >= 0 for w in windows.values()), 'aliased native IDs')
    require(len({int(w['handle'], 16) for w in windows.values()}) == 3 and all(int(w['handle'], 16) != 0 for w in windows.values()), 'aliased native handles')
    require(all(w['embedded'] is False and w['noFocus'] is True for w in windows.values()), 'embedded/focusable window')
    require(windows['a']['forceNative'] is True and windows['b']['forceNative'] is True, 'child native creation not forced')
    require(len(r['events']) == 1, 'close event count')
    event = r['events'][0]
    require(event['kind'] == 'a-native-removed' and event['removedId'] == windows['a']['id'], 'wrong closed window')
    require(set(event['remaining']) == {windows['main']['id'], windows['b']['id']}, 'closed window retained or survivor lost')
    captures = r['captures']
    require([c['phase'] for c in captures] == [c[0] for c in CASES], 'phase order/count')
    require(captures[6]['frame'] < event['frame'] < captures[7]['frame'], 'close/survivor frame ordering')
    validate_present_test(r['presentTest'], captures)
    names = set()
    previous_frame = -1
    for c, (phase, role, w, h, left, right) in zip(captures, CASES):
        win = windows[role]
        require(c['role'] == role and c['windowId'] == win['id'] and c['nativeHandle'] == win['handle'], 'native identity changed: ' + phase)
        require(c['noFocus'] is True, 'NoFocus lost: ' + phase)
        require(c['frame'] > previous_frame, 'stale frame sequence')
        previous_frame = c['frame']
        require((c['width'], c['height']) == (w, h) and c['windowSize'] == [w, h], 'extent: ' + phase)
        require(len(c['position']) == 2 and all(isinstance(v, int) for v in c['position']), 'missing owned client position')
        for key in ('rawFile', 'pngFile'):
            require(c[key] not in names, 'reused evidence file'); names.add(c[key])
        data = checked(root, c['rawFile'], c['sha256'])
        png = checked(root, c['pngFile'], c['pngSha256'])
        require(png.startswith(b'\x89PNG\r\n\x1a\n'), 'PNG header')
        require(len(data) == w * h * 4, 'RGBA8 length')
        for y in range(h):
            for x in range(w):
                rgb = (255, 255, 255) if x < 4 or y < 4 or x >= w - 4 or y >= h - 4 else (left if x < w // 2 else right)
                i = (y * w + x) * 4
                require(all(abs(data[i + k] - v) <= 2 for k, v in enumerate(rgb)) and abs(data[i + 3] - 255) <= 1, f'{phase}: pixel {x},{y}')
    return r

# With every present failed by EGP's present test layer (gate R6-vulkan-present-recovery), each of the three swap
# chains prints exactly RECREATIONS recreation lines, then one stop line, then nothing: the scene creates each window
# only after the previous swap chain's stop line, so no two swap chains report in the same present call.
SWAP_CHAINS = ('main', 'a', 'b')
RECREATIONS = 3
RECREATE_LINE = "ERROR: Couldn't present to Vulkan queue (VkResult error -5). The swap chain will be recreated."
STOP_LINE = re.compile(r"ERROR: Couldn't present to Vulkan queue \(VkResult error -5\)\. It failed several times in a row\b.*")
PRESENT_LINE = re.compile(r"ERROR: Couldn't present to Vulkan queue\b")

def validate_present_test(p, captures):
    require(p['otherSeen'] == 0, 'unexpected present failure line')
    if p['mode'] == 'off':
        require(p['chains'] == [] and p['recreateSeen'] == 0 and p['stopSeen'] == 0, 'present failure without the present test layer')
        return
    require(p['mode'] == 'fail', 'present test mode')
    chains = p['chains']
    require([c['role'] for c in chains] == list(SWAP_CHAINS) and all(c['stopSeen'] == 1 for c in chains), 'one stop line per swap chain, in window order')
    # The boot splash's one present precedes the scene's logger (see the scene), so the scene sees 2 or 3 for main;
    # the run log has the full count.
    require(RECREATIONS - 1 <= chains[0]['recreateSeen'] <= RECREATIONS and all(c['recreateSeen'] == RECREATIONS for c in chains[1:]), 'recreation lines per swap chain')
    require(p['stopSeen'] == len(SWAP_CHAINS) and p['recreateSeen'] == sum(c['recreateSeen'] for c in chains), 'present failure line after the last stop line')
    frames = [c['frame'] for c in chains]
    require(frames == sorted(frames) and frames[-1] < captures[0]['frame'], 'swap chain stop order')

def present_lines(log, mode):
    """Checks the run log's present failure lines and returns the log without them."""
    lines = log.split('\n')
    found = [('stop' if STOP_LINE.fullmatch(line) else 'recreate' if line == RECREATE_LINE else 'other') for line in lines if PRESENT_LINE.match(line)]
    if mode == 'off':
        require(found == [], 'present failure without the present test layer')
        return log
    require(found == (['recreate'] * RECREATIONS + ['stop']) * len(SWAP_CHAINS), 'present failure lines: %d recreate, %d stop, %d other, in order %s' % (
        found.count('recreate'), found.count('stop'), found.count('other'), ''.join(k[0] for k in found)))
    return '\n'.join(line for line in lines if not PRESENT_LINE.match(line))

# Terminal control sequences change presentation, never diagnostic severity.
ANSI_ESCAPE = re.compile(r'\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])')
RUNTIME_DIAGNOSTIC = re.compile(
    r'(?im)(?:^\s*(?:\[[^\]\n]+\]\s*)?(?:(?:SCRIPT\s+)?ERROR\s*:|Validation\s+Error\s*:|\[\s*ERROR\s*\])'
    r'|\b(?:messageSeverity|severity)\s*[:=]\s*(?:ERROR\b|VK_DEBUG_UTILS_MESSAGE_SEVERITY_ERROR_BIT_EXT\b)'
    r'|\bVUID-[A-Za-z0-9_-]+\b|\bVK_ERROR_[A-Z0-9_]+\b'
    r'|\bVULKAN_LIFECYCLE_(?:FAIL|SCENE_FAIL|CLEANUP_FAIL)\b'
    r'|^\s*(?:FAIL(?:ED)?\s*:|ASSERT(?:ION)?(?:\s|:|$))|\bASSERT(?:ION)?\s+FAILED\b'
    r'|ObjectDB\b[^\n]*\bleaked at exit|\bresources still in use(?: at exit)?'
    r'|^\s*(?:WARNING:\s*)?(?:Leaked instance:|Orphan (?:StringName|node):)'
    r'|StringName:\s*[1-9]\d* unclaimed string names at exit'
    r'|[1-9]\d* RID allocations[^\n]*\bleaked at exit'
    r'|segmentation fault|access violation|heap corruption|\bDEVICE_LOST\b|\bCRASH(?:ED)?\b|LeakSanitizer)')

def normalized(log):
    return ANSI_ESCAPE.sub('', log).replace('\r\n', '\n').replace('\r', '\n')

def runtime_diagnostic(log):
    return RUNTIME_DIAGNOSTIC.search(normalized(log))

def validate_run(root, result, receipt_path):
    r = load(receipt_path)
    require(r['schema'] == 'egp-vulkan-lifecycle-run-1', 'external schema')
    require(r['pid'] == result['pid'] and r['exitCode'] == 0 and r['timedOut'] is False and r['killed'] is False, 'actual exit/PID')
    require(r['guard']['qualified'] is True and r['guard']['noFocus'] is True and r['guard']['forbiddenSocketCount'] == 0, 'guard/focus/socket failure')
    require(r['nativeValidation']['enabled'] is True and r['nativeValidation']['errorCount'] == 0, 'native validation errors')
    require(r['sourceManifestSha256'] == sha((Path(__file__).parent / 'source-manifest.json').read_bytes()), 'source manifest mismatch')
    require({a['role'] for a in r['artifacts']} >= {'editor', 'sdk', 'guard'}, 'producer artifacts missing')
    for a in r['artifacts']:
        p = Path(a['path']); require(p.is_absolute() and sha(p.read_bytes()) == a['sha256'], 'artifact identity')
    log = checked(root, r['logFile'], r['logSha256']).decode('utf-8', errors='replace')
    require('VULKAN_LIFECYCLE_SCENE_PASS' in log, 'missing actual scene marker')
    require(runtime_diagnostic(present_lines(normalized(log), result['presentTest']['mode'])) is None, 'runtime error/leak/crash')
    trace = checked(root, r['teardownFile'], r['teardownSha256']).decode('utf-8', errors='replace')
    require(r['teardownPid'] == result['pid'] and re.search(r'\bvkDestroyDevice\s*\(', trace) and re.search(r'\bvkDestroyInstance\s*\(', trace), 'native teardown missing')
    require(set(r['presentedWindowIds']) >= {w['id'] for w in result['windows']}, 'native present mapping missing')
    return r

def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('output', type=Path); p.add_argument('--run-receipt', required=True, type=Path); a = p.parse_args()
    try:
        scene = validate_scene(a.output); validate_run(a.output, scene, a.run_receipt)
        print('PASS: three native windows, nine numerical captures, resize/restore, close-survivors, actual guarded exit/teardown'); return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print('FAIL: ' + str(error), file=sys.stderr); return 1

if __name__ == '__main__':
    sys.exit(main())
