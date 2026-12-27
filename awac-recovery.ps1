#Requires -Version 7.5
[CmdletBinding()]
param([switch]$Apply,[switch]$Restore)
$ErrorActionPreference='Stop'
if ($Apply -and $Restore) {throw 'Choose Apply or Restore'}
$path='C:\Program Files\HomeLab\AWAC\Controller\Recovery\Watch-Controller.ps1'
$backup="$path.before-pressure"
$pin='A69FD855FEC022684AA3C8F26936E5174C20F3614E95554F6A49E86B4F90D966'
$previous='C0F328AE0197F8929397C8CD864E4C0CC263394B86DA6FF1A39E744916B4A2C7'
$original=if (Test-Path -LiteralPath $backup) {$backup} else {$path}
$bytes=[IO.File]::ReadAllBytes($original)
if ([Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)) -ne $pin) {throw 'Unexpected watchdog source'}
$source=[Text.Encoding]::UTF8.GetString($bytes)
$start=$source.IndexOf('$lastRun =')
if ($start -lt 0) {throw 'Missing recovery guard'}
$watch=$source.Substring(0,$start)+@'
function Test-FailedLaunch($run) {
    # Task Scheduler can wrap exit 1 as HRESULT_FROM_WIN32(1).
    return $run.LastTaskResult -in 1,2147942401L,-2147024895 -and (Get-Date) -ge $run.LastRunTime.AddMinutes(2)
}

function Test-Headroom {
    $m=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $floor=if (Get-Process Client-Win64-Shipping -ErrorAction SilentlyContinue) {4096} else {2048}
    if (!$m -or $m.AvailableMBytes -lt $floor -or ($m.CommitLimit-$m.CommittedBytes) -lt 2GB -or $m.PagesInputPersec -gt 2048) {return $false}
    $disk=Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk -Filter "Name LIKE '% D:%'"
    return $disk -and $disk.PercentIdleTime -ge 25 -and $disk.AvgDiskQueueLength -le 1
}

$lastRun=Get-ScheduledTaskInfo -InputObject $controller
if (!(Test-FailedLaunch $lastRun)) {return}
# A single paging or disk spike should not cost the entire minute.
$stable=0
for ($sample=0; $sample -lt 6; $sample++) {
    if ($sample) { Start-Sleep -Seconds 5 }
    if (Test-Headroom) { $stable++ } else { $stable=0 }
    if ($stable -eq 2) { break }
}
if ($stable -lt 2) {return}
$controller=Get-ScheduledTask -TaskPath $controller.TaskPath -TaskName $controller.TaskName
if ($controller.State -ne 'Ready') {return}
$current=Get-ScheduledTaskInfo -InputObject $controller
if ($current.LastRunTime -ne $lastRun.LastRunTime -or !(Test-FailedLaunch $current)) {return}
Start-ScheduledTask -InputObject $controller
'@
$watch=$watch.ReplaceLineEndings([Environment]::NewLine)
$errors=$null
$null=[Management.Automation.Language.Parser]::ParseInput($watch,[ref]$null,[ref]$errors)
if ($errors) {throw $errors[0]}
$update=[Text.Encoding]::UTF8.GetBytes($watch)
$hash=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($update))
$current=(Get-FileHash -LiteralPath $path).Hash
if ($current -notin $pin,$previous,$hash) {throw 'Unknown installed watchdog'}
if (!$Apply -and !$Restore) {return $watch}
if ($Restore) {$update=$bytes;$hash=$pin}
if ($current -eq $hash) {return}
if (!(Test-Path -LiteralPath $backup)) {[IO.File]::Copy($path,$backup)}
$tmp="$path.$([guid]::NewGuid()).tmp"
[IO.File]::WriteAllBytes($tmp,$update)
if ((Get-FileHash -LiteralPath $path).Hash -ne $current) {throw 'Watchdog changed'}
[IO.File]::Replace($tmp,$path,[NullString]::Value)
if ((Get-FileHash -LiteralPath $path).Hash -ne $hash) {throw 'Watchdog readback failed'}
"Installed $hash"
