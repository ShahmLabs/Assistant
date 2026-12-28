#Requires -Version 7.5
# Invoke the same guarded cache worker as the periodic task, without its cooldown.
$ErrorActionPreference='Stop'
$path='\HomeLab\Applications\AWAC\'
$periodic=Get-ScheduledTask -TaskPath $path -TaskName ReleaseCacheMemory
$worker=Join-Path $env:LOCALAPPDATA 'AWAC\MemoryPressure\Invoke-AwacMemoryRelief.ps1'
if ((Get-FileHash $worker).Hash -ne (Get-FileHash "$PSScriptRoot\cache-pressure.ps1").Hash) {
    throw 'Install the reviewed cache-pressure.ps1 worker first.'
}
$arguments='-I -S -B -c "import subprocess as s,sys;sys.exit(s.call(sys.argv[1:],creationflags=s.CREATE_NO_WINDOW))" ' +
    '"C:\Program Files\PowerShell\7\pwsh.exe" -NoProfile -NonInteractive -WindowStyle Hidden -File "' + $worker + '" -OnDemand'
$principal=New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
$action=New-ScheduledTaskAction -Execute 'C:\Program Files\Python313\pythonw.exe' -Argument $arguments
Register-ScheduledTask -TaskPath $path -TaskName ReleaseCacheMemoryOnDemand -Action $action `
    -Principal $principal -Settings $periodic.Settings
