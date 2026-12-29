#Requires -Version 7.5
[CmdletBinding()]
param([switch]$Inspect, [switch]$OnDemand)
$ErrorActionPreference='Stop'

$targetMiB=5120
function Get-ReclaimMiB($available,$gaming,$busy) {
    if ($busy -or $available -ge $targetMiB) {return 0}
    $cap = if ($gaming) {128} elseif ($available -lt 3072) {512} else {256}
    $amount = [Math]::Min([double]$cap,[double]($targetMiB-$available))
    if ($amount -lt 64) {return 0}
    return [int]$amount
}

function Get-Pressure {
    $memory=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $disk=Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk -Filter "Name LIKE '% D:%'"
    $busy=!$disk -or $disk.PercentIdleTime -lt 25 -or $disk.AvgDiskQueueLength -gt 1 -or $disk.DiskReadBytesPersec -gt 32MB
    [pscustomobject]@{Available=$memory.AvailableMBytes;Busy=$busy}
}

$state=Join-Path $PSScriptRoot 'last-host-reclaim.json'
if (!$Inspect -and !$OnDemand -and (Test-Path -LiteralPath $state)) {
    $previous=Get-Content -LiteralPath $state -Raw | ConvertFrom-Json
    $delay=if ($previous.ExitCode -ne 0) {30}
           elseif ($previous.AttemptedMiB -lt $previous.RequestedMiB) {5}
           elseif ($previous.AvailableAfterMiB -lt ($previous.AvailableBeforeMiB+32)) {30}
           else {10}
    if ((Get-Date) - (Get-Item -LiteralPath $state).LastWriteTime -lt [timespan]::FromMinutes($delay)) {return}
}
# Scheduled and on-demand tasks share one reclaim budget.
if (!$Inspect) {
    $created=$false
    $guard=[Threading.Mutex]::new($false,'Local\AWAC-CacheReclaim',[ref]$created)
    if (!$created) { $guard.Dispose(); return }
}
try {
$pressure=Get-Pressure
if (!$Inspect -and ($pressure.Available -ge $targetMiB -or $pressure.Busy)) {return}
if (!(Get-Process vmmemWSL -ErrorAction SilentlyContinue)) {return}
$running=(& wsl.exe --list --running --quiet | Out-String).Replace([string][char]0,'')
if ($LASTEXITCODE -ne 0 -or $running -notmatch '(?m)^\s*docker-desktop\s*$') {return}
# Only idle application caches. Skip Ollama when a model worker is present.
$targets=@('open-webui','nextcloud-aio-collabora','kavita','photoprism','seerr',
           'local-lidarr','local-radarr','local-sonarr','local-prowlarr','local-audiobookshelf')
foreach ($service in 'ollama','ollama-cpu') {
    $processes=@(& docker.exe top $service -eo pid,comm 2>$null)
    if (!$LASTEXITCODE -and $processes.Count -eq 2 -and $processes[1] -match '^\s*\d+\s+ollama\s*$') {
        $targets+=$service
    }
}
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
    $rows=& wsl.exe -d docker-desktop -u root --exec grep -HE '^(usage_usec|file|file_mapped|shmem|file_dirty|file_writeback|workingset_refault_file|pgmajfault) ' @paths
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
    if ($before.Count -ne 8 -or $after.Count -ne 8 -or
        $before.file_dirty -or $before.file_writeback -or $after.file_dirty -or $after.file_writeback) {return 0}
    # Low CPU can mean waiting for disk. Leave recently faulted pages alone.
    if ($after.workingset_refault_file -ne $before.workingset_refault_file -or
        $after.pgmajfault -ne $before.pgmajfault) {return 0}
    $cpu=$after.usage_usec-$before.usage_usec
    if ($cpu -lt 0 -or $cpu -gt 50000) {return 0}
    # Bound the request to half of clean unmapped cache above a 64 MiB working set.
    $safe=foreach ($sample in $before,$after) {
        $sample.file - [Math]::Max($sample.file_mapped,$sample.shmem) - 64MB
    }
    $spare=($safe | Measure-Object -Minimum).Minimum
    return [int][Math]::Floor([Math]::Max(0.0,[double]$spare)/2MB)
}

$first=Read-Usage
Start-Sleep -Seconds 1
$last=Read-Usage
$gaming=[bool](Get-Process Client-Win64-Shipping -ErrorAction SilentlyContinue)
$current=Get-Pressure
$available=[Math]::Max($current.Available,$pressure.Available)
$budget=Get-ReclaimMiB $available $gaming ($current.Busy -or $pressure.Busy)
$plan=[ordered]@{}
foreach ($id in ($names.Keys | Sort-Object {$last[$_].file} -Descending)) {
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
foreach ($id in ($names.Keys | Sort-Object { $plan[$names[$_]] } -Descending)) {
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
} finally {
    if (!$Inspect) { $guard.Dispose() }
}
