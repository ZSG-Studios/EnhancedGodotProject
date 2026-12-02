[CmdletBinding(SupportsShouldProcess)]
param(
    [switch]$AvailableOnly,
    [switch]$IncludeReference,
    [switch]$Plan
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$all = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'public-dependencies.json') -Raw | ConvertFrom-Json
$selected = @($all | Where-Object { $_.scope -eq 'base' -or
        ($_.scope -eq 'reference' -and $IncludeReference) })
$pending = @($selected | Where-Object { $_.pending })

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

if ($Plan) {
    foreach ($dependency in $selected) {
        $blockedParent = $pending | Where-Object { $dependency.path.StartsWith($_.path + '/') }
        $status = if ($dependency.pending) { $dependency.pending }
        elseif ($dependency.submodule) { "Git submodule at $(Get-SubmodulePin $dependency.path)" }
        elseif ($blockedParent) { 'Parent fork commit required' }
        else { $dependency.commit }
        "{0}  {1}" -f $dependency.path, $status
    }
    return
}
if ($pending -and !$AvailableOnly) {
    throw "Exact build pins are pending for $($pending.path -join ', '). Use -Plan or -AvailableOnly."
}

foreach ($dependency in $selected) {
    $path = $dependency.path
    if ($dependency.submodule) {
        $expected = Get-SubmodulePin $path
        $destination = Join-Path $root $path
        if (Test-Path -LiteralPath (Join-Path $destination '.git')) {
            $head = Invoke-Git -C $destination rev-parse --verify HEAD
            $nested = @(Invoke-Git -C $root submodule status --recursive -- $path)
            if ($head -ne $expected -or (Invoke-Git -C $destination status --porcelain) -or
                ($nested | Where-Object { $_ -match '^[+U]' })) {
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
        continue
    }
    if ($dependency.pending -or ($pending | Where-Object { $path.StartsWith($_.path + '/') })) {
        Write-Verbose "Skipping $path until its fork is available."
        continue
    }
    if ($path -notmatch '^[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*$' -or
        $dependency.url -notmatch '^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.git$' -or
        $dependency.commit -notmatch '^[0-9a-f]{40}$') {
        throw "Invalid dependency entry for $path."
    }
    $destination = Join-Path $root $path
    if (Test-Path -LiteralPath $destination) {
        if (!(Test-Path -LiteralPath (Join-Path $destination '.git'))) {
            throw "Existing destination is not a separate Git checkout. Inspect $path."
        }
        $head = Invoke-Git -C $destination rev-parse --verify HEAD
        $origin = Invoke-Git -C $destination remote get-url origin
        # Git reports independent nested dependency folders as untracked in their parent.
        $childPaths = @($all | Where-Object { $_.path.StartsWith($path + '/') } |
            ForEach-Object { ':(exclude,literal)' + $_.path.Substring($path.Length + 1) })
        $trackedChanges = Invoke-Git -C $destination status --porcelain --untracked-files=no
        $otherChanges = Invoke-Git -C $destination status --porcelain -- . @childPaths
        if ($head -ne $dependency.commit -or $origin -ne $dependency.url -or
            $trackedChanges -or $otherChanges) {
            throw "Existing checkout differs from the clean pin for $path."
        }
        Write-Output "Already at $head  $path"
        continue
    }
    if (!$PSCmdlet.ShouldProcess($path, "Fetch $($dependency.commit)")) {
        continue
    }
    $scratch = Join-Path $root ('.egp-bootstrap-' + [Guid]::NewGuid().ToString('N'))
    try {
        Invoke-Git init --quiet $scratch
        Invoke-Git -C $scratch remote add origin $dependency.url
        Invoke-Git -C $scratch fetch --depth 1 origin $dependency.commit
        Invoke-Git -C $scratch -c advice.detachedHead=false checkout --quiet --detach FETCH_HEAD
        $head = Invoke-Git -C $scratch rev-parse --verify HEAD
        if ($head -ne $dependency.commit) { throw "Unexpected fetched commit for $path." }
        New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
        [IO.Directory]::Move($scratch, $destination)
        Write-Output "Checked out $head  $path"
    }
    catch {
        throw "Could not bootstrap ${path}. Inspect $scratch if it exists. $($_.Exception.Message)"
    }
}
