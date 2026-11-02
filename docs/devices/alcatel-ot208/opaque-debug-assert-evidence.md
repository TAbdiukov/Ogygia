# Bounded opaque debug-control RMW

**CONFIRMED runtime:** after the known-MCU SHERIF handoff and first31 native
bridge stores, the unlocked image reads uninitialized H16`580004F8` at
`08185148`. No full MCU store or documented reset value for this word has been
established. Its physical initial contents remain **UNKNOWN**.

**STRONG INFERENCE from matching family source:** MT6223/P selects
[`DP_DEBUG_ASSERT_CTRL = DPRAM2_base(27C)`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/l1audio_def.h#L1421).
The corresponding
[`am.c` initialization](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/am.c#L3301)
sets bit2 to relax a restriction on concurrent audio and software debugging.
This names the request and its intended effect; it supplies no initial word.
Original supplied C line417277 contains the same OR4, and no other exact
`580004F8` reference was found in that C representation.

**CONFIRMED raw dataflow:** the native instruction sequence is:

| PC | Operation |
| --- | --- |
| `08185148` | Load the unknown halfword into R0 |
| `0818514A` | Set R1 to4 |
| `0818514C` | OR R0 with R1, changing flags |
| `0818514E` | Echo R0 to the same SHERIF word |
| `08185150` | Replace R0 with native literal`45BAC` |
| `08185152` | Subtract4, replacing flags |
| `08185154` | Continue with known R0=`45BA8`, R1=4, R2=`580004F8`, NZCV=`20000000` |

The unknown bits do not reach another register, branch or device write along
this finite sequence. An optional regression executes all65,536 possible
halfwords through unchanged external instructions. Every result is exactly
`input OR4`; post-clobber registers/flags are identical. Raw span
`08185148..08185154` has SHA256
`fa1fb48a43a38291f8161dc40c5cebe7fb4902b0e79a881a4d0e3844134ae94f`.
This proves a bounded CPU dataflow fact, not a physical DSP reset value.

**EMULATOR POLICY:** disabled by default, `OpaqueDSPDebugControl` can supply
opaque representative0 once at this exact read. Admission requires the exact
external image, live helper/caller code, active guarded SHERIF, completed
18-word audio request and31-word bridge capture with matching external hashes,
source register R2, bounded SRAM frame and saved caller`080E95FD` at`SP+20`.
The next-PC gate follows the six PCs above through`08185154`; an IRQ, branch,
changed frame/code or unexpected write stops before uncertainty can escape.

The global write observer permits only H16 value4 at`0818514E`, once. It calls
SHERIF's `record_debug_assert_update(value=4,pc=0818514E)`. Board routing
independently validates the same store and suppresses generic full-word
learning; it does not record the update again. Both observations must occur
before`08185150`. Either callback order is accepted and tested.

The authoritative SHERIF word has representative4 and known mask`0004` after
that store. The remaining`FFFB` bits stay unknown. Ordinary full reads remain
diagnostic; a later known full MCU overwrite can replace the word. This policy
does not seed reset data, fabricate a fully known4, execute DSP/audio code or
acknowledge an algorithm request. Source-register and flag discard are verified
at the final gate before its temporary observer can be removed.

API: constructor receives ordinary memory, SHERIF/audio/bridge snapshot
callbacks, `record_partial` and `word_known_mask`. `read_override` receives
live`pc/sp/r2`; `observe_instruction` receives`r0/r1/r2/cpsr/sp`. Board calls
`write_override`; the temporary global hook calls`observe_guest_write`.
`sequence_pending` controls that hook's lifetime. After the bounded echo,
ordinary accesses delegate to the partial-aware SHERIF owner.

Validation:34 checks passed, including both callback orders, missing/duplicate
store observations, IRQ divergence, code/source/caller guards, final register
and flag checks, and the65,536-value external raw proof. Full-machine acceptance
is separate. No files are staged or committed under the user's milestone hold.
