# Windows contract regression. Every task operation is a local stub.
$ErrorActionPreference='Stop'
$root=Join-Path ([IO.Path]::GetTempPath()) ('happ-reinstall-'+[guid]::NewGuid().ToString('N'))
$under=Join-Path $root 'ArtemHappMusic'
$previous=$env:LOCALAPPDATA
$jobs=@{}
$starts=[Collections.Generic.List[string]]::new()
function New-ScheduledTaskPrincipal($UserId,$LogonType,$RunLevel){
    [pscustomobject]@{UserId=$UserId;LogonType=$LogonType;RunLevel=$RunLevel}
}
function New-ScheduledTaskAction($Execute,$Argument,$WorkingDirectory){
    [pscustomobject]@{Execute=$Execute;Arguments=$Argument;WorkingDirectory=$WorkingDirectory}
}
function New-ScheduledTaskTrigger([switch]$Once,$At,$RepetitionInterval,[switch]$AtLogOn,$User){'timer'}
function New-ScheduledTaskSettingsSet($MultipleInstances,$ExecutionTimeLimit,[switch]$StartWhenAvailable,
        [switch]$AllowStartIfOnBatteries,[switch]$DontStopIfGoingOnBatteries){
    [pscustomobject]@{MultipleInstances=$MultipleInstances;ExecutionTimeLimit=$ExecutionTimeLimit}
}
function Get-ScheduledTask($TaskName,$ErrorAction){$jobs[$TaskName]}
function Register-ScheduledTask($TaskName,$Action,$Principal,$Settings,$Trigger){
    if($jobs[$TaskName]){throw 'duplicate registration'}
    $jobs[$TaskName]=[pscustomobject]@{Actions=@($Action);Principal=$Principal;Settings=$Settings;Triggers=$Trigger;State='Ready'}
}
function Start-ScheduledTask($TaskName){$starts.Add($TaskName)}
function Unregister-ScheduledTask($TaskName,$Confirm){$jobs.Remove($TaskName)}
function Test-Path($LiteralPath,$PathType){
    if($LiteralPath -eq 'C:\Program Files\FlyFrogLLC\Happ\Happ.exe' -or
       $LiteralPath -eq "$root\Programs\Python\Python312\pythonw.exe"){return $true}
    Microsoft.PowerShell.Management\Test-Path -LiteralPath $LiteralPath
}
function Assert-Case([bool]$ok,$label){if(!$ok){throw $label}}
try{
    $env:LOCALAPPDATA=$root
    $null=New-Item -ItemType Directory -Path $under
    Copy-Item -LiteralPath "$PSScriptRoot\install.ps1","$PSScriptRoot\watch.py" -Destination $under
    $scriptFile=Join-Path $under 'install.ps1'
    $openTask='Panel-Happ-Start-20261228'
    $watchTask='Artem Control Center Happ Music'
    ('a'*64)|Set-Content -LiteralPath "$under\subscription.sha256" -Encoding ASCII
    @{best=$true;uiBest=$true;ownedPort=$true;https=$true;rows=8;checks=@('ready','connected')}|
        ConvertTo-Json|Set-Content -LiteralPath "$under\acceptance.json" -Encoding ASCII
    foreach($n in 1,2){
        $null=& $scriptFile -Mode Install
        Assert-Case ($jobs.Count -eq 2 -and $jobs.ContainsKey($openTask)) 'missing launcher'
        $item=$jobs[$openTask]
        Assert-Case (!$item.Triggers -and $item.Principal.LogonType -eq 'Interactive' -and
            $item.Principal.RunLevel -eq 'Limited' -and $item.Actions[0].Arguments -eq '--autostart') 'unsafe launcher'
        Assert-Case ($jobs[$watchTask].Triggers.Count -eq 2 -and $starts.Count -eq $n -and
            !($starts -contains $openTask)) 'unexpected launch'
        $null=& $scriptFile -Mode Remove
        Assert-Case ($jobs.Count -eq 0) 'incomplete removal'
    }
    $item.Actions[0].Execute='wrong.exe'
    $jobs[$openTask]=$item
    $refused=$false
    try{& $scriptFile -Mode Install}catch{$refused=$_.Exception.Message -eq 'Launcher collision'}
    Assert-Case ($refused -and $jobs.Count -eq 1) 'foreign launcher overwritten'
    $item.Actions[0].Execute='C:\Program Files\FlyFrogLLC\Happ\Happ.exe'
    $item.State='Running'
    $null=& $scriptFile -Mode Install
    $null=& $scriptFile -Mode Remove
    Assert-Case ($jobs.Count -eq 1 -and $jobs[$openTask].State -eq 'Running') 'running launcher removed'
    'PASS install / remove / install, collision safety, running client preserved'
}finally{
    $env:LOCALAPPDATA=$previous
    $resolved=(Resolve-Path -LiteralPath $root).Path
    if($resolved -eq [IO.Path]::GetFullPath($root) -and (Split-Path -Leaf $resolved) -match '^happ-reinstall-[a-f0-9]{32}$' -and
       !((Get-Item -LiteralPath $root).Attributes -band [IO.FileAttributes]::ReparsePoint)){
        foreach($file in 'acceptance.json','watch.py','install.ps1','subscription.sha256'){
            $path=Join-Path $under $file
            if([IO.File]::Exists($path)){[IO.File]::Delete($path)}
        }
        [IO.Directory]::Delete($under,$false)
        [IO.Directory]::Delete($root,$false)
    }
}
