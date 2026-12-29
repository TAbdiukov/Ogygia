param(
    [string]$Firmware = $env:OT756_FIRMWARE,
    [string]$OutputDirectory,
    [string]$ValidationDirectory,
    [string]$Python = $env:OGYGIA_PYTHON,
    [string]$Checkpoint,
    [ValidateRange(1, 65535)][int]$Port = 19568,
    [ValidateRange(0, 2147483647)][int]$WallSeconds,
    [ValidateRange(0, 2147483647)][int]$Quanta,
    [switch]$Resume,
    [switch]$Plan,
    [switch]$ValidationOnly
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if (-not $Firmware) { throw 'Supply -Firmware with the path to the external TH42V-3EALRU1 image, or set OT756_FIRMWARE.' }

$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
. (Join-Path $PSScriptRoot 'resolve_python.ps1')
$interpreter = Resolve-OgygiaPython -Root $repo -Python $Python
$firmwarePath = (Resolve-Path -LiteralPath $Firmware).Path
$mode = if ($ValidationOnly) { 'validation' } else { 'full' }
$runRoot = Join-Path $repo 'artifacts/devices/alcatel-ot756/rom-acquisition'
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $runRoot $mode }
if (-not $ValidationDirectory) { $ValidationDirectory = Join-Path $runRoot 'validation' }
$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$validation = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ValidationDirectory)

$arguments = @('-u', (Join-Path $PSScriptRoot 'run_ot756_rom_acquisition.py'), $mode,
    '--firmware', $firmwarePath, '--output', $output, '--validation-directory', $validation, '--port', "$Port")
if ($Checkpoint) { $arguments += @('--checkpoint', (Resolve-Path -LiteralPath $Checkpoint).Path) }
if ($WallSeconds) { $arguments += @('--wall-seconds', "$WallSeconds") }
if ($Quanta) { $arguments += @('--quanta', "$Quanta") }
if ($Resume) { $arguments += '--resume' }
if ($Plan) { $arguments += '--plan' }

$previousJit = $env:PYTHON_JIT
$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = Join-Path $repo 'src'
    if (-not $env:PYTHON_JIT) { $env:PYTHON_JIT = '1' }
    & $interpreter @arguments
    $status = $LASTEXITCODE
} finally {
    $env:PYTHONPATH = $previousPythonPath
    $env:PYTHON_JIT = $previousJit
}
exit $status
