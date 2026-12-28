$ErrorActionPreference = 'Stop'
$root = ($env:ASSISTANT_ROOT ?? 'D:\AI\Assistant')
$previous = @{}
foreach ($name in 'PATH','OPENCLAW_HOME','OPENCLAW_STATE_DIR','OPENCLAW_GATEWAY_TOKEN','AWAC_ASSISTANT_KEY') {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name)
}
try {
    $skills = "$root\packages\skills"
    $env:Path = "$skills\bin;$skills\python\Scripts;$env:Path;$skills\node_modules\.bin;D:\AI\OpenCode\Runtime\node_modules\.bin;$env:LOCALAPPDATA\Programs\Obsidian"
    $env:OPENCLAW_HOME = $root
    $env:OPENCLAW_STATE_DIR = "$root\state"
    $env:OPENCLAW_GATEWAY_TOKEN = Get-Content "$root\state\gateway.key"
    $env:AWAC_ASSISTANT_KEY = Get-Content "$root\state\assistant.key"
    & 'C:\Program Files\nodejs\node.exe' "$root\runtime\node_modules\openclaw\openclaw.mjs" @args
} finally {
    foreach ($name in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name])
    }
}
exit $LASTEXITCODE
