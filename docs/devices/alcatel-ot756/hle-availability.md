# HLE availability

Known OT-756 services are available across ordinary firmware contexts. A new
caller, task, stack, constructor, packet tag or CPU mode is not by itself a
reason to stop a service. This is the user's 2026-10-21 availability policy:
implement the understood operation, and refuse specifically unsafe behavior.
Guest instructions still request services; HLE does not independently call
applications, manufacture a screen, bypass waits or insert native messages.

## Current implementation

- The [full-battery SPI service](battery.md) accepts the understood commands
  without caller/task/PC catalogs. Native conversions, resource lookups,
  filtering, status and gauge calculations execute normally. Unknown wire
  commands and conflicting transaction ownership still reject.
- The three unbacked memory imports provide their established byte-copy,
  byte-fill and halfword-copy ABI to normal callers. Ordinary bounded RAM,
  read-only RAM sources, copied DATA, overlapping copy buffers, stack buffers,
  zero lengths, wide fill arguments and architectural ARM/Thumb returns no
  longer require an application-specific fixture or original BL allowlist.
- The typed halfword at `0x0600F804` is available to ordinary callers and to
  the established move16/count1 import source. Its configured value is virtual
  input policy, not a ready/status/random value. Other MMIO sources reject.
- The [eighteen address fields](window-config.md) retain typed halfwords for
  ordinary callers and all four native selectors. Only ENABLE has a virtual
  zero reset value; unwritten fields remain unknown. These stored words create
  no transfer, mapping, completion, clock or IRQ.
- The [copied NOR writer's byte lanes](nor-byte-tail.md) use its actual inner
  frame, source/count and current instruction independently of outer caller,
  task, queue or record-family catalogs. Consumed lanes read one actual byte;
  discarded prefix/tail lanes use virtual zero without reading padding. The
  original merge, command/status polling, programming and return still execute.
  Mode0/2 take other native load branches; all other uint32 modes share these
  instructions and retain their later guest error handling.
- The passive frame fields at `0x06006030`, `0x06006038` and `0x06006040` use
  the existing coherent board frame clock for any caller. Before arming they
  expose frozen zero as virtual reset policy. Reading them never arms a clock,
  advances time, acknowledges an interrupt or consumes another timer's receipt.
- Known reset/platform/clock configuration words, the seven E000 words,
  `0x06000810` and pin mode `0x060080C0` retain full halfwords independently of
  callers. Readable stored configuration has virtual zero reset/readback;
  this says nothing about physical reset values or ready bits. The display
  pin `0x06008058` stays write-only. Clock set/clear commands record requests.
- Write-only power-domain commands10/20/40/80 are available independently of
  callers. Their physical effects remain unknown. The original gate, wait,
  flag updates and returns execute; the endpoint supplies no completion, status
  or guest-memory update. The known cold routine keeps its status-bearing
  protocol, including malformed adjacent accesses. Actual cold, auxiliary and active source1 command
  ownership remains exclusive. See [power pulses](power-command-pulse.md).
- The five channel parameter words provide caller-independent uint16 storage.
  Active initializer ownership stays exclusive, and conflicting pre-init values
  reject at initializer admission until its virtual snapshot grammar supports
  them. Ordinary pre-init storage/readback/save-load remain available. See
  [channel storage](channel-config.md#current-general-halfword-storage).
- The five PWM fields retain full halfwords without a caller or requested-clock
  prerequisite. They produce no physical waveform or brightness change.
- The understood ARM CP14 output opcode is recognized in mapped executable
  code, including RAM. It consumes opaque R0 with virtual immediate drain;
  formatting, buffers and subsequent guest instructions execute normally.
- The [mailbox transport](mailbox-availability.md) accepts opaque bounded
  halfword transfers, headers, strobes and stored demand independently of
  caller/task/packet catalogs. Its bank persists between transfers, and trace
  eviction does not limit generations or wire-sequence wrap. Known RX remains
  a separate bounded virtual reply policy. Native IRQ frames, causal events,
  acknowledgements and transaction ownership remain checked.
- Counter-tail reads retain their actual native IRQ frame and ordered input
  protocol while allowing the volatile LR left by any native callback.
  [Timer retirement](source0-mailbox-availability.md) is witnessed at the
  collector before callbacks can reuse the expired software node.

See [memory imports](rom-library.md), [counter fields](task-frame-fields.md),
[board configuration](board-config.md) and [debug output](debug-channel.md).
These are model-owned virtual services, not recovered ROM instructions
or physical silicon specifications.

## Refusals and remaining protocol work

Bounds, permissions, supported image identity, known operation encoding, copied
veneer lifetime, valid interworking and atomic prepare/apply reproof remain.
Memory imports cannot overwrite live copied instructions or program NOR as RAM.
NOR sources must belong to an idle ARRAY transaction. Foreign/fragmented bus
leases and unfinished assists cannot be silently borrowed by another service.
Unknown opcodes, command meanings and register addresses remain diagnostic;
availability is not an arbitrary-aperture zero/success fallback.

Active Source0 counter instructions retain their receipt-owning interrupt
protocol. Mailbox/FIFO/IRQ/NOR ownership, masks, acknowledgements and causal
completion order remain meaningful. A generic passive read does not consume
or retire those transactions. Existing exact-instruction CPU optimizations
still require their demonstrated equivalence conditions.

Some other transactionful services still contain inherited caller/context
checks. They must be assessed against this availability rule, rather than
expanded into another caller catalog: retain a restriction only for a concrete
unsafe or unsupported operation, and otherwise generalize the endpoint.
This batch does not claim every remaining module has completed that migration.
Existing explicit profile choices for experimental devices and virtual inputs
remain explicit; no physical values or extra DSP receive replies are invented.

The mailbox migration adds explicit current transport state and accepts only
fully retired old transport/Source0 pairs. It preserves the existing historical
identity order and appends the complete preceding core: thirteen unavailable
variants and two available variants. Mixed policy pairs remain incompatible.

The later [stable queued ACK repair](source0-mailbox-availability.md#a-queued-acknowledgment-survives-journal-aging)
adds Source0v7/queued-counterv3 and a mandatory completed-generation scalar.
It preserves those earlier complete identities and appends the preceding
v6/v2 core: fourteen unavailable and three available historical variants.
Old Source0 must be idle, with no queued due/pending owner and matching
completed generations before the adapter derives the host scalar. Current
states require the explicit field. Migration changes no guest RAM, CPU, NOR
or device time.

The [GIF service](gif-library.md) adds bounded parsing/decoding behind the
original missing-ROM imports, with native InputFunc and heap round trips.
Its ordinary callers and opaque UserData do not require a task allowlist.
Its policy is explicit in current state identity; prior complete compositions
remain unchanged and the preceding core is appended (15 unavailable/4 available).
Unsafe overlapping outputs, unknown operations, closed/freed ownership and
concurrent continuations reject. A successful row service is not a rendered
No-SIM milestone.

## Save states and observed progress

The coordinated current identity uses Board v9, memory-import ABI v10, PWM v3
and coverage v4. The adapter accepts the complete previous core identity
without changing guest RAM, CPU, NOR or devices. It preserves eleven older
unavailable-device compositions plus that preceding core, and admits only the
preceding complete core for an available-device checkpoint. Mixed partial
policy identities and cross-profile adoption reject before live replacement.

Native continuation079 normally loads075p2 with identical CPU/work/NOR proof,
passes both task2000 header constructors that stopped076/077, and reaches
`0x06000800 <- 0x20`, PC `0x03B4297A`, LR `0x03CD24BB`, SP `0x0003C278`,
CPSR `0x33`. Its whole result is **FAIL1** at38181Q/12688449 instruction
entries/598 IRQs. No finalization errors occur. Its executable/test fingerprint
is stable within the run:
`9a9fe2338e31ce281458ac2913233662d4b643599d091d6b9a2efa534f6c22cd`.
The LCD remains the original logo; No-SIM, Home and insertion are unobserved.
078's older constructor-specific probe is **NOT_RUN**, superseded by this
availability change.079 is an ordinary saved continuation, not a reset pass.

Native080 on the completed core batch executes command20 and the original
wait/flag update, then reaches another DSP transmission: `0x06003804 <- 0x013A`,
PC `0x03B5D1FE`, LR `0x03CD22E5`, SP `0x0003C270`, CPSR `0x33`.
The native transmitter retains total5 words; this helper is currently
copying a one-word chunk from `0x0329A870`. Source0 owns
counter index6/generation4 in an active deadline service; the existing mailbox
still insists on its first index8 callback. This remaining caller restriction
must become a general bounded TX contract, rather than another packet/task
allowlist. No additional DSP receive reply is justified by this store.

Whole080 is **FAIL1**,38183Q/12689899 instruction entries/598 IRQs, stable
fingerprint `d9a6f936cb08dbb957ca7f946891e474c8d168626d0b0bb43b6077e2fcf45776`,
with no finalization errors and the same logo. Latest useful input remains075p2;
080p0 is only its normal re-save. No new reset, No-SIM or SIM result follows.
The later Board comment clarification is runtime-AST-identical, and022 changes
one test expectation; their revisions are recorded separately from080.

## Selected validation

All commands below use `.\.venv\Scripts\python.exe -m pytest -p no:faulthandler`
with the external `OT756_FIRMWARE` configured. Exact arguments, file hashes,
console/XML and timing are retained under ignored `artifacts/shared/ot756-port/`.

| Selection | Result | Scope |
| --- | --- | --- |
| `frame-counter-general-focused-001` | 163PASS/0FAIL/0ERROR/0SKIP | Twelve header/frame modules; 40 new general cases and 123 retained cases. Selected files stable. Later removal of duplicate dead fixture constants leaves the three runtime functions AST-identical. |
| `rom-general-abi-focused-20261021-001` | 273PASS/3FAIL/0ERROR/0SKIP | New general ABI, core and memory-bridge modules. Three failures expect the older diagnostic; the unsafe bus write still rejects at an earlier transaction fence. |
| `rom-general-abi-migration-20261021-002` | 256PASS/0FAIL/0ERROR/0SKIP | Three repaired cases and 253 ancillary contract cases. Two long natural-reset seed cases are deliberately not selected; no reset coverage follows. |
| `general-board-state-focused-20261021-017` | 137PASS/0FAIL/0ERROR/0SKIP | Clock, revision, E000,0810, general services and three existing mailbox/card state modules. |
| `channel-storage-general-focused-20261021-021` | 180PASS/1FAIL/0ERROR/0SKIP | Channel parameters35, native RMW35, initializer111; one fixture wrongly expects the IRQ bank to retain SVC LR. |
| `channel-storage-irq-bank-recheck-20261021-022` | 1PASS/0FAIL/0ERROR/0SKIP | Only that failed case after its passive-read expectation is corrected; production behavior unchanged. |
| `power-pulse-focused-20261021-020` | 120PASS/0FAIL/0ERROR/0SKIP | New pulses26, retained source1 command42 and cold power52. Stable tree within this selection. |
| `general-host-state-focused-20261021-019` | 90PASS/0FAIL/0ERROR/0SKIP | Machine/profile/CLI, card state and exact frame-poll yield. Concurrent source changes remain recorded; no global unchanged-tree claim. |
| `general-pwm-debug-focused-20261021-018` | 170PASS/0FAIL/0ERROR/0SKIP | PWM56, CP14 debug34, signal/pin80. All nine selected source/test pins stable. |

These selections are not a repository-wide regression. The original global
changed-tree flags remain recorded where other work ran concurrently; selected
file pins do not prove every loaded dependency was unchanged. Full regression
remains **DEFERRED** at the user's request. Older gate outcomes are unchanged.
