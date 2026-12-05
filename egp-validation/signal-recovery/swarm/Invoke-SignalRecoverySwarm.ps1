#Requires -Version 7.2
[CmdletBinding(DefaultParameterSetName='Package')]
param(
    [Parameter(Mandatory, ParameterSetName='Package')][string]$GameExecutable,
    [Parameter(Mandatory, ParameterSetName='Attach')][string]$AttachHostLog,
    [Parameter(ParameterSetName='Attach')][ValidateRange(1,65535)][int]$HostPort,
    [Parameter(Mandatory, ParameterSetName='SelfTest')][switch]$SelfTest,
    [ValidateSet('Dedicated','Listen')][string]$Mode='Dedicated',
    [ValidateRange(0,249)][int]$Impaired=25,
    [ValidateRange(0,248)][int]$Churn=16,
    [ValidateRange(0,2147483647)][int]$Seed=1729,
    [ValidateRange(20,300)][int]$TimeoutSeconds=90,
    [Parameter(ParameterSetName='Attach')][switch]$KeepHumanProxy,
    [Parameter(ParameterSetName='Attach')][switch]$HoldAtCapacity,
    [string]$RunDirectory
)

$ErrorActionPreference='Stop'
if($HoldAtCapacity -and $KeepHumanProxy){throw 'Choose one interactive hold mode.'}
if($HoldAtCapacity -and !$PSBoundParameters.ContainsKey('Churn')){$Churn=0}
$root=(Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$run=if($RunDirectory){[IO.Path]::GetFullPath($RunDirectory,$root)}else{
    Join-Path $root ('.egp-data/logs/signal-swarm/'+[guid]::NewGuid().ToString('N'))
}
if(!$run.StartsWith($root+[IO.Path]::DirectorySeparatorChar,[StringComparison]::OrdinalIgnoreCase) -or
   (Test-Path -LiteralPath $run)){
    throw 'Choose a new run directory inside the EGP workspace.'
}
New-Item -ItemType Directory -Path $run | Out-Null
Write-Host "Signal Recovery swarm logs are in $run"
$artifacts=Join-Path $run 'build'
$project=Join-Path $PSScriptRoot 'SignalRecoverySwarm.csproj'
& dotnet build $project -c Release --artifacts-path $artifacts --configfile (Join-Path $PSScriptRoot 'NuGet.Config') --disable-build-servers -p:NuGetAudit=false *> "$run/build.log"
if($LASTEXITCODE){throw "Swarm build failed. See $run/build.log"}
$botAssembly=Join-Path $artifacts 'bin/SignalRecoverySwarm/release/SignalRecoverySwarm.dll'
& dotnet $botAssembly --self-test *> "$run/self-test.log"
if($LASTEXITCODE){throw "Socket-free checks failed. See $run/self-test.log"}

$owned=[Collections.Generic.List[object]]::new()
function Start-TestChild([string]$Name,[string]$Executable,[string]$Folder,[string[]]$Arguments,[bool]$Godot){
    $info=[Diagnostics.ProcessStartInfo]::new($Executable)
    $info.WorkingDirectory=$Folder
    $info.CreateNoWindow=$true
    $info.UseShellExecute=$false
    $info.RedirectStandardOutput=$true
    $info.RedirectStandardError=$true
    if($Godot){
        $info.Environment['APPDATA']=Join-Path $run "$Name-userdata/roaming"
        $info.Environment['LOCALAPPDATA']=Join-Path $run "$Name-userdata/local"
        New-Item -ItemType Directory -Path $info.Environment['APPDATA'],$info.Environment['LOCALAPPDATA'] -Force | Out-Null
    }
    foreach($argument in $Arguments){$info.ArgumentList.Add($argument)}
    $process=[Diagnostics.Process]::Start($info)
    $child=[pscustomobject]@{
        Name=$Name; Process=$process; Pending=$process.StandardOutput.ReadLineAsync()
        Errors=$process.StandardError.ReadToEndAsync(); Log=(Join-Path $run "$Name.stdout.log")
    }
    $owned.Add($child)
    $child
}
function Read-Output($Child) {
    if(!$Child){return}
    while($Child.Pending -and $Child.Pending.IsCompleted){
        $line=$Child.Pending.GetAwaiter().GetResult()
        if($null -eq $line){$Child.Pending=$null; break}
        Add-Content -LiteralPath $Child.Log -Value $line
        $Child.Pending=$Child.Process.StandardOutput.ReadLineAsync()
        $line
    }
}
function Save-Json($Value,[string]$Path){
    $temp=$Path+'.tmp'
    $Value | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $temp
    [IO.File]::Move($temp,$Path,$true)
}
function Start-Demo([string]$Name,[string]$Argument){
    Start-TestChild $Name $game $gameDir @('--headless','--log-file',(Join-Path $run "$Name.engine.log"),
        '--','--demo-swarm','--demo-swarm-report',$Argument) $true
}
function Host-Reports($Lines,[switch]$SkipMalformed){
    foreach($line in $Lines){
        if($line.StartsWith('EGP_SWARM ')){
            try{
                $sample=$line.Substring(10) | ConvertFrom-Json -ErrorAction Stop
            }catch{
                if($SkipMalformed){continue}
                throw
            }
            if($sample.role -ieq $Mode -and $sample.udpPort -gt 0 -and
               (!$HostPort -or $sample.udpPort -eq $HostPort)){
                Add-Content -LiteralPath "$run/host.telemetry.jsonl" -Value $line.Substring(10)
                $sample
            }
        }
    }
}

function Assert-LinkMetrics(){
    if($links.average.bots -ne (249-$Impaired) -or $links.impaired.bots -ne $Impaired -or
       $links.average.rttSamples -ne $links.average.bots -or $links.impaired.rttSamples -ne $links.impaired.bots -or
       ($Impaired -gt 0 -and $Impaired -lt 249 -and $links.impaired.meanRttMs -le $links.average.meanRttMs)){
        throw "The measured link cohorts did not match the requested profiles. See $run"
    }
    if($Mode -eq 'Dedicated' -and (!$links.humanProxy -or $links.humanProxy.toHost.forwarded -eq 0 -or
       $links.humanProxy.fromHost.forwarded -eq 0)){throw "The dedicated human used no proxy traffic. See $run"}
}

function Read-AttachedLines($Reader,$State,[char[]]$Buffer){
    # ReadLine treats a temporary EOF as the end of a record. Keep the unfinished
    # line until Godot flushes the next block, and bound the retained tail.
    for($block=0;$block -lt 16;++$block){
        $count=$Reader.Read($Buffer,0,$Buffer.Length)
        if($count -eq 0){break}
        for($index=0;$index -lt $count;++$index){
            $character=$Buffer[$index]
            if($character -eq [char]10){
                if(!$State.Dropping){$State.Text.ToString().TrimEnd([char]13)}
                [void]$State.Text.Clear()
                $State.Dropping=$false
            }elseif(!$State.Dropping){
                if($character -eq [char]0 -or $State.Text.Length -ge 16384){
                    [void]$State.Text.Clear()
                    $State.Dropping=$true
                }else{
                    [void]$State.Text.Append($character)
                }
            }
        }
    }
}

function Test-AttachedLogReader(){
    $path=Join-Path $run 'partial-host-log.fixture'
    [IO.File]::WriteAllText($path,'')
    $reader=[IO.StreamReader]::new([IO.File]::Open($path,'Open','Read','ReadWrite, Delete'))
    $state=@{Text=[Text.StringBuilder]::new(); Dropping=$false}
    $buffer=[char[]]::new(4096)
    try{
        [IO.File]::AppendAllText($path,'EGP_SWARM {"role":"Dedicated","udpPort":49675,"onePercentLowMs"')
        if(@(Read-AttachedLines $reader $state $buffer).Count){throw 'Partial attached telemetry was emitted.'}
        [IO.File]::AppendAllText($path,':12.5}'+[char]13+[char]10)
        $complete=@(Host-Reports @(Read-AttachedLines $reader $state $buffer) -SkipMalformed)
        if($complete.Count -ne 1 -or $complete[0].onePercentLowMs -ne 12.5){throw 'Split attached telemetry was lost.'}
        [IO.File]::AppendAllText($path,('EGP_SWARM ' + [char]0 + 'tail' + [char]10 + 'EGP_SWARM {bad}' +
            [char]10 + ('x' * 17000) + [char]10 + 'EGP_SWARM {"role":"Dedicated","udpPort":49675}' + [char]10))
        $recovered=@(Host-Reports @(Read-AttachedLines $reader $state $buffer) -SkipMalformed)
        if($recovered.Count -ne 1 -or $recovered[0].udpPort -ne 49675){throw 'Attached reader did not recover.'}
        $strictFailed=$false
        try{Host-Reports @('EGP_SWARM {bad}') | Out-Null}catch{$strictFailed=$true}
        if(!$strictFailed){throw 'Captured stdout no longer rejects malformed telemetry.'}
    }finally{$reader.Dispose()}
    'Attached log framing and strict stdout checks passed.'
}

if($SelfTest){
    Get-Content "$run/self-test.log"
    Test-AttachedLogReader
    return
}

$clock=[Diagnostics.Stopwatch]::StartNew()
$attached=$null
$attachedState=@{Text=[Text.StringBuilder]::new(); Dropping=$false}
$attachedBuffer=[char[]]::new(4096)
$server=$null
$human=$null
$bots=$null
$boundPort=0
$humanProxyPort=0
$ready=$false
$saturated=$false
$holding=$false
$holdReady=$false
$cleanupDeadline=[double]::PositiveInfinity
$seenHuman=$false
$overflowRejected=$false
$verified=$false
$closed=$false
$closedTick=-1
$peak=$null
$latest=$null
$links=$null
$game=$null
$gameDir=$null
$cancel=Join-Path $run 'cancel-bots'
try {
    if($PSCmdlet.ParameterSetName -eq 'Package'){
        $game=(Resolve-Path -LiteralPath $GameExecutable).Path
        $gameDir=Split-Path -Parent $game
        $serverRole=if($Mode -eq 'Dedicated'){'--demo-dedicated=0'}else{'--demo-host=0'}
        $server=Start-Demo 'host' $serverRole
    }

    while($holding -or $clock.Elapsed.TotalSeconds -lt $TimeoutSeconds){
        if($clock.Elapsed.TotalSeconds -gt $cleanupDeadline){throw "Host cleanup timed out. See $run"}
        if($server){
            $samples=@(Host-Reports @(Read-Output $server))
            if($server.Process.HasExited){throw "Host exited $($server.Process.ExitCode). See $run"}
        }else{
            if(!$attached -and (Test-Path -LiteralPath $AttachHostLog -PathType Leaf)){
                $file=[IO.File]::Open((Resolve-Path -LiteralPath $AttachHostLog).Path,'Open','Read','ReadWrite, Delete')
                [void]$file.Seek(0,'End')
                $attached=[IO.StreamReader]::new($file)
            }
            $samples=if($attached){
                @(Host-Reports @(Read-AttachedLines $attached $attachedState $attachedBuffer) -SkipMalformed)
            }else{@()}
        }

        foreach($sample in $samples){
            $latest=$sample
            if(!$ready){
                if($sample.bots -ne 0 -or $sample.occupied -ne [int]($Mode -eq 'Listen')){
                    throw 'The test needs an empty swarm host with its human seat reserved.'
                }
                $boundPort=[int]$sample.udpPort
                $ready=$true
                Save-Json $sample "$run/host-ready.json"
                $dotnet=(Get-Command dotnet -CommandType Application | Select-Object -First 1).Source
                $botArguments=@($botAssembly,'--port',"$boundPort",'--bots','249',
                    '--impaired',"$Impaired",'--churn',"$Churn",'--seed',"$Seed",'--with-human',
                    '--timeout-seconds',"$TimeoutSeconds",'--cancel-file',$cancel)
                if($Mode -eq 'Dedicated'){$botArguments+=@('--human-proxy')}
                if($HoldAtCapacity){$botArguments+=@('--hold-at-capacity')}
                $bots=Start-TestChild 'bots' $dotnet $root $botArguments $false
            }elseif(!$saturated -and $Mode -eq 'Dedicated' -and $sample.occupied -ne $sample.bots){
                throw 'A human connected before the 249-bot saturation marker.'
            }
            if($saturated -and $sample.bots -eq 249 -and $sample.occupied -eq 250 -and
               $sample.botsWithInput -eq 249 -and $sample.inputPackets -ge 249 -and $sample.entities -ge 32768){
                $peak=$sample
            }
        }

        foreach($line in @(Read-Output $bots)){
            if($line -notmatch '^EGP_SWARM_([A-Z_]+) (.+)$'){continue}
            $event=$Matches[1]
            $data=$Matches[2] | ConvertFrom-Json
            switch($event){
                'BOT_LIMIT' {$overflowRejected=$data.rejectedSeat -eq 250 -and $data.admitted -eq $false}
                'HUMAN_PROXY_READY' {
                    if($Mode -ne 'Dedicated' -or $data.hostPort -ne $boundPort -or
                       $data.port -lt 1 -or $data.port -gt 65535 -or $data.profile -ne 'average'){
                        throw 'The separate human proxy did not match the dedicated host.'
                    }
                    $humanProxyPort=[int]$data.port
                    Save-Json $data "$run/human-proxy-ready.json"
                }
                'SATURATED' {
                    if(!$overflowRejected -or $data.bots -ne 249 -or $data.uniquePeerIds -ne 249 -or
                       $data.uniquePorts -ne 249 -or $data.uniqueServerEndpoints -ne 249 -or $data.moved -ne 249){throw 'The bot capacity or movement proof failed.'}
                    $saturated=$true
                    if($Mode -eq 'Dedicated' -and !$humanProxyPort){throw 'Human relay is absent.'}
                    Save-Json @{hostPort=$boundPort; humanProxyPort=$humanProxyPort; bots=249; role=$Mode} "$run/saturated.json"
                    if($server -and $Mode -eq 'Dedicated'){
                        $human=Start-Demo 'human' "--demo-join=$humanProxyPort"
                    }
                }
                'HUMAN' {$seenHuman=$data.occupied -eq 250 -and $data.seat -eq 0}
                'VERIFIED' {$verified=$data.bots -eq 249 -and $data.occupied -eq 250 -and $data.moved -eq 249 -and $data.rejoined -eq $Churn}
                'LINKS' {$links=$data}
                'HOLDING' {
                    $holdReady=$data.bots -eq 249 -and $data.occupied -eq 250
                }
                'CLOSED' {
                    $closed=$true
                    $cleanupDeadline=$clock.Elapsed.TotalSeconds+15
                    $closedTick=if($latest){[long]$latest.physicsTick}else{-1}
                }
            }
            Write-Host $line
        }

        if($human){
            [void]@(Read-Output $human)
            if($human.Process.HasExited){throw "Human client exited $($human.Process.ExitCode). See $run"}
        }
        if($HoldAtCapacity -and !$holding -and $holdReady -and $verified -and $seenHuman -and $peak -and $links){
            Assert-LinkMetrics
            $holding=$true
            Save-Json @{status='passed'; holdAtCapacity=$true; mode=$Mode; udpPort=$boundPort; humanProxyPort=$humanProxyPort;
                peak=$peak; links=$links; rejoined=$Churn} "$run/summary.json"
            Write-Host "Accepted 249 bots and one human. All bots remain active. Stop with Ctrl+C or create $cancel."
        }
        if($bots -and $bots.Process.HasExited -and !$bots.Pending -and ($bots.Process.ExitCode -ne 0 -or !$closed)){
            throw "Swarm process exited before graceful cleanup. See $run"
        }
        if($closed -and $latest -and $latest.physicsTick -gt $closedTick -and $latest.bots -eq 0){
            if(!$verified -or !$seenHuman -or !$peak -or !$links -or
               ($Mode -eq 'Dedicated' -and (!$links.humanProxy -or $links.humanProxy.toHost.forwarded -eq 0 -or
                $links.humanProxy.fromHost.forwarded -eq 0))){
                throw "Swarm acceptance did not complete. See $run"
            }
            Assert-LinkMetrics
            if($latest -and $latest.physicsTick -gt $closedTick -and $latest.bots -eq 0 -and ($latest.occupied -eq 1 -or ($HoldAtCapacity -and $latest.occupied -eq 0))){
                Save-Json @{status='passed'; holdAtCapacity=[bool]$HoldAtCapacity; mode=$Mode; udpPort=$boundPort; humanProxyPort=$humanProxyPort; peak=$peak; links=$links;
                    afterBotsClosed=$latest; rejoined=$Churn} "$run/summary.json"
                Write-Host "Passed. Port $boundPort, 249 bots, one human seat and zero bots after cleanup."
                if($KeepHumanProxy -and $humanProxyPort){
                    Write-Host "Human proxy remains on 127.0.0.1:$humanProxyPort. Stop with Ctrl+C or create $cancel."
                    while(!$bots.Process.HasExited -and !(Test-Path -LiteralPath $cancel)){
                        [void]@(Read-Output $bots)
                        Start-Sleep -Milliseconds 200
                    }
                }
                return
            }
        }
        Start-Sleep -Milliseconds 20
    }
    throw "Timed out waiting for admission or cleanup. See $run"
}finally{
    if($bots -and !$bots.Process.HasExited){
        [IO.File]::WriteAllText($cancel,'stop')
        [void]$bots.Process.WaitForExit(4000)
    }
    for($i=$owned.Count-1;$i -ge 0;--$i){
        $child=$owned[$i]
        if(!$child.Process.HasExited){
            $child.Process.Kill($true)
            [void]$child.Process.WaitForExit(5000)
        }
        [void]@(Read-Output $child)
        if($child.Errors.IsCompleted){
            $child.Errors.GetAwaiter().GetResult() | Set-Content -LiteralPath (Join-Path $run "$($child.Name).stderr.log")
        }
        $child.Process.Dispose()
    }
    if($attached){$attached.Dispose()}
}
