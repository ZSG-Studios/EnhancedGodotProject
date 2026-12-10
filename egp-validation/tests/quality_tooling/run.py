#!/usr/bin/env python3
"""Registered offline tooling suite. Parent stages/runs this only on dev-server."""
from pathlib import Path
import argparse,hashlib,importlib,json,os,sys,unittest
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))

def main():
    registry_path=HERE/'registry.json';raw=registry_path.read_bytes();registry=json.loads(raw)
    if registry.get('schema')!='egp-quality-tooling-registry-1':raise ValueError('Unknown permanent suite registry')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True,help='New owned server-only evidence directory')
    parser.add_argument('--host',type=Path,required=True,help='host.json of this build home')
    parser.add_argument('--pwsh',type=Path,required=True,help='absolute path of the pinned PowerShell (the registry passes {powershell}); no default')
    parser.add_argument('--helper-script',type=Path,help='Optional exact frozen lifecycle.ps1 with parent API')
    parser.add_argument('--qc-script',type=Path,help='Optional exact frozen checker for before/after regression evidence')
    parser.add_argument('--suite',action='append',choices=[e['id'] for e in registry['entries']])
    args=parser.parse_args()
    import quality_fixtures
    quality_fixtures.HOST=args.host
    quality_fixtures.require_server()
    import host_identity
    host_identity.admit(args.host,[args.output.absolute()])
    if args.pwsh is None or not args.pwsh.is_absolute() or not args.pwsh.is_file():parser.error('Supply qualified absolute --pwsh; no PATH fallback')
    workspace=args.workspace.resolve();output=args.output.absolute()
    if output.exists():parser.error('Preserve previous evidence; --output must be NEW')
    if HERE==output or HERE in output.parents:parser.error('Runtime evidence must not be written into permanent test sources')
    os.environ.update(EGP_QUALITY_WORKSPACE=str(workspace),EGP_QUALITY_OUTPUT=str(output),EGP_QUALITY_PWSH=str(args.pwsh))
    if args.helper_script:os.environ['EGP_QUALITY_HELPER']=str(args.helper_script.resolve())
    if args.qc_script:os.environ['EGP_QUALITY_QC']=str(args.qc_script.resolve())
    output.mkdir(parents=True)
    entries=[e for e in registry['entries'] if not args.suite or e['id'] in args.suite]
    suite=unittest.TestSuite()
    for entry in entries:
        if not entry['module'].startswith('test_') or '.' in entry['module']:raise ValueError('Registry must name local discoverable test modules')
        module=importlib.import_module(entry['module']);suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(getattr(module,entry['class'])))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    import quality_fixtures
    h=quality_fixtures._HARNESS;stable=h.sources_stable() if h else False
    code=0 if result.wasSuccessful() and result.testsRun>0 and stable else 1
    report=dict(schema='egp-quality-tooling-run-1',state='PASS' if code==0 else 'FAIL',tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),source_stable=stable,registry=str(registry_path),registry_sha256=hashlib.sha256(raw).hexdigest(),selected_suites=[e['id'] for e in entries],workspace=str(workspace),output=str(output),pwsh=str(args.pwsh),pid=os.getpid(),source_hashes=h.source_hashes if h else {},calls=h.calls if h else [],failure_details=[dict(test=str(t),traceback=text) for t,text in result.failures],error_details=[dict(test=str(t),traceback=text) for t,text in result.errors],product_launch=False,compiler=False)
    (output/'result.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8');print(json.dumps(report));return code
if __name__=='__main__':raise SystemExit(main())
