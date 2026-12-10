#!/usr/bin/env python3
"""Shared steps for the small headless C# project checks (quit-crash-check, new-project-check,
box-default-physics).

One copy for Linux and Windows. A check copies its project into a new output folder, builds it
offline against the editor bundle's packages, and starts the editor headless with the dummy
renderer and audio: no window, no network. Every start has a time limit and is stopped with its
whole process tree when it runs over. A check that names addons installs them from the built
addon prefix (``--addon-prefix``, its ``addons/<name>`` folders), the way a user adds them to a
project. Results go to ``summary.txt`` (one line per result, one
marker line) and, for a failure, at most 20 deciding lines in ``logs/<name>.fail.txt``.
"""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from xml.sax.saxutils import quoteattr

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_identity
import process_group

HEADLESS = ['--headless', '--rendering-method', 'dummy', '--rendering-driver', 'dummy', '--audio-driver', 'Dummy']
TIMED_OUT = 124


def arguments(description, repeats, extra=None):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--editor', type=Path, required=True, help='editor binary of the bundle under test')
    parser.add_argument('--feed', type=Path, required=True, help='the bundle folder holding the Godot .nupkg files')
    parser.add_argument('--dotnet', type=Path, required=True, help='the dotnet executable to build with')
    parser.add_argument('--output', type=Path, required=True, help='new folder for the project copy, logs and summary')
    parser.add_argument('--host', type=Path, required=True, help='host.json of this build home')
    parser.add_argument('--repeats', type=int, default=repeats)
    parser.add_argument('--addon-prefix', type=Path, help='built addon prefix whose addons/ folder holds gde_box2d, gde_box3d, ...')
    if extra:
        extra(parser)
    return parser.parse_args()


class Check:
    def __init__(self, name, marker, args, source, files, offline_proxy=False, addons=()):
        self.name, self.marker, self.args = name, marker, args
        for path in (args.editor, args.feed, args.dotnet, args.output):
            if not path.is_absolute():
                raise ValueError('Absolute path required: ' + str(path))
        if not args.editor.is_file() or not args.dotnet.is_file() or not args.feed.is_dir():
            raise ValueError('Editor, dotnet and package folder must exist')
        if args.repeats < 1:
            raise ValueError('At least one repeat required')
        prefix = getattr(args, 'addon_prefix', None)
        if addons and prefix is None:
            raise ValueError('--addon-prefix required: this check installs ' + ', '.join(addons))
        if prefix is not None and (not prefix.is_absolute() or not (prefix / 'addons').is_dir()):
            raise ValueError('Addon prefix must be an absolute folder with an addons/ folder: ' + str(prefix))
        if prefix is not None and any(not (prefix / 'addons' / a).is_dir() for a in addons):
            raise ValueError('Addon prefix lacks one of: ' + ', '.join(addons))
        if args.output.exists():
            raise ValueError('Output folder exists; give a new one')
        host_identity.admit(args.host, [args.output])
        self.out = args.output
        self.project = self.out / 'project'
        self.logs = self.out / 'logs'
        self.project.mkdir(parents=True)
        self.logs.mkdir()
        for name_ in files:
            shutil.copyfile(source / name_, self.project / name_)
        for addon in addons:
            shutil.copytree(prefix / 'addons' / addon, self.project / 'addons' / addon)
        fallback = '<fallbackPackageFolders><clear /></fallbackPackageFolders>' if offline_proxy else ''
        (self.project / 'NuGet.Config').write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n<configuration><packageSources><clear />'
            '<add key="egp-bundle" value=%s /></packageSources>%s</configuration>\n' % (quoteattr(str(args.feed)), fallback),
            encoding='utf-8')
        dotnet_root = str(args.dotnet.parent)
        self.env = dict(os.environ, DOTNET_ROOT=dotnet_root, DOTNET_MULTILEVEL_LOOKUP='0',
                        PATH=dotnet_root + os.pathsep + os.environ.get('PATH', ''),
                        NUGET_PACKAGES=str(self.out / 'nuget'), DOTNET_CLI_HOME=str(self.out / 'dotnet-home'),
                        DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', GODOT_SILENCE_ROOT_WARNING='1',
                        MSBUILDDISABLENODEREUSE='1', DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1')
        if offline_proxy:
            # Every HTTP(S) request from dotnet goes to a dead local port: a package that is not
            # in the bundle makes the restore fail instead of reaching a public feed.
            for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
                self.env[key] = 'http://127.0.0.1:9'
            self.env['NO_PROXY'] = self.env['no_proxy'] = ''
        digest = hashlib.sha256(args.editor.read_bytes()).hexdigest()
        self.say('check %s date=%s repeats=%d' % (name, time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), args.repeats))
        self.say('editor %s sha256=%s' % (args.editor, digest))
        for addon in addons:
            files_ = sorted(p for p in (self.project / 'addons' / addon).rglob('*') if p.is_file())
            tree = hashlib.sha256(b''.join(p.relative_to(self.project).as_posix().encode() + b'\0' + hashlib.sha256(p.read_bytes()).digest() for p in files_)).hexdigest()
            self.say('addon %s files=%d tree_sha256=%s' % (addon, len(files_), tree))

    def say(self, line):
        print(line, flush=True)
        with open(self.out / 'summary.txt', 'a', encoding='utf-8') as stream:
            stream.write(line + '\n')

    def run(self, label, argv, timeout):
        """Run to the end or to the time limit. Returns (exit code, log path); 124 means timed out."""
        log = self.logs / (label + '.log')
        with open(log, 'wb') as stream:
            child = process_group.start([str(x) for x in argv], cwd=self.project, env=self.env, stdout=stream, stderr=subprocess.STDOUT)
            try:
                code = child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                process_group.stop(child)
                child.wait()
                code = TIMED_OUT
            finally:
                process_group.release(child)
        return code, log

    def dotnet(self, label, *argv, timeout=900):
        return self.run(label, [self.args.dotnet, *argv], timeout)

    def editor(self, label, *argv, timeout=300):
        return self.run(label, [self.args.editor, *HEADLESS, '--path', self.project, *argv], timeout)

    def fail_file(self, label, first_line, log, pattern, limit=19):
        """Write the deciding lines of a failure once; later failures of the same label keep the first."""
        target = self.logs / (label + '.fail.txt')
        if target.exists():
            return target
        lines = [first_line] if first_line else []
        lines += [x for x in read(log).splitlines() if re.search(pattern, x)][:limit]
        target.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return target

    def finish(self, ok, detail):
        self.say('%s %s (%s)' % (self.marker, 'PASS' if ok else 'FAIL', detail))
        return 0 if ok else 1


def read(path):
    return Path(path).read_text(encoding='utf-8', errors='replace')


def count(path, pattern):
    return sum(1 for line in read(path).splitlines() if re.search(pattern, line))


def main(body, description, repeats, extra=None):
    """Run a check body; a refused host or bad argument prints one line and exits 2."""
    try:
        return body(arguments(description, repeats, extra))
    except (host_identity.HostRefused, ValueError, OSError) as error:
        print('CHECK NOT STARTED: ' + str(error))
        return 2
