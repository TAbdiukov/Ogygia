# Cold first-keytone request and native wait

On2026-11-04 the persisted cold path reached the first Wood_mid idle check
after the [sealed FIR/MED programming sequence](cold-first-tone-programming.md).
The player allocation is12700 and its MED primitive is12820. The existing
first keytone policy now consumes that same sealed source rather than the
historical12748/127D8 allocation. This preserves its original finite idle0 and
post-Sleep2 reply2 budget; it adds no input, request reconstruction or status
readback authority.

The real first-stop receipt derives the player and its stop byte. The actual
first FIR admission seals the MED pointer, all36 primitive bytes, saved frame,
ILM and native code. All four programming actors and the captured838 request
must retain that same descriptor before keytone admission. The idle helper
keeps its actual SP27FA4 and original saved returns/asset words. Its saved
handle at+14 and primitive pointer at+94 independently join the sealed source;
the earlier FIR frame27F94 is not substituted for this idle frame.

Raw08187EFC preserves the incoming handle, while080E8F50 clears byte1 of the
returned native handle. The family dspsyn.c allocation path686–707 uses
get_ctrl_buffer; those addresses describe software allocation history.
The same family's576–662 flow corroborates the native0 precondition, actual
request1 and wait for2. The unlocked raw instructions remain authoritative:
081880E6 reads the idle word,08188108 stores1,08188112 tests2, and08188136
calls the native two-tick wait. No caller or timing guard is removed.

## Actual installed prefix

The input is the genuine pre-read archive
`persistent-cold-first-tone-op-vbi-20261104-120500/pre-idle.ppst`, SHA256
`0414c2437465065009ff52d6e3e9e2c2186ea33502011d87a81e3fe97ab94286`.
It resumes at081880E6, CPU85665353/device147315499, using an immutableV48
source copy with only this guarded keytone adaptation. Native execution then
records:

- one labelled idle0 at device147315500/kernel738;
- the actual MCU H16 store1 at08188108, write ordinal22896, following22895;
- the retained authored1 poll at08188112;
- the real Sleep2 call at08188136, CPU85665368/device147315514.

The complete normal archive is
`persistent-cold-first-keytone-request-20261104-123000/before-sleep-call.ppst`.
Its source comparison is unchanged. The authoritative MCU word remains1 with
maskFFFF; the virtual0 never overwrites3. The first stop's seven notifications
and42 reads remain spent and intact. Earlier receive histories and released
keypad state are unchanged. No contact, guest patch or reconstructed request
was supplied.

The22 new component/native-code cases and98 existing keytone/pendingFF cases
passed without skips. One additional installed case passed with the genuine
15-instruction prefix and normal full-graph save/load, including refusal to
reply before the real wait return. Constructed component bus metadata is explicitly unit
evidence, separate from the installed native capture above. Negative cases
reject changed or missing descriptors, source hashes, saved/live pointers,
primitive bytes, frame, old budgets and actual setup-write history.

## Current limit

A separate continuation stops before the next receive read at0818365E,
CPU85666802/device147468594. Its normal archive is
`persistent-cold-first-keytone-wait-next-20261104-124000/pre-next-boundary.ppst`,
SHA256`f3913ed55af8225a2e244bee132a64bee18f628d25f7d8a7ee64c667c096c606`.
The native Sleep2 return and reply2 are still absent. The receive count remains
3393 words, next logical1132, with1136 pending MCU commands. This later
receive context is a separate frontier. Cold Star, physical keyboard input,
physical DSP audio and engine completion remain unproved by this prefix.

The subsequent [active receive proof](receive-active-first-tone.md) executes
the actual receive/queued-power work without changing this input budget.
The unchanged native wait returns at kernel740 after its observed738 call;
the original reply2 is consumed once and the native Star handler18/kind1 is
entered. That later evidence is separate from the prefix limit above. Its
first new LCD transfer and physical keyboard acceptance remain open.
