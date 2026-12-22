#Requires -Version 7.5
[CmdletBinding()]
param([switch]$Inspect)
$ErrorActionPreference='Stop'

function Get-ReclaimMiB($available,$inactive,$gaming,$busy) {
    if ($busy -or $available -ge 4096) {return 0}
    $cap = if ($gaming) {128} elseif ($available -lt 2048) {512} else {256}
    $amount = [Math]::Min([double]$cap,[Math]::Min([double](4096-$available),[Math]::Floor($inactive/2)))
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
$group='/sys/fs/cgroup/docker'
$stat=& wsl.exe -d docker-desktop -u root -- cat "$group/memory.stat"
$entry=@($stat -match '^inactive_file \d+$')
if ($LASTEXITCODE -ne 0 -or $entry.Count -ne 1) {return}
$inactive=[math]::Floor([long]($entry[0].Split(' ')[1])/1MB)
$gaming=[bool](Get-Process Client-Win64-Shipping -ErrorAction SilentlyContinue)
$current=Get-Pressure
$amount=Get-ReclaimMiB ([Math]::Max($current.Available,$pressure.Available)) $inactive $gaming ($current.Busy -or $pressure.Busy)
$result=[ordered]@{Time=(Get-Date -Format o);AvailableBeforeMiB=$current.Available;InactiveMiB=$inactive;Gaming=$gaming;RequestedMiB=$amount}
if ($Inspect) {return [pscustomobject]$result}
if (!$amount) {return}
$result|ConvertTo-Json|Set-Content -LiteralPath $state
& wsl.exe -d docker-desktop -u root -- sh -c "echo $($amount*1MB) swappiness=0 > $group/memory.reclaim"
$result.ExitCode=$LASTEXITCODE
Start-Sleep -Seconds 5
$result.AvailableAfterMiB=(Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory).AvailableMBytes
$result|ConvertTo-Json|Set-Content -LiteralPath $state
