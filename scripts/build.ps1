param([ValidateSet("debug","release")][string]$Mode="debug")
$ErrorActionPreference = "Stop"
$taskRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $taskRoot
& ./.venv/Scripts/python.exe scripts/build_native_hooks.py --optional
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& ./.venv/Scripts/python.exe -m compileall -q src
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$taskOptions = @("--noconfirm","--onedir","--console","--name","w5200emu-$Mode","--paths","src","--collect-all","unicorn","--collect-all","pygame")
if (Test-Path -LiteralPath "build/native/w5200_native.dll") {
    $taskOptions += @("--add-binary","build/native/w5200_native.dll;w5200/native")
}
if ($Mode -eq "release") { $taskOptions += @("--optimize","2") }
& ./.venv/Scripts/python.exe -m PyInstaller @taskOptions run.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& ./.venv/Scripts/python.exe scripts/configure_windows_launcher.py $Mode
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$taskOutput = Join-Path $taskRoot "dist/w5200emu-$Mode"
$taskExecutable = Join-Path $taskOutput "w5200emu-$Mode.exe"
& $taskExecutable --runtime-self-test
if ($LASTEXITCODE) { exit $LASTEXITCODE }
foreach ($taskFile in @("README.md","OT715_STATUS.md","LICENSE","THIRD_PARTY_NOTICES.md")) {
    if (Test-Path -LiteralPath $taskFile) { Copy-Item -LiteralPath $taskFile -Destination $taskOutput -Force }
}
foreach ($taskDirectory in @("licenses","profiles","examples","docs")) {
    if (Test-Path -LiteralPath $taskDirectory) { Copy-Item -LiteralPath $taskDirectory -Destination $taskOutput -Recurse -Force }
}
exit 0
