[CmdletBinding()]
param([Parameter(Mandatory)][string]$Destination)
$ErrorActionPreference = 'Stop'
$llvm = 'C:\Program Files\LLVM\bin'
$python = 'C:\Program Files\Python313'

function Invoke-HostCompiler([string]$Tool, [string[]]$CompilerArguments) {
    $start = [Diagnostics.ProcessStartInfo]::new((Join-Path $llvm $Tool))
    $start.WorkingDirectory = $Destination
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    foreach ($argument in $CompilerArguments) { $start.ArgumentList.Add($argument) }
    $process = [Diagnostics.Process]::Start($start)
    try {
        $process.WaitForExit()
        if ($process.ExitCode -ne 0) { throw "$Tool exited with code $($process.ExitCode)" }
    } finally {
        $process.Dispose()
    }
}

[void][IO.Directory]::CreateDirectory($Destination)
$Destination = (Resolve-Path -LiteralPath $Destination).Path
$hosts = [ordered]@{
    'Assistant.Router' = @()
    'Assistant.Speech' = @('/DSPEECH')
    'HomeLink.Gateway' = @('/DGATEWAY')
    'Alerts.API' = @('/DALERT_API')
    'Alerts.Bridge' = @('/DALERT_BRIDGE')
}
foreach ($name in $hosts.Keys) {
    $defines = $hosts[$name]
    Invoke-HostCompiler 'llvm-rc.exe' ($defines + @('/fo', "$name.res", "$PSScriptRoot\ServiceHost.rc"))
    Invoke-HostCompiler 'clang-cl.exe' ($defines + @(
        '/nologo', '/O2', '/W3', '/MT', '/Brepro', '-fuse-ld=lld', "/I$python\include", "/Fe$name.exe",
        "$PSScriptRoot\ServiceHost.c", "$name.res", '/link', '/subsystem:windows', "/libpath:$python\libs",
        '/delayload:python313.dll', 'delayimp.lib', 'shell32.lib', 'python313.lib'
    ))
}
