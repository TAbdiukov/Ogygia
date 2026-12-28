param(
    [Parameter(Mandatory)][string]$Checkpoint,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [string]$Firmware = $env:OT756_FIRMWARE,
    [string]$Python = $env:OGYGIA_PYTHON,
    [int]$Jobs = 2,
    [switch]$C2C5,
    [string]$RetainedCampaign,
    [switch]$IncludeControl,
    [switch]$Plan
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if (-not $Firmware) { throw 'Pass -Firmware or set OT756_FIRMWARE.' }

$repo = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
. (Join-Path $repo 'scripts/resolve_python.ps1')
$Python = Resolve-OgygiaPython -Root $repo -Python $Python
$entry = Join-Path $repo 'scripts/audit_ot756_provider_receive.py'
$checkpointPath = (Resolve-Path -LiteralPath $Checkpoint).Path
$profile = [IO.Path]::ChangeExtension($checkpointPath, '.json')
if (-not (Test-Path -LiteralPath $profile -PathType Leaf)) {
    throw "The finished checkpoint needs its sibling profile: $profile"
}
$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$manifest = Join-Path $output 'campaign.json'
$ledger = Join-Path $output 'receive-ledger.md'
$arguments = @('-u', $entry, 'campaign', $checkpointPath, $output,
    '--mode', 'durable', '--jobs', "$Jobs")
if ($RetainedCampaign) {
    $C2C5 = $true
    $retained = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($RetainedCampaign)
    $arguments += @('--recover-c2', $retained)
}
if ($C2C5) {
    $arguments += '--c2-c5'
} else {
    $arguments += @('--include-large', '--include-java')
}
if ($IncludeControl) { $arguments += '--control' }

$oldFirmware = $env:OT756_FIRMWARE
$oldPythonPath = $env:PYTHONPATH
$oldPythonJit = $env:PYTHON_JIT
try {
    $env:OT756_FIRMWARE = (Resolve-Path -LiteralPath $Firmware).Path
    $env:PYTHONPATH = Join-Path $repo 'src'
    if (-not $env:PYTHON_JIT) { $env:PYTHON_JIT = '1' }
    if ($Plan) {
        & $Python @arguments --plan
        exit $LASTEXITCODE
    }

    while ($true) {
        $previousWrite = (Get-Item -LiteralPath $ledger -ErrorAction SilentlyContinue).LastWriteTimeUtc
        $runArguments = $arguments + '--run'
        if (Test-Path -LiteralPath $manifest -PathType Leaf) { $runArguments += '--resume' }

        & $Python @runArguments
        $status = $LASTEXITCODE
        $newLedger = Get-Item -LiteralPath $ledger -ErrorAction SilentlyContinue
        if (-not $newLedger -or $newLedger.LastWriteTimeUtc -eq $previousWrite) {
            Write-Host "[L3 DURABLE] Campaign exited ($status) without publishing a new ledger."
            if ($status -ne 0) { exit $status }
            exit 1
        }

        # Read the published ledger after the coordinator has waited for all workers.
        # A mismatch can coexist with a cap. Leave its receipt intact and finish the capped cases.
        $capped = Select-String -LiteralPath $ledger -Pattern '^\| L3 DURABLE (C\w+) \|.*\| CAPPED \|$'
        if (-not $capped) {
            Write-Host "[L3 DURABLE] Ledger $ledger"
            exit $status
        }
        $cases = ($capped | ForEach-Object { $_.Matches[0].Groups[1].Value }) -join ', '
        Write-Host "[L3 DURABLE] Resuming capped cases $cases"
    }
} finally {
    $env:OT756_FIRMWARE = $oldFirmware
    $env:PYTHONPATH = $oldPythonPath
    $env:PYTHON_JIT = $oldPythonJit
}
