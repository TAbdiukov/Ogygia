# OT-715 native final DSP transaction and power removal

The [28 October shared-setup regression repair](shutdown-regression-2026-10-28.md)
restores the current physical Home/no-SIM shutdown routes after newer file
prestart observers incorrectly claimed queued key and later wake setups.
The earlier terminal-protocol evidence below retains its original scope.
The [realtime frame-boundary repair](ot715-elapsed-frame-boundary.md#shutdown-with-an-unread-frame-cause)
covers the serial and free-counter waits that can otherwise stall this route.

## Power-off after a ringtone preview

With the original KK188451 image and a local test SIM, a headless replay from
the Sounds menu focused Circus, let its preview start, then held C to return to
Home. Original firmware stopped and released the preview and completed its
signed cleanup after accepting 59 DATA units. A second held C reached the
reported `key_cancel` trap at `03CD85E4`, board tick 23506.

At that boundary, the Thumb callback in task `1B20` had a new single-pass
Drum request for the shutdown sound. Its 100-byte reader matched the original
file, the 504-byte ring was empty, and the three native file and radio clock
flags and reference count were all zero. The original C cue had already
cancelled and released before START. The observer treated Drum as an ordinary
preview because the earlier Circus request had incremented the SEQ counters.
Ordinary setup expects the radio reference to remain held.

The shutdown setup now accepts a fully retired original preview with a
matching source, cursor and cleanup history. The subsequent native wake
still proves the cancelled C request, retired RF ownership, original Drum
staging and exact three-command START. Its saved phases use counts measured
from that START while preserving the cumulative SEQ history. Existing wake
archives with no prior preview keep their original representation.

The repaired replay reached native power-off at `03C0B294`, board tick 29655.
The emulator supplied only the existing compatibility audio and mailbox model.
The replay used keypad contacts and a copy of the starting state.

## VERIFIED OBSERVATION — the reported0129 belongs to shutdown

The external six-MiB image used here has SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Original Thumb instructions, rather than the simplified C representation,
define the transaction and its timeout.

A reset-derived no-SIM run held physical C continuously from phase9698 to
21108. It later reached the unmodeled one-word DSP packet `(0129)` at phase22624.
The source tree was unchanged during that capture. Original code stored
shutdown reason `0046` at phase22600, consumed kernel event1382 at phase22607,
and entered `03C38D60` at phase22617. This is separate from the earlier C cue,
which the original firmware had cancelled before START or DATA.

At `03C38D82..03C38D8E`, original code constructs0129 at `SP+12` and calls
`03C413D0` with a one-halfword count. In that capture, the stack source was
`0307090C`. The original copied queue routine at5754 put it in ring slot
`0307ED00`; the original mailbox publisher subsequently read that slot. The
stopped publisher had R5=1, R6=2, a source-zero native command snapshot, and
header0136, denoting one word and sequence54. The trap occurred before this
header write completed. The original one-command control calculation yields
0101; it was not yet an observed completed control write in this baseline.

Private evidence is kept under
`artifacts/devices/alcatel-ot715/c-button-drum-20261007/native/no-sim-continuous-C-shutdown-a620aad/`.
Its `0129-boundary-summary.json`, passive events and retained RAM record the
original source, reason, clock and stack. These generated inputs are not
repository assets.

## VERIFIED OBSERVATION — the consumer already has a counter fallback

Original `03C38D92..03C38DCA` reads counter `03085048` and computes a deadline
four native counter units later, including its original rollover arithmetic
at00297000. It queries the original receive API through `03C41660`.
A non-null packet whose first halfword has low byteA0 selects the receive exit;
otherwise the original unsigned counter comparison eventually selects the
timeout exit. It then loads the actual halfword reason at `030008D0` and calls
`03C25176`.

The decompiled C omits this real counter deadline and simplifies the reason.
It must not be used to infer an endless DSP wait, a fixed reason, or a required
syntheticA0 response. The four units are native counter units, not a recovered
physical millisecond duration. The native unsigned comparison at rollover is
preserved exactly rather than repaired by the host.

## STRONG DEDUCTION — repair final TX without manufacturing a response

`NativeShutdown` in `src/ot715/shutdown.py` admits only0129 with its original
kernel caller, stack source, one-halfword native queue copy and actual ring
publication. It retains a one-use reservation after the words enter the
mailbox, so legitimate later ring reuse cannot invalidate an already owned
transfer. The existing two-board-tick virtual TX delay retires that transfer.
It produces no receive packet, A0, status word, function result or guest
callback. The native receive query, counter, reason and cleanup continue to
execute.

Saved staged/active transfers retain exact typed source and packet ownership,
one-word header/sequence, one-command control and a bounded two-tick deadline.
Missing owners, replay, changed source/code and jointly enlarged delay/deadline
are rejected before a candidate is installed. Code expectations come freshly
from the external image; serialized expected-byte caches cannot authorize this
new path. Cold preboot snapshots do not require a copied kernel that has not
yet been loaded.

## VERIFIED OBSERVATION — the terminal command has a distinct native route

After its wait exits, original `03C251E6` calls `03C252CC`. That halfword
copier preserves `03000000..03007DB8` at `00005000..0000CDB8`, overwriting the
copied queue, receive and mailbox code. The final no-SIM boundary dump matched
this entire copy byte for byte. Requiring the old low-code bytes at the later
power store therefore rejected legitimate native cleanup. Producer, queue,
TX and wait guards still require that code while it is live. After the verified
wait exit, retained ownership and the immutable high-ROM cleanup/copier,
literal bounds and exact power instruction provide the final proof.

Original `03C0B274` first writes0010, delays, and polls power-status bit1 until
it clears. It then executes a halfword store of0001 at `03C0B292` and branches
to itself at `03C0B294`. The emulator accepts0001 only with the completed0129
owner, a proved native receive-or-counter exit, the unchanged reason and the
exact original caller/registers. It pauses at the successor after the store
commits. Reset creates a newly powered phone; running the same powered-off
machine again cannot resume the terminal branch.

The final no-SIM capture issued the original0010 at `03C0B27E` at phase17415,
then reached `03C0B292` at17416 while the auxiliary domain was already off.
Its redundant OFF still had the normal deadline17417. The native status poll
correctly saw bit1 clear. Requiring that unrelated deadline to expire added a
wait absent from the original firmware. The final command now permits only
that already-off, target-false,0010 transaction with a typed deadline within
the declared two-tick policy. Committed0001 cancels the redundant host-board
transition without advancing guest time, counting a completion or creating RX.
Running/ON targets, changed control values and unfamiliar delays remain rejected.

This is distinct from command0002 idle/wake and from the shared `03C25118`
loop, which also has fatal callers. An arbitrary loop or exhausted budget is
not reported as successful power removal.

## VERIFIED OBSERVATION — focused external-image component validation

`tests/test_ot715_shutdown.py`: **55 passed, zero skipped**. The fixture
executes the original5754 queue bounds/copy/counters/zero return, original
counter-wait instructions and the actual `03C0B292` STRH before observing its
committed successor. Its isolated critical-section and empty-receive/counter
inputs are declared test scaffolding, not whole-phone or physical timing
evidence. Tests cover source reuse after reservation, noA0/RX, strict unknown
owners, early wait exit, native rollover, replay and malformed saved ownership
or timing. They also verify the terminal command remains strict without an
owned shutdown transaction.

Two checks use the real complete state-archive and phone-Reset APIs: a restored
powered-off graph preserves CPU/RAM/time/PCM, binds the callback to its fresh
shutdown object, and stays stopped; Reset retires the old observers and creates
an executing phone. Both execute the original RAM-preservation copier before
the power store, so the restored low-code bytes are genuinely retired. Early
queue/TX/wait retirement and changed final ROM cleanup remain rejected.
The full graph checks also execute the original0010/delay/status poll and
final STRH from an already-off domain, retain no auxiliary deadline after the
store, and reject an archive that tries to resurrect that transition. Eleven
malformed target/control/delay cases preserve the CPU and transport unchanged.
The committed-terminal retirement helper itself requires the complete validated
owner, CPU, MMIO and high-ROM proof before exposing the original overwritten
span; a relabelled flag or erased owner grants no exemption. The final combined
shutdown and existing auxiliary-power selection passed **74 checks, zero skipped**.
Completed RF and audio history uses that terminal proof only after its own
transfers and cleanup have finished. Only bytes overwritten by the original
`5000..CDB8` copy are retired; all surviving low code, immutable high ROM,
typed resource/source history and fresh parsed payload proofs remain checked.
Pending transactions and unfinished sound lifecycles cannot use this exemption.
[test_ot715_retired_history.py](../../../tests/test_ot715_retired_history.py)
passed **11 scoped checks, zero skipped**: completed RF, file and key histories
execute the original copier/store and survive full archive loading; the restored
sink stays closed and emits no historical key tail. Unfinished transfers,
unproved terminal owners and changes to surviving code remain rejected.
Their completed boundary is declared fixture setup, not a
physical contact or a whole-phone shutdown claim. A suppliedA0 fixture also
executes the original low-byte receive branch without the production mailbox
creating any reply. The existing auxiliary tests verify native delay/poll/return
and unchanged underlying NOR. Their mapped
view comparison accounts for the constructor's separate read-only virtual
factory overlay.

Host audio closes once after the native0001 store commits. Validated restoration
of a powered-off graph closes its fresh sink immediately, without resuming or
deferring a historical sound tail. Merely requesting the power command does not
retire the sink. Repeated runs remain stopped without new guest or audio work;
Reset creates a separate live sink. These are host resource-lifecycle checks,
not a synthetic receive response or an alteration of the native LCD output.

## VERIFIED OBSERVATION — complete native Home and no-SIM shutdowns

Both fresh physical-contact captures on the frozen source completed the actual
0129 transmit once, followed its native counter-four exit and committed0001,
and stopped at original `03C0B294` without a trap or fatal loop.

| Native route | Power-off phase | Original wait counter |
| --- | ---: | --- |
| Home with local SIM | 18736 | 2333 → 2337 |
| No-SIM warning view | 17416 | 2168 → 2172 |

Both retained the unchanged source/image identity, closed host audio and left
no auxiliary OFF deadline. The original battery path reported 100%, voltage
status0, factory validity1 and analog state7. The byte-checked native5517
warning probes observed zero events. These facts use the current declared
[virtual battery/factory policy](ot715-virtual-battery.md); they are not
measurements of physical factory calibration.

Private evidence is under
`artifacts/devices/alcatel-ot715/c-button-drum-20261007/native/`:
`home-native-poweroff-complete/report.json`,
`no-sim-native-poweroff-archive-reset-complete/report.json` and the combined
`final-native-poweroff-acceptance.json`. The no-SIM run's
`poweroff-reset-evidence.json` also loads the actual off archive with identical
CPU/RAM/NOR, preserves the current sink, emits zero restored PCM and remains
paused. Ordinary Reset retires the old observers, preserves committed storage
and reproduces the original startup PCM SHA256
`4de624d79a03cd93e9ccbd22c0be838f5b14cb38fc37373f6dfb15499955fc7a`.

The final native LCD writes leave register7 at0 and register3 at0102. The
previous Alcatel-logo GRAM is retained; no synthetic blank screen or physical
LCD power behavior is claimed.

## UNRESOLVED — immediate Home C-cue acoustics

Both complete shutdown routes genuinely cancel the immediate1709 request
before START/DATA and submit zero key-cue PCM frames. Their public target-sound
result therefore remains false even though the native shutdown succeeds.
The menu route's separate audible component evidence does not establish an
immediate Home/no-SIM cue. No sound, B7, RX or completion is manufactured to
change that original cancellation.
