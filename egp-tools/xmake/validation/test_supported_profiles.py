"""Offline source-extracted profile regression; no Godot/build/native fixture is launched.

Run on dev-server: python test_supported_profiles.py --root SNAPSHOT --predecessor BEFORE
--scratch OWNED_DIR --pwsh PWSH. BEFORE contains the two preserved predecessor scripts.
The CLI explicitly selects this maintained check; it is not a default product target.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

DRIVER = r'''param([string]$Request)
$ErrorActionPreference='Stop'
$r=Get-Content -LiteralPath $Request -Raw|ConvertFrom-Json -AsHashtable
$Workspace=$r.workspace;$Platform=$r.platform;$Mode=$r.mode;$Precision='single';$NativeContext=$r.context
$project=Join-Path $Workspace 'egp-project'
$tokens=$null;$errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile($r.script,[ref]$tokens,[ref]$errors)
if($errors.Count){throw $errors[0]}
foreach($name in @('Read-Json','Verify-Hash','Resolve-SelectedNativeLibrary')){
 $node=$ast.Find({param($n)$n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -ceq $name},$true)
 if($node){Invoke-Expression $node.Extent.Text}
}
if($r.kind -eq 'coverage'){
 $module=@{addon='gde_probe';native=$true};$id='probe'
 $node=$ast.Find({param($n)$n -is [Management.Automation.Language.AssignmentStatementAst] -and $n.Left -is [Management.Automation.Language.VariableExpressionAst] -and $n.Left.VariablePath.UserPath -ceq 'installed'},$true)
 Invoke-Expression $node.Extent.Text
 [ordered]@{accepted=[bool]$installed}|ConvertTo-Json -Compress
}else{
 function Resolve-ProjectResource([string]$Resource){Join-Path $project $Resource.Substring(6)}
 $Context='export';$PackageHashes=$r.package;$ExportNativeHashes=$r.native
 $summaries=@(@{packagedRuntime=$r.app});$testedAddons=@('res://addons/gde_probe/bin/gde_probe.gdextension')
 $issues=[Collections.Generic.List[string]]::new()
 $node=$ast.Find({param($n)$n -is [Management.Automation.Language.IfStatementAst] -and $n.Extent.Text.StartsWith("if (`$Context -eq 'export') {") -and $n.Extent.Text.Contains('$PackageHashes')},$true)
 Invoke-Expression $node.Extent.Text
 [ordered]@{accepted=($issues.Count -eq 0);issues=$issues.ToArray()}|ConvertTo-Json -Compress
}
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--predecessor', type=Path, required=True)
    p.add_argument('--scratch', type=Path, required=True)
    p.add_argument('--pwsh', default='pwsh')
    a = p.parse_args()
    a.scratch.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(dir=a.scratch, prefix='supported-profiles-') as temp:
        base = Path(temp)
        driver = base / 'classify.ps1'; driver.write_text(DRIVER)
        count = 0

        def case(kind, platform, mode, *, context='export', missing=False, specific=False, relative=False, feature='single', uncertain=False, duplicate=None, malformed=None, tie=False, comments=False, quoted=False):
            nonlocal count
            count += 1
            work = base / str(count); project = work / 'egp-project'
            addon = project / 'addons/gde_probe/bin'; addon.mkdir(parents=True)
            suffix = '.dll' if platform == 'windows' else '.so'
            library = f'probe.{platform}.template_{mode}.x86_64{suffix}'
            special = f'precise.{platform}.template_{mode}.x86_64{suffix}'
            # Only the selected platform/mode exists; old Windows-specific checks
            # must not be satisfied by a cross-profile payload.
            value = library if relative else 'res://addons/gde_probe/bin/' + library
            text = f'[libraries]\n{platform}.{mode}.x86_64 = "{value}"\n'
            if specific:
                text += f'{platform}.{mode}.x86_64.{feature} = "res://addons/gde_probe/bin/{special}"\n'
            key = f'{platform}.{mode}.x86_64'
            if quoted: text = text.replace(key + ' =', '"' + key + '" =', 1)
            if malformed == 'openquote': text = text.replace(key + ' =', '"' + key + ' =', 1)
            if malformed == 'closequote': text = text.replace(key + ' =', key + '" =', 1)
            if duplicate:
                duplicate_value = value if duplicate == 'same' else 'res://addons/gde_probe/bin/missing.so'
                text += f'{platform}.{mode}.x86_64 = "{duplicate_value}"\n'
            if malformed and malformed not in ('openquote','closequote'):
                text += ('invalid noncomment assignment' if malformed == 'assignment' else '[broken section') + '\n'
            if tie:
                text += f'{mode}.{platform}.x86_64 = "res://addons/gde_probe/bin/missing.so"\n'
            if comments:
                text += '\n ; a comment\n# another comment\n'
            (addon / 'gde_probe.gdextension').write_text(text)
            if not missing:
                (addon / (special if specific else library)).write_bytes(b'qualified synthetic native bytes')
            if specific and missing:
                # Selected-more-specific absent, general alternative present: reject.
                (addon / library).write_bytes(b'wrong fallback bytes')
            export = work / 'export'; export.mkdir()
            app = export / ('probe.exe' if platform == 'windows' else 'probe.x86_64')
            app.write_bytes(b'synthetic export app')
            pack = export / 'probe.pck'; pack.write_bytes(b'synthetic pack')
            selected = special if specific else library
            payload = export / selected
            if not missing: payload.write_bytes(b'qualified synthetic native bytes')
            native = [{'manifest': 'gde_probe.gdextension', 'file': selected, 'sha256': hashlib.sha256(b'qualified synthetic native bytes').hexdigest().upper()}] if not missing else []
            package_path=work/'package.json';native_path=work/'native.json'
            package_path.write_text(json.dumps([{'Path':str(x),'Hash':hashlib.sha256(x.read_bytes()).hexdigest().upper()} for x in (app,pack)]))
            native_path.write_text(json.dumps(native))
            name = 'check-gde-coverage.ps1' if kind == 'coverage' else 'check-gde-project-completeness.ps1'
            observed = {}
            for version, script in [('before',a.predecessor/name),('after',a.root/'egp-tools'/name)]:
                request = work / (version+'.json')
                request.write_text(json.dumps(dict(workspace=str(work),platform=platform,mode=mode,context=context,kind=kind,script=str(script),package=str(package_path),native=str(native_path),app=str(app))))
                child=subprocess.run([a.pwsh,'-NoProfile','-NonInteractive','-File',str(driver),'-Request',str(request)],capture_output=True,text=True)
                if child.returncode:
                    raise AssertionError(f'{name}/{version}: {child.stdout}\n{child.stderr}')
                observed[version]=json.loads(child.stdout)['accepted']
            expected = not missing and not uncertain and not duplicate and not malformed
            if observed['after'] != expected:
                raise AssertionError(f'{kind}/{platform}/{mode}/{context} expected {expected}, got {observed}')
            rows.append(dict(kind=kind,platform=platform,mode=mode,context=context,missing=missing,specific=specific,relative=relative,feature=feature,uncertain=uncertain,duplicate=duplicate,malformed=malformed,tie=tie,comments=comments,quoted=quoted,expected=expected,observed=observed))

        for kind in ('coverage','completeness'):
            for platform in ('linux','windows'):
                for mode in ('debug','release'):
                    case(kind,platform,mode)
                    case(kind,platform,mode,missing=True)
            case(kind,'linux','release',specific=True)
            case(kind,'linux','release',specific=True,missing=True)
            case(kind,'linux','release',relative=True)
        for platform in ('linux','windows'):
            case('coverage',platform,'debug',context='editor')
        # Source-qualified x86 family, PC and LinuxBSD aliases must participate
        # in maximal selection, including a missing specific payload with a
        # general alternative present. Unqualified renderer/custom/Mono tags
        # could outrank that general alternative and must fail closed.
        for kind in ('coverage','completeness'):
            for platform in ('linux','windows'):
                for feature in ('x86','pc','threads') + (('linuxbsd',) if platform == 'linux' else ()):
                    case(kind,platform,'debug',specific=True,feature=feature)
                    case(kind,platform,'debug',specific=True,feature=feature,missing=True)
                for feature in ('dotnet','mono','system_fonts','custom_feature','unix'):
                    case(kind,platform,'release',specific=True,feature=feature,uncertain=True)
        for kind in ('coverage','completeness'):
            for platform in ('linux','windows'):
                case(kind,platform,'release',duplicate='changed')
                case(kind,platform,'release',duplicate='same')
                case(kind,platform,'release',malformed='assignment')
                case(kind,platform,'release',malformed='section')
                case(kind,platform,'release',tie=True)
                case(kind,platform,'release',comments=True)
                case(kind,platform,'release',quoted=True)
                case(kind,platform,'release',malformed='openquote')
                case(kind,platform,'release',malformed='closequote')
        # The old completeness predicate only accepts Windows Release; the old
        # coverage predicate only accepts Windows Debug. Those positive controls
        # and the other now-supported profiles must all be represented.
        regressions=[x for x in rows if x['expected'] and not x['observed']['before'] and x['observed']['after']]
        false_acceptances=[x for x in rows if not x['expected'] and x['observed']['before'] and not x['observed']['after']]
        if len(regressions)<8 and len(false_acceptances)<4: raise AssertionError('predecessor weaknesses were not reproduced')
        result=dict(status='PASS',checks=len(rows),reproduced_false_rejections=len(regressions),reproduced_false_acceptances=len(false_acceptances),scope='offline source-extracted PowerShell profile predicates; no product execution',rows=rows)
        (a.scratch/'supported-profiles-result.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__ == '__main__':
    main()
