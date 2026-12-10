#!/usr/bin/env python3
"""Oracle for swap chain recreation after a window resize; never launches a process.

Reads the fixture's evidence folder (result.json and the raw captures) and the full log of the
run, stdout and stderr together, which must include the lines of the EGP present test layer in
observe mode. A pass needs every one of:
- the scene passed and wrote four captures: initial 384x256, then 512x320, 256x192, 384x256;
- each capture is the window's size and shows that step's two colors (a stale image fails);
- at least 30 frames were drawn after each resize, before its capture;
- the layer was active (device mode=observe) and its swap chain lines show: the first at
  384x256 not replacing another, then for each resize, in order, one at the new size that
  replaces the old one; every creation succeeded and had one of the four sizes; at most two
  creations per resize (recreate count = creations - 1, reported);
- no ERROR, WARNING, FATAL, "Vulkan Debug Report", unhandled exception or leak line.
Prints one line, VULKAN_RESIZE PASS/FAIL; exit 0 means pass.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

# Explicit test contract, not read from the scene's own report.
CASES = [
    ('initial', 384, 256, (255, 0, 255), (0, 255, 255)),
    ('resize-1', 512, 320, (255, 0, 0), (0, 255, 0)),
    ('resize-2', 256, 192, (0, 0, 255), (255, 255, 0)),
    ('resize-3', 384, 256, (0, 255, 255), (255, 0, 0)),
]
FRAMES_AFTER_RESIZE = 30
SWAPCHAIN = re.compile(r'EGP_VK_PRESENT_TEST swapchain created=(\d+) extent=(\d+)x(\d+) result=(-?\d+) replaces_old=([01])')
ANSI = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
DIAGNOSTIC = re.compile(r'^\s*(ERROR|WARNING|USER ERROR|USER WARNING|SCRIPT ERROR):|FATAL|Vulkan Debug Report|Unhandled exception'
                        r'|leaked at exit|ObjectDB instances leaked|instances of .* leaked')


def pixel(data, width, x, y):
    i = (y * width + x) * 4
    return tuple(data[i:i + 3])


def check_captures(output, result):
    found = []
    if result.get('schema') != 'egp-vulkan-resize-1' or result.get('status') != 'scene-pass':
        return ['scene did not pass: %s' % (result.get('error') or result.get('status'))]
    captures = result.get('captures', [])
    if [c.get('phase') for c in captures] != [c[0] for c in CASES]:
        return ['captures %s, expected %s' % ([c.get('phase') for c in captures], [c[0] for c in CASES])]
    for capture, (phase, width, height, left, right) in zip(captures, CASES):
        if (capture['width'], capture['height']) != (width, height) or list(capture['windowSize']) != [width, height]:
            found.append('%s is %dx%d (window %s), expected %dx%d' % (phase, capture['width'], capture['height'], capture['windowSize'], width, height))
            continue
        raw = output / capture['rawFile']
        data = raw.read_bytes() if raw.is_file() else b''
        if len(data) != width * height * 4 or hashlib.sha256(data).hexdigest() != capture['sha256']:
            found.append('%s capture file missing or changed' % phase)
            continue
        got = (pixel(data, width, width // 4, height // 2), pixel(data, width, 3 * width // 4, height // 2))
        if got != (left, right):
            found.append('%s shows %s, expected %s' % (phase, got, (left, right)))
        if phase != 'initial' and capture['framesSinceResize'] < FRAMES_AFTER_RESIZE:
            found.append('%s: %d frames after the resize, expected at least %d' % (phase, capture['framesSinceResize'], FRAMES_AFTER_RESIZE))
    return found


def check_log(log):
    """Reasons from the log; also returns the recreate count (or None)."""
    found = []
    text = ANSI.sub('', log).replace('\r\n', '\n').replace('\r', '\n')
    if 'VULKAN_RESIZE_SCENE_PASS' not in text:
        found.append('scene pass line missing')
    if 'EGP_VK_PRESENT_TEST device mode=observe' not in text:
        found.append('present test layer not active in observe mode')
    diagnostics = [line.strip() for line in text.splitlines() if DIAGNOSTIC.search(line)]
    if diagnostics:
        found.append('%d diagnostic line(s), first: %s' % (len(diagnostics), diagnostics[0][:200]))
    created = [(int(n), int(w), int(h), int(r), int(o)) for n, w, h, r, o in SWAPCHAIN.findall(text)]
    if not created:
        found.append('no swap chain lines')
        return found, None
    if [c[0] for c in created] != list(range(1, len(created) + 1)):
        found.append('swap chain numbers out of order')
    failed = [c for c in created if c[3] != 0]
    if failed:
        found.append('%d swap chain creation(s) failed' % len(failed))
    sizes = {(c[1], c[2]) for c in CASES}
    odd = [c for c in created if (c[1], c[2]) not in sizes]
    if odd:
        found.append('swap chain at a size the window never had: %dx%d' % odd[0][1:3])
    first = created[0]
    if (first[1], first[2], first[4]) != (384, 256, 0):
        found.append('first swap chain is %dx%d replaces_old=%d, expected 384x256 replaces_old=0' % (first[1], first[2], first[4]))
    position = 1
    for phase, width, height, _, _ in CASES[1:]:
        while position < len(created) and not (created[position][1:3] == (width, height) and created[position][4] == 1):
            position += 1
        if position == len(created):
            found.append('no swap chain recreated at %dx%d for %s' % (width, height, phase))
            break
        position += 1
    resizes = len(CASES) - 1
    if len(created) - 1 > 2 * resizes:
        found.append('%d recreations for %d resizes (at most %d)' % (len(created) - 1, resizes, 2 * resizes))
    return found, len(created) - 1


def judge(output, log):
    result_path = output / 'result.json'
    if not result_path.is_file():
        return ['result.json missing'], None
    found = check_captures(output, json.loads(result_path.read_text(encoding='utf-8')))
    log_found, recreated = check_log(log)
    return found + log_found, recreated


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('output', type=Path, help='the fixture evidence folder (EGP_VULKAN_RESIZE_OUTPUT)')
    parser.add_argument('--log', type=Path, required=True, help='full log of the run, stdout and stderr')
    args = parser.parse_args()
    try:
        found, recreated = judge(args.output, args.log.read_bytes().decode('utf-8', errors='replace'))
    except (OSError, ValueError, KeyError, TypeError) as error:
        found, recreated = ['unreadable evidence: %s' % error], None
    if found:
        print('VULKAN_RESIZE FAIL recreated=%s: %s' % (recreated, '; '.join(found)))
        return 1
    print('VULKAN_RESIZE PASS recreated=%d resizes=%d captures=%d' % (recreated, len(CASES) - 1, len(CASES)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
