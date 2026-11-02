# First DSP debug-cache use with persistent uncertainty

**CONFIRMED runtime:** the legacy-clock cold unlocked run stops on the first
halfword read of `500000A4` at `080ED3F6`, at62,989,906 instruction admissions.
The capture is external at
`runs/cold-unlocked-frame-legacy-clock-20261102`. Current registers include
`R1=0`, `R4=5FAA`, `R6=B9F68`, `R7=500000A0`, `R12=080ED305`, and
`SP=40005B6C`. The old cache halfword `B9F6E`, next cache `B9F70`, and debug
bytes `5FAA/5FAB` are zero. No physical DSP value or measurement is recovered
from this boundary. The nominal-clock path is investigated independently.

## Native consumer and architectural clobber

**CONFIRMED raw:** helper `080ED304..080ED668` reads the DSP word into R5,
compares it with its cached value and conditionally updates that cache.
Original reference C lines256095–256101 supports this debug-cache use. With
the captured tracing-off guard, the optional logger `0819D9E8` is not called.
Its original C counterpart `sub_19E080`, lines442895–442918, builds a trace
record containing the old and new halfwords; this does not establish any
physical meaning for A4.

| Native PC | Operation and consequence |
| --- | --- |
| `080ED3F6` | Read unknown `500000A4` into R5 |
| `080ED3F8` | Read the genuinely known previous cache `B9F6E=0` into R0 |
| `080ED3FA/3FC` | Compare old cache to R5; equal path jumps to `080ED412` |
| `080ED3FE..410` | Unequal path reads debug flag0 into R1, skips logging, stores R5 to `B9F6E` |
| `080ED412` | Both paths merge; logical cache now equals unknown A4 |
| `080ED414` | Known retained APB configuration `8030000C` overwrites R5 |
| `080ED416` | Known next cache `B9F70=0` overwrites R0 |
| `080ED418` | Compare the two known values, overwriting NZCV |
| `080ED41A` | Register and flag convergence is verified before the next branch |

Entry R1=0 matters: the equality path preserves it, whereas the unequal
debug-off path writes zero to it. The bounded policy guards this entry value;
it does not assume that the function's return value is dead.

The earlier partial helper extent of340hex bytes omits required literal
`80300000` at `080ED644`. The full364hex-byte helper and literal pool have
SHA-256 `0a14e1b1c2122c3c3d264bcc80b62e2c2b0bb275520de6b37a1bff204a38a443`.
The copied caller `400017F0..40001830` must match external ROM
`0827DD80..0827DDC0` (SHA-256
`097c33feada5c57663ce0a88bb032a33e67fce5bdb47536ef732f1df37d95eaf`).
Its veneer `40004864..40004870` must match `08280DF4..08280E00`
(SHA-256 `63864d5fd7e165c69bb6924e2f41b41b91a33e297e766bd697a3a7c0caea38f8`),
whose actual target is `080ED305`. Saved returns at `SP+1C` and `SP+34`
must remain `4000182B` and `0819A267`.

## Exhaustive native proof and its limit

An independent native-code experiment varied A4 over all65,536 halfwords,
for each of four separately known APB inputs `0000/0040/0070/FFFF`:262,144
executions. At `080ED41A`, all general registers and NZCV converged for each
known APB input. The only possible ordinary write was the conditional
halfword store at `080ED410`; the final cache always equaled the varied A4
word. The external metadata report is
`research/a4-debug-cache-exhaustive.json`; it contains paths, identities and
guard values, not firmware bytes.

The representative-zero equality path executes8 instructions from the read
through the final clobber; every unequal debug-off path executes12. Therefore
timing equivalence is **NOT ESTABLISHED**. The policy reports that four
additional native instruction admissions would occur on the other path.
This proof establishes bounded architectural convergence with persistent
unknown RAM, not an authentic DSP word, complete DSP behavior or timing.

**UNKNOWN:** the A4 producer, physical field meaning, and indirect later cache
consumers. The supplied C has one named `B9F6E` consumer, but that does not
exclude aliases or wider copies. Known MCU stores to A2 do not establish A4;
historical patch staging data is not reused after the native command boundary.

## Disabled-by-default implementation boundary

`OpaqueDSPDebugCache` admits exactly the first halfword read at `080ED3F6`
for the verified external unlocked image. It requires the complete unchanged
live helper and literals, copied caller/veneer, current source registers and
the bounded frame above, entry R1=0, both initial cache words0, debug bytes0,
and an explicit authoritative callback for the known `8030000C` configuration.
It returns an opaque representative0 solely for this proved equality path.
Other read PCs delegate to the existing strict owner; repeated admissions
stop even after later cache overwrites.

The short instruction gate accepts only
`3F8 -> 3FA -> 3FC -> 412 -> 414 -> 416 -> 418 -> 41A`, with the native
address prefix `080ED`. At merge `080ED412`, it marks **both cache bytes
unknown even though the representative skipped the cache store**. A known
RAM0 is never manufactured. The final gate verifies the known APB/cache
loads, unchanged context registers, R1=0 and known CMP flags. An IRQ,
unexpected instruction, changed frame or any guest/device store during the
gate stops diagnostically.

The fixed persistent range is `[B9F6E,B9F70)`. After the merge, every later
guest RAM read, instruction fetch or functional model read overlapping any
unknown byte stops, including wider accesses beginning before the range.
There are no restore, logging, RMW or repeated-frame exceptions. A genuine
known CPU overwrite releases only the byte lanes it covers; a write to the
other byte cannot release uncertainty. Diagnostic inspection remains the
parent machine's explicit separate bypass. No DSP result, virtual fault,
measurement, ready flag or acknowledgement is supplied.

API:

```python
OpaqueDSPDebugCache(
    firmware_data,
    memory_read=diagnostic_memory_read,
    registers=lambda n: cpu.reg(n),
    known_apb_value=lambda: configuration.read_override(0x8030000C, 2),
    enabled=False,
)
```

The component exposes the common control methods `read_override`,
`write_override`, `observe_instruction`, and `observe_guest_write`.
Persistent hooks call `check_guest_read`, `check_code_fetch`,
`check_functional_read`, and `observe_persistent_write`. The properties
`sequence_pending`, fixed `unknown_range`, and per-byte `unknown_byte_mask`
support machine wiring. The mask starts0 and becomes3 at the merge. The
global store observer is required during the entire gate, including the
initial steps before the mask becomes nonzero.

Validation:68 checks pass with the external unlocked package configured,
including four actual native representative-path executions and the262,144
native differential executions described above (28.51seconds total). The
remaining cases cover first-use admission, source/caller/literal changes,
IRQ/order/frame divergence, known-register clobbers, unexpected stores,
all-width cache consumption and byte-granular known overwrites. Compilation
and scoped diff checks also pass. This component's checks do not claim a new
cold full-machine acceptance, rendered Home Screen or physical key event.
It remains subject to the user's milestone commit freeze.

## Second descriptor: first command-port debug sample

**CONFIRMED runtime:** the fresh nominal-clock active-profile run passed the
A4 first-use guard and next stopped on H16 `5000008A` at `080ED48A`, at
62,989,944 admissions. The external capture is
`runs/cold-unlocked-nominal-passive-20261102`. Current R0 is `50000080`,
R7 is `58000020`, R1 remains0 and both cache words `B9F76/B9F78` are zero.
This is a sample inside the same unchanged debug observer, not a native
command-completion polling caller.

**CONFIRMED raw:** `080ED48C` reads old cache `B9F76`; CMP/BEQ at `48E/490`
either jumps to `080ED4A6` or checks tracing0, skips the logger and stores
unknown R5 at `080ED4A4`. At merge `080ED4A6`, the known MCU-authored slave
argument `58000038` overwrites R5. `080ED4A8` reads known cache `B9F78=0`
into R0, and CMP `080ED4AA` discards the flags. The final gate is `080ED4AC`.
Original reference C lines256122–256127 supports the command/cache sample.

An independent all65,536-word native proof converges at that gate with
R0=R1=R5=0 and NZCV=`60000000`. Logical cache `B9F76` equals the unknown
word for every input. The representative-zero equality path executes7
instructions to the clobber; unequal debug-off paths execute11. The same
four-instruction timing caveat applies. The independent external report is
`research/debug-sampler-evidence/command8a-report.json`.

The existing component now uses two finite immutable read descriptors;
there is no generic external-call or address-range fallback. The constructor
option `known_slave_argument=None` preserves the original A4-only contract.
Providing a callback enables only the second descriptor, after A4's verified
discard in the same native frame. The callback must supply the actually
MCU-authored argument0; it does not supply a DSP reply, command acknowledgement
or historical staging word. Nonzero/unavailable arguments remain unsupported.

With that optional descriptor enabled, `unknown_range` is
`[B9F6E,B9F78)`. Per-byte mask bits0/1 protect A4's cache and bits8/9 protect
the command cache: mask3 becomes `0303` at `080ED4A6`. Intervening bytes are
not unknown and remain usable by native cache updates. Each descriptor admits
only its own first use, marks both logical cache bytes at its merge even with
no store, and retains its own source, order, frame, code and clobber proof.
The `sites` snapshot entries report each descriptor independently. Known
overwrites release only their covered lanes, across either cache.

The native instructions between the two samples are executed normally. The
extension does not skip the observer, return from it early, suppress its known
device reads, prefill its caches, or activate a physical DSP result. Fresh
machine wiring must install the widened persistent-hook range at construction;
no hot taint reseeding is accepted as cold-run evidence.

## Inventory of this one observer

The following is the complete fixed device/shared-read inventory of
`080ED304..080ED668`, including conditional sites. All listed accesses are
halfwords. The first loop uses ordinary RAM and optional trace callbacks.
The supplied C is supporting evidence; raw execution order controls this list.

| Read PC | Source | Cache/use | Current boundary |
| --- | --- | --- | --- |
| `080ED39A` | `80000308` | `B9F68`, optional trace | Existing canonical power-control owner; no opaque admission |
| `080ED3BC` | `80410000` | `B9F6A`, optional trace | Existing passive BFE owner; potential R5 clobber at3DA/flags3DE is not independently enabled |
| `080ED3DA` | `500000A2` | `B9F6C`, optional trace | Actual fresh native zero-mode request; no A4 value inferred |
| `080ED3F6` | `500000A4` | `B9F6E` | First-use A4 descriptor, final gate41A |
| `080ED414` | `8030000C` | `B9F70`, optional trace | Known actual MCU APB control; A4's explicit known clobber source |
| `080ED432` | `58000032` | `B9F72`, low-byte trace arguments | Existing known-MCU SHERIF; no opaque admission |
| `080ED45C` | `50000028` | `B9F74`, transformed trace argument | Existing MCU counter word; no opaque admission |
| `080ED48A` | `5000008A` | `B9F76` | Optional first-use command descriptor, final gate4AC |
| `080ED4A6` | `58000038` | `B9F78`, optional trace | Actual MCU argument0; explicit known clobber source for second descriptor |
| `080ED4CC` | `80410000` | Optional multi-field trace | Conditional on `BB544` bit13; raw read precedes the trace-flag test |
| `080ED4F0` | `80200154` | `B9F7A`, optional trace | Existing TDMA event-enable configuration owner; no opaque admission |
| `080ED5C8` | `58000172` | Bit1 for optional trace, no cache | Raw read is unconditional; separately proved discard candidate, not enabled by this component |
| `080ED5E6` | `80240004` | `B9F8C` and final compare path | Existing AFC owner; excluded from opaque descriptors |
| `080ED5E8` | `80240008` | `B9F8E` and final compare path | Existing AFC owner; excluded from opaque descriptors |
| `080ED5FA` | `80240000` | Boolean returned in R0 | Conditional on changed AFC cache pair; excluded from opaque descriptors |
| `080ED606` | `80240014` | Optional AFC trace argument | Same conditional path; excluded from opaque descriptors |

There are also three conditional indirect halfword reads at `080ED52A`,
`080ED530` and `080ED534`, from the pointer at `B9F80`. They execute only
when queue count byte `B9F7D` is nonzero. The function advances the pointer,
decrements the count, and may spill a payload halfword to `SP+08` even with
tracing disabled. This dynamic-buffer path is not a fixed debug descriptor;
unmodeled sources or unknown RAM consumption stay diagnostic.

Cache-only C appearances are insufficient by themselves for broader
admission. In particular, the `58000032` and `50000028` trace-preparation paths
can leave data-derived bits in R1 across later sites before a guaranteed
clobber at `080ED5CE`. An unknown `80200154` sample could leave R7 live until
`080ED5EA`. Such longer windows cross further reads and branches and are not
included in the short first-use contracts. Existing known-MCU owners remain
authoritative for those current reads.

The final AFC path can affect returned R0 and the comparison flags, while
updating its two caches. A claim that every source in this function is dead
would therefore be unsupported. Caller-side handling, physical register
semantics and any required persistent uncertainty would need their own proof.
Neither return-value guesses nor whole-function skipping are implemented.

## Routing after native runtime requests

**CONFIRMED raw and isolated native fragments:** the A4 read at `080ED3F6`
and command-word observation at `080ED48A` retain their finite debug-cache
tails with runtime requests pending. Neither site is an essential command-result consumer: its unknown
halfword is copied only into the corresponding unknown cache, and its live
registers and flags are discarded by the already verified known-MCU reads.
The physical words, command3 algorithm, acknowledgements and results remain
**UNKNOWN**. The command observation does not assert that the pending word is
still3 or supply its historical boot value.

The Board now offers only these exact address/PC pairs to the existing actual
`OpaqueDSPDebugCache` before runtime command-buffer retirement. The owner still
checks the exact halfword width, external code, copied caller/veneer, saved
frame, disabled logger, cache uncertainty, pass order and known clobber source,
then arms the ordinary native instruction gate. A disabled or absent owner
falls through to retirement. Wrong sites, unguarded consumers and all other
retired staging/status reads retain their diagnostic behavior. This changes
no generic read priority and supplies no command completion.

`tests/test_ot208_runtime_debug_routing.py` executes the unchanged two native
tails through the actual Machine hooks with four pending request captures.
Its isolated prior-MCU metadata/configuration doubles are explicitly labelled;
this is fragment execution, not a reset-to-runtime result. It verifies the
persistent `0303` unknown cache mask, genuine RAM-consumption traps, native
gate arming, rejection of malformed/unsupported reads and preserved repeated
pass guards. Repeated observers do not consume or complete any pending DSP
request. Twenty checks pass with the external unlocked package.

The separate scalar proof for `58000172` varied all65,536 words with no cache
or stores and one fixed8-instruction path. Under trace byte `5FA0=0`, CMP at
`080ED5D2` overwrites flags; literal load at `080ED5E4` overwrites R0. At gate
`080ED5E6`, R0=`80240000`, R1=0, R6=`5FA0` and NZCV=`80000000`. Its report is
`research/dsp-observer-58000172-discard-proof.json`. That proof prepares a
narrow candidate only; this cache component admits neither this third site nor
any physical measurement/error value.

Extension validation covers93 unique component cases with the external image
configured. The full92-case run passed in38.18seconds, including327,680
differential native executions across the two cache sites. The final added
delegation case and all other non-exhaustive cases were checked afterward.
Eight native component executions cover both A4-only behavior and complete
execution from A4 through the command descriptor, retaining the intervening
known reads and cache update. No full-machine acceptance is inferred from
these component checks; cold continuation is reported separately.

## Prepared repeated-use proof (before implementation)

A separate raw-code experiment varied both the old cache and new DSP sample.
It tested4,880 selected pairs:1,220 per known clobber/next-cache configuration
`A4:0000/0000`, `A4:0040/0000`, `A4:0040/0040`, and `8A:0000/0000`.
Each configuration used a14-value edge Cartesian set(196 pairs) and1,024
deterministic random pairs. This is bounded coverage, not execution of all
2^32 possible old/new pairs. Raw case analysis identifies the old value's
CMP/BEQ use; tracing0 skips the logger, and both paths leave the logical cache
equal to the new unknown sample.

With entry R1=0, all general registers and CPSR converge at the existing final
gate for each known pair. In the actual retained-APB case `0040/0040`, A4 ends
with R0=R5=0040, R1=0 and NZCV=60000000. The first-use pair `0040/0000` instead
ends R0=0, R5=0040 and NZCV=80000000. A future gate must capture the genuinely
known next-cache value; it cannot reuse the initial zero-cache/flag assumptions.
Eight explicit counterexample runs with entry R1=66 show equality retaining66
and inequality clearing it0. Entry R1=0 must remain a required guard.

The equal/unequal paths still admit8/12 instructions for A4 and7/11 for8A.
The four-instruction difference is not erased, and timing equivalence remains
unestablished. The metadata-only external report is
`research/debug-cache-reuse/reuse-report.json`, SHA256
`ae79b9463f515a2bc1becfd49a5049e97940ca43dd2871e51b00085e69f6907d`.

A possible future reuse would admit only the exact halfword old-cache load
(`080ED3F8/B9F6E` or `080ED48C/B9F76`) inside a verified pending native tail,
under unchanged code/caller/frame, tracing0, entry R1=0 and known clobber/next
values. It would retain persistent unknown mask0303 throughout, never infer
old/new equality as physical fact, and keep functional reads, code fetches and
every other consumer strict. At that checkpoint the experiment implemented no
such exception, admitted no repeated runtime visit, and enabled no DSP word
or acknowledgement.

## Explicit optional repeated visits

`configure_repeated_reads(enabled=False)` keeps the first-use default strict.
An explicit idle-only `enabled=True` permits a later visit only after the
previous issue, merge and discard completed. With both descriptors configured,
the next A4 visit also requires the previous command visit to have completed;
each command visit requires a new A4 discard at the same SP. Per-site issue,
merge, discard, repeated-visit and cached-load counts preserve the first proof.
The first `known_value` is retained separately from the latest known source,
next-cache value and final gate. Held-object initialization derives existing
first-use counts without repeating reads, erasing uncertainty or seeding RAM.
It validates and rebinds identical pre-reload descriptors; changed descriptors
or record names are rejected. This does not reconstruct missing native history.

The next cache must be genuinely known and equal to the preceding visit's
known MCU source: `B9F70` can therefore retain the actual APB configuration40,
while `B9F78` retains the actually authored slave argument0. The callback for
the current source is checked again at the final gate. A changed or partially
known cache remains unsupported; equality with a representative does not turn
unknown bytes into known data.

Only the pending old-cache H16 load at `080ED3F8/B9F6E` or
`080ED48C/B9F76` can consume the retained representative. Its preceding exact
instruction gate grants one data-hook permission, verified against the CPU's
current PC and SP. The next instruction requires that exact load to have
occurred. Other widths, shifted/duplicate reads, functional model reads,
instruction fetches and all other consumers remain diagnostic. Both cache
byte pairs remain unknown throughout; mask0303 is preserved without learning
old/new equality. Unexpected instructions, stores or interrupts still stop.

### Actual nonzero R1 and the longer A4 gate

**CONFIRMED runtime:** after the separately approved virtual frame-control
input, the clean run (live process9109) reaches A4 again at63,149,478
admissions. It has `R1=B9F68`, `SP=40005C54`,
`B9F70=0040` and persistent mask0303. Saved returns remain `4000182B` and
`0819A267`. This is a repeated observer visit, not proof of a second TDMA
frame. The shorter R1=0 proof does not apply to this captured state.

**CONFIRMED raw:** because the genuinely known APB and next cache are both40,
BEQ `080ED41A` takes the fixed path to `080ED430`. That instruction loads
R7=`58000020`; H16 load `080ED432` reads `58000032` into R1. Neither path
between the unknown-cache comparison and this load consumes R1. The unequal
debug-off path can leave R1=0 while equality preserves its entry value, but
this known load discards that difference before gate `080ED434`.

The constructor and idle configuration therefore accept an optional
`known_word32` callback. It must report the authoritative MCU-authored H16
`58000032`, not perform a speculative device read. Only its current exact
integer0 is admitted. A nonzero-R1 repeated A4 visit requires this callback,
equal known APB/next-cache values, and the longer fixed sequence:

```text
3F8 -> 3FA -> 3FC -> 412 -> 414 -> 416 -> 418 -> 41A -> 430 -> 432 -> 434
```

The address prefix is `080ED`. R1 is left untouched by the emulator. The gate
checks the representative path's entry R1 through432, the native R7 literal
change at432, and the actual known R1=0 load at434. It verifies the callback
again at434. Unequal APB/next-cache values with nonzero entry R1 remain
diagnostic. First-use admission and the command descriptor still require
entry R1=0. The longer window executes11 versus15 instructions for the equal
and unequal debug-off paths, retaining the four-instruction timing limitation.

```python
guard.configure_repeated_reads(
    enabled=True,
    known_word32=lambda: known_mcu_word_58000032,
)
```

Validation:55 reuse checks pass, including four actual native two-pass slices
covering known APB0/40 and repeated entry R1=0/B9F68. The combined original
and reuse suite passed146 checks, including the original327,680 differential
native executions. After two additional held-reload cases, all143 cases other
than those five already executed long differential cases pass again; the five
were explicitly deselected in that final run. Compilation also passes.

**CONFIRMED runtime:** the controlled continuation passes the longer A4 gate
and the repeated command descriptor, retaining mask0303. It next stops on the
separate `58000172` read at `080ED5C8`, at63,149,523 admissions. This proves
the repeated visits in that continuation, not a Home Screen, second TDMA
frame, physical DSP response or host-key event. The option remains default
off; the parent machine enables it only with its explicit virtual frame-input
policy. No files have been committed during the user-directed hold.

### Nonzero R1 in the repeated command observer

**CONFIRMED runtime:** after four native runtime command3 requests and a fresh
MCU-authored A2 read, the controlled continuation from the source-cold A4
checkpoint reaches command read `5000008A` at
`080ED48A` with R1=`00000011`. Admission is96,586,289 and device tick108,111,371;
SP=`40005C54`, LR=`4000182B`. The earlier A4 observer completed283 visits and
the command observer282, with persistent unknown mask0303. The cold A4
checkpoint diagnostic SHA256 is
`d707b540b2aa199030cda570d62a81facd6fd9bf3332a4fc15e2c9a80fd59bb8`;
the separate controlled command-context checkpoint SHA256 is
`3cdb238e8279f39f15728fe5582622a166559ce42e46716277b057f8f6a74116`.
The prior R1=0 command proof cannot admit this state at its old gate.

The supplied binary and original C were inspected before extending the model.
Raw unlocked `080ED48A` matches original `000ED306`; the later tail at
`080ED4C2` matches `000ED33E`. Original `sub_ED180`, lines256115/122/129/138,
supports the transformed R1 value and following sample order. Executed raw
instructions remain the controlling evidence.

**CONFIRMED raw:** let the new command word be x and old command cache y.
Equality preserves entry R1. On inequality, `080ED492` loads the known disabled
debug byte0 into R1, skips the logger and stores x at `B9F76`. Thus the old
gate `080ED4AC` leaves R1=`11` on equality and0 on inequality.
**DISPROVED:** the existing command gate already discarded arbitrary incoming
R1. The unknown R5 is overwritten by known slave argument0 at `080ED4A6`, R0
by known next cache `B9F78=0` at `080ED4A8`, and flags by their CMP at `4AA`;
those clobbers alone do not discard the differing R1.

The actual ordinary MCU flag word `BB544=0002` has bit13 clear. Native
`4C2/4C4/4C6/4C8` loads and tests that word, taking the fixed branch to `4EE`.
That instruction loads R0=`80200140`; `4F0` reads documented, actually disabled
TDMA EVTENA1 at `80200154` into R7. At `4F2`, native `LDRH R1,[R6,#12]`
loads the known ordinary cache `B9F7A=0`, finally discarding the R1 difference.
The following known CMP at `4F4` establishes NZCV60000000 at gate `4F6`.
No R1 value controls a branch, address, store or call between the old gate and
this clobber on the verified bit13-clear branch.

The new command-specific sequence is:

```text
48C -> 48E -> 490 -> 4A6 -> 4A8 -> 4AA -> 4AC -> 4C2 -> 4C4
    -> 4C6 -> 4C8 -> 4EE -> 4F0 -> 4F2 -> 4F4 -> 4F6
```

The prefix is `080ED`. It executes16 native instructions before the final
gate; the unequal debug-off route adds `492/494/496/4A4`, for20. The
four-instruction timing limitation is preserved. The final state has
R0=`80200140`, R1=0, R5=`BB544`, R7=0 and NZCV60000000, with all other entry
registers preserved. APB register `8030000C` is **not read in this command
window**; its earlier A4 observation is a separate proof.

The constructor and idle `configure_repeated_reads` now accept optional
`known_tdma_enable1`. The callback must expose the actual TDMA owner and return
exact integer0; None, a boolean or nonzero value cannot stand in for disabled
configuration. A nonzero-R1 repeated command visit also requires the existing
known slave0 and next-cache0 guards, known `BB544` bit13-clear branching, and
the next ordinary cache `B9F7A=0`. The captured flag value is retained, including
its actual shift flags, and all sources are rechecked at the final gate.
First-use nonzero R1 stays diagnostic. The R1=0 command path keeps its original
shorter gate and does not acquire another device dependency.

```python
guard.configure_repeated_reads(
    enabled=True,
    known_tdma_enable1=lambda: tdma.read(0x80200154, 2),
)
```

Every representative instruction is checked. R1 remains the actual entry value
until its native load, R5 changes only at the actual flag-word literal load,
R7 only at the known TDMA load, and R0/flags follow the verified branch and
loads. Changed sources, cache values, registers, flags, stores or branches
stop without releasing the uncertainty gate. The cache remains logically x
on both paths and its bytes stay unknown; mask0303 and first-use counters are
preserved. The representative0 is not a DSP result, status or acknowledgement,
and no command3 request is completed by this debug-only discard.

Additional external-image SHA256 evidence:

| Range | SHA256 |
| --- | --- |
| `080ED48A+6Eh` | `1433095d4f7d767a1425a26d041239f5cada2c908046cd6823b5e82978faaa62` |
| `080ED650+0Ch` | `c0b454d9be5f91df5f1ff07af224d8f8fb285ad5eff872e0ce95e49c5b3ef86c` |

Validation: all51 new checks pass, including393,216 unchanged native
executions: all65,536 command values, each with old cache equal to the value
and with old cache its bitwise complement, for incoming R1=`11`, `B9F68` and
`FFFFFFFF`. Full
register/CPSR convergence, the sole unequal-path cache store, unchanged ROM,
and16/20 instruction counts are checked. The48 fast cases cover additional
R1 values and known flag words, unknown/wrong TDMA/slave/cache sources,
mid-tail context changes, final-source changes and persistent unknown-cache
consumption rejection. The unrelated APB callback is explicitly never consulted
by this command extension. All143 existing nonexhaustive debug/reuse checks
also pass; their five previously executed long differential cases were
explicitly deselected in this validation. Compile and whitespace checks pass.
Machine integration and the continuing real-image result are recorded
separately by their owner.

Machine runtime-debug integration passes21 configured checks with no skips.
The new case loads R1=11 through unchanged native instructions from an
explicit known-MCU fixture, executes the real `80200154` halfword read and
finishes at4F6 with unknown mask0303 and all four requests still pending.
The Machine constructor supplies the deferred real TDMA-owner callback only
under the selected repeated-observer policy.

**CONFIRMED controlled runtime:** the current command observer completes its
283rd visit, including its first longer command-R1 gate. A4 has283 completed
visits; the command cache remains unknown. CPU/CPSR, clocks, RAM, prior issued
counts and unknown lanes were unchanged by installing the model extension.
Execution then continues157,270 native admissions to the separate essential
receive-data read, H16 `500000B0` at `081835CE`, CPU96,743,559/device108,268,641.
The approved FM interface reaches724 native address failures; NOR programs
remain127,176. The only frame is still the startup logo and UI key callbacks0.
The external `runtime-b0-consumer-checkpoint/diagnostic.json` SHA256 is
`438abe1af69cd3be43d47e621aaef6d7c551f94b26d6fba29063aeed45e5c9da`.
The new stop is a functional receiver result consumer, not permission to use
an old calibration test input or the debug representative as its result.
