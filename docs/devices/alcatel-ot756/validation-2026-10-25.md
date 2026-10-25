# OT-756 performance and integration closure, 2026-10-25

This batch adds native wired AT/force-wire integration, coherent optional clock
contracts, faster host validation and current three-phone documentation.
It does not claim a completed handset port or a clean full regression gate.
Firmware remains external; its supported identity is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

## Native timer-read optimization

The optional Windows CPython companion scans the current retired timer records
in C on every invocation. All original MMIO callbacks, code/frame/ownership
guards, instruction iterations, IRQs, device clocks and diagnostic transactions
remain in place. Invalid, custom, oversized-integer or unsupported-runtime input
uses the original Python validator. This is a host optimization, with no new
guest policy, save-state fields or firmware patch.

The [Home-to-menu benchmark](performance.md#short-native-home-to-menu-comparison)
normally loads the accepted fresh144p14 Home state, presses/releases the public
Select contact and executes original menu construction and LCD output. Both
runs reach the identical endpoint after2384 opportunities:

| Measurement | Python history checks | Native history checks |
| --- | ---: | ---: |
| Wall seconds |59.8337732 |47.3178857 |
| Process CPU seconds |57.6875 |45.890625 |
| Newly written native pixels |20480 |20480 |
| Final saved blobs, including mapped RAM |39 |39 |

The measured wall reduction is20.92%, CPU reduction20.45%, in one ordered pair.
Full CPU/banks/CP15, requested/completed work, IRQs, input chronology, active
menu264, LCD pixels, canonical save manifests and every saved byte match.
The helper performs28441 fresh checks during the timed interval. This is not
a general FPS, boot-time or real-time pacing guarantee. The initial R5-based
menu attempt remains BUDGET_EXHAUSTED and is documented separately.

The independent proof SHA-256 is
`5ac6ce125b95363dcfec5917b2ecef30f6f1c70bd72b444b255ce044bd12285b`.
Native helper DLL SHA-256 is
`6fa789c756cd3d279eb809f9157336b478e6d001d7d168fccafb3ea93c384a1e`.
Its source SHA-256 is
`e405859e9073a443ed7ec11a4ffd117aa7af34e7a6d3736287b2e7102e640eed`.
See [performance](performance.md) for guards, source identities, earlier mixed
RAM measurements, exact commands, reports and limitations.

The supplied PyPy runs the original instructions, but its bounded Home sample
takes1.547 times as long as CPython. CPython remains the supported default;
the new companion uses its normal GIL/stable ABI. PyPy and free-threaded Python
retain Python validation. See [runtime measurements](pypy-and-performance.md).
The companion uses CPython's [non-free-threaded stable ABI](https://docs.python.org/3/c-api/stable.html)
and [PyDLL](https://docs.python.org/3/library/ctypes.html#ctypes.PyDLL) to hold
the GIL during the scan.

## AT and UART

Interfacing lists Wired AT above raw UART0/1. Native249 executes the original
wired producer, allocator, queue, UART0 IRQ/rings, AT parser and transmitter to
return `OK`. Native253 starts that same service using UART0's force checkbox,
handles bounded NUL/FF junk, returns native `ERROR` for `AT+ZZZ`, then native
`OK` for a fresh `AT`. The independent recovery proof SHA-256 is
`809fa1684960a6a23c06b4b21f44c2aa71331fc4526196a539933e957fa4d674`.
No host parser or response is substituted.

UART1's force option requires native framing initialization, such as the
Infrared route. The override is explicitly virtual; physical connector pins
remain unknown. Other AT commands, radio connections, optical IrDA and sound
retain their own limits. See [UART/AT evidence](uart.md).

## Clock policy and remaining blocker

The separate counter/frame investigation confirms a relative325/48 (about6.77)
disagreement in the legacy grid. An explicit `counter32768` profile implements
the exact rational correction. Fresh launch retains the accepted legacy grid;
active archives are not silently retimed.

Corrected-clock continuation248 fails at original timestamp HIGH read
`PC=03B72062`, `LR=03B5CF41`, `SP=0003C290`, inside the Source1 handler.
Diagnostic254 reproduces the unchanged guard failure and captures the original
chain `16ECC → 120D0 → B476B4 → B476C8`, event10/tagAC20. The actual read has
ack-pending/native depth1/gate depth1; the outer final report is ack-ready.
That IRQ-origin public logger ABI is not yet modeled. No result or readiness
flag is supplied to bypass it. Corrected-clock Home remains blocked; this does
not turn a controlled timer test into a boot pass. See [virtual time](virtual-time.md).

## Regression and packages

The previous full gate remains **15797 PASS /58 FAIL /34 SKIP /0 ERROR**.
All58 failure groups close across the retained and repaired focused cases;
the reports preserve earlier failures and explain each fixture correction.
Later native-history checks close204 distinct cases, and packaging checks
pass34. Selections overlap and are not added as a new repository total.
Another full regression remains deferred by the user.
See [focused repairs and exact reports](regression-repairs-2026-10-25.md).

Normal build commands, with no self-test bypass or installed-directory update:

```powershell
.\.venv\Scripts\python.exe -m pip wheel . --no-deps --no-build-isolation --wheel-dir artifacts/shared/ot756-final-packages-20261025/wheel
.\scripts\build.ps1 debug -NoInstall -Zig C:\Projects\w5200emu\.venv\Lib\site-packages\ziglang\zig.exe
.\scripts\build.ps1 release -NoInstall -Zig C:\Projects\w5200emu\.venv\Lib\site-packages\ziglang\zig.exe
```

All three builds pass. Debug and release pass their ordinary frozen CPU/VOX
runtime self-tests. Their unique stages preserve installed user distributions.
The wheel contains the OT-756 language guide and handwritten validator C source;
the Windows packages contain the optional DLL, provenance and `python3.dll`.
Those self-tests do not expose the companion's status; its controlled packaged
layout check is separate from actual frozen CLI execution.

The built executable/source fingerprint is
`c45940aaa1ccc088f21ca7847a2e09c0dc00f3700faf55094f7397d900058ab4`.
The native-menu runtime is `fa1350c4…`; subsequent changes are packaging inputs
and three module docstrings. Unrelated pre-existing OT-715/shared changes remain
outside this commit; test/build manifests identify the actual working tree.
Build manifest SHA-256:
`314af6c2ab1d9d4f9d096a1255ea2e71dfff73c3528e6e5ca781329093b2d7b0`.

Launch remains the same as the other registered handsets; SIM is opt-in:

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot756.bin --sim
```

The source build enables the optional accelerator when its verified local
library is present. Build it with `scripts/build_ot756_clock_history.py --zig`
and the path to an existing compiler; no firmware or compiler download is used.
Without a compatible helper, the unchanged Python path remains available.
README/index/shared guides now name OT-715 and OT-756 separately and list all
three devices together. “Diagnostics” was early port tooling terminology,
not a recovered property of the supplied ROM.
