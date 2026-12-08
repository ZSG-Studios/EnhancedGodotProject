[CmdletBinding()]
param([string]$EditorPath, [string]$Workspace = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path)
$ErrorActionPreference = 'Stop'
if ($EditorPath) { return (Resolve-Path -LiteralPath $EditorPath).Path }
$platform = if ([Environment]::OSVersion.Platform -eq 'Win32NT') { 'windows' } else { 'linux' }
$architecture = if ($platform -eq 'windows') { 'x64' } else { 'x86_64' }
$base = Join-Path $Workspace ".egp-data/build/xmake/$platform/$architecture/debug/editor"
$pointer = Join-Path $base 'current.json'
if (!(Test-Path -LiteralPath $pointer -PathType Leaf)) { throw 'Build egp-editor first, or pass an explicitly qualified -EditorPath. No bare native/engineering fallback.' }
$data = Get-Content -LiteralPath $pointer -Raw | ConvertFrom-Json
if ($data.native_xmake_provenance -ne $true) { throw 'Default runtime editor requires native xmake provenance.' }
$bundle = (Resolve-Path -LiteralPath $data.bundle).Path
$prefix = (Resolve-Path -LiteralPath $base).Path + [IO.Path]::DirectorySeparatorChar
if (!$bundle.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'Editor bundle escapes generated editor root.' }
$receiptPath = Join-Path $bundle 'bundle-receipt.json'
$receipt = Get-Content -LiteralPath $receiptPath -Raw | ConvertFrom-Json
$editor = [IO.Path]::GetFullPath((Join-Path $bundle $receipt.editor))
if (!$editor.StartsWith($bundle + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase) -or
    $receipt.native_xmake_provenance -ne $true -or $editor -cne $data.editor -or
    (Get-FileHash -LiteralPath $editor -Algorithm SHA256).Hash -ine $receipt.editor_sha256 -or
    !(Test-Path -LiteralPath (Join-Path (Split-Path -Parent $editor) 'GodotSharp') -PathType Container)) {
    throw 'Default editor bundle identity or adjacent GodotSharp is invalid.'
}
if (@($receipt.artifacts).Count -eq 0) { throw 'Editor bundle artifact manifest is empty.' }
foreach ($artifact in $receipt.artifacts) {
    $file = [IO.Path]::GetFullPath((Join-Path $bundle $artifact.path))
    if (!$file.StartsWith($bundle + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase) -or
        (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ine $artifact.sha256) {
        throw 'Editor bundle artifact hash/path validation failed.'
    }
}
return $editor
