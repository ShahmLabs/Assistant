Option Explicit
Dim shell
Set shell = CreateObject("WScript.Shell")
WScript.Quit shell.Run("""C:\Program Files\Python313\pythonw.exe"" -I -S -B -c ""import subprocess as s,sys;sys.exit(s.call(sys.argv[1:], creationflags=s.CREATE_NO_WINDOW))"" ""C:\Program Files\PowerShell\7\pwsh.exe"" -NoProfile -NonInteractive -File """ & CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName) & "\monitoring\health.ps1"" -Monitor", 0, True)
