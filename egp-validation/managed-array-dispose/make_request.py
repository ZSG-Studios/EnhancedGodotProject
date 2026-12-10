#!/usr/bin/env python3
"""Write the request file for run.py from one built editor bundle: a current-build run, one cohort.

It reads and hashes the files the run will read and writes one JSON file; it starts nothing but
`dotnet --version`. The request is then reviewed and its sha256 pinned by its owner before any run.
Every path given must be the physical path the run will read (no link); give the bundle exactly
where the run will find it, since the request names those paths.

A pass of the run with this request means: the 14 Array disposal cases pass on that bundle.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def physical_file(path, what):
    if not (path.is_absolute() and path.is_file() and not path.is_symlink()):
        raise ValueError('%s must be an absolute path to a real file, not a link: %s' % (what, path))
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--bundle', type=Path, required=True, help='editor bundle folder holding bundle-receipt.json')
    parser.add_argument('--probe', type=Path, required=True, help='ArrayDisposeProbe.cs of the checkout under test')
    parser.add_argument('--dotnet', type=Path, required=True, help='the dotnet executable (real path)')
    parser.add_argument('--owner', required=True, help='who reviews and pins this request')
    parser.add_argument('--api-directory', default='bin/GodotSharp/Api/Debug', help='API folder inside the bundle')
    parser.add_argument('--output', type=Path, required=True, help='request file to write; must not exist')
    args = parser.parse_args()
    try:
        if not args.output.is_absolute() or args.output.exists():
            raise ValueError('Output must be an absolute path that does not exist: %s' % args.output)
        if not args.bundle.is_absolute() or not args.bundle.is_dir() or args.bundle.is_symlink():
            raise ValueError('Bundle must be an absolute path to a real folder: %s' % args.bundle)
        probe = physical_file(args.probe, 'Probe source')
        dotnet = physical_file(args.dotnet, 'dotnet')
        receipt = physical_file(args.bundle / 'bundle-receipt.json', 'Bundle receipt')
        api = physical_file(args.bundle / args.api_directory / 'GodotSharp.dll', 'API assembly')
        feed = args.bundle / 'bin' / 'GodotSharp' / 'Tools' / 'nupkgs'
        packages = sorted(p for p in feed.glob('*.nupkg') if p.is_file() and not p.is_symlink())
        versions = {m[1] for m in (re.fullmatch(r'GodotSharp\.(.+)\.nupkg', p.name) for p in packages) if m}
        if len(versions) != 1:
            raise ValueError('Exactly one GodotSharp.<version>.nupkg expected in %s' % feed)
        version = subprocess.run([str(dotnet), '--version'], capture_output=True, text=True, timeout=120, check=True).stdout.strip()
        if not re.fullmatch(r'11\.0\.1[0-9]{2}', version):
            raise ValueError('The run accepts only SDK 11.0.1xx; this dotnet reports %s' % version)
        cohort = {
            'name': 'fixed',
            'bundle': {'root': args.bundle.as_posix(), 'receipt': {'path': receipt.as_posix(), 'sha256': sha(receipt)}},
            'expected_api_sha256': sha(api),
            'expected_exit': 0,
            'expected_failures': 0,
            'expected_failed_cases': [],
        }
        if args.api_directory != 'bin/GodotSharp/Api/Debug':
            cohort['api_directory'] = args.api_directory
        request = {
            'schema': 1,
            'kind': 'egp-array-dispose-probe',
            'owner': args.owner,
            'probe': {'path': probe.as_posix(), 'sha256': sha(probe)},
            'dotnet': {'path': dotnet.as_posix(), 'sha256': sha(dotnet)},
            'sdk_version': version,
            'feed': {'root': feed.as_posix(), 'files': [{'path': p.name, 'sha256': sha(p)} for p in packages]},
            'package_version': versions.pop(),
            'cohorts': [cohort],
        }
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print('REQUEST NOT WRITTEN: ' + str(error))
        return 2
    raw = (json.dumps(request, indent=2) + '\n').encode('utf-8')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(raw)
    print('REQUEST WRITTEN %s sha256=%s packages=%d sdk=%s' % (args.output, hashlib.sha256(raw).hexdigest(), len(packages), version))
    return 0


if __name__ == '__main__':
    sys.exit(main())
