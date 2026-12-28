#Requires -Version 7.4
param([switch]$Apply, [switch]$Restore)
$ErrorActionPreference = 'Stop'
if ($Apply -and $Restore) { throw 'Choose Apply or Restore' }
$delays = [ordered]@{
    '\Docker Desktop Autostart' = 'PT20S'
    '\HomeLab\Docker\Networking\MaintainSharedNetwork' = 'PT45S'
    '\HomeLab\Monitoring\Notifications\RunServiceAPI' = 'PT10S'
    '\HomeLab\Monitoring\Notifications\RunServiceBridge' = 'PT15S'
    '\HomeLab\System\Startup\StartBitwarden' = 'PT30S'
    '\Custom - Startup - Steam' = 'PT1M'
    '\HomeLab\System\Startup\StartRustDeskTray' = 'PT2M'
}
$python = 'C:\Program Files\Python313\pythonw.exe'
$script = (Resolve-Path "$PSScriptRoot\..\startup.py").Path
$original = @('wscript.exe', '//B //Nologo "D:\Docker\Maintenance\Notification-ServiceAPI\Start-Bridge-Hidden.vbs"')
$gated = @($python, ('-I -S -B "{0}" bridge' -f $script))
$scheduler = New-Object -ComObject Schedule.Service
$scheduler.Connect()
foreach ($path in $delays.Keys) {
    $folder = $scheduler.GetFolder((Split-Path $path))
    $name = Split-Path $path -Leaf
    $task = $folder.GetTask($name)
    $definition = $task.Definition
    $trigger = $definition.Triggers.Item(1)
    $action = $definition.Actions.Item(1)
    if (!$task.Enabled -or $definition.Triggers.Count -ne 1 -or $trigger.Type -ne 9 -or
        $definition.Actions.Count -ne 1 -or $definition.Principal.LogonType -ne 3 -or
        $definition.Principal.RunLevel -ne 0 -or [string]$trigger.Delay -notin @('', 'PT0S', $delays[$path])) {
        throw "Unexpected task configuration for $path"
    }
    $delay = if ($Restore) { $delays[$path] } else { 'PT0S' }
    $changed = $trigger.Delay -ne $delay -and ($Restore -or $trigger.Delay)
    if ($changed) { $trigger.Delay = $delay }
    if ($name -eq 'RunServiceBridge') {
        $current = @($action.Path, $action.Arguments) -join ' '
        if ($current -notin @(($original -join ' '), ($gated -join ' '))) { throw "Unexpected action for $path" }
        $desired = if ($Restore) { $original } else { $gated }
        if ($current -ne ($desired -join ' ')) {
            $action.Path = $desired[0]
            $action.Arguments = $desired[1]
            $changed = $true
        }
    }
    if ($changed -and ($Apply -or $Restore)) {
        # Update in place with the existing interactive principal and ACL.
        $null = $folder.RegisterTaskDefinition($name, $definition, 4, $null, $null, 3, $null)
    }
    $actual = $folder.GetTask($name).Definition.Triggers.Item(1).Delay
    if (!$actual) { $actual = 'PT0S' }
    "$name $actual"
}
