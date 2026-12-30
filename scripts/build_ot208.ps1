param(
    [ValidateSet("debug", "release", "both")][string]$Mode = "debug",
    [string]$OutputRoot,
    [string]$Python,
    [string]$Firmware = $env:OT208_FIRMWARE,
    [ValidateRange(1, 1000000)][int]$FirmwareQuanta = 1000,
    [ValidateSet("diagnostic", "first-frame")][string]$FirmwareStopAt = "diagnostic",
    [string]$ExpectedFrameSha256
)
$ErrorActionPreference = "Stop"
if ($ExpectedFrameSha256 -and ($FirmwareStopAt -ne "first-frame" -or
    $ExpectedFrameSha256 -notmatch '^[0-9a-fA-F]{64}$')) {
    throw "-ExpectedFrameSha256 requires -FirmwareStopAt first-frame and a SHA-256 digest."
}

# This standalone bring-up package never installs over dist or another package.
# Every build has a new external staging directory; no cleanup deletes user files.
$taskRoot = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
. (Join-Path $PSScriptRoot 'resolve_python.ps1')
$taskPython = Resolve-OgygiaPython -Root $taskRoot -Python $Python
if (-not $OutputRoot) {
    $taskLocalAppData = [Environment]::GetFolderPath("LocalApplicationData")
    if (-not $taskLocalAppData) { throw "Specify an external -OutputRoot." }
    $OutputRoot = Join-Path $taskLocalAppData "ogygia/ot208/packages"
}
$taskOutputRoot = [IO.Path]::GetFullPath($OutputRoot)
if ($taskOutputRoot.Equals($taskRoot, [StringComparison]::OrdinalIgnoreCase) -or
    $taskOutputRoot.StartsWith($taskRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw "OT-208 package output must be outside the repository."
}
function Get-OT208FirmwareEvidence {
    $taskInspect = @'
import hashlib
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / 'src'))
from ot208.firmware import validate_image
from ot208.variant import is_unlocked, load_unlocked

path = Path(sys.argv[2])
if is_unlocked(path):
    image, metadata = load_unlocked(path)
    paths = {path, Path(metadata['scatter_path']), *(Path(item['path']) for item in metadata['inputs'])}
    image_sha256 = image.sha256
else:
    data = path.read_bytes()
    validate_image(data)
    paths = {path}
    image_sha256 = hashlib.sha256(data).hexdigest()
files = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths) if p.is_file()}
print(json.dumps({'image_sha256': image_sha256, 'files': files}))
'@
    $taskEvidence = & $taskPython -c $taskInspect $taskRoot $taskFirmware
    if ($LASTEXITCODE) { throw "Cannot authenticate external OT-208 firmware $taskFirmware" }
    return $taskEvidence
}

if ($Firmware) {
    $taskFirmware = (Resolve-Path -LiteralPath $Firmware).Path
    if ($taskFirmware.StartsWith($taskRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
        throw "The firmware must remain outside the repository."
    }
    $taskFirmwareEvidence = Get-OT208FirmwareEvidence
    $taskFirmwareIdentity = $taskFirmwareEvidence | ConvertFrom-Json
    $taskFirmwareHash = $taskFirmwareIdentity.image_sha256
}

function Get-OT208SourceHashes {
    $taskFiles = @()
    foreach ($taskPackageName in @("ot208", "phoneemu")) {
        $taskFiles += Get-ChildItem -LiteralPath (Join-Path $taskRoot "src/$taskPackageName") -Recurse -File -Filter "*.py"
    }
    $taskFiles += Get-ChildItem -LiteralPath (Join-Path $taskRoot "devices") -Recurse -File -Filter "*.json"
    $taskFiles += Get-ChildItem -LiteralPath (Join-Path $taskRoot "src/phoneemu/branding") -File
    foreach ($taskRelative in @("scripts/run_ot208.py", "scripts/build_ot208.ps1", "scripts/resolve_python.ps1",
                                "scripts/configure_windows_launcher.py", "pyproject.toml", "profiles/ot208-unlocked.toml")) {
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
    $taskDefinition = Get-Content -LiteralPath (Join-Path $taskRoot "devices/alcatel-ot208/definition.json") -Raw | ConvertFrom-Json
    $taskTargets = @($taskDefinition.entrypoints.PSObject.Properties.Value) + @($taskDefinition.at_channels.adapter)
    $taskModules = $taskTargets | ForEach-Object { ($_ -split ':')[0] } | Sort-Object -Unique
    $taskModes = if ($Mode -eq "both") { @("debug", "release") } else { @($Mode) }
    foreach ($taskMode in $taskModes) {
        $taskStage = Join-Path $taskOutputRoot ("{0}-{1}" -f $taskMode, [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $taskStage | Out-Null
        $taskSourceBefore = Get-OT208SourceHashes
        $taskRevision = (& git rev-parse HEAD).Trim()
        if ($LASTEXITCODE) { throw "Cannot record source revision." }
        $taskWorktreeBefore = @(& git status --porcelain)
        if ($LASTEXITCODE) { throw "Cannot record source worktree state." }
        $taskName = "ogygia-ot208-$taskMode"
        $taskDist = Join-Path $taskStage "dist"
        $taskWork = Join-Path $taskStage "work"
        $taskSpec = Join-Path $taskStage "spec"
        $taskOptions = @("--onedir", "--console", "--name", $taskName,
            "--paths", (Join-Path $taskRoot "src"),
            "--collect-all", "unicorn", "--collect-submodules", "ot208",
            "--collect-submodules", "phoneemu",
            "--icon", (Join-Path $taskRoot "src/phoneemu/branding/ogygia.ico"),
            "--add-data", ("{0};phoneemu/branding" -f (Join-Path $taskRoot "src/phoneemu/branding")),
            "--add-data", ("{0};devices" -f (Join-Path $taskRoot "devices")),
            "--add-data", ("{0};profiles" -f (Join-Path $taskRoot "profiles/ot208-unlocked.toml")),
            "--recursive-copy-metadata", "py7zr",
            "--distpath", $taskDist, "--workpath", $taskWork, "--specpath", $taskSpec)
        # The launcher resolves the device's declared entrypoints and serial
        # adapters dynamically, so the freezer needs their module names.
        foreach ($taskModule in $taskModules) {
            $taskOptions += @("--hidden-import", $taskModule)
        }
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
        & $taskPython (Join-Path $taskRoot 'src/phoneemu/build_identity.py') $taskPackage
        if ($LASTEXITCODE) { throw "OT-208 build identity could not be written." }
        $taskExecutable = Join-Path $taskPackage "$taskName.exe"
        # Reuse the existing generated-launcher-only CFG compatibility operation.
        # This never changes system settings or installed PyInstaller bootloaders.
        & $taskPython (Join-Path $taskRoot "scripts/configure_windows_launcher.py") $taskMode --package-dir $taskPackage --ot208 *> (Join-Path $taskStage "launcher-compatibility.log")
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
            if ($taskFirmwareHash -and ($taskDigest -eq $taskFirmwareHash -or
                $taskDigest -in $taskFirmwareIdentity.files.PSObject.Properties.Value)) {
                throw "Firmware unexpectedly appeared in generated package: $taskRelative"
            }
            $taskPackageHashes += [ordered]@{ path = $taskRelative; size = $taskFile.Length; sha256 = $taskDigest }
        }
        & $taskExecutable --help *> (Join-Path $taskStage "help-smoke.log")
        if ($LASTEXITCODE) { throw "OT-208 packaged --help smoke failed." }
        $taskFirmwareSmoke = [ordered]@{ result = "skipped"; reason = "No external -Firmware or OT208_FIRMWARE input supplied" }
        if ($taskFirmware) {
            $taskCapture = Join-Path $taskStage "firmware-smoke"
            $taskSmokeArguments = @($taskFirmware, "--headless", "--max-quanta", $FirmwareQuanta,
                                    "--trace", "boot,assertion,lcd", "--output", $taskCapture)
            if ($FirmwareStopAt -eq "first-frame") { $taskSmokeArguments += @("--stop-at", "first-frame") }
            & $taskExecutable @taskSmokeArguments *> (Join-Path $taskStage "firmware-smoke.log")
            $taskFirmwareExit = $LASTEXITCODE
            $taskDiagnosticPath = Join-Path $taskCapture "diagnostic.json"
            if (-not (Test-Path -LiteralPath $taskDiagnosticPath -PathType Leaf)) {
                throw "Firmware smoke emitted no diagnostic snapshot (exit $taskFirmwareExit). Inspect $taskStage"
            }
            $taskDiagnostic = Get-Content -LiteralPath $taskDiagnosticPath -Raw | ConvertFrom-Json
            if ($taskDiagnostic.firmware_sha256 -ne $taskFirmwareHash -or
                (Get-OT208FirmwareEvidence) -ne $taskFirmwareEvidence) {
                throw "Firmware smoke identity differs from its unchanged external input."
            }
            if ($FirmwareStopAt -eq "first-frame") {
                if ($taskFirmwareExit -ne 0 -or $taskDiagnostic.result -ne "first_native_frame" -or
                    -not $taskDiagnostic.milestones.first_native_frame -or $taskDiagnostic.error) {
                    throw "First-frame smoke requires clean exit 0 and the native-frame milestone; got exit $taskFirmwareExit."
                }
                $taskFrameRaw = Join-Path $taskDiagnostic.frames_directory "first-frame.rgb565"
                $taskFramePNG = Join-Path $taskDiagnostic.frames_directory "first-frame.png"
                if (-not (Test-Path -LiteralPath $taskFrameRaw -PathType Leaf) -or
                    -not (Test-Path -LiteralPath $taskFramePNG -PathType Leaf)) {
                    throw "First-frame smoke is missing native raw pixels or the rendered PNG."
                }
                $taskFrameHash = (Get-FileHash -LiteralPath $taskFrameRaw -Algorithm SHA256).Hash.ToLowerInvariant()
                $taskFrameMetadata = $taskDiagnostic.display.last_frame
                if ($taskFrameHash -ne $taskFrameMetadata.canvas_sha256 -or
                    $taskFrameHash -ne $taskFrameMetadata.native_sha256 -or
                    (Get-Item -LiteralPath $taskFrameRaw).Length -ne 2 * $taskDiagnostic.display.width * $taskDiagnostic.display.height -or
                    ($ExpectedFrameSha256 -and $taskFrameHash -ne $ExpectedFrameSha256.ToLowerInvariant())) {
                    throw "First native frame bytes, metadata, geometry or expected digest disagree."
                }
                $taskFirmwareSmoke = [ordered]@{ result = "first_native_frame"; exit_code = $taskFirmwareExit;
                    stop_at = $FirmwareStopAt; quanta_budget = $FirmwareQuanta;
                    firmware_sha256 = $taskFirmwareHash; diagnostic = $taskDiagnosticPath;
                    frame_sha256 = $taskFrameHash; frame_raw = $taskFrameRaw; frame_png = $taskFramePNG;
                    width = $taskDiagnostic.display.width; height = $taskDiagnostic.display.height;
                    first_frame_acceptance = $true; boot_acceptance = $false; interactive_key_acceptance = $false }
            } else {
                if ($taskFirmwareExit -ne 1 -or $taskDiagnostic.result -ne "diagnostic_stop" -or -not $taskDiagnostic.error) {
                    throw "Expected a captured strict diagnostic (exit 1); got exit $taskFirmwareExit. Inspect $taskStage"
                }
                $taskFirmwareSmoke = [ordered]@{ result = "diagnostic_stop"; exit_code = $taskFirmwareExit;
                    stop_at = $FirmwareStopAt; quanta_budget = $FirmwareQuanta;
                    firmware_sha256 = $taskFirmwareHash; diagnostic = $taskDiagnosticPath;
                    error = $taskDiagnostic.error; boot_acceptance = $false; interactive_key_acceptance = $false }
            }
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
            scope = "Original-firmware bring-up checkpoint; runtime image external; frame acceptance only when explicitly verified; no completed boot or key acceptance" }
        $taskManifestPath = Join-Path $taskStage "build-manifest.json"
        $taskManifest | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $taskManifestPath -Encoding UTF8
        $taskReport = @("# Ogygia OT-208 Windows $taskMode checkpoint", "",
            "Source revision: $taskRevision", "Source changed during packaging: $taskMixed",
            "Executable: $taskExecutable", "Package files with verified hashes: $($taskPackageHashes.Count)",
            "Help smoke: passed", "Firmware smoke: $($taskFirmwareSmoke.result)",
            "Firmware SHA-256: $taskFirmwareHash", "First frame SHA-256: $($taskFirmwareSmoke.frame_sha256)",
            "", "Complete boot and interactive native-key acceptance remain unverified.",
            "Firmware, decompiler C and runtime captures are excluded from the package.",
            "Detailed source hashes, package hashes and evidence paths: build-manifest.json", "")
        $taskReport | Set-Content -LiteralPath (Join-Path $taskStage "build-report.md") -Encoding UTF8
        if ($taskMixed) { Write-Warning "Source changed during packaging; checkpoint_mixed=true. Rebuild at a stable revision." }
        Write-Output "Ogygia OT-208 $taskMode package: $taskExecutable"
        Write-Output "Contents/hash/validation manifest: $taskManifestPath"
    }
} finally {
    Pop-Location
}
