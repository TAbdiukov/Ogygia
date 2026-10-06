# No-SIM emergency-call sound configuration

Supported external image SHA256:
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.

## Confirmed native path

Fresh reset with no SIM, then either Right → SOS → OK or physical112 → 📞,
reaches the same sound-service event **0x1921** and routine **0x03C05188**
with mode0. The previous missing1704 trap precedes DSP transmission; it
is not an emergency-call string or keypad problem.

Original Thumb instructions consume:

| Resource | Native consumer | Recovered format/use |
| --- | --- | --- |
|1704|03C051D4|LDRB element0, selected through03C465BE; packed into bits10..14 of0307EBF8|
|1705|03C051F4|LDRB element0, selected through03C465C8; packed into bits3..7|
|1703|03C0520A|LDRH mask, bit0 packed into0307EBF8 bit0|
|1702|03C05224|Existing word mask, now also admitted for the exact mode0 event|
|1700|03C05250/03C0525A|Existing eleven-byte row0, read by unchanged native code|

The decompiler's constant mode49 and removed branches in this routine are
artifacts. The external binary supplies the instructions, literal/index tables,
access widths and bitfield arithmetic used by the implementation and tests.

These factory values are absent from the supplied dump's erased directory
tail. Their zero values are **PROVISIONAL compatibility calibration**, not
recovered physical speech tuning. Authorization requires the original getter
continuation, Thumb SVC, mode0, sound-base registers and event1921 stack
ownership. Only element0 is admitted. Resource1704 has two storage bytes;
the second is inaccessible alignment padding, preserving native1707 halfword
alignment. Other speech modes/table elements still trap.

## Offline DSP boundary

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

New calibration storage relocates synthetic factory pointers. Create new OT
save states after reset (`native-voice-mode0-v2` layout); old CPU/RAM archives
are rejected instead of restoring stale pointers. Native persisted NOR remains
compatible and is not rewritten by this change. LG is unaffected.

Reproduce with:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot715_emergency.py C:\firmware\ot715.dat --output artifacts/devices/alcatel-ot715/emergency/new-run
```

The script cold-boots an isolated no-SIM state, restores that newly created
checkpoint for both physical routes, observes original calibration loads and
the native selector parser, continues the offline attempt, and cancels with C.
It checks protected code/resources independently of legitimate mutable NOR
settings. Captures, source hashes and results remain in the ignored output.

Focused tests execute the external native getter/load/packing instructions,
reject incorrect event ownership and padded table indices, check the original
selector parser's failure branch, and retain queued/active response deadlines
across complete save/load. See the commit's validation result for final scopes.

On 2026-10-07, `emergency-sound-20261007/native7` passed both physical routes,
all three calibration loads, original `03C1A0C8` consumption of `A8 02 07 01`,
C return to descriptor `1D 00 0F 00`, retained selector6 and protected-image
checks. The sound component selection passed175 tests; the strengthened
voice-state selection subsequently passed29, including partial reply reads
and malformed saved phases. The corrected supported-packet guard selection
passed153. These selections overlap and are not a complete suite result.
The shared/OT window selection passed210 tests. The full regression suite was
skipped at the user's request.
