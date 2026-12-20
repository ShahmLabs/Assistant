# Run interactively so the user can review openSkydive's approval overlay.
$ErrorActionPreference = 'Stop'
$root = 'D:\AI\Assistant'
$env:OPENSKYDIVE_HOME = "$root\desktop"
$env:OPENSKYDIVE_API_BASE = 'http://127.0.0.1:18791/v1'
$env:OPENSKYDIVE_API_KEY = Get-Content "$root\state\desktop.key"
Start-Process "$root\openSkydive\openskydive.exe" -WindowStyle Normal
