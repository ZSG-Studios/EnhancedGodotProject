[CmdletBinding(SupportsShouldProcess)]
param(
    [switch]$AvailableOnly,
    [switch]$IncludeReference,
    [switch]$Plan
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
# All first-party sources and references ship in the checkout. Keep the
# legacy selection switches for callers. Only vendor gitlinks need setup.
$selected = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'public-dependencies.json') -Raw | ConvertFrom-Json

function Invoke-Git {
    & git @args
    if ($LASTEXITCODE -ne 0) {
        throw "git exited with status $LASTEXITCODE."
    }
}

function Get-SubmodulePin([string]$Path) {
    $entry = Invoke-Git -C $root ls-tree HEAD -- $Path
    if ($entry -notmatch '^160000 commit ([0-9a-f]{40})\t') {
        throw "Missing committed Git submodule at $Path."
    }
    $Matches[1]
}

foreach ($dependency in $selected) {
    $path = $dependency.path
    $expected = Get-SubmodulePin $path
    if ($Plan) {
        Write-Output "$path  Git submodule at $expected"
        continue
    }
    $destination = Join-Path $root $path
    $nested = @(Invoke-Git -C $root submodule status --recursive -- $path)
    if (!$nested -or ($nested | Where-Object { $_ -match '^[+U]' }) -or
        ($nested[0].Substring(1, 40) -ne $expected)) {
        throw "Missing or divergent vendor pin for $path."
    }
    if (Test-Path -LiteralPath (Join-Path $destination '.git')) {
        $head = Invoke-Git -C $destination rev-parse --verify HEAD
        if ($head -ne $expected -or (Invoke-Git -C $destination status --porcelain)) {
            throw "Existing submodule differs from the clean pin for $path."
        }
        if (!($nested | Where-Object { $_ -match '^-' })) {
            Write-Output "Already at $head  $path"
            continue
        }
    }
    if ($PSCmdlet.ShouldProcess($path, "Initialize Git submodule $expected")) {
        Invoke-Git -C $root submodule update --init --recursive --depth 1 -- $path
    }
}
