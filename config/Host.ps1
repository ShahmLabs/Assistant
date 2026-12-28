$assistantHost = $env:ASSISTANT_HOST
$localSettings = Join-Path $PSScriptRoot '..\.env'
if (!$assistantHost -and (Test-Path -LiteralPath $localSettings)) {
    $assistantHost = (Get-Content -LiteralPath $localSettings | Where-Object { $_ -like 'ASSISTANT_HOST=*' }) -replace '^ASSISTANT_HOST=', ''
}
if (!$assistantHost -or $assistantHost -notmatch '^[a-zA-Z0-9.-]+$') { throw 'Set ASSISTANT_HOST to a DNS name' }
