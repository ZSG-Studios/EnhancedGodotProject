"""Bounded net11 generator regression. Run only on coordinator-owned dev-server.

Copies inputs to --output-root and never builds source in place. No external
packages are used: Roslyn references come from the selected SDK. Tests execute
actual production generators; wrapper tests use a narrow ClassDB object stub.
Actual Godot native IsClass/subclass integration remains a separate gate.
"""
import argparse
import ast
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
from xml.sax.saxutils import escape


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,required=True)
    parser.add_argument('--output-root',type=Path,required=True)
    parser.add_argument('--dotnet',type=Path,required=True)
    parser.add_argument('--before-root',type=Path,help='Overlay the three preserved predecessor files onto copied current generator inputs')
    args=parser.parse_args()
    root,out,dotnet=args.source_root.resolve(),args.output_root.resolve(),args.dotnet.resolve()
    if out.exists():
        raise ValueError('Fresh output directory required; preserve prior evidence: '+str(out))
    out.mkdir(parents=True)
    tests=Path(__file__).resolve().parent
    env=os.environ.copy()
    env.update(DOTNET_ROOT=str(dotnet.parent),DOTNET_CLI_HOME=str(out/'dotnet-home'),NUGET_PACKAGES=str(out/'packages'),DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_TELEMETRY_OPTOUT='1')
    commands=[]
    def run(label,command,cwd):
        log=out/(label+'.log')
        with log.open('w',encoding='utf8') as stream:
            result=subprocess.run([str(x) for x in command],cwd=cwd,env=env,stdout=stream,stderr=subprocess.STDOUT)
        commands.append(dict(label=label,command=[str(x) for x in command],cwd=str(cwd),exit=result.returncode,log=str(log)))
        return result.returncode
    sdk=run('sdk-version',[dotnet,'--version'],out)
    selected=(out/'sdk-version.log').read_text().strip()
    if sdk or re.fullmatch(r'11\.0\.1[0-9]{2}',selected) is None:
        raise ValueError('Stable SDK11.0.1xx required; observed '+selected)
    (out/'global.json').write_text(json.dumps({'sdk':{'version':'11.0.100','rollForward':'latestPatch','allowPrerelease':False}}))
    (out/'NuGet.Config').write_text('<configuration><packageSources><clear /></packageSources></configuration>')
    source_rel='egp-engine/modules/mono/editor/Godot.NET.Sdk/Godot.SourceGenerators'
    harness=out/'harness';harness.mkdir();gen=harness/'generator';gen.mkdir()
    for src in (root/source_rel).glob('*.cs'):
        if src.name!='ClassPartialModifierAnalyzer.cs':shutil.copy2(src,gen/src.name)
    # Match the SDK metadata producer's generated documentation constant.
    # Only this support constant is generated for the narrow linked-source harness.
    version_tree=ast.parse((root/'egp-engine/version.py').read_text())
    docs=next(ast.literal_eval(node.value) for node in version_tree.body if isinstance(node,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='docs' for target in node.targets))
    (gen/'Common.Constants.cs').write_text('namespace Godot.SourceGenerators { public static partial class Common { public const string VersionDocsUrl = '+json.dumps('https://docs.godotengine.org/en/'+docs)+'; } }')
    tool=out/'tool';tool.mkdir()
    for name in ['Program.cs','gde-csgen.csproj']:shutil.copy2(root/'egp-tools/gde-csgen'/name,tool/name)
    if args.before_root:
        for rel,dest in [(source_rel+'/ScriptPathAttributeGenerator.cs',gen/'ScriptPathAttributeGenerator.cs'),(source_rel+'/TrampolineCollectorDispatchGenerator.cs',gen/'TrampolineCollectorDispatchGenerator.cs'),('egp-tools/gde-csgen/Program.cs',tool/'Program.cs')]:
            shutil.copy2(args.before_root/rel,dest)
    shutil.copy2(tests/'GeneratorBoundaryHarness.cs.in',harness/'Program.cs')
    sdk_props='<TargetFramework>net11.0</TargetFramework><RuntimeFrameworkVersion>11.0.0</RuntimeFrameworkVersion><RollForward>LatestPatch</RollForward><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable><UseSharedCompilation>false</UseSharedCompilation>'
    (harness/'Harness.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'+sdk_props+'</PropertyGroup><ItemGroup><Reference Include="Microsoft.CodeAnalysis"><HintPath>$(MSBuildSDKsPath)/../Roslyn/bincore/Microsoft.CodeAnalysis.dll</HintPath></Reference><Reference Include="Microsoft.CodeAnalysis.CSharp"><HintPath>$(MSBuildSDKsPath)/../Roslyn/bincore/Microsoft.CodeAnalysis.CSharp.dll</HintPath></Reference></ItemGroup></Project>')
    sources={str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in list(gen.glob('*.cs'))+[tool/'Program.cs',tool/'gde-csgen.csproj',harness/'Program.cs']}
    (out/'source-manifest.json').write_text(json.dumps(sources,indent=2))
    status=0
    def build(label,project,output):
        return run(label,[dotnet,'build',project,'-c','Release','--nologo','--disable-build-servers','-m:32','-nr:false','-p:UseSharedCompilation=false','-p:NuGetAudit=false','-p:RestoreConfigFile='+str(out/'NuGet.Config'),'-o',output],out)
    code=build('harness-build',harness/'Harness.csproj',out/'harness-bin')
    if code:status=code
    else:status|=run('harness-run',[dotnet,out/'harness-bin/Harness.dll',out/'generator-results.json'],out)
    code=build('csgen-build',tool/'gde-csgen.csproj',out/'tool-bin')
    if code:status|=code
    else:
        api=out/'api.json';api.write_text(json.dumps({'classes':[{'name':'OpusCodec','inherits':'RefCounted','api_type':'extension','is_instantiable':True}]}))
        consumer=out/'consumer';consumer.mkdir()
        code=run('csgen-run',[dotnet,out/'tool-bin/gde-csgen.dll',api,consumer/'Generated.cs'],out)
        if code:status|=code
        else:
            shutil.copy2(tests/'WrapConsumer.cs.in',consumer/'Program.cs')
            (consumer/'Consumer.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>'+sdk_props+'</PropertyGroup></Project>')
            code=build('consumer-build',consumer/'Consumer.csproj',out/'consumer-bin')
            if code:status|=code
            else:status|=run('consumer-run',[dotnet,out/'consumer-bin/Consumer.dll',out/'wrapper-results.json'],out)
    (out/'result.json').write_text(json.dumps(dict(status='PASS' if status==0 else 'FAIL',exit=status,predecessor_overlay=str(args.before_root) if args.before_root else None,commands=commands),indent=2))
    return 0 if status==0 else 1

if __name__=='__main__':sys.exit(main())
