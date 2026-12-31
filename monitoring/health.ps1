param([switch]$Monitor)
$ErrorActionPreference = 'Stop'
$labMcp = $env:LABMCP_SOURCE ?? 'D:/Projects/LabMCP'
$root = ($env:ASSISTANT_ROOT ?? 'D:\AI\Assistant')
function Read-RouterProbe([ValidateSet('--status','--awac-maintenance')][string]$Mode) {
    $start = [Diagnostics.ProcessStartInfo]::new("$labMcp\.venv\Scripts\python.exe")
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    foreach ($arg in '-B', "$PSScriptRoot\..\router.py", $Mode) { $start.ArgumentList.Add($arg) }
    $probe = [Diagnostics.Process]::Start($start)
    try {
        $output = $probe.StandardOutput.ReadToEndAsync()
        $probe.BeginErrorReadLine()
        if (!$probe.WaitForExit(30000)) {
            $probe.Kill()
            return $null
        }
        if ($probe.ExitCode -eq 0) { $output.GetAwaiter().GetResult() | ConvertFrom-Json }
    } finally { $probe.Dispose() }
}
function Read-Probe($Request) {
    try {
        $response = $Request.GetAwaiter().GetResult()
        try {
            if ($response.IsSuccessStatusCode) {
                $response.Content.ReadAsStringAsync().GetAwaiter().GetResult() | ConvertFrom-Json
            }
        } finally { $response.Dispose() }
    } catch { return $null }
}
function Get-AssistantConfigDrift($Source, $Runtime) {
    $files = [ordered]@{
        'openclaw.json' = 'state/openclaw.json'
        'runtime/main-settings.json' = 'state/agents/main/agent/settings.json'
        'runtime/package.json' = 'runtime/package.json'
        'runtime/package-lock.json' = 'runtime/package-lock.json'
    }
    foreach ($file in $files.Keys) {
        try {
            $sourceText = if ($file -eq 'openclaw.json') { & "$Source/config/Render-OpenClaw.ps1" } else { [IO.File]::ReadAllText("$Source/$file") }
            $expected = [System.Text.Json.Nodes.JsonNode]::Parse($sourceText)
            $live = [System.Text.Json.Nodes.JsonNode]::Parse([IO.File]::ReadAllText("$Runtime/$($files[$file])"))
            if ($file -eq 'openclaw.json') {
                # Gateway migrations update metadata and reorder the tool allowlist.
                foreach ($node in $expected, $live) {
                    $null = $node.Remove('meta')
                    $names = [string[]]@($node['tools']['allow'] | ForEach-Object ToJsonString)
                    [Array]::Sort($names, [StringComparer]::Ordinal)
                    $node['tools']['allow'] = [System.Text.Json.Nodes.JsonNode]::Parse('[' + ($names -join ',') + ']')
                }
            }
            if (![System.Text.Json.Nodes.JsonNode]::DeepEquals($expected, $live)) { $file }
        } catch { $file }
    }
}
# Share one timeout window. A slow endpoint must not delay starting the other probes.
$handler = [Net.Http.HttpClientHandler]::new()
$handler.UseProxy = $false
$handler.AllowAutoRedirect = $false
$client = [Net.Http.HttpClient]::new($handler)
$client.Timeout = [TimeSpan]::FromSeconds(15)
try {
    . "$PSScriptRoot/../config/Host.ps1"
    $localProbe = $client.GetAsync('http://127.0.0.1:18789/readyz')
    $tailProbe = $client.GetAsync("https://$($assistantHost):9446/healthz")
    $routerProbe = $client.GetAsync('http://127.0.0.1:18791/health')
    $modelProbe = $client.GetAsync('http://127.0.0.1:11434/api/ps')
    $configDrift = @(Get-AssistantConfigDrift (Split-Path -Parent $PSScriptRoot) $root)
    $gateway = Read-Probe $localProbe
    $router = Read-Probe $routerProbe
    $awac = Read-Probe $modelProbe
    $tailnet = Read-Probe $tailProbe
    $tailnetStatus = if ($tailProbe.IsCompletedSuccessfully) { [int]$tailProbe.Result.StatusCode }
} finally { $client.Dispose() }
$tailnetLive = $tailnetStatus -eq 200 -and $tailnet.ok
$upstreamDown = !$gateway.ready -and $tailnetStatus -in 502,503,504
# Retry only missing, read-only AWAC probes. Never replay inference or a push.
for ($attempt=0; $attempt -lt 2; $attempt++) {
    if ($attempt) {
        Start-Sleep -Seconds 2
        if (!$awac) {
            $awac = try {
                Invoke-RestMethod 'http://127.0.0.1:11434/api/ps' -NoProxy -MaximumRedirection 0 -TimeoutSec 5
            } catch { $null }
        }
    }
    if (!$attempt -or !$capacity) {
        $capacity = try { Read-RouterProbe '--status' } catch { $null }
    }
    if ($awac -and $capacity) { break }
}
$processes = Get-Process -Name openskydive,'Memory Compression',vmmemWSL -ErrorAction SilentlyContinue
$desktop = $processes | Where-Object { $_.ProcessName -eq 'openskydive' -and $_.Path -eq "$root\openSkydive\openskydive.exe" }
$workingSet = [ordered]@{ compression = $null; wsl = $null }
foreach ($process in $processes) {
    if ($process.ProcessName -eq 'Memory Compression') { $workingSet.compression = [int]($process.WorkingSet64 / 1MB) }
    if ($process.ProcessName -eq 'vmmemWSL') { $workingSet.wsl = [int]($process.WorkingSet64 / 1MB) }
}
function Get-LoopbackListener([uint16]$Port) {
    Get-CimInstance -Namespace root/StandardCimv2 -ClassName MSFT_NetTCPConnection -Filter "State=2 AND LocalAddress='127.0.0.1' AND LocalPort=$Port" -ErrorAction SilentlyContinue
}
$connected = $false
if ($desktop -and (Test-Path "$root\desktop\mcp.json")) {
    try {
        $port = (Get-Content "$root\desktop\mcp.json" -Raw | ConvertFrom-Json).port
        $connected = [bool](Get-LoopbackListener $port |
            Where-Object OwningProcess -In $desktop.Id)
    } catch { $connected = $false }
}
$awacUnavailable = !$awac -or $capacity.fault -or (!$capacity.controllerReady -and $capacity.blocker -ne 'model switching')
$planned = $false
if ($Monitor -and !$capacity.fault -and ($awacUnavailable -or $capacity.mode -in 'maintenance','training' -or
        $capacity.blocker -eq 'AWAC telemetry unavailable')) {
    $planned = try {
        $result = Read-RouterProbe '--awac-maintenance'
        $result -is [bool] -and $result
    } catch { $false }
}
$inference = if ($planned) { 'planned AWAC maintenance' }
    elseif ($awacUnavailable -or !$router.status) { 'unavailable' }
    elseif ($router.status -eq 'busy') { 'busy' }
    elseif ($capacity.blocker) { $capacity.blocker }
    elseif (!$awac.models) { 'no resident model' }
    else { 'admitting' }
$report = [ordered]@{
    time = Get-Date -Format o
    configDrift = $configDrift
    gatewayReady = [bool]$gateway.ready
    tailnetLive = $tailnetLive
    tailnetHttpStatus = $tailnetStatus
    router = $router.status
    gaming = [bool]$router.gaming
    waiting = $router.waiting
    speechCached = $router.speechCached
    speechFloorMiB = $router.speechFloorMiB
    inference = $inference
    capacity = $capacity
    workingSetMiB = $workingSet
    android = $null
    resident = @($awac.models | Select-Object name,context_length,residency_epoch)
    desktopListener = $connected
}
function Stop-IdleBrowser([datetime]$IdleBefore) {
    $port = 18800
    $ProfileName = 'openclaw'
    $marker = "$root\state\$ProfileName.activity"
    $last = (Get-Item -LiteralPath $marker -ErrorAction SilentlyContinue).LastWriteTimeUtc
    if (!$last -or $last -gt $IdleBefore) { return }
    if (!(Get-LoopbackListener $port)) { return }
    $browser = & "$PSScriptRoot\..\claw.ps1" browser --browser-profile $ProfileName status --json 2>$null | ConvertFrom-Json
    if (!$browser.running -or !$browser.headless -or $browser.profile -ne $ProfileName -or $browser.cdpPort -ne $port -or !$browser.pid) { return }
    $process = Get-Process -Id $browser.pid -ErrorAction SilentlyContinue
    # Direct gateway calls may record only the pre-launch tool hook.
    if (!$process -or $process.StartTime.ToUniversalTime() -gt $IdleBefore -or
        $process.StartTime.ToUniversalTime() -gt $last.AddSeconds(30) -or
        (Get-Item -LiteralPath $marker).LastWriteTimeUtc -ne $last) { return }
    $result = & "$PSScriptRoot\..\claw.ps1" browser --browser-profile $ProfileName stop --json 2>$null | ConvertFrom-Json
    if ($result.running -eq $false) { return 'closed' }
    return 'stop failed'
}

function Send-AssistantHeartbeat([string]$Endpoint, [string]$Failed) {
    # Only the host's loopback Kuma collector may receive the private push token.
    if ($Endpoint -cnotmatch '^http://127\.0\.0\.1:4301/api/push/[A-Za-z0-9_-]+(?:\?[^\r\n]*)?$') {
        return 'invalid endpoint'
    }
    $state = if ($Failed) { 'down' } else { 'up' }
    $message = if ($Failed) { "Unavailable components — $Failed" }
        elseif ($planned) { 'AWAC maintenance, other Assistant checks passed' }
        elseif ($router.gaming) { 'AWAC Game Mode' }
        elseif ($inference -eq 'model switching') { 'AWAC model switching' }
        else { 'Assistant ready' }
    $path = $Endpoint.Split('?')[0]
    $uri = "${path}?status=$state&msg=$([uri]::EscapeDataString($message))"
    try {
        $reply = Invoke-RestMethod -Uri $uri -TimeoutSec 12 -NoProxy -MaximumRedirection 0
        if ($reply.ok -eq $true) { return 'acknowledged' }
        return 'rejected'
    } catch { return 'unavailable' }
}

if ($Monitor) {
    # The desktop overlay is started on demand. An absent app is not an outage.
    $failed = @(
        if ($configDrift.Count) { 'Configuration drift' }
        if (!$gateway.ready) { 'OpenClaw' }
        if (!$tailnetLive -and !$upstreamDown) { 'Tailscale Serve' }
        if (!$router.status) { 'Inference router' }
        if (!$planned) {
            if ($awacUnavailable) { 'AWAC' }
            elseif ($capacity.blocker -eq 'AWAC telemetry unavailable') { 'AWAC telemetry' }
        }
        if ($desktop -and !$connected) { 'Desktop bridge' }
    ) -join ', '
    $push = "$root\state\kuma.url"
    if (Test-Path -LiteralPath $push) {
        $report.kuma = try {
            Send-AssistantHeartbeat (Get-Content -LiteralPath $push -Raw).Trim() $failed
        } catch { 'unavailable' }
    }
}
# CLI startup, phone inventory and idle cleanup are optional and can be slow on a busy SSD.
$android = if ($gateway.ready) {
    try {
        $list = & "$PSScriptRoot\..\claw.ps1" gateway call node.list --timeout 12000 --json 2>$null | ConvertFrom-Json
        if ($null -ne $list.nodes) {
            $phones = @($list.nodes | Where-Object platform -EQ 'android')
            [ordered]@{
                paired = @($phones | Where-Object paired).Count
                connected = @($phones | Where-Object connected).Count
                versions = @($phones | Where-Object connected | Select-Object -ExpandProperty version -Unique)
            }
        }
    } catch { $null }
}
$report.android = $android
if ($Monitor) {
    if ($gateway.ready) {
        $cutoff = [datetime]::UtcNow.AddMinutes(-2)
        $report.browserCleanup = try { Stop-IdleBrowser $cutoff } catch { 'unavailable' }
    }
    $route = "$root\state\phone-reminders.json"
    if ($android.connected -and (Test-Path $route)) {
        $report.reminders = try {
            $target = Get-Content $route -Raw | ConvertFrom-Json
            if ($phones | Where-Object { $_.connected -and $_.paired -and $_.nodeId -eq $target.nodeId }) {
                & "$PSScriptRoot\reminders.ps1" -NodeId $target.nodeId -JobId $target.jobId
            } else { 'offline' }
        } catch { 'unavailable' }
    }
    $file = "$root\logs\health.json"
    $last = if (Test-Path $file) {
        try { Get-Content $file -Raw | ConvertFrom-Json } catch [ArgumentException] { $null }
    }
    # Track delivery locally after publishing the independent service result.
    if (!$report.kuma -and $last.kuma) { $report.kuma = 'missing endpoint' }
    if ($report.kuma -and $report.kuma -ne 'acknowledged') {
        $failed = if ($failed) { "$failed, Kuma heartbeat" } else { 'Kuma heartbeat' }
    }
    $report.failed = $failed
    $report | ConvertTo-Json -Depth 4 | Set-Content "$file.tmp"
    Move-Item -LiteralPath "$file.tmp" -Destination $file -Force
    $history = "$root\logs\health.jsonl"
    if ((Test-Path $history) -and (Get-Item $history).Length -ge 1MB) {
        Move-Item -LiteralPath $history -Destination "$history.1" -Force
    }
    $report | ConvertTo-Json -Depth 4 -Compress | Add-Content -LiteralPath $history
    if ($failed -ne [string]$last.failed) {
        Add-Type -AssemblyName System.Windows.Forms
        $icon = [System.Windows.Forms.NotifyIcon]::new()
        try {
            $icon.Icon = [System.Drawing.SystemIcons]::Information
            $icon.Visible = $true
            $message = if ($failed) { "Unavailable components — $failed" } else { 'Assistant services recovered.' }
            $icon.ShowBalloonTip(7000, 'Local assistant', $message, [System.Windows.Forms.ToolTipIcon]::Info)
            Start-Sleep -Seconds 8
        } finally { $icon.Dispose() }
    }
    exit 0
}
$report | ConvertTo-Json -Depth 4
if ($configDrift.Count -or !$gateway.ready -or !$tailnetLive -or $inference -in 'unavailable','AWAC telemetry unavailable' -or !$awac.models -or !$connected) { exit 1 }
