# Display the bootstrap code only in a local window.
param([switch]$Admin, [switch]$Speaker, [switch]$UpdateSpeaker)
. "$PSScriptRoot/../config/Host.ps1"
if ($UpdateSpeaker) { $Speaker = $true }
$ErrorActionPreference = 'Stop'
if ($Speaker) {
    $pair = @{setupCode = "https://$($assistantHost):9446/plugins/awac-voice/app.apk"}
    $root = $env:ASSISTANT_ROOT ?? 'D:/AI/Assistant'
    $key = (Get-Content "$root/state/wake-speaker.json" -Raw | ConvertFrom-Json).key
    if ($key -cnotmatch '^[a-f0-9]{20}$') { throw 'Missing speaker key' }
} else {
    $url = "wss://$($assistantHost):9446"
    $access = if ($Admin) { 'full' } else { 'limited' }
    [string[]]$flags = @()
    if (!$Admin) { $flags += '--limited' }
    $pair = & "$PSScriptRoot\..\claw.ps1" qr @flags --public-url $url --json | ConvertFrom-Json
    if (!$pair.setupCode -or $pair.gatewayUrl -ne $url -or $pair.access -ne $access) {
        throw 'Unexpected pairing access or gateway.'
    }
}
$matrix = $pair.setupCode | & 'C:\Program Files\nodejs\node.exe' -e '
const QR = require((process.env.ASSISTANT_ROOT || "D:/AI/Assistant") + "/runtime/node_modules/npm/node_modules/qrcode-terminal/vendor/QRCode");
const qr = new QR(-1, 1);
qr.addData(require("node:fs").readFileSync(0,"utf8").trim());
qr.make();
console.log(JSON.stringify(qr.modules));' | ConvertFrom-Json -NoEnumerate
if (!$matrix.Count) { throw 'QR rendering failed.' }
Add-Type -AssemblyName System.Windows.Forms
$size = 6 * ($matrix.Count + 8)
$bitmap = [Drawing.Bitmap]::new($size,$size)
$graphics = [Drawing.Graphics]::FromImage($bitmap)
$graphics.Clear([Drawing.Color]::White)
for ($y=0; $y -lt $matrix.Count; $y++) {
    for ($x=0; $x -lt $matrix.Count; $x++) {
        if ($matrix[$y][$x]) {
            $graphics.FillRectangle([Drawing.Brushes]::Black,6*($x+4),6*($y+4),6,6)
        }
    }
}
$graphics.Dispose()
$form = [Windows.Forms.Form]::new()
$form.Text = 'OpenClaw  |  Android pairing'
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.BackColor = [Drawing.Color]::White
$form.ClientSize = [Drawing.Size]::new($size,($size+72))
$form.BackgroundImageLayout = 'None'
$form.BackgroundImage = $bitmap
$label = [Windows.Forms.Label]::new()
$label.Dock = 'Bottom'
$label.Height = 72
$label.Font = [Drawing.Font]::new('Segoe UI', 11)
$label.TextAlign = 'MiddleCenter'
$label.Text = "OpenClaw  /  Add Gateway" + [Environment]::NewLine + "$access access  ·  $($assistantHost):9446"
if ($Speaker) {
    $form.Text = 'Wake Speaker  |  Galaxy'
    $form.Add_Shown({ $form.WindowState = 'Normal'; $form.Show(); $form.Activate() })
    $label.Font = [Drawing.Font]::new('Consolas', 12)
    $label.Text = . "$PSScriptRoot/../config/Host.ps1"
if ($UpdateSpeaker) { "Scan to update Wake Speaker" + [Environment]::NewLine + "Your key stays on the phone" }
                  else { "Scan to download the APK" + [Environment]::NewLine + ($key -replace '(.{4})(?=.)','$1 ') }
}
$form.Controls.Add($label)
$timer = [Windows.Forms.Timer]::new()
$timer.Interval = if ($Speaker) { 600000 } else { 180000 }
$timer.Add_Tick({ $form.Close() })
$timer.Start()
try { [void]$form.ShowDialog() }
finally { $timer.Dispose(); $form.Dispose(); $bitmap.Dispose() }
