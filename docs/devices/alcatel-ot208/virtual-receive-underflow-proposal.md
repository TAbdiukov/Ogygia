# Prepared virtual receive-underflow test input

Status: **separately approved; intrinsic default OFF, explicitly selected by the unlocked profile**.
The user approved this finite test pass after reviewing the prepared96 checks. It supplies
nine deliberate raw zero halfwords to one already observed three-entry native
consumer pass. It does not recover DSP output, implement a DSP algorithm,
declare a physical measurement or no-signal value, or complete a request.

## Exact proposed input and native effects

**CONFIRMED runtime:** the unlocked image stops on essential H16 `500000B0`
at `081835CE`, admission96,743,559 / device tick108,268,641. Four command3
requests remain pending. The frozen external
`runtime-b0-consumer-checkpoint/diagnostic.json` has SHA256
`438abe1af69cd3be43d47e621aaef6d7c551f94b26d6fba29063aeed45e5c9da`.
This is a functional result consumer: the words escape through native callbacks,
ordinary queues and persistent filter state. The debug-discard proof does not
apply here.

The proposed vector is explicitly virtual for **all three words**, including
the two companion fields whose physical meanings remain **UNKNOWN**:

| Immediate slot | Native read PCs | Raw test values | Addresses |
| --- | --- | --- | --- |
| 0 | `081835CE/E6/EA` | `0,0,0` | `500000B0/B6/B8` |
| 1 | `081835CE/E6/EA` | `0,0,0` | `500000D0/D6/D8` |
| 2 | `081835CE/E6/EA` | `0,0,0` | `500000F0/F6/F8` |

**CONFIRMED raw/native characterization:** external ROM selects byte-order1.
The B0 word is read first, followed by B6/B8; original C `sub_1837E4`,
lines415285–415329, loses that exact ordering. Native ROM normalization uses
offset-6000, producing-750 from raw B0=0. The actual conversion callback
`080EE571` calls `080EE368`; the selected native limits make this take its
existing category2 branch. Native filtering changes each selected channel's
initial-608 state to-887. `080EF274` then copies each six-byte record
`[B8,B6,converted]` unchanged, yielding `0000 0000 0002` per record for this
test vector. The proposal changes none of those native instructions or stores.

**STRONG INFERENCE, supporting family source:** the inspected
[fixed-revision `l1_const.h` definitions](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/common/l1_const.h#L300)
name category2 `Power_EQUNDERFLOW`, category3 `Power_EQOVERFLOW`, and6550
`RSSI_MAGIC_VALUE`. The matching raw downstream parser recognizes2/3 and
substitutes6550 in invalid-sample accumulation. These definitions support the
underflow category description; they do not establish a physical raw zero,
radio absence, valid measurement or DSP error response.

The optional `080F36C8` auxiliary consumer returns on category2/3 before reading
the companion fields. Nevertheless, those fields are copied into persistent
native queue/stack storage. They are deliberately supplied virtual test data,
not promoted from unknown values or described as inherently safe zero fields.

The independent external characterization artifact
`research/receive-underflow-native-characterization.json` has SHA256
`65f11dc6d32af30e449c444516b7e7e587fa61d9a28e2c88593e45009e116dc0`.
It records all nine actual pre-read register contexts, native callback entries,
paths and state effects using unchanged ROM and the frozen RAM capture. This
is isolated test execution, not a live enabled policy.

## Guarded implementation and boundary

`VirtualReceiveUnderflowInputs` accepts the external image plus ordinary-memory,
register, pending-request and TDMA-timing callbacks. `device_clock` is optional;
`enabled` defaults false. No profile is selected by this component. With the
default, it does not consult runtime callbacks or supply a word.

Enabled tests require every exact native read in order, its captured register
context and unchanged consumer/converter/queue code, copied dispatcher/filter
code and ROM ordering/offset tables. The same bounded SRAM frame must retain
its actual caller returns and function pointers. Later R6/R7/R12/LR values
are taken from the nine-read characterization rather than extrapolated from
the first entry or an assumed calling convention.

The native batch must still contain slots/channels0..3, gains168, count4 and
the separately staged deferred channel3 record. The actual callback FIFO must
show the consumed `08183581(arg6)` and separately queued `08183655(arg3)`.
The result-context queue/job, converter `080EE571` and six-byte queue callback
`080EF275` must match the captured first batch. Earlier triplets must have
actually produced their expected native queue/filter prefix before another
triplet is admitted. The policy verifies those effects; it never writes them.

All four request-owner records must remain pending and unchanged. Their hashes
are the request owner's already validated history. **DISPROVED:** their old
queue payload can be revalidated against the current four-entry ring: by this
consumer the MCU has queued four more records, producer8 / consumer4, and has
reused that ring. The new input does not complete either request epoch or claim
the next four records were sent to the DSP.

Timing guards require the observed instruction-clock configuration, validation
count677 / frame676, the actual second timing request and withdrawal, and no
asserted request pulse. All nine reads must remain in that same callback/frame
epoch. A supplied device clock must agree with the TDMA owner and never regress.
These are causal/emulator-clock guards, not recovered physical timing or a
fabricated DSP-ready delay. No event, IRQ, completion or readiness bit is sent.

After nine words the finite input is exhausted. Other PCs, widths, ordering,
channels, gains, functions, native effects, queue epochs or timing are
diagnostic. Slot3's `50000110/116/118` at `0818365E/676/67A` receives no
override: it belongs to a later callback epoch whose actual context has not
been admitted. Ordinary strict result retirement remains authoritative there
and for every unsupported consumer. No assertion is patched and no callback,
queue, filter, instruction, PC or register is forced forward.

The four DSP requests remain pending throughout. This proposal admits one
explicit virtual test vector; it does not claim successful RF operation,
completed calibration, a Home frame or an interactive key milestone.

## Validation and reviewable scope

79 focused checks pass with the external firmware and frozen checkpoint
configured; no checks skip. The native regression executes all nine reads,
conversion callbacks, filters and queue copies unchanged, returns to
`400018D0`, preserves all four pending requests and leaves ROM unchanged.
It obtains three native underflow records, filters-887 for channels0..2, and
unchanged-608 for deferred channel3. No callee is stubbed and no live output
is enabled.

Negative checks cover every required read register, missing/changed request,
callback, channel/gain, frame, code, queue/filter prefix and timing proof,
wrong widths/order, replay, clock disagreement/regression, and strict deferred
slot3/default behavior. Firmware and captures remain external. The prepared
component does not change generic retirement. Machine offers the explicit
`receive_policy="virtual-underflow"` selection, defaulting to `strict`; the
active unlocked profile now explicitly selects this approved finite pass. The real request
and TDMA owners are bound at construction. Only this proposed exact consumer
can run before strict retirement, after all input guards pass.

Fourteen profile checks and three Machine checks also pass, with no skips.
They verify strict intrinsic defaults, explicit active-profile selection and owner binding, rejection
of an unproved initial frame, and the unchanged nine-read native pass through
Board routing. Native queue/filter results match the component regression;
deferred slot3 still delegates to strict retirement. This brings the focused
proposal validation to96 passing cases. Compilation and whitespace checks pass.

The approval scope is exactly the nine raw test words listed above, delivered
only under these guards. Extending deferred slot3, another request epoch or
another DSP/RF input requires its own evidence and applicable authorization.

## Approved live continuation

The user approved exactly this finite vector. A controlled policy selection
at the independently cold-verified B0 boundary preserves CPU/CPSR, clocks, RAM
and all pending request records. Native firmware executes all nine test reads,
performs its own conversions and queue/filter updates, then reaches the next
frame-marker check at `0819741E`, CPU96,744,192/device108,269,274. No deferred
slot3 input or later receive sample is supplied. The next diagnostic is the
existing frame-marker provider's one-input limit, not a fabricated completion.
All96 focused checks pass again after explicit profile selection, without skips.

The external `cold-unlocked-runtime-debug-20261103/approved-receive-nine-words-checkpoint/diagnostic.json`
SHA256 is `86b7f8a72a14592f40cb0527ccf3ec36a75a865f369834ef2722a9fc5b96cc5a`.
The only frame remains the native startup logo and UI key callbacks0; Home
and a physical-key visible transition remain open.
