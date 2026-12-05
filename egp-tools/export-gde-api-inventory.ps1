#Requires -Version 7.2
param(
    [string]$Workspace = (Split-Path -Parent $PSScriptRoot),
    [Parameter(Mandatory)][string]$OutputPath
)
$ErrorActionPreference='Stop'
$OutputPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
$Workspace = (Resolve-Path -LiteralPath $Workspace).Path
Push-Location -LiteralPath $Workspace
try {
function Source-Path([string]$path) { [IO.Path]::GetRelativePath($Workspace,(Resolve-Path -LiteralPath $path).Path).Replace('\','/') }
$sourceRoots=@('egp-project/addons','egp-gde/csharp','egp-gde/gde-litenet/src','egp-gde/gde-friflo-ln-compat/src','egp-gde/gde-friflo-ecs/managed','egp-gde/gde-friflo-ecs/Friflo.Engine.ECS/src/ECS')
$sourceRoots += @(Get-ChildItem egp-gde -Directory -Filter gde-* | ForEach-Object { Join-Path $_.FullName 'csharp' } | Where-Object { Test-Path -LiteralPath $_ })
$sourceRoots = @($sourceRoots | Where-Object { Test-Path -LiteralPath $_ })
$files=@(rg --files @sourceRoots -g '*.cs' -g '!**/obj/**' -g '!**/bin/**' -g '!**/.godot/**')
if($LASTEXITCODE -ne 0){throw 'Unable to list C# inputs'}
$kinds=@('ClassDeclarationSyntax','StructDeclarationSyntax','InterfaceDeclarationSyntax','RecordDeclarationSyntax','EnumDeclarationSyntax','DelegateDeclarationSyntax','MethodDeclarationSyntax','ConstructorDeclarationSyntax','PropertyDeclarationSyntax','IndexerDeclarationSyntax','EventDeclarationSyntax','EventFieldDeclarationSyntax','FieldDeclarationSyntax','EnumMemberDeclarationSyntax','OperatorDeclarationSyntax','ConversionOperatorDeclarationSyntax')
$source=@(foreach($file in $files | ForEach-Object {(Resolve-Path -LiteralPath $_).Path} | Sort-Object -Unique){
 $name=Source-Path $file
 $tree=[Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]::ParseText([IO.File]::ReadAllText((Resolve-Path -LiteralPath $file).Path))
 foreach($node in $tree.GetRoot().DescendantNodes()){
  $kind=$node.GetType().Name
  if($kind -notin $kinds){continue}
  $parent=$node.Parent
  $isPublic='public' -in @($node.Modifiers | ForEach-Object ValueText)
  if(!$isPublic -and $kind -ne 'EnumMemberDeclarationSyntax' -and $parent.GetType().Name -ne 'InterfaceDeclarationSyntax'){continue}
  $parts=[Collections.Generic.List[string]]::new()
  $visible=$true
  while($null -ne $parent){
    $kindParent=$parent.GetType().Name
    if($kindParent -in @('ClassDeclarationSyntax','StructDeclarationSyntax','InterfaceDeclarationSyntax','RecordDeclarationSyntax','EnumDeclarationSyntax')){
      if(('public' -notin @($parent.Modifiers|ForEach-Object ValueText)) -and $parent.Parent.GetType().Name -ne 'InterfaceDeclarationSyntax'){$visible=$false;break}
      $owner = $parent.Identifier.ValueText
      if ($parent.TypeParameterList) { $owner += "``$($parent.TypeParameterList.Parameters.Count)" }
      $parts.Insert(0,$owner)
    }elseif($kindParent -like '*NamespaceDeclarationSyntax'){$parts.Insert(0,$parent.Name.ToString())}
    $parent=$parent.Parent
  }
  if(!$visible){continue}
  $names=if($kind -in @('EventFieldDeclarationSyntax','FieldDeclarationSyntax')){@($node.Declaration.Variables|ForEach-Object {$_.Identifier.ValueText})}
  elseif($kind -eq 'OperatorDeclarationSyntax'){'operator '+$node.OperatorToken.ValueText}
  elseif($kind -eq 'ConversionOperatorDeclarationSyntax'){$node.ImplicitOrExplicitKeyword.ValueText+' operator '+$node.Type.ToString()}
  elseif($kind -eq 'IndexerDeclarationSyntax'){'this[]'}
  else{$node.Identifier.ValueText}
  foreach($symbol in $names){[ordered]@{path=$name;owner=($parts -join '.');kind=$kind.Replace('DeclarationSyntax','');name=$symbol;parameters=if($node.ParameterList){$node.ParameterList.ToString()}else{$null};arity=if($node.TypeParameterList){$node.TypeParameterList.Parameters.Count}else{0};overload=(@($node.ParameterList.Parameters | ForEach-Object { ((@($_.Modifiers.ValueText | Where-Object { $_ -in 'ref','out','in' }) + ([string]$_.Type)) -join ' ').Trim() }) -join ',');line=$tree.GetLineSpan($node.Span).StartLinePosition.Line+1}}
 }
})
$assemblies=@(rg --files egp-project/addons -g '*.dll' | Where-Object { $_ -match '[/\\](managed|analyzers)[/\\]' })
$managed=@(foreach($file in $assemblies | Sort-Object){
 $path=Source-Path $file
 $stream=[IO.File]::OpenRead((Resolve-Path -LiteralPath $file).Path)
 $pe=[System.Reflection.PortableExecutable.PEReader]::new($stream)
 try{
  $m=[System.Reflection.Metadata.PEReaderExtensions]::GetMetadataReader($pe)
  foreach($handle in $m.TypeDefinitions){
   $t=$m.GetTypeDefinition($handle)
   if(($t.Attributes -band [Reflection.TypeAttributes]::VisibilityMask) -notin @([Reflection.TypeAttributes]::Public,[Reflection.TypeAttributes]::NestedPublic)){continue}
   $parent=$t;$names=[Collections.Generic.List[string]]::new();$visible=$true
   while($true){
    $names.Insert(0,$m.GetString($parent.Name))
    $decl=$parent.GetDeclaringType()
    if($decl.IsNil){$ns=$m.GetString($parent.Namespace);if($ns){$names.Insert(0,$ns)};break}
    $parent=$m.GetTypeDefinition($decl)
    if(($parent.Attributes -band [Reflection.TypeAttributes]::VisibilityMask) -notin @([Reflection.TypeAttributes]::Public,[Reflection.TypeAttributes]::NestedPublic)){$visible=$false;break}
   }
   if(!$visible){continue}
   $type=$names -join '.'
   [ordered]@{path=$path;type=$type;kind='type';name=$null;signature=$null}
   foreach ($fh in $t.GetFields()) {
    $field = $m.GetFieldDefinition($fh)
    if (($field.Attributes -band [Reflection.FieldAttributes]::FieldAccessMask) -ne [Reflection.FieldAttributes]::Public) { continue }
    [ordered]@{ path=$path; type=$type; kind='field'; name=$m.GetString($field.Name); signature=[Convert]::ToHexString($m.GetBlobBytes($field.Signature)) }
   }
   foreach ($ph in $t.GetProperties()) {
    $property = $m.GetPropertyDefinition($ph)
    $accessors = $property.GetAccessors()
    $visible = @($accessors.Getter,$accessors.Setter | Where-Object {
      !$_.IsNil -and ($m.GetMethodDefinition($_).Attributes -band [Reflection.MethodAttributes]::MemberAccessMask) -eq [Reflection.MethodAttributes]::Public
    })
    if (!$visible.Count) { continue }
    [ordered]@{ path=$path; type=$type; kind='property'; name=$m.GetString($property.Name); signature=[Convert]::ToHexString($m.GetBlobBytes($property.Signature)) }
   }
   foreach ($eh in $t.GetEvents()) {
    $event = $m.GetEventDefinition($eh)
    $accessors = $event.GetAccessors()
    $visible = @($accessors.Adder,$accessors.Remover,$accessors.Raiser | Where-Object {
      !$_.IsNil -and ($m.GetMethodDefinition($_).Attributes -band [Reflection.MethodAttributes]::MemberAccessMask) -eq [Reflection.MethodAttributes]::Public
    })
    if (!$visible.Count) { continue }
    [ordered]@{ path=$path; type=$type; kind='event'; name=$m.GetString($event.Name); signature=$null }
   }
   foreach($mh in $t.GetMethods()){
    $method=$m.GetMethodDefinition($mh)
    if(($method.Attributes -band [Reflection.MethodAttributes]::MemberAccessMask) -ne [Reflection.MethodAttributes]::Public){continue}
    [ordered]@{path=$path;type=$type;kind='method';name=$m.GetString($method.Name);signature=[Convert]::ToHexString($m.GetBlobBytes($method.Signature))}
   }
  }
 }finally{$pe.Dispose()}
})
$extensions=@(rg --files egp-project/addons -g '*.gdextension' | Sort-Object | ForEach-Object {Source-Path $_})
$native=@(foreach($module in Get-ChildItem egp-gde -Directory -Filter gde-*){ $src=Join-Path $module.FullName 'src'; if(!(Test-Path -LiteralPath $src)){continue}; foreach($file in (rg --files $src -g '*.cpp' -g '*.h' -g '*.c' -g '!**/obj/**')){
  $path=Source-Path $file;$lines=[IO.File]::ReadAllLines((Resolve-Path -LiteralPath $file).Path)
  for($i=0;$i -lt $lines.Count;$i++){foreach($match in [regex]::Matches($lines[$i],'\b(?<binding>D_METHOD|GDREGISTER_CLASS|GDREGISTER_ABSTRACT_CLASS|GDREGISTER_INTERNAL_CLASS|BIND_CONSTANT|BIND_ENUM_CONSTANT)\s*\(\s*"?(?<symbol>[A-Za-z_]\w*)')){[ordered]@{path=$path;line=$i+1;kind=$match.Groups['binding'].Value;name=$match.Groups['symbol'].Value}}}
}})
[ordered]@{schema_version=1;scope='Checked-in installed addon scripts and generated bindings, first-party managed integration and ECS source, installed managed PE public types/methods, first-party C++ explicit bindings';source_members=$source;managed_members=$managed;native_bindings=$native;extension_manifests=$extensions} | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $OutputPath -Encoding utf8
"C# symbols $($source.Count), public PE type/member records $($managed.Count), explicit native bindings $($native.Count), manifests $($extensions.Count)"

} finally { Pop-Location }





