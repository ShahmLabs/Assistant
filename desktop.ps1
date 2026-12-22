#Requires -Version 7.4
# Run interactively so the user can review openSkydive's approval overlay.
$ErrorActionPreference = 'Stop'
$root = 'D:\AI\Assistant'
Start-Process "$root\openSkydive\openskydive.exe" -WindowStyle Normal -Environment @{
    OPENBLAS_NUM_THREADS = '1'
    OPENSKYDIVE_HOME = "$root\desktop"
    OPENSKYDIVE_API_BASE = 'http://127.0.0.1:18791/v1'
    OPENSKYDIVE_API_KEY = (Get-Content "$root\state\desktop.key" -Raw).Trim()
    OPENSKYDIVE_LOCATE = 'off'
}
