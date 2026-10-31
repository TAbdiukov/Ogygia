param(
    [ValidateSet("debug", "release", "both")][string]$Mode = "debug",
    [string]$OutputRoot,
    [string]$Firmware = $env:OT208_FIRMWARE,
    [ValidateRange(1, 1000000)][int]$FirmwareQuanta = 100
)
$ErrorActionPreference = "Stop"

# This standalone bring-up package never installs over dist or another package.
# Every build has a new external staging directory; no cleanup deletes user files.
$taskRoot = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$taskPython = Join-Path $taskRoot ".venv/Scripts/python.exe"
if (-not (Test-Path -LiteralPath $taskPython -PathType Leaf)) {
    throw "Set up the repository's Python environment before building OT-208."
}
if (-not $OutputRoot) {
    $taskLocalAppData = [Environment]::GetFolderPath("LocalApplicationData")
    if (-not $taskLocalAppData) { throw "Specify an external -OutputRoot." }
    $OutputRoot = Join-Path $taskLocalAppData "w5200emu/ot208/packages"
}
$taskOutputRoot = [IO.Path]::GetFullPath($OutputRoot)
if ($taskOutputRoot.Equals($taskRoot, [StringComparison]::OrdinalIgnoreCase) -or
    $taskOutputRoot.StartsWith($taskRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw "OT-208 package output must be outside the repository."
}
if ($Firmware) {
    $taskFirmware = (Resolve-Path -LiteralPath $Firmware).Path
    if ($taskFirmware.StartsWith($taskRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw "The firmware must remain outside the repository."
    }
    $taskFirmwareHash = (Get-FileHash -LiteralPath $taskFirmware -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Get-OT208SourceHashes {
    $taskFiles = @()
    foreach ($taskPackageName in @("ot208", "phoneemu")) {
        $taskFiles += Get-ChildItem -LiteralPath (Join-Path $taskRoot "src/$taskPackageName") -Recurse -File -Filter "*.py"
    }
    foreach ($taskRelative in @("scripts/run_ot208.py", "scripts/build_ot208.ps1",
                                "scripts/configure_windows_launcher.py", "pyproject.toml")) {
        $taskFiles += Get-Item -LiteralPath (Join-Path $taskRoot $taskRelative)
    }
    $taskResults = [ordered]@{}
    foreach ($taskFile in ($taskFiles | Sort-Object FullName -Unique)) {
        $taskRelative = $taskFile.FullName.Substring($taskRoot.Length + 1).Replace("\", "/")
        $taskResults[$taskRelative] = (Get-FileHash -LiteralPath $taskFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
    return $taskResults
}

Push-Location -LiteralPath $taskRoot
try {
    $taskModes = if ($Mode -eq "both") { @("debug", "release") } else { @($Mode) }
    foreach ($taskMode in $taskModes) {
        $taskStage = Join-Path $taskOutputRoot ("{0}-{1}" -f $taskMode, [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $taskStage | Out-Null
        $taskSourceBefore = Get-OT208SourceHashes
        $taskRevision = (& git rev-parse HEAD).Trim()
        if ($LASTEXITCODE) { throw "Cannot record source revision." }
        $taskWorktreeBefore = @(& git status --porcelain)
        if ($LASTEXITCODE) { throw "Cannot record source worktree state." }
        $taskName = "w5200emu-$taskMode"
        $taskDist = Join-Path $taskStage "dist"
        $taskWork = Join-Path $taskStage "work"
        $taskSpec = Join-Path $taskStage "spec"
        $taskOptions = @("--onedir", "--console", "--name", $taskName,
            "--paths", (Join-Path $taskRoot "src"),
            "--collect-all", "unicorn", "--collect-submodules", "ot208",
            "--collect-submodules", "phoneemu",
            "--distpath", $taskDist, "--workpath", $taskWork, "--specpath", $taskSpec)
        $taskNative = Join-Path $taskRoot "build/native/w5200_native.dll"
        $taskNativeHash = $null
        if (Test-Path -LiteralPath $taskNative -PathType Leaf) {
            $taskOptions += @("--add-binary", "$taskNative;w5200/native")
            $taskNativeHash = (Get-FileHash -LiteralPath $taskNative -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($taskMode -eq "release") { $taskOptions += @("--optimize", "2") }
        $taskBuildLog = Join-Path $taskStage "pyinstaller.log"
        & $taskPython -m PyInstaller @taskOptions (Join-Path $taskRoot "scripts/run_ot208.py") *> $taskBuildLog
        if ($LASTEXITCODE) { throw "OT-208 $taskMode packaging failed; inspect $taskBuildLog" }
        $taskPackage = Join-Path $taskDist $taskName
        $taskExecutable = Join-Path $taskPackage "$taskName.exe"
        # Reuse the existing generated-launcher-only CFG compatibility operation.
        # This never changes system settings or installed PyInstaller bootloaders.
        & $taskPython (Join-Path $taskRoot "scripts/configure_windows_launcher.py") $taskMode --package-dir $taskPackage *> (Join-Path $taskStage "launcher-compatibility.log")
        if ($LASTEXITCODE) { throw "OT-208 launcher compatibility configuration failed." }
        if ($taskNativeHash) {
            $taskPackagedNative = Join-Path $taskPackage "_internal/w5200/native/w5200_native.dll"
            if (-not (Test-Path -LiteralPath $taskPackagedNative -PathType Leaf) -or
                (Get-FileHash -LiteralPath $taskPackagedNative -Algorithm SHA256).Hash.ToLowerInvariant() -ne $taskNativeHash) {
                throw "OT-208 package native helper is missing or differs from selected helper."
            }
        }
        foreach ($taskLegalFile in @("LICENSE", "THIRD_PARTY_NOTICES.md")) {
            Copy-Item -LiteralPath (Join-Path $taskRoot $taskLegalFile) -Destination $taskPackage
        }
        Copy-Item -LiteralPath (Join-Path $taskRoot "licenses") -Destination $taskPackage -Recurse
        $taskPackageHashes = @()
        foreach ($taskFile in (Get-ChildItem -LiteralPath $taskPackage -Recurse -File | Sort-Object FullName)) {
            $taskRelative = $taskFile.FullName.Substring($taskPackage.Length + 1).Replace("\", "/")
            if ($taskRelative -match '(?i)(^|/)(firmware|handoff|reference|captures|artifacts|savestates)(/|$)' -or
                $taskFile.Extension -match '(?i)^\.(bik|bif|bin|c|id0|id1|nv|ppst|ppnv)$') {
                throw "Unexpected development input/capture in generated package: $taskRelative"
            }
            $taskDigest = (Get-FileHash -LiteralPath $taskFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($taskFirmwareHash -and $taskDigest -eq $taskFirmwareHash) {
                throw "Firmware unexpectedly appeared in generated package: $taskRelative"
            }
            $taskPackageHashes += [ordered]@{ path = $taskRelative; size = $taskFile.Length; sha256 = $taskDigest }
        }
        & $taskExecutable --help *> (Join-Path $taskStage "help-smoke.log")
        if ($LASTEXITCODE) { throw "OT-208 packaged --help smoke failed." }
        $taskFirmwareSmoke = [ordered]@{ result = "skipped"; reason = "No external -Firmware or OT208_FIRMWARE input supplied" }
        if ($taskFirmware) {
            $taskCapture = Join-Path $taskStage "firmware-smoke"
            & $taskExecutable $taskFirmware --max-quanta $FirmwareQuanta --trace boot,assertion --output $taskCapture *> (Join-Path $taskStage "firmware-smoke.log")
            $taskFirmwareExit = $LASTEXITCODE
            $taskDiagnosticPath = Join-Path $taskCapture "diagnostic.json"
            if ($taskFirmwareExit -ne 1 -or -not (Test-Path -LiteralPath $taskDiagnosticPath -PathType Leaf)) {
                throw "Expected a captured strict diagnostic (exit 1); got exit $taskFirmwareExit. Inspect $taskStage"
            }
            $taskDiagnostic = Get-Content -LiteralPath $taskDiagnosticPath -Raw | ConvertFrom-Json
            if ($taskDiagnostic.result -ne "diagnostic_stop" -or -not $taskDiagnostic.error) {
                throw "Firmware smoke did not emit the expected strict diagnostic."
            }
            $taskFirmwareSmoke = [ordered]@{ result = "diagnostic_stop"; exit_code = $taskFirmwareExit;
                firmware_sha256 = $taskFirmwareHash; diagnostic = $taskDiagnosticPath;
                error = $taskDiagnostic.error; boot_acceptance = $false; gui_acceptance = $false }
        }
        $taskSourceAfter = Get-OT208SourceHashes
        $taskMixed = (ConvertTo-Json -InputObject $taskSourceBefore -Compress) -ne (ConvertTo-Json -InputObject $taskSourceAfter -Compress)
        $taskManifest = [ordered]@{ schema = 1; machine = "alcatel-ot208"; mode = $taskMode;
            executable = $taskExecutable; package_dir = $taskPackage;
            source_revision = $taskRevision; initial_worktree_status = $taskWorktreeBefore;
            source_hashes_before = $taskSourceBefore; source_hashes_after = $taskSourceAfter;
            checkpoint_mixed = $taskMixed; selected_native_sha256 = $taskNativeHash;
            help_smoke = "passed"; firmware_smoke = $taskFirmwareSmoke;
            package_files = $taskPackageHashes;
            scope = "Diagnostic bring-up package; runtime firmware is external; no boot/frame/key acceptance" }
        $taskManifestPath = Join-Path $taskStage "build-manifest.json"
        $taskManifest | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $taskManifestPath -Encoding UTF8
        if ($taskMixed) { Write-Warning "Source changed during packaging; checkpoint_mixed=true. Rebuild at a stable revision." }
        Write-Output "OT-208 $taskMode package: $taskExecutable"
        Write-Output "Contents/hash/validation manifest: $taskManifestPath"
    }
} finally {
    Pop-Location
}
