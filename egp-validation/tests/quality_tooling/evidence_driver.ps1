# Pure classifier bridge used only by the registered server-side offline suite.
# Never starts an editor, compiler, game, or native product helper.
#Requires -Version 7.2
param([Parameter(Mandatory)][string]$RequestPath)
$ErrorActionPreference = 'Stop'
$request = Get-Content -Raw -LiteralPath $RequestPath | ConvertFrom-Json -AsHashtable
. $request.helper
switch -CaseSensitive ($request.operation) {
    'physical' {
        $options = @{ LogPath = [string[]]$request.paths }
        if ($request.matrix) {
            $options.Matrix = $true
            $options.ResultPath = [string]$request.stdout
        }
        Get-EgpPhysicalEvidence @options | ConvertTo-Json -Depth 40 -Compress
    }
    'lifecycle' {
        @{ policy = Get-EgpLifecyclePolicy; evidence = (Get-EgpLifecycleEvidence -LogPath ([string[]]$request.paths) -RequireVerbose) } |
            ConvertTo-Json -Depth 40 -Compress
    }
    'match' {
        @{ matched = (Test-EgpPhysicalResultMatch -Physical $request.physical -Recorded $request.recorded) } |
            ConvertTo-Json -Depth 40 -Compress
    }
    default { throw "Unknown quality fixture operation: $($request.operation)" }
}
