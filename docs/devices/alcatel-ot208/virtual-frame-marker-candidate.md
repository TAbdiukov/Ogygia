# Explicit virtual frame-marker input

The user approved this explicit compatibility input on2026-11-02. Component
and default profiles remain strict; the active unlocked profile selects
`frame_control_policy=virtual-input`, requiring the separately approved
`calibration_policy=virtual-failure`. Set`frame_control_policy=strict` to retain
the original marker1-to-assert behavior.

This policy supplies the value
1234hex once at one essential native consumer. The value is a deliberate virtual
test input, not a recovered DSP completion, physical response or implemented
algorithm. The existing MCU-authored shared-memory word remains fully known1.
The reset-to-runtime run`cold-unlocked-frame-input-20261102` confirms the exact
input and native benign return, preserving recorded MCU1 and unknown CALRCOUT
bitsE000. Its next stop is a repeated diagnostic-cache read at63,149,478
admissions. No Home or native UI key callback has been reached.

## Native evidence

**CONFIRMED runtime and isolated native execution:** the frame helper's native
halfword store at `400032B0` writes1 to `50000232`. Authoritative known-MCU
SHERIF retains that exact value. Later consumer `08197418` executes a signed
halfword read at **`0819741E`**, with R0=`50000220` and R3=12hex.
`08197420` is the later stack allocation; `08197422` loads a literal.

With trace disabled and override word `B9E36` equal0, actual marker1 reaches
the native assertion at `081D3EAC`, LR=`0819748F`, source
`l1\l1d\m12160.c`, line3912. The consumer's only MMIO input is the frame marker;
this is an independent frame-handshake dependency, not proof that a calibration
fault causes the assertion. Isolated comparison tests show that0 and1234hex
return through the native benign path. Setting the override bit also bypasses
the assertion, but this candidate does not change that bit or propose0.

The exact external composed unlocked image has SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The entire consumer and its literals, `08197418+98`hex bytes, have SHA256
`30822799d72fb9bf75974893e66ea886c2423d0a5074e54fb266db42e7041cf5`.
The longer98hex span includes the final assertion literals at `081974A8/AC`.
No real DSP producer that writes0 or1234hex has been established. Its timing,
algorithm and physical frame-handshake semantics remain **UNKNOWN**.

## Proposed input and guards

`VirtualFrameMarkerInput` accepts `enabled=False` by default. When explicitly
selected, it returns1234hex only for the first exact H16
read at `0819741E`. Its read-only provenance callbacks must establish:

- The earlier bounded first-frame observer completed its actual native1 store,
  both Board/global write observations and register/flags discard.
- Known-MCU SHERIF is active for the exact verified image and still holds
  marker1 with known maskFFFF. The candidate cannot replace that storage.
- All three separately approved virtual calibration-failure inputs were consumed
  in the corresponding callback frame; native state is12 and the known
  measurement-shadow test values match that exact separate sequence.
- The initial BFE backup and bounded failure restore completed while preserving
  unknown CALRCOUT RAM bitsE000, with no known overwrite or discarded uncertainty.
- Native trace and override words remain0; the exact consumer registers,
  unchanged code/literals, copied frame producer, copied frame caller and copied
  callback dispatcher still match the external image.

The observed read frame is SP=`40005C44`, before the consumer's60hex-byte stack
allocation. Its saved callback return at SP+4 is `400018D1`; the outer return
at SP+2C is `400017B3`. The separate virtual-failure frame must be40hex bytes
below this read frame. The consumer is reached through the native dispatcher's
BLX R1, so the entry callback target remains `08197419` in R1 until this read.

The copied producer at `400031F8` must match external `0827F788+F4`; the copied
frame caller at `400017A4` must match `0827DD34+C4`; the copied dispatcher at
`40001868` must match `0827DDF8+B4`. All provenance reads stay inside bounded
ordinary memory. No MMIO value is read through a diagnostic byte API.

After the single input, another read at this exact consumer is diagnostic.
Other read sites delegate to the unchanged strict owner, which still knows1.
The candidate performs no guest write, shared-memory mutation, override-bit
change, interrupt, scheduling action or algorithm output. It substitutes an
accepted virtual input at the essential check; no physical acknowledgement
or recovered completion protocol is implemented.
It is an explicit virtual known input; it does not use opaque-register discard
logic or release unknown CALRCOUT memory.

## Validation and limits

The43 candidate checks cover disabled default, single use, exact access types,
producer/consumer/caller/frame changes, missing or mismatched native provenance,
wrong state, changed virtual-failure inputs, missing RO restore and preserved
unknown lanes. A real external native-function test takes the benign1234hex
branch and returns with normal stack cleanup; authoritative SHERIF remains1
with maskFFFF and override word stays0.

The five separate strict native handshake checks retain the known1-to-assert
regression and execute actual MCU store1 through the known-MCU SHERIF owner.
These isolated tests do not establish full-machine continuation.

This option does not establish physical DSP completion or a periodic frame
handshake. It does not claim that one virtual input reaches Home, enables radio
operation or completes the GUI/key milestones. Further essential dependencies
remain diagnostic. Approval came separately from the user; the tests establish
the bounded behavior only. No commits are made under the user's visible-milestone hold.

## Optional reuse requires another observed native request

The component now prepares a separate `configure_repeated_requests(enabled=False)`
option. Its default preserves the one-input limit. No machine or profile is
changed by this preparation, and no repeated live input is claimed here.
This does not authorize a periodic response, timeout, DSP algorithm or IRQ.
The candidate supplies the same explicit virtual1234 input only at the existing
exact consumer, after its complete original provenance checks pass again.

Passive `observe_native_request(address, width, value, pc=..., sp=...)` must
be called **after** authoritative SHERIF accepts the actual CPU store, including
while the reuse option is still off. It accepts only H16 value1 at
`400032B0/50000232`. The copied producer, its ROM source/literals and frame
caller must still match the external image. Current source registers must be
R0=1, R1=1234, R4=BB468, R5=BB4B8 and R6=50000220, with the CPU's actual PC
equal to the store PC. Its bounded producer SP has saved returns
`SP+14=400017FB` and `SP+2C=0819A267`. The producer and essential-consumer
frames are checked independently; no fixed relation between their SPs is
invented.

**CONFIRMED raw:** native `400032AE` loads R0=1 and the next instruction
stores it through R6+12. For the retained nonmagic MCU1, the preceding literal
load and comparison leave R1=1234. This is a CPU-authored request observation,
not a DSP output or evidence that processing has completed.

The owner must report active image-matched SHERIF, full-known maskFFFF and
actual word1. Its latest accepted record must be this exact native write, and
its accepted-write counter must exceed the last observed counter and the last
input's counter barrier. This binds the callback to a distinct accepted bus
event. The retained value1 alone never arms a request. Duplicate callbacks,
old counters, wrong widths/source PCs, changed code/frame/registers and partial
or missing ownership are rejected. A rejected marker-store observation also
invalidates an older pending permission. Wiring must observe all accepted
marker stores; filtering only for the supported PC would conceal intervening
unsupported writes.

An enabled repeated input consumes one unconsumed observed request. A second
consumer read without another accepted native store stops. If a later request
supersedes an unconsumed request, only the latest can be consumed once; the
discarded pending request is counted without creating an input credit.
The owner counter is checked for regression before issuing the input. Other
ordinary accepted writes can occur between the request and consumer, so the
counter need not be consecutive.

Held-object configuration preserves the first consumer SP, first issuance,
request/consumption counts and all unknown RAM. If the older object has no
counter barrier, current owner metadata establishes only a barrier against
past writes; it never synthesizes or replays a request. Passive observation
must then see a future store before reuse. The snapshot distinguishes the
first and latest consumer frames, observed/consumed/superseded requests, and
the current eligible token. No firmware or payload bytes are recorded there.

```python
guard.configure_repeated_requests()  # Reuse stays off; passive observation can run.
# Immediately after the owner accepts an actual CPU marker store:
guard.observe_native_request(address, width, value, pc=cpu.reg(15), sp=cpu.reg(13))
# Only when intentionally selecting the prepared repeated-input behavior:
guard.configure_repeated_requests(enabled=True)
```

The observer and input perform no guest-memory write, SHERIF replacement,
timer advancement, interrupt or scheduling action. MCU1 remains fully known,
unknown CALRCOUT bitsE000 and other unknown RAM remain protected, and physical
DSP meaning remains UNKNOWN. All existing consumer-state guards remain strict;
this extension does not assume that a later visit has the same callback state.

The new reuse regression has51 checks. Its external-image case executes two
new real native MOVS/STRH pairs through the authoritative machine owner, then
the actual essential consumer. It demonstrates that passive capture works with
reuse disabled, explicit enabling supplies one input per new store, and no
extra owner writes or unknown-lane changes occur. Readiness and earlier cleanup
are explicit fixture setup; this does not claim a cold second-frame acceptance,
Home Screen or host-key event.

Combined validation with the original input, machine-routing and strict native
handshake regressions passes108 checks. The held-state cases include adopting
legacy first-use fields into a new instance without losing its initial proof
count or SP; neither upgrade path creates a request.

## Prepared explicit profile selection for verified requests

**CONFIRMED controlled runtime, 2026-11-03:** after the separately approved
nine-word receive-underflow pass, the continuation reaches the existing exact
frame-marker consumer again at`0819741E`, admission96,744,192 /
device108,269,274. Its original one-input guard stops before a second value.
The actual native consumer frame is again`40005C44`, calibration state is0C,
and the existing code/caller/cleanup guards match. Passive request serial283
has authoritative accepted-write count6312, later than the first input's
barrier71. A pure preflight on a deep copy, with the prepared reuse option
enabled, accepts the existing input1234. The live original still has exactly
one issued input; this is not acceptance of a repeated live response.

The source now exposes a separate selector:

```toml
# Approved explicit selection; the intrinsic reuse default remains strict.
frame_control_repeat_policy = "verified-requests"
```

Its intrinsic value is`strict`, retaining the initial one-input limit even
when`frame_control_policy="virtual-input"` is selected. The active unlocked
TOML now explicitly selects this separately approved reuse policy. `verified-requests`
requires the already explicit unlocked virtual-input policy and its validation
chain. Only that explicit selection makes the Machine constructor call
`configure_repeated_requests(enabled=True)` on the existing guarded component.
It records the separate policy in boot diagnostics.

Construction issues no input, creates no request token, consumes no request,
does not mutate SHERIF and does not establish a counter barrier. Subsequent
admission still requires the actual accepted native store, fresh counter,
unconsumed token and every original consumer-state/code/frame guard. No timer,
held word1 or repeated read can generate an input credit. Strict and absent
selection retain their diagnostic second-consumer boundary.

The option was prepared for review with the user's earlier approval covering
the initial input; preparation retained the one-input limit pending separate
selection/approval. Its scope is one explicit virtual accepted value per
verified native request, not a recovered physical DSP completion, a periodic
automatic response or command3 algorithm execution. The received-data policy
and unrelated unknown hardware remain separate.

`tests/test_ot208_frame_control_repeat_policy.py` covers defaults, active-file
preservation, invalid selector types/values, dependency validation, external
profile overrides, actual Machine selection and zero input/request side effects
at construction. Existing reuse and native integration regressions retain
their per-store guards, original assertion behavior and unknown RAM protection.

Configured validation with the external unlocked image passes135 checks:
27 new selector/constructor checks plus108 existing frame-input, verified-store
reuse, native Machine integration and strict handshake checks. There are no
skips. Whitespace validation passes. This validation enables no repeated input
in the continuing live run or active TOML.

## Approved verified-request reuse

The user separately approved one existing test value per independently verified
new native request. Intrinsic reuse defaults remain strict; the active unlocked
profile explicitly selects `verified-requests`. The guard does not replay
superseded requests or create credit from a timer or retained word.

**CONFIRMED controlled runtime:** the second input consumes actual request283
under every original consumer/state/code/frame guard. The accepted-write
barrier advances from71 to6313, and the consumed request is no longer eligible.
CPU/CPSR, clocks and RAM are unchanged by selecting the policy. Native execution
continues771 admissions to the fifth command3 request at080EE04E,
CPU96,744,963/device108,270,045. Its native queue has producer8/consumer5;
the original request owner stops at its four-record limit without inventing a
completion. This is additional MCU output capture work, independent of the
receive-input approval. No deferred receiver word is supplied.

The external `fresh-frame-reuse-next-request-checkpoint/diagnostic.json`
SHA256 is `2640426add914766b215fe0bf32fdb9549276ba293567c0d8b9090f7c4272b0f`.
The post-selection frame-input/selector/reuse/Machine suites pass130 checks
with no skips. The startup logo is still the only frame and native UI key
callbacks remain0. Home/key acceptance remains open.
