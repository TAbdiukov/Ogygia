# Bounded opaque FIR-control RMW

**CONFIRMED runtime:** after31 ROM bridge words and two45-word native RAM
copies, the unlocked image reads uninitialized H16`5800021E` at`08185520`.
The current frame is`SP=40007974`, R2=`5800021E`, saved nested LR at`SP+12`
is`08185163`, and saved outer LR at`SP+36` is`080E95FD`. No physical initial
word or reset value has been established.

**STRONG INFERENCE from matching family source:** for MT6223/P,
[`DP_SP_CODEC_CTRL_base`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/l1audio_def.h#L761)
starts at slave word`105`, audio-interface control adds9, and
[`DP_AUDIO_PAR`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/l1audio_def.h#L932)
adds1, resolving byte address`5800021E`. Bits0/1 request input/output filtering.
[`AM_WriteFirCoeffs`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/am.c#L1627)
copies FIR parameters and then sets those bits, matching the native helper.
Original supplied C lines417510–417512 supports the same control sequence.

**CONFIRMED raw dataflow:** `08185520` loads the unknown word, `5522` sets
R1=3, `5524` ORs it into R0, and `5526` echoes the result to the same address.
`5528` loads the known AFE address`80400018`, `552A` replaces R0 with its
retained halfword, and `552C` sets R1=8, replacing N/Z. At`552E`, R0 contains
only the known AFE value, R1=8, R2=`80400018`, and NZCV=`20000000`.

An optional external regression executes all65,536 possible shared words for
three independently known AFE values0/8000/FFFF (196,608 native executions).
Only the shared echo changes, exactly as`input OR3`; post-clobber registers
and flags are identical for each AFE value. These AFE test values establish
dataflow independence, not silicon reset or accepted physical AFE behavior.
Raw span`08185520..0818552E` has SHA256
`d39bf508e1e18ea0b8a059a291ffcfecf5c16e480d33d26039463ade81d68b2f`.

**EMULATOR POLICY:** disabled by default, `OpaqueDSPAudioControl` permits one
opaque representative0 only for this exact RMW after active guarded SHERIF,
the completed audio request and all31+45+45 authenticated bridge stores. It
checks current ordinary RAM source hashes, native code/callers/admission flags,
the bounded nested and outer frames, source register and a separately known
AFE latch value. An unknown AFE value cannot authorize the policy.

The next-PC gate follows`5522,5524,5526,5528,552A,552C,552E`. IRQ/branch
divergence and unexpected writes stop. Independent Board/global callbacks
validate the single H16 value3 at`08185526`; only the observer invokes
`record_audio_par_update`. Both callbacks must complete before`5528`.
The gate verifies the known AFE source remains unchanged and checks the actual
post-load register and flag values before releasing execution.

SHERIF then retains representative3 with known mask`0003`; bits`FFFC` remain
unknown. Full reads stay diagnostic until a known MCU overwrite. The current
native parent later writes full`8000` at`081851C0`, legitimately replacing the
partial word. No earlier reset value, FIR result or audio/DSP acknowledgement
is invented. The subsequent AFE OR8/write at`0818552E/5530` has a separate
owner and remains outside this policy's contract.

API mirrors the debug-control guard and adds `known_afe_value()`, which must
return an already supported retained halfword. The global active-control gate
passes live`pc/r0/r1/r2/cpsr/sp`; initial read admission receives`pc/sp/r2`.
Ordinary later accesses delegate to the partial-aware SHERIF map. Snapshots
report the persistent known/unknown masks and separate known clobber value.

Validation:46 checks passed, including both callback orders, IRQ divergence,
unknown/changed AFE values, source/frame guards, final register/flag checks and
the196,608-execution proof. Full-machine acceptance is separate. Work remains
unstaged and uncommitted under the user's milestone hold.
