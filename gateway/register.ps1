param([switch]$UpdateTriggers)
$ErrorActionPreference = 'Stop'
$labMcp = $env:LABMCP_SOURCE ?? 'D:/Projects/LabMCP'
$root = ($env:ASSISTANT_ROOT ?? 'D:\AI\Assistant')
$folder = '\HomeLab\Applications\Assistant\'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$log = 'Microsoft-Windows-TaskScheduler/Operational'
if (!(Get-WinEvent -ListLog $log).IsEnabled) { throw 'Task Scheduler history is required for exit monitoring.' }
$settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$serviceDir = 'C:\Program Files\HomeLab\Maintenance\Coordinator'
$tasks = [ordered]@{}
foreach ($role in 'Router','Gateway') {
    $name = if ($role -eq 'Router') { 'Assistant.Router.exe' } else { 'HomeLink.Gateway.exe' }
    $script = if ($role -eq 'Router') { 'router.py' } else { 'gateway.pyw' }
    $exe = Join-Path $serviceDir $name
    if ((Test-Path -LiteralPath $exe -PathType Leaf) -and
        $PSScriptRoot -in 'D:\Projects\Assistant\gateway','D:\Projects\ShahmLabs\Assistant\gateway' -and
        [IO.Path]::GetFullPath($labMcp) -eq 'D:\Projects\LabMCP') {
        $tasks[$role] = New-ScheduledTaskAction -Execute $exe -WorkingDirectory $root
    } else {
        $tasks[$role] = New-ScheduledTaskAction -Execute "$labMcp\.venv\Scripts\pythonw.exe" -Argument "-B $PSScriptRoot\$script" -WorkingDirectory $root
    }
}
foreach ($role in $tasks.Keys) {
    $name = "Start$role"
    # The Python job owner can exit with 0 when its Node child is killed.
    # Explicit scheduler stops have a separate status and should stay stopped.
    $exitFilter = "Data[@Name='ResultCode']='4294967295'"
    if ($role -eq 'Gateway') { $exitFilter += " or Data[@Name='ResultCode']='0'" }
    $query = "<QueryList><Query Path='$log'><Select Path='$log'>*[System[EventID=201] and EventData[Data[@Name='TaskName']='$folder$name' and ($exitFilter)]]</Select></Query></QueryList>"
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
if (!(Get-ScheduledTask -TaskPath $folder -TaskName CheckHealth -ErrorAction SilentlyContinue)) {
    $hostPath = 'C:\Program Files\HomeLab\Maintenance\HLV.TaskHost.exe'
    if (!(Test-Path -LiteralPath $hostPath -PathType Leaf)) { throw 'Run HomeLab setup before registering Assistant health checks.' }
    $action = New-ScheduledTaskAction -Execute $hostPath -Argument health -WorkingDirectory $root
    $interval = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Minutes 5)
    $limits = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskPath $folder -TaskName CheckHealth -Action $action -Settings $limits -Trigger $interval -Principal $principal
}
