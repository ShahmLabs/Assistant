$ErrorActionPreference = 'Stop'
$root = 'D:\AI\Assistant'
$env:OPENCLAW_HOME = $root
$env:OPENCLAW_STATE_DIR = "$root\state"
$env:OPENCLAW_GATEWAY_TOKEN = Get-Content "$root\state\gateway.key"
$env:AWAC_ASSISTANT_KEY = Get-Content "$root\state\assistant.key"
& 'C:\Program Files\nodejs\node.exe' "$root\runtime\node_modules\openclaw\openclaw.mjs" @args
exit $LASTEXITCODE
