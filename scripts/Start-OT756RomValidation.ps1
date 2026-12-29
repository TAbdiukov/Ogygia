param(
    [string]$Firmware,
    [string]$OutputDirectory,
    [string]$Python,
    [string]$Checkpoint,
    [ValidateRange(1, 65535)][int]$Port,
    [ValidateRange(0, 2147483647)][int]$WallSeconds,
    [ValidateRange(0, 2147483647)][int]$Quanta,
    [switch]$Plan
)

& (Join-Path $PSScriptRoot 'Start-OT756RomAcquisition.ps1') -ValidationOnly @PSBoundParameters
exit $LASTEXITCODE
