#Requires -Version 7.5
# Invoke the same guarded cache worker as the periodic task, without its cooldown.
$ErrorActionPreference='Stop'
$path='\HomeLab\Applications\AWAC\'
$periodic=Get-ScheduledTask -TaskPath $path -TaskName ReleaseCacheMemory
$worker=Join-Path $env:LOCALAPPDATA 'AWAC\MemoryPressure\Invoke-AwacMemoryRelief.ps1'
if ((Get-FileHash $worker).Hash -ne (Get-FileHash "$PSScriptRoot\cache-pressure.ps1").Hash) {
    throw 'Install the reviewed cache-pressure.ps1 worker first.'
}
$principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$hostPath='C:\Program Files\HomeLab\Maintenance\Coordinator\HLV.Coordinator.exe'
if ($periodic.Actions.Count -ne 1 -or $periodic.Actions[0].Execute -ine $hostPath -or
    $periodic.Actions[0].Arguments -cne '--cache' -or !(Test-Path -LiteralPath $hostPath)) {
    throw 'Install the HLV periodic cache action before registering on-demand relief.'
}
$action=New-ScheduledTaskAction -Execute $hostPath -Argument '--cache-demand'
Register-ScheduledTask -TaskPath $path -TaskName ReleaseCacheMemoryOnDemand -Action $action `
    -Principal $principal -Settings $periodic.Settings
