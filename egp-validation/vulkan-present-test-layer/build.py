#!/usr/bin/env python3
"""Build the test-only Vulkan layer VK_LAYER_EGP_present_test and its loader manifest.

One shared library and one manifest go into --output, nothing else, so the folder can be
given to the loader as VK_ADD_IMPLICIT_LAYER_PATH. Objects and the import library go to --scratch.
The layer is compiled with the engine's warning set (egp-engine/xmake/warnings.lua), as
errors: it is new code and starts at zero.

The compiler is named by argument; an MSVC-style compiler needs its usual environment
(INCLUDE, LIB, PATH) from the caller. Prints one line: EGP_VK_PRESENT_TEST_LAYER BUILD PASS/FAIL.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = 'VK_LAYER_EGP_present_test'
# An implicit layer the loader loads only when ENABLE is set to exactly "1", and never when DISABLE is set.
# Enabled this way the loader logs no warning; VK_LOADER_LAYERS_ENABLE ("forced enabled") and
# VK_INSTANCE_LAYERS both make it warn. The loader requires disable_environment for implicit layers.
ENABLE = ('EGP_VK_PRESENT_TEST_LAYER', '1')
DISABLE = ('EGP_VK_PRESENT_TEST_LAYER_DISABLE', '1')
EXPORTS = ('vkNegotiateLoaderLayerInterfaceVersion', 'vkGetInstanceProcAddr', 'vkGetDeviceProcAddr')
# Same lists as egp-engine/xmake/warnings.lua (upstream Godot's "extra" level, without its exceptions).
GCC_WARNINGS = ['-Wall', '-Wextra', '-Wwrite-strings', '-Wshadow', '-Walloc-zero', '-Wduplicated-branches',
                '-Wduplicated-cond', '-Wstringop-overflow=4', '-Wattribute-alias=2', '-Wlogical-op',
                '-Wctor-dtor-privacy', '-Wnon-virtual-dtor', '-Wplacement-new=1', '-Wvirtual-inheritance']
MSVC_NAMES = ('cl', 'clang-cl')


def style_of(compiler, style=None):
    if style not in (None, 'auto'):
        if style not in ('gcc', 'msvc'):
            raise ValueError('Compiler style must be gcc or msvc')
        return style
    name = Path(str(compiler).replace('\\', '/')).name.lower()
    if name.endswith('.exe'):
        name = name[:-4]
    return 'msvc' if name in MSVC_NAMES else 'gcc'


def library_name(style):
    return NAME + '.dll' if style == 'msvc' else 'lib' + NAME + '.so'


def command(compiler, include, output, scratch, style):
    source = str(HERE / 'layer.cpp')
    library = Path(output) / library_name(style)
    if style == 'msvc':
        return [str(compiler), '/nologo', '/std:c++17', '/O2', '/MT', '/LD', '/W4', '/WX', '/utf-8',
                '/I' + str(include), source, '/Fe:' + str(library), '/Fo:' + str(scratch) + os.sep,
                '/link', '/WX', '/IMPLIB:' + str(Path(scratch) / (NAME + '.lib'))] + ['/EXPORT:' + e for e in EXPORTS]
    return [str(compiler), '-std=c++17', '-O2', '-shared', '-fPIC', '-fno-exceptions'] + GCC_WARNINGS + \
        ['-Werror', '-I' + str(include), source, '-o', str(library), '-Wl,--no-undefined']


def manifest(style):
    return {'file_format_version': '1.2.0',
            'layer': {'name': NAME, 'type': 'GLOBAL', 'library_path': './' + library_name(style),
                      'api_version': '1.3.0', 'implementation_version': '1',
                      'description': 'EGP test-only layer: fails or observes presents (EGP_VK_PRESENT_TEST=fail|observe)',
                      'enable_environment': {ENABLE[0]: ENABLE[1]},
                      'disable_environment': {DISABLE[0]: DISABLE[1]}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--compiler', required=True)
    parser.add_argument('--style', default='auto', choices=('auto', 'gcc', 'msvc'))
    parser.add_argument('--vulkan-include', type=Path, required=True,
                        help='folder holding vulkan/vulkan.h and vulkan/vk_layer.h (egp-engine/thirdparty/vulkan/include)')
    parser.add_argument('--output', type=Path, required=True, help='empty or missing folder: the layer folder')
    parser.add_argument('--scratch', type=Path, required=True)
    args = parser.parse_args()
    style = style_of(args.compiler, args.style)
    if not (args.vulkan_include / 'vulkan' / 'vk_layer.h').is_file():
        parser.error('--vulkan-include lacks vulkan/vk_layer.h')
    args.output.mkdir(parents=True, exist_ok=True)
    args.scratch.mkdir(parents=True, exist_ok=True)
    stray = sorted(p.name for p in args.output.iterdir() if p.name not in (library_name(style), NAME + '.json'))
    if stray:
        parser.error('--output must hold only the layer; found: ' + ', '.join(stray))
    argv = command(args.compiler, args.vulkan_include.resolve(), args.output.resolve(), args.scratch.resolve(), style)
    completed = subprocess.run(argv, capture_output=True, text=True)
    (args.scratch / 'compile.log').write_text(' '.join(argv) + '\n' + completed.stdout + completed.stderr)
    diagnostics = [line for line in (completed.stdout + completed.stderr).splitlines()
                   if 'warning' in line.lower() or 'error' in line.lower()]
    library = args.output / library_name(style)
    if completed.returncode != 0 or diagnostics or not library.is_file():
        for line in diagnostics[:20]:
            print(line)
        print('EGP_VK_PRESENT_TEST_LAYER BUILD FAIL exit=%d diagnostics=%d log=%s'
              % (completed.returncode, len(diagnostics), args.scratch / 'compile.log'))
        return 1
    manifest_path = args.output / (NAME + '.json')
    manifest_path.write_text(json.dumps(manifest(style), indent=2) + '\n')
    print('EGP_VK_PRESENT_TEST_LAYER BUILD PASS library=%s sha256=%s manifest=%s'
          % (library, hashlib.sha256(library.read_bytes()).hexdigest(), manifest_path))
    return 0


if __name__ == '__main__':
    sys.exit(main())
