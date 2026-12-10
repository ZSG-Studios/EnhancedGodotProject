#!/usr/bin/env python3
"""One way to compile a single C++17 file to a test program, the same on Linux and Windows.

The native-test leaves extract engine code into one source file, compile it and run it. They
name the compiler by argument and never assume one. The platform adapter here is the command
line form: ``gcc`` (g++, clang++, c++) or ``msvc`` (cl, clang-cl). The style is taken from the
compiler's file name unless given.

An MSVC-style compiler needs its usual environment (INCLUDE, LIB, PATH) from the caller; this
module does not locate a toolchain.
"""
import os
import subprocess
import sys
from pathlib import Path

STYLES = ('gcc', 'msvc')
MSVC_NAMES = ('cl', 'clang-cl')


def style_of(compiler, style=None):
    """Return the command line style for a compiler; an explicit style wins."""
    if style not in (None, 'auto'):
        if style not in STYLES:
            raise ValueError('Compiler style must be gcc or msvc')
        return style
    name = Path(str(compiler).replace('\\', '/')).name.lower()
    if name.endswith('.exe'):
        name = name[:-4]
    return 'msvc' if name in MSVC_NAMES else 'gcc'


def executable(base):
    """The program path for this platform: .exe is added on Windows."""
    base = Path(base)
    return base.with_name(base.name + '.exe') if os.name == 'nt' else base


def command(compiler, source, program, optimise=False, warnings=False, style=None):
    """The compile command for one C++17 source file. ``optimise=False`` asks for no optimisation."""
    source, program = Path(source), Path(program)
    if style_of(compiler, style) == 'msvc':
        argv = [str(compiler), '/nologo', '/std:c++17', '/EHsc']
        if not optimise:
            argv.append('/Od')
        if warnings:
            argv.append('/W4')
        return argv + [str(source), '/Fe:' + str(program), '/Fo:' + str(program.parent) + os.sep]
    argv = [str(compiler), '-std=c++17']
    if not optimise:
        argv.append('-O0')
    if warnings:
        argv += ['-Wall', '-Wextra']
    return argv + [str(source), '-o', str(program)]


def compile_cxx17(compiler, source, program, optimise=False, warnings=False, style=None):
    """Compile; return (command, completed process). Nothing is raised on a compiler error."""
    argv = command(compiler, source, program, optimise=optimise, warnings=warnings, style=style)
    return argv, subprocess.run(argv, capture_output=True, text=True)


def self_test():
    """Checks of the command forms; needs no compiler. Prints one marker line."""
    cases = [
        (style_of('g++'), 'gcc'), (style_of('/usr/bin/clang++'), 'gcc'), (style_of('c++'), 'gcc'),
        (style_of('C:\\VS\\bin\\cl.exe'), 'msvc'), (style_of('clang-cl'), 'msvc'), (style_of('CL.EXE'), 'msvc'),
        (style_of('g++', 'msvc'), 'msvc'), (style_of('cl', 'gcc'), 'gcc'), (style_of('cl', 'auto'), 'msvc'),
        (command('g++', 'a.cpp', 'a', style='gcc'), ['g++', '-std=c++17', '-O0', 'a.cpp', '-o', 'a']),
        (command('g++', 'a.cpp', 'a', optimise=True, warnings=True), ['g++', '-std=c++17', '-Wall', '-Wextra', 'a.cpp', '-o', 'a']),
        (command('cl', 'a.cpp', Path('w') / 'a.exe')[:5], ['cl', '/nologo', '/std:c++17', '/EHsc', '/Od']),
        (command('cl', 'a.cpp', Path('w') / 'a.exe', optimise=True, warnings=True)[4:],
         ['/W4', 'a.cpp', '/Fe:' + str(Path('w') / 'a.exe'), '/Fo:w' + os.sep]),
        (executable(Path('w') / 'a').name, 'a.exe' if os.name == 'nt' else 'a'),
    ]
    failed = [i for i, (got, want) in enumerate(cases) if got != want]
    try:
        style_of('g++', 'borland')
        failed.append('bad-style-accepted')
    except ValueError:
        pass
    print('NATIVE_COMPILE_TEST %s (%d cases, %d failed%s)' % ('PASS' if not failed else 'FAIL', len(cases) + 1, len(failed),
                                                              '' if not failed else ': ' + ', '.join(map(str, failed))))
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(self_test())
