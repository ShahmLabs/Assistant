# Display the bootstrap code only in a local window.
param([switch]$Admin)
$ErrorActionPreference = 'Stop'
$url = 'wss://pc.example.invalid:9446'
$access = if ($Admin) { 'full' } else { 'limited' }
[string[]]$flags = @()
if (!$Admin) { $flags += '--limited' }
$pair = & "$PSScriptRoot\claw.ps1" qr @flags --public-url $url --json | ConvertFrom-Json
if (!$pair.setupCode -or $pair.gatewayUrl -ne $url -or $pair.access -ne $access) {
    throw 'Unexpected pairing access or gateway.'
}
$matrix = $pair.setupCode | & 'C:\Program Files\nodejs\node.exe' -e '
const QR = require("D:/AI/Assistant/runtime/node_modules/npm/node_modules/qrcode-terminal/vendor/QRCode");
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
$label.Text = "OpenClaw  /  Add Gateway" + [Environment]::NewLine + "$access access  ·  pc.example.invalid:9446"
$form.Controls.Add($label)
$timer = [Windows.Forms.Timer]::new()
$timer.Interval = 180000
$timer.Add_Tick({ $form.Close() })
$timer.Start()
try { [void]$form.ShowDialog() }
finally { $timer.Dispose(); $form.Dispose(); $bitmap.Dispose() }
