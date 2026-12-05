"""Validate the pinned Windows SDK without pretending to run a Windows compiler."""
from pathlib import Path, PurePosixPath
import hashlib
import shutil
import struct
import tarfile


def safe_extract(archive_path, destination):
    destination = Path(destination).resolve()
    with tarfile.open(archive_path, 'r:gz') as archive:
        for member in archive.getmembers():
            name = PurePosixPath(member.name)
            if (name.is_absolute() or '..' in name.parts or '\\' in member.name
                    or ':' in member.name or not (member.isfile() or member.isdir())
                    or not (destination/member.name).resolve().is_relative_to(destination)):
                raise ValueError(f'unsafe SDK archive member: {member.name}')
        archive.extractall(destination, filter='data')


def verify_pe64(path, expected_version=None):
    data = Path(path).read_bytes()
    if len(data) < 64 or data[:2] != b'MZ':
        raise ValueError('DuckDB DLL is not a PE image')
    offset = struct.unpack_from('<I', data, 0x3c)[0]
    if offset+26 > len(data) or data[offset:offset+4] != b'PE\0\0':
        raise ValueError('DuckDB DLL PE signature missing')
    machine = struct.unpack_from('<H', data, offset+4)[0]
    magic = struct.unpack_from('<H', data, offset+24)[0]
    if machine != 0x8664 or magic != 0x20b:
        raise ValueError(f'DuckDB DLL must be AMD64 PE32+, got machine={machine:#x}, magic={magic:#x}')
    if expected_version and ('v'+expected_version).encode() not in data:
        raise ValueError(f'pinned DuckDB DLL lacks expected version token v{expected_version}')
    return {'format':'PE32+', 'machine':'AMD64', 'machine_hex':hex(machine),
            'verified_version_token':expected_version}


def verify_import_library(path):
    data = Path(path).read_bytes()
    if data[:8] != b'!<arch>\n':
        raise ValueError('DuckDB import library is not a COFF archive')
    cursor, objects = 8, 0
    while cursor < len(data):
        if cursor+60 > len(data) or data[cursor+58:cursor+60] != b'`\n':
            raise ValueError('malformed COFF archive member header')
        name = data[cursor:cursor+16].decode('ascii').strip()
        size = int(data[cursor+48:cursor+58].decode('ascii').strip())
        payload = data[cursor+60:cursor+60+size]
        if len(payload) != size:
            raise ValueError('truncated COFF archive member')
        if name not in ('/', '//', '/SYM64/'):
            if len(payload) < 20:
                raise ValueError('truncated COFF object')
            machine = struct.unpack_from('<H', payload, 6 if payload[:4] == b'\0\0\xff\xff' else 0)[0]
            if machine != 0x8664:
                raise ValueError(f'DuckDB import object must be AMD64, got {machine:#x}')
            objects += 1
        cursor += 60+size+(size % 2)
    if not objects:
        raise ValueError('DuckDB import library contains no AMD64 objects')
    return {'format':'COFF archive','machine':'AMD64','object_count':objects}


def install(snapshot, prefix, root, recipe):
    snapshot, prefix, root = Path(snapshot), Path(prefix), Path(root)
    paths={}
    for filename in ('duckdb.h','duckdb.lib','duckdb.dll'):
        candidates=list(snapshot.rglob(filename))
        if len(candidates)!=1:
            raise ValueError(f'pinned SDK expected exactly one {filename}, found {len(candidates)}')
        paths[filename]=candidates[0]
    dll = verify_pe64(paths['duckdb.dll'],recipe['version'])
    archive = verify_import_library(paths['duckdb.lib'])
    header = paths['duckdb.h'].read_text(encoding='utf-8')
    for declaration in ('duckdb_open','duckdb_query','duckdb_library_version'):
        if declaration not in header:
            raise ValueError(f'DuckDB SDK header missing {declaration}')
    license_source = root/recipe['license_source']
    license_sha = hashlib.sha256(license_source.read_bytes()).hexdigest()
    if license_sha != recipe['license_sha256']:
        raise ValueError('DuckDB retained license hash changed; coordinator review required')
    for filename, folder in [('duckdb.h','include'),('duckdb.lib','lib'),('duckdb.dll','bin')]:
        (prefix/folder).mkdir(parents=True,exist_ok=True)
        shutil.copy2(paths[filename],prefix/folder/filename)
    # Preserve additional public SDK headers from the same pinned archive.
    for path in snapshot.rglob('duckdb*.h'):
        shutil.copy2(path,prefix/'include'/path.name)
    (prefix/'licenses').mkdir(parents=True,exist_ok=True)
    shutil.copy2(license_source,prefix/'licenses/DuckDB.txt')
    return {'dll':dll,'import_library':archive,'license_source':recipe['license_source'],
            'license_sha256':license_sha,'target_platform':'windows','target_arch':'x86_64',
            'native_compiled':False,'acceptance':'pinned-sdk-bytes/architecture/header/license verified; Windows link/runtime remains owner check'}
