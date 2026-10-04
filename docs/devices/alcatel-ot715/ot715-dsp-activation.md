# OT-715 bounded DSP activation batch

This page records the earlier thirteen-word activation route. The default
no-SIM route can wake audio first and later transmit the twelve-word factory
suffix without another wake. Both exact native orders are now supported;
see [no-SIM DSP startup](ot715-no-sim-dsp-startup.md) for its evidence and limits.

The initial full-reset activation-clock capture reached tick7427 and 409 native
context installations after consuming the guarded invalid factory block1401
and activation clock client8. It stopped at original mailbox header store
`00006022`, with this thirteen-halfword transfer staged by the native sender:

```text
013A 0B37 F008 0000 0000 0000 0000 0000 0000 0000 0000 0000 0115
```

This exact transfer and its native buffers are **CONFIRMED runtime evidence**.
The command meanings, physical timing and later DSP response requirements
remain **UNKNOWN**. The compatibility completion described below is
**PROVISIONAL**, for the deterministic offline OT-715 profile.

## Native producers and order

| Command | Native source | Producer and immediate behavior |
| --- | --- | --- |
| `013A` | `03097922`, one halfword | `00014122` seeds descriptor zero with the original template, then performs native hardware/timebase setup. |
| `0B37,F008,0000` plus eight zero words | `03098808..0309881D`, eleven halfwords | `03C3A524` executes its checksum-failure default path; `000163C2` queues its returned buffer. |
| `0115` | `0309776E`, one halfword | `000132AE` queues template index1E through `000131BC`, then calls native activation helper `03CC199C(6)`. |

The detailed invalid-data policy and original checksum/default producer are
in [factory block1401](ot715-dsp-factory-block.md). The output words come
from original guest stores; the adapter does not construct a DSP result.

Both `163C4` and `163C6` load literal `16440=0309813C`, after applying
Thumb's aligned PC rule. The factory producer therefore shares the native
queue used by013A and, with selector `03093E00=1`, by0115. The earlier
interpretation using the neighboring literal1643C was incorrect. Runtime
staging establishes the order above, without granting general permission to
concatenate other commands.

The013A template is initialized natively at `1442E..14434` by calling
`142EA(3A,1,F8)`, which stores `(1<<8)|3A` at `03097732 + 2*F8`.
Routine14122 directly reserves descriptor zero; it does not call131BC for
that index. The immediate caller at `CD28` requires state byte03093996=1
and flag03094F9E=1. After queuing, the producer calls
`16C72 -> 2F958 -> 03C0B422`: native IRQ gate acquire, halfword20 write to
`06000800`, `CF107E(40,0) -> CF1048(2)` timebase wait, and gate release.
The latter waits for the original low counter at0600D000 to pass the sampled
value plus2; it is not a DSP response wait. These instructions still execute.

The0115 continuation reads mapping byte `030E33A2+6`, whose value is8, and
passes that native clock-client index through `16CFA -> 2F9A8 -> C02482`.
The original reference-count and dirty-flag updates remain native. Neither
the bounded factory enqueue nor this immediate activation continuation
consumes a DSP RX packet. This does not establish absence of later
asynchronous response requirements.

## Header count and publish strobe

The recorded CPU is at `6022`, with R2=`0D11`: thirteen halfwords in the
header's high byte and sequence11 in its low byte. Live byte `03080904=0D`
agrees with the word count. The command count is a separate live byte:
`0307FC35=03`.

The unchanged copied instructions calculate the following publish value:

```text
000063B4 3f49  LDR R1,[PC,#FC]  ; literal0307FC35 at64B4
000063B6 0126  MOVS R6,#1
000063B8 0878  LDRB R0,[R1]     ; three commands
000063BA 3102  LSLS R1,R6,#8    ; 0100
000063BC 304a  LDR R2,[PC,#C0]  ; literal06004020 at6480
000063BE 0843  ORRS R0,R1       ; 0103
000063C0 203a  SUBS R2,#20      ; 06004000 control port
000063C2 1080  STRH R0,[R2]
```

Thus the required strobe is **0103**, distinct from both the thirteen-word
header and the0101/0102 strobes used by earlier single/two-command transfers.
At the initial checkpoint it was confirmed by the live command count and
original instructions. That stop at6022 preceded the strobe. The subsequent
fresh reset now confirms native0103 publication at tick7427 and the bounded
offline completion at7429.

## Provisional offline completion and limits

The compatibility policy accepts only the exact observed batch, from its
authorized original producers and source buffers, after the prior native
setup/sound sequence. Header publication and control strobe remain distinct
steps; the strobe must be0103. It reuses the mailbox's two-device-tick delay
and retires the transport as an accepted offline write. This delay is an
emulator policy, not a measured DSP latency.

Completion generates no fabricated RX packet, receiver strobe, reply IRQ,
guest callback or forced scheduler result. Existing native frame service,
callbacks, timers and subsequent control flow determine what happens next.
It does not execute DSP code, establish radio registration, validate real
calibration or imply that013A/0115 have their full hardware effects.

The immediate evidence does not contradict a silent transport completion.
It is insufficient to confirm that behavior on the physical DSP, or prove
that later firmware cannot require a response. A later causal boundary must
remain visible and be investigated separately. Altered command order, values,
counts, sources and unsupported neighboring commands must remain rejected.
LG W5200 does not use this OT-specific mailbox policy.

The fresh `ot715-dsp-activation-probe` reset confirms native production,
publication and delayed transport completion, including one complete
checksum-failure/default-word transaction. It also executes the guarded100E
optional-feature read at7428, with one native branch choosing the already-inactive
feature. Neither result establishes physical DSP activation, a recognizable
display or a booted phone.

At tick7448, after414 native context installations, the firmware reports
module20/errorB801 and requests recovery. Fourteen DSP transactions have
completed, including one activation batch; the mailbox is no longer active.
The captured outgoing queue at0309813C has two commands totaling242 words:
`0231,0018` and a null-pointer descriptor with length240. The later producer
trace shows that0018 is also invalid:137EE reads the missing2117 configuration
through null global03098630 and takes byte18 from the ARM vector atzero.
Original `130C6 -> 16A2E -> 5724` rejects the request against the127-word TX
window, and its native error wrapper adds the fatal bit before reportingB801.

The fresh `ot715-null-packet-probe` stops before16128 reads that vector through
null global030959D8, confirming the second producer. CallbackCC02E2 calls137EE
throughCC0342, then1610E throughCCA2D8. The missing globals normally receive
resources2117 and2009 in event2626's initializerCB8D9A. Their zero values are
the correct native BSS state, not an alias or scatter-copy defect. This is
**CONFIRMED** native production of malformed commands. A fabricated DSP reply
would not repair it. Both captures have zero GUI stores and LCD pixel writes.

The implemented transport and authorization pass the combined factory, sound,
mailbox and activation selection: **298 tests, no skips**. This includes the
wrong-strobe and preceding-setup checks, unknown packet/value rejection,
exact native source validation, one-use generation reservation, replay
rejection and legitimate RAM reuse before delayed completion. The independent
guard selection has116 passes and the device selection57; these overlap the
combined selection and are not additional tests to sum.

Eight additional native allocator cases in `test_ot715_dsp_reservation.py` pass
on the Python and native hook backends. Original5724 accepts exact remaining
capacity, rejects overflow without changing either counter, and returns10003801
for the observed242-word request. Its output slot then contains0600343C because
the error branch still calculates `06003804 + (0 - 242) * 4`; no MMIO access
occurs. This explains that stack value without treating it as a status port.

Both debug and release executables built from19aa3b6 pass runtime self-tests,
strict OT startup and original erased-resource-blocker checks, default OT
execution for1300 quanta, and LG400 display/input regression. Their clean staged
packages pass external-input/documentation audits. The packaged checks do not
run through tick7429; activation completion and the laterB801 recovery above
are source-run evidence. LG retains all15 milestones, two completed key
callbacks and the unchanged framebuffer hash recorded in `OT715_STATUS.md`.
