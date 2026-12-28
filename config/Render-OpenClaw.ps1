. "$PSScriptRoot\Host.ps1"
$template = Get-Content -Raw -LiteralPath "$PSScriptRoot\openclaw.json"
$template.Replace('pc.example.invalid', $assistantHost).Replace('C:/Users/LabUser', $env:USERPROFILE.Replace('\','/'))
