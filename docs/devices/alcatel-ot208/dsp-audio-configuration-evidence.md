# Native audio parameter request

**CONFIRMED runtime:** after the completed DSP boot configuration, bounded
opaque-word discard and subsequent native timer/AUX setup, the unlocked image
writes halfword2 to`580002A4` at PC`080D9FC0`. This write is MCU-authored
configuration, not a DSP-produced value or an audio completion.

**CONFIRMED raw/C:** helper`080D9FA8..080D9FD6` is the unique raw counterpart
of original C`sub_185580`. Its actual native initialization caller is
`081850E4`, corresponding to original`sub_185610` (C lines417237–417317).
Original line417258 calls the helper with destination`580002A4`, header2 and
index0. The actual unlocked caller at`081850FC` makes that same request.

The raw helper writes the header at`080D9FC0`. Index0 selects byte17 from
external length table`082370C8`, then copies17 halfwords from`082370D4` to
`580002A6..580002C6`. Each parameter store executes at`080D9FCC`. The loop
advances its source pointer before the store, so live R3 must equal the next
source address. The only other reads are ordinary ROM, stack and native code;
there is no DSP status read, acknowledgement poll or output computation.

**EMULATOR POLICY:** `DSPAudioConfiguration` retains only this one ordered
18-halfword request, deriving every parameter from the verified external
unlocked image. It requires the completed12+18 native DSP bootstrap stores,
unchanged live helper/caller/table data, native length17/source pointer,
consistent bounded SRAM frame and saved LR`08185101`. Other callers, indices,
reordered/repeated requests, unobserved fields and access widths remain
diagnostic. Readback requires a prior MCU store; no reset data is invented.

The field's detailed algorithm and physical audio effect remain **UNKNOWN**.
Retaining the request does not execute a DSP, synthesize a speaker result,
change its header into a completion or acknowledge the request. The family
source's broad shared-DSP memory map supports the address domain; no exact
symbol for this field has been established from those headers.

The next native configuration writes after the helper are95 to`580003FC` and
`58000400` at`08185104/0818510A`, followed by additional ROM copies and RMWs.
Those remain outside this component's current contract. They do not receive
an implicit success path from accepting the first parameter request.

API: constructor receives the runtime image, ordinary`memory_read` callback
and`bootstrap_snapshot` from`DSPNativeConfiguration`. Writes pass live`pc`,
`sp`, `r2` and`r3`. The component owns only`580002A4..580002C6`; other addresses
delegate. Snapshots contain counts, hashes and policy metadata.

Validation:28 checks passed, including execution of the unchanged external
helper through the header and17 original parameter stores and its native
return, with no device reads. Full-machine acceptance beyond the first store
is a separate runtime check. Work remains uncommitted under the user's
milestone freeze.
