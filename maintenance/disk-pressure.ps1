#requires -Version 7.0
[CmdletBinding()]
param([switch]$Apply, [switch]$Restore)
$ErrorActionPreference='Stop'
if ($Apply -and $Restore) { throw 'Choose Apply or Restore' }
$backup='D:\AI\Assistant\backups\disk-pressure-v1'
$changes=@{}
$previous=@{
    'Run-PhotoPrism-AI-Hidden.vbs'='D39DB97ADF3C7EAA5444B6DB840999494025B0FF94D239D8285E884F37E80729'
    'Run-RecoveryRetention-Hidden.vbs'='4E3BA02756E1C57B11CCDBD49629DC98F575FEE9541704BFFB34F7B998D68426'
    'CompressNextcloudUploads.ps1'='294BFDA48CAA815E8EB0A0FB3E948317D45B575FB62B3FBE4285A2FAAFAACC0E'
    'MonitorNextcloud.ps1'='70C8569FE5B2DCE95E9277C93A38692AD72A0974B6933FA2723955FD0A64746D'
}
function Prepare-Change($path,$pin,$needle,$replacement) {
    $file=Get-Item -LiteralPath $path
    if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw "Unexpected link $path"}
    $saved=Join-Path $backup $file.Name
    $original=if(Test-Path -LiteralPath $saved){$saved}else{$path}
    if ((Get-FileHash -LiteralPath $original).Hash -ne $pin) {throw "Unexpected original $original"}
    $before=[IO.File]::ReadAllBytes($original)
    $text=[Text.Encoding]::UTF8.GetString($before)
    if ($text.Split([string]$needle,[StringSplitOptions]::None).Count -ne 2) {throw "Unexpected match count $path"}
    $newline=if ($text.Contains([char]13)) {[Environment]::NewLine}else{[string][char]10}
    $after=[Text.Encoding]::UTF8.GetBytes($text.Replace($needle,$replacement.ReplaceLineEndings($newline)))
    if ($path.EndsWith('.ps1')) {
        $errors=$null
        $null=[Management.Automation.Language.Parser]::ParseInput([Text.Encoding]::UTF8.GetString($after),[ref]$null,[ref]$errors)
        if ($errors) {throw $errors[0]}
    }
    $current=(Get-FileHash -LiteralPath $path).Hash
    $newHash=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($after))
    if ($current -notin $pin,$newHash -and $current -ne $previous[$file.Name]) {throw "Unexpected live revision $path"}
    if ($current -eq $newHash -and !(Test-Path -LiteralPath $saved)) {throw "Missing original $path"}
    if ($Restore) {$target=$before;$hash=$pin} else {$target=$after;$hash=$newHash}
    if ($current -ne $hash) {$changes[$path]=@{saved=$saved;before=$before;target=$target;current=$current;hash=$hash}}
    "$($file.Name) $current -> $hash"
}

# Run before launching Python or PowerShell and before acquiring any application lease.
$gate=@"
Sub WaitForStorage()
    Dim svc, disk, quiet, busy, found, mem, low
    On Error Resume Next
    Set svc = GetObject("winmgmts:\\.\root\cimv2")
    If Err.Number <> 0 Then Exit Sub
    quiet = 0
    Do
        low = False
        For Each mem In svc.ExecQuery("SELECT AvailableMBytes, CommitLimit, CommittedBytes FROM Win32_PerfFormattedData_PerfOS_Memory")
            low = CDbl(mem.AvailableMBytes) < 4096 Or CDbl(mem.CommitLimit) - CDbl(mem.CommittedBytes) < 4294967296.0
        Next
        found = False
        For Each disk In svc.ExecQuery("SELECT Name, PercentIdleTime, AvgDiskQueueLength FROM Win32_PerfFormattedData_PerfDisk_PhysicalDisk WHERE Name LIKE '% D:%'")
            found = True
            busy = low Or CDbl(disk.PercentIdleTime) < 10 Or CDbl(disk.AvgDiskQueueLength) >= 4
            If quiet = 0 And Not busy Then Exit Sub
            If Not low And CDbl(disk.PercentIdleTime) >= 25 And CDbl(disk.AvgDiskQueueLength) <= 1 Then
                quiet = quiet + 1
            Else
                quiet = 1
            End If
        Next
        If Err.Number <> 0 Or (Not found And Not low) Or quiet >= 3 Then Exit Sub
        WScript.Sleep DELAY
    Loop
End Sub
WaitForStorage
"@
$photo='D:\Docker\Automation\PhotoPrism-AI\Run-PhotoPrism-AI-Hidden.vbs'
$report='D:\Docker\Maintenance\WUD-Custom-Updates\Run-RecoveryRetention-Hidden.vbs'
$lf=[string][char]10
Prepare-Change $photo '893BD50A831F8CF405A56FC6BE916BAA33D7E74CE82A246E9BA15596A9925714' 'Dim shell, cmd, q' ($gate.Replace('DELAY','11000')+$lf+'Dim shell, cmd, q')
Prepare-Change $report 'B3EF1483B3250FF207F1EA731E0CFA6B3F9B61F03906B924ECD795C0D8AB6ACD' 'Set s = CreateObject' ($gate.Replace('DELAY','17000')+$lf+'Set s = CreateObject')

$scan=@"
        # Wait only between scans. A maintenance drain must still get its receipt.
        if (-not (Test-Path 'D:\Services\HEVC\State\MaintenanceDrain.request.json')) {
            `$disk = Get-CimInstance Win32_PerfFormattedData_PerfDisk_PhysicalDisk -Filter "Name LIKE '% D:%'" -ErrorAction SilentlyContinue
            `$mem = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory -ErrorAction SilentlyContinue
            if ((`$mem -and (`$mem.AvailableMBytes -lt 4096 -or (`$mem.CommitLimit - `$mem.CommittedBytes) -lt 4GB)) -or
                (`$disk -and (`$disk.PercentIdleTime -lt 10 -or `$disk.AvgDiskQueueLength -ge 4))) {
                Start-Sleep -Seconds 23
                continue
            }
        }
"@
Prepare-Change 'D:\Docker\Automation\Nextcloud-Media\CompressNextcloudUploads.ps1' 'A074BC78CF16D7CE3BDBB6656E9D780FD043E31184D1D58D036BEF13E3154718' '        # ORIGINAL-RETENTION-V25:' ($scan+$lf+'        # ORIGINAL-RETENTION-V25:')
$monitor='D:\Docker\Maintenance\Nextcloud\MonitorNextcloud.ps1'
$monitorSource=Join-Path $backup 'MonitorNextcloud.ps1'
if (!(Test-Path $monitorSource)) {$monitorSource=$monitor}
$originalText=[IO.File]::ReadAllText($monitorSource)
# docker ps already verifies engine connectivity and container listing.
$monitorText=$originalText.Replace("            `$null = & `$docker info --format '{{.ServerVersion}}' 2>`$null$lf            if (`$LASTEXITCODE -ne 0) { return `$false }$lf",'')
$monitorText=$monitorText.Replace('Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json -AsHashtable','Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json -AsHashtable -DateKind String')
$monitorText=$monitorText.Replace('# docker info may succeed','# docker ps may succeed')
Prepare-Change $monitor 'EE1B2028A65674DDE601E9F3B24550B2CB5E329B6BB4245D245718384D2F837D' $originalText $monitorText

if (!$Apply -and !$Restore) {return}
$null=New-Item -ItemType Directory -Path $backup -Force
foreach ($path in $changes.Keys) {
    $item=$changes[$path]
    if ((Get-FileHash -LiteralPath $path).Hash -ne $item.current) {throw "Changed during deployment $path"}
    if (!(Test-Path -LiteralPath $item.saved)) {[IO.File]::WriteAllBytes($item.saved,$item.before)}
    $tmp="$path.$([guid]::NewGuid()).tmp"
    [IO.File]::WriteAllBytes($tmp,$item.target)
    [IO.File]::Replace($tmp,$path,[NullString]::Value)
    if ((Get-FileHash -LiteralPath $path).Hash -ne $item.hash) {throw "Readback failed $path"}
}
