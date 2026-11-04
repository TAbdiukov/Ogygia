# Virtual wired headset transport

The new endpoint supplies an explicitly selected virtual accessory event through
the phone's original external-interrupt path. It does not patch a headset flag,
call a UI handler, supply an ADC sample, or establish speech or physical sound.
The speakerphone switch and wired headset are separate controls.

## Native evidence

The external ALNL1 composed image has SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Raw `0810C43C` calls EINT registration `080DD204` with channel0, read from
ROM `0823BF9E`, and callback `081855E5`. The Thumb callback starts at
`081855E4`. Registration stores callbacks in the native table at `1011C`.
It also registers logical interrupt11; the original inverse map at `E5D8`
matches ROM `0822DA74` and selects hardware line10 in the observed image.
The endpoint derives and verifies that map instead of seeding it.

The genuine no-SIM SOS confirmation capture is
`runs/native-nosim-sos-20261104-160200/native_sos_candidate.ppst`, SHA256
`1c91ac535da3bdf0da2345a8a21dbb830f66f77f65829b61480a74f8c56643dc`.
Its ordinary RAM contains `081855E5` in table slot0 and `080DB211` in slot7.
Its EINT mask is `7E`, controls0/7 are `87FF`, and status is0. Slot7 is a
different native callback; the headset endpoint owns only slot0.

The raw EINT LISR at `080DD0C8` reads `80020100`, masks/ACKs the source and
either starts software debounce or queues the native driver HISR. The EINT
HISR is `080DD070`: it invokes the registered callback at `080DD088`, clears
the deferred flag `1013C`, and unmasks the source. This register is **pending interrupt
status**, not a proven electrical pin reading. The historical model field
`levels` remains the explicit configured status baseline; the endpoint preserves
every uncontrolled bit and overlays only pending bit0 after selection.

The AUX callback reads state byte `10684`. Its zero branch at `08185636`
selects plug-in, invokes mic-bias setup, starts native timer `1068C` with
arguments0/10, queues source`38` to destination`2E`, SAP`77`, message`1EC3`,
and changes its own state/polarity. The opposite branch stops the timer and
queues `1EC4`. Matching-family `auxmain.c:381` (`AUX_EINT_HISR`) corroborates
this ordering; its board-specific pin/ADC constants are not imported.

The expected next hardware boundary is mic-bias control `8050010C` read at
`0818462E`, OR bit`20`, store at `08184634`. Existing battery/temperature input
supports only ADC channels0/6. No additional channel or ADC classification is
supplied by this module. Native plug execution and any subsequent barrier must
be captured separately; the component tests below do not prove that execution.

## Policy and interface

`VirtualHeadset` has a fixed capability flag, defaultFalse. An enabled but
pristine endpoint remains inactive until an explicit host
`set_connected(bool)` action. FirstFalse selects virtual absent state without an
interrupt. Repeated selections retain ordered host actions but create no extra
edge. A changed selection latches one pending status bit after real native
registration and the observed absent baseline are verified.

The selected virtual connection is stable across the native debounce interval.
The pending bit survives masking until ACK. The owned CIRQ level is published only when
EINT0 is unmasked and enabled; its line comes from the native inverse map.
Only an accepted guest write to `80020110` acknowledging bit0 clears the
current pending status. It does not by itself finish the stable host edge.
A queued opposite edge waits for the original AUX state/polarity changes and
the EINT HISR's actual deferred-flag clear. All ACK receipts remain retained;
the model never manufactures those native changes. Other
configured status bits, pending lines and guest control behavior keep their
existing owners. Integration must combine any future owners of the shared
EINT CIRQ line rather than overwrite their requests.

The API comprises `set_connected`, `service`, `read_override`,
`observe_eint_write`, `snapshot` and `validate_state`. The status override is
exactly address`80020100`, width4. Service runs at normal native boundaries;
the write observer receives only already accepted native mask/ACK writes.
All host actions, event sources, IRQ-level changes and ACK receipts are retained.
Source code/map/callback evidence is checked without a result cache. Callers
are not restricted by a service whitelist; device arguments and transport
ownership remain validated.

Save-state integration is owned separately. Old states may gain only the
pristine configured endpoint, with no reconstructed actions or events. Host
callbacks and the external image are rebound, not serialized as history.

## Component validation

With `OT208_UNLOCKED_FIRMWARE` pointing to the external unlocked package:

```powershell
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider -p no:faulthandler tests/test_ot208_virtual_headset.py
```

All45 revised component cases pass with no skips. They use explicitly synthetic
ordinary-memory/transport fixtures and the verified external native code image;
they do not execute a native plug callback. Coverage includes inactive/disabled
states, firstFalse, masking/unmasking, unrelated ACKs, repeated selections,
queued opposite edges, the exact native debounce requalification, callback/map/
code corruption, the final native HISR unmask after callback completion,
strict widths/types, snapshot detachment and retained-state
corruption. A prior combined invocation also
found four separate installed-state cases skipped because their genuine seed
environment was not supplied; those are not reported as passes here.

## Disproved single-pulse prototype and native debounce evidence

The initial36-case prototype consumed the whole host event on the first ACK.
Actual execution disproved that behavior: the native LISR saw software record
`10164 = 82 00 00` and delay50 through pointer`10118 -> 4B24`. With allow0,
it started the native debounce timer, masked and ACKed the source without
queueing EINT HISR work. Other driver activity continued; forcing AUX or its
allow byte would have skipped this original firmware path.

The genuine continuation `runs/native-headset-timer-20261104` reached original
`EINT_TIMER_CALLBACK` at `081884E0`, CPU208530430/device362743471. It toggled
the allow byte at `081884F6` and stopped before the actual mask-clear store
at `08188526`, CPU208530951. The normal pre-store archive SHA256 is
`55bb058c5d2ab82e4a6f409d3e9b88b3921431586e7277d1ae795a8c3de9fae2`.
No additional host action, RAM patch or reconstructed history produced that
callback. Native timing, not an inferred host delay, establishes this boundary.

The revised policy requalifies the same held virtual plug only on that actual
accepted unmask, with allow1, the same debounce object/table, delay50, and still
AUX0/polarity0. It records a second qualification with its fresh observed clock.
An ordinary poll, elapsed host time or repeated hostTrue supplies no credit.
The qualification is limited to this observed first plug path; an unvisited
different delay/edge remains diagnostic. The model supplies no ADC2 value.

The original single-pulse archives remain failed experimental evidence. They
are not repaired or reinterpreted as stable-level history.

A fresh replay from the original SIM seed, using the stable-level revision,
reached the actual AUX callback. The run
`runs/native-headset-stable-level-20261104` observed two original EINT LISRs,
one native timer callback/toggle/unmask and one EINT HISR/callback dispatch.
It stopped before the microphone-bias read at `0818462E`, CPU208532974/
device362746015. Normal archive SHA256
`773c316c51b0afbf0561a9ce70c045b58e53c2082aeae93a807a219d577b1ec5`
restored with an identical complete109293-node graph. The actual139-transaction
SIM history and keypad snapshot were unchanged. One hostTrue action was the
only new external event; source hashes were unchanged throughout the run.

That replay used the frozen44-case revision. A subsequent45th component
regression covers the native HISR's final unmask at `080DD09E`: when AUX,
polarity, ACK history and the cleared deferred flag already prove completion,
it finishes that event before considering debounce requalification. This adds
no state fields and preserves the queued-opposite race guard.

The final45-case source was then replayed afresh from the same original seed,
again with only one hostTrue. It executed the existing known-zero halfword
read at `0818462E` and stopped before `STRH` at `08184634`, with
R1/R2=`20`, R3=`8050010C`, CPU208532977/device362746018. This is the native
microphone-bias request, corroborated by matching-family
`l1audio/afe2.c:2278` (`AFE_TurnOnMicBias`, `*AFE_VAPDN_CON |= 0x20`).
The write remains unexecuted and unsupported in this capture. The run
`runs/native-headset-stable-level-v3-20261104` retained both actual ACKs and
both qualifications in its single event. Its normal pre-store archive SHA256
is `9a067bd23762469d4fd957d6ce413b69130e7e36b3b81ab1afee6e47d8cacd9f`;
normal restoration preserved the complete109293-node graph exactly. SIM139,
keypad state and source hashes remained unchanged. No new ADC or voice-engine
input was supplied. Microphone-bias request retention, ADC classification and
headset UI acceptance remain separate open work.
