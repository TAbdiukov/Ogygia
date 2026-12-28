function Resolve-OgygiaPython {
    param([string]$Root, [string]$Python)

    if (-not $Python) { $Python = Join-Path $Root '.venv/Scripts/python.exe' }
    $taskExecutable = Get-Command -Name $Python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($taskExecutable) {
        $ErrorActionPreference = 'SilentlyContinue'
        $PSNativeCommandUseErrorActionPreference = $false
        $taskVersion = & $taskExecutable.Source -E -c "import sys; print(sys.implementation.name, '.'.join(map(str, sys.version_info[:2])))" 2>$null
        if ($LASTEXITCODE -eq 0 -and 'cpython 3.15' -ceq $taskVersion) { return $taskExecutable.Source }
    }
    throw "CPython 3.15 is required. '$Python' did not pass the version check. Create .venv with 'py -3.15 -m venv .venv' or pass -Python with a CPython 3.15 executable."
}
