#!/usr/bin/env python3
"""Checks of validate.py on synthetic evidence; needs no engine. Prints one line: VULKAN_RESIZE_ORACLE_TEST PASS/FAIL."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate  # noqa: E402

GOOD_LOG = '\n'.join([
    'Vulkan 1.3.296 - Forward+ - Using Device #0: llvmpipe',
    'EGP_VK_PRESENT_TEST device mode=observe result=0',
    'EGP_VK_PRESENT_TEST swapchain created=1 extent=384x256 result=0 replaces_old=0',
    'VULKAN_RESIZE_CAPTURE initial 384x256',
    'EGP_VK_PRESENT_TEST swapchain created=2 extent=512x320 result=0 replaces_old=1',
    'VULKAN_RESIZE_CAPTURE resize-1 512x320',
    'EGP_VK_PRESENT_TEST swapchain created=3 extent=256x192 result=0 replaces_old=1',
    'VULKAN_RESIZE_CAPTURE resize-2 256x192',
    'EGP_VK_PRESENT_TEST swapchain created=4 extent=384x256 result=0 replaces_old=1',
    'VULKAN_RESIZE_CAPTURE resize-3 384x256',
    'VULKAN_RESIZE_SCENE_PASS',
])


def evidence(folder, stale_phase=None, frames=40):
    captures = []
    for phase, width, height, left, right in validate.CASES:
        if phase == stale_phase:
            left, right = (255, 255, 255), (0, 0, 0)
        data = bytearray()
        for _ in range(height):
            for x in range(width):
                data += bytes((*(left if x < width // 2 else right), 255))
        (folder / (phase + '.rgba')).write_bytes(bytes(data))
        captures.append(dict(phase=phase, width=width, height=height, windowSize=[width, height], frame=1,
                             framesSinceResize=0 if phase == 'initial' else frames, rawFile=phase + '.rgba',
                             sha256=hashlib.sha256(bytes(data)).hexdigest()))
    (folder / 'result.json').write_text(json.dumps(dict(schema='egp-vulkan-resize-1', status='scene-pass', captures=captures)))


def case(log=GOOD_LOG, **options):
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        evidence(folder, **options)
        return validate.judge(folder, log)


def without(line):
    return '\n'.join(x for x in GOOD_LOG.splitlines() if line not in x)


checks = {}
found, recreated = case()
checks['good run passes'] = found == [] and recreated == 3
checks['two creations per resize pass'] = case(GOOD_LOG.replace('created=4 extent=384x256 result=0 replaces_old=1',
    'created=4 extent=384x256 result=0 replaces_old=1\nEGP_VK_PRESENT_TEST swapchain created=5 extent=384x256 result=0 replaces_old=1'))[0] == []
checks['stale capture fails'] = any('resize-2 shows' in x for x in case(stale_phase='resize-2')[0])
checks['too few frames fail'] = any('frames after the resize' in x for x in case(frames=5)[0])
checks['missing recreation fails'] = any('no swap chain recreated at 256x192' in x for x in case(without('created=3'))[0])
checks['layer missing fails'] = any('layer not active' in x for x in case(without('device mode=observe'))[0])
checks['failed creation fails'] = any('creation(s) failed' in x for x in case(GOOD_LOG.replace('extent=512x320 result=0', 'extent=512x320 result=-4'))[0])
checks['odd extent fails'] = any('never had' in x for x in case(GOOD_LOG.replace('extent=256x192', 'extent=255x192'))[0])
checks['error line fails'] = any('diagnostic' in x for x in case(GOOD_LOG + '\nERROR: Couldn\'t present to Vulkan queue (VkResult error -5).')[0])
checks['warning line fails'] = any('diagnostic' in x for x in case(GOOD_LOG + '\nWARNING: Vulkan Debug Report: object - 0')[0])
checks['leak line fails'] = any('diagnostic' in x for x in case(GOOD_LOG + '\nWARNING: ObjectDB instances leaked at exit')[0])
checks['missing scene pass fails'] = any('scene pass' in x for x in case(without('SCENE_PASS'))[0])
loop = GOOD_LOG + ''.join('\nEGP_VK_PRESENT_TEST swapchain created=%d extent=384x256 result=0 replaces_old=1' % n for n in range(5, 9))
checks['recreation loop fails'] = any('recreations for 3 resizes' in x for x in case(loop)[0])
checks['first swap chain must be new'] = any('first swap chain' in x for x in case(GOOD_LOG.replace('replaces_old=0', 'replaces_old=1'))[0])
failed = [name for name, ok in checks.items() if not ok]
print('VULKAN_RESIZE_ORACLE_TEST %s (%d checks, %d failed%s)'
      % ('PASS' if not failed else 'FAIL', len(checks), len(failed), ': ' + ', '.join(failed) if failed else ''))
sys.exit(1 if failed else 0)
