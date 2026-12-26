Option Explicit
Dim shell, launcher
Set shell = CreateObject("WScript.Shell")
launcher = Left(WScript.ScriptFullName, Len(WScript.ScriptFullName) - 3) & "ps1"
WScript.Quit shell.Run("""C:\Program Files\PowerShell\7\pwsh.exe"" -NoProfile -NonInteractive -File """ & launcher & """", 0, True)
