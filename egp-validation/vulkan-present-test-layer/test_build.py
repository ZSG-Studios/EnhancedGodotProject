#!/usr/bin/env python3
"""Checks of build.py that need no compiler. Prints one line: EGP_VK_PRESENT_TEST_LAYER_TEST PASS/FAIL."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402

source = Path(build.__file__).resolve().parent / 'layer.cpp'
text = source.read_text(encoding='utf-8')
gcc = build.command('g++', '/inc', '/out', '/tmp/s', 'gcc')
msvc = build.command('cl', 'C:/inc', 'C:/out', 'C:/s', 'msvc')
checks = {
    'style gcc': build.style_of('/usr/bin/g++') == 'gcc',
    'style cl': build.style_of('C:\\VS\\cl.exe') == 'msvc',
    'style explicit': build.style_of('g++', 'msvc') == 'msvc',
    'gcc shared and warnings as errors': all(f in gcc for f in ('-shared', '-fPIC', '-Wall', '-Wextra', '-Werror')),
    'gcc output name': gcc[gcc.index('-o') + 1] == str(Path('/out') / 'libVK_LAYER_EGP_present_test.so'),
    'msvc dll and warnings as errors': all(f in msvc for f in ('/LD', '/W4', '/WX', '/MT')),
    'msvc exports': all('/EXPORT:' + e in msvc for e in build.EXPORTS),
    'msvc exports after /link': msvc.index('/link') < min(msvc.index('/EXPORT:' + e) for e in build.EXPORTS),
    'manifest path windows': build.manifest('msvc')['layer']['library_path'] == './VK_LAYER_EGP_present_test.dll',
    'manifest path linux': build.manifest('gcc')['layer']['library_path'] == './libVK_LAYER_EGP_present_test.so',
    'manifest name': build.manifest('gcc')['layer']['name'] == build.NAME,
    'manifest is json': json.loads(json.dumps(build.manifest('gcc')))['file_format_version'] == '1.2.0',
    'implicit: enabled by its own variable': build.manifest('msvc')['layer']['enable_environment'] == {'EGP_VK_PRESENT_TEST_LAYER': '1'},
    'implicit: disable variable present': build.manifest('gcc')['layer']['disable_environment'] == {'EGP_VK_PRESENT_TEST_LAYER_DISABLE': '1'},
    'no forced enable anywhere': all('VK_LOADER_LAYERS_ENABLE=' not in (Path(build.__file__).resolve().parent / f).read_text(encoding='utf-8')
                                     for f in ('README.md', 'layer.cpp', 'build.py')),
    'warning list matches engine': all(w in (Path(build.__file__).resolve().parents[2] / 'egp-engine/xmake/warnings.lua').read_text()
                                       for w in build.GCC_WARNINGS)
    if (Path(build.__file__).resolve().parents[2] / 'egp-engine/xmake/warnings.lua').is_file() else True,
    'source defines the three exports': all(e + '(' in text for e in build.EXPORTS),
    'source default mode is observe': 'strcmp(value, "fail") == 0) ? Mode::FAIL : Mode::OBSERVE' in text,
    'getenv only behind the helper': text.count('getenv(') == 1 and '_dupenv_s(' in text and 'CRT_SECURE_NO_WARNINGS' not in text,
}
try:
    build.style_of('g++', 'borland')
    checks['bad style refused'] = False
except ValueError:
    checks['bad style refused'] = True
failed = [name for name, ok in checks.items() if not ok]
print('EGP_VK_PRESENT_TEST_LAYER_TEST %s (%d checks, %d failed%s)'
      % ('PASS' if not failed else 'FAIL', len(checks), len(failed), ': ' + ', '.join(failed) if failed else ''))
sys.exit(1 if failed else 0)
