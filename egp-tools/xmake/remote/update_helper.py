#!/usr/bin/env python3
"""Download-only server updater. Public API: run_update(action, manifest, sha256, ...)."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit
import uuid

ROOT = 'C:/DevBuild/egp/update-staging'
METADATA = 'https://googlechromelabs.github.io/chrome-for-testing/last-known-good-versions.json'
ORIGIN = 'https://storage.googleapis.com'
DOTNET_ORIGIN = 'https://builds.dotnet.microsoft.com'
DOTNET_METADATA = DOTNET_ORIGIN + '/dotnet/release-metadata/11.0/releases.json'


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def digest(path, algorithm='sha256'):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def validate_manifest(manifest):
    if manifest.get('schema') != 1 or set(manifest) != {'schema', 'packages'}:
        raise ValueError('Manifest schema/fields')
    if not isinstance(manifest['packages'], list) or not manifest['packages']:
        raise ValueError('Packages required')
    ids = set()
    for p in manifest['packages']:
        required = {'id', 'version', 'platform', 'url', 'officialOrigin', 'size', 'provenance'}
        if not required <= set(p) or set(p) - required - {'expectedSHA256', 'expectedSHA512', 'existingArchive', 'existingWSLArchive'}:
            raise ValueError('Package fields')
        if p['id'] in ids or not re.fullmatch(r'[a-z0-9-]+', p['id']):
            raise ValueError('Package identity')
        ids.add(p['id'])
        if p['id'] == 'swiftshader-chrome-for-testing':
            if p['platform'] != 'windows-x64' or p['version'] != '158.0.8127.107':
                raise ValueError('Exact authorized Google pin required')
            origin = ORIGIN
            expected_url = ORIGIN + '/chrome-for-testing-public/158.0.8127.107/win64/chrome-win64.zip'
        elif p['id'] in ('dotnet-sdk-windows-x64', 'dotnet-sdk-linux-x64',
                          'dotnet-runtime-windows-x64', 'dotnet-runtime-linux-x64'):
            role = 'sdk' if p['id'].startswith('dotnet-sdk-') else 'runtime'
            platform = 'windows-x64' if '-windows-' in p['id'] else 'linux-x64'
            version = '11.0.100' if role == 'sdk' else '11.0.0'
            if p['version'] != version or p['platform'] != platform:
                raise ValueError('Exact CLR11 SDK/runtime pin required')
            rid, suffix = ('win-x64', 'zip') if platform == 'windows-x64' else ('linux-x64', 'tar.gz')
            origin = DOTNET_ORIGIN
            expected_url = origin + '/dotnet/' + ('Sdk' if role == 'sdk' else 'Runtime') + '/' + version + '/dotnet-' + role + '-' + version + '-' + rid + '.' + suffix
        else:
            raise ValueError('Unsupported package family')
        if p['officialOrigin'] != origin or p['url'] != expected_url:
            raise ValueError('Official HTTPS origin/path mismatch')
        if 'existingArchive' in p and (not isinstance(p['existingArchive'], str) or not p['existingArchive']):
            raise ValueError('Explicit existing cache path required')
        if 'existingWSLArchive' in p:
            bridge = p['existingWSLArchive']
            if p['id'] != 'dotnet-sdk-linux-x64' or not isinstance(bridge, dict) or set(bridge) != {'distro', 'user', 'path'}:
                raise ValueError('Only pinned Linux SDK cache bridge supported')
            expected_path = '/srv/devbuild/egp/cache/downloads/dotnet-sdk-11.0.100-linux-x64.' + p.get('expectedSHA512', '') + '.tar.gz'
            if bridge != {'distro': 'DevBuild-Fedora-45', 'user': 'devbuild', 'path': expected_path}:
                raise ValueError('Exact provisioned Fedora/cache path required')
            if 'existingArchive' in p:
                raise ValueError('Ambiguous archive sources')
        if type(p['size']) is not int or p['size'] <= 0 or not isinstance(p['provenance'], str) or not p['provenance']:
            raise ValueError('Size/provenance required')
        if not any(k in p for k in ('expectedSHA256', 'expectedSHA512')):
            raise ValueError('Expected SHA256/512 required')
        for key, length in (('expectedSHA256', 64), ('expectedSHA512', 128)):
            if key in p and not re.fullmatch('[0-9a-f]{' + str(length) + '}', p[key]):
                raise ValueError('Invalid expected digest')
    return manifest


def load_manifest(path, expected):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('Manifest SHA256 mismatch')
    return validate_manifest(json.loads(raw))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('Redirect rejected; review official origin first')


def fetch(url):
    if urlsplit(url).scheme != 'https':
        raise ValueError('HTTPS required')
    return urllib.request.build_opener(NoRedirect).open(
        urllib.request.Request(url, headers={'User-Agent': 'EGP-download-only/1'}), timeout=30)


def verify_payload(path, p):
    if Path(path).stat().st_size != p['size']:
        raise ValueError('Payload size mismatch')
    hashes = {}
    for key, algo in (('expectedSHA256', 'sha256'), ('expectedSHA512', 'sha512')):
        if key in p:
            hashes[algo] = digest(path, algo)
            if hashes[algo] != p[key]:
                raise ValueError('Payload digest mismatch')
    return hashes


def verified_stage(p, root, manifest_sha):
    """Read-only stage lookup. Corruption/provenance divergence fails; never redownload."""
    algo = 'sha256' if 'expectedSHA256' in p else 'sha512'
    expected = p['expectedSHA256' if algo == 'sha256' else 'expectedSHA512']
    target = Path(root) / 'objects' / algo / expected
    if not target.exists():
        return None
    hashes = verify_payload(target / 'payload', p)
    prior = json.loads((target / 'provenance.json').read_bytes())
    if prior['package'] != p or prior['hashes'] != hashes or not isinstance(prior.get('source'), dict):
        raise ValueError('Existing stage provenance mismatch')
    return {'package': p, 'manifestSHA256': manifest_sha, 'hashes': hashes,
            'path': str(target / 'payload'), 'provenanceSHA256': digest(target / 'provenance.json'),
            'acquisition': {'kind': 'verified-stage', 'originalSource': prior['source']},
            'reused': True, 'applied': False}


def stream_wsl_archive(bridge, p, payload):
    """Read a pinned ext4 cache file through WSL binary stdout; never download/install."""
    source_code = r"""
import hashlib,json,os,stat,sys
path,expected_size,expected_hash=sys.argv[1:]
try:
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
except FileNotFoundError:
    sys.exit(44)
with os.fdopen(fd,'rb') as source:
    before=os.fstat(source.fileno())
    if not stat.S_ISREG(before.st_mode) or before.st_size!=int(expected_size):
        raise ValueError('WSL source type/size mismatch')
    hasher=hashlib.sha512(); count=0
    while chunk:=source.read(1024*1024):
        count+=len(chunk)
        if count>int(expected_size): raise ValueError('WSL source grew')
        hasher.update(chunk); sys.stdout.buffer.write(chunk)
    sys.stdout.buffer.flush()
    after=os.fstat(source.fileno())
    identity=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
    if identity(before)!=identity(after) or count!=int(expected_size) or hasher.hexdigest()!=expected_hash:
        raise ValueError('WSL source changed/digest mismatch')
    print(json.dumps({'pid':os.getpid(),'path':path,'size':count,'sha512':hasher.hexdigest(),
        'sourceIdentity':identity(after)}),file=sys.stderr)
"""
    argv = ['wsl.exe', '--distribution', bridge['distro'], '--user', bridge['user'],
            '--exec', 'python3', '-B', '-c', source_code, bridge['path'], str(p['size']), p['expectedSHA512']]
    with payload.open('xb') as out:
        result = subprocess.run(argv, stdout=out, stderr=subprocess.PIPE, timeout=600)
        out.flush()
        os.fsync(out.fileno())
    if result.returncode == 44:
        raise FileNotFoundError('Pinned Fedora archive missing: ' + bridge['path'])
    if result.returncode:
        raise ValueError('WSL source stream failed: ' + result.stderr.decode('utf-8', errors='replace'))
    source = json.loads(result.stderr.decode('utf-8'))
    if source['path'] != bridge['path'] or source['size'] != p['size'] or source['sha512'] != p['expectedSHA512']:
        raise ValueError('WSL stream receipt mismatch')
    return {'kind': 'verified-wsl-stream', 'bridge': bridge, 'receipt': source,
            'downloaded': False, 'sourceReadOnly': True}


def stage_package(p, root, manifest_sha, existing=None, existing_wsl=None):
    """Copy/download into an unpublished directory; verify; rename atomically, no replace."""
    algo = 'sha256' if 'expectedSHA256' in p else 'sha512'
    expected = p['expectedSHA256' if algo == 'sha256' else 'expectedSHA512']
    parent = Path(root) / 'objects' / algo
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / expected
    prior = verified_stage(p, root, manifest_sha)
    if prior is not None:
        return prior
    temporary = Path(tempfile.mkdtemp(prefix='.partial-', dir=parent))
    try:
        payload = temporary / 'payload'
        if existing_wsl:
            source_record = stream_wsl_archive(existing_wsl, p, payload)
        elif existing:
            # No install/extraction, no writes to existing archive or active toolchain.
            with open(existing, 'rb') as source, payload.open('xb') as out:
                shutil.copyfileobj(source, out, 1024 * 1024)
                out.flush()
                os.fsync(out.fileno())
            source_record = {'kind': 'existing-archive', 'path': str(existing),
                             'originVerification': 'manifest URL claim; original transfer not independently captured'}
        else:
            with fetch(p['url']) as source, payload.open('xb') as out:
                if source.geturl() != p['url']:
                    raise ValueError('Origin changed')
                total = 0
                while chunk := source.read(1024 * 1024):
                    total += len(chunk)
                    if total > p['size']:
                        raise ValueError('Download exceeds pinned size')
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
            source_record = {'kind': 'https-download', 'url': p['url'], 'redirects': False}
        hashes = verify_payload(payload, p)
        # Object provenance records the full pinned package, not just a filename/hash.
        binding = {'package': p, 'hashes': hashes, 'source': source_record}
        (temporary / 'provenance.json').write_bytes(canonical(binding))
        reused = False
        if target.exists():
            verify_payload(target / 'payload', p)
            prior = json.loads((target / 'provenance.json').read_bytes())
            if prior['package'] != p or prior['hashes'] != hashes:
                raise ValueError('Existing stage provenance mismatch')
            reused = True
        else:
            # Windows rename fails if another writer published this digest. No overwrite/retry.
            temporary.rename(target)
        return {'package': p, 'manifestSHA256': manifest_sha, 'hashes': hashes,
                'path': str(target / 'payload'), 'provenanceSHA256': digest(target / 'provenance.json'),
                'acquisition': source_record, 'reused': reused, 'applied': False}
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def installed_inventory():
    # Read-only filesystem inventory: no executable probes, compiler or package manager.
    hosts = ['C:/EGPFull20261207/secondary/dotnet11/windows-toolchain/cache02/sdk',
             'C:/DevBuild/egp/tools/dotnet', 'C:/Program Files/dotnet']
    dotnet = []
    for host in hosts:
        h = Path(host)
        if h.exists():
            dotnet.append({'path': host, 'sdkDirectories': sorted(x.name for x in (h / 'sdk').glob('*') if x.is_dir()),
                           'runtimeDirectories': sorted(x.name for x in (h / 'shared/Microsoft.NETCore.App').glob('*') if x.is_dir())})
    driver = Path('C:/DevBuild/egp/tools/software-vulkan/158.0.8127.107/vk_swiftshader.dll')
    return {'method': 'read-only directories/hashes; directory labels are not executable qualification',
            'python': {'version': sys.version, 'executable': sys.executable}, 'dotnet': dotnet,
            'swiftshader': {'path': str(driver), 'present': driver.is_file(),
                           'sha256': digest(driver) if driver.is_file() else None,
                           'versionDirectory': '158.0.8127.107'}}


def worker(request):
    if os.name != 'nt' or os.environ.get('COMPUTERNAME', '').lower() != 'dev-server-win':
        raise ValueError('Worker requires native Windows dev-server')
    manifest = validate_manifest(request['manifest'])
    if hashlib.sha256(canonical(manifest)).hexdigest() != request['canonicalManifestSHA256']:
        raise ValueError('Transport manifest mismatch')
    action = request['action']
    receipt = {'schema': 1, 'action': action, 'host': 'dev-server', 'pid': os.getpid(),
               'time': time.time(), 'manifestSHA256': request['manifestSHA256'],
               'canonicalManifestSHA256': request['canonicalManifestSHA256'],
               'helperSHA256': digest(__file__), 'pinnedPackages': manifest['packages'],
               'applied': False, 'installed': installed_inventory()}
    if action == 'update-check':
        receipt['lastVerifiedStage'] = []
        for package in manifest['packages']:
            try:
                prior = verified_stage(package, ROOT, request['manifestSHA256'])
                receipt['lastVerifiedStage'].append({'packageId': package['id'],
                    'status': 'verified' if prior else 'missing', 'stage': prior})
            except (OSError, ValueError, KeyError) as error:
                receipt['lastVerifiedStage'].append({'packageId': package['id'],
                    'status': 'invalid', 'error': str(error)})
        try:
            with fetch(METADATA) as response:
                raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ValueError('Metadata exceeds limit')
            metadata = json.loads(raw)
            receipt['available'] = {'url': METADATA, 'sha256': hashlib.sha256(raw).hexdigest(),
                                    'status': 'observed', 'channels': metadata['channels'],
                                    'timestamp': metadata.get('timestamp'), 'selectsPackage': False}
        except Exception as error:
            receipt['available'] = {'url': METADATA, 'status': 'unavailable', 'error': str(error)}
        if any(p['id'].startswith('dotnet-') for p in manifest['packages']):
            try:
                with fetch(DOTNET_METADATA) as response:
                    raw = response.read(4 * 1024 * 1024 + 1)
                if len(raw) > 4 * 1024 * 1024:
                    raise ValueError('Dotnet metadata exceeds limit')
                meta = json.loads(raw)
                files = []
                for release in meta.get('releases', []):
                    for component in [release.get('runtime', {}), release.get('sdk', {}), *release.get('sdks', [])]:
                        files.extend(component.get('files', []))
                pinned = []
                for package in manifest['packages']:
                    if not package['id'].startswith('dotnet-'):
                        continue
                    matches = [f for f in files if f.get('url') == package['url']]
                    matched = any(f.get('hash', '').lower() == package.get('expectedSHA512') for f in matches)
                    pinned.append({'packageId': package['id'], 'status': 'matched' if matched else 'not-matched'})
                receipt['availableToolchains'] = {'dotnet': {'status': 'observed', 'url': DOTNET_METADATA,
                    'sha256': hashlib.sha256(raw).hexdigest(), 'latestSDK': meta.get('latest-sdk'),
                    'latestRuntime': meta.get('latest-runtime'), 'channel': meta.get('channel-version'),
                    'pinnedArtifacts': pinned, 'selectsPackage': False}}
            except Exception as error:
                receipt['availableToolchains'] = {'dotnet': {'status': 'unavailable', 'url': DOTNET_METADATA, 'error': str(error)}}
    elif action == 'update-stage':
        receipt['staged'] = []
        for package in manifest['packages']:
            # Automatic path: never fetch a large archive because a cache is absent.
            prior = verified_stage(package, ROOT, request['manifestSHA256'])
            if prior is not None:
                prior['status'] = 'verified'
                receipt['staged'].append(prior)
                continue
            existing = package.get('existingArchive')
            if package['id'] == 'swiftshader-chrome-for-testing' and request.get('existingArchive'):
                existing = request['existingArchive']
            bridge = package.get('existingWSLArchive')
            if not bridge and (not existing or not Path(existing).is_file()):
                receipt['staged'].append({'package': package, 'status': 'missing-known-path',
                    'knownPath': existing, 'downloaded': False, 'applied': False})
                continue
            try:
                staged = stage_package(package, ROOT, request['manifestSHA256'], existing, bridge)
            except FileNotFoundError:
                receipt['staged'].append({'package': package, 'status': 'missing-known-path',
                    'knownPath': bridge['path'] if bridge else existing, 'downloaded': False, 'applied': False})
                continue
            staged['status'] = 'verified'
            receipt['staged'].append(staged)
    else:
        raise ValueError('Only update-check/update-stage supported')
    return receipt


def ps(script, config):
    prelude = "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
    encoded = base64.b64encode((prelude + script).encode('utf-16le')).decode()
    return subprocess.run(['ssh', '-n', '-F', str(config), '-o', 'BatchMode=yes', '-o',
                           'StrictHostKeyChecking=yes', 'dev-server',
                           'powershell -NoProfile -NonInteractive -EncodedCommand ' + encoded],
                          capture_output=True, text=True, timeout=600)


def quote(value):
    return "'" + value.replace("'", "''") + "'"


def run_update(action, manifest_path, manifest_sha256, *, ssh_config=None, existing_archive=None):
    """Local integration API; returns receipt, raises on transport/verification failure."""
    if action not in ('update-check', 'update-stage'):
        raise ValueError('Unsupported action')
    manifest = load_manifest(manifest_path, manifest_sha256)
    config = Path(ssh_config or Path.home() / '.ssh/dev-server/ssh_config').expanduser().resolve()
    if not config.is_file():
        raise ValueError('Existing SSH config required')
    request = {'action': action, 'manifest': manifest, 'manifestSHA256': manifest_sha256,
               'canonicalManifestSHA256': hashlib.sha256(canonical(manifest)).hexdigest(),
               'existingArchive': existing_archive}
    helper = Path(__file__).resolve()
    helper_sha = digest(helper)
    remote = ROOT + '/controls/' + uuid.uuid4().hex
    control_phase = 'NAMESPACE_CREATE'
    worker_submission_attempted = False
    control_returncode = None
    try:
        result = ps('New-Item -ItemType Directory -Path ' + quote(remote) + ' -ErrorAction Stop | Out-Null', config)
        control_returncode = result.returncode
        if result.returncode:
            raise RuntimeError(result.stderr)
        control_phase, control_returncode = 'HELPER_UPLOAD', None
        copied = subprocess.run(['scp', '-F', str(config), '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
                                 str(helper), 'dev-server:' + remote + '/update_helper.py'], capture_output=True, text=True, timeout=60)
        control_returncode = copied.returncode
        if copied.returncode:
            raise RuntimeError(copied.stderr)
        control_phase, control_returncode = 'REQUEST_UPLOAD', None
        request_raw = canonical(request)
        request_sha = hashlib.sha256(request_raw).hexdigest()
        with tempfile.TemporaryDirectory(prefix='egp-update-control-') as folder:
            local_request = Path(folder) / 'request.json'
            local_request.write_bytes(request_raw)
            copied = subprocess.run(['scp', '-F', str(config), '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
                str(local_request), 'dev-server:' + remote + '/request.json'], capture_output=True, text=True, timeout=60)
            control_returncode = copied.returncode
            if copied.returncode:
                raise RuntimeError(copied.stderr)

        control_phase, control_returncode = 'WORKER_DISPATCH', None
        script = ('if((Get-FileHash -LiteralPath ' + quote(remote + '/update_helper.py') +
                  ' -Algorithm SHA256).Hash.ToLowerInvariant() -ne ' + quote(helper_sha) +
                  "){throw 'Helper hash mismatch'}; & 'C:/EGPTools/python/python.exe' -B " +
                  quote(remote + '/update_helper.py') + ' --worker-file ' + quote(remote + '/request.json') + '; exit $LASTEXITCODE')
        script = ('if((Get-FileHash -LiteralPath ' + quote(remote + '/request.json') +
                  ' -Algorithm SHA256).Hash.ToLowerInvariant() -ne ' + quote(request_sha) +
                  "){throw 'Request hash mismatch'}; " + script)
        worker_submission_attempted = True
        result = ps(script, config)
        control_returncode = result.returncode
        if result.returncode:
            raise RuntimeError(result.stderr + result.stdout)
        control_phase = 'WORKER_RECEIPT'
        receipt = json.loads(result.stdout.lstrip('\ufeff'))
        if (receipt['manifestSHA256'] != manifest_sha256 or receipt['helperSHA256'] != helper_sha
                or receipt['canonicalManifestSHA256'] != request['canonicalManifestSHA256']
                or receipt['pinnedPackages'] != manifest['packages'] or receipt['host'] != 'dev-server'
                or receipt['action'] != action or receipt['applied'] is not False):
            raise ValueError('Receipt identity mismatch')
        return receipt
    except BaseException as error:
        # Neither a transport exit nor an unverified receipt proves remote
        # completion. Preserve custody even for interrupts, then rethrow the
        # original error/control flow; never cancel or retry the remote worker.
        error.remote_namespace = remote
        error.remote_state = 'UNKNOWN_UPDATE_CONTROL'
        error.control_phase = control_phase
        error.worker_submission_attempted = worker_submission_attempted
        error.control_returncode = control_returncode
        error.remote_work_cancelled = False
        error.recovery_action = 'Inspect the recorded control namespace and verify worker terminal before resubmission; preserve existing remote work.'
        raise



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', help=argparse.SUPPRESS)
    parser.add_argument('--worker-file', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('action', nargs='?', choices=['update-check', 'update-stage'])
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--manifest-sha256')
    parser.add_argument('--ssh-config', type=Path)
    parser.add_argument('--existing-archive', help='Already-downloaded archive path on dev-server; copied, never modified')
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    try:
        if args.worker_file:
            result = worker(json.loads(args.worker_file.read_bytes()))
        elif args.worker:
            result = worker(json.loads(base64.b64decode(args.worker)))
        else:
            if not args.action or not args.manifest or not args.manifest_sha256 or not args.receipt:
                parser.error('action, --manifest, --manifest-sha256 and --receipt required')
            if args.receipt.exists():
                raise ValueError('Receipt output exists; choose a new immutable receipt')
            result = run_update(args.action, args.manifest, args.manifest_sha256,
                                ssh_config=args.ssh_config, existing_archive=args.existing_archive)
        raw = json.dumps(result, indent=2)
        if args.receipt:
            with args.receipt.open('x', encoding='utf-8') as output:
                output.write(raw + '\n')
        print(raw)
        return 0
    except Exception as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
