#Requires -Version 7.4
param([switch]$RegisterStartup)
$ErrorActionPreference = 'Stop'
$root = ($env:ASSISTANT_ROOT ?? 'D:\AI\Assistant')
if ($RegisterStartup) {
    $run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $launcher = (Resolve-Path -LiteralPath "$PSScriptRoot\desktop.vbs").Path
    $previous = '"{0}\System32\wscript.exe" //B //NoLogo "{1}"' -f $env:WINDIR, $launcher
    $command = '"C:\Program Files\Python313\pythonw.exe" -I -S -B "{0}\startup.py" desktop' -f (Split-Path -Parent $PSScriptRoot)
    $current = Get-ItemPropertyValue -LiteralPath $run -Name openSkydive -ErrorAction SilentlyContinue
    if ($current -eq $command) { return }
    if ($current -and $current -ne $previous -and $current.Trim('"') -ne "$root\openSkydive\openskydive.exe") {
        throw 'Unexpected openSkydive startup command. Left unchanged.'
    }
    Set-ItemProperty -LiteralPath $run -Name openSkydive -Value $command
    return
}
Start-Process "$root\openSkydive\openskydive.exe" -WindowStyle Normal -Environment @{
    OPENBLAS_NUM_THREADS = '1'
    OPENSKYDIVE_HOME = "$root\desktop"
    OPENSKYDIVE_API_BASE = 'http://127.0.0.1:18791/v1'
    OPENSKYDIVE_API_KEY = (Get-Content "$root\state\desktop.key" -Raw).Trim()
    OPENSKYDIVE_LOCATE = 'off'
}
