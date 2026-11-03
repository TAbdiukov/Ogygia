# Second WT playing stop: binary and source evidence

This is a read-only investigation of the second playing-stop request. It
neither approves nor supplies another virtual notification stream. The first
approved seven-event service remains spent and invalidated by later native
writes. Physical DSP execution, interrupt cadence and control responses remain
**UNKNOWN**.

## Fresh request from a genuine saved state

The complete external capture is
`runs/second-stop-from-state-20261103-160806`. It resumes a genuine native Star
state, executes two million ordinary admissions, then uses the internal
contact API for digit1/contact11. No desktop input, callback invocation, guest
patch or source change produces the request.

**CONFIRMED runtime:** the native instruction at `080E90CE` is reached at
198,617,031 admissions/device361,375,964, with `R0=1`, `R4=12748`, `R5=1C54C`,
`SP=27FE4`, `LR=081B5EA9`. Before its store, handle bytes are `03 00 01 64`.
The unchanged `STRB R0,[R4,#1]` commits stop flag1; the next boundary is
`080E90D0` at198,617,032/device361,375,965, with bytes `03 01 01 64`.
`pre-store.ppst` and `committed.ppst` are complete coherent archives, not
diagnostic-to-state conversions.

| Evidence file | SHA256 |
| --- | --- |
| `pre-store.json` | `1951e58f867255a64308a40785c8b795b51d5369724c0e53a5cb3df8ea5836e5` |
| `committed.json` | `10c716ee36b29102fdb1da946334e73771c34a78e6ae466c88bc1f5614a2b376` |
| `pre-store.ppst` | `7505a7eb5962f00341868a493ed0d413ba1b697145f8a4636442e1f03b9f274d` |
| `committed.ppst` | `eba6203df31b3063f971673a8ccdd4517aad804325eb84c41194b048929a2ad6` |
| Final `diagnostic.json` | `4237ae214f75794eadf4605950c914eb9c81ff1ab484e26e52082d7e5afbac02` |
| `observations.json` | `7626a527291a74ddd9edd95b4cf063a0c27d8a1f1f3565d23e13d70d869313c0` |
| `trace.jsonl` | `f2887138a82fdb8a230756211dc435177d9a81a9cb61ec40bc5d2bc1939befeb` |

Without new inputs, the real continuation reaches the same timeout as the
earlier [second-stop capture](second-playing-stop-timeout-evidence.md):
200,082,359 admissions, `PC=081D3EAC`, `LR=0821AE77`, arguments
`[0,082482D8,2019,1]`. The actual filename is
`..\lc_6223\l1audio\jsmf.c`. No subsequent native UI dispatch is established.
This experiment leaves contact11 held at the stop; it does not claim a
physical key or completed press/release UI transition.

## Playing object and request identity

The first and second requests reuse the same handle allocation and callbacks:

| Ordinary native state | First playing stop | Second playing stop |
| --- | --- | --- |
| Handle / player | `12748` / `1C54C` | Same |
| Handle data at `+8..+24` | `0,0,7FFFFFFF,1C54C,081B58D9,1C9EC,0813D2F9,0813D36D` | Same |
| Handle H16 state bit at `+28` | `1` | `1` |
| Param pointer, handle `+1C` | `1C9EC` | `1C9EC` |
| LE32 param `+0`, `+4`, `+8` | `0828AFE4,03A6,1` | `082929AC,0084,1` |
| WT tick / task registration | `080DCBB1` / `080DCD15` | Same |
| Notification registration | `19` at `FC90` | Same |
| Ring head/tail at `6B63C/6B63D` | `0/0` | `0/0` |
| State/ending/audio-ID/end-command at `6B578` | H16 `1,0,6,0` | Same |
| DSP / CPU ring buffers | `15C80` / `1A8F0` | Same |
| Four ring event counts at `6B630` | All zero | All zero |
| AM words at `45BAC` | `10,0,1,1,08184AF9,00020040` | `10,0,3,3,08184AF9,00020040` |

**CONFIRMED:** current playback identity comes from the active handle's param
pointer. The second asset is the132-byte `Wood_mid` resource at `082929AC`;
the first was the different934-byte startup asset at `0828AFE4`. The pending
MED request at `127D8` is not sufficient to identify current playback: even
the first stop already has the *next* Wood_mid request queued there.

All16 LE32 channel pointers at `player+234+4*i` are zero in the first stop
and in both fresh second-stop archives. The actual object has not run another
command producer after keytone startup. The old first-stop metadata still
contains seven spent notifications and its earlier native state2 observation;
those records are not a response to this new request.

## What the CPU actually does

**CONFIRMED raw:** `080E90CE` sets only stop flag1. `080E90D0` selects timeout
200 and `080E90DC` calls `0821AE48`. The wait at `0821AE54..AE82` checks handle
state2 and otherwise sleeps2 until its original assertion. It does not invoke
the command producer or end handler.

The WT tick at `080DCBB6` reads H16 `5800041C`. Control0 selects the ending
event path. Control2 selects ring consumption and task scheduling. For the
currently retained MCU-authored control1, `080DCBCC` branches to `080DCCA4`,
then `080DCCB0` compares8 and returns at `080DCC7E`. There is no control1
producer wake. Installed WT19 handlers alone therefore do not advance this
stop, and no missing CPU configuration output has been observed here.

The native command producer `0813D36C` begins with result state5. For playing
state3 and stop flag1, it scans the16 channel pointers. A live channel with
flag8 would produce a `0D00+channel` release command. The confirmed all-null
array instead reaches `0813D38C` directly: it emits local sentinel `FFFE`,
clears stop flag at `0813D390`, then stores state5 at `0813D4A8`.
Natural end is a different path: `0813D4A4` emits `FFFF` and `0813D4A6` selects
state6. These paths must not be conflated.

The task at `080DCD14` fills until unsigned tail-minus-head reaches4
(`080DCDB6..B8`), even when individual event counts are zero. It captures
the ending state/end command at `080DCE1C..28`. Later control2 ticks consume
one slot each. Only an empty ring with the recorded stop command causes
native H16 control3 at `080DCCA8`; it clears the native end-command field and
returns. Control3 is an MCU stop request, not evidence of DSP completion.

A later control0 tick schedules the ending task through `08196A90`.
The nonzero task path reaches `081CA38C`; the actual target calls
`08184ACC` with `R0=1`, waits for its native AM queue work, frees/unhooks the
stream and invokes handle `+20` at `081CA420`. The actual end handler
`0813D2F8` changes commanded-stop state5 to2 at `0813D328`. It is firmware
work, not a permitted host state-byte write.

## Supplied reference C and matching-family source

The original decompiled C corroborates this chain, but its addresses differ
from the unlocked image and some functions warn of incorrect const-memory
typing. Neither representation is compiled into the emulator.

| Target evidence | Correct original C reference |
| --- | --- |
| Playing stop and timeout | `sub_E90F0`, lines252196–252228; `sub_21AC28`, lines574028–574042 |
| Tick control branches | `sub_DC964`, lines239520 onward |
| Four-slot producer/end-command capture | `sub_DCAC8`, lines239640–239704 |
| Commanded-stop producer | `sub_13D8DC`, lines343521–343605 |
| State5→2 end handler | `sub_13D868`, lines343484–343517 |
| Start's idle check, MCU1 and wait for2 | `sub_1883F0`, lines420301–420312 |

The numerically nearby original C `sub_13D2C4` and `sub_13D3C4` are unrelated
packet handlers. They are not evidence for target callbacks `0813D2F8` and
`0813D36C`. The correct correspondence above follows behavior and literals.

Matching-family `l1audio/jsmf.c` supplies `smfWaitDsp` at2182–2191,
`JSmf_Stop` at2273–2287, `midiGetCmd` at1951–1983 and natural end at2002–2017,
and `midiDspEnd` at1928–1948. Its numeric READY/PLAYING/ABORT/ENDING values
are1/2/4/5, unlike this target's2/3/5/6. Its playing-stop limit80 also differs
from the target's200. Symbolic purpose is corroboration; raw target constants
and runtime behavior take precedence.

Matching-family `l1audio/dspsyn.c` defines four ring slots at253/299–300,
the task at396–467, ending at469–480, tick at495–574 and handler installation
at617–636. Its audio-off scheduling is not identical to the target task's
waited `R0=1` AM-off path, so target raw ordering remains authoritative.

## Narrow candidate boundary, not an approval

**STRONG INFERENCE:** under the already labelled *virtual test convention*,
this one second request has the same software prerequisites for a bounded
seven-notification experiment:

1. A control2 notification wakes the ordinary producer from ring0/0.
2. The native task emits its stop sentinel, enters5, fills four ring slots and
   records the sole stream's ending state.
3. Four further control2 notifications consume the four native slots.
4. Another control2 notification finds the empty ring and authors control3.
5. A control0 notification enters the ordinary ending task; native AM/frame
   cleanup and the end handler must perform the eventual state2 store.

That is six control2 notifications and one control0 notification. It is not a
universal event count or a timing claim. Changed channels, multiple streams,
nonempty ring, another callback or changed end-command progress must remain
diagnostic. New mailbox/status words, DSP notification timing and control2/0
would be deliberate new external test inputs, not MCU-authored readback.

A new intrinsically disabled owner should observe a fresh real stop store
before accepting any new input. A legitimate pre-store state permits that
observation to be made again through actual execution; old invalidation
metadata must not be recast as a fresh request timestamp. First-stop and
keytone histories, spent budgets and all unknown masks must remain intact.

**Predicted passive boundaries:** native second AM-off would use AM queue4/4
and emit another `80320004=0839` at `080D9844`, then clear only the low two
bits of opaque `5800037E` at `080D9856..5C`. Existing single-use owners cannot
be reset or silently reused. Further analog cleanup and the following new
keytone startup are separate evidence boundaries; accepting this stop alone
does not establish the next visible key transition.

No new notification, control reply, IRQ, assertion bypass or guest-state change
was supplied during this source investigation. Approval for the first stop's
seven events does not authorize a second stream.

## Native silent-mode shortcut lookahead

This source-only check does not establish a way around the second stop and
supplies no contact, setting write or firmware API call.

**CONFIRMED, disproved shortcut:** NoSIM entry writes byte `734D=1` at
`0801C626`. The dial-screen setup tests that byte at `0800DB1A..1E` and skips
the Hash long-press registration while it is nonzero. Only the other branch
at `0800DB2A..30` registers MMI key19/kind2 with callback `0802D429`.
The actual NoSIM handler slot at `71464` is zero. A long Hash press therefore
has no established silent-mode handler in this captured NoSIM context.
Matching-family `SimDetection.c` around3969 also makes that feature
conditional; its presence elsewhere in the family is not a target capability.

The alternative long5 registration at `0801C636..3C` selects `0802D611`.
Its actual handler at `0802D610..1C` writes byte `73450=1`, then calls
`0801E174`, whose screen argument is `5005`. This is the keypad-lock route,
not an observed tone-disable or profile change.

**CONFIRMED menu lead, not a solution:** the NoSIM left softkey callback
`0801C259` enters screen `36E4`, builds menu451 and displays its selectable
list. The target code at `0801C258..2F6` has no immediate audio-profile or
keypad-tone setting write. The correct original C counterpart is
`sub_1C14C`, lines49297–49313: it obtains the child count/strings for451,
registers the highlight dispatcher and displays the list. Matching-family
`SimDetection.c` `EntryScrSimOptionMenu`, around2856–3008, includes a Profiles
item conditionally among several options. Whether target menu451 contains
that item, and the actions required to select and change it, remain
**UNKNOWN** here. Opening this list through a first native key cycle would
not itself prove that a subsequent key avoids another audio stop.
