# No-SIM emergency-call sound configuration

Supported external image SHA256:
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.

## VERIFIED OBSERVATION — Native call configuration

Fresh reset with no SIM, then either Right → SOS → OK or physical112 → 📞,
reaches the same sound-service event **0x1921** and routine **0x03C05188**
with mode0. The previous missing1704 trap precedes DSP transmission; it
is not an emergency-call string or keypad problem.

Original Thumb instructions consume:

| Resource | Native consumer | Mode0 use | Hands-free mode2 use |
| --- | --- | --- | --- |
|1704|03C051D4|LDRB element0 through03C465BE; packed into bits10..14 of0307EBF8|Original index2 sentinel skips this read|
|1705|03C051F4|LDRB element0 through03C465C8; packed into bits3..7|LDRB element1 through the same original table|
|1703|03C0520A|LDRH mask, bit0 packed into0307EBF8 bit0|Same native halfword read, bit2|
|1702|03C05224|Original word mask, bit0|Same native word read, bit2|
|1700|03C05250/03C0525A|Original eleven-byte row0|Original eleven-byte row2|

The decompiler's constant mode49 and removed branches in this routine are
artifacts. The external binary supplies the instructions, literal/index tables,
access widths and bitfield arithmetic used by the implementation and tests.

## UNRESOLVED — Physical calibration; explicit virtual-board policy

These factory values are absent from the supplied dump's erased directory
tail. Their zero values are **PROVISIONAL compatibility calibration**, not
recovered physical speech tuning. Authorization requires the original getter
continuation, Thumb SVC, task19A0, mode0 or the observed mode2, matching cached
mode, sound-base registers, and exact event1921/service9983 stack ownership.
The original event-to-handler dispatch metadata and table pointer must also
match the external image. Mode1 and other speech modes remain unsupported.

Mode0 admits1704[0]/1705[0]; mode2 admits only1705[1] and rejects a borrowed
1704 getter or load. Resource1704 now has one declared byte and1705 has two.
The new1705 byte reuses the former inaccessible1704 alignment padding:
1705's pointer moves back one byte, while1704,1706,1707 and all later pointers,
the total storage size and native halfword alignment remain unchanged. The
unchanged firmware selects, reads and packs these values; the host supplies no
voice-success response or replacement native branch.

## VERIFIED OBSERVATION — Hands-free activation and return

Fresh no-SIM boot, physical Right → OK → OK → OK reaches the original side
menu's highlighted activate-hands-free row and changes the native cached mode
from0 to2. The original1921 routine skips1704, reads1705 element1, consumes
mask bit2 and row2, then closes the side menu normally. Two further physical
OK contacts open the deactivate-hands-free row and return the cached mode to0.

On2026-10-07, the independent fresh activation and toggle runs passed with
mode sequence0 →2 →0 and cumulative calibration reads3 →5 →8. The toggle run
ended at tick12098 with selector6 retained and the DSP voice channel offline.
Captures and exact native contexts are in the ignored
`hands-free-20261007/fresh-activation-mode2` and
`hands-free-20261007/fresh-handsfree-toggle-on-off` evidence directories.
The reproduction harness sent original physical press/release contacts and
did not change firmware, guest state or production source during either run.

The observed mode2 path has0307EB9B=8. Its original03C053CC..03C053D0 timer
branch skips03C052F0, so these Hands-free contacts do not request another
selector7 transaction. No DSP guard expansion was needed. Physical voice
output and an established radio call remain unverified.

## VERIFIED OBSERVATION — Original selector parser; offline DSP policy

Native timer1922 proceeds and the queued resource request sends
`027C FF07`, with callback03C1E0FB, pending selector7 and the original queue
sources. This differs from startup's supported selector6.

The bounded offline DSP returns **unavailable**, `02A8 0107`, after its existing
transaction deadline. Original03C1A0C8 compares the low-byte selector and
high-byte result; a nonzero result takes its native failure callback. This
result is explicitly **HLE policy**, not an observed physical DSP error code.
It does not activate a voice channel, alter completed selector6, fabricate a
successful cellular connection or generate speech PCM.

Authorization remains attached to the request through delayed completion,
native receive copying and acknowledgement. Complete states retain this
ownership and deadline. Unknown selectors, request contexts and source changes
remain errors; general modem/GSM call emulation remains outside scope.

## State compatibility and validation

Create new OT save states after reset with the
`native-voice-mode0-handsfree2-v3` layout identity. Complete archives from the
prior `native-voice-mode0-v2` layout are rejected before guest installation:
the1705 pointer and declared field extents have changed even though later
pointers retain their offsets. A focused real-archive test checks that this
rejection leaves the live CPU, RAM and NOR unchanged. Native persisted NOR
remains compatible and is not rewritten by this change. LG is unaffected.

Reproduce with:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot715_emergency.py C:\firmware\ot715.dat --output artifacts/devices/alcatel-ot715/emergency/new-run
```

The script cold-boots an isolated no-SIM state, restores that newly created
checkpoint for the two call routes and the six-contact Hands-free activation/
deactivation route, observes original calibration loads and the native selector
parser, continues the offline attempt, and cancels with C. Hands-free contacts
also settle for250 ticks and must produce the exact mode2 read sequence.
It checks protected code/resources independently of legitimate mutable NOR
settings. Captures, source hashes and results remain in the ignored output.

Focused tests execute the external native getter/load/packing instructions,
reject incorrect event/task ownership, changed dispatch, borrowed pointers and
unobserved table indices, check the original
selector parser's failure branch, and retain queued/active response deadlines
across complete save/load. See the commit's validation result for final scopes.

On 2026-10-07, `emergency-sound-20261007/native7` passed both physical routes,
all three calibration loads, original `03C1A0C8` consumption of `A8 02 07 01`,
C return to descriptor `1D 00 0F 00`, retained selector6 and protected-image
checks. The sound component selection passed175 tests; the strengthened
voice-state selection subsequently passed29, including partial reply reads
and malformed saved phases. The corrected supported-packet guard selection
passed153. These selections overlap and are not a complete suite result.
The shared/OT window selection passed210 tests. For that earlier validation,
the full regression suite was skipped at the user's request.

The subsequent Hands-free fix passed153 external-firmware resource tests with
zero skips, including original mode2 byte/mask/row consumption, invalid caller
and table-element rejection, and the prior-layout archive rejection. The
voice-only selection passed36 and overlaps that group. Independent unchanged
voice-selector lifecycle checks passed29 with zero skips. These focused
results accompany the fresh native activation/deactivation captures above;
they are not a complete regression-suite result.
