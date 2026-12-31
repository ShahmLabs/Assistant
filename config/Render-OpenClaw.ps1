. "$PSScriptRoot\Host.ps1"
$template = Get-Content -Raw -LiteralPath "$PSScriptRoot\openclaw.json"
$source = Split-Path -Parent $PSScriptRoot
$alias = 'D:\Projects\Assistant'
if (!$env:ASSISTANT_SOURCE -and $source -ne $alias -and (Test-Path -LiteralPath $alias)) {
    $target = (Get-Item -LiteralPath $alias).ResolveLinkTarget($true)
    if ($target -and $target.FullName.TrimEnd('\') -eq $source) { $source = $alias }
}
$values = @{
    ASSISTANT_HOST = $assistantHost
    ASSISTANT_ROOT = $env:ASSISTANT_ROOT ?? 'D:/AI/Assistant'
    ASSISTANT_SOURCE = $env:ASSISTANT_SOURCE ?? $source
    LABMCP_SOURCE = $env:LABMCP_SOURCE ?? 'D:/Projects/LabMCP'
    OPENCODE_WORKSPACE = $env:OPENCODE_WORKSPACE ?? 'D:/AI/OpenCode/Workspace'
    UV_EXE = $env:UV_EXE ?? (Get-Command uv.exe -CommandType Application -ErrorAction Stop).Source
}
foreach ($entry in $values.GetEnumerator()) {
    $template = $template.Replace("@$($entry.Key)@", $entry.Value.Replace('\','/'))
}
$template
