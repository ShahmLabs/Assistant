[CmdletBinding()]
param([Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$llvm = 'C:\Program Files\LLVM\bin'
$python = 'C:\Program Files\Python313'
[void][IO.Directory]::CreateDirectory($Destination)
Push-Location -LiteralPath $Destination
try {
    $hosts = [ordered]@{
        'Assistant.Router' = @()
        'HomeLink.Gateway' = @('/DGATEWAY')
        'Alerts.API' = @('/DALERT_API')
        'Alerts.Bridge' = @('/DALERT_BRIDGE')
    }
    foreach ($name in $hosts.Keys) {
        $defines = $hosts[$name]
        & "$llvm\llvm-rc.exe" @defines /fo "$name.res" "$PSScriptRoot\ServiceHost.rc"
        & "$llvm\clang-cl.exe" /nologo /O2 /W3 /MT /Brepro -fuse-ld=lld @defines "/I$python\include" "/Fe$name.exe" "$PSScriptRoot\ServiceHost.c" "$name.res" /link /subsystem:windows "/libpath:$python\libs" /delayload:python313.dll delayimp.lib shell32.lib python313.lib
    }
} finally {
    Pop-Location
}
