# One same-word analog buffer-control clear

## Actual second reader

The first [known-nonzero analog read](opaque-analog-audio-power-read-evidence.md)
completed unchanged. The next essential access is H16 `80500208` at
`081842AC`, CPU195369829, in the native L1AUDIO task. The complete external
checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/known-analog-control-to-next-audio-read-checkpoint`;
its diagnostic SHA256 is
`e691ee1009d2144af0620c2567d9d293423eaa7901b800545500562aa18844dff`.
Matching RAM/SRAM, authored configuration, bounded WT history and the completed
first-read sidecar `opaque-analog-read-snapshot.json` are present.

**CONFIRMED runtime:** shared power-request backing remainsFF, with its original
queued request unchanged. AFE start remains pending1. The bounded WT owner has
spent exactly seven notifications and observed native software state2; this
does not establish physical DSP or analog completion. Ordinary AM state and
producer/consumer remain `(0,0,2,2)`. The separate register queue remains1/1,
retaining its first `(80500208,FF)` record, and flag45B78 remains1.

The current native operands are `R0=4`, `R1=80500200`, `R2=R3=0`,
`R4=45BA4`, `R5=45B24`, `R6=R7=0`, `SP=40007964`, `LR=081AD6EB`.
The live LR belongs to the immediately preceding helper call; the actual
outer return `080E9673` is saved atSP+34. The driver loop calls the registered
function at `080E9670`; its containing function begins at `08183E08`.

## Evidence and uncertainty lifetime

**CONFIRMED primary:** MT6223 Rev2.10 printed page311 defines low5 bits of
`AFE_AAPDN_CON` as R/W control fields. Its reserved upper11 bits have unknown
readback. The actual MCU FF request therefore establishes low5=1F, not a full
readback word or physical power state.

**CONFIRMED raw:** the second consumer tests only known fields:

`081842AC` LDRH → `42AE/42B0` test low2 nonzero →
`42B2/42B4/42B6` test bits3..2 nonzero →
`42B8/42BA` clear low2 → `42BC` H16 store to the same port.

Both branches fall through for every upper11 assignment. The sole
unknown-dependent store is exactly `source & FFFC` to its source register;
no unknown field is interpreted, copied into ordinary RAM or sent elsewhere.
The source registerR0 is then overwritten by the literal load at `42BE`.
All registers and flags already converge at `42C0`; the implementation also
guards `42C0` and the known ADDS at `42C2`, retiring at `42C4` before its
following ordinary store. At the gate, `R0=80500208`, `R1=80500200`, `R2=3`,
`R3=SP`, and CPSR=80000033 for all upper-bit combinations.

Supplied reference C `sub_1840C0`, lines416154–416172, corroborates the two
tests, same-word shift clear and a following queued zero request. The matching
family `afe2.c` around2153–2166 describes output buffers off before delayed
DAC power-down. These are supporting sources; neither C is compiled into the
emulator. Runtime and raw instructions determine the accepted path.

## Narrow authoritative publication

`OpaqueAnalogAudioPowerLow2Clear` is intrinsically disabled. The active
integration can select it as capture of MCU-authored control output; it
supplies no new virtual hardware input. It admits this exact H16 read once,
after the first opaque read completed. Earlier startup/read phases delegate
without guest-memory inspection.

The owner requires the external unlocked image, actual ordinary memory and
registers, real pending analog/AFE/WT snapshots, completed first-read history,
the actual shared FF and a dedicated authoritative partial-record callback.
Relevant operands, native code, the consumed packets, request flags, register
queue and saved driver/caller chain must match. Unrelated task registers are
captured at entry and retained through the sequence, rather than fixed across
tasks. Every continuation rechecks code, frame and parent identity.

The read representative is1F with known mask001F and unknown maskFFE0.
Both Board and global-store observations are required for the exact
`1C@80500208`, H16, `PC=081842BC`. The analog owner's dedicated
`record_partial_low2_clear` records only this operation, retains the original
FF record and pending request, changes the shared representative to1C and
publishes known low5=1C / unknown upper11=FFE0. The original snapshot format
is identical before the first partial publication, including for a held
pre-extension owner upgraded without resetting history.

The shared1C is explicitly an opaque representative, not a complete authored
or physical halfword. All other reads remain diagnostic. The generic AFE
fallback also refuses a zero overwrite of either pendingFF or partial1C,
including after the dedicated capture owners are disabled.

**UNKNOWN and unsupported:** the subsequent separately queued zero output,
a whole-word zero test after that request, reserved read-as-zero, physical
power-down, AFE20 operation clearing, samples, interrupts, another WT reply,
repeated invocation and key/UI acceptance. Knowing low5=0 would not determine
whether the complete halfword is zero; this proof supplies no such zero.

## Validation

The new component/native file passes63 checks. Its union with the earlier
analog read, queued analog request and passive AFE suites passes277 checks
with zero skips in19.24 seconds. Compilation and whitespace checks pass.

The component/native tests restore the exact actual checkpoint and execute
the original read, both tests, same-word store and register/flags clobbers
without guest patches, callback substitution or additional hardware values.
They verify unchanged RAM/SRAM, original FF history, pending AFE/WT records,
the partial low5 publication and strict future/fallback retirement.

An exhaustive isolated native test executes all2048 possible upper11 values.
Every run takes the identical path, writes exactly its own `source & FFFC`
to the same port, and reaches an identical complete CPU state at the gate.
It leaves ordinary RAM/SRAM unchanged. These mathematical representatives
prove uncertainty liveness; they are not captured physical readback values.

Focused negatives cover exact widths/PC/frame, altered code or parents,
unexpected stores, stale backing, missing/duplicate Board or global store
observations, preserved first-read history and rejected future zero writes.
External inputs use `OT208_UNLOCKED_FIRMWARE` and
`OT208_ANALOG_LOW2_CLEAR_CHECKPOINT`; absent evidence skips rather than passes.
No desktop action or live-runtime input is used in preparation.

## Board integration and actual continuation

Five Board regressions retain real constructor bindings and restore captured
parent metadata for the short native RMW. Both store observers must authorize
publication, unrelated stores fail before mutation, and direct fallback zero
writes remain diagnostic. The configured component/Board/first-read/analog/AFE
union passes289 checks without skips in23.36 seconds. An earlier test expected
the old retirement error text; the new narrower owner still rejected the access,
so only that test's diagnostic expectation changed.

Actual controlled execution completes the clear and publishes representative1C
with known mask1F/unknownFFE0. Original FF history and all seven spent inputs
remain intact. The firmware then enters its next native MED coefficient copy;
the queued80500208/0 request remains producer/consumer2/1 and has not been
dequeued. Complete external `analog-low2-clear-to-second-fir-copy-checkpoint`
has diagnostic SHA256
`179ede66968610e5f6b14b9fc7fccf3709a64a8c378993e9d99f250796a6b8af`.
No new reply, physical power result or UI-key callback is supplied or inferred.
