# Called by CheckHealth only when the owner's paired phone is online.
param([Parameter(Mandatory)][string]$NodeId, [Parameter(Mandatory)][string]$JobId)
$ErrorActionPreference = 'Stop'
$cli = "$PSScriptRoot\..\claw.ps1"
$cursor = 'D:\AI\Assistant\logs\reminder-delivery.json'
$last = if (Test-Path $cursor) { Get-Content $cursor -Raw | ConvertFrom-Json }
$runs = & $cli cron runs --id $JobId --limit 12 --timeout 5000 --json 2>$null | ConvertFrom-Json
if ($LASTEXITCODE -or !$runs) { return 'history unavailable' }
$since = [DateTimeOffset]::UtcNow.AddDays(-1).ToUnixTimeMilliseconds()
$run = $runs.entries | Where-Object {
    $_.action -eq 'finished' -and $_.jobId -eq $JobId -and $_.ts -gt $since -and
    $_.ts -gt $last.ts -and ($_.status -eq 'error' -or ($_.status -eq 'ok' -and
        $_.summary -and $_.summary.Trim() -notin 'HEARTBEAT_OK', 'Automation scratch is explicitly empty'))
} | Sort-Object ts -Descending | Select-Object -First 1
if (!$run) { return 'quiet' }
$message = if ($run.status -eq 'error') { 'Reminder check failed. Open Automations for details.' }
    else { 'Reminder ready. Open Automations to review.' }
$request = @{
    nodeId = $NodeId
    command = 'system.notify'
    timeoutMs = 5000
    idempotencyKey = "reminder-$JobId-$($run.ts)"
    params = @{title = 'OpenClaw'; body = $message; delivery = 'system'; priority = 'passive'}
} | ConvertTo-Json -Depth 3 -Compress
$reply = & $cli gateway call node.invoke --params $request --timeout 7500 --json 2>$null | ConvertFrom-Json
if ($LASTEXITCODE -or !$reply.ok) { return 'waiting for acknowledgement' }
@{ts = $run.ts; acknowledged = Get-Date -Format o} | ConvertTo-Json | Set-Content "$cursor.tmp"
Move-Item -LiteralPath "$cursor.tmp" -Destination $cursor -Force
return 'acknowledged'
