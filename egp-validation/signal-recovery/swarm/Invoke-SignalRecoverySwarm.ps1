#Requires -Version 7.2
[CmdletBinding(DefaultParameterSetName='Package')]
param(
    [Parameter(Mandatory, ParameterSetName='Package')][string]$GameExecutable,
    [Parameter(ParameterSetName='Package')][string]$PreparedProject,
    [Parameter(ParameterSetName='Package')][switch]$Quick,
    [Parameter(Mandatory, ParameterSetName='Attach')][string]$AttachHostLog,
    [Parameter(ParameterSetName='Attach')][ValidateRange(1,65535)][int]$HostPort,
    [Parameter(Mandatory, ParameterSetName='SelfTest')][switch]$SelfTest,
    [ValidateSet('Dedicated','Listen')][string]$Mode='Dedicated',
    [ValidateRange(0,249)][int]$Impaired=25,
    [ValidateRange(0,248)][int]$Churn=16,
    [ValidateRange(0,2147483647)][int]$Seed=1729,
    [ValidateRange(20,300)][int]$TimeoutSeconds=90,
    [ValidateRange(1,1800)][int]$SetupTimeoutSeconds=120,
    [Parameter(ParameterSetName='Attach')][switch]$KeepHumanProxy,
    [Parameter(ParameterSetName='Attach')][switch]$HoldAtCapacity,
    [string]$RunDirectory
)

$ErrorActionPreference='Stop'
if($HoldAtCapacity -and $KeepHumanProxy){throw 'Choose one interactive hold mode.'}
if($HoldAtCapacity -and !$PSBoundParameters.ContainsKey('Churn')){$Churn=0}
$botCount=if($Quick){2}else{249}
$occupied=$botCount+1
if($Quick){
    if(!$PSBoundParameters.ContainsKey('Impaired')){$Impaired=1}
    if(!$PSBoundParameters.ContainsKey('Churn')){$Churn=1}
    if($Impaired -gt $botCount -or $Churn -ge $botCount){throw 'Quick uses two bots. Choose at most two impaired bots and one reconnect.'}
}
if($PreparedProject){
    $PreparedProject=(Resolve-Path -LiteralPath $PreparedProject).Path
    foreach($inputFile in 'project.godot','demos/egp_demo/egp_demo.tscn'){
        if(!(Test-Path -LiteralPath (Join-Path $PreparedProject $inputFile) -PathType Leaf)){throw "Prepared project lacks $inputFile"}
    }
}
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
$owned=[Collections.Generic.List[object]]::new()
function Start-TestChild([string]$Name,[string]$Executable,[string]$Folder,[string[]]$Arguments,[bool]$Godot){
    $info=[Diagnostics.ProcessStartInfo]::new($Executable)
    $info.WorkingDirectory=$Folder
    $info.CreateNoWindow=$true
    $info.UseShellExecute=$false
    $info.RedirectStandardOutput=$true
    $info.RedirectStandardError=$true
    if($Godot){
        foreach($kind in 'DATA','CACHE','CONFIG'){
            $state=Join-Path $run "$Name-userdata/$kind"
            New-Item -ItemType Directory -Path $state -Force | Out-Null
            $info.Environment["XDG_${kind}_HOME"]=$state
        }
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
    $argsList=@('--headless','--rendering-method','dummy','--rendering-driver','dummy','--log-file',(Join-Path $run "$Name.engine.log"))
    if($PreparedProject){$argsList+=@('--path',$PreparedProject,'res://demos/egp_demo/egp_demo.tscn')}
    $argsList+=@('--','--demo-swarm','--demo-swarm-report',$Argument)
    Start-TestChild $Name $game $gameDir $argsList $true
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
    if($links.seed -ne $Seed -or $links.average.bots -ne ($botCount-$Impaired) -or $links.impaired.bots -ne $Impaired -or
       $links.average.rttSamples -ne $links.average.bots -or $links.impaired.rttSamples -ne $links.impaired.bots -or
       ($Impaired -gt 0 -and $Impaired -lt $botCount -and $links.impaired.meanRttMs -le $links.average.meanRttMs)){
        throw "The measured link cohorts did not match the requested profiles. See $run"
    }
    foreach($cohort in $links.average,$links.impaired){
        if($cohort.bots -gt 0 -and !($cohort.toHost.forwarded -gt 0 -and $cohort.fromHost.forwarded -gt 0 -and $cohort.meanRttMs -gt 0)){
            throw "Active bot cohort lacks bidirectional traffic or measured RTT. See $run"
        }
    }
    if($Mode -eq 'Dedicated' -and !($links.humanProxy.toHost.forwarded -gt 0 -and $links.humanProxy.fromHost.forwarded -gt 0)){
        throw "The dedicated human used no bidirectional proxy traffic. See $run"
    }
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

function Invoke-DotnetSetup([string]$Name,[string[]]$Arguments){
    $info=[Diagnostics.ProcessStartInfo]::new($dotnet)
    $info.UseShellExecute=$false
    $info.RedirectStandardOutput=$true
    $info.RedirectStandardError=$true
    foreach($argument in $Arguments){$info.ArgumentList.Add($argument)}
    $stdout=[IO.File]::Open("$run/$Name.log",'CreateNew','Write','ReadWrite')
    $stderr=$process=$null
    $copies=@()
    try {
        $stderr=[IO.File]::Open("$run/$Name.stderr.log",'CreateNew','Write','ReadWrite')
        $process=[Diagnostics.Process]::Start($info)
        $copies=@($process.StandardOutput.BaseStream.CopyToAsync($stdout); $process.StandardError.BaseStream.CopyToAsync($stderr))
        if(!$process.WaitForExit($SetupTimeoutSeconds*1000)){throw "$Name exceeded $SetupTimeoutSeconds seconds. See $run"}
        if($process.ExitCode -ne 0){throw "$Name failed (exit $($process.ExitCode)). See $run"}
    }finally{
        try {
            if($process){
                if(!$process.HasExited){
                    try { $process.Kill($true) } catch [InvalidOperationException] { if(!$process.HasExited){throw} }
                }
                if(!$process.WaitForExit(5000)){throw "Could not stop $Name PID $($process.Id)."}
                if($copies.Count -and ![Threading.Tasks.Task]::WaitAll($copies,5000)){throw "Timed out draining $Name logs."}
            }
        }finally{
            if($process){$process.Dispose()}
            if($stderr){$stderr.Dispose()}
            $stdout.Dispose()
        }
    }
}
try {
    $dotnet=(Get-Command dotnet -CommandType Application | Select-Object -First 1).Source
    if($PSCmdlet.ParameterSetName -eq 'Package'){
        $game=(Resolve-Path -LiteralPath $GameExecutable).Path
        if(!(Test-Path -LiteralPath $game -PathType Leaf)){throw "Game executable is missing: $game"}
    }
    $project=Join-Path $PSScriptRoot 'SignalRecoverySwarm.csproj'
    $gameSource=if($PreparedProject){$PreparedProject}else{Join-Path $root 'egp-project'}
    $liteNet=(Resolve-Path -LiteralPath (Join-Path $gameSource 'addons/gde_litenet/managed/LiteNetLib.dll')).Path
    $protocol=(Resolve-Path -LiteralPath (Join-Path $gameSource 'demos/egp_demo/DemoSwarmProtocol.cs')).Path
    Save-Json @{
        sourceProject=$gameSource; liteNet=@{path=$liteNet;sha256=(Get-FileHash -LiteralPath $liteNet).Hash};
        protocol=@{path=$protocol;sha256=(Get-FileHash -LiteralPath $protocol).Hash}
    } "$run/bot-inputs.json"
    Invoke-DotnetSetup 'build' @('build',$project,'-c','Release','--artifacts-path',$artifacts,'--configfile',(Join-Path $PSScriptRoot 'NuGet.Config'),
        '--disable-build-servers','-p:NuGetAudit=false',"-p:LiteNetAssembly=$liteNet","-p:SwarmProtocolSource=$protocol")
    $botAssembly=Join-Path $artifacts 'bin/SignalRecoverySwarm/release/SignalRecoverySwarm.dll'
    Invoke-DotnetSetup 'self-test' @($botAssembly,'--self-test')
}catch{
    Save-Json @{status='failed'; phase='setup'; error=$_.Exception.Message; children=@()} "$run/summary.json"
    throw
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
$gameDir=$null
$clientObservation=$null
$pendingSummary=$null
$failure=$null
$cancel=Join-Path $run 'cancel-bots'
try {
    if($PSCmdlet.ParameterSetName -eq 'Package'){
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
                $botArguments=@($botAssembly,'--port',"$boundPort",'--bots',"$botCount",
                    '--impaired',"$Impaired",'--churn',"$Churn",'--seed',"$Seed",'--with-human',
                    '--timeout-seconds',"$TimeoutSeconds",'--cancel-file',$cancel)
                if($Mode -eq 'Dedicated'){$botArguments+=@('--human-proxy')}
                if($HoldAtCapacity){$botArguments+=@('--hold-at-capacity')}
                $bots=Start-TestChild 'bots' $dotnet $root $botArguments $false
            }elseif(!$saturated -and $Mode -eq 'Dedicated' -and $sample.occupied -ne $sample.bots){
                throw 'A human connected before the bot fleet was ready.'
            }
            if($saturated -and $sample.bots -eq $botCount -and $sample.occupied -eq $occupied -and
               $sample.botsWithInput -eq $botCount -and $sample.inputPackets -ge $botCount -and $sample.entities -ge 32768){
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
                    if((!$Quick -and !$overflowRejected) -or $data.bots -ne $botCount -or $data.uniquePeerIds -ne $botCount -or
                       $data.uniquePorts -ne $botCount -or $data.uniqueServerEndpoints -ne $botCount -or $data.moved -ne $botCount){throw 'The bot capacity or movement proof failed.'}
                    $saturated=$true
                    if($Mode -eq 'Dedicated' -and !$humanProxyPort){throw 'Human relay is absent.'}
                    Save-Json @{hostPort=$boundPort; humanProxyPort=$humanProxyPort; bots=$botCount; role=$Mode} "$run/saturated.json"
                    if($server -and $Mode -eq 'Dedicated'){
                        $human=Start-Demo 'human' "--demo-join=$humanProxyPort"
                    }
                }
                'HUMAN' {$seenHuman=$data.occupied -eq $occupied -and $data.seat -eq 0}
                'VERIFIED' {$verified=$data.bots -eq $botCount -and $data.occupied -eq $occupied -and $data.moved -eq $botCount -and $data.rejoined -eq $Churn}
                'LINKS' {$links=$data}
                'HOLDING' {
                    $holdReady=$data.bots -eq $botCount -and $data.occupied -eq $occupied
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
            foreach($line in @(Read-Output $human)){
                if(!$line.StartsWith('EGP_SWARM ')){continue}
                $observation=$line.Substring(10) | ConvertFrom-Json -ErrorAction Stop
                if($observation.role -ceq 'client' -and $observation.fieldFrames -gt 0 -and
                   $observation.serverTick -gt 0 -and $observation.rxBytes -gt 0 -and $observation.peers -gt 0 -and
                   $observation.occupied -eq $occupied -and $observation.bots -eq $botCount){
                    $clientObservation=$observation
                }
            }
            if($human.Process.HasExited){throw "Human client exited $($human.Process.ExitCode). See $run"}
        }
        if($HoldAtCapacity -and !$holding -and $holdReady -and $verified -and $seenHuman -and $peak -and $links){
            Assert-LinkMetrics
            $holding=$true
            Save-Json @{status='passed'; quick=[bool]$Quick; botCount=$botCount; holdAtCapacity=$true; phase='at-capacity'; cleanupComplete=$false; mode=$Mode; udpPort=$boundPort; humanProxyPort=$humanProxyPort;
                peak=$peak; links=$links; rejoined=$Churn} "$run/summary.json"
            Write-Host "Accepted 249 bots and one human. All bots remain active. Stop with Ctrl+C or create $cancel."
        }
        if($bots -and $bots.Process.HasExited -and !$bots.Pending -and ($bots.Process.ExitCode -ne 0 -or !$closed)){
            throw "Swarm process exited before graceful cleanup. See $run"
        }
        if($closed -and $latest -and $latest.physicsTick -gt $closedTick -and $latest.bots -eq 0){
            if(!$verified -or !$seenHuman -or !$peak -or !$links){throw "Swarm acceptance did not complete. See $run"}
            if($human -and !$clientObservation){throw "Owned human client provided no decoded field frame at occupancy $occupied. See $run"}
            Assert-LinkMetrics
            if($latest.occupied -eq 1 -or ($HoldAtCapacity -and $latest.occupied -eq 0)){
                $pendingSummary=[ordered]@{status='passed'; quick=[bool]$Quick; botCount=$botCount; holdAtCapacity=[bool]$HoldAtCapacity; mode=$Mode;
                    udpPort=$boundPort; humanProxyPort=$humanProxyPort; peak=$peak; links=$links; clientObservation=$clientObservation;
                    afterBotsClosed=$latest; rejoined=$Churn; phase='human-proxy-active'; cleanupComplete=$false}
                if($KeepHumanProxy -and $humanProxyPort){
                    Save-Json $pendingSummary "$run/summary.json"
                    Write-Host "Human proxy remains on 127.0.0.1:$humanProxyPort. Stop with Ctrl+C or create $cancel."
                    while(!$bots.Process.HasExited -and !(Test-Path -LiteralPath $cancel)){
                        [void]@(Read-Output $bots)
                        Start-Sleep -Milliseconds 200
                    }
                }
                break
            }
        }
        Start-Sleep -Milliseconds 20
    }
    if(!$pendingSummary){throw "Timed out waiting for admission or cleanup. See $run"}
}catch{
    $failure=$_.Exception.Message
    throw
}finally{
    $cleanupErrors=[Collections.Generic.List[string]]::new()
    $childResults=[Collections.Generic.List[object]]::new()
    if($bots -and !$bots.Process.HasExited){
        try {
            [IO.File]::WriteAllText($cancel,'stop')
            [void]$bots.Process.WaitForExit(4000)
        }catch{ $cleanupErrors.Add($_.Exception.Message) }
    }
    for($i=$owned.Count-1;$i -ge 0;--$i){
        $child=$owned[$i]
        try {
            $killed=$false
            if(!$child.Process.HasExited){
                try { $child.Process.Kill($true); $killed=$true } catch [InvalidOperationException] { if(!$child.Process.HasExited){throw} }
            }
            if(!$child.Process.WaitForExit(5000)){throw "Owned $($child.Name) PID $($child.Process.Id) is still running."}
            [void]@(Read-Output $child)
            if(!$child.Errors.Wait(5000)){throw "Timed out draining $($child.Name) stderr."}
            $child.Errors.GetAwaiter().GetResult() | Set-Content -LiteralPath (Join-Path $run "$($child.Name).stderr.log")
            $childResults.Add([ordered]@{role=$child.Name; pid=$child.Process.Id; exit=$child.Process.ExitCode; stoppedByRunner=$killed})
            if($pendingSummary -and (($killed -and $child.Name -eq 'bots') -or (!$killed -and $child.Process.ExitCode -ne 0))){
                throw "Owned $($child.Name) did not exit as expected (exit $($child.Process.ExitCode), forced=$killed)."
            }
            $diagnostics=@($child.Log,"$run/$($child.Name).stderr.log","$run/$($child.Name).engine.log") | Where-Object {Test-Path -LiteralPath $_ -PathType Leaf}
            $engineError=$diagnostics | ForEach-Object {Select-String -LiteralPath $_ -Pattern '^\s*(?:(?:SCRIPT|USER|SHADER) )?ERROR:' | Select-Object -First 1} | Select-Object -First 1
            if($engineError){throw "$($child.Name) logged $($engineError.Line)"}
        }catch{ $cleanupErrors.Add($_.Exception.Message) }finally{ $child.Process.Dispose() }
    }
    if($attached){$attached.Dispose()}
    if($failure -or $cleanupErrors.Count){
        Save-Json @{status='failed'; mode=$Mode; quick=[bool]$Quick; error=$failure; cleanupErrors=$cleanupErrors; children=$childResults} "$run/summary.json"
        if(!$failure){throw ($cleanupErrors -join ' | ')}
    }elseif($pendingSummary){
        $pendingSummary.phase='finished'
        $pendingSummary.cleanupComplete=$true
        $pendingSummary.children=$childResults
        Save-Json $pendingSummary "$run/summary.json"
        Write-Host "Passed. Port $boundPort, $botCount bots, one human seat and zero bots after cleanup."
    }
}
