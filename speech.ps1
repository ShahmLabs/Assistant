param([Parameter(Mandatory)][string]$Mode, [Parameter(Mandatory)][string]$Path)
& "$PSScriptRoot\integrations\speech.ps1" @PSBoundParameters
