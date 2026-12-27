#Requires -Version 7.4
#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'

function Install-Revision($Path, $Hash, $Update) {
    $backup = "$Path.before-startup-20261227"
    $source = if (Test-Path $backup) { $backup } else { $Path }
    if ((Get-FileHash $source).Hash -ne $Hash) { throw "Unexpected source $source" }
    $text = [IO.File]::ReadAllText($source)
    $new = & $Update $text
    if ($new -ceq $text) { throw "No match in $source" }
    if ([IO.File]::ReadAllText($Path) -ceq $new) { return }
    if ((Get-FileHash $Path).Hash -ne $Hash) { throw "Changed since backup: $Path" }
    $tmp = "$Path.$([guid]::NewGuid()).tmp"
    try {
        [IO.File]::WriteAllText($tmp, $new, [Text.UTF8Encoding]::new($Path.EndsWith('.ps1')))
        if ($Path.EndsWith('.py')) {
            & 'C:\Program Files\Python313\python.exe' -I -S -B -c 'import sys; compile(open(sys.argv[1],"rb").read(),sys.argv[1],"exec")' $tmp
            if ($LASTEXITCODE) { throw 'Invalid Python' }
        } else {
            $null = [scriptblock]::Create($new)
        }
        if (!(Test-Path $backup)) { [IO.File]::Copy($Path, $backup) }
        [IO.File]::Replace($tmp, $Path, [NullString]::Value)
        if ([IO.File]::ReadAllText($Path) -cne $new) { throw "Readback failed: $Path" }
        "Installed $Path"
    } finally {
        if (Test-Path $tmp) { Remove-Item -LiteralPath $tmp }
    }
}

Install-Revision 'C:\ProgramData\HomeLab\AWAC\startup-grace\ai_startup.py' 'D25F3DFD402900CA3A766926F028B8709FDFB790D28079B5A421E4E9344C94F5' {
    param($text)
    $text = $text.Replace('import KumaSync as kuma', @'
import KumaSync as kuma
# SYSTEM cannot rely on the signed-in user's Docker context.
kuma.D = [r"C:\Program Files\Docker\Docker\resources\bin\docker.exe", "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
'@)
    $text = $text.Replace('if monitor in windows:', 'if monitor in windows and uptime() < 600:')
    $text = $text.Replace('print("Waiting for Kuma", monitor, type(e).__name__, flush=True)', @'
print("Waiting for Kuma", monitor, type(e).__name__, str(e) if isinstance(e, RuntimeError) else "", flush=True)
                if up:
                    # A failed close must not gate generation. The grace window expires automatically.
                    recovered.add(monitor)
'@)
    $text.Replace('{"action": "status"}, timeout=3', '{"action": "status"}, timeout=8')
}

Install-Revision 'D:\Docker\Maintenance\Notification-ServiceAPI\Monitors\Watch-WindowsCriticalEvents.ps1' '9FBDA0A4A3A3ABC18E476794F842C719E8443763E73D14FAFB7EC078ACFB9A67' {
    param($text)
    $marker = 'function Test-KnownSBATFailure([System.Diagnostics.Eventing.Reader.EventRecord]$Event) {'
    $replacement = @'
function Test-KnownStartupEvent([System.Diagnostics.Eventing.Reader.EventRecord]$Event) {
        if ($Event.LogName -ne 'System') { return $false }
        if ($Event.Id -eq 2042 -and $Event.ProviderName -eq 'Microsoft-Windows-Windows Firewall With Advanced Security') {
            return ($Event.Properties[0].Value -eq 18 -and [long]$Event.Properties[1].Value -eq -2147024891)
        }
        if ($Event.Id -eq 1796 -and $Event.ProviderName -eq 'Microsoft-Windows-TPM-WMI') {
            return ($Event.Properties[0].Value -eq 'SBAT' -and [long]$Event.Properties[1].Value -eq -1878589247)
        }
        return $false
    }

    function Test-KnownSBATFailure([System.Diagnostics.Eventing.Reader.EventRecord]$Event) {
'@
    $new = $text.Replace($marker, $replacement).Replace('(Test-KnownSBATFailure $_) -or', '(Test-KnownStartupEvent $_) -or (Test-KnownSBATFailure $_) -or')
    if (!$new.Contains($replacement) -or !$new.Contains('(Test-KnownStartupEvent $_)')) { throw 'Missing alert filter' }
    $new
}
Install-Revision 'D:\Docker\Automation\Sonarr-Stall-Recovery\RecoverSonarrMetadata.ps1' 'D959F5E5064463D0B142DD73A300827617D9456782E1E7A684C9C0B2A3DDB602' {
    param($text)
    $start = $text.IndexOf('$__wudGuardHandle = $null')
    $end = $text.IndexOf('$ErrorActionPreference =', $start)
    $replacement = @"
for (`$attempt = 0; ; `$attempt++) {
    try {
        `$__wudGuardHandle = [IO.File]::Open('D:\Docker\Maintenance\WUD-Custom-Updates\managed-update.lock','OpenOrCreate','ReadWrite','None')
        break
    } catch [IO.IOException] {
        if ((`$_.Exception.HResult -band 0xffff) -ne 32) { throw }
        if (`$attempt -ge 30) {
            Write-Output 'DEFERRED: managed Docker operation owns recovery lock'
            return
        }
        Start-Sleep -Seconds 2
    }
}
try {

"@
    $text.Remove($start, $end - $start).Insert($start, $replacement)
}
