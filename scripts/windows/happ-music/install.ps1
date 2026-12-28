# Run in the installed, private per-user folder on Samsung. No services or global changes.
param([ValidateSet("Inspect","Install","Status","Remove","StartClient")] [string]$Mode="Status")
$ErrorActionPreference="Stop"
$ProgressPreference="SilentlyContinue"
$task="Artem Control Center Happ Music"
$launcher="Panel-Happ-Start-20261228"
$dir=Join-Path $env:LOCALAPPDATA "ArtemHappMusic"
$py=Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\pythonw.exe"
$worker=Join-Path $dir "watch.py"
$app="C:\Program Files\FlyFrogLLC\Happ\Happ.exe"
$receipt=Join-Path $dir "acceptance.json"
$status=Join-Path $dir "status.json"
if($PSScriptRoot -ine $dir -or !(Test-Path -LiteralPath $py -PathType Leaf) -or
   !(Test-Path -LiteralPath $worker -PathType Leaf) -or
   ((Get-Item -LiteralPath $dir).Attributes -band [IO.FileAttributes]::ReparsePoint)){throw "Invalid installation"}
$sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$user=New-ScheduledTaskPrincipal -UserId $sid -LogonType Interactive -RunLevel Limited
$existing=Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue
$client=Get-ScheduledTask -TaskName $launcher -ErrorAction SilentlyContinue
$arguments='-I -B "{0}" --watch' -f $worker
function Test-Owner($t) {
    $id=$t.Principal.UserId
    if($id -ne $sid){
        $id=[Security.Principal.NTAccount]::new($id).Translate([Security.Principal.SecurityIdentifier]).Value
    }
    return $id -eq $sid -and $t.Principal.RunLevel -eq 'Limited' -and $t.Principal.LogonType -eq 'Interactive'
}
if($existing -and (!(Test-Owner $existing) -or $existing.Actions.Count -ne 1 -or
        $existing.Actions[0].Execute -ine $py -or $existing.Actions[0].Arguments -cne $arguments)){throw "Task collision"}
function Assert-Launcher($item) {
    if(!$item -or !(Test-Owner $item) -or $item.Actions.Count -ne 1 -or
       $item.Actions[0].Execute -ine $app -or $item.Actions[0].Arguments -cne '--autostart' -or
       $item.Actions[0].WorkingDirectory -ine (Split-Path -Parent $app) -or
       @($item.Triggers | Where-Object {$_}).Count -ne 0 -or
       $item.Settings.MultipleInstances -ne 'IgnoreNew' -or $item.State -eq 'Disabled'){
        throw "Launcher collision"
    }
}
if($client){Assert-Launcher $client}
if($Mode -eq "StartClient"){
    if(!$existing -or !$client -or $client.State -ne 'Ready' -or
       (Get-Process Happ -ErrorAction SilentlyContinue)){throw 'Client state changed'}
    Start-ScheduledTask -TaskName $launcher
    return
}
if($Mode -eq "Remove"){
    if($existing){
        if($existing.State -eq 'Running'){throw 'Wait for the running check to finish'}
        if(Test-Path $status){
            if((Get-Content -Raw -LiteralPath $status|ConvertFrom-Json).undo){throw 'Restore pending'}
        }
        Unregister-ScheduledTask -TaskName $task -Confirm:$false
    }
    # Never stop the owner's running client. On-demand launcher has no trigger.
    if($client -and $client.State -ne 'Running'){
        Unregister-ScheduledTask -TaskName $launcher -Confirm:$false
    }
    "Monitor removed. Existing Happ connection unchanged."
    return
}
if($Mode -eq "Inspect"){
    $one="$task Inspect"
    if(Get-ScheduledTask $one -ErrorAction SilentlyContinue){throw 'Inspection in progress'}
    $a=New-ScheduledTaskAction -Execute $py -Argument ('-I -B "{0}" --inspect' -f $worker) -WorkingDirectory $dir
    $c=New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $null=Register-ScheduledTask -TaskName $one -Action $a -Settings $c -Principal $user
    try{
        $since=[DateTime]::UtcNow
        Start-ScheduledTask $one
        for($n=0;$n -lt 100;$n++){
            Start-Sleep -Milliseconds 750
            if((Get-ScheduledTask $one).State -ne "Running" -and $n -gt 3){break}
        }
        if(!(Test-Path $receipt) -or (Get-Item $receipt).LastWriteTimeUtc -lt $since){throw "No fresh inspection"}
        Get-Content -LiteralPath $receipt -Raw
    }finally{Unregister-ScheduledTask -TaskName $one -Confirm:$false}
    return
}
if($Mode -eq "Install"){
    if($existing){throw "Monitor already present"}
    if(!(Test-Path $receipt) -or (Get-Item $receipt).LastWriteTimeUtc -lt [DateTime]::UtcNow.AddMinutes(-10)){throw 'Inspect first'}
    $read=Get-Content $receipt -Raw|ConvertFrom-Json
    if($read.error -or !(Test-Path (Join-Path $dir 'subscription.sha256')) -or
       !$read.best -or !$read.uiBest -or !$read.ownedPort -or !$read.https -or $read.rows -lt 2 -or
       ($read.checks -join ',') -ne 'ready,connected'){throw 'Readiness not confirmed'}
    $action=New-ScheduledTaskAction -Execute $py -Argument $arguments -WorkingDirectory $dir
    $timer=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 1)
    $logon=New-ScheduledTaskTrigger -AtLogOn -User $sid
    $settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 40) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $created=$false
    $registered=$false
    if(!(Test-Path -LiteralPath $app -PathType Leaf)){throw 'Missing Happ client'}
    try{
        if(!$client){
            $open=New-ScheduledTaskAction -Execute $app -Argument '--autostart' -WorkingDirectory (Split-Path -Parent $app)
            $once=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([timespan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
            # Demand only. Registering never launches a second Happ client.
            $null=Register-ScheduledTask -TaskName $launcher -Action $open -Principal $user -Settings $once
            $created=$true
        }
        Assert-Launcher (Get-ScheduledTask -TaskName $launcher)
        $null=Register-ScheduledTask -TaskName $task -Action $action -Trigger @($timer,$logon) -Principal $user -Settings $settings
        $registered=$true
        Start-ScheduledTask $task
    }catch{
        if($registered -and (Get-ScheduledTask $task).State -ne 'Running'){
            Unregister-ScheduledTask -TaskName $task -Confirm:$false
        }
        if($created -and (Get-ScheduledTask $launcher).State -ne 'Running' -and !(Get-ScheduledTask $task -ErrorAction SilentlyContinue)){
            Unregister-ScheduledTask -TaskName $launcher -Confirm:$false
        }
        throw
    }
    "Monitor installed"
    return
}
if($existing){
    $info=Get-ScheduledTaskInfo $task
    "worker="+$existing.State+" result="+$info.LastTaskResult+" last="+$info.LastRunTime.ToString("s")+" next="+$info.NextRunTime.ToString("s")
}
if(Test-Path $status){
    $s=Get-Content -LiteralPath $status -Raw |ConvertFrom-Json
    [ordered]@{result=$s.result;lastCycle=$s.last_cycle;checked=$s.checked;failures=@($s.failed|Where-Object {$_}).Count;
        cycles=@($s.cycles|Where-Object {$_}).Count;returnPending=[bool]$s.undo;nextCycle=$s.next}|ConvertTo-Json -Compress
}
