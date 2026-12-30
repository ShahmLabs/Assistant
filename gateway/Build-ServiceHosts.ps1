[CmdletBinding()]
param([Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$llvm = 'C:\Program Files\LLVM\bin'
$python = 'C:\Program Files\Python313'
[void][IO.Directory]::CreateDirectory($Destination)
Push-Location -LiteralPath $Destination
try {
    foreach ($name in 'Assistant.Router','HomeLink.Gateway') {
        $defines = @(if ($name -eq 'HomeLink.Gateway') { '/DGATEWAY' })
        & "$llvm\llvm-rc.exe" @defines /fo "$name.res" "$PSScriptRoot\ServiceHost.rc"
        & "$llvm\clang-cl.exe" /nologo /O2 /W3 /MT /Brepro -fuse-ld=lld @defines "/I$python\include" "/Fe$name.exe" "$PSScriptRoot\ServiceHost.c" "$name.res" /link /subsystem:windows "/libpath:$python\libs" /delayload:python313.dll delayimp.lib shell32.lib python313.lib
    }
} finally {
    Pop-Location
}
