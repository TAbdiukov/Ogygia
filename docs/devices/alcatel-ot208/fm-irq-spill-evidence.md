# Native FM extraction interrupted by the timer IRQ

## Runtime evidence and its limits

**CONFIRMED:** the unchanged unlocked image admits a native H16 DIN3 read at
`080E35FC` with769 earlier FM NACK samples fully extracted. The new clean
pre-read archive is external:

`runs/fm-sample770-pre-read-20261104-034800/pre-read.ppst`

Its SHA256 is
`2b9bda454722d61ec22416a1106a9d05615639fb0eec3ff6c357d90f29545e9a`.
It stops at CPU100327182/device111852264 with admitted/completed769/769 and
no current sample in progress. Its502 copied source inputs remain unchanged.
It continues the genuine mode2-clear archive, SHA256
`646feb89cd519cc56416e877cf7b03ee56e9c4e0fa1a85db214fbd41aa8d89a3`.
No guest patch, new contact, request reconstruction or additional policy
input was used to reach this boundary.

**CONFIRMED diagnostic:** after the existing FM policy supplies its approved
bit14 NACK, normal timer delivery enters IRQ at vector18. The old foreground
confinement correctly rejects that unprepared context. Actual entry is
CPU100327183/device111852265, R0=`4000`, CPSR=`80000092`,
SPSR=`80000033`, IRQ SP=`4000542C`, LR=`080E3602`. The interrupted next
instruction is `080E35FE`. Other DIN3 lanes remain unknown; IRQ entry cannot
turn the representative `4000` into a known whole word.

The subsequent external `isolated-irq-dataflow3` experiment explicitly detaches
the failed old confinement in a disposable object and traces unchanged native
IRQ/RTOS code. It supplies no additional value and changes no guest register,
RAM, device, timer or IRQ routing. Its9267-instruction trace returns to
`080E35FE` at CPU100336450/device111861532, with the original registers and
CPSR restored. **This exploratory trace is not accepted firmware execution or
a resumable IRQ archive.** Its host proof detachment and unchanged source
manifest are recorded beside its trace and memory accesses.

An initial short capture attempt did not reach sample770 and had a harness
error hashing a firmware package directory; `HARNESS-FAILURE.json` preserves
that failed attempt. It is not counted as a pass.

## Exact native dataflow

The actual copied ARM vector loads `40000D78` from RAM38. The prefix saves R1
while testing SPSR.I, restores R1, then preserves the interrupted registers.
The condition is determined by the known saved CPSR, independently of DIN3.
The real post-TST prefix flags are `40000092`.

| Native PC | Effect on opaque R0 |
| --- | --- |
| `40000D8C` | PUSH R0..R3; W32 R0 to`4000541C`. |
| `40000D94` | Replace R0 with known pointer`40005F9C`. |
| `400009C4` | LDM the saved registers; R32 from`4000541C` restores opaque R0. |
| `400009C8` | PUSH R0..R3 into the MMI context; W32 R0 to`00029304`. |
| `400009DC` | Replace R0 with current task pointer`29490`. |
| `400009E0` | Record real saved SP`292FC` in MMI TCB+`2C`. |
| `40000568` | LDM SP,{R0-PC}^ from`29304`; restore original R0 and Thumb CPSR. |
| `080E35FE` | Resume the original foreground bit extraction. |

The original R0 was zero-extended by a halfword load: its upper16 bits are
known zero, bit14 is the selected virtual NACK, and low16 mask`BFFF` remains
unknown. Only the low two bytes of each saved word are tainted: byte masks
`FF` and`BF`. Both copies remain in RAM after exception return and foreground
extraction; a restored or discarded register does not release their uncertainty.

The scheduler genuinely switches through other work, including SIM and L4,
before resuming MMI. This is not a direct IRQ return. No GPIO access occurs
inside the exploratory IRQ interval. Coincidental known writes of value4000
to other addresses are unrelated and must not be marked as copies of DIN3.

Required copied windows match external unlocked ROM exactly:

| Live SRAM | External ROM | Sizehex |
| --- | --- | --- |
| `40000D78` | `0827D308` | `40` |
| `400009A0` | `0827CF30` | `50` |
| `40000530` | `0827CAC0` | `3C` |

The supplied original C's context routines at lines598530–598619,
598698–598780 and598916–598989 support the SPSR/full-register exception-return
shape. Their assembly reconstruction warnings and different image offsets
make them supporting evidence; the unlocked raw code and runtime trace win.

## Existing SIM logger during the suspended interval

**CONFIRMED installed diagnostic:** while MMI's opaque R0 is parked, the native
SIM task reaches its next existing diagnostic at `081A9482`, frame`2460C`.
This is epoch60/command61, header`A0 A4 00 00 02`, after60 completed APDUs.
The previous diagnostic still had two unknown bytes at the pre770 boundary;
actual native overwrites clear those before this next command is admitted.

The child is the existing `OpaqueSIMT0Diagnostics`, with its own unchanged
source, frame, code,26 native stores, two diagnostic reads and five persistent
unknown halfwords. Its `081A9496` gate still skips the essential`081A94B0`
consumer through native R7=0. Only this one actual logger may nest in the
all-registers-known IRQ-work phase. Neither its registers nor its stores may
touch either FM spill. Completion restores the suspended FM owner, and its
separate source/completion receipt remains required in saved state.

## Guarded CPU-only model

`FMIRQSpillRestore` is intrinsically disabled. It supplies no read value,
interrupt, timing, completion, callback or guest-memory write. The first case
covers sample770/extraction phase0, the exact native IRQ prefix, original context copy,
and original LDM exception return. The existing FM policy retains ownership of
its selected bit and checks the resumed extraction at the same foreground PC.

### Persisted SIM startup at sample 2233

**Native observations.** After 84 local-card commands, the timer IRQ
interrupts sample 2233 at `080E360C`. The native shift at `080E360A` has
already reduced the unknown DIN3 lanes to bit 1 of R0 and carry in CPSR.
R0 is saved at `4000541C` and `29324`. The scheduler saves CPSR at
`29320`, and the IRQ service also saves its carried copy in R4 at
`40005C9C`. Native command 85 runs its existing SIM logger while MMI is
suspended. The CPU reloads CPSR through the original SPSR path, resumes at
`080E360C`, and completes both remaining shifts.

**Isolated differential.** With the task's ordinary execution inputs held
fixed, varying the two remaining unknown bits independently changes only
the four saved words and their associated native loads. The instruction
path and final registers/flags at `080E3610` agree in all four executions.

**Confinement.** The runtime keeps mask `02` in each saved R0 low byte and
mask `20` in each saved CPSR high byte. It observes the real service
spill and reload and the original SPSR restore sequence. The task trace
publishes only the known CPSR lanes. Functional reads and instruction fetch
still check each saved byte until an actual store overwrites it. The
existing FM owner owns the input throughout.

The installed regression uses `OT208_FM_IRQ_LATE_PRE_READ_STATE` and
`OT208_UNLOCKED_FIRMWARE`. Keep its `cold-verified.ppst` beside
`cold-verified/diagnostic.json`. It follows the native interrupt and SIM
logger to the FM gate, checks the diagnostic CPSR mask, and preserves all
opaque bytes through a save-state round trip.

Only the proven native source loads may read tainted words. Functional model
or DMA reads and instruction fetches always remain diagnostic. The two byte
maps survive the foreground gate and are released only by genuine native
known-source writes covering those bytes. A different live opaque owner cannot
reclassify a write as known. Normal device owners must still accept each
IRQ-side MMIO write with its original width; no IRQ is suppressed or delayed.

The exact current task, saved-SP marker, SPSR and complete64-byte saved
foreground register frame are checked before LDM return. Only the separately
identified SIM child may temporarily replace the suspended opaque owner.
Its original guards run throughout. Other collisions, another IRQ, missing
stores, duplicate loads/copies, changed frame/GPIO/code or stale source remain
diagnostic.

Active IRQ or child transitions are not save boundaries. A completed archive
must retain the actual earlier receipt769 and completed native FM receipt770,
all five transfer receipts, persistent byte masks and exact overwrite accounts.
The child receipt cannot be dropped even after later SIM commands run. Host
callbacks are rebound; neither missing IRQ history nor elapsed time is rebuilt.

## Validation scope

`tests/test_ot208_fm_irq_spill.py`:46 passed, zero skipped, with the external
unlocked image and genuine pre770 archive configured. Compile and whitespace
checks also pass.

The component regressions use the genuine external pre-read/frame and explicitly
labelled recorded-observation fixtures. The native arithmetic differential runs
all32768 assignments to the fifteen unknown DIN3 lanes through the original
IRQ spill, original task copy, original LDM^ and original foreground extraction.
The copies retain each input exactly, and every final architectural result
converges after native extraction. These arithmetic values are test fixtures,
not physical GPIO observations or additional virtual inputs.

Separate installed-Machine execution and complete archive regressions are the
runtime acceptance gate; prototype exploratory traces do not replace them.

## Installed execution and observer correction

**CONFIRMED:** the refreshed immutable V40 source executes the real IRQ, the
existing command61 SIM logger, original exception return and resumed FM bit
extraction. `runs/fm-irq-native-20261104-043400/fm770.ppst` is a normal complete
archive at CPU100336454/device111861536, PC080E3610. Its SHA-256 is
`55207559499e12d5368f4315c882bda7e32208e242a7763ef93e960bd055cc2b`.
Both saved words still have unknown low bytes, with masksFF/BF. No input,
contact, instruction patch, IRQ delay or source change was added.

**DISPROVED observer requirement:** native task-dispatch evidence needs every
saved general register. It consumes only the frame kind, saved CPSR and return
PC. Its former bulk frame read incorrectly attempted to consume opaque R0.
The observer now reads the header and tail separately, retaining complete
frame/RAM/stack bounds and live code checks. Unknown required header/PC fields
still stop diagnostically; no diagnostic-memory bypass supplies them.

The frozen combined source passes85 checks with zero skips in218.82s:46
component/native cases,10 installed IRQ/archive cases,22 task-observer cases
and7 preceding shutdown/archive cases. Complete state comparisons preserve CPU,
memory, both independent uncertainty owners, histories and rebound callbacks.
Active IRQ archives and missing/corrupt source, taint or nested receipts reject.
The five added task-observer cases distinguish ignored general registers from
the still-essential frame kind, flags and return PC.

Three further configured migration cases pass without skips: an exact V39
archive retains its completed analog low2 authority and1C bus word, while
dropping that earlier owner or authority field cannot be repaired by V40.

An unchanged continuation reaches896 completed FM masks and64 test-card
transactions, then stops at the original receive consumer081835CE because
its slot/caller context differs from the older guarded input. That is a new
diagnostic boundary; SIM-present Home is still open. The source-preserving run
is `test-sim-after-fm770-20261104-044200`. Its trap is not a resumable archive.
