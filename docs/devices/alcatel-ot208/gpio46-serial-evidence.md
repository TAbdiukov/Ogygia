# Native GPIO46 sample during FM initialization

## Captured essential read

**CONFIRMED:** unlocked firmware reaches an unsupported halfword read of
`80120120` at `080E35FC`. The requested GPIO is decimal46 (`2E`), with saved
return `080DB9E9`. The capture contains 88,343,733 CPU admissions and 99,868,815
device ticks. The native SIM policy has completed its first additional
failure/shutdown/cleanup epoch and begun its second additional no-response
wait. The scheduler has switched to native MMI initialization while that SIM
wait is pending. There is still one native startup frame and zero firmware UI
key callbacks; this is not Home acceptance.

The diagnostic's legacy `task` label says `bootstrap`. It is not the current
RTOS task identity. SRAM `40006594` points to TCB `00029490`; its native magic
is `5441534B`, name `MMI`, stack `28490+1000`, and entry `08031D99`. The actual
SP is `2938C`. An earlier investigation label assigning this work to L1 is
**DISPROVED** by that native TCB and saved caller chain. The MMI chain follows
the native `09D2` power-on handler.

The external checkpoint is
`cold-unlocked-sim-bounded-retries-20261102/gpio46-read-checkpoint` under the
user's local OT208 runtime-capture directory. It contains no emulator-created
replacement firmware. Its immutable hashes are:

| File | SHA-256 |
| --- | --- |
| `diagnostic.json` | `aa1b56871cba33f64a5a4267cd1c615ec0a58ec43eec5a186226eb3a8e108bd7` |
| `low-ram.bin` | `941aa4a3ae713a1b3a9d63e748ec2a2500e4ca1ffe97b4746dc47e9610c3fa0c` |
| `sram.bin` | `b26ffbb7ade4f98a0f07bc720377420b64f82f7fa77d89851b3bfcb2e831d6bd` |
| `trace.jsonl` | `889576dffecda8bca9d7a97187daa3bbfb9d94e6c0d6a3ac7e020f3137dcff9c` |

The capture comes from a controlled continuation of the source-cold run after
correcting the disproved second-worker SIM ACK-mode assumption. It is not a
fresh-from-reset acceptance of the corrected source. No native instruction or
guest memory was patched to obtain this GPIO request.

An independent source-cold launch subsequently verifies that corrected branch
from reset and reaches the same GPIO request. Its external checkpoint is
`cold-unlocked-corrected-retries-gpio-20261102/clean-gpio46-checkpoint`.
It stops at 88,343,732 CPU admissions and 99,868,814 device ticks, with the same
MMI task, one native startup frame, 126,913 native NOR programs and zero UI key
callbacks. FM input is strict at this checkpoint; no FM policy is needed to
reach or establish the essential request. This independent acceptance
supersedes any need to rely on the earlier model-upgraded run for arrival here.

| Independent source-cold file | SHA-256 |
| --- | --- |
| `diagnostic.json` | `bb769812bd5d9fd4dd3155ecdee00845ace369e44ba50734eee8935ecd6f1462` |
| `low-ram.bin` | `941aa4a3ae713a1b3a9d63e748ec2a2500e4ca1ffe97b4746dc47e9610c3fa0c` |
| `sram.bin` | `0ef3f1e2b9f71b8c04aa26e839e3f9caa187342c8be59dfac36b3481a6bf1e9a` |
| `trace.jsonl` | `d9eb8c198dd2024a4ebedc3aa935cb41a4e777d438b53049953e8ee057a8d281` |

## Register reference and native consumer

The [MT6223-family data sheet, revision2.10](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=142),
section3.14, identifies GPIO+`0120` as DIN3. It maps GPIO32–47 onto bits0–15;
GPIO46 is bit14. DIN3 is read-only and its reset entries are `X`, not zero.
The direction register at GPIO+`0020` is R/W: input0/output1. The manual is a
supporting family register reference, not proof of the exact board or silicon.
The native GPIO routines and observed bus addresses independently agree with
this bank/bit calculation.

At the stop the retained DIR3 word is `2000`: GPIO45 is output and GPIO46 is
input. DOUT3 is `2000`. These are actual CPU-authored latches. They do not
establish the physical input level on GPIO46, a responding peer, pull strength
or bus timing. Existing configured input straps cover DIN1/DIN2 only. Extending
those zeros to DIN3 would invent a new essential input.

The original-image reference C `sub_E3568` supports bank selection and the
single-bit extraction; the corresponding executed unlocked routine begins at
`080E3560`. The exact native tail is:

| PC | Native operation | Meaning |
| --- | --- | --- |
| `080E35FC` | `LDRH R0,[R0]` | Read DIN3 with width2 |
| `080E35FE` | `SUBS R4,20` | GPIO46 becomes bank bit14 |
| `080E360A` | `LSRS R0,R4` | Move bit14 down |
| `080E360C` | `LSLS R0,31` | Discard all other original lanes |
| `080E360E` | `LSRS R0,31` | Return the selected bit as0/1 |

The caller `080DB9CC` changes GPIO46 to input, delays, raises GPIO45, calls the
reader, and at `080DB9EA` stores the returned bit to RAM `000B7AA9`. It then
lowers GPIO45 and restores GPIO46 to output. Reference C `sub_187A9C` describes
the same operation and byte store. No physical input value is recovered by
either representation.

## Actual address acknowledgment and failure path

**CONFIRMED native software role:** the saved caller chain contains
`081CDC73`, inside `081CDC5C`. Its literal `08258ECC` identifies the routine as
`fm_drv_ChipInit_QN8025: %d`; the image also contains
`NXP_fmrdo_drv_ilm.c` at `08258E74`. This establishes which firmware driver is
running. A physical QN8025, its presence and its register contents remain
**UNKNOWN**. The software two-wire clock/data interpretation is a
**STRONG INFERENCE** from the actual GPIO45/46 pulse sequence, address-byte
sender and sampled acknowledgment.

The captured first transaction is the native write call
`081A6518(00,81)`, through `08190888` with transmitted address byte`20`.
The latter executes START at `081AB3F8`, transmits the address at `08103BC0`,
and invokes the GPIO sample at `0819089A`. Its following raw instructions are
essential:

| PC | Operation |
| --- | --- |
| `081908A0` | Load byte`B7AA9` through literal base`B7AA8+1` |
| `081908A2` | Compare that byte with0 |
| `081908A4` | Branch to`081908C0` if nonzero |
| `081908C0` | Execute native STOP at`081AB458` |
| `081908C4..CE` | Return0 for the nonzero acknowledgment sample |

An address sample1 therefore follows a native failure/STOP path before sending
the requested register or data byte. Sample0 instead continues to register,
data and further acknowledgment operations; it is an essential success input,
not a harmless representative zero.

The hypothesis that `B7AA9` has no functional reader is **DISPROVED**. A textual
C search shows its direct assignment but misses the executed alias load above.
The matching original C fragment also reduces a related transfer to an
unconditional return. That decompiler view cannot override the actual raw
load/compare/branch and the runtime RAM address. This input cannot use the
store-free opaque-discard exception.

The native wrapper starts its counter at8 and predecrements before each
attempt, giving at most seven attempts for this one requested write. Seven
address failures lead to its own return0 at `081A6544`. A successful call is a
different path. Later FM initialization performs other writes and may perform
reads; neither those requests nor completion of FM initialization has been
accepted at this checkpoint.

## Approved virtual policy boundary

**User-approved explicit test policy:** an unresponsive FM interface supplies
only a high GPIO46 acknowledgment sample for verified native startup address
probes. This selects the firmware's existing negative-acknowledgment,
STOP and bounded retry/failure paths. It does not recover the actual pin
level, assert authentic peripheral absence, provide FM register bytes or
simulate successful tuner initialization.

The guard requires the exact native MMI caller/frame, the current request from
the finite startup table below and address`20`, actual direction/clock/data writes, and a
fresh complete address-transmission history. It may represent DIN3 as`4000`
only until the verified native mask discards its other fifteen unknown lanes.
Only bit14 would be an explicitly virtual known input; generic DIN3 reads and
other callers must remain diagnostic. The saved byte then records a labelled
virtual1 through native code, not a host RAM write.

The user separately approved this virtual startup-address non-acknowledgment
policy after reviewing the prepared guard. Physical pin levels and tuner
presence remain unknown. Native runtime acceptance remains separate from
approval and isolated checks.

## Prepared implementation and validation

The approved board policy is an unresponsive FM interface during startup:
only verified native FM address probes may receive a virtual non-acknowledgment
bit. It supplies no tuner data or successful peripheral operation. The current
implementation is finite: `VirtualFMNoAck` supports the twelve direct writes
in the native `080FBDA0` startup routine, each with at most seven address
attempts. Their actual register/data bytes are CPU requests, not fabricated
peripheral responses; an address NACK prevents sending those bytes to a peer.
The guard checks the ordered native caller as well as the command values.

| Command | Register / requested data | Saved native caller |
| --- | --- | --- |
| 1 | `00 / 81` | `080FBDAB` |
| 2 | `18 / 40` | `080FBDB9` |
| 3 | `2B / E5` | `080FBDC1` |
| 4 | `2F / 91` | `080FBDC9` |
| 5 | `40 / 01` | `080FBDD1` |
| 6 | `45 / 39` | `080FBDD9` |
| 7 | `46 / 05` | `080FBDE1` |
| 8 | `47 / D0` | `080FBDE9` |
| 9 | `48 / 2A` | `080FBDF1` |
| 10 | `4A / 08` | `080FBDF9` |
| 11 | `00 / 51` | `080FBE01` |
| 12 | `00 / 01` | `080FBE09` |

Read-modify-write helpers and later requests stay diagnostic until their
individual caller and waveform evidence is checked. There is no generic serial
or GPIO fallback. The native initialization routine ignores these failed write
returns and continues; that software behavior is not a physical success claim.

The intrinsic `fm_serial_policy` selector remains`strict`. The active unlocked
profile explicitly selects`virtual-no-ack`. Machine routing installs one
pending native scalar guard; all other DIN3 lanes remain unknown until the
unchanged extraction discards them. Accepted GPIO write counts are passive
metadata. Fresh launches count from construction; held-model observation uses
a labelled installation baseline without altering latches or claiming prior
history. Every later sample requires new actual address-transmission stores.

Historical first-command validation passed67 checks in6.46seconds across the FM component,
GPIO, profile and Machine integration. Three external-image tests execute the
actual mask/store, the complete seven-attempt address/failure/STOP loop and all
32,768 possible combinations of the other DIN3 bits. The full native loop
returns0 through its existing failure path, writes the sampled1 through seven
native STRB instructions, and leaves ROM and input straps unchanged. No callee
is stubbed. The guard's disabled read-only preflight also passes the actual
captured request without changing state.

The extended finite-write component subsequently passes43 checks in9.43seconds.
Its external-image check executes the actual `080FBDA0` routine through all
twelve direct writes and84 native address-NACK/STOP operations without callee
stubs or ROM patches. It observes the native failure returns and sampled-byte
stores. This is an isolated native-code check, not a whole-phone run through
the FM startup routine. The overlapping validation groups must not be added.

## First native command acceptance

After approval, a controlled policy installation leaves CPU registers, CPSR,
RAM, GPIO latches and configured input straps unchanged. The real first command
executes all seven native address probes, samples virtual1 through the native
GPIO mask, performs each native STOP and exhausts its own failure loop. No
guest store or return is substituted.

The next real stop is the second initialization command: register18/data40,
saved caller080FBDB9 rather than the first command's080FBDAB. It reaches the
same essential GPIO reader after89,554,366 CPU admissions/device101,079,448,
SP2938C. The cumulative guard has7 admitted/completed samples. The firmware
continues initialization after the first command fails; this is not completion
of the FM module or Home. The second SIM attempt is still waiting, the display
remains one startup logo and native UI key callbacks remain0.

The immutable `fm-second-command-checkpoint` under the external
`cold-unlocked-corrected-retries-gpio-20261102` run has diagnostic SHA256
`8566f6a9d1d81620bf2558f06d55c5d4c7ed465d4df2fc8a371dbb8aa962ba1a`,
low RAM`6302c000e727df16e62df2aac524961cd98a19497ec9ed408017a9c5fcf90bb0`,
SRAM`c3a96c1469784ce62fb64fd63a8eca8a18b1823d1d5e9df8d7071797732be775`,
trace`844876fd1bd6d56798e0091485f00633ec630a476beb66f34c084f74a7b31365`.
This is controlled continuation, not a clean-reset claim through the new FM
policy. Later request guards require their own binary/caller/waveform evidence
within the approved unresponsive-interface policy.

## Read-only preparation check

The prepared `VirtualFMNoAck` model is in
`src/ot208/virtual_fm_no_ack.py`. On 2026-11-02 its pure native-request preflight
passed against the immutable GPIO checkpoint above. The model remained
disabled; no `read_override` call or virtual scalar was issued. Its before and
after snapshots were identical, with zero admitted reads and zero completed
masks. All four checkpoint hashes remained unchanged.

The check validated the real MMI stack and code, native GPIO latches, and the
last33 actual GPIO writes encoding address`20` followed by input release and
clock high. Existing captures predate the new passive GPIO-write observer.
Their local proof therefore uses explicit observer baseline0 with origin
`observer-installation-baseline`; it does not reconstruct or claim a historical
write count. Subsequent accepted samples require genuinely advancing native
write epochs. This metadata baseline is separate from all captured guest
memory and register values. That preflight supplied no whole-phone acceptance;
the later controlled first-command acceptance is recorded separately above.
