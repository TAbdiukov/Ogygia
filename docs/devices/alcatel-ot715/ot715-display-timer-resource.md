# Display/caret timer resource130C

The reported physical `#` key failure stopped at the original factory getter
`03C215BC`, requesting erased tag13 field `130C`. This field configures a
display-event timer; it does not translate `#` or supply a key result. The
supported image has no recovered factory value for it.

Raw Thumb control flow establishes the producer and consumer:

| Original instruction/path | Behavior |
| --- | --- |
| `03C31E78` | Reads display state `03092B1C`. State one selects `03C31E98`; the other branches do not request130C. |
| `03C31E98` → `03C1FAD6` | Resets native timer handle `03084164` to `FFFF`. |
| `03C31E9C` → `03C1FA8C` | Calls the deferred display-event producer. The producer requests a20-byte packet from the pool at `03084168`. |
| `03C1FAA0`, `03C1FAA4`, `03C1FAA8` | Stores destination `FFFF`, source from `0308416C`, and event ID `1302` in the original packet header. The event ID and resource ID are distinct. |
| `03C1FAAA`–`03C1FAAE` | Derives resource `130C` as event1302+10 and calls the tag13 convenience getter `03C2186E`. That wrapper calls the original getter with its real handle at `03084322` and a stack output slot. |
| `03C1FAB2` | Loads exactly one unsigned byte through the returned pointer. |
| `03C1FAB4`–`03C1FAC0` | Passes that byte as delayR2, unit3 asR3, the native handle and packet asR0/R1, and zero as the stack argument to `03C38DE4`. |
| `03C38DE4` → `03C413C0` → relocated `AFBA` | Runs the original RTOS timer path. Relocated `AF30` converts unit3 with `floor(delay*13/6)+1`. No hardware time unit or ARM frequency follows from this conversion alone. |
| Callback table `03C47214` → `03C1FADE` | The original display callback releases its native task/message context, then calls `03C31E52` → `03C31E78`. This can produce the next event according to the current display state. The adjacent callback at `03C4721C` → `03C1FAFE` retains its original separate behavior. |

The aggressive C export omits the decisive LDRB and state-one branch. Its
`sub_321FA8C` and `sub_3231E78` are useful cross-references, but the table above
comes from the supplied image's original instructions, not compiled reference C.

The timer is selected by display work, so pressing `#` on an otherwise idle Home
screen need not request this field. Original selected-window removal/switch paths
set display state one at `03C366D2` and `03C3677E`. Display commit `03C36826`
reads the active view in the84-byte table at `03093078`; its mode byte at+`4A`
selects state one at `03C36A46`. Mode zero resets the timer, while mode three
and a selected child window take immediate state-two paths. At the end of this
commit, `03C36B44` checks for native handle `FFFF` through `03C1FAC6`, then
`03C36B4C` calls `03C31E78`. The other direct caller is `03C31E5C`, reached
through the original timer callback. These paths explain why reproducing the
reported failure requires the relevant display transition as well as key input.

Default OT factory compatibility supplies byte `32` (decimal50), with policy
`virtual-caret-half-second-v1`. Native unit3 conversion produces109 frames,
about503.08ms per cursor phase and1.006s per full on/off cycle under the
[GSM frame timebase](ot715-virtual-clock.md#gsm-timebase-and-arm-frequency-are-separate).
This is a labelled virtual cadence selected to correct the reported fast cursor;
the erased physical factory byte remains **UNKNOWN**. Strict mode still exposes
the missing factory data. The previous minimum positive byte `01` was a bring-up
placeholder, not a handset timing specification; its repeated cursor redraws
were also unnecessary host work. See the [native cursor investigation](ot715-cursor-timing.md).

The OT-only guard verifies the supported firmware hash, owned tag13 record,
original producer/getter/load/timer code and literals, callback table, and
relocated converter. Its producer observer validates the code before an altered
resource ID or getter branch could evade the typed-field check. Pointer exposure
requires the exact state-one caller, native register/stack chain and20-byte
event1302 packet. The later LDRB and timer argument checks observe unchanged
instructions. Arbitrary getters, altered pointers/packets, zero delays, other
units and overlapping producer calls are rejected; one-byte length metadata
alone does not authorize consumption.

An inaccessible byte in unknown field130B preserves the alignment of the later
native stream halfwords. Both getter and length requests for130B still trap.
The new fields consume record padding while shifting later tag13 field pointers
by two bytes; other synthetic record nodes retain their addresses. Save-state
compatibility has a separate factory-layout identity so preceding
archives cannot silently retain stale pointers. The guard's pending
producer/lookup state is serialized with the guest. Timer allocation, countdown,
interrupt masking and eventual task delivery remain original firmware behavior.
The separate `display_cursor_timing` archive identity rejects the preceding
minimum-delay cadence before guest restoration; Reset and create new complete
states. Persistent NOR remains usable.

Focused external-image checks execute the original state-one call, header
stores, wrapper/getter, LDRB, argument setup and unit3 conversion. Their sole
RTOS allocator fixture supplies the caller-owned packet before those instructions;
the check stops before native timer queue allocation because that isolated
fixture has no running scheduler. Changed data/code/context and malformed
stack/packet addresses are rejected without reading MMIO. These component
checks establish the resource ABI and native conversion, not full handset
refresh timing or a complete interactive `#` regression.

The October6 targeted final-source selection passed **906 tests,0 skipped,
0 failed** in356.39s, including130C data/code/context and archive-state
checks alongside the battery, factory/serial/analog/ADC, keypad/timer/IRQ and
audio cases. This is a selected regression suite, not the complete repository
suite. Both source inventories remained unchanged; evidence is ignored under
`artifacts/shared/battery-hash-publication-20261006/focused-suite.json` and
`focused-suite/result.json`.

The original display transitions above were subsequently exercised by fresh
native input rather than a standalone fixture. After reaching visible Home,
the checked route sends normal physical `#` contacts, then original
select/`#`/down/`#`/back/1/`#`/back contacts, followed by held `#` for one
modeled second and release for another. The dial-entry/return transition
reaches the state-one130C path; a Home-only `#` contact is insufficient evidence
for it. No display state, timer handle, packet, callback or key code is written
by this validation tool.

Ignored `battery-hash-20261006/native-final-published/report.json` records
success on final-source fingerprint
`2f3adb02f07894e095a2cedde496af5180a7115fb9cee8d359c55b3df21c33f2`:
108 original LDRB/timer requests, no outstanding owned lookup and no trap.
The tool requires additional requests during the held-key phase and checks
original UI press and release consumption. A save/load reconstructs its
display/battery owners and continues20 quanta. The original native Home LCD
also retains a full battery icon at the bounded samples through four modeled
seconds. This does not establish every possible display transition or the
handset's physical refresh period, and is not a performance measurement.

Reproduce with `scripts/validate_ot715_battery_key.py`, the supported external
image and a new isolated output directory; the exact command and battery
checks are in [native validation](ot715-virtual-battery.md#native-home-and-physical-key-validation).
Final-source native game/persistence reruns also pass with unchanged source,
firmware and configuration. Debug/Release builds and runtime self-tests pass;
both installed packages pass fresh OT SIM/no-SIM startup and LG display/key/
audio/AT checks. Package runs are bounded smokes; the native physical/held-key
route above establishes the130C behavior.
