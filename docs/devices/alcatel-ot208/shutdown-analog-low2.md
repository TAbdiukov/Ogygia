# Feeling_Off native analog low2 output

2026-11-04. This continues the proven [V38 nonzero control test](cpu-control-confinements-v38.md).
It supplies no new virtual status, zero readback, DSP completion or interrupt.

**CONFIRMED actual boundary:** the coherent external archive
`native-shutdown-analog-nonzero-20261104-033000/pre-boundary.ppst` is at native
H16 `80500208` read `081842AC`, CPU216871009/device541231841. The resource99
stop has reached native state2, its AM shutdown callback is consumed26/26,
and register queue24/24 still matches its continuously observed stop baseline.
The actual earlier FF leaves only documented R/W low5=`1F` known; upper11
physical read bits remain unknown.

`OpaqueShutdownAnalogLow2Clear` reuses the exact twelve following instructions
through `081842C4`. Native tests of the known low bits take the same path for
all2,048 possible upper-lane patterns. The same-word H16 store at `081842BC`
clears low2, yielding known controls`1C`; its upper11 lanes are echoed without
being learned. The register and NZCV are clobbered before the caller can use
them. Both Board acceptance and the actual global store observation are
required. Unexpected stores, widths, callers, source histories and replays
remain diagnostic.

The separate authority receipt binds the resource99 stop request, completed
nonzero proof, preceding actual FF, exact source-authority snapshot, native
frame and retained queue. It appends `captured_shutdown_audio_low2` and changes
only the current control representative to28, known mask`001F`/unknown`FFE0`.
The ten earlier shutdown-clear records and eighteen Wood queued-output records
stay intact. No zero/FF pair is invented for the unused Wood tone12 controller.

Old FF and zero consumers derive detached historical views only after this
specific later publication is checked. Their recorded requests, sources,
hashes and spent input budgets remain unchanged. The actual current bus word
is kept separate from those historical metadata views. These views are never
functional register reads.

**CONFIRMED installed execution:** the unchanged firmware executes the13-PC
read/store/clobber sequence and then issues another real native queued zero.
`runs/native-shutdown-low2-20261104-035500/pre-boundary.ppst` stops before its
H16 output at `080D8EAA`, CPU217028190/device541389022. The register queue has
actually advanced24/24→25/25; AM remains26/26 and flags are
`0000000001000000`. The zero has not been stored. This immutable-source run
records no source changes, contacts, guest patches or reconstructed history.
No final storage-return or RTC power-control receipt exists yet; shutdown is
still open.

V39 adds a separate root and authoritative optional record. Exact V38 and older
configuration migrations may add only fresh unissued resources/None, retaining
all existing CPU-confinement, stop/start, BPI and cold-receive histories. Current
archives require the complete source/publication and callback joins; missing
records reject.

Configured validation:41 component/native cases (including all2,048 upper-bit
patterns and both store-observation orders) plus7 installed Machine/archive
cases, zero skips. The installed checks preserve ordinary RAM/SRAM, old
histories and input budgets and compare complete CPU/model/memory state after
normal save/load. Arithmetic fixture words are labelled mathematical inputs,
not live hardware results. Firmware and captures remain external.
