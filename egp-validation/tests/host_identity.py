#!/usr/bin/env python3
"""One host-identity rule for every validation runner, the same on Linux and Windows.

A build home declares itself once in a small JSON file at its root:

    {"schema": 1, "name": "Dev-Linux", "platform": "linux", "root": "/work", "owner": "devbuild"}

A runner is given that file with ``--host <file>`` and calls ``admit(host_file, paths)``.
Four checks, identical on both platforms:

1. declared host   the file is well formed and names the platform this process runs on;
2. root            the file itself and every given path lie under ``root``, with no link in any path;
3. owner           the current user is ``owner``;
4. local disk      ``root`` is on a local filesystem, not a network or host-shared one.

The platform adapter is the two functions ``current_user`` and ``filesystem``; nothing else
differs. No environment variable takes part, so a child given the same file reaches the same
answer as its parent.

What the rule does and does not cover:

- Tool paths (dotnet, a compiler, Python) are outside the root and are not checked here; only
  the source, data and output paths handed to ``admit`` are. A runner that pins a tool does so
  by hash.
- A link is refused in a given path or in any of its parents, not somewhere beneath a given
  folder. A folder that contains links passes; handing in one of those links does not.
- A volume or virtual disk mounted into a container counts as a local disk (for example ext4
  on Linux, a fixed drive on Windows); network and host-shared filesystems do not.

One home has one owner: the unprivileged account that both builds and tests there.
"""
import argparse
import json
import os
import sys
from pathlib import Path

FIELDS = {'schema', 'name', 'platform', 'root', 'owner'}
PLATFORMS = ('linux', 'windows')
# Filesystems that are another machine's or the host's, by type name or prefix.
REMOTE_TYPES = ('nfs', 'cifs', 'smb', '9p', 'drvfs', 'fuse.', 'virtiofs', 'ceph', 'glusterfs', 'afs', 'lustre', 'vboxsf')


class HostRefused(ValueError):
    """The host, user or a path is not the declared one."""


def require(value, message):
    if not value:
        raise HostRefused(message)


def platform_name():
    if os.name == 'nt':
        return 'windows'
    return 'linux' if sys.platform == 'linux' else sys.platform


# --- platform adapter: current user -------------------------------------------------------

def current_user():
    """The account this process runs as, asked from the system, not from the environment."""
    if os.name == 'nt':
        import ctypes
        size = ctypes.c_ulong(257)
        buffer = ctypes.create_unicode_buffer(size.value)
        require(ctypes.windll.advapi32.GetUserNameW(buffer, ctypes.byref(size)), 'Current Windows user unknown')
        return buffer.value
    import pwd
    return pwd.getpwuid(os.getuid()).pw_name


# --- platform adapter: filesystem of a path -----------------------------------------------

def filesystem(path):
    """Return (kind, local) for the filesystem holding path."""
    if os.name == 'nt':
        import ctypes
        drive = os.path.splitdrive(str(path))[0]
        require(len(drive) == 2 and drive[1] == ':', 'Drive-letter path required: ' + str(path))
        kind = ctypes.windll.kernel32.GetDriveTypeW(drive + '\\')
        names = {0: 'unknown', 1: 'no-root', 2: 'removable', 3: 'fixed', 4: 'remote', 5: 'cdrom', 6: 'ramdisk'}
        return names.get(kind, str(kind)), kind == 3
    best = None
    for line in Path('/proc/self/mountinfo').read_text(encoding='utf-8', errors='replace').splitlines():
        before, _, after = line.partition(' - ')
        mount = Path(_unescape(before.split()[4]))
        if path == mount or mount in path.parents:
            if best is None or len(mount.parts) >= len(best[0].parts):
                best = (mount, after.split()[0])
    require(best is not None, 'No mount covers ' + str(path))
    kind = best[1].lower()
    return kind, not any(kind == t or kind.startswith(t) for t in REMOTE_TYPES)


def _unescape(text):
    out, i = [], 0
    while i < len(text):
        if text[i] == '\\' and text[i + 1:i + 4].isdigit():
            out.append(chr(int(text[i + 1:i + 4], 8)))
            i += 4
        else:
            out.append(text[i])
            i += 1
    return ''.join(out)


# --- shared rule ---------------------------------------------------------------------------

def _is_link(path):
    if path.is_symlink():
        return True
    junction = getattr(path, 'is_junction', None)  # Windows directory junctions, Python 3.12+.
    return bool(junction and junction())


def physical(path):
    """Absolute path with no link in it; the nearest existing ancestors are checked."""
    p = Path(path)
    require(p.is_absolute(), 'Absolute path required: ' + str(path))
    for q in (p, *p.parents):
        require(not _is_link(q), 'Linked path refused: ' + str(q))
    return p.resolve()


def _same(a, b):
    return a.lower() == b.lower() if os.name == 'nt' else a == b


def read_host(host_file):
    host_file = physical(host_file)
    require(host_file.is_file(), 'Host file absent: ' + str(host_file))
    try:
        host = json.loads(host_file.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise HostRefused('Host file unreadable: ' + str(error))
    require(isinstance(host, dict) and set(host) == FIELDS, 'Host file needs exactly: ' + ', '.join(sorted(FIELDS)))
    require(type(host['schema']) is int and host['schema'] == 1, 'Unknown host schema')
    require(all(isinstance(host[k], str) and host[k] for k in ('name', 'platform', 'root', 'owner')), 'Host fields must be nonempty text')
    require(host['platform'] in PLATFORMS, 'Host platform must be linux or windows')
    return host_file, host


def admit(host_file, paths=()):
    """Check this process against the declared host; return the facts, or raise HostRefused."""
    host_file, host = read_host(host_file)
    require(host['platform'] == platform_name(), 'Host is declared for ' + host['platform'] + ', this is ' + platform_name())
    root = physical(host['root'])
    require(root.is_dir(), 'Host root absent: ' + str(root))
    require(host_file.is_relative_to(root), 'Host file must lie under its own root')
    checked = []
    for path in paths:
        p = physical(path)
        require(p.is_relative_to(root), 'Outside the host root: ' + str(p))
        checked.append(str(p))
    user = current_user()
    require(_same(user, host['owner']), 'Run as ' + host['owner'] + ', not ' + user)
    kind, local = filesystem(root)
    require(local, 'Host root is on a ' + kind + ' filesystem, a local disk is required')
    return dict(schema=1, name=host['name'], platform=host['platform'], root=str(root), owner=host['owner'],
                user=user, filesystem=kind, host_file=str(host_file), paths=checked)


def main():
    parser = argparse.ArgumentParser(description='Check this process against a declared build host.')
    parser.add_argument('--host', type=Path, required=True, help='the host.json of this build home')
    parser.add_argument('paths', nargs='*', type=Path, help='paths that must lie under the host root')
    args = parser.parse_args()
    try:
        facts = admit(args.host, args.paths)
    except HostRefused as error:
        print('HOST REFUSED: ' + str(error))
        return 1
    print('HOST OK: %(name)s %(platform)s root=%(root)s user=%(user)s filesystem=%(filesystem)s' % facts)
    return 0


if __name__ == '__main__':
    sys.exit(main())
