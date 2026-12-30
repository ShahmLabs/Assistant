#Requires -Version 7.4
param([switch]$Install, [switch]$Check)
$ErrorActionPreference = 'Stop'
if ($Install) {
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $hostPath = 'C:\Program Files\HomeLab\Maintenance\HLV.TaskHost.exe'
    if (!(Test-Path -LiteralPath $hostPath -PathType Leaf)) { throw 'Run HomeLab setup before registering tray startup.' }
    $task = @{
        TaskPath = '\HomeLab\System\Startup\'
        TaskName = 'CheckTrayStartup'
        Principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        Trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
        Action = New-ScheduledTaskAction -Execute $hostPath -Argument tray
        Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew
    }
    Register-ScheduledTask @task -Force | Out-Null
    return
}

Add-Type @"
using System;
using System.Runtime.InteropServices;

public static class StartupTray {
    [StructLayout(LayoutKind.Sequential)]
    struct IconId { public int size; public IntPtr hwnd; public uint id; public Guid guid; }
    [StructLayout(LayoutKind.Sequential)]
    struct Rect { public int left, top, right, bottom; }
    delegate bool Callback(IntPtr window, IntPtr data);
    [DllImport("user32.dll")] static extern bool EnumWindows(Callback callback, IntPtr data);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint pid);
    [DllImport("user32.dll")] public static extern IntPtr FindWindow(string name, string title);
    [DllImport("shell32.dll")] static extern int Shell_NotifyIconGetRect(ref IconId icon, out Rect rect);

    public static bool Registered(uint pid) {
        bool found = false;
        EnumWindows((window, data) => {
            GetWindowThreadProcessId(window, out uint owner);
            if (owner == pid) {
                // Both WinForms clients create their tray icon first.
                var icon = new IconId { size = Marshal.SizeOf<IconId>(), hwnd = window, id = 1 };
                found = Shell_NotifyIconGetRect(ref icon, out _) >= 0;
            }
            return !found;
        }, IntPtr.Zero);
        return found;
    }
}
"@

$session = (Get-Process -Id $PID).SessionId
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'HLV.lnk'
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$awac = 'C:\Program Files\HomeLab\AWAC\Desktop\AWAC.exe'
$clock = [Diagnostics.Stopwatch]::StartNew()
$retry = @{ AWAC = 0; HLV = 0 }
$stable = 0
do {
    $missing = @()
    if ([StartupTray]::FindWindow('Shell_TrayWnd', $null) -ne [IntPtr]::Zero) {
        foreach ($name in 'AWAC','HLV') {
            $app = Get-Process -Name $name -ErrorAction SilentlyContinue | Where-Object SessionId -eq $session
            if ($app | Where-Object { [StartupTray]::Registered($_.Id) }) { continue }
            $missing += $name
            if ($Check -or $app -or $clock.Elapsed.TotalSeconds -lt $retry[$name]) { continue }
            $retry[$name] = $clock.Elapsed.TotalSeconds + 20
            if ($name -eq 'AWAC') {
                $command = Get-ItemPropertyValue $run 'AWAC.Native' -ErrorAction SilentlyContinue
                if ($command -eq ('"{0}" --tray' -f $awac)) {
                    Start-Process -FilePath $awac -ArgumentList '--tray' -WindowStyle Hidden -ErrorAction Continue
                }
            } elseif (Test-Path -LiteralPath $link) {
                Start-Process -FilePath $link -WindowStyle Hidden -ErrorAction Continue
            }
        }
    } else { $missing = @('Explorer') }
    if ($Check) {
        if ($missing) { throw "Missing tray registration: $missing" }
        return 'AWAC and HLV tray icons registered'
    }
    if ($missing) { $stable = 0 } else { $stable++ }
    if ($stable -ge 6) { return }
    Start-Sleep -Seconds 2
} while ($clock.Elapsed.TotalSeconds -lt 240)
throw "Tray startup did not stabilize: $missing"
