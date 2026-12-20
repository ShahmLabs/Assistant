param([switch]$UpdateTriggers)
$ErrorActionPreference = 'Stop'
$root = 'D:\AI\Assistant'
$folder = '\HomeLab\Applications\Assistant\'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$log = 'Microsoft-Windows-TaskScheduler/Operational'
if (!(Get-WinEvent -ListLog $log).IsEnabled) { throw 'Task Scheduler history is required for exit monitoring.' }
$settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$tasks = [ordered]@{
    Router = New-ScheduledTaskAction -Execute 'D:\Projects\AWAC\MCP\.venv\Scripts\pythonw.exe' -Argument "-B $PSScriptRoot\router.py" -WorkingDirectory $root
    Gateway = New-ScheduledTaskAction -Execute 'D:\Projects\AWAC\MCP\.venv\Scripts\pythonw.exe' -Argument "-B $PSScriptRoot\gateway.pyw" -WorkingDirectory $root
}
foreach ($role in $tasks.Keys) {
    $name = "Start$role"
    # The scheduler records forced termination as a successful action with exit code -1.
    $query = "<QueryList><Query Path='$log'><Select Path='$log'>*[System[EventID=201] and EventData[Data[@Name='TaskName']='$folder$name' and Data[@Name='ResultCode']='4294967295']]</Select></Query></QueryList>"
    $recovery = New-CimInstance -CimClass (Get-CimClass -Namespace Root/Microsoft/Windows/TaskScheduler -ClassName MSFT_TaskEventTrigger) -ClientOnly -Property @{
        Enabled = $true
        Delay = 'PT10S'
        Subscription = $query
    }
    if ($UpdateTriggers) {
        Set-ScheduledTask -TaskPath $folder -TaskName $name -Trigger @($trigger, $recovery)
        continue
    }
    Register-ScheduledTask -TaskPath $folder -TaskName $name -Action $tasks[$role] -Settings $settings -Trigger @($trigger, $recovery) -Principal $principal
    Start-ScheduledTask -TaskPath $folder -TaskName $name
}
