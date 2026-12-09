"""Focused new NuGet prerequisite acquisition checks; offline/no builds."""
import argparse
import base64
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
from unittest import mock
sys.dont_write_bytecode = True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', required=True)
    p.add_argument('--accepted-handoff', help='JSON handoff listing the accepted SDK packages and their local feed; the checks are skipped without it')
    a = p.parse_args()
    if not a.accepted_handoff or not Path(a.accepted_handoff).is_file():
        print(json.dumps(dict(skipped=True, reason='no --accepted-handoff file; nothing was checked')))
        return 0
    root = Path(__file__).resolve().parents[3]
    output = Path(a.output).resolve()
    if not output.is_relative_to(root/'.egp-data'):
        p.error('isolated .egp-data output required')
    output.mkdir(parents=True, exist_ok=False)
    helper = Path(__file__).with_name('ci_prerequisites.py')
    spec = importlib.util.spec_from_file_location('ci_prerequisites', helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pins = json.loads(helper.with_name('ci-nuget-inputs.json').read_text())
    accepted = json.loads(Path(a.accepted_handoff).read_text())
    checks = []
    def check(name, value, **extra):
        checks.append(dict(name=name, passed=bool(value), **extra))
    required = ['id','version','filename','sha256','sha512','bytes']
    check('all72 original SDK package identities/bytes/hashes preserved', len(pins['packages']) == 72 and
          [{k:r[k] for k in required} for r in pins['packages']] == [{k:r[k] for k in required} for r in accepted['packages']])
    row = pins['packages'][0]
    payload = (Path(accepted['feed'])/row['filename']).read_bytes()
    one = dict(pins, packages=[row])
    scratch = output/'input-root'
    feed = scratch/'.egp-data/feed'
    with mock.patch('urllib.request.urlopen') as opener:
        opener.return_value = io.BytesIO(payload)
        result = module.acquire_nuget(scratch, one, feed, opener=opener)
        check('mocked pinned HTTPS bytes hash-check before feed publication', len(result) == 1 and opener.call_args.args[0] == row['url'], mocked=True, sha256=result[0]['sha256'])
    with mock.patch('urllib.request.urlopen', side_effect=AssertionError('must reuse qualified existing package')) as opener:
        result = module.acquire_nuget(scratch, one, feed, opener=opener)
        check('unchanged verified package reused without network', opener.call_count == 0)
    damaged = dict(row, sha512=base64.b64encode(b'bad').decode())
    try:
        module.acquire_nuget(scratch, dict(pins, packages=[damaged]), feed)
        rejected = False
    except ValueError:
        rejected = True
    check('existing hash mismatch fails without overwrite', rejected and (feed/row['filename'].lower()).read_bytes() == payload)
    badroot = output/'bad-download'
    with mock.patch('urllib.request.urlopen', return_value=io.BytesIO(b'truncated fixture')) as opener:
        try:
            module.acquire_nuget(badroot, one, badroot/'.egp-data/feed', opener=opener)
            rejected = False
        except ValueError:
            rejected = True
        check('download hash failure publishes no package or temporary file', rejected and not list((badroot/'.egp-data/feed').iterdir()), mocked=True)
    offline = output/'offline'
    with mock.patch('urllib.request.urlopen', side_effect=OSError('offline package fixture')) as opener:
        try:
            module.acquire_nuget(offline, one, offline/'.egp-data/feed', opener=opener)
            rejected = False
        except OSError:
            rejected = True
        check('download error propagates with empty feed', rejected and not list((offline/'.egp-data/feed').iterdir()), mocked=True)
    planroot = output/'plan'
    argv = [sys.executable, str(helper), '--workspace', str(planroot), '--engine-source', str(root/'egp-engine'), '--platform', 'windows', '--profile', 'windows-mono-editor', '--workspace-ref', '8d4aaa8f613e95f4ead8af1301babc3155b9b401', '--engine-ref', '277de86547d2db2477cf1c3bc4135c801bb064d0', '--plan']
    child = subprocess.run(argv, capture_output=True, text=True)
    receipt = json.loads((planroot/'.egp-data/logs/xmake/ci/prerequisites/windows-mono-editor.json').read_text())
    check('real CLI plan binds72-package manifest without acquisition', child.returncode == 0 and receipt['state'] == 'PLAN_ONLY' and receipt['managed']['external_sdk_inputs'] == 72 and receipt['managed']['external_sdk_manifest_sha256'] == module.digest(helper.with_name('ci-nuget-inputs.json')), command=argv, exit=child.returncode)
    # Whole preflight fails closed when package acquisition fails after service check.
    failure = output/'failure-root'
    refs = ['8d4aaa8f613e95f4ead8af1301babc3155b9b401','277de86547d2db2477cf1c3bc4135c801bb064d0']
    calls = []
    def process(argv, **kwargs):
        calls.append(argv)
        value = refs[0] if argv[:3] == ['git','-C',str(failure)] and 'rev-parse' in argv else refs[1] if 'rev-parse' in argv else '11.0.100' if argv[0] == 'dotnet' else ''
        return subprocess.CompletedProcess(argv, 0, value, '')
    argv = [str(helper), '--workspace', str(failure), '--engine-source', str(root/'egp-engine'), '--platform', 'linux', '--profile', 'linux-mono-editor', '--workspace-ref', refs[0], '--engine-ref', refs[1]]
    with mock.patch.object(sys,'argv',argv), mock.patch.object(module.subprocess,'run',side_effect=process), mock.patch.object(module.urllib.request,'urlopen',return_value=io.BytesIO(b'{"resources":[{"@type":"PackageBaseAddress/3.0.0"}]}')), mock.patch.object(module,'acquire_nuget',side_effect=ValueError('NuGet hash mismatch fixture')):
        code = module.main()
    receipt = json.loads((failure/'.egp-data/logs/xmake/ci/prerequisites/linux-mono-editor.json').read_text())
    check('package integrity failure stops required preflight before build', code == 2 and receipt['state'] == 'FAILED' and not any('build' in argv or 'restore' in argv for argv in calls), mocked=True, exit=code)
    result = dict(checks=checks, passed=sum(r['passed'] for r in checks), total=len(checks), compiler_runs=0, hosted_runs=0, real_downloads=0)
    (output/'checks.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'checks'}))
    return 0 if all(r['passed'] for r in checks) else 1


if __name__ == '__main__':
    sys.exit(main())
