# Building Ogygia

The [first 28 October rebuild record](package-rebuild-2026-10-28.md) covers the
scalar-lookup packages and their packaged runtime checks. The subsequent
[shutdown repair refresh](../devices/alcatel-ot715/shutdown-regression-2026-10-28.md#package-refresh)
records the Debug and Release packages from that repair.

Debug and standalone OT-208 builds use the checkout's CPython 3.15 `.venv` by
default. The shared Windows Release build uses `build/release-venv` when it
exists and otherwise checks `.venv`. Use `-Python` to select another environment.
Release requires CPython 3.15 with the JIT enabled by default and also uses
PyInstaller's bytecode optimization level 2. The staged and installed Release
self-tests check that the bundled interpreter actually executes JIT code.

To create the Release environment from upstream CPython on Windows x64, use
Visual Studio C++ Build Tools and the CPython JIT build prerequisites. Run the
following from the Ogygia checkout. [CPython JIT build guide](https://github.com/python/cpython/blob/v3.15.2/Tools/jit/README.md)

```powershell
git clone --depth 1 --branch v3.15.2 https://github.com/python/cpython.git build/cpython-3.15.2
$env:PreferredToolArchitecture = 'x64'
.\build\cpython-3.15.2\PCbuild\build.bat -p x64 --pgo --experimental-jit
$taskCpython = 'build/cpython-3.15.2'
.\.venv\Scripts\python.exe "$taskCpython/PC/layout" --source $taskCpython --build "$taskCpython/PCbuild/amd64" --copy build/python315-release --include-stable --include-pip --include-venv --include-dev --include-tcltk
.\build\python315-release\python.exe -m venv build/release-venv
.\build\release-venv\Scripts\python.exe -m pip install -e ".[dev]"
```

The upstream build can fetch its own dependencies. PyInstaller starts an
isolated interpreter, so the packaged Release uses the compiled JIT default.

`scripts/build.ps1 debug` and `scripts/build.ps1 release` build each package in a
new directory under `build/package-staging`. PyInstaller never receives the
installed `dist/ogygia-MODE` directory as its collection destination. The shared
Windows executables are `ogygia-debug.exe` and `ogygia-release.exe`.
The original About artwork and the multi-size Windows icon live in
[`src/phoneemu/branding`](../../src/phoneemu/branding). The smallest EXE icon
sizes use a handset crop so it stays legible in Explorer and the taskbar.

The script configures and self-tests the clean staged executable, copies its
generated files into the existing installation, then self-tests the installed
executable. Firmware, NVRAM and captures beside the installed EXE are retained.
`-SkipRuntimeSelfTest` explicitly skips the staged and installed executable
self-tests; report those checks as skipped when using that switch.
If an older generated native-hook DLL is absent from the new package, that one
DLL moves into the stage's backup directory so it cannot silently override the
new package's Python fallback. No recursive deletion is performed.

`build/package-staging/latest-ogygia-MODE.json` records the clean package, matching
PyInstaller work directory and installation. The default package verifier reads
that manifest to locate matching build inputs, rejects mismatches, and still
audits every file in the installed directory. User-added firmware and captures
there remain reportable; they are not silently exempted from package checks.

`-NoInstall` stops after creating the complete clean stage and prints its path.
For that stage, pass its printed package path and matching `work/ogygia-MODE`
path explicitly to the verifier. The default manifest points to the installed
stage.

To audit the actual clean deliverable separately from those user-added files:

```powershell
$taskBuild = Get-Content build/package-staging/latest-ogygia-release.json | ConvertFrom-Json
.\.venv\Scripts\python.exe scripts/verify_packages.py release --package-dir $taskBuild.package_dir --build-dir $taskBuild.build_dir --input C:\firmware\w5200.bif --require-runtime-pass
```

The verifier's runtime audit is LG-specific and reads captures from
`artifacts/devices/lg-w5200/release-interactive` (or `debug-interactive`). Prepare
a corresponding fresh external-firmware run before auditing; the verifier does
not launch firmware or establish the freshness of an existing capture folder.
Supply all relevant external firmware/reference inputs with repeated `--input`
arguments when
checking a deliverable for accidental inclusion. Staging does not weaken the
content, build-input, documentation or executable-identity checks.

This 400-quantum LG audit does not validate OT-715 behavior. Separate device validators
record OT-715 and multi-device package scenarios with their own scope and results.

Staging regression tests exercise real PowerShell merge/backup operations,
matching and invalid manifests, and deliberate prohibited-file fixtures.
Firmware, runtime data and compiled packages remain outside Git.

For standalone OT-208 Debug and Release builds, `scripts/build_ot208.ps1`
stages a separate distribution and can verify the original firmware's first
frame using an external image. See [OT-208 packaging](../devices/alcatel-ot208/packaging.md).

To reuse a portable installation's phone storage, pass its existing file with
`--nvram` or OT-208's `--storage`. Set `save_state_directory` in your host settings
to reuse its save slots. For devices with working-directory defaults, you can
also run the new executable by its full path from the old working directory.

Both Windows packages build and include the independent OT-715 VOX decoder and
its identity metadata. Pass `-Zig C:\tools\zig.exe` for an existing compiler
when no verified cached decoder is present. The decoder builder downloads
nothing. The package includes exact source under `src/ot715/native`, its builder
under `scripts`, and upstream notices under `licenses/gsm-codec-lib`.

The `-Zig` packaging option is forwarded to all four native builders: CPU
observers, VOX decoder, LCD observer and OT-756 clock-history validator.
Builders reuse an existing library only when its source/output identity checks
pass; otherwise they build with the selected local compiler. No compiler is
downloaded. The CPU observer also has a [separate builder](native-hooks.md#building).
Without a cached VOX library, the Windows package build needs an explicit VOX
compiler even if MSVC is available for the observer helper.

The runtime self-test also decodes a synthetic GSM-HR frame without firmware.
See [VOX playback](../devices/alcatel-ot715/ot715-vox-playback.md) for scope.
