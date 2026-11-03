# Native cleanup after fresh audio stop epochs

## Current evidence — 2026-11-03

**CONFIRMED:** the fourth continuously observed native playing-stop request
uses the same finite CPU cleanup code as the earlier stops. The external
`fourth-stop-integrated-20261103-224054/pre-audio-off.ppst` stops at
`080D9856`, CPU200757299/device436109179. Its request, seven already spent WT
notifications, native callback enqueue/dequeue and VBI839 records remain
separate from the first three histories. The actual AM queue is8/8; its wrapped
shutdown slot is45BF4. These values come from recorded native work, not a formula
derived from the cycle number.

`OpaqueDSPAudioOffCycle` confines the same H16 read/shift/same-word `STRH`
sequence described in [the original proof](opaque-audio-off-control.md).
Low2 is known zero and upper14 remains unknown. Both Board acceptance and the
global store observation must occur before the native clobber tail can finish
at080D978A. Its new authoritative publication appends a separate serial/request
record while retaining word representative0/mask3. No full-word DSP readback,
completion, sample or new virtual input is supplied.

**CONFIRMED:** the integrated native execution completes that nine-instruction
proof and then reaches real software state2. The coherent next archive is
`fourth-clear-integrated-20261103-225743/pre-analog-shutdown.ppst`, at
`080D8EE8`, CPU200761881/device436269261. Current analog authority is the prior
CPU-authored FF; low5 is known1F and upper11 remains unknown. The register queue
is6/6, and its entire40-byte content matches the baseline continuously recorded
by this stop's native producer.

## Guarded reuse of the analog instruction proofs

`AnalogShutdownCycle` reuses the established known-nonzero and low2-clear
algorithms in [the earlier cycle3 evidence](analog-shutdown-output-cycle.md).
The raw unlocked instructions, supplied C `sub_1840C0` and family `afe2.c`
explain the same software order. Primary MT6223 Rev2.10 printed page311 defines
the low5 R/W controls; reserved upper11 read semantics remain **UNKNOWN**.

Each new owner requires its own actual stop serial/request hash, consumed
callback token, native state2, completed mask3 clear, original pending AFE
record and every separately retained preceding shutdown/output record. Its
register-queue callback supplies the actual producer-time bytes, rather than a
synthetic counter baseline. Earlier owners are never reset or rebound to a new
request. Histories remain immutable throughout each instruction proof.

At080D8EE8 all possible upper11 assignments are nonzero because retained low5
is1F. The unchanged native code overwrites the opaque register and flags before
the later branch. The later L1AUDIO path at081842AC clears only low2 and echoes
the upper11 to the same register at081842BC; validation continues through
081842C4. Its authoritative append records representative1C/mask1F, without
learning the reserved bits. Native flags, frame, code, operands and both store
observations remain mandatory. A different consumer, full essential read,
missing request or unaccounted queue change remains diagnostic.

The actual fourth known-nonzero leaf is regression-tested using the coherent
archive and unmodified native instructions. A separately labelled constructed
low2 fixture tests the finite instruction/ownership contract.

**CONFIRMED:** the subsequent integrated execution also reaches the real fourth
L1AUDIO low2 consumer and completes its native read/store/clobber sequence with
both store observations. `fifth-programming-20261103-230940/pre-fir.ppst` is the
coherent next boundary at080D97C4, CPU200772672/device436280052, before the fifth
native FIR copy. Its source manifest records no source changes, guest patches
or reconstructed histories. The authority retains separate shutdown rows3/4,
all earlier zero/FF outputs, and representative1C/mask1F/unknownFFE0. The native
fourth stop remains seven spent notifications; no input credit is reset.

A normal save/load regression compares the complete graph, CPU, clocks,
ordinary memory and histories at that real boundary. This confirms CPU cleanup
and storage of its provenance; it does not establish physical power shutdown,
AFE completion, sound or a later UI transition.

## Append-only authority and validation

Shutdown records retain their original list shape and serial3 entry. New
entries require the complete preceding shutdown and zero/FF ledger; they
cannot skip or replay a cycle. The public partial-control representative is
selected by the newest recorded cycle, so an older FF record cannot hide a
later native1C clear.

Prospective queued-output support retains serial3's exact proof shape. Later
serials additionally bind the actual native first-wait timer entry; zero and FF
must share it and the same fresh request/wait identity. This field identifies a
native timer object, not hardware timing or power completion. Component tests
for prospective later outputs are labelled synthetic and do not establish
native execution or add external inputs.

Focused checks are in `tests/test_ot208_audio_off_cycle.py` and
`tests/test_ot208_analog_shutdown_epoch.py`; the unchanged earlier behavior is
checked by `tests/test_ot208_analog_shutdown_output_cycle.py`. Firmware,
archives, reference inputs and runtime captures remain external.
