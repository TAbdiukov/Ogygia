# Already eligible queued SIM receive bytes

The shared native poll proof can admit a queued local-SIM RX byte when its
instruction-age requirement is **already satisfied before the yield**. A typed,
validated receipt must exist and actual `instruction_entries` must already be
strictly greater than `receipt.entry`. A missing or equal-age receipt keeps
native execution. No instruction is credited to make that condition true.

Original `CardChannelTransport.advance()` can pop a queued byte only at the next
existing positive device epoch, when pending transport work and the current
event are absent and the receipt-age condition is satisfied. Pure original
status-loop cycles access no SIM state. Omitting a whole-cycle remainder cannot
enable or delay this already eligible byte: both executions publish the same
value, generation, epoch, ticks and IRQ after the same ordinary device advance.
The new event records its actual, potentially smaller, instruction-entry count.

All pending/reset/TX/event, IRQ, native caller/frame, status, code and fixed-cycle
proofs remain. Only the previous blanket RX-queue exclusion changes. The stock
transport's complete class method/property identities are captured immediately
after its definition, with bound producer/read/fence methods also checked.
Original data accessors, exact instance fields and absence of foreign class
descriptors over transport/SIM fields are required. This additional conservative
owner fence also applies to empty queues: custom methods/properties retain
native execution. Queues must be ordinary `deque` objects and `validate_live()`
still validates the complete wire and IRQ state. There are no new saved fields,
clock/IRQ/timer policies, guest byte edits, returns or acknowledgments.

The [passive partial-command input proof](partial-sim-poll-yield.md) remains
separate. A current event or TX operation is still a fence; a FIFO awaiting its
next epoch with an already retired receipt is the new bounded case.

Focused tests execute all three native Source1 and Source0 TX phases, exact
equal-age native STATUS loads, new RX event generation, independent archive
replacements, method/property/getter changes and malformed data owners. Existing
RX-replay negatives now stop immediately after the actual final STATUS LDRH,
before another admitted instruction. A later real poll cycle may naturally
satisfy the age condition; no host counter adjustment is used.
The complete six poll-helper files pass **226 cases, zero failures or skips**,
with external firmware configured, in 315.33 seconds using two workers.

Native A/B validation starts from the normal Q12972 archive
`partial-sim-checkpoint-home-q16000-004/progress-q012972.ppst`, SHA-256
`e419e52c891e65f4f784c9b5673a14d4b45bc7f1ed985b0d07ce206fefc65271`.
It never adopts the failed observer or unsaveable live Q13022 CPU. Both machines
execute 100 ordinary q16000 epochs without time/work overrides, reaching Q13072
and raw tick 418304 after 3200 ticks (`3200/32768` corrected guest seconds).

| Observation | Previous RX exclusion | Already eligible RX |
| --- | ---: | ---: |
| Completed architectural instructions | 1523089 | 1205854 |
| Final native IRQ-entry count | 3146 | 3146 |
| Ordered native process seconds | 141.375 | 15.2969 |

All CPU banks/CP15, CPU adapter fields, mapped storage and all 46 blobs match at
**every epoch**, with identical IRQ/status/deadline evolution. Actual eligible
firings comprise 17 Source1 yields across all three phases and four deadline18
Source0 yields. The 317235 omitted instructions are complete original busy
cycles and are not counted as completed work. Both final archives save/load into
independent replacements with complete joins.

Actual instruction diagnostics and the bounded MMIO journal are excluded from
comparison. Source-preexisting protocol/history and timer-program stamps remain
raw. A strict creation ledger covers only newly produced actual-entry stamps:
248 SIM records, including 80 event stamps with a nonzero creation delta and
21 explicit queued-RX yield/next-epoch event joins,
and one new bank0 comparator program at offset `14`. Its complete payload,
target/start/deadline/ticks/epoch remain identical. A passive original timer-write
observer proves the exact actual-entry delta at creation; all 16 observed timer
entry/completion predicates match, including strict positive ages. Neither time,
status nor prior program history is normalized.

The original verifier's numeric RX-age equality was too strong: the producer
uses only the strict-positive predicate, which remains identical. A subsequent
strict raw comparison found the newly written bank0 program's `entry` differed
by exactly 15366 actual instructions while every other field matched. Both
refusals and the exact named difference remain preserved. Adding the explicit
new-program creation ledger changed only verification, never the model or saved
state. It is limited to legal bank0/bank2 comparator keys `10`/`14`.

The 201.4619-second proof includes two native runs, passive observations and full
audits during concurrent validation. The process totals are scoped observations,
not an isolated Home/menu benchmark or physical frequency. Required fresh
lifecycle and full-regression gates remain separate. Evidence is ignored under
`clock-validation-20261027/queued-sim-rx-native-equivalence-003/`; runtime captures
and external firmware remain outside commits.

The complete native report SHA-256 is
`7cae61ba081aa9d9e261885bb2e59c33dccb0b17251babb96e00af41b7a5d04d`.
Measured source SHA-256 pins are
`76e6a18b99b3bd2dca81c29ecc113ea0f94ef030b74e349c4d453442b017ef10`
for `frame_clock.py` and
`1cdf5bb4c7ad769f089a85b6a4c3f980d2d1c4db666736aec2cf04fff6e9a199`
for `card_channel_transport.py`. The native archive hashes are
`a117989208a4fc17887382adecaabfe447911d42e6f9751338b66a4330ba053a`
and `0c89f05332455d8c8e9aced191a190e0571c20627c2456616e877efbcca59237`.
