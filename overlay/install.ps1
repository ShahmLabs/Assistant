param([switch]$Restore, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$root = 'D:\AI\Assistant'
$app = "$root\openSkydive"
$runtime = "$app\bridge\runtime"
$assets = "$runtime\Lib\site-packages\computer_use\_resources"
$stock = "$root\backups\overlay-stock-0.2.0"
$custom = "$root\packages\overlay-ready"
$driver = "$assets\os_adapter\windows\.build\computer-use-driver.exe"
$files = @(
    "$app\openskydive.exe"
    "$app\bridge\openskydive_bridge\session.py"
    "$app\bridge\openskydive_bridge\remote_control.py"
    "$app\bridge\openskydive_bridge\gate.py"
    "$app\bridge\openskydive_bridge\driver.py"
    $driver
    "$assets\backend.json"
)
if (-not $CheckOnly -and (Get-Process openskydive,computer-use-driver -ErrorAction Ignore | Where-Object { $_.Path -like "$app\*" })) {
    throw 'Quit openSkydive from its tray icon before switching overlays.'
}
foreach ($path in $files) {
    $name = Split-Path $path -Leaf
    $known = (Get-FileHash "$stock\$name","$custom\$name").Hash
    if ((Get-FileHash $path).Hash -notin $known) { throw "Unexpected version of $name. Leaving installation unchanged." }
}
if ($CheckOnly) { return }
function Copy-OverlayFiles($source) {
    foreach ($path in $files) {
        Copy-Item -LiteralPath (Join-Path $source (Split-Path $path -Leaf)) -Destination $path -Force
    }
}
try {
    if ($Restore) { Copy-OverlayFiles $stock } else { Copy-OverlayFiles $custom }
    & "$runtime\python.exe" -B -c "from computer_use.paths import native_driver; import sys,pathlib; assert pathlib.Path(native_driver()['command']).samefile(sys.argv[1])" $driver
    if ($LASTEXITCODE) { throw 'Driver verification failed.' }
} catch {
    Copy-OverlayFiles $stock
    throw
}
