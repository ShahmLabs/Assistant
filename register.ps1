$ErrorActionPreference = 'Stop'
$root = 'D:\AI\Assistant'
$folder = '\HomeLab\Applications\Assistant\'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$tasks = [ordered]@{
    Router = New-ScheduledTaskAction -Execute 'D:\Projects\AWAC\MCP\.venv\Scripts\pythonw.exe' -Argument "-B $PSScriptRoot\router.py" -WorkingDirectory $root
    Gateway = New-ScheduledTaskAction -Execute 'D:\Projects\AWAC\MCP\.venv\Scripts\pythonw.exe' -Argument "-B $PSScriptRoot\gateway.pyw" -WorkingDirectory $root
}
foreach ($role in $tasks.Keys) {
    $name = "Start$role"
    Register-ScheduledTask -TaskPath $folder -TaskName $name -Action $tasks[$role] -Settings $settings -Trigger $trigger -Principal $principal
    Start-ScheduledTask -TaskPath $folder -TaskName $name
}
