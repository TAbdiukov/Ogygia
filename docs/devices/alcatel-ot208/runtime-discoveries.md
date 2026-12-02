# OT-208 runtime evidence

## Input and evidence policy

Input identity and task gates are in [the backlog](backlog.md). The original
firmware and decompiler C remain external. Runtime and binary evidence outrank
decompiler types and control flow. Unknown external calls and essential MMIO
stop diagnostically. Native no-SIM Home, internal keypad/editor/Home transitions
and native `*#06#` rendering are accepted. Shared physical keyboard acceptance,
SIM-present Home and virtual shutdown remain open.

Every entry records the prior hypothesis, observation, confidence,
implementation, validation and unresolved limits. Disproved hypotheses remain
in this log.

## Folder and original 7z intake — 2026-11-26

- **CONFIRMED.** The supplied ALNL1 folder and original `.7z` produce identical
  firmware bytes and the same native 128×128 startup frame. Both are identified
  as OT-208 through their verified contents. The archive hash is checked before
  decoding, and the scatter file and five sections are checked before assembly.
- **CONFIRMED.** A reset state saved with the folder input restores with the
  original archive input and retains the NTS profile. Save-state identity
  follows the assembled firmware and configuration. [Input hashes](unlocked-variant.md#run-and-input-identity)

## Wired AT and raw serial — 2026-11-26

- **CONFIRMED.** UART0 receives host bytes through its mapped native IRQ and
  delivers them to the original L4 AT parser. Native THR writes returned AT,
  identification, command error and SIM-state results over the shared endpoints.
- **CONFIRMED.** The native parser answered before its identity data loaded
  during the first cold probe. Its empty manufacturer field disproves RMMI
  registration as sufficient readiness. Wired AT retains early input through
  the startup logo and until the native identity table is populated.
- **CONFIRMED.** UART1 received six raw bytes through its independent interrupt.
  Driving its TX-empty path reached a separate DMA register. This disproves the
  shared TX-completion hypothesis. The production wire uses the UART1 RX and
  polled TX lanes. [Serial evidence and launch options](serial-interfaces.md)

## Shared NTS test SIM profile — 2026-11-26

- **CONFIRMED.** The unlocked firmware reset with `--sim` consumed two ATRs,
  completed 139 native SIM commands and read the selected NTS EF SPN, IMSI
  and ICCID during SIM startup.
  The shared configuration uses the W5200's synthetic defaults. The legacy
  OT208 TEST selection still reads its original files and opens its archives.
- **CONFIRMED.** The first two receive callbacks ran with different genuine
  interrupted NVRAM frames under NTS. The SIM73 response reused the same
  native DMA/IDLE receipt chain with a different global status-read ordinal.
  Fixed values from the historical OT208 TEST capture were insufficient
  to identify these operations. See the [NVRAM receive frames](receive-nvram-caller-context.md)
  and [SIM DMA interrupt evidence](sim-dma-irq-recovery-fence.md).
- **CONFIRMED.** The continued NTS run finished the receive job and reached
  native Idle `11001/2AF9` at CPU `206820002`, device `332028160`. Its
  51st LCD frame displays **Searching** and matches the historical test card's
  standby pixels byte for byte. The complete state resumed for 500 more
  instructions with the same card, 139 transactions and all keys released.
  See [the NTS standby capture](virtual-sim-card.md#shared-nts-profile-standby).

## First strict execution — 2026-11-01

- CONFIRMED: image bytes at offset zero decode little-endian ARM `B 0xB4`;
  repeated vector-slot `LDR pc,[pc,#0x18]` instructions reference coherent
  little-endian words. Big-endian decoding gives conditional multi-register
  transfers without a coherent reset initialization path.
- CONFIRMED: offset `0x1A4` and other boot sites use ARM BLX immediate; targets
  including `0x080E58EC` decode coherent Thumb. ARMv4T alone is insufficient.
  Exact core/revision remains UNKNOWN. ARM926 is EMULATOR POLICY, configurable.
- STRONG INFERENCE: file offset zero has a reset-visible low window and a
  runtime mapping at `0x08000000`. Absolute pointer `0x08000174`, Thumb callback
  `0x080E5929`, and distant LCD/keypad functions agree on that high mapping.
  Physical remapping remains a separate hardware hypothesis.
- CONFIRMED runtime: real image executes PC `0 -> 0xB4 -> 0xCC`, establishes
  SVC/interrupt-mask bits itself, then reads **32 bits** at `0x80010040`.
  Strict mode stops there with registers, block history and access width.
- Prior hypothesis: the older phones' ARM7 backend might be reusable unchanged.
  Disproved by BLX-immediate instructions. No LG/OT715/OT756 services are used.
- Validation: compileall succeeded; external run `first-strict` stops at
  PC `0xCC`, not a completed boot. Backend tests cover BLX/return, complete banked
  contexts, executable guest RAM and byte/halfword/word MMIO in both transports.
- Regression: `tests/test_ot208_backend.py`, `tests/test_ot208_machine.py`.

## Native reset remap — 2026-11-01

- CONFIRMED runtime: 32-bit reset-controller read returns the explicit virtual
  reset state 0; firmware writes 32-bit `0x44004404` to `0x80010000/08`, then
  halfword 2 to `0x80010040`. It copies `0x40`, then `0x174` reset-visible bytes
  to the high staging window and writes halfword 3 to the control register.
- EMULATOR POLICY / STRONG INFERENCE: control 2 exposes writable high staging;
  control 3 exposes low RAM and restores high executable image storage. Physical
  wiring and capacities remain UNKNOWN. Memory outside observed initial code
  starts poisoned; no later scatterload/BSS/task state is preinstalled.
- CONFIRMED: original guest instructions produce all `0x174` bytes before the
  mapping transition, checked by `native_reset_window_copy`. PC then reaches
  `0x08000174` and stops at `0x0800017C` writing **32-bit** `0x1971` to
  `0x80040008`. This is the next blocker, not a complete boot.
- Disproved static derivation: the first controller writes were initially read
  as `0x1971`; runtime and correct literal PC arithmetic prove `0x44004404`.
- Backend finding: changing executable mappings inside a memory write callback
  interrupted its fragmented transaction. Remaps now occur at the next actual
  instruction boundary, after the architectural MMIO store completes.
- Validation: compileall and 10 focused tests passed with the real image;
  `native-remap` trace retains the width sequence and assertion. Regression:
  `test_real_image_copies_reset_window_then_hits_next_mmio`.

## Native identity check and copied NOR probe — 2026-11-01

- CONFIRMED runtime: original Thumb identity check reads halfwords at
  `0x80000008`, `0x80000000`, `0x8000F010`. Raw `0x080E5928` and C
  `sub_E5928` require code `0x6223` with flag `0x8000` clear; mismatch follows
  the original diagnostic-UART loop. EMULATOR POLICY: configurable code `6223`,
  revision 0 and flags 0. Historical chip/revision remains UNKNOWN.
- Halfword `0x80040018` is compared with `0x0FFA` by `0x080E58EC`; explicit
  reset-reason policy 0 leaves this debug-report branch dormant.
- CONFIRMED runtime/C/raw: `0x080D695E` reads halfword `0x801700C0` and
  `0x080D69B2` writes its OR-with-`0xC00` as a **word**. Exact mixed-width
  configuration latch is supported, with explicit virtual reset 0. No other
  registers in that page receive a fallback value.
- Halfword `0x80000010` selects an optional boot delay. Explicit virtual reset
  0 is used; no elapsed-time or physical-status claim follows from this value.
- CONFIRMED runtime: original instructions copy `0x48` bytes from
  `0x08282564` into `0x400083F0` and execute Thumb in that SRAM. The first
  unsupported operation is PC `0x4000840C`, halfword command `F0` to
  `0x08000000`. Read-only image protection stops it without changing storage.
- Main scatterload/BSS remains untouched and poisoned at this stop. This
  disproves treating decompiler `JUMPOUT` in the copy helper as absent code.
- Validation: compileall and 11 focused tests pass with external image.
  `before-nor` run captures the real first NOR command; regression checks the
  copied helper, Thumb state, mixed widths and untouched later RAM.

## Native NOR identification — 2026-11-01

- CONFIRMED runtime: copied Thumb helper sends exact halfwords `F0@0`,
  `AA@AAA`, `55@554`, `90@AAA`, reads IDs at offsets 0/2, then `F0@0`.
  The native query returns and selects its in-image configuration callback
  `0x081CA440`. The next strict stop is word write 0 to `0x80010078` at
  PC `0x081CA446`.
- CONFIRMED raw evidence: firmware table `0x0822DB00` accepts pairs
  `(0001,227E)`, `(008C,22F6)`, `(0020,88BA)`. EMULATOR POLICY: configurable
  first supported pair, not a claim about the physical flash manufacturer.
- Implemented identification command state, including the separately observed
  alternate `50/90/FF` query sequence. Other protocols and all program/erase
  commands still trap until an executed caller establishes them.
- Commands and ID reads are transient bus values. Original array bytes are
  restored before the next instruction and at every run/exception boundary;
  neither the loaded external file nor committed executable storage changes.
- Prior hypothesis: write protection alone could remain the NOR interface.
  Disproved by native identification commands required before RAM initialization.
- Validation: real `native-nor-id` trace, original full image byte comparison,
  supported/invalid command tests and accepted/rejected store-boundary repair.
  No main scatterload, frame or input milestone is accepted at this stop.

## Native memory and clock configuration — 2026-11-01

- CONFIRMED runtime: selected callback `0x081CA440` writes words at
  `0x80010078/00/08/44/50`, ending with values `0`, `44C94325`, `44C04324`,
  `EEEEFB80`, `03030107`. ROM literals and C `sub_1CA440` agree. Exact write
  latches are implemented; physical timing/electrical interpretation UNKNOWN.
- CONFIRMED runtime: native `0x08192C5C/50` configure halfwords
  `0x80000320`, `0x80000100/110/118`, `0x80000700`. The bounded native delay
  executes, with final values checked in the real-image regression.
- Next native path XORs 256 words of still-uninitialized SRAM. Poisoned RAM
  gives XOR zero, so the firmware chooses its fallback path. The next blocker
  is PC `0x08192AC2`, halfword 1 to `0x80000328`. RAM is not changed to evade
  this path; seed/conversion readiness is not yet implemented in this checkpoint.
- Validation: compileall; 53 focused tests pass with the external image.
  Captures `native-memory-config` and `native-clock-config` preserve each
  blocker. Tests assert the actual final guest-written configuration values.

## Native main bootstrap — 2026-11-01

- CONFIRMED runtime/raw: firmware enables the fallback seed/conversion path
  with halfword `1@80000328`, `0@80200220`, then bit 0 at `80200218`.
  It polls halfword `8020021C & 2`, then reads halfwords `80200228/24`.
  EMULATOR POLICY: deterministic configured results (`4A39/0155`) become ready
  on this exact native trigger; peripheral identity and physical latency UNKNOWN.
  This policy can be disabled to reproduce the first strict write.
- Disproved static address: the ready register was initially resolved as
  `8000031C`. Real PC `08192AD8` and literal arithmetic prove `8020021C`.
- CONFIRMED runtime: at native return `08001450`, all four nonempty ROM-to-RAM
  copies and five nonempty clears pass byte assertions. Sources/destinations
  are in `bootstrap.py`. No host code performs these copies or clears.
- Disproved size derivation: `BE4` has a size-zero clear, while `367C` has the
  `634`-byte clear. Poison at BE4 exposed the incorrect static interpretation;
  it remains untouched. This is retained as a regression.
- Firmware then initializes its native kernel globals and reaches PC
  `080DA478`, writing halfword `51` to `80500818` as its next blocker.
  The `native-bootstrap-assertions` trace records all nine copy/clear assertions.
- Poll-stall diagnostics retain address, width, PC, value/count and recent
  accesses. Unknown addresses and wrong-width reads continue to trap.
- Validation: compileall and 55 focused tests pass with the external image.
  This is coherent native bootstrap, not task-message or GUI acceptance.

## Native interrupt-controller initialization — 2026-11-01

- CONFIRMED runtime: PC `080DA478` writes halfword `51@80500818`, followed by
  word `FFFFFFFF@8002001C` at `080E5A98`. Native code initializes six
  controller configuration words, clears pending bits, changes mode word
  `80020030` from virtual reset 0 to `20`, and unmasks bit 5 via `80020020`.
- Controller full mask `+1C`, bit mask-set `+24`, mask-clear `+20`, pending-clear
  `+2C`, cause `+40`, and acknowledgement `+44` preserve word widths. Cause bit
  `100` means no active line; returning zero there would spuriously dispatch 0.
- CONFIRMED runtime: firmware inverts ROM table `0822DBD8` into RAM `E5D8`.
  Keypad logical source 8 maps to hardware line 7; GPT logical source 10 maps to
  line 9. The inverse table is asserted from executed RAM, never preinstalled.
  The initial opposite-direction static interpretation was disproved.
- EMULATOR POLICY: reset mask all ones, reset mode zero, latched pulses and
  lowest-line tie breaking. Physical arbitration and edge/level semantics UNKNOWN.
  The native scheduler and task state remain guest code; no HLE RTOS is installed.
- Next stop: PC `0819CFDC`, halfword `3D@8020022C`. This checkpoint has not
  demonstrated task message exchange, native IRQ delivery or display output.
- Validation: compileall and 95 OT-208 tests pass with the configured image,
  including controller state/width failures and native inverse-map verification.
  `native-controller` retains trace, registers and both RAM dumps.
- NOR repair also covers a rejected write before remap; no stop path may leave
  the command value in executable array storage.

## Native startup downloads, GPIO and LCD arrival — 2026-11-01

- CONFIRMED runtime/raw: `3D@8020022C` halfword configuration; later
  `800@80000328` halfword gate operation reuses the seed-enable register.
  This is not another seed conversion and must retain completed seed state.
- Original code pulses halfword `50000000`, `80300000/80320000`, then writes
  a 16-channel word table at `80310000..100` before downloading two streams.
  Exact latches preserve values; physical subsystem identities remain UNKNOWN.
- CONFIRMED runtime: `081D3480/348A` and `081D34CC/34D6` send words to
  `6000F000/60310000` and `6800F000/68310000`. Each native stream contains
  **1023** source words 1..1023; word 0 is read then overwritten in a register,
  not sent. Ordered buffers match external image sources `08233770/08234770`.
- EMULATOR POLICY: bounded passive download endpoints retain words and hashes;
  DSP execution, status and completion are UNKNOWN and no replies are fabricated.
- Native GPIO writes halfwords at 23 configuration addresses, then sets
  `4@80120210`. Set/clear aliases update their parent latch, preserving widths.
  Physical input straps `80120100/110` have explicit configurable levels; other
  GPIO input registers do not receive a fallback value.
- Halfword `80000304` RMW clears bit 80 before LCD initialization; explicit
  reset-zero shadow preserves the native written result.
- CONFIRMED next stop: PC `082253D4`, word `0@90000050`, the first actual
  LCD-controller arrival. No frame is accepted from this register write.
- Validation: real `native-first-lcd-register` trace plus download byte-source
  comparisons and GPIO alias/width/unknown tests. Runtime loops remain native.

## Native LCD control and variant straps — 2026-11-01

- CONFIRMED runtime: native `082253BC` writes word `90000050`, halfword
  `90000010`, RMW halfword `90000014` to `8000`, and `90000020` to 1.
  Exact register widths and configuration state are preserved by the LCD model.
- Native GPIO pin inputs 15/17 select one of four in-image panel/board tables.
  EMULATOR POLICY: configurable input straps both low select a supported native
  branch. Physical strap levels and panel identity remain UNKNOWN. The firmware
  reads the GPIO registers and chooses its own tables; no function result is forced.
- Native peripheral clock RMW at halfwords `8016000C`, `80150000/0C` uses
  explicit reset-zero latches and preserves written values. Native timer setup
  next reaches PC `0818FCFE`, halfword `4@80100014` (prescaler configuration).
- LCD byte command/data transport and an RGB565 decoder are tested, but there
  has been **no transfer callback and no frame** in this checkpoint. Starting a
  transfer without a framebuffer handler traps instead of reporting completion.
- Deterministic instruction-admission observation is available for subsequent
  device clocks. Admissions are virtual work units, not physical CPU cycles.
- Validation: compileall and 183 focused tests pass with the external image;
  the actual initialized LCD fields and zero transfer count are asserted.

## Native instruction timer, reset controls and conversion constraint — 2026-11-01

- CONFIRMED runtime: halfword GPT prescaler `80100014=4`, free-channel
  configuration `80100024=4`, then native copied start code sets bit 0 at
  `8010001C`. Counter `80100020` is a gated 16-bit count driven by deterministic
  instruction admissions. EMULATOR POLICY: 32 admissions/tick, no physical Hz
  calibration. Unproved periodic channel starts and status/IRQ ack still trap.
- Native watchdog/reset code reads `8004000C`, writes `80040004/00`, then
  writes `0FFA` to `80040018`. Later reads see the native written value, rather
  than a permanently fixed reset-reason default. Power/backlight RMW helpers
  preserve the same eight halfword latches at `80500800..1C`; register 18
  changes from native `51` to `41/43`.
- Exact later halfword configuration writes are `1770@80200400`, `0@80200404`,
  `3@8020016C`, `0B98@8027000C`, `001F@8021004C`, `0@80500700`.
  Decimal 6000/2968/31 in static notes must not be misread as hexadecimal.
- Native LCD idle acknowledgement read at `90000008` is halfword; raw
  `081391FC` discards its value. Explicit idle-zero policy is confined there.
- Disproved hypothesis: fallback conversion output could be arbitrary entropy.
  Native later callsite `0822C8C0` retriggers the same conversion and checks
  `result-651 < 299`. Previous sample `01554A39` would exhaust its retry count.
  EMULATOR POLICY now uses configurable `00000300`, inside that observed range;
  physical ADC/measurement identity is UNKNOWN. No branch or retry RAM is patched.
- CONFIRMED next stop: `080FA1F6`, halfword read `8021005C`, the firmware's
  power-on-cause decision. Cold causes and a held physical power contact require
  separate explicit board policy; all-zero inputs would select native power-off.
- Validation: compileall, timer unit checks, retrigger test, and real firmware
  configuration/readback regression. No GUI or input event acceptance yet.

## Native power-on contact, external pins and UART setup — 2026-11-01

- CONFIRMED runtime: `080FA1E8` checks RTC boot cause/signature and alarm flags.
  Explicit cold-signature/no-alarm policy preserves native signature writes and
  cause updates; it does not force the power-on function's return value.
- CONFIRMED runtime: firmware initializes keymap pointer RAM `42DD8` to
  `0823C34C`. Its power marker at table[40] is logical 23, first matching physical
  contact 6. Emulator derives and asserts this **executed** mapping, holds that
  active-low contact (`FFBF@80110004`, valid status bit 0), and the original
  function decides to boot. No RAM/table/continuation is prefilled.
- Disproved decompiler lead: the boot power path uses ROM through initialized
  pointer `42DD8`, not the suggested low-RAM `B4164` table.
- EMULATOR POLICY: cold held-power contact, immediate valid/debounced status,
  absent external connector levels. Physical wiring/debounce UNKNOWN. This
  automatic boot contact is not the required physical-host-key acceptance test.
- Native code configures external pin 7 with halfword `80020190`, word mode
  `80020104`, mask command `80020110` and acknowledgement `8002010C`. These
  have separate exact-width state from the internal IRQ controller.
- CONFIRMED runtime: both UARTs `80130000/80180000` complete native halfword
  initialization, preserving LCR-BF enhanced bank, divisor and normal registers.
  Final LCR=3, IER=13, divisor-low=7 on each. No RX data or AT replies are invented;
  TX-ready and absent-modem levels are explicit virtual policies. Empty RX and
  unimplemented essential UART IRQ causes trap.
- Two exact I2C startup halfwords (`20@80070010`, `2@80070048`) are preserved;
  embedded native handler name `I2C ISR` supports the label, not general I2C support.
- Next actual stop: `081A71C6`, write16 zero to `80210014`, native RTC calendar
  initialization. No first frame or task-message exchange is accepted yet.
- Validation: external-image contact/keymap, conversion retrigger, UART final
  state and I2C-to-RTC regressions, plus keypad/UART/external-pin unit checks.

## Native RTC and first logo transfer boundary — 2026-11-01

- CONFIRMED runtime: native `081A71A8` writes raw calendar fields (seconds,
  minutes, hours=0; day/month=1; raw year=9), validates readback, then native
  cold initialization writes weekday/control fields. It creates signatures
  `A357@80210050` and `67D2@80210054` itself. None are installed by the host.
- EMULATOR POLICY: exact halfword field latches reset to zero, write readback
  is immediate, unused read/ack `80210004` returns idle zero, calendar frozen.
  Physical year base, oscillator and hidden protection/commit semantics UNKNOWN.
- Firmware executes panel initialization byte commands, then sets `2A/2B`
  windows to 0..127 and command `2C`. Halfword display gate `80@80000314`
  is distinct from earlier `80000324` writes.
- CONFIRMED real-image first transfer: PC `081A300E`, halfword `8000@9000000C`.
  Global flags `80000010` select layer0, ROI/layer position `00800080`,
  dimensions `00800080`, zero control and buffer `00059CE0`.
- Native 32768-byte RGB565 buffer SHA-256:
  `00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885`.
  External decode is visually the legible ALCATEL mobile phones startup logo
  and website. This is original guest-rendered content. At this checkpoint
  integrated transfer still traps until its capture handler is configured.
- Raw field packing supports source pixels from relative ROI/layer positions
  with stride `2*width`. Nonzero transforms, alpha and multilayer composition
  remain UNKNOWN; no controller model/orientation is inferred from phone era.
- Validation: actual RTC/signature writes and exact first-logo buffer hash
  are covered by the real-image regression. Standalone decoder image was
  visually inspected; automated capture acceptance is the following slice.

## Integrated authentic frame acceptance — 2026-11-01

- CONFIRMED: [first-frame acceptance](first-frame.md) runs the original image,
  captures native DMA source pixels and exports the visually verified ALCATEL
  startup logo. First-frame stop is at `081A3010`, after the original store,
  with no pending MMIO fragment and one completed LCD transfer.
- Original layer/ROI descriptors, `2A/2B/2C` panel packets and complete source
  bounds are checked. Only the observed single zero-control RGB565 layer is
  accepted; unsupported composition remains diagnostic. Host window displays
  those pixels and routes physical scancodes to contacts without drawing UI.
- EMULATOR POLICY: release the cold held power contact after this frame. This
  is logged and overrideable; it is not a host-key/UI-transition acceptance.
- Native timestamp `11C7CA` reads a **word** at `80200230`; wrap helper
  `081CAC88` uses `01000000`, supporting a 24-bit count. Explicit instruction
  admission/divisor time (default32) supplies deterministic progression; frequency
  and gating are UNKNOWN. No read-count-driven time is used.
- Native PWM/backlight halfwords `80150010=013C`, `80150014=007E` and gate
  `400@80000324` are retained. Watchdog `1971@80040008` occurs with halfword
  as well as the earlier word width; both exact forms are supported.
- Native feature flag `8000F018` bit15 is explicitly configurable (default0).
  Physical fuse value UNKNOWN; no image or guest globals are patched.
- Next strict blocker: `080D6A14`, word seed `FEDCBA98@801700C8`. Source
  ciphertext is **083FA000**, length808; `082825B0` is protected metadata,
  correcting an initial source-pointer hypothesis. No zero/pass-through cipher
  is implemented for the enabled native mode.
- [Manufacturer MT6223 datasheet, section3.17](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=165)
  matches the observed Security Engine registers. It documents stateful source,
  seed and output operations and distinct disabled passthrough. The cipher and
  selected internal parameters are not established by the supplied image.
- Validation: compileall and131 relevant capture/LCD/window/real-image tests
  pass. Two real CLI runs demonstrate clean first-frame acceptance and later
  strict continuation separately. PNG and raw frame were visually/hash checked.

## Stateful Security Engine boundary and explicit compatibility replay — 2026-11-01

- Strict engine transport now retains actual control/seed/source state and
  stops at the first essential enabled output: PC `080D6A4C`, word read
  `801700D0`, controlC0E, seedFEDCBA98, one source write and zero output reads.
  Documented disabled-mode passthrough is separate; native mode14 is not disabled.
- [Security Engine evidence and replay limits](security-engine.md) records
  ciphertext identity, corrected source address and the external candidate's
  provenance. Enabled cipher algorithm and authentic plaintext remain UNKNOWN.
- An explicit UI-first manifest guards full firmware/source/output hashes,
  length, mode, seed and every ordered paired word. Controlled original-image
  execution consumes514 pairs and the guest fills RAM1E5A8 itself. Strict mode
  rejects this configuration; no function return, guest-global or task table is
  patched. Trace/stdout prominently identify compatibility-only external data.
- This reference is from a related build with substantial code differences;
  native authentication is skipped by the configured feature-flag path, so
  parsing compatibility does **not** prove original plaintext identity.
- The replay continuation's next stop is PC `081ACDE0`, halfword0@80000314.
  It is a separate experimental path; strict first-frame acceptance is unchanged.
- Contact edges queue a hardware IRQ only after firmware installs the verified
  inverse map. Delivery honors CPSR.I and uses real ARM exception entry/vector
  and native dispatch. Native UI callback observation at `0801F0AA` checks the
  executed handler-table lookup; no UI callback is invoked by the host.
- Controlled real-vector test explicitly unmasks the CPU after boot preparation
  and verifies its original vector reaches40000D78. This is a capability test,
  not evidence that full native startup has enabled tasks or produced a key event.
- Validation:42 synthetic engine tests plus configured real strict/replay runs;
  the completed targeted suite passed79 checks before the controlled-vector
  regression. Optional replay input is separate and never embedded.

## Disproved security feature policy and normal-bootstrap requirement — 2026-11-01

- CONFIRMED native controlled execution: feature flag0 skips `D6ADC` validation
  but later `080D3948` calls the same pure feature helper and reaches an
  unconditional original assertion. Normal boot requires bit15 set; the explicit
  default is corrected to8000. First-frame rendering/hash is unchanged.
- No F000 control access, F018 write, eFuse activation or documented clock
  transition explains a different value at those two reads. Changing the fuse
  value by PC would be unsupported and is not implemented.
- The apparent `00BD8020` unmapped access in an exploratory continuation was
  secondary diagnostic fallout. No RAM expansion or assertion bypass is added.
  Native assertion entry `081D4108` now stops immediately with registers/LR.
- Normal secure bootstrap first requests mode2, seedDBF74290, source082825B0,
  length374. Ciphertext SHA-256 is
  `54db9102311c90ae4112be7d12f92b02d48a0a03fe74630dd5823981713cc80a`.
  Native output validation describes hashes over original flash/SECRO ciphertext.
- No verified mode2 plaintext/cipher implementation was found across original
  and alternate ROM/resources. The mode14 candidate cannot satisfy this earlier
  operation. It remains an explicitly historical compatibility experiment,
  never normal boot acceptance. Constructed self-consistent metadata is not used.
- Further original-image tasking/key-transition progress requires original-chip
  SE output traces/decrypted data for both operations, or the actual cipher and
  necessary internal parameters. The original-frame milestone is already met.
- Visible Windows review confirms original pixels and the host keypad shell.
  Initial sizing was too tall on the desktop; integer scale now fits the work
  area. Windows close events release contacts. A retained stopped window clearly
  reports its state; host key transport tests are not claimed as native UI input.
- Validation:100 targeted engine/machine/window checks passed before final
  layout/close additions; native flag0 assertion and normal mode2 stop have
  dedicated real-image regressions. The final configured OT-208 suite passes
  **434 tests**, including explicit external replay fixtures; no input skips
  are counted as passes. Visible-window source run returns0 after close at the
  first-frame milestone, with the exact accepted frame hash.

## Documented periodic timer behavior — 2026-11-01

- CONFIRMED documentation and native callers: GPT1/2 enable/repeat bits,
  independent countdowns, deferred period reload, power-of-two prescalers and
  halfword read-clear status. The new model retains these effects and exact
  access widths; zero-period behavior remains UNKNOWN and diagnostic.
- CIRQ now distinguishes sustained device levels from edge requests/pulses.
  A level remains eligible after EOI until its peripheral withdraws the cause.
  Independent tests cover timer status consumption alongside another request.
- Disproved earlier controller inference:002C is bitmap EOI, not merely pending
  clear. Native E3898 calls192D88, whose STR at08192D98 acknowledges the mapped
  GPT bit there. It now releases a selected active line as well as its pending
  request; unrelated pending lines survive. The previous test encoding active
  retention was corrected against raw instructions and the register manual.
- Timing/restart phase and one-shot EN retention are explicit emulator policy.
  Countdown deadlines can bound a CPU slice; this capability alone does not
  establish native scheduler wakeups or key-event acceptance.
- Validation:63 timer/controller checks and449 configured OT-208 tests pass.
  A separate actual original-image run renders its exact accepted first frame,
  then stops at080D6A4C, controlC02, on the still-unknown cipher output.
  Capture: external `runs/periodic-model-original-20261101`.

## Newly supplied directory and explicit unlocked variant — 2026-11-01

- CONFIRMED: all six files in the newly suggested `208FW/OT208_ALNL1_Unlocked`
  directory are identical to the earlier unlocked package. The parent JRD image,
  AIO image and AIO C also match the original input identities. Locked IDA
  sidecars were not inspected or altered. No hardware output capture was found
  among these inputs. Exact identities are in the [variant guide](unlocked-variant.md).
- The variant is now an explicit, hash-guarded runtime input. Its scatter maps
  five raw sections without stripping their native headers; absent flash uses
  an erased-FF policy. Its own instructions perform scatterload and render the
  accepted128x128logo. Original code-specific observers are relocated using raw
  evidence; silently applying them to the other image was disproved.
- CONFIRMED: original secure metadata is size374 at2825AC then ciphertext at
  2825B0. The unlocked ROM has flash-tool placeholders77777777 at282498 and
  88888888 at28249C. Its oversized-length branch skips that first transform;
  the placeholders do not supply original plaintext or establish later boot.
- Auxiliary JUMP_TABLE and STUDYPARA regions closely match original flash;
  their differences and limits are recorded in [security research](security-research.md).
  Examined public tools, libraries and a MediaTek patent supplied no established
  enabled cipher. A return-only stub from a different nonsecure build cannot
  justify equivalent OT208 behavior.
- Original and variant native callback observers now follow the executed
  kind3/null-handler fallback to column0. Synthetic observation tests establish
  this lookup; they do not claim a host key or visible native transition.

## Native storage continuation and exact cipher-call capture — 2026-11-01

- CONFIRMED: the unlocked image's guest-copied flash driver programs801
  halfwords in its descriptor-defined nine-sector allocation3A0000..3F8000.
  Native DQ6/DQ7/fullword polling reads the changed volatile array. External
  sections and immutable firmware data remain unchanged. Erase/persistence
  are unimplemented. The [flash evidence](flash-evidence.md) binds the protocol,
  selected driver and nonuniform sector table to live RAM/raw source code.
- Additional regressions found and fixed two diagnostic edge cases: a rejected
  zero-to-one program must not increment successful commits, and a crossing
  rejected store can still touch mapped prefix bytes before Unicorn faults.
  Both enabled and pre-remap paths now restore that mapped intersection.
- CONFIRMED: after programming, the unlocked native reader still supplies
  mode14, seedFEDCBA98, source083FA000, length808, destination1E5A8. The actual
  wrapper clears DISbit0 and stops at080D68DC on the first output read.
  The [native caller chain](security-engine.md) contains no selected clear reader.
  Clearing the mode2 size check is not evidence of avoiding later encryption.
- A public MT6223 download agent independently performs SECRO encryption and
  decryption through target hardware. STRONG INFERENCE: packageSECURE_RO is
  flashing input requiring target encryption. Neither that package nor the
  examined host/DA tools establish the enabled algorithm or original parameters.
- Read-only wrapper-fingerprinted observers now retain PC/LR/SP, raw arguments,
  seed, declared source digests and entry counters in traces/diagnostics.
  They read bounded ordinary memory only, supply no outputs and make no guest
  writes. Original mode2's odd221-word operation also declares two trailing
  source-only zero writes; the514-word mode14 operation has no such trailer.
- Separate actual CLI captures under external
  `runs/native-se-operation-original-20261101` and
  `runs/native-se-operation-unlocked-20261101` retain the exact accepted logo
  hash, source writes1/output reads0, and zero native UI key callbacks. Their
  diagnostic exits1 are expected unresolved cipher stops, not successful boots.
- Validation at source1a88133: **501 configured OT-208 tests passed**, with
  original image, explicit unlocked directory and historical replay fixture
  all configured. No optional-input skips were counted. This includes12
  observer checks,53 NOR checks and68 timer/controller/delivery checks.
  Native periodic expiry, task/message exchange and a physical-key frame
  transition remain unaccepted.

## User-directed scope and approved unlocked storage — 2026-11-01

- Locked/original-image development is shelved at the user's request. Normal
  launches of that exact hash now stop after the native logo, return0, and
  expose `automatic_logo_cap`/`support_limit` in diagnostics. The fitted host
  window visibly states that the startup logo is the current support limit.
  Visual review confirmed the message lies outside original framebuffer pixels.
- The user explicitly approved exact external clear SECRO provisioning and
  separately approved virtual reversible storage for firmware-created NVRAM.
  The [active unlocked profile](unlocked-progress.md) keeps both policies visible
  and restricted; hardware encryption and imported ciphertext remain unsupported.
- Real native code consumes514 supplied provisioning words, derives its
  software RC4 state, prepares/checks protected SIM-ME Lock records and completes
  ST33A000/ST33B000 through475 virtual words plus two source-only trailer writes
  each. [NVRAM evidence](nvram-evidence.md) distinguishes software RC4 preparation
  from the UNKNOWN hardware transform.
- The exact UART halfword zero W1S no-op is modeled. A fresh virtual unlocked
  run reaches50,498,540 admissions and108,045 native flash programs, then stops
  on NOR AA/55/88 at00002A80. Security-sector transport and native IMEI/IMEISV
  customer-storage handling are the next bounded slice, not GUI acceptance.
- Integrated validation initially reported676passes and one stale historical
  replay-stop expectation after the UART fix. That expectation was corrected
  to its already-established native assertion and its targeted rerun passes.
  This is not a claim that the full integrated suite has subsequently passed.
- Computer Use was stopped through physical Escape after the visible locked
  limit review; no further UI automation was performed in this turn.

## Unlocked flash, identity and native L1 dispatch — 2026-11-02

- CONFIRMED: the AA/55/88 flash sequence selects SecSi transport. Native code
  reads ten bytes at offsets100..109 for NVRAM LID0050, then exits with
  AA/55/90/00. Factory bytes and physical sector mapping remain UNKNOWN.
- Disproved: erasedFF bytes fail the native identity validator. The unchanged
  external default also fails: its stored check byte0 disagrees with native
  result2. The virtual-storage policy now derives only that byte from the
  external prefix using the independently tested native decimal checksum.
  This is a virtual test identity, not recovered handset data.
- CONFIRMED: native code programs and erases its nine bounded filesystem
  sectors. Erase completion is immediate virtual policy; code/chip erase and
  unlisted sectors remain diagnostic. Controlled continuation reaches124,812
  successful native program halfwords, two scheduler entries and validated L1
  dispatch. Twenty-four task creations are independently confirmed on clean
  strict boot; no host task state or scheduler is installed.
- CONFIRMED: native DSP startup accesses PATCH1 at80310000, distinct from
  SHARE1 at80300000. The early initializer uses word descriptor stores; the
  later initializer uses halfwords. An initial halfword-only descriptor model
  was disproved by a fresh boot and corrected. Passive retained configuration
  supplies no DSP execution or acknowledgement.
- Documented halfword power-down fields now retain canonical state across
  W1S/W1C aliases. Native CLR0 B800 changes resetB04D to004D, followed by the
  DSP path clearing40 to000D. Native PLLCON read080EA92A returns only its
  earlier native C030 write; no ready/lock status is fabricated. Controlled
  continuation next stops on BSI control read80220000 at0819855C.
- The native logo remains the only accepted visible frame. Key worker entry,
  task-message exchange and a physical-key UI transition remain open. See
  [unlocked progress](unlocked-progress.md) for policies and captures.

## Analog setup and explicitly approved revision input — 2026-11-02

- CONFIRMED: passive APC/AFC and TDMA window programming reaches native BFE
  initialization at080EC180. Documented register masks/resets support bounded
  retained configuration, not calibration, RF or DAC output.
- UNKNOWN: CALRCOUT bits15:13 at80500404 have no documented reset. Two hundred
  forty independent executions of the exact raw native helper prove these
  bits affect only a writeback to the same read-only lane and a freed stack
  local; they do not affect branches, final registers or writable outputs.
  A guarded exact-PC/function policy may use opaque representative0 for that
  nonessential lane only. Other reads stay diagnostic; no calibration value is
  claimed. The external report and optional raw-code regression preserve this
  evidence.
- UNKNOWN: analog revision80500004. Legacy8C01/8D00 labels belong to C63216/
  D63216 workaround paths and do not identify this handset. Copying a digital
  revision or choosing those legacy IDs was rejected for lack of evidence.
- The actual native stop is H16 read80500004 at080EC38E. The user explicitly
  approved labelled virtual analog-board revision0. Its profile default remains
  unknown; the active unlocked profile alone sets0. Image/live-code guards
  restrict it to three established native readers; it supplies no calibration
  or RF result. Native continuation then reaches H16 FFFF at80410020,
  PC080EC40E, after62,564,870 admissions and124,812 program halfwords.
- The virtual DSP peer recognizes the native release sequence but has not yet
  accepted patch upload or produced its boot-ready response in the integrated
  run. Finite post-ready table retention is a guarded binary-derived contract,
  not runtime acceptance. Key/visible-transition acceptance remains open.

## Native digital radio-control output — 2026-11-02

- CONFIRMED: an independent cold boot at271b617 reaches62,565,085 admissions,
  124,812 native program halfwords,24 task creations and two validated L1
  dispatches. Passive FIR configuration, known AFC digital code0, BPI output0
  and the guarded CON2→CON4 echo complete; no RF reply or ready flag is supplied.
- The next native request is BSI D0_CON177F at080E5838. The raw helper writes
  CON1A7, that halfword control, a native word payload and CONAF, then delays;
  it performs no result/status read. Primary register semantics support a
  bounded24-bit immediate output with fresh MCU-authored data. The component
  retains the write-only request separately from R/W control fields; this is
  not a fabricated completion acknowledgement.
- Controlled continuation records ten actual native transmit requests, the last
  with MCU word388, then reaches H16FFFF at80220190, PC080E5802, after62,721,411
  admissions. Physical serial timing/voltage, RF responses, receive requests
  and unsupported transfer formats remain unimplemented/diagnostic.
- Validation:1735 configured OT-208 checks pass at271b617, with no skips. The
  subsequent bounded-transmit component has126 configured checks passing.
  New work is deliberately uncommitted until a major milestone under the
  user's instruction. No native message/key/frame transition is claimed.

## Native DSP boot-control exchange — 2026-11-02

- CONFIRMED native execution under the explicit virtual-peer policy: the MCU
  consumes one initial ready response, uploads44 ordered records in four chunks,
  consumes three causal chunk acknowledgements, computes/writes its eight
  trailer halfwords and consumes the final ready response. The129-entry
  post-ready table is then written by native code.
- Clean-start capture `runs/live-unlocked-patch-20261102` reaches62,724,255
  admissions and124,812 program halfwords. The peer's consumed record hash is
  `9b6a88d8606b1e5259213a940ef7aa97e9e643647f59a8b12f6e34866a83eeb6`;
  records remain external runtime data. Physical DSP execution/results remain
  UNKNOWN/unimplemented; the ready/ack responses are labelled emulator policy.
- A separate clean native regression stops at the subsequent configuration
  store and confirms all counts, ten BSI transmits and no issued opaque word.
  It passes. The new stop is H16007F at5800004A, PC0819787E, in a separate
  twelve-store native configuration helper. That write is not treated as an
  unknown service with a fabricated success result.
- Only the startup logo is visible. Native queue exchange, keypad worker/event,
  Home and the key-driven visible transition remain open. The user's commit
  hold remains in effect despite this internal bring-up progress.

## Native audio configuration and discarded reads — 2026-11-02

- CONFIRMED in controlled continuation: the MCU completes the separate twelve-
  word DSP configuration, eighteen parent configuration stores, eighteen audio
  table stores and280 bridge writes. These retain actual MCU-authored data;
  they do not execute DSP algorithms. SHARE2_D2MCON changes0040→0050→0070 are
  interrupt-enable configuration only and generate no interrupt or DSP result.
- STRONG INFERENCE: bounded SHERIF slices are shared halfword memory. Only
  full known MCU writes become readable words. The two native OR/store echoes
  establish only bit2 of DP_DEBUG_ASSERT_CTRL and bits1:0 of DP_AUDIO_PAR;
  uninitialized remaining bits stay unknown. A later native full8000 overwrite
  makes the audio word fully known. Treating either initial word as resetzero
  was rejected for lack of evidence.
- CONFIRMED: a timer configuration within a CPU allowance can introduce an
  earlier deadline. A post-store fence now recomputes the allowance without
  repeating or abandoning the store. GPT read-clear immediately withdraws its
  controller level before native EOI. Real-CPU regressions cover both cases.
  Native TDMA control positions are double-buffered; programming a position
  does not itself produce a pulse. The initialized inverse route maps CTIRQ1/2
  to ordinary IRQ0/1. Routing these sources through FIQ was rejected against
  the primary selector/reset definitions and native initialization.
- CONFIRMED: the native equalizer reset performs18000 coefficient writes and
  then45 halfword reads at080DA5D6. Primary documentation labels EQCOEF write-
  only. Each read result is discarded before any use; exact instruction/write
  guards admit opaque representatives without exposing coefficient readback.
  All45 guards complete in the live continuation. Physical WO reads remain
  UNKNOWN, and ordinary reads remain diagnostic.
- The continuation reaches62,851,672 admissions,124,812 program halfwords and
  the next H16 read80400018 at080D8D48. The previously retained bit3 bus request
  does not establish physical readback: that bit is struck out in the primary
  manual. This is the current evidence investigation, not an accepted reply.
- Only the startup logo has rendered; native keys, Home and a key-driven
  visible transition remain open. Captures stay outside the repository under
  `runs/live-unlocked-audio-20261102`. All changes remain uncommitted under the
  user's major-visible-milestone hold.

## Native audio task handoff and first timed interrupts — 2026-11-02

- CONFIRMED controlled continuation: the VLB masked echo completes while its
  physical bit3 remains unknown. The following12+8 halfword DSP-memory writes
  copy actual MCU RAM through the native helper at081A9C58; all300 guarded
  bridge writes complete. No DSP response or calibration result is provided.
- CONFIRMED: L1Audio reaches its native OR-consume/suspend event wait, yields
  through the real kernel and allows other tasks to dispatch. The native
  keypad worker is entered once. At62,988,645 admissions the observer has24
  confirmed task creations and14 validated dispatches. Native UI key callbacks
  remainzero, so worker entry does not establish an accepted key event.
- CONFIRMED primary and runtime correction: the handler intentionally issues
  both bitmap EOI at8002002C and binary EOI at80020044. The earlier assumption
  that the latter requires a currently active claim was DISPROVED. The binary
  command accepts only exact W32 codes0..31, clears that source's pending bit
  and matching active claim, and leaves sustained device levels untouched.
  A repeated valid EOI is legal. See [interrupt evidence](interrupt-routing-evidence.md).
- CONFIRMED: one CTIRQ1 and one CTIRQ2 pulse reach the native run. Static/raw
  evidence explains a CTIRQ1→AFE_Manager→audio-HISR→native-event-group wake
  path; this is not a synthetic host event or proof of DSP execution.
- The next actual stop is CALRCOUT H16 read80500404 at080EB3C0. The native code
  saves the unknown high lane to RAM45A08, so immediate register discard alone
  cannot justify a response. Its later consumers are under investigation.
- Review found and corrected two additional host-boundary bugs: functional
  byte reads could otherwise consume the MMIO callback ABI's stop-valuezero;
  they now require a complete actual ordinary-memory mapping before callbacks.
  A finite level interrupt could also be lost after a mid-allowance controller
  or CPU unmask. Post-store fencing and a temporary CPU-mask watcher preserve
  that eligibility, with real-CPU regressions at the exact unmask boundaries.
- A new cold run was cancelled without an acceptance result because the
  correctness watcher introduced Python work on every masked instruction.
  Native filtering is being investigated without relaxing the check. Only
  controlled continuation establishes the task/interrupt observations above.
  Home/new GUI and physical-key transition remain open; the commit hold remains.

## Cold verification through the initial calibration backup — 2026-11-02

- A fresh standard-build run, with the rebuilt native CPSR predicate, reaches
  62,988,741 admissions and124,812 program halfwords in62.0seconds. Capture:
  `runs/cold-unlocked-bfe-backup-20261102`. It reproduces the native task and
  keypad-worker progress, completes the guarded initial BFE backup, and stops
  on the next CALRCOUT read at080EBB2E. The earlier staged-build cold run
  separately reached the first backup boundary in61.68seconds. These are
  cold-run results; neither establishes Home or a UI key callback.
- CONFIRMED: the initial backup stores only known low13 control bits and opaque
  high3 lanes to45A08. CPU/functional/fetch guards preserve byte45A09 bitsE0 as
  unknown. Only a genuine known CPU overwrite releases the covered uncertainty.
  Diagnostic inspection is explicit. See [backup evidence](opaque-bfe-backup-evidence.md).
- The next native helper saves another unknown high lane to a stack temporary,
  performs a same-word mask update and restores it only to its read-only source
  register lanes. Its register-discard and persistent-stack handling are being
  investigated. Boot patch payload retained at500000B0/B6/B8 does not establish
  calibration measurements after a new request; those provenances are distinct.
- Integrated validation at this checkpoint:2553 configured OT-208 checks pass
  in252.71seconds, with original/unlocked/replay external inputs and no skips.
  Eleven subsequent native-CPU backup integration checks separately pass,
  including wide overlapping reads and instruction fetches. No commits are
  made under the user's major-visible-milestone hold.

## Calibration setup and a new MCU request — 2026-11-02

- A new cold run completes all three bounded CALRCOUT stack windows, reaching
  the H16 command7 store5000008A at080EBC20 after62,988,845 admissions. Capture:
  `runs/live-unlocked-cal-setup-20261102`,61.34seconds to that boundary. The
  stack's high3 lanes remain unknown after the short register guards release;
  two exact later stack reads rearm the guards. No frame beyond the logo or UI
  key callback is observed. See [setup evidence](opaque-bfe-setup-evidence.md).
- CONFIRMED: the command and following argument come from the external state0
  entry at08236D54, containing7/0. A narrow continuation captures that exact
  MCU request and lets the existing known-MCU shared-memory owner accept its
  following argument. It supplies no acknowledgement or measurement. The next
  callback's measurement consumers are distinct from old patch-upload words
  retained at the same addresses. See [calibration evidence](dsp-calibration-evidence.md).
- The following actual stop is H160100 at80200174,080EDCF4. The initial
  address-spacing hypothesis that this was EVTENA9 was DISPROVED by primary
  documentation and matching family definitions: it is14-bit REGBIAS /
  TQ_BIAS_CONT, resetzero. It adds an offset to selected event-position writes;
  it does not enable a receive engine or produce a measurement. The bounded
  bias latch is implemented and accepted natively.
- The next actual request is H16FFD0 at80200030,080EDCFC,62,989,203 admissions.
  This is BDLON0 with bias0100, giving position208; its following paired end
  position and receive-enable semantics are being investigated. Counter and
  CTIRQ positions are excluded from the bias. Undefined arithmetic wrapping
  remains diagnostic. No ADC, RF sample, DSP result or completion is inferred.
- Focused validation after setup wiring passes84 setup/backup/functional/AFE
  integration checks. Separate setup machine coverage passes9 cases, and the
  request-capture component passes48 cases including native command/argument
  stores. These checks do not replace the earlier2553-check full checkpoint.
  All work remains uncommitted under the user's hold.

## Nominal clocks, native queue exchange and debug consumers — 2026-11-02

- CONFIRMED primary clock correction: GPT prescale4 is nominal1kHz while the
  TDMA qbit clock is nominal1.0833MHz. The earlier32-admissions-per-tick and
  32-admissions-per-qbit profile conflated the domains. The active unlocked
  profile now explicitly uses34667 and32 respectively. Physical CPU rate,
  exact oscillator tap and phase remain UNKNOWN. Legacy captures retain their
  original settings. See [clock evidence](clock-domain-evidence.md).
- CONFIRMED cold M3 acceptance: a reset-to-runtime run creates24 native tasks,
  validates25 dispatches and observes one native L4-to-MMI FIFO exchange with
  matching four-word payload digests, zero native statuses and no evidence
  gaps. The message is09BA, a pre-power-on keypad drain, not09D2 or an accepted
  UI key event. The actual ring is empty; the decompiler's folded return1/key7
  hypothesis is DISPROVED. See [queue acceptance](queue-evidence.md#native-cold-run-acceptance).
- CONFIRMED controlled continuation: two guarded debug-cache reads A4/8A and
  the scalar58000172 discard complete. Cache bytesB9F6E/F andB9F76/7 remain
  logically unknown, combined byte mask303; no DSP value or acknowledgement
  is established. A nonzero representative may take four more instructions,
  so timing equivalence is not claimed. Full-function skipping is unsupported.
- CONFIRMED: the new native duration1FFF request at80200220/0819C6CA
  invalidates the prior boot seed's21C/224/228 outputs. A narrowly scoped
  request-shadow echo of the already MCU-authored control1 permits the native
  WO-control RMW and start request to return. Fresh status/result/IRQ remain
  UNKNOWN. See [slow-clock boundary](slow-clock-evidence.md).
- The continuation then accepts the documented RTC_CII_EN configuration1 at
  08160F76. No RTC time or interrupt is generated. It reaches the essential
  DSP measurement readB0 at080EB408,63,148,617 admissions. The historical boot
  patch values atB0/B6/B8 do not establish calibration outputs.

## Approved virtual calibration failure and guarded cleanup — 2026-11-02

- The user explicitly approved the prepared virtual failure inputs7FFF/0/0
  at the three exact native state1 consumers. The active unlocked profile
  selects`calibration_policy=virtual-failure`; default/strict profiles do not.
  These are deliberate out-of-range test inputs, not physical measurements,
  a recovered DSP error or successful calibration. Other outputs stay strict.
- CONFIRMED controlled continuation: all three ordered reads execute in the
  actual cold-created machine and native code selects its failure branch.
  The next stop is saved-RAM45A08 at080EB4AE,63,148,671 admissions. CALRCOUT
  high3 lanes remain unknown and guarded. A subsequent bounded restore proof
  admits only that exact read and its80500404 read-only echo, validates both
  write callbacks and the native known-register clobber, and preserves the
  unknown RAM maskE000. All eight raw high-lane variants converge;108 related
  component and machine-integration checks pass. See [restore evidence](bfe-failure-restore-evidence.md).
- CONFIRMED controlled continuation after that restore: native state becomes12
  and returns. Before its next callback can run cleanup, the independent frame
  control consumer at08197418 reaches a hard assertion at0819748A: the actually
  MCU-written marker50000232 remains1, while the native guardB9E36 bit0 is0.
  The consumer accepts0 or1234, but neither value has a current DSP producer.
  At63,148,764 admissions the assertion arguments identify`m12160.c`, line3912.
  No assertion is skipped, marker changed or guard bit forced. This boundary
  is not evidence that the virtual calibration failure itself caused a crash.
- A fresh reset run independently confirms all preceding nominal-clock,
  debug-cache/scalar, slow-clock request, RTC configuration and virtual-failure
  slices through the still-strict restore read at63,148,670 admissions. Capture:
  `runs/cold-unlocked-virtual-failure-20261102`. A complete source run with the
  newly wired restore now confirms its actual RO echo and known-register
  clobber from reset: capture`runs/cold-unlocked-failure-restore-20261102`,
  63,148,761 admissions in133.43seconds,24 task creations,36 validated
  dispatches, accepted M3,124,812 program halfwords and unknown RAM maskE000.
  It reaches the same unmodified frame-control assertion. Only one frame and
  zero native UI key callbacks are recorded. Hot runs are not substituted for
  this cold acceptance.
- CONFIRMED ordinary-RAM evidence: native UEM timerID3 exists with callback
  080BB449, argument3 and native duration118, derived from595 by the actual
  scheduler conversion. The callback can eventually produce09D2. Absence of
  that message does not establish a radio-readiness condition. The earlier
  GPT-expiration-only timing interpretation is insufficient; the exact native
  event-scheduler clock link remains under investigation.
- Only the authentic startup logo has rendered. Home, native UI key callbacks
  and a physical host key causing a visible transition remain OPEN. The current
  capture is`runs/cold-unlocked-debug-windows-20261102`; hot additions are
  controlled continuation evidence pending a new complete cold verification.
  No staging or commits occur under the user's major-visible-milestone hold.

## Approved frame-control input and actual diagnostic reuse — 2026-11-02

- The user explicitly approved the prepared virtual frame-control input.
  The active unlocked profile selects`frame_control_policy=virtual-input`;
  default profiles remain strict. This is a deliberate accepted test value1234
  at the exact native consumer, not recovered DSP completion or an algorithm.
- CONFIRMED cold run:`runs/cold-unlocked-frame-input-20261102` reaches the
  guarded read at0819741E, issues exactly one virtual input, and takes the
  original native benign branch. Its recorded MCU word remains fully known1;
  unknown CALRCOUT RAM bitsE000 remain guarded. No assertion instruction, guest
  return, context bypass bit, timer or message is patched.
- The next actual stop is repeated A4 read500000A4 at080ED3F6,63,149,478
  admissions after136.74seconds. This visit's R1 isB9F68, not0; SP is40005C54,
  and the saved native returns still match4000182B/0819A267. Known next cache
  B9F70 is40, matching the retained MCU APB value40. The prior prepared short
  reuse proof requiring R1=0 is therefore insufficient for this arrival.
- CONFIRMED raw follow-up: after the known APB/cache comparison, equality
  jumps to080ED430 and the next H16 load at080ED432 replaces R1 with the
  genuinely MCU-authored58000032 word0. A bounded A4 extension through gate
  080ED434 is being proved. R1 is not forced to0 by the emulator; native code
  must execute that known load. Cache uncertainty remains303, and other
  consumers remain diagnostic.
- CONFIRMED controlled continuation: the extended A4 gate executes the actual
  known58000032 load and verifies R1=0 at080ED434. The repeated command-cache
  tail then completes, preserving unknown mask303. The separate scalar172
  read is the next stop at63,149,523 admissions. Its independently proved
  repeat option then completes another actual eight-instruction discard.
- The next actual boundary is H16 read500000A4 at copied PC40002D00,
  63,310,507 admissions. Raw code preserves low11 bits, replaces high5 from
  native byteBB444=0, echoes the word at40002D0E, then overwrites R0 and flags
  from the genuinely known58000042 word0. Supporting original Csub27F2C4
  lines600646–600663 agrees. This is a masked control echo, not a calibration
  result. A bounded echo proof and persistent partial-word metadata are being
  implemented; generic A4 reads remain diagnostic.
- At this checkpoint the native kernel clock remains1 and UEM timer remaining
  count117. Repeated observer arrival does not by itself prove a new TDMA frame
  or another timer tick. The display still contains only the startup logo and
  native UI key callbacks remainzero. Home and visible key transition are OPEN.
  All work remains uncommitted under the user's major-visible-milestone hold.

## Masked DSP echo and auxiliary ADC selection — 2026-11-02

- CONFIRMED controlled continuation: the exact masked A4 echo at40002D00
  completes both store observations and its native known-register/flags clobber.
  Only high maskF800 becomes known from MCU field0; low07FF remains unknown in
  the reserved shared word. It is not inserted as fully known SHERIF data.
  Generic A4 reads still stop. The new guard has66 configured component checks,
  including4,096 native unknown-lane executions; separate real-machine fixture
  coverage verifies the same routing and persistent uncertainty.
- The next actual read is AUXADC_CON0 at80270000/08108B66,63,471,359 admissions.
  Native descriptor1049C selects hardware channel6. The documented reset/control
  slice preserves existing CON3=0B98 and captures native CON0 request40. It
  supplies no sample, conversion, automatic clear, busy/idle reply or IRQ.
- The following actual stop is another CON0 read at the same PC,63,472,374
  admissions, descriptor104B4 selecting channel0. This is another native channel
  configuration RMW, not yet a sample consumer. The initial conservative model
  rejects post-request controls; a causal pre-trigger extension is being checked.
- CONFIRMED current timing: AUX enables3, active positions2323/4675 for events
  0/1, counter3511 and phase22 at the second read. Last matching event1 was at
  63,349,600 admissions; the next scheduled matching event under these settings
  is63,509,600. No event1 lies between the first request and second control read.
  AUXEV0 is dedicated to SYN7/DAT7 and CON2 remains0. The legacy startup event1
  position0 cannot be reused for this interval; that hypothesis is DISPROVED by
  the active positions and actual event records. No ADC value is inferred.
- The native kernel clock is now4 and the pending UEM count113. Only the logo
  remains rendered, with no accepted UI key callback. No commits or staging
  occur while Home and the physical-key visible-transition milestones remain open.

- CONFIRMED fresh source run:`runs/cold-unlocked-pretrigger-adc-20261102`
  reaches63,631,177 admissions in122.51seconds,69 validated native task
  dispatches and the actual CON0 sample-consumption poll at08108C3A. All
  preceding repeated-cache/scalar and masked-echo behavior is now cold-verified.
  The approved frame input is issued once; five actual marker1 stores are
  passively observed, without enabling repeated inputs or fabricating events.
- CONFIRMED ADC causality: the first native CON0 write is at63,471,364
  admissions, with event1 count393 and active comparator4675. The CPU reads0
  then40 and writes40 then41. The existing TDMA model emits the actual event1
  at63,509,600, with selected mask41. The later poll is diagnostic because
  conversion/result/automatic-clear behavior is still UNKNOWN. Timing history
  remains valid; this is a real post-trigger dependency, not a lost callback.
- At this cold stop, kernel clock5, UEM remaining113,124,812 program halfwords,
  one rendered logo and zero accepted UI key callbacks are recorded. No analog
  sample, successful calibration, new UI frame or physical-key transition is
  claimed. Home remains OPEN and the commit hold remains in force.

## Approved virtual analog inputs and native IDLE — 2026-11-02

- EMULATOR POLICY, explicitly approved: the active profile supplies raw684/294
  only for requested channels6/0 after an actual AUXEV1 timing event. Strict
  defaults and unknown channels remain diagnostic. Physical ADC accuracy and
  SAR latency are UNKNOWN. This does not supply RF calibration results.
- CONFIRMED fresh source run: external capture
  `runs/cold-unlocked-virtual-battery-20261102` reaches69,920,761 admissions,
  183 validated task dispatches and125,598 native flash program halfwords.
  Three request epochs complete with six actual sample reads. Native averages,
  conversions, brackets and L1 consumption evidence are recorded in
  [ADC descriptor evidence](adc-descriptor-evidence.md). Only one startup logo
  and zero accepted UI key callbacks are recorded; Home remains OPEN.
- The first new native IDLE stop is W32 DMA_GLBSTA at80030000/40000E9A.
  CONFIRMED documented reset RUN/IT fields are0, and the model accepts no DMA
  starts. The narrow [DMA idle owner](dma-idle-evidence.md) supplies that exact
  status; transfers, other channel registers and completions remain diagnostic.
- Controlled continuation next reads H16 MCUCLK_CON80000118/40000EBA. Native
  configuration0303 was already authored. Exact prior-write readback passes
  the native comparison without a seeded reset or clock/lock acknowledgement.
  Reset0303 and0343 hypotheses are DISPROVED: the selected primary fields
  describe0383. See [clock control evidence](clock-control-evidence.md).
- At69,920,790 admissions the next native read is H16 reserved24000000 at
  copied IDLE40000ED0. Family source explicitly describes this as a
  nonexistent-address EMI-drain/cache-bypass dummy read before clock switching:
  STRONG INFERENCE for this build. It is not an established RAM/flash alias.
  The actual sequence stores known1 to unrelated ordinary SRAM40006130,
  discards the unknown scalar with MOVS0 and enters the clock helper. All65,536
  possible read values converge after those three native instructions.
- The guarded continuation requires coherent memory, a fresh native DMA idle
  read, NOR ARRAY mode, equal accepted/completed flash operations and no pending
  mapped restorations. It validates the real native store and clobber, keeps
  the rest of the page diagnostic and creates no ordinary-memory alias.
  Physical bus data, cache behavior and EMI latency remain UNKNOWN.
- The next actual W32 read80010000/40001494 consumes prior native EMI timing
  control. Exact00/08 prior-write readback allows native SRAM saving and clock
  reconfiguration. At69,920,868 admissions the firmware writes H16 value3 to
  SLEEP_CON80000114/40000F10. This CPU/AHB sleep request is the current boundary;
  it is not silently treated as a passive write. No new GUI frame or accepted
  physical key event is claimed. The user-directed commit hold remains active.

- CONFIRMED controlled continuation: the native sleep3 store commits at its
  first post-store boundary, with CPU I/F masked. The CPU then admits no
  instructions while existing GPT/TDMA deadlines advance87,323 device ticks.
  The actual TDMA hardware-line1 request becomes eligible at device70,008,192;
  it wakes the CPU without acknowledging the controller or injecting an IRQ.
  Native RestoreIRQ and ordinary exception entry execute afterward.
- Device time is now explicitly separate from admissions:
  `device_clock = instruction_admissions + sleep_elapsed_ticks`. Awake timing
  ratios remain unchanged; the sleep offset advances only to existing modeled
  device deadlines. This virtual policy is not physical CPU frequency or sleep
  latency calibration. A queued host contact is published before waiting for
  a later timer event. Strict profiles do not acquire this sleep policy.
- At69,920,908 admissions/device70,008,231, the native IRQ clock-recovery
  helper reads H16 reserved24000000 at40000F7E. Its next instruction MOVS3
  discards the scalar before the clock veneer. RAM40006130 is now native3,
  SP400053E4, LR40000DAC and CPSRB2. The first fence guard correctly rejects
  this different caller. A separate recovery proof is required. SLEEP_CON's
  retained request shadow remains3 here: no native read/clear has occurred
  yet, and no physical WO-register readback or automatic clear is inferred.

- CONFIRMED fresh source verification: external
  `runs/cold-unlocked-native-sleep-20261102` reaches the same recovery read at
  69,920,903 CPU admissions/device70,008,231 in166.98seconds. It completes the
  first EMI fence and one actual sleep/wake interval of87,328 device ticks,
  waking on TDMA line1 at70,008,192. The five-admission difference from the hot
  run is attributable to the earlier diagnostic retries; no guest state is
  reconstructed for this run. Kernel clock44/UEM remaining74,183 validated
  dispatches,125,598 program halfwords, one logo and zero UI keys are recorded.
  This cold checkpoint verifies the source through the sleep/wake boundary;
  it does not yet verify a recovery-fence implementation or later GUI behavior.

- Controlled continuation accepts the separate recovery fence, executes the
  native clock restoration and later native SLEEP_CON clear0. The next IDLE
  fence carries R3=3, disproving the assumption that prologue34 is invariant:
  the loop skips the prologue and carries its actual elapsed-qbit count. The
  guard now captures and preserves that known CPU value; source, frame, fresh
  DMA-read and bus-quiescence checks remain unchanged. The focused regression
  group passes84 checks, with the earlier exhaustive case excluded from rerun.
- Further native continuation completes186 sleep/wake intervals and reaches
  kernel clock120. A read-only external observer confirms the pending UEM timer
  expiry, native3049 timeout construction/handling, the power callback/report,
  actual NVRAM startup1F7D send and1F7E confirmation construction/send. The
  confirmation's captured result byte is0. No firmware timer, queue or task
  state is patched. The L4 confirmation handler and MMI09D2/UI path have not
  yet been observed; their earlier static causal map is not runtime acceptance.
- The actual stop is a new native parameter-copy store to68217F2C at081A9C68,
  70,548,933 admissions/device82,074,013. Its source is ordinary RAM45C14,
  with low-RAM frame SP2802C and direct saved return080F125B. The earlier
  one-time copy used sourceEC96 and a different SRAM caller frame. Rewinding
  its indices would erase evidence and admit an unsupported caller; a separate
  bounded native reload contract is being investigated. This is MCU-authored
  output, not a DSP result. The screen remains the startup logo, UI keys0 and
  the commit hold stays active.

- The distinct runtime12 copy is now guarded by its actual MED caller chain,
  RAM45C14 source, null secondary source and ordered H16 writes. It preserves
  the initial300-write proof and captures12 new outputs separately;141 related
  checks pass. Actual continuation completes all12 with source digest
  `a9b4bf57cc42c7af67a9e3a3cf013019454bd0dab8dbdf1923d0a50b5975c9f0`.
- At70,549,420 admissions the next actual store is the first of two45-word
  audio-coefficient copies at081854FC/68107E94. Sources6248E/626AA derive from
  native pointer[8330]=62374 and the native input/output index0 fields. Their
 90-byte payloads exactly match the external STUDYPARA tables at083F8334/
  083F8550. This confirms MCU input provenance, not DSP processing. The native
  MED frame SP27FF4 and saved return0819CD1F differ from the initial copy's
  caller. A separate runtime output owner is being implemented; reads/results
  remain diagnostic. The logo, zero UI keys and open Home milestone persist.

- Both runtime45-word blocks now complete through their own guarded owner.
  The following native VLB read has only bit3 unknown: permitted values0/8
  converge to MCU request8 through the actual OR8. The guarded native store
  and independent global observation complete; AFE keeps knownFFF7/unknown8,
  records request2 and still rejects generic readback. No physical audio,
  filter completion or DSP result is supplied. Separate owner/native/gate
  checks cover this path, including unrelated-MMIO preflight rejection.
- CONFIRMED fresh source run `runs/cold-unlocked-runtime-audio-20261102`
  reaches73,969,503 admissions/device85,494,585 in145.74seconds. It verifies
  the new runtime12, runtime90 and VLB-set guards from reset,186 native sleep/
  wake intervals,456 validated dispatches and125,598 native program halfwords.
  Two native L4-to-MMI transfers match without queue gaps. Read-only probes
  observe actual L4 NVRAM confirmation success,09D2 send and MMI31EFC/2EBA0
  arrivals. The display still has one logo and zero accepted UI key callbacks;
  arrival at those routines does not establish Home.
- The new essential stop is SecSi logical offset0A/native byte10A at00002A88.
  Native080D2D0C explicitly requests device1/offset10/length1. With the actual
  eight-byte input55400A0A0A000000, byte0 selects a native assertion and every
  nonzero byte selects normal return. An isolated native256-value differential
  confirms these branches; it supplies no actual OTP value to the emulator.
- The existing native default's SVN87 at082321B6+8 does not establish this
  separate marker. The adjacent byte4D starts another BARCODE default and must
  not be appended. Those proposed bindings are DISPROVED. No authentic10A
  datum is present in the supplied inputs. A one-byte virtualFF input is being
  prepared as a default-off policy for review; it is not inferred erased data,
  physical provisioning or a blanket security-sector fill. It remains disabled
  pending explicit approval under the user's no-invented-outputs instruction.

- The user subsequently approved that exact virtualFF marker. The active profile
  now explicitly selects `otp_marker_policy=virtual-unprovisioned`; intrinsic
  defaults remain strict. The guarded input is issued once in controlled
  continuation, the firmware takes its existing normal branch and exits SecSi
  through its own commands. No identity window, ordinary flash bytes or native
  assertion is changed. Physical marker data and its meaning remain UNKNOWN.
- The next stop is the generic poll watchdog at83,496,502 admissions/device
  95,021,584, reading CON0=40 at08108C3A for the10,001st repeated poll. This is
  not evidence of a failed ADC model: the actual request began at device
  94,895,163/TQ473 with AUXEV1 count590, position4675 and enable3. At the stop,
  TQ4424/phase16 still precedes the next genuine event at95,029,600 by8,016
  device ticks. The fixed repeat threshold therefore expires within a legal
  bounded wait. The already approved raw sample policy needs no new output;
  a narrow deadline-aware watchdog correction is being implemented. Home and
  native key acceptance remain OPEN, and no commits are made.

- The bounded watchdog correction leaves the poll count intact and permits
  2,672 further reads only before the fixed deadline. The real AUXEV1 event at
  device95,029,600 completes epoch5, and native code reads the approved raw684.
  Five epochs/eight samples are now verified. The generic unrelated poll still
  stops at10,001 in regression coverage; no new hardware value is supplied.
- At84,397,233 admissions/device95,922,315, the next actual write is H16 zero
  to80140010 at080F6EB4. CONFIRMED primary Table5/section3.9.1 identify the
  16-bit SIM interface and SIM_IRQEN R/W fields, reset0. The new owner accepts
  that exact interrupt-disable latch; it supplies no card presence, status,
  ATR, clock completion or protocol reply. Forty-six checks include the actual
  native store. Controlled continuation next reaches DMA channel5 START0 at
  80030518/08187C48,84,397,241 admissions. A quiet stop/ack contract is being
  checked; nonzero DMA starts, status replies and transfers remain unsupported.

- The documented quiet DMA channel5 sequence now accepts only W32 START0 then
  ACKINT8000, with no accepted transfer start or manufactured completion.
  Native continuation executes both writes and then authors SIM_BRR05D1.
  Primary fields decode this as ETU372/SIMCLK selector1; the model retains only
  that known MCU configuration. Next, native SIM_CONF reset0/BIC80/write0
  executes under documented R/W reset fields. Nonzero configuration and
  card/status/clock responses remain diagnostic.
- The next historical stop is WTIME80140048=09D4 at0822C09A,84,397,289 admissions.
  Its count is a native configuration request, not evidence for counter-start
  or timeout-completion timing. The upcoming STS read cannot use a reset0
  assumption: visual primary table98 has dashes for all status resets. Its
  raw result is overwritten by a known CONF load, so an exact discarded-read
  proof is being prepared while generic physical status stays UNKNOWN.
- Broader configured regression completed4,380 passes,0 failures and4 skips
  in698.27seconds. All three original/unlocked/replay external inputs were
  configured; no firmware-input checks skipped. The four skips are optional
  native dispatcher/CPSR feature checks. External reports/test list are under
  `research/regressions/20261102-approved-marker/`. Later DMA, ADC watchdog and
  SIM additions also have their own focused checks; this is not a repeated full
  suite claim for files added after collection. The commit hold remains active.

- CONFIRMED subsequent controlled SIM continuation: native WTIME09D4 is
  retained as configuration only. The exact first STS read0822C0A4 is followed
  by a genuinely known CONF0 load; its scalar and unchanged flags converge
  without a guest store for all65,536 possible values. Its guarded acceptance
  does not establish a physical reset/status word or generic R/C behavior.
  The native CONF80 write then records only a timeout-enable request; counter
  start, gating, elapsed time and completion remain UNIMPLEMENTED.
- Actual native COUNT1 flush, retry RMW0303→0301→0101, CONF3 handshake/TOUT-
  disable request, second COUNT1 flush and TIDE argument2→encoded1 complete.
  The earlier masked CONT read0817EE8A consumes only documented reset RW bits
  SIMON/CSTOP and discards unknown WRST/reserved lanes through LSLS31. It
  selects the native skip-deactivation branch; it does not activate a card.
  Configuration and output-request retention generate no ATR, received data,
  retry/error response, stopped-counter acknowledgement or IRQ.
- CONFIRMED IRQEN0122 arrives at0817EE4A after84,397,605 admissions. Cumulative
  accepted control-output history becomes3; accepted CONT/RX producers stay0.
  The modeled eligible subset0122/value0 follows the genuine first R/C strobe,
  inactive producer history and known-empty FIFO. Its RX/ATR producer-gating
  premise is STRONG INFERENCE for the inactive virtual model, not a physical
  card/pin observation. Unknown status lanesFEDD remain unknown and generic
  STS reads remain diagnostic. The historical top-level zero-disable writer
  remains080F6EB4; the separate nested IRQ-mask writer is0817EE4A.
- CONFIRMED the second guarded STS read0817EE4C completes the native
  ADDS R0,R5 replacement through0817EE50. The authoritative read-strobe epoch
  advances1→2; subset0122/value0 and unknownFEDD are unchanged, while physical
  full-status known mask remains0. No status20, IRQ or card input is issued.
  The external native regression covers all65,536 scalar values and flags;
  [second-status evidence](opaque-sim-second-status-evidence.md) records the
  exact caller, frame, owner history and live-code guards.
- Last strict controlled boundary: essential H16 CONT80140000 read0817EE62 at
  84,397,619 CPU admissions/device95,922,701, with126,650 native program
  halfwords. Unlike the earlier masked read, its OR1/store preserves unknown
  WRST bit2: words0/4 author commands1/5. A reset-field proof cannot resolve
  that write-only readback. At that capture the prepared
  [virtual no-ATR candidate](virtual-sim-no-atr-candidate.md) was unapproved
  and no live input was selected. Isolated virtual-input tests and offline
  preflight were not runtime card activation or timeout acceptance. The screen
  remained one startup logo, native UI key callbacks0.
- These SIM advances are controlled continuations of the external
  cold-unlocked-runtime-audio-20261102 source run, whose clean-reset acceptance
  ended at the earlier OTP marker. They do not claim a fresh source-cold run
  through the latest SIM edits. No assertion, task, queue or firmware bytes
  are patched, and the user-directed commit hold remains in effect.
- The user subsequently approved that exact virtual SIM test policy: one
  scoped CONT WO/reserved read0 at0817EE62, the verified actual native cold1
  store, and one delayed virtual no-ATR20 input at0822B8E6. The active profile
  explicitly selects sim_policy=virtual-no-atr; intrinsic defaults remain
  strict. The fixed175,000-cycle delay is emulator policy, not a recovered
  chip ATRERR formula. Physical status/card presence, ATR bytes and later
  deactivation/SIMOFF completion remain UNKNOWN/unsupported. At approval,
  enabled-source acceptance remained pending; approval alone did not establish
  native consumer or GUI arrival. The older strict capture remains historical
  evidence and is not relabelled as an enabled cold run.
- Raw lookahead only: the cold helper's EE68 return reaches0817F238. The
  worker then arms its native timer through080D89BC and waits at0817F256;
  its intervening instructions contain no direct SIM access. After that wait,
  the next direct accesses are CONT80140000/0817F272,
  FIFO_COUNT80140034/0817F276 and CONF80140004/0817F27E. The initial static
  label of F276 as STS is DISPROVED: literal0817F398 is80140020, plus14
  addresses FIFO_COUNT. Those later diagnostic operands enter a native varargs
  call and are not automatically unused scalars; their read values are not
  covered by the approved candidate. Any deactivation/SIMOFF path remains a
  separate unsupported contract until actual arrival and evidence.
- CONFIRMED fresh source run: external cold-unlocked-virtual-sim-20261102
  completes the selected policy from reset. The verified native post-store
  boundary starts at device95,922,686; assertion occurs exactly at the chosen
  deadline97,789,353 through native logical4→hardware3. The registered native
  SIM DRIVERHISR consumes20/withdraws the virtual level at97,790,383. The
  snapshot records one virtual event, one input and no pending virtual IRQ.
  Physical status known mask remains0; these are explicit test-policy inputs,
  not a physical card-presence or recovered timeout result.
- Actual unchanged firmware writes status20 at67D24/resultFD at67CC8, sets
  its native event and resumes SIM TASK24860. The fresh strict stop is the
  next full CONT read0817F272 at86,266,104 CPU admissions/device97,791,186,
  SP246E4, with126,913 native program halfwords and685 validated dispatches.
  The immutable sim-native-failure-checkpoint subdirectory preserves this
  boundary; [SIM test evidence](virtual-sim-no-atr-candidate.md#fresh-enabled-native-acceptance)
  lists the four capture hashes. Any following model upgrades are controlled
  continuations and are not part of this cold acceptance. There is still one
  startup-logo frame and zero native UI key callbacks. Home, physical-key
  transition and deactivation/SIMOFF completion remain OPEN/unsupported;
  no further SIM outputs are authorized by this one-event acceptance.
- CONFIRMED later source-cold run: external
  cold-unlocked-sim-diagnostics-20261102/masked-probe-checkpoint completes the
  same native single-failure path plus the bounded diagnostic logger window,
  reaching masked CONT read0817EE8A at86,266,229 CPU admissions/device97,791,311.
  Its12 diagnostic unknown stack bytes remain guarded and none are released.
  A fresh source run through the diagnostic guard does not yet establish
  execution of the newer post-failure probe.
- CONFIRMED controlled continuation: the separate post-failure probe admits
  only STRONG INFERENCE written RW mask3/value1. Actual LDRH/LSLS31 kills
  unknownFFFC and validates R0=80000000/N1/Z0/C0,V preserved atEE8E, then native
  BPL falls through. Four admissions reach the essential full-word CONT read
  at0817EE90,86,266,233 CPU/device97,791,315,SP246BC,CPSR80000033. The
  authoritative SIM state and all12 prior unknown bytes remain unchanged.
  No full RMW output, deactivation or SIMOFF value is supplied or approved.
- The immutable essential-deactivation-checkpoint diagnostic SHA256 is
  3112e195c6c5706437dcce2c9bf4501c915d06c44cee2ceea3a7d6725e766502.
  [Probe evidence](opaque-sim-deactivation-probe-evidence.md) separates this
  controlled acceptance from the source-cold EE8A boundary. Source now wires
  the default-off standalone probe only under the approved explicit SIM
  profile; that wiring awaits later cold verification. Native programs remain
  126,913, rendered frames1/startup logo, UI key callbacks0. Home and key
  transition remain OPEN and the commit hold remains active.
- The user subsequently approved the prepared first virtual SIM shutdown test
  policy. The active profile explicitly selects
  sim_shutdown_policy=virtual-completion; intrinsic defaults remain strict.
  This covers only exact CONT read1 conventions atEE90/EEB4, verified native
  output1/IRQEN40/CONT0 ordering and one delayed virtualSIMOFF40 input at the
  registered native consumer. The chosen8,000-tick delay is emulator policy,
  not recovered electrical completion timing. Approval and isolated tests alone
  are not actual completion acceptance.
  The earlier essential-deactivation-checkpoint remains historical. Cleanup,
  retries, other SIM/card outputs and Home/key acceptance remain open/strict.
- CONFIRMED the enabled shutdown source-cold run reaches its IRQ40 writer at
  EEB2 with actual native LR40003E29/IP40003D8D/R3FFFFFFF8. The earlier
  isolated fixture's assumed LR_EEB1 is DISPROVED: copied event-clear code
  BLXes IRQ restoration at40003E24 and returns through POP-PC instructions
  without restoring caller-saved LR. The corrected guard verifies this exact
  return context and bounded ROM/SRAM code copies; it rejects the old seed.
  Source-cold acceptance ends at that original guard failure. A metadata-only
  adapter-class update then permits controlled continuation to actual H16
  COUNT1 write80140034 at0817EEFC, CPU86,276,175/device97,801,257. No guest
  registers, RAM, queues or code are patched. The immutable
  cold-unlocked-sim-shutdown-20261102/cleanup-write-checkpoint diagnostic SHA256
  is230e122a75c0a13d167d0388eff77a3a31e4c41cebf08caeed6d812cfc14d5ce.
- CONFIRMED the first native CONT0 gate starts the approved virtual shutdown
  epoch at97,791,433. Its mapped logical4/hardware3 IRQ asserts exactly at
  deadline97,799,433. The real SIM HISR consumes the sole virtual40 word and
  withdraws the IRQ at97,800,463; native result3/status40 and the real event
  path resume the SIM task. The next COUNT1 cleanup write is unsupported at
  this capture. Four diagnostic unknown bytes remain protected; eight were
  released only by native known overwrites. There are687 validated dispatches,
  126,913 native NOR programs, one startup logo and zero UI-key callbacks.
  This controlled completion does not establish physical SIM timing, repeated
  epochs, Home or a physical-key transition. See
  [shutdown evidence](virtual-sim-deactivation-candidate.md).

### Clean-source verification through the second activation, 2026-11-02

- CONFIRMED: the independent external source run
  `cold-unlocked-sim-retry-boundary-20261102/second-activation-checkpoint`
  executes from reset through the first approved no-response input, first
  approved shutdown completion, native FIFO cleanup and native retry
  configuration. No host-model replacement or guest-state modification was
  used in this run. It supersedes the earlier controlled-only acceptance scope
  above; the earlier failures and disproved return-address assumptions remain
  evidence.
- The next essential access is the second activation's full H16 CONT read at
  `0817EE62`, CPU admissions86,276,372/device ticks97,801,454. There are126,913
  native NOR halfword programs,24 task creations and687 validated dispatches.
  The first virtual activation and shutdown owners have retired. The passive
  retry ledger records its actual native parameter stores and discarded-status
  strobe; it has supplied no further response, card byte or completion.
- CONFIRMED: four earlier diagnostic unknown bytes remain protected at
  `246F4/246F5/246F8/246F9`. Their retained numeric representatives do not make
  them functional input. There is still exactly one native startup-logo frame
  and zero native UI key callbacks. Home and physical-key transition remain
  OPEN.
- Immutable capture SHA256 values: diagnostic
  `9197a3a3dd80cc3aa27fa4e1994acca84b32c782bf1b0be267b247efc935ce1f`;
  low RAM `2f7879add32f4dcf11f7da547bd8dd36897a268e525a9e9b3a2b48605df1e763`;
  SRAM `fc6416f153827dc977367f1858f24c9ccf12876e6844d3420d1cffe3b890a1e7`;
  trace `1ce9f35dde257487ced77fc88ca4445c2d4849ea47dd4a566d27f014c920ff4c`.
- UNKNOWN: physical SIM presence, write-only command readback and electrical
  timing. At this capture the bounded proposal for the remaining three initial
  attempts was unapproved and disabled. The existing first-event approvals did
  not enable those additional outputs.
- The user subsequently approved the exact bounded three-attempt extension.
  The active unlocked profile explicitly selects
  `sim_retry_policy=virtual-no-response`; intrinsic defaults remain strict.
  Each virtual20/40 input requires a fresh native ACT/OFF request, separate
  deadline and native result/cleanup. This supplies no card byte or fourth
  additional attempt. Approval and isolated tests do not establish enabled
  whole-phone acceptance, Home or host-key transition. The major-milestone
  commit hold remains active.

### First bounded retry accepted; second-worker assumption disproved

- CONFIRMED clean-source acceptance with the approved bounded policy: the first
  additional activation/no-response/shutdown/cleanup completes. ACT starts at
  device97,801,456 with virtual failure deadline99,668,123. Its native OFF gate
  starts at99,670,202 with completion deadline99,678,202. The real handlers
  consume each input once and native cleanup retires the epoch. Native code
  then executes the second worker's COUNT flush and retained-zero control probe.
- The clean-source run stops at native RETRY H16 store`0100` at`0817EE30`,
  CPU88,155,260/device99,680,342, after a real retained`0101` read at`0817EE2A`.
  It still has126,913 native flash programs, one startup-logo frame and zero
  native UI key callbacks. The native selector bytes are`1/2/2`; global`67CFB`
  is now0. Local stack counter`SP+30` remains1 and is a different variable.
- DISPROVED: all remaining workers preserve global retry/ACK selector1 and
  therefore use CONF`43/43/03` with RETRY`0101`. Raw `0817EDE0` reads`67CFB` and
  takes `EE2A/EE30/EE36` when it is0. Native R1 is`40`; the two real halfword
  stores clear RX then TX limits (`0101→0100→0000`). The predicted native
  configuration sequence is corrected to`43/40/00`, with last two retry limits0.
  Later parameter writes remain predictions until actual acceptance.
- Supporting original-image C was searched and matched as`sub_22B7B8`: it
  explicitly tests`*(&loc_67CFA+1)==1`, adds ACK3 only in that branch and clears
  retry fields otherwise. It collapses the alternate clear into one expression;
  the actual unlocked binary performs two distinct H16 writes. Runtime/binary
  access widths and ordering remain authoritative. No new virtual output is
  needed to retain those known native parameter stores.
- Immutable external capture:
  `cold-unlocked-sim-bounded-retries-20261102/second-worker-retry-write-checkpoint`.
  SHA256 diagnostic`b087586cb080f33828ca0c8fef44103ebe10134675a54542ff14503274879a80`,
  low RAM`c98bc404ee91572c1cbeaaffa25fdf975572fd25ce2d3cf157166349a27ec7b6`,
  SRAM`7698042dada9ef7e0a0a0a13e88ab417a2096983ee8c2db46a7bb1752f48d5be`,
  trace`1ea0993058a5a19e13c0159ccfeb83f1a427906de5ad0b1f582865841195f18f`.
  Subsequent model upgrades must be labelled controlled continuation; this
  clean acceptance ends at the guard failure above. Home/key milestones and
  the commit hold remain open.

### Corrected clean launch reaches MMI FM initialization

- CONFIRMED independent source launch
  `cold-unlocked-corrected-retries-gpio-20261102/clean-gpio46-checkpoint`
  verifies the corrected native second-worker branch from reset. It reaches
  GPIO DIN3 H16 read`80120120` at`080E35FC`, CPU88,343,732/device99,868,814.
  The first additional SIM attempt is retired and the second has issued its
  actual ACT request and is waiting for its approved virtual deadline. Full
  three-attempt completion remains unaccepted because this separate task stops.
- The current task is CONFIRMED MMI: TCB29490/nameMMI/entry08031D99 and
  stack28490+1000. The early L1 label inferred from the stack range alone is
  DISPROVED. The native saved caller chain follows the09D2 power-on handler
  into its QN8025 FM-driver startup routine. Physical tuner identity/presence
  remains UNKNOWN. See [GPIO46 evidence](gpio46-serial-evidence.md).
- CONFIRMED essential use: the GPIO helper extracts pin46 from bit14, then
  the caller natively stores it atB7AA9. Aliased raw loads compare that byte
  with0 and select serial acknowledgment or failure. The absence of a named C
  reader is DISPROVED as a dead-data argument. Primary DIN3 reset isX, and the
  configured output latch cannot establish the released input's value.
- The source run preserves126,913 native NOR programs, one startup-logo frame
  and zero native UI key callbacks. FM input remains strict. A prepared
  virtual non-acknowledgment policy is disabled pending separate approval;
  it supplies no tuner data, successful radio initialization or physical
  calibration result. Home and physical-key transition remain OPEN.
- Immutable SHA256: diagnostic
  `bb769812bd5d9fd4dd3155ecdee00845ace369e44ba50734eee8935ecd6f1462`;
  low RAM`941aa4a3ae713a1b3a9d63e748ec2a2500e4ca1ffe97b4746dc47e9610c3fa0c`;
  SRAM`0ef3f1e2b9f71b8c04aa26e839e3f9caa187342c8be59dfac36b3481a6bf1e9a`;
  trace`d9eb8c198dd2024a4ebedc3aa935cb41a4e777d438b53049953e8ee057a8d281`.
  Earlier model-upgraded GPIO captures remain controlled continuations; this
  independent source run verifies their corrected branch without hot upgrades.

### Native SIM completion and twelve FM commands

- CONFIRMED controlled continuation of `cold-unlocked-virtual-fm-20261102`:
  all three additional SIM activation/failure/shutdown/cleanup epochs finish;
  the original first epoch also remains retired. The finite controller reports
  `finished`, three immutable completed records and12 cumulative CONT stores.
  Its final retained-zero probe and the native failure-reporting path execute
  without a fourth additional activation or card data. No host RTOS call or
  guest-state patch is used.
- The approved unresponsive-FM input also completes all84 native address
  failures across the twelve verified initial writes. Each sample follows
  actual address20 GPIO stores, native extraction, cached1, failure branch,
  STOP and bounded retry. Firmware proceeds to its later initialization phase;
  successful tuner operation or physical measurements are not supplied.
- An earlier controlled branch stops after45 samples because the shared
 64-access diagnostic ring has lost nine address stores during interrupt bus
  traffic. This is lost observer history, not evidence of an invalid firmware
  waveform. The guard remains diagnostic rather than reconstructing missing
  stores. Continuation instead uses the independent earlier paused source run,
  whose complete second-command prefix is still captured. GPIO history now has
  its own128-entry ring; full native address proof survives unrelated IRQ MMIO.
  A regression covers that interleaving. Compact event snapshots retain counts
  and the latest record while full diagnostics preserve immutable history.
- The next essential stop is SHERIF H16 read5800037A at080ED02E,
  CPU91,945,837/device103,470,919. Raw code ORs bit0 and stores to the same word;
  untouched DSP bits and subsequent scalar/flag escape are under investigation.
  No reset0, DSP result or new virtual success is supplied. Programs remain
 126,913, startup frames1 and UI key callbacks0. Home/key acceptance remains OPEN.
- Immutable `sim-complete-dsp-rmw-checkpoint` SHA256: diagnostic
  `040f8782f1bec1ec288db045df8a5fbe574e0ebe63e98d10aea8d0d076723a8b`;
  low RAM`b66ddb379a809a473bbc135e4d6a6ee8c5b02d680454b18367fd7911eab6107a`;
  SRAM`c8c0cbc6768e10b363a7e752921bea278e502960df9e08ef4826925f810ebbe4`;
  trace`54887f7c3959d7456406cdc8e903062331619e1f8073cece6af8ba8fc384be0d`.
  This is controlled acceptance following documented observer/model upgrades;
  it is not relabelled as an uninterrupted corrected-source cold launch.
- Configured FM component/GPIO/profile/Machine checks pass76 cases in11.61s,
  including the full twelve-command native fragment and observer-history
  regression. Earlier overlapping validation counts are not added to this one.
  The major-visible-milestone commit hold remains active.

### DSP bit0 update and complete first FM initialization routine

- CONFIRMED controlled runtime accepts the bounded same-word DSP echo and
  continues. The native H16 store records only bit0 as MCU-known; high15 remain
  unknown, and generic reads remain diagnostic. The real return reloads known
  mode1, replaces R1 with its native literal and compares that mode before the
  gate at08196AFC. All65,536 source halfwords follow the same exact echo and
  converge there. Because LDRH zero-extends, OR1's N/Z are already known; the
  suspected unknown N flag is DISPROVED. The register operand still needs its
  demonstrated clobber. See [bit0 evidence](opaque-dsp-bit0-control-evidence.md).
- CONFIRMED the first subsequent FM read probe has SP2937C, return080E45DD
  and the expected native read/RMW caller chain. Its pure preflight
  preserves prior84 records and supplies no input. After the checked mode is
  selected, actual runtime executes all36 requests/252 address failures of
  FBDA0, including its11 read/modify/write pairs and14 direct writes.
  Native failed reads return their own initialized0 after NACK/STOP; no tuner
  byte or synthetic successful return is supplied.
- Actual next request is register14/data87 at the post-initialization caller
  080FB72F, SP29394. It stops at080E35FC, CPU93,537,929/device105,063,011.
  The finite remainder is being checked from raw bounded control flow before
  further address inputs. Native SIM is finished, NOR programs remain126,913,
  frames1/startup logo and UI key callbacks0. The commit hold remains active.
- Immutable external `fm-post-initialization-command-checkpoint` SHA256:
  diagnostic`e4a0c98e8e13fec3f36aff54252ee20c49a304908bfe795f73378f63ff903743`,
  low RAM`c9b967d0142d496a0bfd2877d91b356508c7ae958c9eb514cd2f54abe9b63c14`,
  SRAM`82dceb5e0455ca4a05e8027ccf88ab3bf144766b6c46285f3ebdf491b15ac75e`,
  trace`beeab459f06f244e0daa37359ab611d9b019326045e0954a386226b043d1c3af`.
  It belongs to the documented model-upgraded `cold-unlocked-virtual-fm-20261102`
  run; no uninterrupted corrected-source cold acceptance is inferred.

### Timed radio parameter writes and current runtime request boundary

- CONFIRMED: the approved finite FM guard continues through686 native address
  failures, with no receive-data path or successful tuner response supplied.
  Native NOR programs reach127,176. The independent final generic ID guard is
  prepared and tested but has not reached native runtime acceptance.
- Native receive-window programming writes ten exact H16 timing parameters.
  The documented bias256 maps FF1E to position30; these are live parameter
  values, not disabled negative sentinels. Eight newly reached BSI/BPI position
  ports retain raw requests and biased positions only. Reads remain unknown;
  actual off-chip activation gates remain zero-only/diagnostic.
- A PDF text-extraction association of B0 with BSI14 is DISPROVED by the
  visual primary register table: B0 is BSI0. The disabled output-bank evidence
  permits parameter retention, not transfer execution or invented RF results.
- The bounded BSI batch similarly programs native D0..D19 write-bank controls
  and data, after actual TDMA disable stores. It supplies no input, immediate
  transfer, active-buffer copy or hardware completion. Reserved alternate
  controls remain diagnostic. See [BSI evidence](bsi-evidence.md) and
  [TDMA evidence](tdma-evidence.md).
- The captured request boundary is command3 at5000008A/080EE04E,
  CPU96,584,242/device108,109,324. The boot-only DSP peer rejects it as a patch
  command. A bounded [runtime request owner](dsp-runtime-request-evidence.md)
  now captures the first native request as pending without supplying a reply.
  No stale boot acknowledgement, DSP completion or RF measurement is supplied.
  Frame count remains1/startup logo and UI key callbacks0. Home/key acceptance
  remains OPEN.
- Immutable external `runtime-dsp-command-checkpoint` diagnostic SHA256 is
  `dcd1df6ad20d62fbd9a5ddde24c7cc4c58994bc1cf4100bf936a35cda48a151a`;
  low RAM`705578ae4d44378485587671c951d65f07087af0daf63a62d09db81a95cc7dc0`;
  SRAM`dd184d6d5060775ba007d09ff8fd0d011949c1791949c799091de90dae34480a`;
  trace`b53d697982e65351705332892d51c2880c1ee74b8f286bc5747b6a1cb78fa45e`.
  This is controlled continuation of the documented source run.
- CONFIRMED continuing runtime executes77 further native instructions after
  the first command3 capture and reaches the next timing-table write, H16 FF1E
  to802000B8 at080EDF72, CPU96,584,319/device108,109,401. No DSP read occurs in
  that interval. The request remains pending; the timing table's remaining
  bounded groups require their own evidence-backed passive capture. The new
  external `runtime-dsp-request-first-checkpoint` diagnostic SHA256 is
  `3644da86855bc9b8d08a5956a81036c577421cfdee01a4bf17b458436c301cf3`.
- The user has now lifted the earlier major-visible-milestone commit hold and
  authorized normal checked commits and pushes. Earlier hold statements in
  this ledger describe their historical capture checkpoints.

### Remaining bounded timing groups

- CONFIRMED controlled continuation traverses all four native parameter groups
  and records four pending command3 requests without answering them. BSI/BPI
  positions and BDL1..3 positions have separate passive ledgers; reads, active
  buffers, receiver results and additional activation remain diagnostic.
- Current boundary is H16 A2 at080ED3DA, CPU96,586,257/device108,111,339.
  The runtime owner blocks old aliases ahead of historical response owners.
  This is the native mode-word observer, rather than evidence of DSP command3
  completion. Separate native zero-mode call counts have advanced1/4 to2/8
  after the first request, establishing a new MCU writer for investigation.
- TDMA component checks pass738 cases; Board routing passes18 cases, no skips.
  The external `runtime-dsp-four-requests-a2-checkpoint` diagnostic SHA256 is
  `61ec283bd154fcaf25146f34459370cbc0af919306551f4f39fd738af1843afe`.
  The native startup logo remains the only frame, with zero UI key callbacks.

### Fresh reset verification of runtime request ownership — 2026-11-03

- The new external `cold-unlocked-runtime-requests-20261103` run starts from
  reset with current provisioning, SIM, FM, timing-parameter and runtime-request
  constructors. It traverses all four timing groups and captures all four
  command3 requests. Its own first-request mode baseline is1call/4stores; a
  later complete native producer establishes2calls/8stores. The exact A2 getter
  succeeds once, while all four DSP requests remain pending.
- The loaded Board predates the separately checked nonessential-debug routing
  update and stops at A4/080ED3F6, CPU96,586,256. The immutable
  `source-a4-checkpoint` diagnostic SHA256 is
  `d707b540b2aa199030cda570d62a81facd6fd9bf3332a4fc15e2c9a80fd59bb8`.
  This is the cold-source acceptance boundary; no later pass is relabelled as
  an uninterrupted corrected-source cold launch.
- A controlled Board routing refresh then executes the proved A4 discard and
  reaches command debug observer080ED48A, CPU96,586,289/device108,111,371.
  Its entry R1=11 differs from the earlier zero-context proof and remains
  diagnostic while the longer clobber path is checked. The independent A4
  pass is complete; the command pass has not admitted another representative.
  The `command-debug-context-checkpoint` diagnostic SHA256 is
  `3cdb238e8279f39f15728fe5582622a166559ce42e46716277b057f8f6a74116`.
- NOR halfword programs remain127,176, frames1/startup logo, UI key callbacks0.
  Fresh MCU mode data and discarded unknown debug data do not establish a DSP
  result, radio operation, Home or physical-key acceptance.

### Extended command observer and essential receive result

- CONFIRMED: the native command observer has a longer register-discard path
  when entry R1 is nonzero. Actual LDRH080ED4F2 loads known ordinary cache0;
  CMP080ED4F4 clobbers flags and the gate releases at080ED4F6. This path uses
  actual TDMA EVTENA1=0, known slave0, matching next cache and native bit13-clear
  branching. APB8030000C is not read by this command extension.
- All51 new checks pass, including393,216 unchanged native executions varying
  every command halfword and equal/complement cache for three entry R1 values.
  The143 existing nonexhaustive checks pass; five historical long differential
  cases were explicitly deselected. Machine routing passes21 checks, no skips.
- Controlled continuation completes the283rd native command observer visit and
  continues157,270 admissions to a new essential receive-result read, H16 B0
  at081835CE, CPU96,743,559/device108,268,641. The computation forwards this
  result and its B6/B8 siblings into persistent native processing; it cannot be
  admitted through the discarded-debug proof. No new input is supplied.
- FM native address failures reach724, NOR programs127,176, requests4pending,
  frame1/startup logo and UI key callbacks0. The external
  `runtime-b0-consumer-checkpoint` diagnostic SHA256 is
  `438abe1af69cd3be43d47e621aaef6d7c551f94b26d6fba29063aeed45e5c9da`.
  The independent fresh reset verification below reproduces the same stop.

### Cold verification and deferred-slot retirement

- CONFIRMED independent reset execution with the complete updated constructors
  reaches the same B0 consumer at CPU96,743,559/device108,268,641. It requires
  no controlled model/Board refresh, CPU/RAM patches or scheduler substitutions.
  Its four requests remain pending and its own fresh MCU mode proof is1/4 to2/8.
  The external `cold-unlocked-runtime-debug-20261103/source-full-b0-checkpoint`
  diagnostic SHA256 is
  `09c4b505217526a82c0909a02f28a979a633246b4dfd0d0873f175b7e18f03df`.
- The raw receive consumer establishes12 H16 aliases at B0/B6/B8 plus32*slot.
  Deferred slot3 uses50000110/116/118 beyond the older staging boundaryFE.
  Those addresses now remain diagnostic ahead of historical MCU/boot owners.
  This fixes an uncovered future alias; it does not supply a measurement or
  claim that slot3 has executed. Fresh A2 and proved opaque debug paths retain
  their separate guards. The reset run above predates this additional fix.
- Configured retirement/request/SHERIF checks pass411 cases; Machine routing
  passes22 cases, no skips. No authentic failure sentinel or physical no-signal
  value is established. Raw B0=8000 is not a simple minimum-power input: native
  signed16 addition wraps it into the high-range branch. That hypothesis is
  DISPROVED; any deliberate out-of-range test input requires its own label.

### Approved finite receive-underflow pass

- The user separately approves nine raw zero H16 test words for the first
  three receive triplets. Every word is explicitly virtual, including the
  unknown companion fields. Intrinsic policy stays strict; the active unlocked
  profile explicitly selects this finite pass. Deferred slot3/later epochs
  remain diagnostic. Native queue, filter and conversion code is unchanged.
- CONFIRMED controlled continuation executes all nine reads and reaches the
  next frame-marker consumer0819741E, CPU96,744,192/device108,269,274. The
  frame-marker provider stops at its original one-input limit. No second
  frame-marker value or deferred receive input is supplied at this checkpoint.
- All96 focused receive component/profile/Machine checks pass after selection,
  no skips. The external `approved-receive-nine-words-checkpoint` diagnostic
  SHA256 is `86b7f8a72a14592f40cb0527ccf3ec36a75a865f369834ef2722a9fc5b96cc5a`.
  Frames1/startup logo, native UI key callbacks0; Home/input acceptance OPEN.
- A broad in-place regression begun before this policy/profile change is
  interrupted after its configuration snapshot becomes stale. It is not a
  passing check or a stable-source compatibility result. A frozen checkout
  will isolate the rerun from continuing implementation changes.

### Approved fresh-request frame-input reuse

- The user separately approves verified-request reuse of the existing frame
  test value. Intrinsic reuse defaults remain strict; the active unlocked
  profile explicitly selects it. No superseded token, timer or retained word
  can create a response, and every original native consumer guard still applies.
- CONFIRMED controlled continuation consumes request283 as its second total
  input, then reaches the fifth native command3 store080EE04E,
  CPU96,744,963/device108,270,045. Producer8/consumer5 and the fresh BSI/BPI
  parameter prefix establish a second native batch. The four-record capture
  limit remains diagnostic there; no DSP completion or deferred result is given.
- Post-selection frame/selector/reuse/Machine checks pass130 cases without
  skips. The external `fresh-frame-reuse-next-request-checkpoint` diagnostic
  SHA256 is `2640426add914766b215fe0bf32fdb9549276ba293567c0d8b9090f7c4272b0f`.
  Frames1/startup logo, UI key callbacks0. The next change is MCU-output capture,
  not another hardware input or a Home claim.

### Second MCU request batch and actual deferred consumer

- CONFIRMED controlled continuation captures requests5..8 from producer8 and
  consumers5..8 in reused physical slots0..3. Fresh BSI/BPI programming, actual
  native queue records and unchanged caller/frame/row establish each output.
  The first four records and first mode baseline are unchanged. All eight
  requests remain pending; slot reuse is not a DSP acknowledgement.
- The finite capability is explicitly selected by the unlocked verified-request
  configuration. Intrinsic capture remains four requests; the extended limit
  is eight, with a ninth/third batch diagnostic. Trace events copy only the
  latest request while full diagnostics preserve the bounded history.
- Request/freshness/retirement/input suites pass421 distinct configured checks,
  including a single initially missing-checkpoint case subsequently rerun with
  its external input. Machine routing passes22 checks, no skips in that run.
- The next actual stop is deferred H16 `50000110` at0818365E,
  CPU96,903,505/device108,428,587. TDMA validation678/frame677 has three
  request/withdrawal pairs. The approved receive provider has issued exactly9
  words and gives no deferred override. The earlier slot3 retirement now guards
  this real consumer. Physical data/companion meanings remain UNKNOWN.
- FM address failures reach756, NOR programs127,176, frames1/startup logo and
  UI key callbacks0. The external `deferred-receive-first-read-checkpoint`
  diagnostic SHA256 is
  `5eee0873444c9a8a00e77f931e8818f178acf15c69c67e027d103760d2f95ad9`.

### Frozen complete regression

- At isolated commit5adbbaf, all154 OT-208 test files complete with6,582 passes,
  one skip and no failures/errors in1261.759s. Both firmware inputs and the
  receive checkpoint are external and configured. The only skip lacks the
  separate OT208_SE_REPLAY artifact; it is not a pass.
- The detached source/import/DLL provenance and external log/JUnit hashes are
  recorded in [the validation evidence](validation-2026-11-03.md). Continuing
  working-tree changes cannot affect that result. Later frame-reuse and
  second-batch changes have separate focused/native evidence; no full-suite
  claim is made for those later revisions. Home/key acceptance remains open.

### Approved first deferred receive triplet

- The user separately approves three raw zero H16 words for first-batch slot3.
  Intrinsic deferred inputs stay off; the active profile explicitly selects
  this finite pass. Old saved channel3/gain168 and original request history
  distinguish it from the newer staged channels4..7. Physical companion fields
  and measurements remain UNKNOWN; this is a labelled virtual test vector.
- CONFIRMED controlled continuation delivers exactly3 words and executes the
  native conversion, one filter update and fourth queue record. The initial
  provider remains at9 words and all eight commands remain pending. No guest
  instruction, register, queue or filter is patched by the provider.
- After279 admissions, the next actual stop is second-batch immediate B0 at
  081835CE, CPU96,903,784/device108,428,866. The original nine-word limit remains
  diagnostic there. The scan recurs; completing one batch does not complete
  its2740-result job or prove Home waits for that job.
- Post-selection deferred/profile/Machine/request checks pass159 cases and
  device-definition checks pass56, no skips in either run. The external
  `approved-deferred-triplet-next-immediate-checkpoint` diagnostic SHA256 is
  `219fa5b4e46e0e463fcac3ad8866321d0d6320d8b845a031e5c736c2e6c5468c`.
  Frames1/startup logo and UI key callbacks0; Home/input acceptance remains OPEN.

### Prepared identified-job receive test continuation

- CONFIRMED native boundary: the second immediate batch repeats the same
  consumer after the separately approved first four triplets. The immutable
  capture above provides its actual first read, request history and queued
  callbacks. The finite9+3 providers remain exhausted and unchanged.
- A separate default-off `receive_job_policy="virtual-underflow"` prepares
  raw0/0/0 test triplets only for captured logical requests5..2740 belonging
  to job444CC. It requires completed finite owners, exact pending request
  history, native queues/callbacks/channel/gain, fresh timing epochs and
  guarded frame-input history. It supplies no readiness, status, IRQ or
  DSP completion. Whole-job input selection is not approved or enabled.
- CONFIRMED isolated native execution: unchanged firmware consumes the
  second immediate batch through Board routing, publishes three native
  underflow records and updates channels4..6. All eight commands remain
  pending; the finite owners and ROM remain unchanged. This is an isolated
  regression, not an uninterrupted boot or Home acceptance.
- Disproved hypothesis: gain168 and filter−887 are not constants across
  this scan. Native gain/code characterization covers all2740 positions;
  the candidate instead correlates actual historical MCU BSI gain codes
  with the native correction table. Physical samples and companion meanings
  remain UNKNOWN. See the [proposal and validation](virtual-receive-job-underflow-proposal.md).
- The prepared component/profile/Board regressions, finite receive suites
  and relevant launch/policy/device checks pass556 cases without skips in
  38.13s, with both external images, three receive checkpoints and the
  external native gain-characterization artifact configured. This focused
  result does not replace the separately scoped frozen full-suite record.

### Approved identified-job continuation reaches the first credit boundary

- The user separately approves the bounded job continuation. The active
  unlocked profile selects it explicitly; intrinsic defaults remain strict.
  Selection at the frozen serial5 read preserves CPU/CPSR, clocks, RAM,
  request records, both finite providers and frame-marker history.
- CONFIRMED controlled runtime:1629 further raw zero words traverse native
  conversion, filtering and result queues. Together with the earlier four
  triplets,547 results have been processed. All548 actual captured commands
  remain pending; no DSP readiness, result-status, completion or IRQ is supplied.
- The next actual stop is deferred serial548 at0818365E, CPU115,873,956.
  At this548-credit plateau the native request queue is empty. The guard
  correctly rejects the changed batch/callback shape instead of treating
  retained data as another request. The empty-queue branch predicted in the
  look-ahead now has an actual captured consumer context to investigate.
- NOR programs reach137,214. Frames1/startup logo and UI key callbacks0;
  Home/input acceptance remains OPEN. The external
  `approved-receive-job-first-credit-boundary/diagnostic.json` SHA256 is
  `d895b8028ad8fe43867938f88a086aef588ec0247694e82b146659563783fea8`.
- Post-selection profile/Board/launch checks pass97 cases and metadata checks
  pass56, without skips. These validate the selection slice, not a completed
  whole-job scan or uninterrupted boot beyond this boundary.

### Empty-credit continuation and independent cold launch

- The evidenced empty-source branch now admits the same approved deferred
  triplet, retaining the earlier timing request/withdrawal count. CONFIRMED
  controlled runtime publishes result548; the job consumer remains547.
  New-policy words1632, next logical serial549, all548 commands pending.
  CPU/RAM/clocks and every input/request history are unchanged by model upgrade.
- Execution reaches a new H16 BSI slot-control write at080E5838:
  `80220004=177F`, after native `80220000=01A7`. The existing conservative
  post-timed-bank guard stops before that write. CPU115,875,411,
  device130,190,062; programs137,214, logo frame1 and native UI callbacks0.
  External `empty-credit-to-bsi-immediate-checkpoint/diagnostic.json` SHA256:
  `4f7ad8eaea7a2f9f1602491237acaab83f5c92c82861ade1110a0a08927597dc`.
- CONFIRMED independent source-cold CLI run at4d8efb6 reaches the same
  essential BSI write without class/model refreshes, CPU/RAM patches or
  synthetic task/queue substitutions. It captures548 pending commands,
  all548 approved test triplets and all375+6 FM requests. Its stopped counters
  are CPU115,875,405/device130,190,061. This separately observed run is not
  claimed to have identical counters to the instrumented controlled run.
- The cold runner exits1 for the diagnostic, with one native logo frame and
  zero UI key callbacks. Its external `cold-unlocked-approved-job-20261103`
  folder retains source/profile hashes, complete trace, RAM and native frames.
  Diagnostic SHA256:
  `dab85d29a7f1839314e69e51295a347ab92643e5863eda9f0d58f3fe118537d4`.
  Home and physical-key acceptance remain OPEN; no BSI validation, RF response
  or DSP completion is inferred from this cold reproduction.

### Guarded BSI output passes; request549 exposes BPI count assumption

- CONFIRMED controlled runtime with the57d8f97 BSI refinement captures three
  fresh CPU-authored D0 digital outputs. Each requires known disabled TDMA
  banks, non-immediate peer provenance and one stable validation epoch.
  No serial response, status, RF result or completion is supplied. Pure model
  upgrade preserves CPU/RAM/clocks, all prior BSI records and pending requests.
- Native execution continues to the next real command3 store, logical549,
  at080EE04E. CPU116,354,670/device130,669,321; NOR programs138,210.
  The receive provider remains at1632 words, next serial549, and548 commands
  remain pending. Frames1/startup logo and UI key callbacks0.
- The diagnostic is the request owner's fresh-five-store BPI counter guard.
  Captured BSI control count2745 matches its expected prefix. BPI data count
  is2751, one greater than5*(549+1)=2750. The bounded BPI history includes
  an intervening immediate-output write and the latest five receive stores.
  DISPROVED as a general assumption: every later BPI data write belongs to
  one receive prefix. This does not justify ignoring extra writes or rebasing
  counts; their exact native provenance is the next investigation.
- The immutable external `bsi-output-to-request549-checkpoint/diagnostic.json`
  SHA256 is `2fc498612e9700e034c0a0b41f28d7cdf421295799df55d33cf0ffb72ccf00a0`.
  It retains exact BSI/BPI metadata, RAM and trace; the actual request-owner
  history is separately exported without rewriting any of its548 records.
  BSI component/Board checks pass308 cases without skips. Home/key remain OPEN.

### Second scan pass and actual recurring BPI gap

- CONFIRMED controlled runtime with the50b6f8b capture refinement admits
  request549 and continues through all1096 receive test records. The initial
  finite providers remain at9+3 words; the job provider reaches3276 words
  and next serial1097. All1096 captured commands remain pending.
- The next actual stop is again080EE04E, CPU138,914,731/device153,229,382.
  BPI count5492 is the previous accepted5486 plus the same independent
  immediate output and five fresh prefix stores. Its exact ordered suffix
  matches the first gap. Controls/enables/opaque counters18/39/13 each
  advance by the known3/6/2 interval. BSI controls5485, post-timed outputs6.
- Native NOR programs reach190,112. The captured initialization group byte
  is2 (the third group); idle first-visit flag remains0. Frames1/startup logo
  and UI key callbacks0. Home/input acceptance remains OPEN.
- External `bsi-output-to-request1097-checkpoint/diagnostic.json` SHA256:
  `7d72e12192d9f1ce35b6a1ab5eed26b3e8bd5f1ac71969877a479870a9224763`.
  Its untouched1096-record host export SHA256 is
  `5b51199ef667ee4c2631343cc5c28b696f7ede1438d564fa1e38683c6016b206`.
- The refined bounded rule checks each actual gap, renewed native credit and
  absolute cursor at548/1096/1644/2192. It permits a normal five-store
  transition when credit renewed without an empty pause; no gap is inferred
  from elapsed time or ordinal. Actual1097 and clearly synthetic future-bound
  checks pass. The focused513-case union and overlapping root433-case subset
  both pass without skips. Later native boundaries and terminal arrival remain
  unvisited; see [BPI provenance](dsp-runtime-bpi-prefix-evidence.md).

### Native post-logo image and subsequent MED output boundary

- CONFIRMED controlled runtime reaches frame2 at CPU179,683,229,
  immediately after LCD START store081A2AD2 (paused PC081A2AD4). Native
  second-init/calendar/idle-route/image-renderer/full-refresh observers all
  execute. The idle first-visit flag is1; this is no longer only the startup logo.
- The selected image is resource3449, GIF89a at082A53B4+8. All16,384
  framebuffer pixels at59CE0 match its independently decoded frame0 exactly,
  SHA256 `f4fd860846ed9a2a665cd61e13477c834ba1c11d5fb45f6e423cb9a369413a06`.
  Both software-producer and LCD-descriptor audits confirm the result.
  DISPROVED for this transfer: the gray glyph fragments indicate a host crop,
  stride, format or font-test failure. They are encoded asset content.
- Frame3 at CPU184,918,928 repeats the same native frame0. Encoded five-frame
  delays do not establish full playback or physical timing. Source and
  [post-logo evidence](post-logo-animation.md) remain external; Home identity
  and physical-key transition are still OPEN.
- Continuing through the host window, before any key is sent, reaches MED
  H16 output681073B4=0088 at080D97C4, CPU184,939,918. Native programs285,498,
  frames3, host key events0 and native key callbacks0. Its explicit firmware
  literal and16-word ROM loop identify a bounded audio configuration copy;
  the unfamiliar address is not evidence for a corrupted pointer or broad map.
- MMI has sent an audio request and yielded to the higher-priority MED task.
  The captured state does not show MMI polling DSP completion. External
  `post-logo-mmio-before-key-checkpoint/diagnostic.json` SHA256 is
  `ea0f23a59e1d454a9776dab0ecb004465103cb8df84c7b76dfb4f1f992827fa6`.
- Animation/display/metadata checks pass99 cases without skips. No display
  behavior changed to produce the matching asset, and no Home/key acceptance
  is inferred from the GIF alone.

### FIR and AFE pass; fresh reproduction of overlapping receive bookkeeping

- CONFIRMED controlled runtime completes the16 actual FIR stores, then writes
  documented AFE configuration0900 while both operation controls remain off.
  No DSP/audio result, readiness, completion, sample or IRQ is supplied.
- The former main host diagnostic then records deferred2212 at0818365E,
  CPU184,993,936/device199,308,587, with6621 job-input words and2216 pending
  commands. That process ends before its latest RAM can be dumped. The
  accidentally copied older RAM directory is explicitly marked INVALID and
  excluded from all new tests; it is not a complete checkpoint.
- The independent13c1002 reset run reaches the same post-logo image at
  CPU179,683,588. After that source-cold prefix, pure FIR/AFE owner upgrades
  preserve registers/CPSR, clocks, RAM and request history. Execution reproduces
  deferred2212 at CPU184,993,931, the same device199,308,587, with a complete
  new RAM/SRAM/diagnostic and actual bounded host-state export.
- CONFIRMED fresh state: current/previous flags2/2, pending MCU audio queue1/0,
  callback08184AF9/data00020040, audio-active state0. Native enqueue ORs2
  intoBB544 and clearsBB4C0. The deferred callback and next immediate callback
  drain before housekeeping clears current flags. This is MCU bookkeeping;
  the unrelated static OR1000 audio-active lead is not the observed cause.
- External `cold-unlocked-bounded-gaps-20261103/audio-start-to-deferred2212-checkpoint`
  diagnostic SHA256:
  `f17e589e7eea8c9e81fe0109a772658970be18bf2efb0f5a61226044bfcb95ba`.
  Actual host-state export SHA256:
  `47376407c3322ee8201a1b2346e03478bedcea5c7004a35d9b25d51de9946442`.
- The narrow2/2 coexistence rule preserves the approved input scope and every
  existing request/FIFO/channel/gain/timing guard. Actual native2212 and the
  following2213..2215 execute12 reads;139 component/profile/Board checks pass
  without skips. Other flags, queue entries and audio states stay diagnostic.
  Frame3 still equals the first GIF image, and all host/native key counts0;
  Home/key acceptance remains OPEN.

### Pending AFE start reaches the native DSP notification output

- CONFIRMED controlled headless continuation accepts the one actual AFE start
  request and its unchanged900 configuration read/reassert, without executing
  an audio engine or generating any DSP/MCU interrupt. The shared operation
  word retains the authored1 and remains pending, never known-off0.
- Execution reaches H16 `80320004=0838` at `08184B86`,
  CPU184,997,352/device199,312,008. Frames3, native key callbacks0 and
  NOR programs285,498 remain unchanged. All2220 receive commands remain
  pending; approved job-input words6633, next logical serial2216.
- The complete external `cold-unlocked-bounded-gaps-20261103/afe-start-to-vbi-request-checkpoint`
  contains matching low RAM, SRAM, diagnostic, trace and retained native frame.
  Diagnostic SHA256:
  `04833c3058215b772082def86bb7ab6688a6915d5e4c739dad56784e81a5a0f2`.
  This continuation follows the previously documented pure model upgrades;
  only its prefix through frame2 is source-cold.
- CONFIRMED raw and supplied family source identify the output as the
  MCU-to-DSP VBI reset/notification request. Capturing the actual CPU output
  does not establish DSP receipt, execution, playback acknowledgement or
  physical timing. The later essential playback acknowledgement remains
  unsupported. Home and the physical-host-key transition remain OPEN.
- The exact one-notification output capture, its native callback return and
  Machine routing pass341 configured checks together with their AFE/SHERIF
  predecessors, zero skips, in18.52 seconds. The owner retains a pending
  notification and supplies no readback, interrupt, response or completion.
- The user has revoked desktop/cursor automation. Further development and
  runtime investigation use headless execution; no host key was sent during
  the stopped-window investigation, and its test window is closed.

### Native audio-active bookkeeping changes the next receive callback

- CONFIRMED controlled headless execution captures0838 at08184B86 and runs
  the unchanged callback return. Firmware ORs10 into its ordinary audio-manager
  state; this is software bookkeeping, not DSP receipt or playback completion.
  Both AFE and VBI requests remain pending with no generated interrupt/reply.
- The next actual guard stop is deferred receive2216 at0818365E,
  CPU185,153,931/device199,468,587. The current/previous frame flags are
  exactly0/1002, the native audio queue is consumed1/1 with state10, and
  BB4C0 is1. Its callback FIFO now has two remaining entries (next immediate,
  then NULL), rather than the former immediate/marker/NULL triple.
- The complete external `vbi-output-to-audio-active-receive-checkpoint` under
  `cold-unlocked-bounded-gaps-20261103` has diagnostic SHA256
  `8b41633690220a05ade94844f57e6a7c9307cd77de37b8940aa2530dd9d8fa98`.
  Its actual host-provider state SHA256 is
  `76b07c41b56253b0da89531e2445ed5c91a39d45c93a0a208632e8dc103cdc9a`.
  Registers, low RAM, SRAM, trace and frame match this stopped context.
- All2220 captured receive requests remain pending and the approved job
  provider remains at6633 words, next serial2216. Programs285,498, native
  frames3 and key callbacks0. No playback acknowledgement has been supplied;
  retained native request1 and MED's saved sleep return show its wait has
  already started. Home/key remain OPEN.
- CONFIRMED raw and supporting C: AudioManager returns1 from ordinary
  state10; copied native code ORs1000 into current flags, then housekeeping
  copies current to previous and clears current. The transition's earlier
  marker byte0 skips one marker enqueue before native code restores byte1.
  This explains the observed flags and two-entry FIFO without a DSP result.
- The narrow extension admits only nonempty0/1002/5000/256, the consumed
  first packet/state10, actual still-pending AFE/VBI owner records and unchanged
  manager/producer/copy-reset/thunk code. A missing-marker FIFO is confined to
  this first transition epoch; later ordinary FIFO scheduling retains the
  original fresh marker requirement. No extra bitmask, job, word, event or
  acknowledgement is admitted. Empty and other audio/flag contexts stay strict.
- The configured job/component/profile/Board union passes189 checks without
  skips in35.26 seconds. After the final same-epoch scheduling guard tightening,
  all50 affected component/Board checks pass again without skips in9.16 seconds.
  Native regression executes deferred2216 and immediate2217..2219 for12 reads;
  firmware performs conversion, filtering and queue publication. All2220
  commands and both audio output requests remain pending. Compilation and
  whitespace checks pass; no live prefix is reset or reconstructed.

### Audio transition passes; actual marker omission disproves count floor

- CONFIRMED controlled headless execution publishes the12 approved words for
  native2216..2219 without resetting any input or request history. The next
  stop is deferred2220 at0818365E, CPU185,313,931/device199,628,587. Job words
  are6645, captured/pending commands2224, native frames3 and key callbacks0.
- The callback FIFO has returned to its normal three-entry tail: next main,
  marker, NULL. Its marker has not yet executed; deferred and main callbacks
  precede it. The actual issued/consumed marker counter remains555 and fresh
  CPU request854 is pending. The old batch-based floor incorrectly requires556.
  DISPROVED: every receive batch is preceded by one consumed marker callback;
  the verified native audio transition omitted one. No marker input or counter
  is fabricated to repair this mismatch.
- Complete external `audio-active-next-marker-count-checkpoint` under the
  continuing run has matching RAM/trace and diagnostic SHA256
  `e1e4fcbe9cc4c828175a6fc978a639235d071ef179dbdbae233839f2394d5a91`.
  Its actual host-provider export and read-only UI observer export are retained.
- CONFIRMED executed MMI observations: the native settings read returns at
  CPU185,266,990; message0A55 callback returns at185,267,147. Dispatch returns
  and08053044 executes its early indication-cache branch. The full Home
  prerequisite route has not been established by that address hit. No new
  display transfer occurs.
- CONFIRMED saved MED context and actual SHERIF history: request1 was written
  at08188108 and remains fully known1 at5800041C. MED's saved return0818813B
  is in its native sleep2/acknowledgement loop. No response2 is supplied.
  DISPROVED inference: absence of hits from an observer attached after this
  request means that the loop has not executed. Its next entry is now observed
  with a diagnostic breakpoint; no hardware response or firmware patch is used.
- The marker refinement binds the current actual555/pending854 observation to
  the retained completed omission and the exact next deferred epoch. It keeps
  all counters unchanged. Later epochs require one actual consumption, a fresh
  native request, unchanged superseded count and an advanced accepted-write
  barrier. Additional omissions and stale marker progress stay diagnostic.
- The configured component/profile/Board union passes224 checks without skips
  in40.26 seconds. Both actual three-read and twelve-read Board drains execute
  before the queued marker and preserve its actual555/pending854 state.
  Compilation and whitespace checks pass. This remains the same approved
  job-input scope, with all2224 requests and AFE/VBI outputs pending.

### Marker callback consumed natively; analog-audio power output boundary

- CONFIRMED controlled continuation through the224-checked marker refinement
  publishes12 actual receive words, reaching6657 job words and next serial2224.
  Firmware consumes pending marker854 itself, advancing issued/consumed555→556.
  Its accepted-write barrier becomes30009, beyond the earlier pending-write
  count30003 because intervening MCU stores are real. No counter was rebased.
- The next stop is H16 `80500208=00FF` at080D8EAA,
  CPU185,317,338/device199,631,994. All2228 captured receive commands and the
  AFE/VBI outputs remain pending. Programs285,498, frames3 and key callbacks0.
- Complete external `marker-history-to-analog-audio-power-checkpoint` has
  matching RAM, SRAM, trace and diagnostic SHA256
  `468d04c58bb79c4c58fca8604aec677086eb5d050d85dc71b0f39b7aba4fc7f2`.
  The preceding analog control word is0. This actual MCU output is being
  checked against the native register-write queue, raw code, supplied C and
  primary hardware register evidence; it establishes no physical power-ready
  state, analog stabilization, samples or DSP playback acknowledgement.
- CONFIRMED primary: printed page311 recommends full word00FF for the
  analog-audio power-control register. Its five documented R/W controls do not
  establish the reserved lanes' physical readback or power stabilization.
  The bounded owner captures this one authored request from the actual first
  consumed register-write queue entry and preservesFF in shared backing.
- Raw code and supplied C establish that zero ordinary operation guards skip
  all later device accesses in this native queue-helper tail. The external
  regression runs its unchanged return to080D9784 without additional reads or
  outputs. Full-port readback, future stop/retry and generic zero overwrite
  remain diagnostic after the captured request; AFE/VBI outputs stay pending.
- The configured analog/AFE/VBI component/native/Board/guard union passes413
  checks without skips in29.03 seconds. Compilation and whitespace checks pass.
  This is a focused regression, not a new full-repository run or Home/audio
  acceptance claim.

### Actual first-sleep playback poll; new reply remains disabled

- CONFIRMED controlled headless execution passes the queued analogFF output
  and reaches the diagnostic breakpoint before08188112, CPU185,320,692/
  device199,635,348. MED is at native poll iteration1, SP27FA4, with kernel
  clock855 and its first sleep expired. The MCU-authored word is still fully
  known1; no DSP reply2 has been supplied.
- Complete external `analog-power-to-playback-ack-checkpoint` has diagnostic
  SHA256 `1b8b2ff4eccc2473e77008b0e848d26c666216f8a9a52409c44767281d3ec4d31`.
  Programs285,498, frames3, native keys0, job-input words6657 and2228 pending
  receive commands remain separate evidence. Home/key acceptance remains OPEN.
- The original request record has rolled out of the64-entry authoritative
  SHERIF suffix. CONFIRMED: the prepared disabled input owner rejects this
  paused object's missing causal history. No older record or request age is
  invented to make it eligible. A new headless reset with a disabled request
  observer is running from before CPU execution; its request outcome is pending.
- The prepared one-reply policy remains unapproved, intrinsically disabled
  and explicitly strict in the active profile. Positive isolated native branch
  tests use labelled synthetic history, not an eligibility claim for the paused
  object. The481-check component/profile/Board/predecessor union passes without
  skips in43.66 seconds; compilation and whitespace pass.

### Single virtual playback reply separately approved

- The user explicitly approves the prepared single virtual audio-start reply
  after a fresh native request and first wait are verified. The active profile
  now explicitly selects `playback_ack_policy=virtual-initial-ack`; intrinsic
  defaults stay strict. This authorizes one deliberate test2, not sound,
  physical DSP processing, samples, later replies or a fabricated request.
- Normal selected startup preserves the exact native pre-request control
  read081880E6, delegating established MCU data without creating input credit.
  A native isolated regression executes precondition0, request1, initial poll1
  and the real sleep2 callsite. Positive reply tests retain their explicitly
  synthetic metadata label; the earlier held object still lacks eligibility.
- The configured post-approval playback/analog/AFE/VBI/guard union passes489
  checks without skips in37.01 seconds. All56 device-definition checks pass
  separately; compilation and whitespace pass. No live test2 has been supplied
  yet. The fresh input-disabled reset run reaches CPU135,713,536, with one
  native logo frame and182,876 flash programs, then exhausts its ordinary work
  budget. It continues without model/CPU/RAM changes toward request capture.

### Fresh causal request verified; approved reply and animation advancement

- CONFIRMED a new headless reset reaches the first-sleep poll without model
  upgrades, CPU/RAM patches or a playback reply. Its disabled continuous
  observer captures the actual request at write ordinal29962,
  device199,315,406/kernel853. The first subsequent poll is
  CPU185,320,690/device199,635,346/kernel855, with no invalidating later write.
  Source resolution matches executable text at3c65bc3; timers.py differs only
  in line endings. The initial profile remains strict throughout that prefix.
- Complete `source-cold-observed-playback-request-checkpoint` under the new
  `cold-unlocked-playback-observer-20261103` run has diagnostic SHA256
  `b239e00d28429feb3a4570ea9d3bafeb8fbbc31de07ebf1787c472baab2f6184`.
  Actual observed host metadata now supplies positive native eligibility;
  no synthetic retained history is needed. Seven real-token checks pass
  without skips, including disabled wait1 and isolated accepted2 branches.
- Controlled selection of the user-approved reply preserves CPU/RAM/clocks,
  the actual token and all earlier request/input histories. Exactly one test2
  is consumed at device199,635,347/kernel855. Unchanged MED code takes the
  equality branch at CPU185,320,693 and success-state store at185,320,823.
  Authoritative storage stays1; AFE/VBI/analog outputs and receive commands
  remain pending. No physical DSP work, audio sample or IRQ is supplied.
- Native frame4 arrives at CPU187,456,729. All16384 pixels match encoded GIF
  frame1 exactly, raw SHA256
  `6924f232084d4f83c6939d921680abcf514b381316f1dbf4d93cc51879d8341c`.
  Its complete `approved-reply-to-frame4-checkpoint` diagnostic SHA256 is
  `ca916a8b46a97d0839cf3bc08fee6c417e8557f0a3e26b2780dd81b612d0e84a`.
  Job words6813/next serial2276, pending commands2280 and native key count0.
- The actual-token and native image/projection union passes11 checks without
  skips in2.51 seconds. Compilation and whitespace pass. This is animation
  progress; Home and the physical-host-key transition remain OPEN.
- Native frames5/6/7 match encoded frames2/3/4, completing visitation of all
  five encoded images. Final encoded frame4 arrives at CPU192,626,937.
  A complete last-encoded-frame checkpoint and all native PNGs are retained.
  The seven actual-token and five image/projection checks plus56 device
  definition checks pass68 cases without skips in3.93 seconds.

### Final approved receive triplet reaches its terminal audio context

- CONFIRMED controlled continuation renders all five encoded images, then
  reaches deferred logical2740 at0818365E, CPU193,920,588/device220,428,587.
  Approved job words8205, all2740 captured commands pending, result2739 and
  empty source. Exact frame flags0/1000/5000/256 retain MCU audio-state10;
  count0, FIFO current-deferred/NULL, retired source slot and DTIRQ3006 agree.
- Complete `terminal-receive-with-audio-checkpoint` in the new run has
  diagnostic SHA256 `5b8864187261ded30d9fff2ecd01742ce01305e7328a00c57ce51839935258c7`.
  Its retained marker history advances684→685, request983→984 and barrier
  35385→35427, past prior owner35426; new pending owner35448 is fresh.
  Frame/validation advance once while the actual withdrawal count remains686.
- Raw/copied code and supplied C establish that empty scheduling omits receive
  bit2, while the ordinary active-audio path still produces1000. The narrow
  extension admits only this final2740 empty context and the exact last three
  approved words. It preserves the single-omission marker proof and requires
  actual previous-marker consumption without inventing a new DSP timing pulse.
  Earlier non-audio empty support is unchanged; no earlier audio plateau case
  or later job gains input credit.
- Native regression publishes the final underflow record through unchanged
  conversion/filter/FIFO code, reaching8208 words/next2741 and queue2740/2739.
  DISPROVED direct-channel filter assumption: native channel885 maps to filter
  index671, with actual store40002324 atBAF6A. The test expectation is corrected;
  no emulator behavior is changed to force that result. Actual runtime has not
  yet drained this final result or invoked the native done callback.
- The223-case component union passes without skips in30.31 seconds. The root
  initial broad run reports248 passes/1 skip because its optional terminal
  capture variable was unset. With the shared variable configured, all31
  terminal/active-audio component and Board checks pass without skips in9.98
  seconds, including the skipped native case. Compilation, whitespace and
  independent review pass. All2740 DSP command records remain pending.

### Native keypad route verified; down waits for melody stop

- CONFIRMED internal headless contact7 down/up reaches the native keypad
  worker and normal MMI processing. Source8 resolves through the executed
  inverse map to physical7 and the installed `KBD handler`, not EINT.
  The contrary routing hypothesis is DISPROVED. Native status1 means held;
  missing earlier matrix reads from a bounded trace does not prove a missed IRQ.
- The held checkpoint has ring00/01; the later released checkpoint has01/02,
  getter080E9195 and down already consumed. Applying the earlier queue/getter
  values to the later capture is DISPROVED. Up remains queued while normal
  key preprocessing synchronously requests startup-melody stop.
- CONFIRMED MED waits for native object12748 state2 after its own stopflag1.
  The object remains state3. Native synth task/end-handler work is required;
  no host state store, callback invocation or later DSP reply is supplied.
  The approved single startup reply does not authorize this later lifecycle.
- [Routing evidence](keypad-route-and-native-buffer-evidence.md) and
  [the downstream audio wait](keypad-down-up-native-audio-stop-evidence.md)
  preserve complete external checkpoint identities and binary/C comparisons.
  The routing regression and existing keypad/controller/eligibility union pass
  88 checks without skips in1.69 seconds. Only an evidence comment changes
  production code. Physical host-key and visible-transition acceptance stay OPEN.

### Normal-profile cold boot reaches native no-SIM standby

- CONFIRMED a separate source-cold run at88d7047 reaches native LCD transfer8,
  CPU194,612,953/PC081A2AD4, without runtime model upgrades or guest patches.
  All five encoded animation frames precede screen36E5, Dutch “Plaats SIM”,
  Opties/SOS. This establishes no-SIM standby, not SIM-present idle/registration.
- Complete external `native-no-sim-screen-before-key-checkpoint` under
  `cold-unlocked-normal-standby-20261103` has diagnostic SHA256
  `376cc7cf3a1a6d278632ec89e16d4e8801f40fcbdbbc41cda9bfab2f87bbd06f`.
  Native raw RGB565 SHA256 is
  `b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`.
  The preserved scope amendment clarifies the normal boot-power contact6
  down/release; no postboot contact or physical key has occurred at this point.
- CONFIRMED entry0801C53C has not finished key setup at its first transfer.
  Unchanged continuation reaches0801C642 at CPU194,613,970, installing
  LSK-up0801C259 and RSK-up08051E65 through native stores. The separate ready
  checkpoint is retained. Passive stop observers are attached before any key.
- Native software job counters reach2740/2740 and the finite provider8208
  words/next2741. All2740 captured DSP commands remain pending. Exactly one
  approved initial playback reply has been consumed; no later audio input is
  inferred from standby rendering. Physical-key visible transition stays OPEN.
- The [standby evidence](no-sim-standby.md) and four new external regressions
  cover identity, every projected pixel, budgets and unchanged native key
  registration. The configured standby/routing/device-definition union passes
  66 checks without skips in2.09 seconds. An initial run's one failure was a
  transcribed diagnostic-hash typo; correcting that test expectation changes
  no capture or emulator behavior.

### First audio-stop service prepared; real request observed with input off

- CONFIRMED raw state3 enters stop-byte store080E90CE, not the state6
  store080E90D8. The normal key preprocessing path writes12749=1 and waits
  for its own native synth cleanup. A single idle0 notification is DISPROVED:
  the native task must first produce state5/end-commandFFFE and drain buffers.
- The explicit new candidate supplies exactly seven source31 notifications
  and42 guarded halfword test reads: six control2, then one idle-test0 after
  actual native control3. Mailbox08/notification19, quiet lanes, status0 and
  one-tick scheduling are deliberately virtual conventions, physically UNKNOWN.
  Each event requires native progress, source/callback registration and live
  code/parent revalidation. It writes no guest RAM and invokes no host callback
  into firmware. The normal profile remains `wt_stop_policy=strict`.
- Isolated unchanged-CPU tests run all seven CIRQ/ISR/HISR/task paths, the real
  stop producer, native control3 and buffer head0→4, ending at the queued
  audio-off wait2/1. No TDMA frame or native state2 is claimed. The exact later
  VBI839 output guard has constructed positive/negative coverage; its actual
  runtime arrival remains unvisited. Raw code corrects its AM tuple to0/1/2/2.
- CONFIRMED a separate headless reset reproduces native standby. Before any
  postboot key, its unused disabled stop observer is replaced by the final
  reviewed disabled instance without CPU/RAM/clock changes or lost history.
  The real first stop is continuously observed at device221,858,119 and commits
  at221,858,120, CPU195,350,121/PC080E90D0. Complete external checkpoint
  `cold-unlocked-wt-stop-observer-20261103/first-native-playing-stop-committed-checkpoint`
  has diagnostic SHA256
  `8420c8935709990cd0094c43138f31379d219f059bb2121a830b23750d479999`.
  Request1, invalidationNone, notifications0. No new input has been activated.
- DISPROVED observer hypothesis: re-entering the same unexecuted pre-store
  instruction after a debugger stop means another native request. The fix
  admits only identical registers/clocks/context before any accepted store.
  The earlier falsely invalidated capture remains preserved and rejected;
  no token or age is reconstructed to rescue it.
- The following5800037E RMW has a bounded opaque owner: native low2-bit clear
  establishes only mask0003; upper14 bits remain UNKNOWN. Exact register/flag
  clobbers are proven across all65536 input words. Component252-check union
  and Board/native integration6 checks pass without skips; no full-known zero,
  physical DSP result, later audio status or engine completion is supplied.
- The broader candidate/predecessor union passes491 cases without skips.
  After final guard hardening and added actual-token/839 checks, the final
  affected union passes147 without skips in16.48 seconds. Compilation,
  whitespace and independent review pass. See the
  [disabled proposal](virtual-wt-stop-service-proposal.md) and
  [opaque clear](opaque-audio-off-control.md). Separate approval is still
  required for the proposed new DSP inputs; physical-key UI acceptance is OPEN.

### Approved bounded stop reaches real native cleanup and state2

- The user separately approves the prepared seven-notification/42-read stop
  policy. The active profile selects `wt_stop_policy=virtual-first-stop`;
  intrinsic defaults remain strict. Controlled activation preserves the genuine
  observed request, all guest state/clocks and previously spent input history.
- CONFIRMED actual continuation consumes exactly seven notifications, observes
  the native stop-byte clear, drains four buffers and captures native control3.
  The real TDMA/native-frame path then reaches queued VBI839 at080D9844,
  CPU195,359,594. Complete external checkpoint
  `cold-unlocked-wt-stop-observer-20261103/approved-wt-stop-to-native-vbi839-checkpoint`
  has diagnostic SHA256
  `2dc41364816eb66f9422923692fe9980796157da31cc0a8cea38979f36689286`.
- DISPROVED constructed countdown assumption: literal080D9050 is45B74,
  so080D9048 stores byte45B78=1, not AM45BB0. Runtime AM tuple is0/0/2/2,
  with the native queue already drained. Both passive output/opaque guards
  now require that actual flag and zero countdown, pinning the literal/code.
  This corrects an ordinary-context guard; no new test input is added.
- The actual839 store and37E RMW now execute unchanged. SHERIF37E records
  only known-zero mask0003; upper14 bits remain UNKNOWN and generic reads
  still reject. The native task's own end handler writes object12748 state2
  at0813D328, observed at0813D32A/CPU195,362,037. Queue counters are2/2;
  exactly seven notifications remain spent with no eighth deadline or input.
  Complete `approved-stop-to-native-state2-checkpoint` has diagnostic SHA256
  `b789e297da4f431090fcf189b77d27577f5586afe5f79094a15e00db27cefa75`.
- The source-corrected component/native/Board/profile/token/definition union
  passes208 checks without skips in30.58 seconds, including actual839 and
  opaque-tail replays. Compilation and whitespace pass. This is native software
  cleanup, not physical DSP/audio-engine completion or a UI transition.
- After internal LSK release, actual CPU195,367,248 stops at essential H16
  analog read80500208/080D8EE8. Native key callback count remains0 and current
  screen36E5. Complete `native-state2-to-analog-control-read-checkpoint` has
  diagnostic SHA256
  `372132a9d049007999dfc3b88b7923fc198c2c9a4aa2ad786b0dcba1046bc9a2`.
  The old full-word guard correctly rejects unknown reserved-lane readback;
  no value0, physical power result or extra DSP notification is supplied.

### Known analog control bits determine one branch without full readback

- CONFIRMED primary low5 AAPDN controls are R/W. The actual prior MCU FF
  request establishes those control bits as1F; reserved upper11 remain UNKNOWN.
  Every one of2048 possible reserved-bit combinations takes the same nonzero
  native branch at080D8EEA/EC. R1 and condition flags are discarded before the
  caller's branch at080D978A, with no intervening memory/device store.
- A narrow one-read owner keeps representative1F confined to that proven
  sequence and preserves the authored FF backing. It requires actual stopped
  software state2, all seven spent notifications, real pending AFE/analog
  requests, source/caller/queue/flag/code evidence and exclusive instruction
  observation. Early startup delegates; future/full-zero/AFE20 behavior stays
  diagnostic. This adds no virtual input or physical power-ready result.
- The configured component, real Board, predecessor, WT and state2 union passes
  168 checks with zero skips in25.84 seconds, including all2048 native reserved
  combinations and an unchanged nine-instruction captured read/clobber replay.
  Independent audit, compilation and whitespace pass.
- Actual controlled continuation completes this sequence, then reaches a
  different essential80500208 read at081842AC/CPU195,369,829. No native UI key
  callback or new LCD frame has occurred; all seven notifications stay spent.
  Complete external `known-analog-control-to-next-audio-read-checkpoint` has
  diagnostic SHA256
  `e691ee1009d2144af0620c2567d9d293423eaa7901b800545500562aa18844dff`.
  The later low2 clear/queued-zero request remains independently unsupported.
  See [the known-bit proof](opaque-analog-audio-power-read-evidence.md).

### Native partial control clear and second keypad-tone coefficient copy

- CONFIRMED actual80500208 read081842AC is in native L1AUDIO task296E4,
  AFE handler08183E08, with both output selectors−1. The known low bits select
  a same-word low2 clear. All2048 upper-bit representatives take the same path
  and echo their unknown bits only to that port; R0/flags are clobbered before
  ordinary queue stores. A dedicated record retains original FF history and
  publishes representative1C with known mask1F/unknownFFE0. Fallback full reads
  and queued-zero writes remain diagnostic.
- The configured component/Board/first-read/analog/AFE union passes289 checks,
  zero skips, in23.36 seconds. Actual continuation completes the partial clear
  without extra test input. The separate queued80500208/0 remains pending2/1.
  `analog-low2-clear-to-second-fir-copy-checkpoint` diagnostic SHA256 is
  `179ede66968610e5f6b14b9fc7fccf3709a64a8c378993e9d99f250796a6b8af`.
- CONFIRMED the following MED request is keypad-tone resource1001/Wood_mid:
  table082943C0 selects asset082929AC, length84hex, type11hex, SMF format1/
  three tracks. The blocked MMI request and MED127D8 contain those same fields.
  This differs from the startup SMF asset0828AFE4/seven tracks. Native object
  12748 is reused in state3/stop0; the old stop owner records the new open's
  byte store080E8F50 as an invalidation and cannot supply another notification.
- A separate second FIR owner captures exactly16 further source-derived native
  H16 outputs while keeping the first16 and all histories unchanged. Its65
  component/native tests and three Board tests pass. The root's original-copy
  comparison initially has one optional skip; configuring its actual pending
  first-copy checkpoint makes that case pass separately. No skip is counted
  as a pass. Third copies and readback stay diagnostic.
- Actual second copy completes, then CPU195,378,139 stops at configuration
  read80400024/080D8FDE. Complete `second-native-fir-to-afe-config-checkpoint`
  diagnostic SHA256 is
  `e45e7d7f0bd0ea82cc3efd42effeb7a5bea6926ba3080c7f0553aff4677824399`.
  All seven old stop notifications and the initial start reply remain spent.
  Native key callback count0, no new LCD frame or host-key acceptance. The
  user has paused further commits; implementation/tests/evidence continue
  uncommitted until they explicitly lift that hold.

### Second MED configuration cycle completes before operation-control RMW

- CONFIRMED the helper after the second16-word copy executes exactly four
  H16 accesses at80400024: read900/D8FDE, write100/D8FE6, read100/D8FE8 and
  write900/D8FF0. These are existing authored R/W configuration controls, not
  engine-ready/status values. Original AFE start/configuration history stays
  unchanged; shared OP1 remains pending and final configuration returns900.
- The new65 component/native checks are included in302 configured passes
  without skips. Four additional real Board checks bind the original owners,
  replay the exact helper with actual captured parents, and reject wrong
  widths/directions and future reuse. The configured new-cycle/Board/second-FIR
  union passes137 checks without skips in10.64 seconds.
- Actual controlled execution completes the same four accesses. It next stops
  at H16 operation-control read80400020/0818459C, CPU195,380,248, native frame
  40005C14. Complete external `second-med-config-to-operation-read-checkpoint`
  has diagnostic SHA256
  `dabc594a19df8446f41d65a131b18046b5672e631ab2f8e6f4bacaf6aa2c65608`.
  The raw continuation ORs bit0 and echoes that same word, followed by another
  known configuration read/reassert. No new operation value, DSP reply, IRQ,
  engine completion or key acceptance has been supplied. Commit hold remains
  active; these changes and evidence are uncommitted.

### Second operation echo preserves reserved uncertainty and reaches MCU838

- CONFIRMED the subsequent native operation-control path reads bit0 from
  80400020, ORs1 and echoes the same word, then reads/reasserts the known900
  configuration at80400024. All32,768 odd halfwords converge after the
  configuration read overwrites the unknown temporary. The new exclusive
  owner preserves operation mask0001/unknownFFFE and the original pending
  AFE history; it grants no status or DSP-completion authority.
- The66 component/native checks and four Board checks pass. The configured
  operation/Board/MED-cycle union passes139 checks without skips in18.28s.
  Actual execution completes both stores and their clobber gate, then stops
  at a second outgoing H16 notification838 to80320004 at08184B86,
  CPU195,380,308. The complete external capture
  `second-operation-echo-to-vbi838-checkpoint` has diagnostic SHA256
  `0c968bfc440c8aaafaa09b3c9a6853c306c21ac1da0d6e0ea113998f62e600a53`.
- The native AM queue is now3/3; the separate analog-zero record remains2/1.
  MCU-authored playback control remains3, the initial reply and seven stop
  inputs remain spent, and native key callback count remains0. A second
  notification is an MCU output, not a new virtual response or permission to
  deliver one. Further work remains uncommitted under the user's hold.

### Second MCU838 completes; a distinct keytone idle precondition stays strict

- CONFIRMED a separate output owner captures the actual second838 store,
  preserving the first838/839 records, seven spent notifications and authored
  control3. It verifies the current nine-store SHERIF suffix and genuine old
  parent digests; no historical cursor or input age is reconstructed. The
  configured output/Board/original-notification/operation union passes249
  checks with zero skips in21.53s. Independent review and compilation pass.
- Actual execution reaches MED's next H16 read5800041C at081880E6,
  CPU195,382,129, before the separate analog-zero queue is drained. AM state
  is10 with producer/consumer3/3; analog queue remains2/1. A passive hook was
  attached before any new start input and records this arrival. No new virtual
  input was supplied; the retired stop owner diagnoses the essential read.
  Complete `second-vbi-output-to-keytone-precondition-checkpoint` diagnostic
  SHA256 is
  `e55eab7eead7418a276c82377aadd994633bdfe7fa1630496a4b110caae86fff2`.
- CONFIRMED raw081880E6 requires idle0, then08188108 authors request1;
  08188112 waits for2 with native sleep2 and a bounded assertion. Supporting
  reference C420301-420310 agrees despite its differing offsets. The current
  authored word is3; it is not an observed idle response. UNKNOWN physical
  engine state remains unsupported. Prior approvals supply neither another0
  nor another2 for this distinct Wood_mid request.
- Preparing a separately disabled keytone-start candidate and its tests does
  not enable it. Intrinsic and active `keytone_start_policy` remain strict.
  The16 new policy cases and earlier playback/stop policy checks pass43
  checks without skips. An older strict-playback fixture also disables its
  now-selected dependent first-stop policy. Native key callback count remains0,
  frame14 and screen36E5 remain unchanged, and physical host-key/UI-transition
  acceptance remains OPEN. All further changes stay uncommitted.

### Approved first keypad-tone idle input reaches the queued analog-zero output

- The user separately approves the finite first-keytone idle0/start2 policy.
  Intrinsic defaults remain strict; the active unlocked profile explicitly
  selects it. All209 relevant candidate/Board/profile/old-audio checks pass
  without skips. The post-selection strict/default/active-policy checks pass61
  without skips in25.72s; dependent strict fixtures explicitly disable later
  policies instead of weakening their prerequisites. Commit hold remains active.
- CONFIRMED actual idle0 is consumed once at device222191103/kernel996. The
  unchanged CPU authors fresh control1, ordinal35780 at222191107, then reads
  that authored1 at222191112 and reaches the real Sleep2 call at222191117.
  All old inputs remain spent. The second approved test value2 is unused;
  no native wait return has been observed or manufactured.
- During that real wait, the analog queue consumes its second record and
  reaches H16 output80500208/0 at080D8EAA, CPU195,383,673, SP40005C14.
  Queue producer/consumer is now2/2; unchanged slots remain FF and0. This
  confirms the previously pending zero is a real CPU output and is reached
  before the first keytone sleep returns. It does not establish full-word
  readback, reserved-bit zero or physical analog state.
- Complete external `approved-keytone-idle-to-queued-analog-zero-checkpoint`
  diagnostic SHA256 is
  `ad3367bf93a5f48f24641f5704dc196e091b0d3edcffc357ce143be138b8c8af`.
  It includes genuine new-request/Sleep2-call host metadata, maps and parent
  sidecars. Native key callback0, frame14 and screen36E5 are unchanged.
  The next slice is output-only queue capture; no new input approval or
  permission to skip this intervening boundary is inferred.

### Queued zero and native gain44 complete; a third analog command follows

- CONFIRMED the second queued80500208/0 output completes through a separate
  one-command owner. The first FF and partial1C records remain intact; current
  low5 request bits become0 while upper11 readback stays unknown. All full
  reads remain diagnostic, including old-owner fallback when the late owner
  is removed. The native queue2/2 proof is bound to the actual keytone request
  and observed Sleep2 call; it creates no response or timing credit.
- The configured zero/callback/Board/keytone/original-analog union passes214
  checks, zero skips, in21.50s. Independent review catches and fixes a queue
  rollback gap: once zero is captured, return/reply cannot reuse old2/1.
  Compilation and whitespace checks pass. Actual next boundary is the mode4
  gain44 output80500200/081AD114 atCPU195386031; complete diagnostic SHA256
  `cf911d72818029a9816bf925920f0d83a839a0198a884e003e07fbd6eae66b344`.
- CONFIRMED raw table-derived gain44 changes only documented R/W low8 gain
  fields. The passive whitelist adds this single observed value; its existing
  reserved-zero convention stays unchanged. DISPROVED raw0C00 is not the
  primary's mute mask03FF; variant-specific reserved-bit meanings remain
  unknown. The new native-RMW/AFE union passes89 checks with zero skips.
- Actual gain44 and following SHERIF zero output complete. The queue then
  reaches its third item80500208/FF at080D8EAA, CPU195387916, producer/consumer
  3/3 and slotsFF/0/FF. Complete diagnostic SHA256 is
  `92ae6ff26488e7aa465bc58c993043ea49fdd9f4de2b1a3b3cd5b5f41f28cf2ee`.
  It is a new CPU output, not physical power state or a reused first request.
  Native Sleep2 return is still unvisited, approved start2 is unused,
  key callback0/frame14/screen36E5 remain unchanged, and commit hold continues.

### Third command completes; a native Star event visibly enters the number editor

- CONFIRMED the third queued FF is a separate exact MCU output. Its buswordFF
  is retained separately from current low5 representative1F/unknownFFE0.
  FirstFF/partial1C/zero histories persist. Keytone permits queue3/3 only at
  actual return/reply with matching request/Sleep2/preceding-zero proof; both
  older2/2 and2/1 states are rejected after capture. No input credit or clocks
  are reset. The final power/keytone/AFE union passes373 checks without skips.
- Actual native Sleep2 returns at device222510834/kernel998. The approved
  single start2 is consumed at222510841, while authored MCU control remains1.
  Native dispatch code12hex, kind1, handler08027EC1 executes atCPU195393952.
  Frame15 at196215293 changes screen36E5 into36ED. The editor then natively
  replays its stored key as kind0, handler08065C6D at196216011. This is a
  native replay, not proof of a second hardware event. Actual contact7 down/up
  edges remain independently recorded; no handler is called by the emulator.
- CONFIRMED raw driver0A maps through KeyInfo0825361C to MMI12hex; the editor
  handler supplies ASCII2A and native buffer735C becomes UTF-16 `*`. Later
  native redraws visibly render that glyph. Final controlled frame23 differs
  from standby at1632 pixels, and current/previous screens are both36ED.
  Complete `headless-native-star-visible-frame-checkpoint` diagnostic SHA256:
  `a9275326ff6914a4fa9c7abf7c594b4774fffc2c9bca94470853896b54bbad608`.
- DISPROVED unlocked contact7=LSK and missingUp/Down/Hash claims. They skipped
  driver-to-MMI conversion. The full composed host map corrects unlocked
  controls while preserving original defaults;64 dummy-SDL/native-table checks
  pass without skips. CLI selects the image variant explicitly, and the real
  original normal-launch logo-cap regression passes separately.
- This proves the controlled internal-contact/native-dispatch/visible-UI chain.
  It does not establish physical host-scancode acceptance. A fresh normal-profile
  reset probe has started to verify the combined source without class upgrades
  or guest patches. No commits, staging, pushes or cursor automation occur.

### First full-reset Star probe exposes an alternate pending-FF order

- The normal reset probe reaches native no-SIM setup, passes all installed
  map/handler/ring/IRQ guards, and executes the one internal contact7 press/
  release. Seven approved stop events complete through native state2/new-open.
  It then stops at the second coefficient-copy storeD97C4, CPU195371858.
  Complete `source-cold-native-star-20261103` diagnostic SHA256 is
  `d96ba874c2ca83bb66a9b65c2f2542aab6af709d12f9c1aa4a133d24bc4c96da`.
- CONFIRMED all16 CPU registers/CPSR, MED frame, Wood_mid asset/handle and
  AM0/0/2/2 match the old second-copy capture. Fresh flags are
  `0001000101000000`, queue1/1 retains only firstFF, authored analog isFF,
  and both opaque read/low2 owners are unissued. The old controlled path had
  flags`0001000001000000`, queue2/1 and partial1C; kernel994 versus995 records
  different ordinary scheduling, not a missing hardware value.
- DISPROVED cleanup-before-second-FIR prerequisite. RawD977E skips the idle
  refresh after consuming an AM packet; a later empty-queue visit posts
  separate L1AUDIO work. That work need not execute before native MED setup.
  No clear, zero queue record, status or completion is synthesized.
- The second-FIR owner gains an immutable conditional pending-FF branch,
  binding exact flags/queue/firstFF/unissued-low2 hashes while retaining all
  old guards and oldA snapshots. Its old65+fresh37 checks pass102 cases,
  zero skips. Following control owners are being updated to carry this proof.
  A new reset development process retains live objects on diagnostic stops;
  later host-model upgrades will be labelled, not counted as a clean reset pass.
  Fresh-reset and physical host-key acceptance remain OPEN; commit hold persists.

### Complete normal-profile reset reaches the native visible Star editor

- CONFIRMED complete run `source-cold-native-star-final-20261103` exits0 with
  `headless_native_star_visible`, no error,196,608,230 instruction admissions,
  10,293 run admissions,19 native frames and508.507s elapsed on the host.
  It starts at reset, reuses no NVRAM, performs no class upgrades or guest
  patches, and records identical start/end source hashes. External firmware
  composed SHA256 remains4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb.
- CONFIRMED the normal reset takes the pending-FF branch. The original FF and
  one separately captured restart FF persist; opaque read/low2 owners remain
  unissued and queued0/thirdFF counters remain0. Raw analog masks stay known1F/
  unknownFFE0. This disproves the earlier controlled cleanup order as a
  mandatory prerequisite, without marking omitted operations complete.
- CONFIRMED continuous request ordinal35755, actual Sleep2 kernel995→997 and
  one approved start2 at device222350840. Initial playback reply1 and stop
  notifications7 remain spent; keytone idle0/reply2 are each spent once.
- CONFIRMED contact7 press/release passes through native MMI dispatch at
  CPU195388625, code18/kind1/handler08027EC1; the editor's own replay at
  CPU196210684 uses kind0/handler08065C6D. The replay is not independently
  proved hardware key-up. Final native screens36ED/36ED and UTF-16 buffer735C
  `2A000000` accompany64 visible dark glyph pixels and1632 changed pixels.
- CONFIRMED saved RGB565 equals the native RAM source buffer byte for byte.
  Native/canvas SHA256 is
  `a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a`.
  Complete manifest SHA256:
  `c3c3a4769a346729dc884685ccf6bd83ebdcbc2fb862ee60e25295dfd254db14`;
  diagnostic SHA256:
  `3004dc142cea0a4a076e3d8c61bef55200bf040327b06b23085f0611cdf130e8`.
- Five configured complete-capture/current-source acceptance checks pass with
  zero skips. See [complete native transition](native-star-ui-transition.md)
  and [probe reproduction](headless-star-transition-probe.md). Physical F3
  acceptance remains OPEN, as do SIM-present Home, persistent storage across
  launches and later hardware/audio behavior. No commits, staging, pushes or
  desktop/cursor automation occur under the active user hold.

### Window Star succeeds; subsequent F3 is too late for causal acceptance

- CONFIRMED normal CLI run `physical-star-20261103-131613` reaches the same
  visible native Star editor; the user confirms the glyph. Native dispatches
  occur at CPU196796336/197618395, and final RAM remains36ED/36ED with `*`.
  Source hashes sampled during startup and after exit match the completed
  reset-run identities. No desktop/cursor/key automation occurs.
- DISPROVED host-F3-to-this-frame correlation. Unattributed contact7 edges
  at trace425/435 precede the native Star dispatches and frame19. F3 scancode60
  occurs only at460/462, after terminal assertion455, while the CPU is frozen.
  The earlier contact's input device is UNKNOWN; the window's mouse route is
  consistent with its missing keyboard-scancode predecessor. The CLI continues
  polling after saving its stopped-state diagnostic, so late trace edges must
  not be interpreted as executed guest input.
- CONFIRMED next blocker is a second native playing-stop wait: state3/flag1,
  R4=R6=200, repeated Sleep2, assertion081D3EAC with LR0821AE77. Actual literal
  082482D8 names `..\\lc_6223\\l1audio\\jsmf.c`, line2019. A mis-transcribed
  higher string address names unrelated ATHandler.c and is disproved by the
  captured decimal argument and raw literal. No assertion is patched and no
  second stop response is invented. See
  [second stop timeout evidence](second-playing-stop-timeout-evidence.md).
- Complete diagnostic SHA256:
  `ad6543150271dfc985741d73a94b65cc6bf2500d12e284cbdcff74901efd0d94`;
  trace SHA256:
  `d6701c505f3db55d5b07169330a82174766c6f22637551170f5155b35f73288f`.
  Physical F3 acceptance remains OPEN. A bounded keyboard-only probe is being
  prepared to capture and pause at its first causal visible native transition.
  It supplies no hardware input beyond actual user window events. Commit hold
  remains active.

### Shared UI and coherent save-state bring-up

- CONFIRMED normal OT-208 window launches now use `SharedPhoneWindow`, retaining
  native LCD pixels and the composed matrix map. F2/F3/F4 are shared save/slot/
  load controls; F5/F6 select softkeys, F7/F8 Star/Hash, F10/F11 Send/End.
  The legacy diagnostic window remains only for historical probes. Configured
  window/launcher/state-action checks pass90 cases without skips, including
  frozen input, capture-path protection and consistent adoption when host
  presentation fails. These fixtures do not establish physical keyboard input.
- CONFIRMED the real original image saves its native logo and loads it without
  another instruction admission: both states retain10,350,516 admissions,
  PC081A3010, identical banked-register snapshot, clocks and native display.
  Security input/output counts remain0. External run
  `original-logo-state-20261103` keeps the archive and matching diagnostics;
  archive SHA256 is
  `ce80cf2fec1babeb776eff82ea2c5e883d92708eb40899d966f1aed0a7d488e4`.
  Normal loaded-logo launches remain capped; this does not pursue its cipher.
- CONFIRMED the adapter retains complete pure-device histories and validates
  native meter phase, aliases, callbacks, finite inputs and external identities.
  Its reset/100k/8M admission and routing group passes51 checks with zero skips.
  Sparse meter restore adds42 sorted/hash checks with zero skips. The shared
  archive suite passes30 checks and skips9 unconfigured LG/OT-715 image cases;
  skipped cases are not passes.
- The first current-source cold run reaches exact native no-SIM readiness at
  CPU194613970/frame8, but archive creation hits a functional read of the opaque
  boot-word shadow. DISPROVED ordinary functional reads are not a valid generic
  transport for that archived unknown storage. The optional model inspector now
  copies only exact declared ordinary regions while retaining uncertainty data;
  functional and actual native LDRH reads still reject the unknown word after
  archive round trip. Eight focused checks pass without skips. No guard is
  relaxed and no new hardware result is supplied.
- The first retention helper exited on stdin EOF; no resumable state was
  produced and its inspection exports are not converted into one. A tested
  file-command retention loop preserves the next actual live model. The
  separate run `cold-unified-nosim-state-v2-20261103` starts from reset with
  source frozen for the legitimate archive and warm-continuation validation.
  Physical-key acceptance remains OPEN; no commits, pushes or desktop input
  automation occur.

### Accepted coherent warm states and shared-window Star button

- CONFIRMED current-source reset run `cold-unified-nosim-state-v2-20261103`
  reaches exact native NoSIM readiness at0801C642,194,613,970 admissions,
  device221121969 and frame8, with only normal boot-power edges. Source hashes
  remain unchanged; no model upgrades, guest patches or reused NVRAM occur.
  Cold readiness takes448.307534s. Complete `standby.ppst` is6,710,612bytes,
  SHA256 `584d54d85174cfeda080318f31dd63992dbd268759a1ee62bc5b1bc2e32d1300`.
- CONFIRMED warm loading takes1.701502s and matches all18,041 canonical guest
  nodes/aliases, banked CPU/CP15, RAM/NOR, clocks and admission phase. Actual
  uninterrupted/restored internal-Star branches both reach196,608,230 admissions,
  native frame19 and `*`, matching all18,232 guest nodes and architecture again.
  Three real-state continuation checks and five current-source complete-run
  acceptance checks pass with zero skips. The baseline-copy amendment records
  adding the genuine cold frame8 raw image to the branch captures; no guest
  execution or pixels are reconstructed. See [save states](save-states.md).
- CONFIRMED normal production `shared-ui-normal-warm-20261103` loads that
  standby archive, receives the user's on-screen Star button, executes native
  code18 through08027EC1 and editor replay through08065C6D, and renders native
  `*` in frame19. Native RAM, RGB565 and PNG agree. The user confirms the glyph
  and closes normally: `window_closed`, no error. Diagnostic SHA256 is
  `e60be10c829e739ae1763846c1bebe897493341449638844d6c79695283a297d`.
  Three configured capture checks pass with zero skips. This is accepted
  clickable host-keypad input; zero raw keyboard records means physical
  keyboard acceptance remains UNKNOWN/open.
- DISPROVED the strict shared-F7 run is keyboard acceptance: mouse-owned
  `Virtual:*` invalidates it before any keyboard event/native key callback.
  Do not pair the subsequent normal-window glyph with that rejected attempt.
- CONFIRMED subsequent normal-window contacts enter the queue but produce no
  later MMI dispatch behind the second playing-stop. Final consumer/producer
  03/10, released matrix, state3/stopflag1 and spent finite policies remain
  recorded. No further audio reply, assertion bypass or arbitrary continued
  interaction is supplied. SIM-present Home and physical keyboard acceptance
  remain open. Commit hold and no desktop-input automation remain in effect.

### Second audio-stop resumed from genuine states

- CONFIRMED `second-stop-from-state-20261103-160806` loads the real saved Star
  phone, executes a fresh internal digit1/contact11 request and saves complete
  pre-store/committed archives at198617031/198617032 admissions. The native
  byte write changes12749 from0 to1. AM queue is3/3 and the current playing
  parameter is Wood_mid at082929AC/length84, distinct from the first melody.
  See [raw/C correspondence and lifecycle evidence](second-wt-stop-binary-evidence.md).
- CONFIRMED the independent released replay captures all200 actual Sleep2
  iterations and the unchanged jsmf.c line2019 assertion. The matrix is released,
  old stop7/keytone2 budgets remain spent and no further MMI callback occurs.
  DISPROVED holding the contact caused this failure; release alone does not
  finish the stop. See [the preserved captures](second-playing-stop-timeout-evidence.md#genuine-saved-state-replay-2026-11-03).
- CONFIRMED the new default-off second owner observes its own real pre-store,
  byte write and commit without resetting the first token. A legacy committed
  state cannot create that missing history from its flag or polling PC. A new
  archive retains the complete separate owner; missing owner/request/budget
  fields are rejected. The exact previous state configuration is accepted only
  as an additive disabled-observer migration. No extra hardware inputs are
  enabled by this migration or by recording a request.
- Configured validation:14 new passive-state/capture checks, one additional
  real warm NoSIM→Star continuation/full-graph comparison and three host-only
  width/routing checks pass without skips. The175 relevant existing WT/keytone,
  save-state, CLI and locked-logo regressions also pass without skips. These
  are focused groups, not a full repository regression. The first Star branch
  still reaches196608230 admissions/frame19 with an empty second-owner token
  and zero new notifications. No physical keyboard result is inferred.
- STRONG INFERENCE the exact second empty-stream context supports testing
  another six control2 notifications plus one control0 through unchanged native
  ISR/HISR/task code. These would be separate deliberately virtual inputs;
  the first-stop approval does not cover them. The candidate remains disabled
  while its preparation checks and guards are completed. Unknown downstream
  cleanup/startup behavior remains diagnostic. No commits or desktop automation.

### Approved second stop reaches native ready state

- The user separately approved the second bounded seven-notification/42-H16
  test policy. The active unlocked configuration now explicitly selects
  `second_wt_stop_policy=virtual-second-stop`; intrinsic defaults remain strict.
  Its23 profile guards and24 candidate checks pass with zero skips. The full
  new passive-state, archived-capture, actual warm Star and policy/profile group
  passes65 checks without skips. These are focused groups, not a full suite.
- CONFIRMED real run `second-stop-approved-20261103-163218` performs a strict
  legacy pre-store load and explicitly selects the approved future input policy
  before executing the actual new producer. It issues exactly seven fresh
  notifications and42 H16 inputs, captures actual native control3 and second839,
  and drains AM queue4/4. First-stop7 and keytone2 remain spent. Nine configured
  runtime/routing regressions pass with zero skips. The earlier trial hit the
  retired second-VBI guard first; narrowly routing the new839 owner before that
  retired owner fixes this CPU-output dispatch issue. Other widths/PCs retain
  their diagnostics.
- A pre-commit host stop initially left the real deadline gate armed, and the
  saver correctly refused it. No gate was cleared to make a state. The final
  runner records the commit passively, executes normal scheduling and saves
  only the later coherent pre-read boundary. Its `next-boundary.ppst` is at
  198629057 admissions/device361389179 before the D9856 admission; the diagnostic
  after the attempted read has198629058/361389180. This one-count distinction is
  preserved, not relabelled as a guest-time change.
- CONFIRMED `second-audio-off-20261103-163926` resumes that genuine archive and
  executes the second confined5800037E clear. Both cleared bits remain known0;
  the upper14 stay unknown and ordinary reads remain diagnostic. It appends a
  second output record while preserving the first. Native frame/AM/end-handler
  code then performs the **second state2 store**. No guest state byte, callback
  or assertion is patched. The configured new-component/SHERIF group passes
  186 checks, zero skips, including actual archive/native clobber execution and
  all16384 upper-bit equivalence cases.
- CONFIRMED next actual read is80500208 atD8EE8,198633640 admissions. The existing
  pending-FF owner correctly refuses a full read of its upper11 unknown bits.
  A complete pre-read archive preserves the already completed second stop and
  its spent7/42 history. No new MMI callback or digit1 glyph occurs yet; frame27
  retains the earlier native Star. The next slice proves the nonzero branch
  using only knownlow5=1F and confines all remaining uncertainty.
- A new approved-policy standby archive is kept externally as
  `states/standby-second-stop.ppst`, retaining194613970 admissions and zero new
  notifications. Loading takes2.314237s on this run and full guest/CPU/memory/
  clock comparison matches. The original archive remains preserved. No commits,
  cursor/focus control or OS keyboard automation occur.

## 2026-11-03 — sequential native *1, then a fresh End stop

- CONFIRMED [native `*1`](native-star-one-transition.md) at frame30,
  CPU199019062/device365609198, after the actual second tone request and native
  Sleep2. The separately selected two-input tone policy preserves every old
  spent audio budget. UTF16 text, two digit callbacks and framebuffer agree.
  The coherent archive loads/saves and continues natively;15 focused acceptance
  checks pass0skip. This final continuation consumes an already queued genuine
  released digit1, not a new host contact or fabricated message.
- CONFIRMED a short internal End from that state reaches another playing stop.
  Release does not fix the strict jsmf.c2019 timeout. Its genuine pre-store
  archive has AM5/5 and registerqueue4/4 FF/FF/0/FF. Assertion RAM is later state
  and cannot be substituted for that archive.
- Under delegated Recommended decisions, the [separate third stop](third-wt-stop-evidence.md)
  runs7 notifications/42 exactH16 virtual test inputs through native IRQ/HISR/
  task/buffer drain/control3/839. All prior1/7/2/7/2 histories remain spent.
  CONFIRMED next pre-read isD9856 atCPU199041027; its attempted5800037E read
  traps at199041028 because upper14 are unknown. Native state2 and editor exit
  still require their original guest instructions. No sound, physical DSP
  completion, fourth stop or later tone response is established.
- CONFIRMED [fresh readiness views](performance.md) reduce the matched editor
  workload median24.546s→23.197s (5.50%), preserving full live state and all62
  archived blobs. A later scalar metadata candidate showed no measured wall
  benefit and was removed. Neither experiment supplies a universal speed ratio.

### 2026-11-03 — third native cleanup and fourth programming request

CONFIRMED the subsequent third clear preserves the two known37E bits and
unknown upper14, then native ENDSTRB writes state2. The
[analog shutdown cycle](analog-shutdown-output-cycle.md) executes its actual
known-nonzero test and low2 echo, preserving upper11 unknown and every older
record. Its55 focused checks and208 affected output/authority checks pass0skip.
Four malformed current archives are rejected. Source manifests for all three
followup captures have `source_changes=[]`.

The next actual pre-store isD97C4 at199056400/device365880052. Its attempted
fourth coefficient copy traps at199056401; the old third-copy owner refuses
reuse. AM6/6 is drained and registerqueue5/4 has wrapped with a pending native
zero. End's visible return still requires the new native setup and later
request/wait; no additional playback reply is supplied by these CPU-only proofs.

The standalone RAM dumps in these runs follow the runner's additional1000
admissions or trap. Use complete archives/boundary diagnostics for their
earlier pre-instruction contexts. Treating the later SRAM as a pre-read stack
was a test-fixture hypothesis disproved by the coherent archive comparison;
guards were retained and tests now use the correct archive memory.

### 2026-11-03 — native End returns to Home

CONFIRMED [fourth programming](fourth-audio-programming-evidence.md) records its
own FIR/MED/AM6→7/operation/prefix/838 actions, with no playback input or DSP
completion. The finite third tone convention then observes actual request55699,
its authored1 poll and native Sleep2. [Queued CPU zero/FF outputs](keytone-cycle3-power-output-evidence.md)
bind the same request/wait and preserve unknown upper11; actual timer2F548
disproves copying the earlier2F5DC timer assumption.55 consumer,111 output-owner
and27 authority checks pass0skip.

CONFIRMED [native End back to no-SIM Home](native-end-home-return.md), frame31,
with UI17/kind0/0800DECD and original setup/entry/exit/softkey handlers. Early
Home state199735093 still has released End-up in ring5/6; after another million
admissions, state200735093/device435948215 remains Home, frame32, ring6/6 drained,
five callbacks and eight released edges. All source hashes remain unchanged.
The native image visibly says “Plaats SIM,” Opties/SOS. No host-drawn Home or
guest patch is used. Every previous virtual input stays spent.

Five normal shared-window dummy-SDL Home preview/save/load checks pass0skip,
preserving all scaled native pixels and full histories without executing the
guest or publishing contacts. The final current launch/shared/UI/state/profile/
routing group passes159 checks0skip. Shared physical keyboard, later cycles,
SIM-present operation and physical audio remain open.

CONFIRMED current-profile fresh reset→NoSIM→internal Star also completes at
196608230 admissions/device226715639, frame19 and two callbacks, with no source
changes, guest patches, class upgrades or reused NVRAM. Its563.967s duration is
one concurrently loaded run, not a new matched performance result. See
[performance scope](performance.md) for the independently matched improvements.

## Static leads awaiting native arrival

The dated initial leads below are historical and superseded by the accepted
display/key-label evidence above; unvisited peripheral behavior remains open.

These are not runtime acceptance claims. Raw LCD code has byte command/data
ports `0x90009000/0x90009100`, halfword status/start registers, and word layer
descriptors. Initialization/flush code agrees on 128x128 geometry; RGB565 is
STRONG INFERENCE from native color conversion and halfword stores. Firmware
must create its own buffers and descriptors. Keypad code reads active-low
halfwords at `0x80110004/08/0C`; phone labels remain UNKNOWN.

Disproved decompiler hypotheses: C folds prior keypad state to `0x2662`, but
raw `0x081D49BA/0x081D49EC` load the previous RAM snapshot. C marks
`sub_1D2620` nonreturning, but raw code returns at `0x081D2638`.

## Native IMEI, reusable requests and saved-latch correction — 2026-11-03

**CONFIRMED:** five independent new audio epochs4..8 now carry native matrix
input through `*#06#`. Original secret handler `0804395C` sends09F4 and registers
09F5 callback `08069021`. The actual callback executes at `08069020`; frame47
renders `IMEI:135790246811222` and `SVN:010 01`, matching native UTF16 storage
and RGB565. This identity comes from the explicitly virtual native-validated
provisioning slot, not the physical handset's factory identity. No secret-code
shortcut, CPU patch or generated handset graphics is used. Shared physical
keyboard acceptance remains distinct from these internal matrix events.

The clean Hash continuation matches the earlier changed-source seed exactly
apart from archive creation time: every CPU/graph/blob payload and diagnostic
agrees. The original manifest's concurrent `sim_dma.py` change is retained.
The clean replay and subsequent IMEI pilot each have unchanged source hashes.
Seven configured Hash/IMEI regressions pass, including complete five-epoch
roundtrip, separate spent7/2 budgets and native rendered text/frame checks.

**DISPROVED:** a consumed AM slot must be zero. Native dequeue leaves stale
callback bytes. Request5 reuses slot1 after the eight-slot wrap; capture of the
drained baseline plus three genuine enqueue stores proves the fresh token.
The separate four-slot register queue also wraps without resetting its monotonic
counter. All prior request histories and unknown DSP/AFE masks remain intact.

**CONFIRMED defect and correction:** the shared serializer's generic host-field
exclusion accidentally omitted the guest `BPIRegisters.output` latch. V27 now
includes it explicitly and validates low10 integer/unknown-None states. Exact
older archives retain unknown None and reject reconstructed zeros; a relevant
functional read stays diagnostic. Seven configured regressions pass. A new
genuine persisted cold capture preserves the actual native zero. Earlier state
comparisons did not detect that omitted scalar; they cannot establish its lossless
preservation. Other OT-208 object fields matching generic host names were audited;
the remaining exclusions are machine infrastructure.

The same persisted cold boot natively reads, checksums and updates two protected
files from its external NOR/codec container. Complete cold Home/settings durability
is still open. A virtual test SIM independently executes native ATR and SELECT/
GET RESPONSE send/receive DMA; SIM-present Home is still open. Native long-End
is observed from Home, with further shutdown cleanup under investigation.

See [runtime milestones](runtime-feature-milestones.md),
[request evidence](request-audio-cycles.md), [epoch state evidence](audio-epoch-states.md),
[persistent storage](persistent-storage.md) and [raw UART wires](serial-interfaces.md).

## Native cold-boot and shutdown continuation — 2026-11-04

**CONFIRMED:** the local TEST SIM fresh reset executes46 complete native APDUs,
including the16-byte BCCH read, then the original mode2 SHERIF bit0 clear.
The clear leaves the other15 bits unknown. Continuing unchanged code reaches
a real timer IRQ between GPIO sample770 and its bit extraction. Only the
selected NACK bit is known; R0's other DIN lanes remain opaque. Interrupt-safe
save/restore confinement is the next blocker, and SIM-present Home is open.

**DISPROVED:** a fixed SP+74 return slot or automatic GET RESPONSE caller covers
every SIM receive. The actual registered SIM task has multiple native frames;
STATUS also receives through the primary APDU caller. **DISPROVED:** the new
SHERIF consumer is an OR1 at5800077A. Archived runtime and raw instructions
identify a bit0 clear at5800037A/080ED036. The older OR1 owner remains separate.

**CONFIRMED:** persisted boot's second receive job completes548 native software
results using1644 explicitly virtual underflow words. Its original CPU then
stores1096 as the next issue limit, with actual pre/store/commit/return evidence.
No host limit write or DSP completion is supplied; the original164 and new548
DSP commands remain pending. Later output/input epochs remain separate guards.

**CONFIRMED:** native long-End shutdown proceeds through receive cancellation,
Feeling_Off resource99 programming, its own start/wait/stop and off13 partial
clear. Its following analog test needs no new zero: known low bits1F prove
every compatible halfword nonzero. The original eight instructions converge
without using unknown upper bits, reaching the next low2 clear. Final native
storage drain, RTC command and virtual off remain unvisited.

**DISPROVED:** a retired temporary MED parameter buffer must remain equal to its
admission bytes. Native MED returns and reuses it. Fresh request admission still
checks it; completed receipts bind captured provenance and immutable catalog/
resource bytes. **DISPROVED:** a nonzero test requires a fully known register.
Known nonzero low controls suffice when the exact native path discards unknown
lanes before any functional use.

**CONFIRMED performance scope:** identical native canvases can reuse immutable
host RGB conversion while all source reads, validation, hashes and callbacks
remain active. The measured repeated-transfer workload improves97.46%; complete
native-state controls agree. This is not a measured overall emulator speedup.

See [CPU confinement and actual boundaries](cpu-control-confinements-v38.md),
[shutdown stop evidence](shutdown-resource99-stop.md),
[receive job evidence](receive-job-epochs.md), [SIM evidence](virtual-sim-card.md)
and [performance measurements](performance.md). Physical FM/DSP data, complete
cold Home/settings durability and shared physical-keyboard acceptance remain
UNKNOWN or open; prior no-SIM Home and native IMEI acceptance are preserved.

## Native interrupt resumes FM and SIM initialization — 2026-11-04

**CONFIRMED:** [the IRQ spill/restore owner](fm-irq-spill-evidence.md) now runs
the real timer interrupt at FM sample770, the native context save, an existing
SIM diagnostic and the native exception return before the original FM
extraction. It introduces no read value or timing change. The normal archive
at CPU100336454/device111861536 retains both unknown saved copies and all
previous FM/SIM histories. Functional/DMA reads and fetches of those lanes
remain diagnostic until actual known-source stores overwrite them.

**DISPROVED:** the task observer needs the entire saved general-register
payload to record dispatch. Fresh bounded header/return-PC reads preserve
the original evidence while leaving unused opaque R0 untouched. Essential
unknown flags, frame kind or resume PC still reject. The configured combined
IRQ/observer/predecessor suite passes85 cases without skips.

The unchanged final-source continuation observes64 test-card transactions
and896 completed FM masks before a new receive-input context diagnostic at
081835CE. The saved-state path now bypasses the100-million-admission boot
prefix during investigation. The original underflow consumer's new native
slot/caller must be proved before supplying another test word. Native
SIM-present Home and final shutdown remain open.

## Registered receive callers and the next scan window — 2026-11-04

**CONFIRMED:** the TEST SIM path now executes its first nine selected virtual
words through the original conversion, filtering and three result publications.
The [registered NVRAM caller proof](receive-nvram-caller-context.md) binds its
actual saved task frame and digital timing request. No BPI initial-setup ledger
is inferred. The resulting normal archive is at CPU101064171/device112589253;
the later clean deferred boundary reaches66 test-card transactions, PC0818365E,
CPU101223566/device112748648. This slice supplies no deferred word at that new
caller until its separate proof is checked.

**DISPROVED:** receive callbacks always inherit MMI's literal high registers.
The actual interrupted NVRAM task supplies different unused values.
**DISPROVED:** callback R8/R9 must correspond to saved R8/R9. The native IRQ
save code stages saved R5/R6 into those temporaries. The proof retains that
actual mapping and the saved R11/frame pointer. Erasing the tagged703-frame
receipt cannot turn it into the older676-frame legacy case.

**CONFIRMED checked scan slice:** the persisted second job now retains1096
new pending command records and1095 original-CPU software results/3285 virtual
words. Its actual first credit store/return remains1096. Native pending/active
startup-audio branches and one real omitted-marker transition retain their
own request, FIFO, timing and historical joins. No audio reply, marker event,
DSP completion or further credit is supplied by those receive guards.

Independent immutable validation groups pass101 checks without skips and152
checks with one unconfigured older raw-capture fixture skip. That skipped case
is not counted as passed. The latter group includes the real registered-task
nine-word execution/archive cases and the existing Home, Hash, native IMEI and
headless shared-preview regressions. Later receive credit, SIM-present Home,
full persisted reboot/settings durability and final shutdown remain open.

## Deferred receive, original credit and final cleanup — 2026-11-04

**CONFIRMED:** the registered NVRAM task also owns the first deferred triplet.
Its distinct ARM saved frame, FIFO marker and actual timing epoch execute all
three selected words through unchanged firmware. A later continuation reaches
72 test-card transactions and73 completed payload transfers. Its next IDLE
fence remains diagnostic because the old boot proof requires zero DMA starts.
**DISPROVED:** that fence can be handled by declaring the reset DMA owner quiet
again. The latest completed transfer retains CPU-authored START8000 and its
card reply is still pending; earlier native STOP/ACK receipts remain intact.

**CONFIRMED:** the second receive job executes its empty1096 triplet and the
original CPU credit addition1096→1644, with pre/store/commit/return receipts.
All3288 words remain deliberately virtual; all1096 commands remain pending as
DSP work. Output/input1097 is the next separate boundary, not inferred credit
from a RAM limit. See [the append-only credit chain](receive-job-epochs.md).

**CONFIRMED:** the separate shutdown path executes the queued final analog
zero, one selected test input and its exact AFE clear. Complete normal archives
retain both unknown upper masks and every previous spent budget. It reaches a
later SIM retained-zero probe, before final storage/RTC/off receipts.
**DISPROVED:** the programming owner's passive accepted-write cursor is sealed
request content. Subsequent unrelated accepted stores advance80482→81164;
qualification allows only this typed monotonic change while preserving the
original captured source/hash. All semantic changes still reject. See
[final cleanup evidence](shutdown-final-cleanup.md). SIM-present Home, settings
durability and final power-off remain open.

## Completed SIM transfer and the next interrupt fence — 2026-11-04

**CONFIRMED:** fresh replay observes the existing DMA owner's actual W32
status-zero read, then executes the exact native IDLE discard/store/clobber.
Its separate receipt and fence preserve all73 transfer records,72 previous
native cleanup pairs, retained START8000 and the still-pending card reply.
The original boot-only fence and reset DMA owner's retired state are unchanged.
The normal archive at CPU102033965/device113559047 retains the original logo
and no key event; this is initialization progress, not SIM-present Home.

The existing timed reply then wakes the original interrupt path. The unchanged
continuation reaches a separate IRQ-side discarded read at40000F7E, before
the latest native transfer cleanup. That older fence still requires zero DMA
starts and remains diagnostic. **DISPROVED:** the first fence's proof also
establishes the interrupt fence, or a pending reply may be consumed early to
make the earlier fence eligible. See
[the complete native/status evidence](sim-dma-completed-emi-fence.md).

## Separate interrupt and shutdown SIM paths — 2026-11-04

**CONFIRMED:** the first completed-transfer IRQ fence executes its original
LDRH/MOVS3 discard and normally saves at CPU102034079/device113588463. The
existing73 transfer records, status13/IDLE1 and old186 IRQ receipts remain
unchanged. Its pending SIM reply had actually fired before the wake; the
separate proof binds that observed response evolution. See
[IRQ recovery evidence](sim-dma-irq-recovery-fence.md).

**DISPROVED:** every later post-DMA IRQ is another SIM response. The next
captured IRQ follows native CTIRQ1/hardware0 wake190 before the card deadline;
card metadata remains identical to status22/IDLE2. The one-shot earlier
response guard rejects it. Further pending-card fence support remains a
separate evidence task, not a fabricated early card reply or global DMA reset.

**CONFIRMED:** shutdown's later SIMON test uses the previously authored virtual
OFF0 low controls. Original LSLS31 discards the unknown upper14 bits and takes
the native fast return in five admissions, without another command, reply or
IRQ. Original NVRAM/disk/FS calls then return and the native RTC driver accepts
PDN2=0080 and BBPU430E→4308 with keysA357/67D2. Current storage is idle after
286550 native program requests and9 erases; raw return values remain raw.
The physical PMIC response is UNKNOWN. The separate virtual board-off policy
and durable-host acceptance are checked independently. See
[shutdown SIM proof](shutdown-sim-off-probe.md) and
[native lifecycle receipts](native-shutdown-lifecycle-receipts.md).

**DISPROVED:** a passive observer's repeated hook callback always means a
second native call. Saving after its observation but before the original
instruction requires an exact replay at the same PC/tick/registers/frame/task/
storage/code. That one replay is idempotent; a later call or any semantic
change still rejects. The actual saved entry resumes its original PUSH once
and roundtrips without adding or reconstructing a receipt.

## Post-shutdown reboot diagnostics — 2026-11-04

**CONFIRMED host defect:** normal cold reboot from the accepted shutdown
container reaches its native queue send at40003E30, CPU28778668, then the
logger raises `TypeError` because its rate-limit tuple contains structured
task metadata. This is a host logging failure, not a firmware/device trap.
The [shared trace fix](../../shared/trace.md) retains the original event and
scalar keys while deriving an immutable typed JSON key for structured values.
Its exact native queue payload and filtering/rate-limit behavior have focused
regressions. The original failed capture is preserved separately.

The following diagnostic-only no-trace reboot uses the same source inventory,
copied storage and one selected bounded second-job input policy. Native record
decrypt/update proceeds, then deferred receive at0818365E diagnoses a different
interrupted task. The first nine words already sealed registered IDLE29798;
the later helper still requires DRVHISR1FB48. **DISPROVED:** that cold deferred
callback necessarily interrupts DRVHISR. Actual IDLE saved-frame inheritance
and a normal pre-read archive are required before extending the narrow caller
proof. This run does not establish a full post-shutdown reboot to Home.

## Persisted cold Home and separate reboot tail — 2026-11-04

**CONFIRMED:** the first persisted cold lineage reaches the exact native
Home checkpoint at0801C642, CPU85606503/device146927044, with original
Plaats SIM / Opties / SOS pixels and all17 read-only setup/keypad guards.
It retains1124 pending replacement commands/3357 virtual words and all164
original pending commands. **DISPROVED:** completing the background scan is
required before Home. The later finite continuation reaches1644 pending
commands/4929 words without declaring DSP completion. The cold first key's
different audio allocation remains a separate acceptance task.

**CONFIRMED:** normal traced reboot of the exact later post-shutdown container
passes the earlier structured logging failure and the registered-IDLE deferred
consumer. The old final triplet belongs to the original provider even after
four replacement commands have been captured. **DISPROVED:** a shared deferred
PC alone establishes replacement ownership. A narrow pre-nine delegation
executes the original final three reads, preserving old480 words/all164 pending
and replacement zero words/four pending. The replacement's genuine next
timing/FIFO geometry and full post-shutdown Home remain separately diagnostic.
See [reboot evidence](post-shutdown-persisted-reboot.md).

**CONFIRMED:** V46's separate pending-card IRQ category executes the original
LDRH/MOVS3 after actual CTIRQ1/hardware0 wake190, with no card publication,
memory store or new input. A subsequent unchanged run reaches77 TEST SIM
transactions and a different published-response IRQ. Its old archive contains
no prospective publication receipt; **DISPROVED:** current response bytes
justify reconstructing that missing event. See
[pending IRQ evidence](pending-sim-dma-irq-fence.md) and
[grouped validation](cold-home-validation.md).

## Prospective TEST SIM response proof — 2026-11-04

**CONFIRMED:** replay from the genuine pending76 archive observes the actual
controller publications76 and77 before admitting response77's IRQ discard.
The passive begin/finish receipt joins the accepted native DMA status and IDLE
proof to the actual before/after controller hashes and hardware3 wake. The
original LDRH/MOVS3 executes at CPU102363449→102363451 without stores, new card
bytes, status, timing or IRQ. Earlier73-response and76-pending owners remain
separate and unchanged. The old already-published77 archive still cannot
reconstruct this receipt. See [publication evidence](sim-t0-publication-receipts.md).

**DISPROVED:** a future-phase DMA proof should be evaluated with an invented
observation time just before a due deadline. Its original future contract
remains strict; the new passive publication validator has an explicit due
phase using the actual device clock and earlier DMA completion bounds.
V47 retains complete publication/discard roots and actual host callback
bindings. Its234-case gate,69-case independent integration and three native
IMEI regressions pass without skips; their counts overlap. SIM-present Home
and physical SIM/radio/network behavior remain unestablished.

## Cold-key player and post-shutdown receive receipts — 2026-11-04

**CONFIRMED:** the native cold-Home Star path allocates its first synth handle
at12700, rather than the earlier12748. The actual registry, R4 store operand,
startup asset, callbacks, player and MED frame agree. **DISPROVED:** the older
heap address is a fixed peripheral identity. The existing first-stop provider
now seals the observed pre-store R4 and requires its own exact byte address;
later registry changes cannot rebase it. Its original finite input budget and
old native histories remain unchanged. See
[the allocation evidence](cold-first-wt-allocation.md).

All seven virtual notifications/42 H16 inputs and native control3 execute.
The clean pre-read state at CPU85631296/device146988594 retains actual
current2/previous1002 receive flags and queued AM shutdown callback, before
VBI839 and native player-state2. That distinct RF/audio overlap remains strict;
neither final audio cleanup nor a visible cold-key Star is claimed.

**CONFIRMED:** post-shutdown first-nine timing/FIFO metadata differs from the
earlier persisted seed but retains the same native callback shape. Its first
device tick and actual three-row FIFO source now validate the retained receipt;
the deferred consumer joins that source by one frame and three queue rows.
The original CPU executes all12 already-selected virtual words, conversion,
filters, result publication and old-job software cleanup. All DSP commands
remain pending. **DISPROVED:** absolute earlier frame630/FIFO578 constants
are intrinsic to this later reset. The validator also retains the explicit
first-input≤last-immediate-input chronology bound, including a regression for
an earlier same-frame timestamp. See [post-shutdown evidence](post-shutdown-persisted-reboot.md).

The unchanged continuation reaches its real first548 empty-input boundary at
CPU73168740/device122668555 with1641 words and548 pending replacement commands.
Its frame766/767 and FIFO1125/1124 differ from the older credit guard's absolute
coordinates, which still reject it. This is the next bounded credit-context
investigation; no extra word, receipt, credit or Home assertion is invented.

## Native first credit and post-shutdown cold Home lineage — 2026-11-04

**CONFIRMED:** the first548 boundary uses its actually completed547 receipt,
including native frame/FIFO/timing metadata. Three already-selected virtual
words execute, then the original CPU adds548 and stores1096, with observed
entry/store/commit/exit/return. No host store, clock correction or inferred
credit is used. The coherent return is CPU73491225/device122991040 at0819BA50.
**DISPROVED:** a guessed caller PC at the second half of a Thumb BL is an
executed instruction boundary. The failed capture is retained; the successful
fresh replay follows actual observer entry and original native instructions.

**CONFIRMED:** normal complete-state continuation of the genuine clocks0
post-shutdown volume reaches the stock17/17 no-SIM checkpoint at0801C642,
CPU85199092/device146931997, with original Plaats SIM pixels. The original164
and new1128 DSP commands remain pending;3369 deliberately virtual words are
spent. No contact beyond configured boot edges, guest patch, request-age
reconstruction or job completion is introduced. An independent single final-source
reset→Home run now reaches the identical CPU/device clocks and pixels from
the same post-shutdown storage. Its full graph differs from the resumed
lineage only in54 host execution batches; native state is not normalized.
See [the scoped Home evidence](post-shutdown-cold-home.md).

## Warm native menus and language selection — 2026-11-04

**CONFIRMED:** released internal OK opens original Menu-opties at36E4/frame56.
Four Down contacts and OK enter Instellingen at2329/frame77, with a real
key-ring wrap and retained independent audio epochs. Further original menus
open Display, More settings and Languages. **DISPROVED:** screen IDs plus an
old capture's Home label imply that the LCD already shows Home; the earlier
snapshot still showed the editor until its native draw/ring drain completed.
Current menu regressions compare actual pixels, handlers, callbacks and clocks.

**CONFIRMED:** choosing English through that native list changes visible labels
and native exported storage. The pre-selection container remains exactly
eeeb4f…18409; the changed container is350869…ef31, retaining nine native
sectors/four approved virtual blocks. Export follows native execution without
direct language/text/NVRAM injection.

**CONFIRMED:** an independent single-source run starts CPU/device clocks0 with
a protected350869…ef31 container and no warm state. The original firmware
reaches all17 no-SIM guards at0801C642, CPU85254646/device146575302, and renders
English **Insert SIM / Options / SOS**. Frame8 raw SHA256 is0f0ffb…ff965;
the complete archive is3823dd…543d7. The copied input stays unchanged; native
protected files complete two decryptions/two encryptions. Original164 and
replacement1116 DSP requests remain pending with3333 virtual words spent.
No extra contacts, guest patch, host text or history reconstruction is used.
The native language setting therefore survives fresh cold boot. See
[menu/settings evidence](native-menu-settings.md) for exact hashes and limits.

## Native TEST SIM Idle and bounded host costs — 2026-11-04

**CONFIRMED:** the unchanged original V47 SIM run, with only increased trusted
host graph capacity, reaches native Idle screen11001/2AF9 at CPU206862495,
device334968224. Frame51 reads Searching with Radio/Dir. Raw code, original C
and family Idle definitions agree; digits/Star/Hash have DOWN handler08027E7D.
The released matrix retains only its two boot edges. The run continues to its
original CPU221223769 ceiling,123 native LCD transfers,139 card/DMA transactions
and8208 existing virtual words, without error or additional inputs. No network
registration or executed SIM-present key is claimed. See [native SIM Idle](sim-native-standby.md).

**CONFIRMED:** the earlier save failure was the host's100000-object graph bound,
not a firmware trap. A trusted OT-208 adapter now permits up to200000 complete
objects while ordinary adapters, ZIP-member and byte bounds remain unchanged.
Normal restoration preserves the actual100030-object141M and109060-object
Idle states and native twin continuations; no history is clipped or rebuilt.
See [capacity evidence](save-state-graph-capacity.md).

**CONFIRMED:** two developer-only T0 events caused about15.24MB of a17.11MB
busy50k trace. Bounded current/latest projections retain fresh proof hashes
and reproduce all918 events after the declared projection; full functional
graphs remain identical. Three paired controls reduce JSON by89.01% and have
39.11% median paired elapsed reduction for that traced workload only.
Full snapshots, functional guards and saved histories are unchanged. The
earlier comparator-loop candidate remains rejected. See [performance](performance.md).

**CONFIRMED:** the SIM-present first key uses allocated startup player127D8. Its
guarded stop context passes, but an older fixed host memory-hook range misses
the actual byte127D9. **DISPROVED:** dynamic source validation alone fixes
observation when the installed hook still covers only older addresses. The
host now binds and restores its excluded hook from the continuously captured
pre-store handle. An independent fresh Idle→Star replay retains exact original
store/commit ticks334979512/513 and executes all seven existing notifications,
the native clear/control3/VBI839 and software state2. No new virtual input is
introduced. The next real blocker is a missing prospective completed-SIM-DMA
status receipt at40000ED0; visible SIM-present Star remains open. See
[allocated write observation](first-wt-write-observer.md).

The frozen queued/stopped-receive, T0-trace and capacity source3c02c943 passes
47 shared-state cases with10 deliberate external/native deselections, and26
targeted native cases with102 deliberate deselections; no selected case skips.
These include both receive phases, complete large SIM states, T0 projections,
native IMEI and English cold-Home restoration. The additional SIM Idle suite
passes5 cases. The write-observer follow-up passes2 active SIM cases,1 strict
no-service case and2 existing cold controls across documented invocations.
Counts overlap earlier component gates; the source receipts and failures are
retained rather than summed into a claimed full-suite result.

**CORRECTION:** the native right softkey is Dir.; the earlier Menu transcription
was a visual error. Original inspection, shared-window LCD crop and post-run
native image have identical RGB hashf2dc9f…8922e. Screen2AF9 and literal
handler0809EE21 remain confirmed; the label does not supply a new handler
identity. Normal CLI/shared UI loads this complete state, presents matching
native pixels and saves a fully resumable result after one ordinary quantum,
with no contacts, events or OS input. See [shared preview](shared-host-window.md#native-test-sim-standby-preview--2026-11-04).

## Sealed first cold tone and pending receive joins — 2026-11-04

**CONFIRMED:** first cold tone programming uses the actually stopped/reopened
handle12700 and MED request12820 from its suspended caller frame, with the
original Wood asset/format and ILM pointer. **DISPROVED:** the historical
MED127D8 allocation is a fixed device address. At the first native FIR store,
a single descriptor seals the actual first-stop request, caller, MED/ILM words
and verified code. FIR/MED/operation/VBI retain that same source; current
registry bytes cannot recreate it on later load. ExactV48 states require the
field, while older unissued/legacy12748 states retain their evidenced shape.

The pending first Wood AM packet coexists with job2's actual callback. Its
separate proof joins the fresh output owners and previous stopped receipt;
the same selected3+9 words execute unchanged native conversion/queue code.
No credit, DSP completion or new word budget is supplied. The following
native operation/configuration and838 output reach081880E6,
CPU85665353/device147315499, with3393 virtual words, nextlogical1132 and1136
pending commands. Both first keytone test inputs remain unissued at this
boundary. See [programming evidence](cold-first-tone-programming.md) and
[pending receive join](receive-pending-first-tone.md).

The frozen V48 sourcef0fc4918 passes an independent five-case native integration
in152.72seconds, zero skipped: existing native IMEI3, English cold-Home complete
restore/256-step continuation, and the actual deferred first-tone callback with
complete graph restoration. Source hashes remain unchanged. The original
312-case programming/state/legacy gate and focused hardening/native gates are
recorded separately; their counts overlap and no full-suite result is implied.

## Fully cleaned SIM IDLE and first cold keytone wait — 2026-11-04

**CONFIRMED:** after all139 native payload/STOP/ACK sequences, retained START
is0 and the test card has no pending response, byte, deadline or IRQ. The real
W32 read at40000E9A already returns0 from SIMDMA. The old last-SEND/pending-card
receipt cannot qualify this state. A separate prospective observer captures
that accepted read and its actual139-history/IDLE-frame/code source, preserving
the reset owner's known_quietFalse/global_statusNone and188 prior reads.
**DISPROVED:** inventing another response or projecting an earlier publication
is needed for this IDLE branch.

Fresh accepted status is CPU206885687/device334992119. Exactly27 native
admissions later, the original discarded EMI read qualifies; its three native
instructions reach40000ED6, CPU206885716/device334992148, with only the known
SRAM store and unchanged card histories. Normal complete states preserve the
receipt and finished discard. Loading an already-past read cannot supply its
missing receipt. The following F7E interrupt-wake check remains diagnostic;
no new status, card event, IRQ or physical data is supplied. See
[retired DMA evidence](sim-dma-retired-emi-fence.md).

**CONFIRMED:** the cold first-keytone guard joins the same sealed descriptor
across FIR/MED/operation/838 and uses the actually captured handle/MED request.
The existing idle0 input is issued once; unchanged firmware stores fresh MCU1,
reads its own1, and calls Sleep2 at CPU85665368/device147315514. Reply2 and the
sleep return remain unissued at the checked boundary. The following RF1132
callback stays separate. No field, budget, input value or request is invented;
see [first keytone evidence](cold-first-keytone-start.md).

The retired-source leaf/prior gate passes167 cases0skip; installed actual
read/discard/full-state cases8pass0skip226.68s. Four additional migration cases
pass0skip31.31s using a normal V48 reset archive: its required cold field must
remain present even when None, older identities cannot import future observer
fields, and new resources are unissued. The keytone prefix passes22 new plus98
legacy cases and a separate installed/full-state case0skip. Final combined
source4db8268e passes four native integration cases0skip101.63s: existing IMEI3
and the real cold idle→start→Sleep prefix with full-state restoration. Source
hashes stay unchanged; component counts overlap these invocations.

## Cold first-key dispatch and retired SIM wake continuation

**CONFIRMED:** the first cold tone's sealed native descriptor joins actual
receive callbacks1132..1139, the original zero/FF outputs, Sleep2 return at
CPU85682720/device147635391 and its existing reply2. Native Star handler
08027EC1 executes at CPU85686985/device147639656. All1144 pending command
records and the first stop7/42 budget remain intact. No additional contact,
guest patch, request reconstruction or hardware reply is supplied. Visible
cold Star remains open at receive1140. The active32, normal22, final component81
and actual runtime2 groups pass with zero skips; their scopes overlap. See
[receive/first-tone evidence](receive-active-first-tone.md).

**CONFIRMED:** a separate retired139 SIM IRQ-discard proof joins the completed
native status/IDLE history to actual Sleep1743, its CTIRQ2 wake and unchanged
copied instructions. The original halfword read reaches F82 at
CPU206885830/device335128232 with no new status, card response, IRQ or input.
V50 archives preserve the complete observer graph. One unchanged immutable
source passes233 component/prior cases,8 installed/native cases,5 V49 migration
cases and4 earlier V48 migration cases, all with zero skips. The next IDLE read
has different incoming scratch registers; its own liveness evidence remains
separate. See [retired IRQ evidence](sim-dma-retired-irq-fence.md).

## Global default-allow HLE caller policy

**EMULATOR POLICY, explicitly selected by the user:** implemented OT-208 HLE
services are available to every caller unless documented misuse creates an
explicit blacklist entry. The global blacklist is empty; no actual known-misuse
caller is identified. New service names and previously unseen caller addresses
do not require enrollment. Unknown service implementations remain unsupported.

**CONFIRMED in the implementation:** supplied-clear SECRO and virtual NVRAM
create/update/read use one shared gate. Fixed SE caller checks, the NVRAM outer
caller list and codec/persistence caller-address equality checks are removed.
The existing native frame decoder now obtains read from direction and
create/update from the saved selector, independently of caller identity.
The raw writer/reader layout and supporting reference C are recorded in
[NVRAM evidence](nvram-evidence.md). Record extents, code/ABI validity, checksums,
runtime path/seed ownership, transport completion and unknown-cipher diagnostics
remain independent service requirements.

**DISPROVED as an authorization rule:** an unfamiliar return address alone
establishes misuse of these services. The earlier observed-site lists supplied
no such evidence. See [HLE access policy and validation](hle-access.md).

## Persisted cold Star and second retired SIM status loop

**CONFIRMED:** the retained first-tone return/reply and existing finite RF
inputs now let the original number editor render `*` after persisted cold Home.
The immutable native frame13 at CPU87045111/device152005985 has the same raw
and RGB hashes as the accepted warm Star editor. Native callbacks18/kind1 and
18/kind0 execute, and the internal contact remains released. Physical keyboard
and a latest-source cold-reset lineage are separate claims. Saving this new
frame reaches the200000-node host limit; it does not yet establish a complete
Star archive. See [captured cold frame](persisted-cold-star-frame.md).

**CONFIRMED:** the next retired SIM IDLE read's changed incoming R1/R2 values
are overwritten by the original E9C/EA2 instructions before use. They remain
recorded verbatim, while the post-prefix R2, frame, code and fresh read receipt
remain required. Genuine status2 reaches ED6 with only its known SRAM store;
an already-past ineligible read cannot be repaired by loading it. No status,
card reply, IRQ or policy value is supplied. See
[scratch-register evidence](sim-dma-native-status-scratch-registers.md).

The replied-receive group29 and captured-frame group5 pass with zero skips.
The scratch/raw group80, actual native/state group5 and combined component146
pass with zero skips (scopes overlap). Final immutable5996a21c integration40
passes with zero skips in227.44s, including the two genuine SIM archive cases,
actual RF3+9 reads/full-state restore and the global default-allow contracts.
Its source hashes remain unchanged. The following CTIRQ1 wake and larger
Star archive remain separate work.

## Complete cold-Star state and observed SIM timer causes

**CONFIRMED:** normal execution from the genuine native12 checkpoint recreates
the original cold Star at exactly CPU87045111/device152005985/frame13.
The trusted host node limit increases to500000 while ordinary100000 limits,
ZIP-member limits and256MiB byte bounds remain unchanged. The complete archive
contains354133 nodes,63 members and223215494 uncompressed bytes; its35099112-byte
file is SHA256`e1a61967e52d629c5c4724d42280ef5433f6f233841b48b50b6c6cda1d2e2aef`.
Normal restore compares the full graph, and256 further native admissions on
original/restored phones still compare exactly. No input budget, history or
alias is removed. Source hashes stay unchanged. See
[complete Star archive](persisted-cold-star-archive.md).

**CONFIRMED:** the following virtual SIM wake comes from CTIRQ1/hardware0,
not the prior CTIRQ2/hardware1. Its actual pulse/wake/source and original
discard instructions support a closed v2 receipt. Earlier v1 CTIRQ2 records
remain unchanged, with event-counter freshness checked separately per line.
The original F82 tail executes without a new status, response or IRQ.
The29 new,66 prior and5 native/state cases pass without skips; see
[observed timer causes](sim-dma-observed-ctirq-causes.md). The pending native
Star subsequently reaches first Wood/FIR and a separate MED frame-layout
check; that request remains preserved for further evidence.

**MEASURED:** private read-only native-request inspection uses31.964% less
median process CPU in the balanced25000-admission/four-output window. All
four complete83801-node graphs and245 ordered events match; no source or
guest behavior changes during a run. Public detached snapshots and captured
progress ownership remain unchanged. Qualification chooses a fast path,
without denying HLE callers. See [request performance](borrowed-request-performance.md).

## Native TEST SIM Star through packet padding and EVTENA checks

**CONFIRMED:** the saved SIM-present first Wood request differs from the earlier
cold packet only in ABI padding. Raw producer0810B7E0 requests an uncleared
allocation and writes the27 declared bytes using their actual byte/halfword/word
widths. The nine padding bytes remain ordinary allocated contents. All36 actual
bytes are now sealed and hashed, while declared fields remain strict; the five
live actors compare against that sealed packet. Earlier v1 records and the
legacy24-byte path retain their data/shape. See
[packet evidence](cold-first-tone-packet-padding.md).

**DISPROVED:** a TDMA event-enable bit uses the controller hardware-mask index.
EVTENA CTIRQ1/2 uses bits1/2; controller lines0/1 use bits0/1. Native3007→3006
disables DTIRQ while CTIRQ1 remains enabled and actually pulses. The corrected
live/saved proof follows this mapping and the original F82 discard. No enabled
bit, pulse, status or card data is invented. See
[enable-bit evidence](sim-dma-ctirq-enable-bits.md).

**CONFIRMED:** the retained internal Star reaches its actual glyph at
CPU208107642/device340088224/frame56, screen2AFA, Save/Clear. There are64 black
body pixels; raw canvas SHA256 is
`7c7043adfad82e886450f2d4b57fc3931bf01c1cc9fef5f82e2d633725f7d900`.
Its complete109250-node archive, SHA256
`e05c3720097fa547e762a46f4d8e0d42972b4e1b8ef71e800b9ca0d26e8e7c5c`,
normally reloads with exact graph equality. All139 card/DMA histories, first
WT7/42 and first-tone0/2 budgets,8208 receive words and2740 pending DSP commands
remain intact. No new contact, reply, history or policy is added during the
continuation. See [native SIM Star](native-sim-star-transition.md).

The earlier154500 state had a Star text buffer but zero black body pixels.
It is preserved as a partial editor, not rendered-glyph acceptance. Inspection
of the actual PNG corrected the premature milestone label; original captures
remain unchanged. Physical host-key acceptance remains separate work. The
accepted glyph archive already contains ring2/2; the older partial editor's1/2
was mistakenly transcribed into its release description.

**CONFIRMED:** a100000-admission no-contact continuation preserves ring2/2,
the released matrix, the rendered Star and all139 SIM transfers. No additional
release is needed. See [SIM key evidence](native-sim-star-transition.md).

**CONFIRMED:** native no-SIM RSK handlers reach screen36EE, “Alarmnummer
bellen?” with Ja/Nee and the firmware's112 buffer. Before the queued Yes
callback, its native prompt tone sets CON1 from900 to93C. The original
startup-only configuration receipt must retire so ordinary documented R/W
mute/ramp configuration can continue; this supplies no audio-engine result.
See [SOS route](no-sim-sos-call.md).

**DISPROVED:** the second WT stop always belongs to player12748. The SIM
lane's actual pre/store/commit belongs to the registered127D8 player, with
the same native callbacks and Wood asset. Follow the sealed first-request
identity and rebind only its bounded byte-write watch, including after load.
All seven native notifications/42 inputs complete and the clean pre-VBI state
normally restores with exact graph equality. The next audio-off control still
assumes12749; it remains diagnostic here. See
[registered second stop](second-wt-registered-stop.md).

**UNKNOWN:** outgoing SOS acceptance, cancellation and the complete SIM,
speakerphone and connected-headset matrix. Reaching a confirmation screen or
completing tone cleanup does not establish a call or cellular service.

**CONFIRMED:** the registered second stop's audio-control2 clear follows its
actual127D9 stop byte. Native state2 is reached. Its next wake is GPT0/hardware9,
not CTIRQ1/2; derive the discard proof from the actual timer expiry, status,
level and fresh sleep/wake phase while preserving both older CTIRQ histories.
The Clear key is then released once, and the initial FF/zero/FF analog history
passes native nonzero and low2 cleanup. The subsequent native FIR copy is a
separate frontier. See [second clear](second-audio-off-registered-request.md),
[GPT wake](retired-sim-gpt-irq-recovery.md) and
[initial-order analog cleanup](second-analog-initial-order.md).

**CONFIRMED:** the no-SIM prompt's pending ToneOn can coexist with WT stop7/42.
The original CPU executes its queue consumer23→24 and VAFEON1 output. The
following unknown limiter word is used only in the verified same-port OR1
echo before both affected registers and flags converge. Only bit0 may become
known; upper15 remain unknown. All65536 halfword patterns follow the same
isolated native path. No voice-engine result or8kHz interrupt is supplied.
See [pending tone](wt-stop-pending-native-tone.md),
[voice request](voice-afe-requests.md) and
[limiter confinement](voice-limiter-bit0-confinement.md).

**DISPROVED:** one headset interrupt/ACK completes a stable plug event. The
original firmware starts a50-tick software debounce first. A fresh replay then
executes its timer, native unmask, second LISR, deferred EINT_HISR and AUX
callback before reaching the actual microphone-bias20 store. All139 SIM
transactions and the keypad remain unchanged; the full109293-node pre-store
state restores exactly. Microphone/ADC classification and the
[eight call cases](sos-test-matrix.md) remain open. See
[headset evidence](virtual-headset.md).

**CONFIRMED:** initial-order SIM playback now executes its actual16 FIR stores,
four MED configuration accesses, confined operation reassertion and838 output.
Its new packet has identifier3; all27 semantic bytes and all36 owned bytes are
validated. Later OP/VBI checks use retained evidence after MED frees the
packet. Native idle/start replies for this next tone remain a separate stage.
See [initial-order programming](third-tone-initial-request.md).

**CONFIRMED:** no-SIM cleanup retains the independent AM tone bit. Its AudioOff
callback leaves AM2, skips839 and still performs the native low2 control echo;
the actual MIDI player then stores state2. The next programming sequence runs
with voice active, no fabricated analog shutdown, and native CON1
93C→13C→93C. Its next idle/start wait is separate virtual-input acceptance.
See [AudioOff](audio-off-with-native-tone.md),
[native completion](native-midi-end-with-pending-tone.md) and
[programming with a retained tone](programming-with-native-tone.md).

**CONFIRMED:** headset handling emits two native microphone-bias20 stores,
completes its AUX/polarity/deferred handler, and reasserts the already authored
analogFF through its native queue. This records a distinct CPU output without
changing existing analog authority or learning unknown upper bits. The task's
IDLE name has nonzero bytes after its NUL; those bytes are retained and hashed,
not assumed zero. The next actual ADC request selects channel2/mask4 and
remains diagnostic until a separately selected test input is supported.
See [bias requests](voice-analog-bias-request.md) and
[route output](headset-route-analog-ff.md).

The coherent V55 integration gate restores genuine SIM initial-order and
headset histories and executes the next authored outputs:11 cases pass,
0 skip,391.16s. A separate no-SIM VBI/completed-lifetime/normal-archive
and missing-seal rejection case passes,0 skip,30.67s. Both use immutable
source tree ca5502cb with the external ALNL1 image; its hashes stay exact.
These12 cases validate the combined boundary, not the open call matrix.

**CONFIRMED:** both the SIM initial-order and no-SIM retained-tone paths
capture one selected idle0, an actual fresh MCU1 store, its authored poll
and first native Sleep2 call. The start2 reply remains unspent. The no-SIM
CPU also writes AAC1240, selecting its voice DAC route through documented
R/W fields without granting a voice-engine completion. See
[SIM tone](second-keytone-initial-order.md),
[retained-tone start](keytone-start-with-native-tone.md) and
[audio buffer route](afe-audio-buffer-route.md).

The combined V55 tone/buffer gate passes3 genuine firmware continuation
and complete-archive cases,0 skip,107.49s, with unchanged immutable source
hashes. Component gates separately pass100 retained-tone,138 SIM tone
plus5 installed cases, and102 AFE cases. These scopes overlap and are
not a single total. The initial staging-layout error ran no checks and is
preserved separately; only the corrected candidate is accepted.

**CONFIRMED:** the SIM initial-order tone issues its actual queued0 andFF
stores without changing older analog receipts or unknown upper11 bits.
The actual first Sleep2 then returns at kernel1780 after call1778, and
one selected start2 is consumed. No contact is added during this interval;
all139 card transactions remain retained. See
[queued zero](second-keytone-initial-zero.md) and
[queued FF](second-keytone-initial-ff.md). The later Clear callback and
ring drain do not yet establish a visibly cleared or outgoing-call screen.

The combined V55 power-output gate passes2 actual native/full-state cases,
0 skip,111.86s on immutable source hashes. Separate zero and FF component
gates pass93 and94 cases, and their installed suites pass3 cases each;
these overlapping scopes are recorded separately. No new analog bits, card
transaction, contact or virtual audio reply is supplied by these output actors.

**CONFIRMED:** the SIM Clear release drains its native ring4/4, clears the
number buffer and changes screen2AFA→2AF9. A later original frame visibly
shows Searching with Radio/Dir.; the earlier unchanged Star frame was a
rendering delay. All139 SIM transactions and the released contact history
remain intact. See [native Clear to Idle](native-sim-clear-idle-transition.md).
The first digit1 for112 reaches a fresh third-stop request; the outgoing SOS
and hands-free matrix remain open.

The combined current V55 Clear-to-Idle regression passes2 configured cases,
0 skip,64.47s with exact immutable source hashes: native pixels/key history
and actual post-reply continuation/complete-state restore. The initial
staging whitespace check ran no tests; only the corrected candidate passes.

**CONFIRMED:** headset handling creates a native channel2/mask4 ADC request,
fresh epoch15 after14, at device364431772. Its complete request archive
restores exactly. The next actual AUXEV1 occurs at device364469600,
counter4675/total-qbits11389675. Strict mode stops before sample, AUTOCLR,
completion or IRQ publication. The installed request/ownership gate passes23
cases,0 skip,71.66s. These timing facts do not establish a physical sensor
reading. See [ADC request evidence](headset-adc-input.md).

**CONFIRMED VIRTUAL INPUT:** a separately selected raw400 is published only
at that actual AUXEV1. The original H16 getter at08108C44 consumes it once;
CPU208573426/device364591620 has R7=400. Its complete109719-node archive
restores exactly. Original conversion and callback code then reaches
081B720C with1116400 microvolts in the native local parameter. This confirms
firmware arithmetic for a deliberate test code; physical sensor accuracy
and later accessory conversions remain UNKNOWN. The interactive profile
selects this finite input; intrinsic and historical profiles remain strict.

**STRONG INFERENCE:** the captured08019421 Yes callback matches family C's
different-offset `sub_19314`. The
[lookahead record](no-sim-sos-call.md#pending-yes-callback-evidence) retains
the original live callback slots and raw unlocked trace points.

**CONFIRMED:** the queued no-SIM Yes release later reaches08019420 at
CPU207005687/device470900041 after actual queued13, a real Sleep2 return and
the single already selected start2 input. Native L4/MMI messages follow.
A separately checked same-word VAPDN24 control reassert preserves the first
route/13 receipts and supplies no input. The next native stop-by-string request
has its own diagnostic boundary; its dispatch source is under investigation.
No extra contact is supplied, and an accepted outgoing call remains UNKNOWN.

The coherent V56 integration gate validates45 distinct configured cases on
immutable tree0eb17e3d: the first phase passes44 and reports one setup error
from a post-clear checkpoint supplied to a pre-read test (346.28s). Correcting
only that external path passes the remaining case (6.24s). No source hashes
change, no checks skip, and the initial failed phase remains recorded. Scope
includes native sensor conversion/classifier, strict unknown input, exact
archives, NoSIM13/wait/Yes/reassert, dynamic third stop/clear, old B restore
and source/publication rejection; later call/analog routes remain open.

**CONFIRMED:** the subsequent native stop-by-string dispatch enters the MED
handler through its actual16-byte ILM and6-byte local parameter. Its own
request/store/commit, seven notifications/42 reads, AM2/no839, masked control
clear and native player-state2 complete. The unissued shutdown12 history is
retained. A same-word13 CPU reassert then executes; the following nonzero
analog read is a separate frontier. See [call-origin stop](native-call-origin-midi-stop.md),
[control clear](audio-off-call-origin-stop.md) and
[native completion](native-call-midi-completion.md).

**CONFIRMED:** the SIM first1 route completes its original-order cycle3
analog read/low2 publication with1C/mask1F/unknownFFE0. Its fourth native
programming request owns all36 packet bytes and27 semantic bytes, executes
FIR16/MED4/operation confinement/838 and reaches the next idle/start boundary.
The actual matrix release for first1 remains pending in ring5/6; no visible digit or
later Tone3 input is inferred from these outputs. See
[cycle3 cleanup](analog-shutdown-cycle-initial-order.md) and
[cycle4 programming](programming-cycle4-initial-order.md).

**CONFIRMED:** native EARPHONE2 dispatch removes the completed ADC schedule
and requests microphone-bias20→0, then another queued FF. Both are CPU
outputs, with the first sensor input and all earlier receipts retained.
The original display renders “Earphone plugged in!”; the complete109778-node
state restores exactly. There is no repeated sensor value or physical audio
result in this acceptance. See [headset route](headset-route-analog-ff.md).

The coherent V57 integration gate passes33 configured native/state cases,
0skip, in714.47s on immutable tree2afd8811ef3804221d0dc67a59f86928a052a26c.
It covers call-origin stop13/clear/native completion/same-word13, SIM
initial-order cycle3/4, headset bias-clear/secondFF/native popup and precise
V56-to-V57 migration/rejection. Module origins, compilation and selected
source hashes are checked. The separate migration-only gate passes3 cases
in74.67s on its unchanged candidate; counts overlap and are not summed.
Later profile-copy/retired-source and Tone3/nonzero routes are excluded.

**CONFIRMED:** after the headset popup, native audio configuration becomes
93C while the completed second-MED access history remains unchanged.
The old save validator mistakenly required that spent tone to own the live
shared port. Retained request/wait/reply validation now permits the genuine
pre-coefficient-copy archive without normalizing current metadata. All109779
graph nodes restore exactly; the two-input budget remains spent. See
[retired tone lifetime](retired-tone-shared-registers.md).

The same completed-source path measures3.074ms→0.887ms median in an
alternating read-only150-call comparison, with identical returned metadata
and no guest/time/input changes. The3.47× result applies only to this source
factory, not total emulation speed; raw samples and source hashes are retained
with the [lifetime evidence](retired-tone-shared-registers.md).

**CONFIRMED:** the no-SIM call cleanup reaches a13h analog-control read.
All2048 possible upper-bit patterns converge through the native nonzero
return and known-AM2 clobber. The installed path reaches D978A with the
final branch still unexecuted, at CPU207174729/device471309275, and restores
all21532 graph nodes exactly. It supplies no power result, unknown upper
bits, IRQ, write or low2 publication. A later repeated read remains a
separate blocker. See [native13 proof](voice-analog-native13-nonzero.md)
and [installed evidence](voice-analog-native13-runtime.md).

**CONFIRMED:** the post-popup MED request executes90 original CPU stores
from native index1 coefficient sources, retaining the original90-word copy
and overlaying only actually written current-map addresses. At CPU209606229 /
device365624423, all109878 graph nodes restore exactly. The single headset
ADC input, three bias outputs, two route FFs, SIM139 history and key contacts
remain unchanged. The next VLB-control read is still diagnostic. See
[coefficient-copy evidence](dsp-runtime-audio-copy.md). No call or physical
audio-result acceptance follows from these CPU outputs.

**CONFIRMED:** fresh native13 reads can repeat for the same owned call stop
without replacing the original receipt or adding input credit. Closed per-read
records retain actual registers, full frame, queue bytes, clock and source
seals. The native path does not read the two scratch words reused by later
kernel work; used saved registers/returns and in-flight full-frame equality
remain mandatory. Admission checks only current sources/latest receipt;
archive validation walks the full ledger.

The clean continuation renders native outgoing “Alarmnummer”, screen2722,
frame59 at CPU208390114/device472524660. The complete21564-node state restores
exactly (archive22293f711c60ec390e4110c917af9d6685a52f76caf0d3f3bd9cc5d7e522edb1).
A subsequent native LSK press/release renders “Luidspreker is aan”, screen272F,
frame63; all21640 nodes restore exactly. These are outgoing/speaker-on UI
milestones; physical audio, network connection and cancellation are not claimed.
See [repeat evidence](voice-analog-native13-repeated.md) and the
[eight-case scope](sos-test-matrix.md).

**CONFIRMED:** the SIM lane's initial-order third key tone retains its owned
program4 descriptor, first request and actual Sleep2 history through native
zero/FF outputs and the existing finite start2 convention. The embedded MED
timer's zero delta follows a real two-tick predecessor; it is not evidence of
an expired wait. Only the actual return permits the one selected reply.
The first1 then renders natively at frame79 (84 body pixels), with buffer735C
equal to1, seven callbacks including editor redispatch, released eight matrix
edges, ring6/6 and card/DMA139 retained. The complete archive is
4c588737ee9db58172891d206327f4e894724a8e632d1259f033fb2b06ef9d26.
Earlier blank editor frames remain explicitly partial, not accepted glyphs.
See [initial-order tone](keytone-cycle3-initial-order.md),
[zero](keytone-cycle3-initial-zero.md), [FF/return](keytone-cycle3-initial-ff.md)
and [visible first1](native-sim-first-one-transition.md).

The coherent V58 integration gate passes36 configured cases with0skips
in179.24s on immutable tree3c0401f1d063e6dbef6a3de08f600aecc6960d37.
Scope is retired-tone lifetime/negatives, exact V57 migration/rejection,
installed native13/read routing/source rejection, actual90 coefficient
stores/full graph and missing-ledger rejection. Compilation, module origin
and selected source hashes are checked. The earlier31-case migration gate
on58382ba6 passes0skip241.34s; final36 includes the changed helper integrity
and final port-filter dispatch. Separate105 coefficient and37 confinement
component cases retain their own scopes and are not summed with integration.
Future repeat-read, VLB and SIM Tone3 work is excluded from this candidate.

The coherent outgoing/SIM-key batch validates23 distinct configured cases
with0skips:21 integration cases on immutable9097fea (549.77s), then2 native
first1 capture/full-reload/64-step-twin cases on323177af (86.80s). Every
production source hash is identical across the two trees; the latter adds
only acceptance tests/docs. Compilation, import origin, source hashes and
method-only composition preserving the VoiceDAC publisher are checked.
The scoped gates cover current58 initial-order idle/request/zero/FF/actual
return/single2, source corruption, preserved oldB nativeFF/archive, repeated
NoSIM reads, genuine outgoing/speaker UI and the visible SIM1/released ring.
Separate267 and72 component cases retain their own overlapping scopes.
Later generic SIM stop4, profile2/VLB and standalone limiter work is excluded.

**CONFIRMED:** the native speaker command selects coefficient index2 and
executes its own90 stores, retaining the bootstrap90 and original index1
format. The subsequent OR8 request runs unchanged for both actual index1
and2 callers, retains hardware bit3 UNKNOWN and owns both store observations.
V59 adds only its nullable request record and rebuilt publisher binding.
Native profile2 and its VLB states restore21776/21899 nodes exactly; no
sensor value, IRQ, physical audio or DSP completion is supplied. See
[coefficient outputs](dsp-runtime-audio-copy.md) and
[profile VLB](vlb-profile-reassert.md).

**CONFIRMED:** the headset notification also reaches a first standalone
VAFE1/limiter OR1 callback with no owned MIDI stop. Its actual VAFE request,
AM callback/frame and private unissued-stop check now provide a separate
source proof. It neither creates a stop parent nor spends a notification;
bit0 becomes known and upper15 remain unknown. The native9-instruction
clobber state restores110013 nodes exactly. Old stop-backed proofs remain
unchanged. See [standalone limiter](standalone-voice-limiter.md).

**CONFIRMED:** a second SIM1 DOWN reaches fresh generic WT4 with registered
player127D8. The new address join derives its handle from retained program4
and observes the actual127D9 store through a deferred narrow hook. The existing
virtual-request-cycles policy is selected prospectively at a pristine preC4
state; defaults and earlier spent inputs are preserved. Actual7/42 events,
AM enqueue/dequeue and839 execute before the separate opaque-clear boundary.
See [registered WT cycle](wt-cycle-registered-player.md). Further second-digit
cleanup/rendering is not implied by this stop acceptance.

The coherent V59 gate passes46 configured cases with0skips in504.38s on
immutable ab1af335b9a4bf948d6c0b4e48ff437a546b8609. It combines actual
index1/index2 copies and OR8 stores/full graphs, standalone limiter/strict
unknown-word/source rejection, prospective registered SIM WT4 seven/42
transport/rebound hooks, private unissued-source negatives and exact V58
migration. Compilation, import origin and selected hashes are unchanged.
Component251/58/50 gates and installed slices retain separate overlapping
scopes. Later post-cancel profile0, standalone24 and SIM Off4/Analog4 work
is excluded from this candidate.

The coherent V60 gate passes25 configured cases with0skips in265.05s on
immutable990fbf8f8b82f9397d95728e938244a2dd65d3fd. It combines the native
post-cancel profile0 coefficient reset and append-only output history, exact
V59 migration/binding rejection, standalone headset DAC24 output and its
independent bias owner, registered SIM player Off4, and native cancellation
capture. The first two profile copies and existing virtual inputs remain
unchanged. Compilation, imports and selected source hashes are checked.
Earlier component/native gates retain separate overlapping scopes. Native
Cancel is visible; return Home, network connection and the eight SOS route
cells remain open. Followup OR8, headset MIC and SIM Analog4 work are excluded.

The coherent V61 gate passes11 configured cases with0skips in55.16s on
immutabled5eadb909e29c65af3adc179fa79cbdc990ccdba. It combines exact V60
migration and missing/detached-field rejection, actual post-Cancel native
OR8/dual stores, spent-copy rejection and complete-state restore, plus
read-only cancellation transport. Component335/0skip46.04s is a separate
overlapping scope. Selected hashes, compilation and imports stay unchanged.
The native five-instruction OR8 reaches0819CD1E atCPU215593943/device610674767,
AFE4requests/3sets and unchangedFFF7/unknown8. The external after-followup-vlb
archive a09ff6f5eb0bdb17f1703e38033459adda4b0714c6aecb096267c150e4a95416
restores24693nodes exactly. No contact, notification, DSP output or IRQ is
added. Further cleanup reaches actual80500100=1677 at08183EA0; Home remains
open. Native Cancel transport separately records both08E7/08E8 pairs and
all8native send returns, with23219nodes exact and no new contact/peer.
Headset microphone configuration, standalone13 and registered Analog4 are
excluded from this candidate.

The combined headset/registered-player gate passes54 configured cases with
0skips in396.61s onimmutable1969ce06e1b65b979861de5b0718c8aac5eb2853.
It exercises actual8C0/C4/standalone13 stores and whole-state restoration,
the native headset popup return, SIM Analog4/nonzero/low2 and proof tamper
rejection, retired-player disjoint hook routing, real-image pristine epoch
construction and V61 migration/source bindings. Compilation/import/selected
hashes remain unchanged. Separate101/111/89 component/native gates overlap
and are not summed. New host-hook dictionaries are excluded even empty.
Actual headset13 archiveba8cab7723034126ef865dc9f3b101adb4231d93073c5b40fb99762d86810f81
restores110030nodes; its natural popup return8cb558e77ad15e1860eb9196e862378c11204b6092e453a08be0c190a1cda828
restores110052nodes, showing the existing Star/Save/Clear editor without a
new contact or input. SIM's already released second1 remains pending ring7/8
at genuinepreFIR5 9c7dedbf619f9d32b1d9676d528ab7d81bd148d7afdf75a5984865cc5d219c23;
its139card/DMAcommands and all10releasededges are preserved. Visible11,
connected audio and full SOS acceptance remain open. Gain1677 and the next
voice shutdown consumer are excluded from this candidate.

The coherent V62 cleanup/UI gate passes53 configured cases with0skips in
194.03s onimmutablee3d27cc961a5d742b4966c8a9f0de13eb044ba4a. It combines
28new read/store/clobber cases,9installed native/history cases,12 exact
V61 migration/binding cases,2native speaker-off Cancel/Home acceptance
cases and actual gain1677/headset13 stores with whole-state restoration.
The80500208 proof checks all2048 upper11 patterns, both store
orders and complete register/flag convergence. Compilation, imports and
selected hashes stay unchanged. Separate40/9/98/2 gates overlap.
Actual f4e0714a4bdea5d0d50dd7b1b824e35d33e15c5545dfdfaa158e105c37d106c0
retains24780nodes exactly at215750605/device610831429, after11native
admissions, actual CPUzero and R0clobber. No input/IRQ/DSP result is supplied.
The original post-gate observer-left-installed harness stop is preserved;
a clean no-hook continuation reaches a distinct010C read at081AD6AA.
Screen36E5 there does not establish Home-handler readiness.
The separate speaker-OFF cycle does establish outgoing/Cancel/nativeHome:
43af978710bee1d941991a109aa377aa6ae402b1139937b65da5573a491a6707
at0801C642 retains22918nodes,24callbacks/28releasededges and ring26/26.
It remains stable with no new input. The predicted firstprofile0 output
was DISPROVED in that lane: both profile ledgers stayNone and bootstrap90
is unchanged, so no copy model is widened. Connection/speech and other
SOS cells remain open. SIM program5, wiredNoSIM FF and010C read proof
work are excluded from this candidate.

The coherent SIM/headset decoder batch passes81 configured cases with0skips
in629.55s onimmutablecc1aa8af371af18732392a1ab5d1a8cc94ab86e4. It combines
actual program5 FIR16/MED4/OP/838 states, original-order Tone4 and B admission,
actual zero/FF/first-wait return, visible native11 and whole-state/twin
continuations, plus both NoSIM headset FFs and native popup. Code compilation,
module origins and selected hashes remain unchanged. The first combined
candidate had1failure/19passes: Tone4 demanded a future descriptor while
program5 was entirely unissued. A pure pristine-wait contract fixes it without
creating a request. The actual earliest load/save, exact FIR/MED progression,
21 malformed-history cases and late/B checks are retained with the failed
source; the complete81 gate passes on the replacement.
SIM native frame82 visibly displays11 with Save/Clear at212415053/device397290112,
archive97762dd6 prefix, ring8/8,9callbacks/10releasededges and139card/DMA
commands intact. NoSIM native frame33 displays Headset aangesloten after
one plug, Bias20/20/0, one ADC400/getter and two CPUFF outputs;
6706f4ea0ec320300746bf1d4b41c01684972b436a39888dbdf2292f07f41236
restores19274nodes exactly. Existing SIM4/5 request records remain unchanged.
The Board routes only the actual pending headset request ahead of retired
power owners; it grants no input, parent or budget credit. No physical
keyboard, connected call, speech or complete wired SOS cell is claimed.
Program5 UID is native U16 bookkeeping bound to its owned packet/context,
not a DSP result whitelist. V63 producer/queued25 and the prospective virtual
post-voice input remain outside this candidate.

V63 producer/consumer integration covers84 distinct configured cases on
immutable7d27193425d9d50a5ca935489c40d137f8287c65. The first invocation passed49
producer/native/migration cases but skipped35 queued cases because their
external-run variable was missing; those skips are NOT passes. The corrected
configured queued gate then passes all35 with0skips in84.02s on the same
unchanged source. Compilation/import/selected hashes and both reports match.
The original producer31/installed9/migration9 and queued58/installed8 gates
overlap these scopes and are not added totals.
All1024 unknown-upper10 patterns converge through the original67-admission
producer and six exact-width CPU stores. Its real request remains pending
until the separate original queued H16store25 atD8EAA. Actual812447cc113211982e840d21141893374bcb98e54b3f59021e5dcd603a85be43
restores24801nodes; new receipts preserve producer fields and old24/13/zero
histories, actual callbacks26 and all30releasededges. Typed Bias ownership
requires the same control dictionary, a real queued receipt and correct
chronology. Explicit state joins reject dropped current25 evidence.
Independent historical post-zero hashing closes a retained-source gap found
in review; AMbool/taskfloat aliases also reject. Oldc4 producer archives
retain their original receipt/source keysets. Compact parent views keep
original actors complete. Final complete-getter benchmark measures5.015ms
to3.617ms (1.39x throughput), identical data and24782unchanged nodes. The
earlier10.07x extraction-only measurement does not describe this final getter
or overall emulator/save speed.
The next actualD8EE8 fullwordread has knownlow0/unknownupper11: counterfactual
execution diverges1zero path/2047nonzero paths, so no physical0 is inferred.
The proposed finite virtual input/policy and its V64 adapter remain outside
this candidate. Home-handler readiness is still open in the speaker-on lane.

V64's finite post-voice input is checked on immutable3d165ae99c7b1ec4b0dc9aadb75774f0be07a04a.
The first gate passed26 installed/profile/migration cases in143.85s but skipped32
component cases because their external capture variable was omitted. Those skips
are not passes. The correctly configured component rerun passed32/0skip in16.40s
on the same unchanged source, giving58 distinct configured checks. Compilation,
import origins and both source-hash reports match. Earlier overlapping gates are
not added totals.
Counterfactual execution of all2048 upper11 patterns disproves physical fullzero:
only0000 selects the zero branch. Under the user's delegated Recommended-input
choice, the unlocked profile explicitly selects one guarded virtual fullzero;
intrinsic profiles remain strict. Existing analog authority stays1F/FFE0. This
supplies no physical readback, completion, DSP/RF result or IRQ. Prospective
selection changes no guest state; old archives gain no implicit capability or
input history. Missing receipts, detached callbacks and damaged ancestry reject.
The actual one-input archive861f4e67addbe70a88802f510ba3e32ec28c7adf367df39db4978179eeb0db49
executes the original clock-gate store1000H16 atD8EF2. Clean pre-AFE archive
9bed0eeeff46fbdbbe6fddbbc5288709ca3887f0dcaec0f9251e2cb7544e008b
restores24807nodes exactly atD8EF8, CPU215908250/device610989074. All30key edges
remain released and26callbacks are retained. Following80400020 behavior is not
supplied by this candidate. Speaker-on Home readiness and connected calls remain
open. Firmware and artifacts stay external; no cursor automation occurred.

Native SIM digit2 cleanup now preserves owned program5 through WT5 and Off5.
Combined scope on3828a3b23880796177fb65662db5374287fd00f5 passes159cases but
errors20 at one old fixture: it incorrectly loads its historical archive with
the current active launch profile, which now selects a future virtual input.
The production identity rejection is correct. Candidateb131425d2e01667abde008c9de8fa54cb90b8c6c
changes only that test to use the checkpoint's recorded settings; its20cases
pass0skip in8.34s. All production blobs are identical between candidates;
there are179 distinct configured passes across the two scopes, no skips.
The failed invocation/log remains preserved. Compile/import/hash checks match.
The native seven WT notifications and42 status inputs, actual AM9to10 and839
completion retain all prior rows. Owned program5 is captured before packet
reuse; no freed packet/registry is consulted to reacquire the old UID. Off5's
original nine-instruction mask3clear requires both independent CPU observers,
exact request/frame/code/clobber and typed retained evidence. It supplies no
new hardware input or publication format, and preserves old role4/B paths.
Real native playback state2 follows the clear. Clean archive
b298abad41b1cb55ec2e8be609545b3bc6241d62191550552c36d2a2bc617723
is atCPU212441728/device397549261, PC080D8EE8, before Analog5. All139 SIM/DMA
commands and12released contact edges persist; one UP is pending inring9/10,
with native number buffer still11. The next analog guard remains diagnostic;
this batch does not claim digit112, connected service or speech. Further
AFE shutdown work remains outside this candidate. No cursor was used.

The wired no-SIM phone returns to native Home after one accessory connection. The confirmed native callback saves the advanced AM consumer 8 and inherited R3 4 in separate frame slots. Its observed limiter receipt seals that same frame. The existing consumer-4 path retains identical records. The firmware executes the VAPDN24 and queued analog13 stores and restores 19,540 model nodes at frame 34. The LCD shows Plaats SIM, Opties, SOS and the headset icon. No key contact was added in this transition. The wired call remains open. The configured regression gate passed 120 cases with zero skips.

The no-SIM speakerphone path now completes native Cancel and returns to Home.
The original AFE halfword read, dual-observed bit0 clear and ordinary flag
write converge at 080D978A. All 32,768 counterfactual upper-bit assignments
establish confinement. Closed MED history validates against its own original
838 receipt after the live latch clears. The full state then resumes to frame
69 with the native Home handlers, ring28/28, released contacts, and zero route
and speakerphone selectors. See no-sim-speaker-on-cancel.md. A connected call
and speech remain open.

The first frozen gate had 146 passes and one test fixture failure. That
fixture selected the active playback row instead of the historical row that
owned the voice route. The sole changed file in the corrected candidate is
that test. It passes when selecting by the saved request identity, giving
147 distinct configured passes and zero skips across both frozen scopes.

The genuine virtual SIM checkpoint resumes with contact 4 released and ring
9/10. Fifth analog shutdown retains known low5 = 1C and unknown upper11.
The native sixth programming request owns packet identifier 6 in the reused
MED allocation. The fifth start maintains separate observed zero/FF stores
and its own bounded input budget. The passive UpdateVAPDN request delegates
to the existing Board dispatcher. The active 24 proof still rejects altered
sources. Both digit-2 callbacks execute and the original LCD renders 112,
frame 85, with ring 10/10, 12 released edges and 139 SIM/DMA transfers.
The visible native archive restores 110,581 nodes. This result covers digit
entry and release. Further Send and call transitions have separate evidence.

33 configured cases pass without skips on the final frozen candidate. An
earlier prerequisite suite passed 94 cases but found the passive route read
before native redraw. That read is covered in the final replay and route
regression. See native-sim-112-release.md for the external checkpoint.

The virtual local TEST SIM Send path now reaches native screen 2722 and LCD
frame 86. It completes its owned MED stop-by-string, audio-off, confined
low-bit update and delayed native zero. The selected SIM call idle input
supplies one virtual full value for the native branch and retains the
physical upper eleven bits as unknown. The real AFE bit0 clear completes.
The frame exposes Handsf. and Cancel with ring 12/12 and 14 released edges.
Send adds four native SIM transfers after the earlier 139. The full archive
restores 115,692 nodes. A no-contact replay then displays the native failure
popup. Outgoing or failure frames do not establish a working local peer.
The no-SIM call paths and default-allow HLE checks remain covered.

The first gate passed 76 configured tests and one assertion incorrectly
expected the pre-Send 139 APDUs after Send. The corrected test asserts 139
at the editor and 143 after Send and passes. Only the test and its evidence
document changed. Across both scopes 77 distinct configured tests passed
with zero skips. See native-sim-sos-outgoing.md for proof and timing.

The wired NoSIM Home checkpoint now replays its SOS key through an actual
MED MIDI stop while native VoiceOn remains active. Its drained AM8/8 and
authored 13h replace the prior MIDI-only assumptions for this one native
context. Seven guarded notifications finish the stop and preserve AM2,
with no 839h. An opaque read at 080D8EE8 retains the upper eleven bits as
unknown. The genuine key release is still queued 7/8 before the next native
configuration copy at 080D97C4. The wired acceptance fixture restores its
complete state and rejects removal of the VoiceOn receipt. A separate
read-only SIM call trace locates the native 087Eh release below L4.
See no-sim-wired-sos-midi-stop.md and native-sim-sos-outgoing.md.

The immutable configured scope passed 105 tests with zero skips in 201.31s.

The wired NoSIM replay now completes the owned fifth programming request
and its finite first-wait keypad-tone exchange. Native AM remains active
with the wired voice route. During Sleep2 the actual writer reasserts 13h
twice, consuming both native queue items at 11/11. The keypad release
invokes 080B24E5 and drains at 8/8. Frame 38 visibly displays the native
112 emergency confirmation with headset icon. The full archive restores
19,690 nodes. A fresh Yes release reaches the next distinct audio stop.
See no-sim-wired-sos-midi-stop.md for native replay, timings and measured
detached history normalization.

The immutable configured scope passed 73 tests with zero skips in 165.13s.

From the wired confirmation, Yes now drains both native edges, finishes
the new keypad tone and then runs the actual stop-by-string parameter with
last byte 01. Same-word microphone-bias proof preserves unknown VAPDN lanes
through the real timer overwrite. The new owner chain retains each
occupied stop's separate budget and prevents a later native13 read from
adopting an earlier stop. Frame 41 visibly displays Alarmnummer / Handsf.
 / Annul. and the native headset icon with speakerphone zero. The full
archive restores 19,916 nodes. Connection and wired control cleanup remain
separate. See no-sim-wired-sos-midi-stop.md.

The immutable larger test run passed 153 cases. One test paused at a
pre-instruction hook after the opaque observer had already advanced. The
test now checks rejection of a live proof at that hook and continues without
pausing the guest there. Its corrected run passed in 48.79s. Production was
byte-identical across both scopes, with 154 distinct configured passes and
zero skips.

The native NoSIM wired SOS controls now run through a second native
headset ADC request. The selected raw400 is a separate virtual sample
per verified native epoch with its own AUXEV1 and H16 getter. Earlier
conversion history survives a fresh accepted request. Native Cancel
renders the popup and returns to wired Home with ring 12/12. Native
Handsf. renders its confirmation while preserving accessory selection.

The first validation scope passed 110 cases. The focused scope
preserves the established duplicate-selector diagnostic and updates
the older v55 identity test for already existing voice-audio fields.
The three focused cases passed. Across both scopes, 113 distinct
configured cases passed with zero skips.

## 2026-11-19 Wired SOS route changes and TEST SIM attachment

CONFIRMED. The no-SIM speakerphone replay authored all 90 profile 2
coefficient halfwords and its IIR request. Native Cancel displayed
Oproep geannuleerd in frame 50. The original profile 1 copy restored the
wired route and Plaats SIM Home in frame 51 with the ring drained at 14/14.
The TEST SIM wired plug displayed Earphone plugged in! in frame 87 and
retained the native 112 editor and all 139 card transfers. See
[the wired SOS replay](no-sim-wired-sos-midi-stop.md) and
[TEST SIM attachment](native-sim-sos-outgoing.md).

Both checked runs used source tree cb2a5f6a8cdcf2c87c26adbbcf57ef07c2e1f2ff.
The broader run passed 279 cases and used an incorrect path for the
older NoSIM popup fixture. The corrected run passed 273 cases including
that fixture, for 280 distinct passing cases with zero skips. Native
connection and speech are open.

## 2026-11-19 Independent wired VoiceOn after the TEST SIM editor stop

CONFIRMED. The original popup path consumed the native AM VoiceOn callback
at cursor 12 after the already closed editor stop at cursor 10. Its H16
limiter echo at 580003B6 authored bit 0 and preserved unknown mask FFFE.
The earlier stop and its seven inputs remain in the archive. After the
original analog route outputs the firmware returns control to the 112
editor with the wired route, no held contacts and 139 card transfers.
The native Send continuation reaches MED play packet 157A. The previously
observed 157C stop-by-string packet does not describe this predecessor.
The firmware and fixture suite passed 122 cases with zero skips.

## 2026-11-19 TEST SIM wired Send audio replacement

CONFIRMED. The original MED 157A request replaces the native editor tone
in registered player 127D8 while VoiceOn is active. The native stop at
080E90CE consumes its own seven selected notifications. Its native off
and state 2 receipts close while AM bit 1 stays set. The following analog
read at 080D8EE8 discards the unknown FFE0 lanes before returning to AM.
CPU writes and callbacks remain native. The archived stop and unknown
masks restore with the older VoiceOn and card histories.

The frozen source passed 44 cases with zero skips and an isolated pytest
temporary directory. The preceding larger run reached 100 percent of
cases, then Windows denied access during pytest's shared temp cleanup.

## 2026-11-19 TEST SIM wired Send release and native SELECT

CONFIRMED. The original registered MED player reopens and replaces its
editor tone under the same observed 157A payload. Its native 16 FIR
halfwords, AM enqueue/dequeue, configuration stores and recorded native
wait preserve the independent VoiceOn route. Native Send-up at 0802CC81
drains the ring to 12/12 before SELECT, with all original 139 card and DMA
transfers retained. The later logger preserves the actual R12, confined
debug halfwords and every prior command epoch. The 139th previously
completed transfer and the new diagnostic handoff are distinct.

The frozen source passed 89 firmware and component checks without skips
after correcting the older fixture paths. The native test loads the real
pre-SELECT archive and observes both H16 reads, 26 stores, and ten
still-unknown stack bytes.

## 2026-11-19 TEST SIM wired outgoing SOS frame

CONFIRMED. After Send-up and the native SELECT logger, the next genuine
157C packet stops the same registered player. The actual register queue
has already consumed its second 13h output at 16/16. The stop retains
its own seven notifications and native state 2 receipt. Its analog
read remains independent of the preceding 157A stop and prior read.
The original LCD displays Emergency number, Handsf. and Cancel with
the wired icon. Ring 12/12 remains drained and the SIM and DMA counts
agree at 143. The full external archive restores 116277 model nodes.
The frozen source passed 119 tests with zero skips, including a
genuine replay from pre-SELECT through the rendered frame and restore.

## 2026-11-19 TEST SIM wired native no-service result

CONFIRMED. The held headset reuses its channel 2 descriptor and fresh
AUXEV1/getter while the copied timer helper accounts for the changing
high half of R6. The native 91st frame displays Unable to connect! with
the existing wired route, ring 12/12, and 143 card and DMA transfers.
The independent replays labelled LSK and RSK also display that frame.
**DISPROVED** as a softkey test. Those wired replays used contacts 7 and
21, which are Star and Hash. The unlocked firmware uses 18 and 24 for
LSK and RSK. The separate no-input result and native no-service trace
still establish the failure path.
Corrected independent replays of contacts 18 and 24 reach the same
failure frame with both edges queued at ring 12/14. Neither outgoing
callback has run at that boundary.

A read-only wired replay matches the no-headset radio state 10h and
native 0270/087E payload 0100080000007E08. The native radio state selects
the failure directly. A local connected-call peer remains open.

The later replay with contact 7 consumes one queued edge before the
native error tone. Its new registered player at 12820 is installed by
08187EE6 and opened at 080E8F50. This is a new handle, not a reopen of the
previously stopped 127D8. The true pre-FIR archive
native-sim-wired-outgoing-speaker-error-tone-20261119/pre-error-tone.ppst
restores at 080D97C4 with ring 13/14 and no held contact. Its SHA256 is
2663cabfe262f9ba5503b9f0245fc435a8810b53a433421ae7119b94f85fa4fc.
The checked wired, no-SIM accessory and HLE suites passed 114 cases
without skips.

## 2026-11-19 TEST SIM menus and first Games blocker

CONFIRMED. From the complete released TEST SIM standby save, OK renders
the native main grid with Messages selected. Up highlights FM Radio.
Right then highlights Games & Tools, and OK opens its list with Games
at the top. An independent branch from the main grid opens Messages and
shows Create SMS, Inbox, Sent, Drafts and Templates. The real key ring
drains at each captured page, with all 139 local card transfers intact.

DISPROVED. The number-editor callback and an FF in the last drained
analog queue slot are both necessary for replacement MED play. A new
`157A` packet stopped the same registered Wood_mid player with a clear
editor callback and a last queue slot of zero. The analog owner's
separate current FF/001F receipt stayed intact. The interactive profile
uses the original bounded seven-event WT sequence after owning the
actual packet and store. The strict replay instead reaches the native
state-2 timeout.

CONFIRMED. OK on Games reaches the next FIR programming request, serial 8,
at `080D97C4`. The unvisited request layout remains diagnostic and the
native Games list has yet to render. The external pre-key archive is
`native-sim-menu-games-b/1-ok.ppst`. The firmware's current frame still
shows Games & Tools after the attempted key and its release is queued.

The same profiled SIM-menu idle replay now takes 36.4 seconds, down
from 46.0, with matching guest clocks and frame count. See the
[performance record](performance.md) and [menu evidence](native-menu-settings.md).

## 2026-11-20 TEST SIM native game startup

CONFIRMED. Games & Tools opens the native Games list at B05E. F1 Race and
Copter each open their own Start/Best record/Help page. Game settings
opens the Audio On/Off page. The main menu, Messages, Games & Tools and
Games list retain all 139 local SIM transfers and consume both key edges.

DISPROVED. Successive MED jobs require special handling by ordinal. Games
reuses the original FIR16/MED/AM/VBI programming contract and native
zero/FF stores with new request identities. A native 157A ILM varies in the
two bytes after the declared halfword. The binary's STRH at 0810B726 and
LDRH at 081B523A establish the ID's width. The full observed 16 bytes
still stay owned through the request. The native 157C local parameter
similarly has an unwritten sixth byte, observed as 91 in Copter.

CONFIRMED. The Start action for either game issues a fresh 157C request
and native analog cleanup. The explicit `virtual-game-start-idle` policy
provides a single H16 zero for its exact post-store comparison. Upper
physical analog bits remain UNKNOWN. Native instructions then clear
AAFEON and draw F1 Race frame 97 and Copter frame 100. Both gameplay
archives contain the one spent input and all 139 local SIM transactions.
The game-start output receipt joins the independently observed analog
queue and AM callback cursor. Intrinsic profiles retain the diagnostic.

The first F1 control attempt arrived between the captured CTIRQ2 withdrawal
and the copied EMI read at 40000F7E. The IRQ controller recorded the keypad
pulse on line 7, leaving mask 82h pending while delivery was masked. The
guard now checks both exact recent observations and keeps both interrupts
pending. Copter with Audio On reaches the H16 read 58000414 at 081F7F76.
The next instruction compares the full value and asserts on nonzero. The
native waveform/DSP owner for this request remains UNKNOWN.

CONFIRMED. F1 Left sets B7AF5 through the original 08022661 callback and
moves the rendered car left in frame 99. The original 08022681 release
clears B7AF5 and drains the ring at 14/14 with all 139 transfers retained.
A separate no-key Copter replay reaches the same 58000414 read. This
disproves the hypothesis that its waveform request is caused by the 5 key.

CONFIRMED. Choosing Off in the native Audio selector and finishing with Done
stores 00 at B2A71. Copter with this real option reaches frame 126 and
handles the original 5-down and 5-up callbacks. Their byte stores at D786
are 1 and 0. The helicopter rises in frame 128, the wrapped key ring drains
at 04/04, and the local card retains 139 transfers. Audio On still reaches
the separate unsupported startup waveform request.

## Ringtone preview, FM prompt and shutdown replay

**CONFIRMED.** Native MED `1572` starts the selected `9A` ringtone.
Native MED `1574` stops the following Wood keytone after a menu change.
The old assumption that the Wood request block always identifies the
currently playing asset is **DISPROVED** by the live catalog parser.
The outgoing preview's native power writes retain the exact halfword
width. The original full-word read at `080D8EE8` consumes one explicitly
selected preview idle input. With Back, native AFE cleanup and the category
list render with no active host channel. With Up, the next catalog play
reaches `080D97C4` with the AFE operation bit already clear. See
[catalog evidence and host playback](host-midi-audio.md).

**CONFIRMED.** The TEST SIM FM prompt times out to the native grid.
A wired insertion from that grid reaches a new queue layout before
tuner access. The assumption that the earlier SOS editor queue also
describes this insertion is **DISPROVED**. Tuning remains **UNKNOWN**.
No-SIM power-off replays
through the native RTC write once the archive validator distinguishes
completed MED receipts from live operation state. See
[FM and shutdown evidence](native-menu-settings.md#fm-radio-and-power-off-replay).

**CONFIRMED.** Held End from native TEST SIM standby reaches virtual power-off.
The earlier assumption that the stopped player remains allocated or that the
shutdown resource always uses audio epoch 13 is **DISPROVED**. This run frees
and reopens player `127D8` and uses epoch 5. The firmware deactivates the local
card at `080F6A4A`, clears the empty SIM FIFO at `080F6A52`, consumes SIMOFF,
and returns from NV and filesystem work before the native BBPU store.
Physical SIM timing and PMIC acknowledgement remain **UNKNOWN**.
See the [TEST SIM shutdown replay](virtual-rtc-power-off.md#test-sim-shutdown).

**CONFIRMED.** TEST SIM Messages reaches Inbox and the SMS editor. The
assumption that only audio epoch 4 owns an ordinary MED `157A` replacement
is **DISPROVED**. The next two replacements after the Inbox timeout retain
the native VoiceOn callback and its authored `13` without adding an analog
shutdown. The active Local city screen ID also precedes visible rendering.
The firmware sorts its city resources and then draws the list on its own.
See the [menu traversal evidence](native-menu-settings.md#test-sim-menu-traversal).

## First OK from cold TEST SIM standby

**CONFIRMED.** The 2026-11-26 shared-window capture stopped at the native
halfword store `080D8EAA` to `80500208` after OK on Searching (screen
`2AF9`). MED owned the fresh two-tick sleep and IDLE was current. The old
guard rejected `2F548`, the MMI_Base timer after MED in the native delta
list. The earlier run linked directly to `2F8A4`. The assumption that the
next pointer had to equal `2F8A4` is **DISPROVED**. The mapped Thumb list
insertion at `08101CEC` shows the two links and the separate per-node delta.
The first checked follow-up reached the third queued FF with the same timer
links one kernel tick after the sleep request.

Both stores now accept the observed MMI_Base link when the timer head,
reciprocal links, owner and original kernel code agree. The request still
retains its own exact native Sleep2, caller, queue, access width and clock
checks. Reserved analog readback and physical power behavior remain
**UNKNOWN**.

The released contact 15 replay from the external user's slot 1 drained the
key ring, reached the original OK callback `0804A7F9` and drew main menu
frame 62 at screen `0002`. Its RGB565 SHA-256 is
`9e214749b17508f852d46171eb71d2b6e0c3a9e3f4393410b1d0bb693ec34d80`,
matching the existing TEST SIM main grid. Set `OT208_COLD_OK_STATE` to the
external `slot1-source.ppst` (SHA-256
`37012466efbcbf4b678e0d9aa9cc36e7d9c910ca5bd576f649e36946d438576c`) and
`OT208_UNLOCKED_FIRMWARE` to the external ALNL1 input to replay it.

- **CONFIRMED:** Early no-SIM SOS choices can replace a playing MIDI tone
  while the independent native VoiceOn callback remains active. The previous
  MIDI-only AM3/3 and AM5/5 expectations fail on the observed AM4/4 and AM6/6
  queues. Native `839` is absent on the retained-voice branch. The exact
  retained-tone cleanup and bounded replacement request now reach native
  No-SIM standby for No and outgoing SOS setup for Yes, including after a
  prior Down key. The live frames and reload evidence are recorded in
  [early no-SIM SOS choices](no-sim-sos-call.md#early-no-sim-sos-choices).

- **CONFIRMED:** Fixed-player MED stop receipts survive a reused play buffer.
  The no-SIM F1 Race start and reset, Agenda title options, and profile
  activation reach their native frames. Later F1 Race music has a distinct
  asset and open request that remains diagnostic. See
  [no-SIM menu audio ownership](native-menu-settings.md#no-sim-menu-audio-ownership).
- **DISPROVED:** A final byte of `01` identifies the early SOS stop packet.
  The confirmed payload ends at offset 4; the allocator can leave `00` or
  `01` in offset 5. The same observed stop sequence reaches the outgoing
  screen with either padding value. See
  [SOS confirmation with reused padding](no-sim-sos-call.md#sos-confirmation-with-reused-padding).

- **CONFIRMED:** TEST SIM standby can start job `44590` after the original
  scan reaches its full 2,740-result software boundary. The absolute MCU
  counters continue at `2744/2741` while the new descriptor starts from
  `4/0`. The assumed cancellation-only handoff is **DISPROVED**. The
  [receive epoch guide](receive-job-epochs.md#standby-scan-after-normal-completion)
  records the native handoff and the bounded virtual input scope.

## TEST SIM Stopwatch and late background work

- **CONFIRMED:** The native IDLE discard at `40000ED0` can follow fully
  retired STATUS commands after TEST SIM startup. At device tick
  2,657,072,146, the controller and channel both recorded 141 completed
  commands. The startup tail was the 176-byte SMS record. The next two
  were native `A0 F2 00 00 16` receives, each covered by a 22-byte payload,
  STOP0, and ACK8000. The firmware read the existing W32 status at
  `40000E9A` 27 instructions before the H16 discard. The fence checks the
  original cleanup chain and each additional STATUS receipt. Real DMA
  latency and the physical discard word remain **UNKNOWN**.
- **CONFIRMED:** At the first deferred receive read `0818365E`, the live
  registered player's WT stop belonged to audio epoch 19. AM producer 38
  and consumer 37 identified a pending `080D97F5` callback, with its three
  native enqueue stores and retained MCU control3. The first-playback stop
  receipt cannot attest to this later queue. The current stop and playback
  receipts now identify the corresponding wrap slot. The existing
  underflow remains an explicitly virtual input.
- **CONFIRMED:** While Split timing was starting, native code refreshed
  two eight-halfword frame tables after the playback notification. The
  frame ISR also wrote four observed H16 words during the first MED
  Sleep2, ahead of the native analog zero. The audio check keeps the
  remainder of the authored map, exact playback setup and wait token,
  and verifies the ordered ISR write suffix. The stopped-timer Wood
  request used flag `C4` at byte 34. The MED dispatch uses it as a
  nonzero condition, as it does for the earlier `2C` value. Both
  packet values are retained in their actual request receipts.
- **DISPROVED:** A fully retired local-card fence is unique to transfer
  139, and a change to the entire shared-memory hash always invalidates
  MED playback. The STATUS and native frame-table captures show both
  assumptions break during ordinary Stopwatch use.
