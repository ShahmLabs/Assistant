#Requires -RunAsAdministrator
#Requires -Version 7.0
param([switch]$Apply,[switch]$Restore)
$ErrorActionPreference='Stop'
if ($Apply -and $Restore) {throw 'Choose Apply or Restore'}
$report='D:\AI\Assistant\evidence\storage-priorities.log'
$critical=@{
    StartController='\HomeLab\Applications\AWAC\'
    StartGateway='\HomeLab\Applications\Assistant\'
    StartRouter='\HomeLab\Applications\Assistant\'
    CheckHealth='\HomeLab\Applications\Assistant\'
    CollectHealth='\HomeLab\Monitoring\Kuma\'
}
function Get-TaskWithoutPriority([xml]$xml) {
    $priority=$xml.Task.Settings.SelectSingleNode("*[local-name()='Priority']")
    if ($priority) {$null=$priority.ParentNode.RemoveChild($priority)}
    $xml.OuterXml
}
$from,$to=if ($Restore) {6,7} else {7,6}
foreach ($name in $critical.Keys) {
    $scope=@{TaskPath=$critical[$name];TaskName=$name}
    $task=Get-ScheduledTask @scope
    $settings=$task.Settings
    if ($settings.Priority -notin 6,7) {throw "Unexpected priority for $name"}
    $before=Export-ScheduledTask @scope
    $old=$settings.Priority
    if (($Apply -or $Restore) -and $old -eq $from) {
        $settings.Priority=$to
        Set-ScheduledTask @scope -Settings $settings | Out-Null
        $after=Export-ScheduledTask @scope
        if ((Get-TaskWithoutPriority $after) -cne (Get-TaskWithoutPriority $before) -or (Get-ScheduledTask @scope).Settings.Priority -ne $to) {
            $settings.Priority=$old
            Set-ScheduledTask @scope -Settings $settings | Out-Null
            throw "Unexpected task changes for $name"
        }
    }
    "$(Get-Date -Format o) $name $old -> $((Get-ScheduledTask @scope).Settings.Priority)" | Add-Content $report
}
