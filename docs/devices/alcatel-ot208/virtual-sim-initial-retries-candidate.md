# Bounded initial SIM retry test policy

**Status: user-approved explicit test policy, 2026-11-02.** The active unlocked
profile selects `sim_retry_policy="virtual-no-response"`. This requires the two
separately selected first-request and first-shutdown policies. It is not an
intrinsic default, card implementation or claim of physical handset behavior.

The user separately approved this bounded extension after approving the first
virtual no-response failure and first shutdown completion. At approval, no
additional response had been supplied in the recorded whole-phone run; enabled
whole-phone acceptance remained pending. Approval and isolated checks do not
establish a successful complete retry loop.

## Evidence and scope

**CONFIRMED:** a clean unlocked ALNL1 run executes the first no-response failure,
first shutdown completion, native cleanup and new parameter writes. It reaches
the second activation's full CONT halfword read at `0817EE62`, after
86,276,372 CPU instructions and 97,801,454 device ticks. The display remains the
native startup logo; there are no firmware UI key callbacks. The runtime input
is the external composed 4 MiB image with SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.

**CONFIRMED binary control flow:** the initial selector logic contains three
remaining activation/failure/shutdown attempts. Their native selector bytes
are `2,2,4`. The corrected raw CONF sequence is `43,40,00`: the second outer
worker clears native global`67CFB`, disabling the helper's ACK/retry branch.
The earlier predicted`43,43,03` sequence is **DISPROVED by runtime**. Clean
execution accepts the first additional attempt and reaches the second worker's
alternate RETRY store`0100` at`0817EE30`; see the
[runtime correction](runtime-discoveries.md#first-bounded-retry-accepted-second-worker-assumption-disproved).
These are register/selector values, not established electrical voltages. The
same call at `080F6EDC` supplies saved return `080F6EE1` in both outer workers.
The prior `080F6EF9` caller hypothesis is **DISPROVED**: `080F6EF8` is a branch,
not another call. An extra native COUNT flush at `0817F1D2` separates the two
workers. This static control-flow evidence does not establish that a complete
phone boot will finish after these attempts.

**EMULATOR POLICY:** extend the already labelled deliberate silence
test to exactly those three remaining initial attempts. Each attempt must
execute its own actual ACT1 request, native failure handling, actual OFF0
request, native completion handling and native result3 cleanup. For each:

- Supply the same explicit CONT command-lane conventions used by the first
  policy, only at the exact guarded native readers. Physical full CONT remains
  unknown.
- After both observers see the native ACT1 store and the native `0817EE68`
  post-store instruction, start a fresh fixed virtual no-response deadline.
  Supply one `20` status input only to the registered native SIM HISR after
  that deadline asserts the ordinary routed SIM interrupt.
- Require that attempt's completed native diagnostic window and masked probe
  before accepting its shutdown readers. After its actual OFF0 store and
  `0817EEBC` post-store instruction, start a fresh fixed virtual shutdown
  deadline and supply one `40` status input through the same native handler.
- Require the native COUNT cleanup, two actual byte stores and the native
  result3 comparison before retiring the attempt or permitting another one.

At nominal ratio32 the delays remain 1,866,667 and 8,000 device ticks,
respectively. They are explicit test conventions copied from the first
policies, not recovered chip ATRERR/SIMOFF timing formulas. Physical card
presence, card data and electrical timing remain **UNKNOWN**.

## Boundaries and retained history

The passive register owner retains its lifetime counters; the controller does
not normalize snapshots or reset the first models. Before the three additional
ACT1 stores the absolute controller write counts must be `3,6,9`, RETRY write
and read counts `4,6,8`, CONF write counts `4,5,6`, FIFO flush counts `4,7,9`,
and TIDE write/read counts `2,3,4`. RETRY values are`0101,0000,0000` and last
writers`EE26,EE36,EE36`; the native global selector must be`1,0,0`. The two
native stores remain distinct, including the observed alternate clear branch.
Each new status-clobber proof must be fresh.
Each completed attempt is archived separately and returned snapshots are copies.

One persistent diagnostic authority owns old and new uncertain logger bytes.
Preparing a later logger window preserves old uncertainty, overwrite history
and cumulative counters. Frame captures may compare unknown bytes for equality;
they cannot use them to derive semantic control. Functional reads and code
fetches from still-unknown bytes remain diagnostic. There is no second taint
owner that can falsely classify an unknown-source store as a known overwrite.

Two exact store-free retained-zero probes are prepared at the native new-worker
and final-cleanup callers (`0817F1E7`, `080F6DD9`). They use the actual prior
OFF0 history only until native LSLS31 discards unknown high lanes. They add no
shutdown command, completion input or knowledge of full CONT. Unexpected
callers or repeated probes remain unsupported.

The proposal supplies no ATR/RX byte, successful card operation, RTOS or queue
call, guest RAM patch, forced PC, assertion patch, fourth additional activation
or generic successful external call. Firmware-authored parameter writes and
cleanup remain native. SIM behavior outside the verified request remains
diagnostic. [Verified native input and standby routes](runtime-feature-milestones.md)

## Implementation and checks

The controller is `src/ot208/virtual_sim_initial_retries.py`. Machine wiring is
guarded by the explicit retry policy. It delegates all initial reads while the
separately approved first shutdown has not retired. Its pending instruction
window, IRQ output, absolute deadlines and diagnostics are integrated through
the ordinary machine paths. Intrinsic defaults remain strict; the external
unlocked profile explicitly selects this approved policy.

The finite register ledger and repeated status/diagnostic support are also
default-off. The metadata-only register callbacks are
`record_external_retry_epoch_write(address,width,value,pc,epoch,guard_snapshot)`
and `finish_retry_epoch(epoch,guard_snapshot)`. They validate exact native stage,
frame and prior history rather than permitting direct generic bus writes.

Validation on 2026-11-02: **46 controller checks passed**, including default-off
behavior, reset-time delegation, both store-observer orders, stale epochs,
wrong callers/widths, lost taint, changed quiet configuration, deadline behavior,
shared logger routing, three bounded failure/shutdown/cleanup lifecycles,
retained-zero probes, snapshot immutability and refusal of a fourth input. The
external-firmware check executes the actual unlocked `0817EE62`–`0817EE68`
fragment, observes exactly one native ACT1 store, and verifies unchanged ROM,
low RAM and SRAM. It does not execute another whole-phone attempt or deliver
its later event. A combined controller/ledger/status/diagnostic/Machine/profile
group passed **210 checks** before the actual passive-owner callback test was
added. The subsequent controller/ledger/status/diagnostic group passes189
checks, including all three controller lifecycles against the actual passive
owner. After active-profile selection, the eight SIM policy/integration files
pass174 checks in36.95seconds. An earlier concurrent run loaded the callback
fixture before its native local-counter setup was corrected:173 passed and1
failed; the stable rerun passes. These overlapping groups must not be added.

The raw Unicorn fragment test reports Windows faulthandler access-violation
chatter during its handled memory-mapping operation, also observed in unchanged
related CPU tests. The test exits0 and all assertions pass. This is recorded
separately from whole-phone runtime acceptance; it is not evidence that the
remaining three attempts have run successfully from reset.

## Native completion acceptance

Subsequent controlled execution completes all three approved additional
activation/failure/shutdown/cleanup pairs. The finite controller reaches
`finished` with three archived epochs and12 cumulative CONT writes. The final
retained-zero probe executes and no fourth additional activation is admitted.
The unchanged firmware handles its own result comparisons and messages. No
card data, native call substitution, forced task or guest patch is used.

The `cold-unlocked-virtual-fm-20261102/sim-complete-dsp-rmw-checkpoint` capture
records91,945,837 CPU admissions/device103,470,919. The next blocker belongs to
a separate SHERIF same-word update while MMI FM initialization progresses.
[Runtime discoveries](runtime-discoveries.md#native-sim-completion-and-twelve-fm-commands)
record the immutable capture hashes, observer/model upgrades and exact scope.
This is actual controlled firmware acceptance, not an uninterrupted corrected
source-cold run through every new policy. The capture ends at the native
startup logo with zero UI-key callbacks. [Native TEST SIM standby](sim-native-standby.md)
