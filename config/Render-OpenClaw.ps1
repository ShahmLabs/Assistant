. "$PSScriptRoot\Host.ps1"
$template = Get-Content -Raw -LiteralPath "$PSScriptRoot\openclaw.json"
$values = @{
    ASSISTANT_HOST = $assistantHost
    ASSISTANT_ROOT = $env:ASSISTANT_ROOT ?? 'D:/AI/Assistant'
    ASSISTANT_SOURCE = $env:ASSISTANT_SOURCE ?? (Split-Path -Parent $PSScriptRoot)
    LABMCP_SOURCE = $env:LABMCP_SOURCE ?? 'D:/Projects/LabMCP'
    OPENCODE_WORKSPACE = $env:OPENCODE_WORKSPACE ?? 'D:/AI/OpenCode/Workspace'
    UV_EXE = $env:UV_EXE ?? (Get-Command uv.exe -CommandType Application -ErrorAction Stop).Source
}
foreach ($entry in $values.GetEnumerator()) {
    $template = $template.Replace("@$($entry.Key)@", $entry.Value.Replace('\','/'))
}
$template
