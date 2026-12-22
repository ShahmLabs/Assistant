#Requires -Version 7.5
[CmdletBinding()]
param([switch]$Inspect)
$ErrorActionPreference='Stop'

function Get-ReclaimMiB($available,$gaming,$busy) {
    if ($busy -or $available -ge 4096) {return 0}
    $cap = if ($gaming) {128} elseif ($available -lt 2048) {512} else {256}
    $amount = [Math]::Min([double]$cap,[double](4096-$available))
    if ($amount -lt 64) {return 0}
    return [int]$amount
}

function Get-Pressure {
    $memory=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $disk=Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk -Filter "Name LIKE '% D:%'"
    $busy=!$disk -or $disk.PercentIdleTime -lt 25 -or $disk.AvgDiskQueueLength -gt 1 -or $memory.PagesInputPersec -gt 2048
    [pscustomobject]@{Available=$memory.AvailableMBytes;Busy=$busy}
}

$state=Join-Path $PSScriptRoot 'last-host-reclaim.json'
if (!$Inspect -and (Test-Path -LiteralPath $state)) {
    $previous=Get-Content -LiteralPath $state -Raw | ConvertFrom-Json
    $delay=if ($previous.ExitCode -ne 0 -or $previous.AvailableAfterMiB -lt ($previous.AvailableBeforeMiB+32)) {30} else {10}
    if ((Get-Date) - (Get-Item -LiteralPath $state).LastWriteTime -lt [timespan]::FromMinutes($delay)) {return}
}
$pressure=Get-Pressure
if (!$Inspect -and ($pressure.Available -ge 4096 -or $pressure.Busy)) {return}
if (!(Get-Process vmmemWSL -ErrorAction SilentlyContinue)) {return}
$running=(& wsl.exe --list --running --quiet | Out-String).Replace([string][char]0,'')
if ($LASTEXITCODE -ne 0 -or $running -notmatch '(?m)^\s*docker-desktop\s*$') {return}
# Inspect only background applications. Never reclaim the parent cgroup,
# inference workers, databases, network services or the monitoring stack.
$targets=@('open-webui','nextcloud-aio-collabora','kavita','photoprism','seerr',
           'local-lidarr','local-radarr','local-sonarr','local-prowlarr','local-audiobookshelf')
$names=@{}
$paths=foreach ($row in (& docker.exe ps --no-trunc --format '{{.ID}} {{.Names}}')) {
    if ($row -cmatch '^([a-f0-9]{64}) (\S+)$' -and $Matches[2] -cin $targets) {
        $id=$Matches[1]
        $names[$id]=$Matches[2]
        "/sys/fs/cgroup/docker/$id/cpu.stat"
        "/sys/fs/cgroup/docker/$id/memory.stat"
    }
}
if ($LASTEXITCODE -or !$paths) {return}

function Read-Usage {
    $usage=@{}
    $rows=& wsl.exe -d docker-desktop -u root --exec grep -HE '^(usage_usec|inactive_file|file_dirty|file_writeback|workingset_refault_file|pgmajfault) ' @paths
    if ($LASTEXITCODE) {return $usage}
    foreach ($row in $rows) {
        if ($row -cmatch '^/sys/fs/cgroup/docker/([a-f0-9]{64})/(cpu|memory)\.stat:(\w+) (\d+)$') {
            $id=$Matches[1]
            if (!$usage[$id]) {$usage[$id]=@{}}
            $usage[$id][$Matches[3]]=[long]$Matches[4]
        }
    }
    return $usage
}

function Get-IdleCacheMiB($before,$after) {
    if ($before.Count -ne 6 -or $after.Count -ne 6 -or
        $before.file_dirty -or $before.file_writeback -or $after.file_dirty -or $after.file_writeback) {return 0}
    # Low CPU can mean waiting for disk. Leave recently faulted pages alone.
    if ($after.workingset_refault_file -ne $before.workingset_refault_file -or
        $after.pgmajfault -ne $before.pgmajfault) {return 0}
    $cpu=$after.usage_usec-$before.usage_usec
    if ($cpu -lt 0 -or $cpu -gt 50000) {return 0}
    $cold=[Math]::Min([long]$after.inactive_file,[long]$before.inactive_file)
    return [int][Math]::Floor($cold/2MB)
}

$first=Read-Usage
Start-Sleep -Seconds 1
$last=Read-Usage
$gaming=[bool](Get-Process Client-Win64-Shipping -ErrorAction SilentlyContinue)
$current=Get-Pressure
$available=[Math]::Max($current.Available,$pressure.Available)
$budget=Get-ReclaimMiB $available $gaming ($current.Busy -or $pressure.Busy)
$plan=[ordered]@{}
foreach ($id in ($names.Keys | Sort-Object {$last[$_].inactive_file} -Descending)) {
    $size=[Math]::Min($budget,(Get-IdleCacheMiB $first[$id] $last[$id]))
    if ($size -lt 8) {continue}
    $plan[$names[$id]]=$size
    $budget-=$size
}
$amount=($plan.Values | Measure-Object -Sum).Sum
$result=[ordered]@{Time=(Get-Date -Format o);AvailableBeforeMiB=$current.Available;Gaming=$gaming;RequestedMiB=$amount;Targets=$plan}
if ($Inspect) {return [pscustomobject]$result}
if (!$amount) {return}
$result|ConvertTo-Json|Set-Content -LiteralPath $state
$result.ExitCode=0
$result.AttemptedMiB=0
foreach ($id in $names.Keys) {
    $size=$plan[$names[$id]]
    if (!$size) {continue}
    $now=Get-Pressure
    $remaining=Get-ReclaimMiB $now.Available $gaming $now.Busy
    if (!$remaining) {break}
    $size=[Math]::Min($size,$remaining)
    $result.AttemptedMiB+=$size
    & wsl.exe -d docker-desktop -u root --exec sh -c "echo $($size*1MB) swappiness=0 > /sys/fs/cgroup/docker/$id/memory.reclaim"
    if ($LASTEXITCODE) {$result.ExitCode=$LASTEXITCODE;break}
}
Start-Sleep -Seconds 5
$result.AvailableAfterMiB=(Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory).AvailableMBytes
$result|ConvertTo-Json|Set-Content -LiteralPath $state
