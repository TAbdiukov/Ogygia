param([ValidateSet("debug","release")][string]$Mode="debug", [switch]$NoInstall, [string]$Zig, [string]$Python,
      [switch]$SkipRuntimeSelfTest)
$ErrorActionPreference = "Stop"

function Get-BundledDeviceModules {
    param([string]$Directory)
    $taskModules = @()
    foreach ($taskDefinitionPath in Get-ChildItem -LiteralPath $Directory -Recurse -Filter "definition.json" -File) {
        $taskDefinition = Get-Content -LiteralPath $taskDefinitionPath.FullName -Raw | ConvertFrom-Json
        foreach ($taskEntry in $taskDefinition.entrypoints.PSObject.Properties) {
            $taskModules += ($taskEntry.Value -split ':')[0]
        }
        foreach ($taskChannel in $taskDefinition.at_channels) {
            $taskModules += ($taskChannel.adapter -split ':')[0]
        }
    }
    $taskModules | Sort-Object -Unique
}

function Move-ObsoleteNativeHook {
    param([string]$Package, [string]$Installed, [string]$Backup)
    $taskNativeRelative = "_internal/w5200/native/w5200_native.dll"
    $taskNewNative = Join-Path $Package $taskNativeRelative
    $taskOldNative = Join-Path $Installed $taskNativeRelative
    if (-not (Test-Path -LiteralPath $taskNewNative -PathType Leaf) -and
        (Test-Path -LiteralPath $taskOldNative -PathType Leaf)) {
        # This one generated DLL would otherwise be auto-loaded despite being
        # absent from the validated package. Preserve it outside installed dist.
        New-Item -ItemType Directory -Path $Backup -Force | Out-Null
        $taskNativeBackup = Join-Path $Backup "w5200_native.dll"
        if (Test-Path -LiteralPath $taskNativeBackup) {
            throw "Obsolete native hook backup already exists: $taskNativeBackup"
        }
        Move-Item -LiteralPath $taskOldNative -Destination $taskNativeBackup
        return $taskNativeBackup
    }
}

$taskRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'resolve_python.ps1')
if ($Mode -eq 'release' -and -not $Python) {
    $taskReleasePython = Join-Path $taskRoot 'build/release-venv/Scripts/python.exe'
    if (Test-Path -LiteralPath $taskReleasePython -PathType Leaf) { $Python = $taskReleasePython }
}
$taskPython = Resolve-OgygiaPython -Root $taskRoot -Python $Python
$taskSelfTestArguments = @('--runtime-self-test')
if ($Mode -eq 'release') {
    # PyInstaller ignores Python environment variables. Test the interpreter's
    # compiled-in default before starting the build.
    & $taskPython -I -c 'import sys; sys.exit(not sys._jit.is_enabled())'
    if ($LASTEXITCODE) {
        throw 'Release requires CPython 3.15 with the JIT enabled by default. See docs/shared/build-packages.md for build/release-venv setup or pass -Python.'
    }
    $taskSelfTestArguments += '--require-python-jit'
}
Set-Location -LiteralPath $taskRoot
# Never give PyInstaller the user's installed directory: its onedir rebuild
# removes that directory, which may also contain external firmware and saves.
$taskStageRoot = Join-Path $taskRoot ("build/package-staging/{0}-{1}" -f $Mode, [guid]::NewGuid().ToString("N"))
$taskStageDist = Join-Path $taskStageRoot "dist"
$taskStageWork = Join-Path $taskStageRoot "work"
$taskStageSpec = Join-Path $taskStageRoot "spec"
New-Item -ItemType Directory -Path $taskStageRoot | Out-Null
New-Item -ItemType Directory -Path $taskStageDist,$taskStageWork,$taskStageSpec | Out-Null
$taskNativeArguments = @("scripts/build_native_hooks.py", "--optional")
if ($Zig) { $taskNativeArguments += @("--zig", $Zig) }
& $taskPython @taskNativeArguments
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$taskVoxArguments = @("scripts/build_ot715_vox_codec.py")
if ($Zig) { $taskVoxArguments += @("--zig", $Zig) }
& $taskPython @taskVoxArguments
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$taskLcdArguments = @("scripts/build_ot715_lcd_observer.py", "--optional")
if ($Zig) { $taskLcdArguments += @("--zig", $Zig) }
& $taskPython @taskLcdArguments
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$taskClockArguments = @("scripts/build_ot756_clock_history.py", "--optional")
if ($Zig) { $taskClockArguments += @("--zig", $Zig) }
& $taskPython @taskClockArguments
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $taskPython -m compileall -q src
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$taskOptions = @("--onedir","--console","--name","ogygia-$Mode","--paths",(Join-Path $taskRoot "src"),"--collect-all","unicorn","--collect-all","pygame",
                 "--collect-submodules","ot715","--collect-submodules","ot756","--collect-submodules","w5200",
                 "--collect-submodules","phoneemu",
                 "--icon",(Join-Path $taskRoot "src/phoneemu/branding/ogygia.ico"),
                 "--add-data",("{0};phoneemu/branding" -f (Join-Path $taskRoot "src/phoneemu/branding")),
                 "--add-data",("{0};devices" -f (Join-Path $taskRoot "devices")),
                 "--add-data",("{0};profiles" -f (Join-Path $taskRoot "profiles/ot208-unlocked.toml")),
                 "--recursive-copy-metadata","py7zr",
                 "--distpath",$taskStageDist,"--workpath",$taskStageWork,"--specpath",$taskStageSpec)
# Trusted device entrypoints and AT adapters are discovered at runtime. Declare
# their modules to the freezer so a new bundled driver remains available.
foreach ($taskEntryModule in Get-BundledDeviceModules -Directory (Join-Path $taskRoot "devices")) {
    $taskOptions += @("--hidden-import", $taskEntryModule)
}
$taskNativeLibrary = Join-Path $taskRoot "build/native/w5200_native.dll"
$taskIncludeNative = Test-Path -LiteralPath $taskNativeLibrary
if ($taskIncludeNative) {
    $taskOptions += @("--add-binary","$taskNativeLibrary;w5200/native")
}
$taskVoxLibrary = Join-Path $taskRoot "build/ot715-vox/ot715_vox.dll"
$taskVoxMetadata = Join-Path $taskRoot "build/ot715-vox/build.json"
$taskOptions += @("--add-binary", "$taskVoxLibrary;ot715/native",
                  "--add-data", "$taskVoxMetadata;ot715/native")
$taskLcdLibrary = Join-Path $taskRoot "build/ot715-lcd/ot715_lcd_observer.dll"
if (Test-Path -LiteralPath $taskLcdLibrary -PathType Leaf) {
    $taskLcdMetadata = Join-Path $taskRoot "build/ot715-lcd/lcd-observer-build.json"
    $taskOptions += @("--add-binary", "$taskLcdLibrary;ot715/native",
                      "--add-data", "$taskLcdMetadata;ot715/native")
}
$taskClockLibrary = Join-Path $taskRoot "build/ot756-clock/ot756_clock_history.dll"
$taskIncludeClock = Test-Path -LiteralPath $taskClockLibrary -PathType Leaf
if ($taskIncludeClock) {
    $taskClockMetadata = Join-Path $taskRoot "build/ot756-clock/clock-history-build.json"
    $taskOptions += @("--add-binary", "$taskClockLibrary;ot756/native",
                      "--add-data", "$taskClockMetadata;ot756/native")
}
if ($Mode -eq "release") { $taskOptions += @("--optimize","2") }
& $taskPython -m PyInstaller @taskOptions (Join-Path $taskRoot "run.py")
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$taskPackage = Join-Path $taskStageDist "ogygia-$Mode"
if ($taskIncludeNative -and -not (Test-Path -LiteralPath (Join-Path $taskPackage "_internal/w5200/native/w5200_native.dll"))) {
    throw "Generated package is missing the selected native hook library"
}
foreach ($taskVoxFile in @("ot715_vox.dll", "build.json")) {
    if (-not (Test-Path -LiteralPath (Join-Path $taskPackage "_internal/ot715/native/$taskVoxFile"))) {
        throw "Generated package is missing the VOX decoder or its provenance: $taskVoxFile"
    }
}
if ($taskIncludeClock) {
    foreach ($taskClockFile in @("ot756_clock_history.dll", "clock-history-build.json")) {
        if (-not (Test-Path -LiteralPath (Join-Path $taskPackage "_internal/ot756/native/$taskClockFile"))) {
            throw "Generated package is missing the selected clock-history validator or its provenance: $taskClockFile"
        }
    }
}
& $taskPython scripts/configure_windows_launcher.py $Mode --package-dir $taskPackage
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$taskExecutable = Join-Path $taskPackage "ogygia-$Mode.exe"
if ($SkipRuntimeSelfTest) {
    Write-Output "Staged runtime self-test skipped by request."
} else {
    & $taskExecutable @taskSelfTestArguments
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
foreach ($taskFile in @("README.md","LICENSE","THIRD_PARTY_NOTICES.md")) {
    if (Test-Path -LiteralPath $taskFile) { Copy-Item -LiteralPath $taskFile -Destination $taskPackage -Force }
}
foreach ($taskDirectory in @("licenses","profiles","examples","docs","devices")) {
    if (Test-Path -LiteralPath $taskDirectory) { Copy-Item -LiteralPath $taskDirectory -Destination $taskPackage -Recurse -Force }
}
$taskBranding = Join-Path $taskPackage "src/phoneemu/branding"
New-Item -ItemType Directory -Path $taskBranding -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $taskRoot "src/phoneemu/branding/ogygia-logo.png") -Destination $taskBranding
# The independently licensed decoder ships with its exact buildable source.
# Original PC Suite binaries, firmware and encoded sound resources are not inputs.
$taskVoxSource = Join-Path $taskPackage "src/ot715"
$taskSourceScripts = Join-Path $taskPackage "scripts"
New-Item -ItemType Directory -Path $taskVoxSource,$taskSourceScripts -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $taskRoot "src/ot715/native") -Destination $taskVoxSource -Recurse -Force
Copy-Item -LiteralPath (Join-Path $taskRoot "scripts/build_ot715_vox_codec.py") -Destination $taskSourceScripts -Force
# The optional validator ships with its exact buildable, firmware-free source.
$taskClockSource = Join-Path $taskPackage "src/ot756/native"
New-Item -ItemType Directory -Path $taskClockSource -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $taskRoot "src/ot756/native/clock_history.c") -Destination $taskClockSource -Force
Copy-Item -LiteralPath (Join-Path $taskRoot "scripts/build_ot756_clock_history.py") -Destination $taskSourceScripts -Force
# Compiler discovery is imported by the companion's standalone build script.
Copy-Item -LiteralPath (Join-Path $taskRoot "scripts/build_native_hooks.py") -Destination $taskSourceScripts -Force
$taskOutput = Join-Path $taskRoot "dist/ogygia-$Mode"
if ($NoInstall) {
    # Keep a running installed phone and its saves untouched. The staged
    # directory is a complete portable package; self-tests follow the selected policy.
    Write-Output "Clean package (installation skipped): $taskPackage"
    exit 0
}
New-Item -ItemType Directory -Path $taskOutput -Force | Out-Null
$taskObsoleteNative = Move-ObsoleteNativeHook -Package $taskPackage -Installed $taskOutput -Backup (Join-Path $taskStageRoot "obsolete-generated")
# Merge only the clean package's generated files. Unrelated files in dist,
# including the user's firmware, captures and NVRAM, are never removed.
foreach ($taskItem in Get-ChildItem -LiteralPath $taskPackage -Force) {
    Copy-Item -LiteralPath $taskItem.FullName -Destination $taskOutput -Recurse -Force
}
$taskInstalledExecutable = Join-Path $taskOutput "ogygia-$Mode.exe"
if ($SkipRuntimeSelfTest) {
    Write-Output "Installed runtime self-test skipped by request."
} else {
    & $taskInstalledExecutable @taskSelfTestArguments
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
$taskManifest = @{
    mode = $Mode
    package_dir = $taskPackage
    build_dir = (Join-Path $taskStageWork "ogygia-$Mode")
    spec_dir = $taskStageSpec
    installed_dir = $taskOutput
    obsolete_native_backup = $taskObsoleteNative
    installation_policy = "Merge generated package files; preserve unrelated existing files"
    runtime_self_tests = if ($SkipRuntimeSelfTest) { "skipped" } else { "passed" }
}
$taskManifestPath = Join-Path $taskRoot "build/package-staging/latest-ogygia-$Mode.json"
$taskManifest | ConvertTo-Json | Set-Content -LiteralPath $taskManifestPath -Encoding UTF8
Write-Output "Clean package: $taskPackage"
Write-Output "Installed without deleting user files: $taskOutput"
Write-Output "Build manifest: $taskManifestPath"
exit 0
