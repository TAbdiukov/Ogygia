# OT-208 runtime evidence

## Input and evidence policy

Input identity and task gates are in [the backlog](backlog.md). The original
firmware and decompiler C remain external. Runtime and binary evidence outrank
decompiler types and control flow. Unknown external calls and essential MMIO
stop diagnostically. No original-firmware frame or key event is accepted yet.

Every entry records the prior hypothesis, observation, confidence,
implementation, validation and unresolved limits. Disproved hypotheses remain
in this log.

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
