# Runtime discoveries

Updated 2026-09-13. Runtime execution of the supplied image takes precedence over decompiler-derived assertions. The firmware and reference C remain external inputs; neither is embedded in emulator source or binaries.

## Observed milestone status

The real firmware executes its bootstrap, establishes CPSR and banked stacks, performs its own scatterloads and zero-fill, installs the copied vector table, creates/runs the native RTOS tasks, and reaches GUI initialization/event-loop milestones. The first main 128x128 LCD flush and secondary display flush are captured.

The first main frame is a blank, all-zero firmware framebuffer. This proves execution/rendering of the original initial LCD flush, not a populated phone UI. In `artifacts/devices/lg-w5200/key-first/summary.json`, a 500-quantum run completed 49 virtual tick callbacks and the physical-Numpad7 down/up callbacks, but retained only one main frame and one secondary frame. The second milestone remains pending: an original-firmware UI state/frame change following input has not yet been observed. A later explicitly write-protected NVRAM probe produced a nonblank original firmware error dialog; it is documented below and is not normal writable-storage boot.

The confirmed first main framebuffer digest is `ad7facb2586fc6e966c004d7d1d16b024f5805ff7cb47c7a85dabd8b48892ca7`. Its geometry is 128x128, 2 bpp, two contiguous bitplanes at 0x00FEE880. Pixel bit order/palette remain explicitly configurable interpretations. No host-generated UI screen substitutes for firmware output.

## Eight-byte BIF header corrected the bootstrap

The supplied file has length 0x4AB884. Its first two little-endian words are 0x01000000 and 0x014AB87C; their difference is exactly file length minus eight. They describe the mapped payload's start and exclusive end. Mapping the entire file as instructed by the handoff shifted absolute data references by eight bytes and made the continuation execute an exception-handler string before branching through poisoned RAM.

The validated loader maps `file_bytes[8:]` at the header's start address. Bootstrap file offset 0x4008 therefore executes at 0x01004000. The firmware CPSR write executes at 0x01004094, copied vectors begin at 0x00FE0000, and their reset branch resolves to 0x01004000. The unchanged continuation pointer 0x00FE0121 now reaches the copied ARM thunk and its initialized literal 0x01057D55, entering original Thumb initialization.

Auto detection uses the header's span/length relationship, independently of extension. Explicit raw mode preserves every byte for other images. No guest vectors, continuation pointers, or scatterload state are seeded. See [bootstrap-blocker-analysis.md](bootstrap-blocker-analysis.md) for the failure and corrected executions.

## The RTOS is native copied firmware

The old decompiler loaded file-relative addresses at zero, causing relative branches to preceding SRAM code to appear as wrapped FFFE addresses. The runtime relocation is `(old_target + image_base - payload_offset) & 0xffffffff`. Those service implementations are present in copied SRAM; they execute directly.

The observer verified 53 successful native task creations including all 50 application descriptors, 50 native queues, fixed/variable pools, blocking operations, and real task switches. It does not manufacture those tasks or return invented HLE results. Unknown genuine FFFE-region targets still default to a strict trap.

Scheduler pointer: u32[0x080077E8]. Current TCB: u32[state+0x14]. Current handle: u32[TCB+0x0C]. Logical ID: u32[TCB+0x70], low byte. Handle type is 0x50 at +0x13 and its +0x28 pointer resolves back to the TCB. Native context switching stores SP at TCB+0x34.

The first shared handshake ran in logical task 5; a later RTC wait ran in task 8. The copied FFFE6034/FFFE6024 targets only set/clear the FIQ mask, disproving their older interpretation as scheduler nesting operations. Actual nesting counters live in state bytes +4/+5. Details: [native-rtos-discoveries.md](native-rtos-discoveries.md).

## DSP upload windows and bounded completion policies

Actual firmware writes revealed DSP-related memory windows 0x80450000..0x80457FFF and 0x80460000..0x80467FFF, plus the halfword command/status location 0x8047FFFC. The latter first trapped at PC 0x01280E5A with value 0xDF. The profile maps the observed windows/register page as device shadow storage. These observations establish software access ranges, not physical DSP decoder boundaries or a complete DSP implementation.

The shared handshake at 0x40000C48 is read once by the original instruction at 0x0104648E. The loop subsequently compares the retained R1 value against 0x110 and never rereads memory. Delivering completion after that first read cannot release it. The explicit `mmio.shared_handshake` policy supplies 0x110 at the identified first read; original code then clears the halfword. The trace labels this as synthetic completion.

A separate native DSP initialization transaction uses a ring pointer at u32[0x00FEC484], with producer index at ring+0 and consumer index at ring+6. Under `mmio.dsp_init_completion`, the emulator acknowledges only the identified initialization caller, matching LR against the relocated sub_2A438 transaction. It updates consumer to producer and lets the original polling function execute. Observed producer indexes included 14, 16, 18 and 0 at ring 0x40000930. This is a callsite-scoped device approximation; there is no blanket return-zero for DSP services and no fabricated command-builder payload.

## RTC control contradicts an always-clear bit-2 assumption

The handoff suggested RTC status bit 0x02 should remain clear to avoid a failure/busy path. Original RTC startup also has a path that requires this bit to become set after control requests it. Keeping it permanently clear blocked task 8.

The device now couples status at 0x8018000E to control at 0x8018000C. A control write begins a bounded completion transition: bit 0x40 becomes set, while bit 0x02 reflects control bit 0x02. Clearing control clears that status bit. Status acknowledgement follows the explicitly modeled write-one-to-clear policy; writing zero preserves status and acknowledging bit 0x40 preserves unrelated bits. Exact historical RTC timing is still unknown.

Clock status bit 0x10 at 0xC0000084 likewise follows both enable and disable transitions. Indexed port requests preserve the six-bit index in responses, and serial RX-ready requires a queued byte. All device accesses retain byte/halfword/word width.

## Input and timer callbacks execute original routines

The emulator queues work until a normal native task is active with nesting zero, FIQ unmasked, and sufficient stack space. It saves the complete CPU context, uses that task's existing stack, and calls the original Thumb tick or key helper. Native execution may switch to other tasks. Restoration occurs only when the originating TCB returns to the sentinel with its original SP; callback memory effects remain intact.

The original tick helper at 0x01028988 incremented software time and woke native task 0 before returning to the originating task. The original key helper at 0x0104C670 allocated and sent messages through the native allocator/queue code. Physical Numpad7 maps to phone digit 1 / code 6 and produced original messages:

| Field | Key down | Key up |
| --- | --- | --- |
| Event | 0x1A01 | 0x1A01 |
| Destination | 64 | 64 |
| Native allocated payload length | 4 | 4 |
| Payload first three bytes | 06 00 01 | 06 00 00 |

The native queue-send ABI takes a pointer to the message-pointer word in R1; this was corrected from direct-pointer observer decoding. Completed sends are tracked as dependencies. Producing these events is confirmed; the resulting populated UI/frame change is still pending.

Callbacks deliberately defer while native dispatch is in mode zero. A persistent all-tasks-blocked idle state would require a separately evidenced native interrupt/wake path, rather than falsifying current-task ownership.

## Flash evidence and reference integrity

Original firmware program and erase routines execute successfully in focused device regressions. They issue full AMD-style unlock sequences that the decompiler omitted in reconstructed C. NOR program is one-to-zero, sector erase restores 0xFF, DQ7/DQ5 polling is modeled, executable image command stores do not alter code, and NVRAM persistence uses atomic replacement. Sector geometry and busy duration remain configurable policies. See [runtime-flash-evidence.md](runtime-flash-evidence.md).

All 15,940 records in five evidence CSVs were parsed and validated; all 16 packaged manifest hashes match. Packaged reference C adds a 666-byte warning header and otherwise exactly matches the supplied C. Raw evidence is separate from source. See [evidence-inventory.md](evidence-inventory.md).

## Regression and diagnostic results

Device regressions cover RTC set/clear/completion, write-one-to-clear acknowledgement, both clock transitions, indexed request/response widths, serial readiness, inactive physical keypad, shadow overlap widths, and poll-stall diagnostics. The combined device/loader/bootstrap/native-callback run against the supplied runtime image passed 24 tests.

Direct `Devices.read()` raises a structured Trap on a stall. That exception must not escape through a ctypes MMIO read callback as a non-integer return. Machine callbacks now capture the exception, stop the CPU, return an integer callback ABI value, then raise the recorded diagnostic from the outer run loop. This boundary behavior is separate from direct device semantics.

## Development environment

Windows command sandbox initialization failed with `helper_sandbox_lock_failed` / `SetNamedSecurityInfoW` error 5; the patch tool also failed workspace writes. Authorized escalated commands were used while that environment issue persisted. Pytest's faulthandler reported handled Windows exceptions during Unicorn mapping; native tests completed successfully, and disabling that pytest plugin produced clean output.
## Blank-screen investigation and a visible firmware error path

The `key-first` native trace confirms that GUI task 64 completed receipt of its startup 0x0105 message from task 61, both physical key 0x1A01 messages, many configuration/storage responses, and subsequent native timer messages. It had passed the two-flag startup loop in sub_143020 and blocked normally on its next queue receive. Sixteen original GUI handler records were linked at u32[0x08139958], with HI Idle callback 0x01133649 at the head. Thus the earlier blank output was not explained by failure to deliver the initial GUI message or key events.

An isolated probe, `scripts/probe_gui_blank.py`, enabled fresh, read-only NVRAM and observed original GUI function entries without altering guest code, registers, memory, task state, or event dispatch. With ordinary 100,000-instruction quanta and one tick per ten quanta it captured a second main frame at quantum 172, after native timer delta 16. The firmware generated a draw event through sub_142338 and called the original LCD flush. `artifacts/devices/lg-w5200/gui-flip-probe-scheduled/main-000002.png` shows a Russian phone-write-error dialog, rendered from firmware data. Its 4,096-byte framebuffer digest is `6a6114b961b10a09e9bd6cb292c6f54a153081b0794c122686d4b08fe92fcf2d`.

This proves a nonblank firmware graphics path and provides a specific writable-storage investigation lead. It does not establish normal phone startup or the second input milestone. After the write-protection failure, native task 8 stayed at 0x01055196/0x0105519A. A tick callback originally entered on task 4 remained suspended, so queued probe keys could not start. No exception path was skipped to manufacture input progress.

The same probe first exposed a host time-accounting limitation: with `timer.quanta_per_tick=1`, each counted quantum consisted entirely of a native callback and same-PC restoration. The next quantum immediately started another tick, starving the interrupted task. The observed task 35 PC remained 0x010F2504 while 2,099 ticks completed and GUI initialization never ran. This is an emulator scheduling limitation, not a guest busy loop. Normal ten-quantum spacing allowed original instructions to progress and produced the frame above. Machine.run now sets resume_guest after a callback returns, ensuring the interrupted task executes a guest slice before another callback can start, including when one-quantum tick spacing is selected.
## Writable NOR progress and the remaining GUI prerequisite

The observer-only `scripts/probe_flash_progress.py` ran normal fresh, writable NVRAM for 3,000 quanta of 10,000 instructions, reaching 299 completed native timer ticks. `artifacts/devices/lg-w5200/flash-progress/flash-probe.json` records 18 original erase-routine returns and 56 original program-routine returns, all R0=0, comprising 183 halfword program commands. Thirty source loads used the explicit bytewise-scoped odd-LDRH policy at 0x011FEFF4. At the final snapshot the NOR state was ARRAY with no pending operation; task 4 was polling its native semaphore-protected storage/reclamation status through sub_1FC618 rather than waiting for DQ7/DQ5.

The original programmer always returns zero after its sequence; those return values alone do not prove all requested bits were programmed. Twenty commands encountered already-zero bits requested as ones, often because the original partial-byte path preserves the adjacent byte with 0xFF. The model keeps the one-to-zero result, raises DQ5, and the original code resets/continues. There were 80 trace records across those 20 episodes (one program and three status reads each), not 80 independent failures. This did not leave a stuck NOR transaction. Unrecognized bare byte stores at 0x0170FFFA were logged and left unchanged; they do not authorize treating flash as RAM.

The normal GUI remains in its original receive loop. Snapshot state shows HI Idle drawing-enable byte 0x081320C0=0, prerequisite byte 0x081320C2=1, and prerequisite byte 0x081320C3=0. Original handler sub_133650 sets the last byte on internal event 0x2313 and uses both prerequisites to activate its idle drawing path. The GUI telephony handler sub_1453C8 produces 0x2313 from response 0x3403, or selected 0x3405 status responses. This identifies an original protocol prerequisite to investigate; no fabricated message or guest state patch was used to satisfy it.
The subsequent normal writable input probe in `artifacts/devices/lg-w5200/gui-writable-input` waited until quantum 1,800, then delivered original FlipOpen/code252 down/up and physical Numpad7/code6 down/up. All four callbacks completed; GUI receipt was traced. FlipOpen increased original main LCD flushes from one to three, but all retained the initial blank digest. The firmware flip flag 0x08139A33 was zero (open), while idle draw-enable 0x081320C0 remained zero. It also generated ordinary draw events, demonstrating that absence of a GUI timer wake alone does not explain the blank result.

EndPower/code0 down then completed at about tick379. The original 433-tick power timer reached its shutdown path at tick812, created another original window/layout, and entered task8's 0x01055196 loop without another main flush. The originating task4 tick callback remained suspended, leaving the power-up transition queued. No nonblank or frame-after-key milestone was claimed. The run stopped at its explicit 9,200-quantum budget; no guest instructions, RAM flags or protocol replies were changed.

## Compiled Windows bootstrap validated

PyInstaller 6.22.3's Windows launcher enabled Control Flow Guard, while Unicorn 2.1.4 uses a setjmp/longjmp path incompatible with that launcher configuration. The same firmware-free 1MiB ARM memory-copy probe passed in the source interpreter and failed in the original frozen launcher. Source/bundled Unicorn and Python DLL hashes matched.

The project build now configures only its generated unsigned launcher for that compatibility requirement, retaining other PE flags and recording the before/after hashes. No system-wide mitigation is changed. `--runtime-self-test` checks the current process and runs 12 native CPU quanta/1.2 million instructions to verify a 1MiB copy. The repaired debug executable completed original-firmware bootstrap/GUI/first-frame validation at 136 quanta with exit0; see `artifacts/devices/lg-w5200/debug-first-frame/summary.json`. This was an actual packaged executable run, not inferred from source tests. See `scripts/configure_windows_launcher.py` and the build's `launcher-compatibility.json`.

## CPU and integration regression coverage

ARM7 unaligned word loads now use the verified aligned-read/right-rotation semantics. Speculative MMIO callbacks issued by Unicorn after a stopped unaligned load are canceled before device side effects, followed by exactly one corrected aligned read. Unknown unaligned forms remain diagnostic.

The original NOR source-buffer reader at actual0x011FEFF4 performs an odd LDRH, then explicitly tests the pointer and reconstructs the high byte with LDRB. A profile-scoped compatibility policy validates that exact instruction sequence and RAM range, executes the halfword read, and leaves the original repair instructions in control. This is a tentative compatibility choice for architecturally unpredictable odd LDRH, not a claim of known historical bus behavior. See `docs/shared/cpu-backend.md`.

Machine integration tests verify exact external HLE activation/strict traps, restoration of image command stores even at a quantum boundary, cancellation of duplicated MMIO reads, and structured callback-failure propagation. RAM/CPU diagnostics now include peripheral state and an NVRAM dump; they remain diagnostic dumps rather than resumable save states.

## GUI subscription race disproven by native execution

The early 0x3405/status18 messages to task29 and task72 did not prove that the lower SIM driver had reported an unavailable card. They came from the original subscription replay function sub_773B0. When cached SIM-ready byte 0x080FCE5D is not one, that function constructs status18 for the newly subscribing recipient without consulting a new hardware response.

Original initialization sub_756B8 reads ROM byte[0x012F230E]=64 and registers task64 by default in every category. For category c, the recipient count is byte[0x0811944C+8*c+6], and the recipient bytes start one byte later. The 0x2D01 handler sub_8FC84 sends the ordinary 0x2D02 acknowledgement and adds a recipient only when absent. Only a newly added recipient gets internal 0x2D08, which causes category4 replay through sub_773B0. The GUI's later request is correctly recognized as a duplicate.

Read-only hooks in `scripts/probe_subscriptions.py`, running the unchanged original firmware, confirmed this sequence in `artifacts/devices/lg-w5200/subscription-observer/subscription-events.json`:

- Quantum125: category4 initially contains [64]. Task29 requests registration, and replay receives payload `1D 04 00 00` with cached ready=0.
- Quantum131: GUI request `40 04 01 00` finds [64,29], receives its acknowledgement, and generates no replay.
- Quantum138: task72 is added and replay receives `48 04 00 00`.
- Quantum200: category4 contains [64,29,72]. Neither native SIM-status producer sub_75BD4 nor category4 fanout sub_75528 had executed.

This rejects a proposed GUI-subscription ordering bug and rules out synthesizing a GUI-level status replay as a justified repair. The outstanding prerequisite is the lower driver's original hardware/timer completion path. No registration tables, GUI flags, or internal 0x2313 messages were patched.

## GPIO aliases restore the original SIM lifecycle

The GPIO correction models the evidenced data-latch and direction set/clear aliases, preserving separate sampled input registers. The original driver now reads back its direction/latch changes and exits the retry loop. Without any synthetic SIM/UI messages, task7 sends0x1208, task20 emits0x1402 with payload01000000, task61 calls originalsub75BD4(2), and GUI64 receives0x3405 payload3d020000. See gpio-runtime.md and artifacts/devices/lg-w5200/gpio-runtime/trace.jsonl.

The next block at0x01055196/98/9A is now identified more precisely: sub5515C waits for an audio-channel request bit to be consumed by deferred/FIQ work. The prior description as a shutdown halt was unproven and is superseded. The observed request is channel4, mask2, at0x080E4596; pending flags are0x08007C3C/3E. The original audio worker sub4A688 contains the matching acknowledgement logic. Investigation will execute the evidenced original worker rather than clear these flags or return fabricated success.

## Optimized release validation

The optimized release executable completed its native runtime self-test and then actually ran the supplied firmware to first_frame with exit0, 136 quanta and13 virtual ticks. Its original main framebuffer was4096 bytes and rendered as128x128. artifacts/devices/lg-w5200/release-first-frame contains summary, PNG/raw frame and package-verification.json. A scan of3453 packaged files found none matching the three supplied input filenames or hashes; build tables contain no supplied-input references. Later device changes require rebuilt milestone validation before final delivery.


## First normal writable-firmware screen

The exact original channel4 audio worker was probed at the confirmed sub5515C wait, with requestmask2 and an inactive channel. The host saved the current complete CPU context and borrowed that native task's stack; it called originalThumbsub4A688(4), which returned on the same task/stack and cleared the request itself. FullCPU restoration matched exactly. No guest request/status word was directly cleared by the host.

Continuing original execution rendered a normal Russian “Insert SIM card” screen with original handset/SIM artwork and status bars. artifacts/devices/lg-w5200/native-audio-worker/main-latest.png has framebuffer digestfd399a68d94c5e6646e8437c6d7820884a5619379c5536e242395eb98d567f05. This is a normal writable-NVRAM path, distinct from the earlier write-protection error dialog.

The full FIQ interrupt source is not yet established: copiedFIQ code routes a hardware source register through a controller table, so merely constructing bankedFIQ entry state would still invent an interrupt cause. The integrated service will invoke only the evidenced original worker at its exact channel4 stop-request wait. This is an explicit emulated deferred-service boundary, with no claim of cycle-accurate interrupt routing or audio output.

## Binary-only periodic frame interrupt and NOR transaction-width correction

CONFIRMED from the supplied image and copied SRAM in `artifacts/devices/lg-w5200/gpio-runtime`: interrupt dispatch table `0x00FEC5D4`, slot 29, contains callable Thumb address `0x01037B5D`. That original handler calls `0x01037950` at PC `0x01037BB0`. The latter routine starts by calling the original 13-phase frame service `sub_4AC10` at `0x0104AC08`, and ends by calling the original tick routine `0x01028988` with the elapsed value from halfword `0x0800794E`. Both intermediate functions are absent from the decompiler C's function bodies/call graph; decoding their actual Thumb BL instructions supplies the missing evidence.

Within `sub_4AC10`, phases 2, 6 and 11 call `sub_4ABA8`, then `sub_4AA90`, which visits channels selected by halfword `0x08007C3E` and executes `sub_4A688`. Its bit-2 path consumes the channel request and updates the global request flags itself. Thus the wait in `sub_5515C` is a general channel-command wait. Earlier language calling PC `0x01055196` a shutdown halt was an unproven interpretation and is superseded; the same wait occurs during ordinary audio initialization.

CONFIRMED controller-routing arithmetic: the copied ARM selector at `0x00FEC1E0` reads priority selector `0x800001A0`, routes it through halfwords beginning at `0x80000000`, then chooses a source using `0x80000380` and the firmware-built lookup table. The observed route for priority 6 is 10; source pair bits 4:5 equal to 01 select index 4 of the high-group table at `0x080E9024`, whose value is 29. That path acknowledges source `0x84` through original `0x01283808`. This identifies a route, not a demonstrated periodic hardware cause. The current emulator's narrow deferred-worker callback remains explicitly distinct from complete FIQ delivery, controller arbitration, interrupt timing or audio emulation.

A minimal isolated Unicorn probe confirmed that one architectural unaligned ARM or Thumb STRH generates one `UC_HOOK_MEM_WRITE` with width 2, followed by two width-1 `mmio_map` callbacks. The historical ignored writes at `0x0170FFFA` were therefore not standalone guest byte stores: they were the zero high byte of odd-address `0x00F0` reset commands starting at `0x0170FFF9`. The old trace has 183 aligned width-2 data-program transactions and no odd data programs; all 17 ignored bytes follow the first byte of a split reset. This removes those records as evidence of truncated data programming in that run. Preserving the original transaction width at the device boundary is still required and avoids false ignored-write diagnostics. This conclusion supersedes the earlier description of those records as bare byte stores.
## Physical-key frame causality checked against a no-key control

An independent control executed the original firmware with fresh writable NVRAM, default timing and no input to quantum 291 / virtual tick 29. Its latest main framebuffer retained the normal Insert SIM digest `fd399a68d94c5e6646e8437c6d7820884a5619379c5536e242395eb98d567f05`, with two changed main frames and no native key receipt. The physical Numpad7 probe at the same quantum and virtual tick used the normal mapping to phone Digit1/code6 and produced a third changed main frame, digest `7fe12b6551c471cfe266783405b7c9f0bdbf8a0a0cdc106b0c626404dd41643f`, after native GUI key receipt. The two original 4096-byte framebuffers differ in 1,610 bytes. This rejects the hypothesis that the extra frame was merely the ordinary startup render or a matching-time timer update. Reproducible evidence is in `artifacts/devices/lg-w5200/key-control-291/causality-comparison.json` and the complete control trace/snapshot, compared with `artifacts/devices/lg-w5200/key-ui-default`.

## Integrated native worker and original-width bus stores

`NativeAudioWorker` now runs automatically only when the original Thumb wait PC, channel4, base pointer, mask2, pending-channel bitmap, service flag, inactive-channel state and safe native task context all match. It executes the original worker and validates same-task/same-stack return, guest acknowledgement and exact full CPU restoration. It keeps suspended tick/key callback state separate. `mmio.native_audio_worker=false` disables this emulator scheduling policy. Twenty-two focused tests include a fresh writable external-firmware run; broader interrupt routing and active-channel audio behavior remain unimplemented.

The NOR and MMIO mappings now dispatch the original `UC_HOOK_MEM_WRITE` transaction once, then consume Unicorn's matching split callbacks without a second device operation. An unexpected fragment sequence traps. ARM and Thumb regressions verify aligned and odd halfword data stores program both bytes in a single transaction. This prevents odd NOR resets from generating a false extra byte command and preserves guest store widths for devices.

`artifacts/devices/lg-w5200/key-ui-default/main-latest.png` was visually inspected: it is the original Russian number-entry screen. The first key-caused flush occurs before the input callback returns, because the firmware scheduler preempts the originating task to run GUI64. Therefore stopping at `frame_after_key` can truthfully show `key_received=PASS` while `key_event` (callback fully returned) is still pending. Final bounded interactive runs continue through the press/release callbacks to distinguish those events.


## Sustained text entry: deliberate NULL store and scoped low-bus policy

Continuing after the first number-entry frame exposed an original STRH at runtime `0x01130202` (file offset `0x13020A`), writing Unicode digit `0x31` to address `0x1A`. Both compiled builds reproduced it at quantum291, ruling out a packaging difference. The initial allocation-failure interpretation was disproven.

The original Thumb wrapper at `0x0112FFD6` (`sub_12FFDE`) explicitly stores zero into both outgoing stack argument slots, then calls `0x0112FFFC` (`sub_130004`). The latter's common exit unconditionally executes `STRH r0,[r4,#0x1A]`, where R4 is its sixth argument. The live fault stack confirms saved return `0x0112FFF5`, arguments5/6 both zero, and the ordinary GUI caller return `0x01145CF5`. The C also shows this explicit `(…,0,NULL)` wrapper and common-exit store. Many ordinary text widgets use the wrapper. No failed allocation is needed to explain this store.

The historical low-address decoder remains UNKNOWN. There is no evidence for installing RAM or reset vectors at zero. The emulator therefore exposes only a write-permitted low page and accepts one exact transaction: address `0x1A`, width2, the verified Thumb STRH opcode/site, R4=0, the proven wrapper return on the callee stack, and both optional arguments zero. Reads and instruction fetches remain protected; every other low-address store traps. The host does not change guest registers, skip instructions or install GUI objects. This write-sink treatment is a TENTATIVE compatibility policy, recorded as `cpu/null_text_store_tolerated`, counted in snapshots and disabled with `--set mmio.null_text_store=false`. It does not establish whether the handset ignored the store, had a low write alias, or tolerated a firmware defect by another mechanism.

The failed sustained artifacts were retained under `artifacts/devices/lg-w5200/key-runtime-trap/packaged-debug-identical-fault` before rebuilt validation. They remain useful evidence that stopping at the first changed LCD frame would have concealed a later input-path failure.


## Final sustained interactive result

After the scoped low-bus policy, both rebuilt Windows debug and optimized release executables completed400quanta/39ticks against the external originalBIF. All15 reported milestones passed, both native key callbacks completed, and the callback queue/active state were empty at the endpoint. The original LCD was flushed8times with4changed main frames. Its final number-entry screen visibly contains digit1, rawSHA256`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`. This result continues beyond the first changed frame and therefore exercises the former null-store fault. The bounded budget endpoint is intentional, not a diagnostic failure. See validation.md and the compiled interactive artifacts.

Final regression result: **227 passed** with the external firmware. The independent400-quanta/39-tick control retained Insert SIM while the input run displayed digit1 and completed both key callbacks. Full comparison/provenance is retained in `artifacts/devices/lg-w5200/key-causality/validation.json` and `key-causality-summary.json`.


## Stateful SIM UART and task-service dependencies

The local test SIM is consumed by the original serial-card driver, not supplied as a GUI status patch. Reset release observed at file offset0x531CC causes the emulated card to emit ATR3B00. Original native RX at file offset0x4AE40 reads status0x80100008 bit0x40 and data0x8010000A; this routine has no body in the decompiler C. Original TX-complete at0x4B038 advances header/body transmission through register0x80100006. Its completion must run before a queued T=0 procedure acknowledgement, because the driver changes phase7 to phase4 before accepting that byte.

The card implements SELECT/GET RESPONSE, transparent and record reads/writes, PIN verification and retry state, invalidation, and a small synthetic subscriber/provider profile. Unsupported files and authentication commands return explicit SIM status words. It advertises only implemented services. Card protocol layouts follow the contemporary [ETSI TS51.011 v4.5.0](https://www.etsi.org/deliver/etsi_ts/151000_151099/151011/04.05.00_60/ts_151011v040500p.pdf). This is a local test card, with no radio registration/authentication service. Card-file changes currently last for the process lifetime.

Runtime artifacts/devices/lg-w5200/sim-ready confirm original reads of ICCID, IMSI, SST, LOCI, forbidden PLMNs, EF-SPN6F46 and ADN records. The name OpenAI-Mobile came from the configured card's17-byte EF-SPN; it was requested through original A0B0000011. At quantum6051 the firmware produced the first nonblank SIM boot-animation frame. That frame is only a loading-animation dot, so it is not by itself evidence of a usable idle screen or menu.

A SIM RX callback may send an original message that immediately switches to another task. In artifacts/devices/lg-w5200/sim-full the suspended callback's origin was task4, while task8 waited at original audio channel4 stop PC01055198. Preventing audio service while the SIM callback was active caused a host scheduling deadlock. Allowing the separately saved native audio worker and timer callbacks to run removed this stall; no guest task state or request was cleared by the host. This supersedes the assumption that a device callback must return before any other device can be serviced.

## Native AT parser and original sound evidence

The firmware's original task29 accepts an open event5C01 followed by serial RX event5B08. Original task28 TX event5B07 supplies console output. The host uses original message allocation/send wrappers and preserves the borrowing task's complete CPU/stack state. Runtime AT returns OK, ATI identifies LG-G5200 GSM Mobile Station, CSQ returns0,0, COPS? returns0, and an unknown command returns ERROR. The model string is retained as original evidence despite the project name. With no card, CPIN? and CIMI return the original +CME ERROR:10. See at-console.md and the captured JSON-lines transcript.

The original startup sound request selects enter_sound through file offset209D70. It contains one SMAF ATR/Awa Yamaha ADPCM wave:997 bytes decode to1994 mono samples at8kHz. The bounded decoder resamples this to5496 frames at22050Hz; a separately labeled45ms host key tone adds992 frames. The400-quantum baseline recorded6488 frames and both physical-key callbacks completed. Full SMAF event timing, complex music tracks and GSM speech are not implemented; selected unsupported formats remain diagnostic. Audio observation never acknowledges DSP requests. See audio.md.


## SIM readiness, timed startup and original menu proof

Original task61 event3403/payload264 toGUI64 confirms card readiness; the source is sub76874 after successful general-information response1404. The snapshot records current firmware_ready independently from the historical milestone. Native status3405 from the same provider clears current readiness, including PIN/error/removal statuses. Seven diagnostic regressions cover those variants.

At the first SIM animation frame the firmware had already set080FCE5D=1 and08139AC4=1. The original startup dialog handle35 at08131F20 was waiting on native timer600B, deadline1579 when the original tick counter was600. The1083-tick duration came from original134170→12EC36. Thus the loading arc was a finite original animation, not proof of a new SIM blocker.

The completed source probe preserves ordinary boot/card timing, then uses explicit host scheduler configuration (quantum1000, one virtual tick per quantum) to advance that timer. At8500quanta it had completed59 APDUs, read configured EF-SPN Test Mobile, received original AT CPIN READY and IMSI001010123456789, and rendered the original Messages menu following F1 down/up. Both key callbacks and all SIM/AT work had returned. The final main raw digest is44944c49b81fcd9302822f0a9b4d4763d65e4bdd00ead9b76161694b9454b235. The saved pre-key image still shows the last loading arc; no idle-screen/provider-render claim is made from it.

Production SDL F9 insertion/removal also passed: original ATR/APDUs after insertion, original1208→1402→3405 on removal, and original Insert SIM pixels with no phone-key events. The first attempt's pending callback was caused by applying a tiny UART instruction budget to the whole presence callback's downstream GUI delay. Presence callbacks now use ordinary instruction budgets. Captured combined audio request3 was separately resolved by executing the original format2 start/stop worker, which cleared its own request. No new DSP acknowledgement was invented.


## Performance: Python observation and instruction-based time

A fresh original-firmware 400-quantum/39-tick run took 86.020 seconds wall and
85.547 seconds process CPU. It saturated one of this host's 12 logical CPUs;
the low overall CPU percentage did not establish that the emulator was idle.
The 200-quantum profile recorded 7.83 million Python callback entries, including
5.18 million block callbacks and 1.24 million callbacks in bootstrap copy/clear
loops. The baseline also inspected 183,979 semaphore wait/count-signal entries
and their returns. Host LCD polling/presentation was already inexpensive.

Native filtering/ring storage, essential default RTOS observation, batched guest
structure reads, exact bootstrap call-site observation and native planar decoding
reduced the unchanged workload to 5.916 seconds (14.54x). Original frame hashes
occurred at exactly the same quanta; key/timer completion, assertions, scoped
alignment corrections and audio bytes matched. No guest instructions or HLE
contracts changed. Full RTOS inspection and the Python observer remain selectable.
The earlier claim that no C/C++ toolchain was installed was disproven by locating
MSVC BuildTools 18; its x64 compiler builds the project's small observer DLL.

Interactive timing had another independent limitation: advancing each 100 Hz tick
only after ten large CPU quanta made phone timers track emulator throughput. The
window default now measures monotonic host time after original timer readiness
and passes elapsed deltas to the existing original callback. Deterministic mode
remains the headless default and an explicit window option. The actual window
path showed Insert SIM at 2.543 seconds, original key receipt in 59 ms and a
changed firmware frame in 213 ms (simulated physical SDL Numpad7). The SIM run
with unchanged production settings reached READY at 2.506 seconds, returned
original CPIN/CIMI data, and rendered Messages 205 ms after simulated F1. Its
original startup dialog cleared at 14.511 seconds without virtual fast-forward.
These observed timings supersede the earlier need to accelerate the SIM menu
probe. See performance.md and artifacts/devices/lg-w5200/performance/comparison.json.


## Language confirmation: unsupported score startup and saved-NVRAM head copy

The user-reported language-selection crash was native task8 preparing the
confirmation sound, not GUI string allocation. PC01210FB6 reads0000002C through
an intentionally absent score-track pointer. Original construction zeroes all
five slots; the239-byte MTR1 score populates only slot0. No low-bus read semantics
are established by this observation. The explicit unsupported-score device
policy at the verified native start boundary now returns-1; original reset,
mute, amplifier-off and caller-return instructions execute. It is gated by
instruction/callsite fingerprints, native task/channel/descriptor agreement and
bounded checksum-valid recognized MTR framing. Unknown/malformed/ATR assets and
unrelated calls retain their existing behavior. This is a documented tentative
failure policy, not full score synthesis or fabricated success.

Normal Down/OK English confirmation changes original preference081325BA and
mirror080D7A55 from0 to1. Reopening the saved NVRAM exposed the leading-byte branch
of sub_1FEF74: LDRHNE at file1FEFA8/runtime011FEFA0, odd RAM source and odd NOR
destination. Exact subsequent code discards the high byte, produces lowbyte<<8|FF
and consumes one source byte. The scoped packed-byte compatibility policy now
verifies this separate complete pattern and live predicates. The old1FEFFC
trailing-repair path remains unchanged; general odd halfword behavior is still
unsupported.

The normal UI run reaches an original English Settings screen and completes
all16 key callbacks. A separate boot reloads saved English and opens the original
English Settings list. Two explicit unsupported score failures both complete the
original audio cleanup on the same task/stack. The guest's remaining start bit is
recorded, not described as a cleared stop or modified by the host. Source evidence
is in artifacts/devices/lg-w5200/language-final and artifacts/devices/lg-w5200/language-reboot-fixed. Read-only
before/after snapshots confirm language data was persisted through the original
save path; the user's NVRAM was copied into isolated artifacts and left untouched.
See language-settings.md for policy limits and regression commands.


## Local operator registration and charged battery

The previous SIM already supplied Kaleidoscope in EF-SPN and original GUI
storage08132158. The old native AT results were CREG0,2 and COPS0: SIM identity
and network registration are separate. MTS occurs in the ROM250/01 PLMN table,
but was not found as a provider in the inspected runtime SIM/NVRAM state.
The user explicitly requested local registration without network service.

The new endpoint consumes native task61->19 requests0501/136bytes and0505/148bytes
at verified296D8 and frees them through original29AFA. Replies0506/0508 use
original29740/296D8, full saved CPU context and a native task stack. They contain
the configured SIM's BCD home PLMN, a local LAC/cell and explicit absent optional
broadcast-record flags. Registration waits for original SIM readiness and PIN.
Original71BE8/70A08 cancels search timers; original74D7C/72388 produces2F01.
Only the bounded operator-name record is supplied in verified GUI/AT status
messages. No firmware strings, native registration globals or LCD pixels are
patched. The original idle label limit is11 characters; SIM/AT retain the full
name. See [local network](local-network.md) and [operator encoding](local-operator.md).

Original service establishment1802 receives native failure180B/cause3203,
preserving transaction and initiator. Real ATD123; returned NO CARRIER and
AT+CLCC showed no active call. Four native search timers were cancelled and
no further mobility requests occurred across1600ticks. Removal cleared native
registration/operator. Hot reinsertion remains an existing SIM transport
limitation, independently reproduced with the new network policy disabled;
restart the emulator after removing/reinserting a card if it does not initialize.

Battery input is original ADC channel11, not generic indexed MMIO state.
A scoped instruction/caller/task/message-checked tail-call supplies the ROM's
calibrated charged ADC value to original49BE8. Native averaging and1A6C status
produce GUI gauge3 (full) after about6.3 seconds of firmware time. Other ADC
channels retain original handling. See [battery](battery.md).

A normal real-time SDL run with an isolated copy of the user's English NVRAM
rendered the native operator and full battery, returned CREG0,1 and
COPS0,0,"Kaleidoscope", rejected a call and held registration for another1000ticks
without repeated requests. It finished in27.95 seconds; captures are in
artifacts/devices/lg-w5200/local-phone-realtime. The original startup dialog and ADC warmup remain.

Two assumptions were disproven by broader tests. First, original4C678 writes
only u16 key code and u8 action into its four-byte message: the last byte is
uninitialized padding, now sometimes reused from battery status. Tests check
the three semantic bytes, never zero the native padding. Second, a fixed10000
instruction quantum can repeatedly sample the same native critical section,
starving callbacks indefinitely. After32 consecutive deferred attempts with
pending host work and no active injected service, the next quantum ends one
instruction earlier. Every instruction still executes and callback safety checks
remain. The formerly failing Local Test operator run now completes with20 such
sampling probes; the external-firmware regression retains that round quantum.


## Default AT input and both LCDs (2026-09-14)

At this historical checkpoint, host stdin AT defaulted on. The shared
[AT interfaces](../../shared/at-interfaces.md) implementation supersedes that
policy with explicit console/socket ownership and Off by default; the native
parser evidence remains valid.
`display.show_secondary` now defaults true in both built-in and shipped profiles.
The existing layout renders the original secondary buffer below the main LCD.

A default CLI/SDL run against the external firmware accepted piped AT and ATI
with the then-default stdin endpoint, completed both original replies, and displayed both LCDs.
The captured 872x912 window was inspected; both LCD surfaces matched nearest-
neighbor scaling of the original captured framebuffers. A separate run with
both opt-outs had no AT commands executed and hid the secondary LCD. Existing
host-UI/AT/startup/display checks passed, including the external-firmware AT test.

Both rebuilt executables passed the same default window/AT-input check, plus
the existing 400-quantum firmware/input and five-command AT package checks.


## Live Emulation settings and original character input (2026-09-14)

The window now defaults to Auto scale, choosing the largest integer LCD zoom
that fits the displays and controls. Its Emulation dropdown changes secondary
visibility, scale and optional typing (default off) during execution. The
historical terminal toggle below is superseded by **Interfaces**. These are host settings for the current run; they do not
alter guest display buffers or persist into phone NVRAM.

`scripts/validate_emulation_menu.py` executed the external BIF and exercised
actual SDL menu events. On the dummy SDL desktop the default fitted both LCDs
at 2x (616x552); manual 3x used 744x720, and a 1000x950 resize selected 4x. Visible
LCD pixels matched nearest-neighbor scaling of the original buffers throughout.
Menu clicks and scale-entry Enter generated zero phone-key callbacks. Disabled
terminal input was discarded, and enabling it again produced the original
`ATI` identity/OK reply. Evidence is in the ignored
`artifacts/devices/lg-w5200/emulation-menu-source/validation.json` and window captures.

Runtime disproved treating an ASCII value as a physical key code: the original
physical `0x1A01` route indexes an eight-bit matrix-key table. The separate
original `sub_1BF080` produces semantic `0x2309` character events. Optional
host typing now invokes that producer at the verified task64 GUI dispatch
boundary, with signature checks, the native task stack, and full CPU context
restoration. No editor buffer, font, or framebuffer is patched. A suspended
timer callback on a different native task has its own independent saved context;
excluding that case indefinitely delayed text despite the editor being ready.

The external SDL regression navigated Menu > Messages > Write through six
original physical callbacks, then delivered `WwЖé!` in order through five
original character-producer calls. The original W frame shows W with the SMS
counter changing 918 to 917. A separate `中` sample was delivered but rendered
the firmware's missing-glyph box. Delivery is distinct from font/widget support.
Nonprinting/control values, surrogates, non-BMP characters and the firmware's
reserved command range are rejected. See [text input](text-input.md) for the
exact contract and reproducible validation; runtime evidence is recorded in
`artifacts/devices/lg-w5200/text-input-sdl/validation.json` and its original frame captures.

The terminal reader remains a single daemon across live toggles. Disabling IO
invalidates queued terminal lines; active native and scripted commands continue,
with replies retained in the transcript. The menu can reopen IO after `:quit`.

Validation completed: the full external-firmware suite passed 716 checks in
168.10 seconds. Two additional AltGr UI cases were then added; the 85 UI checks
passed without further production changes. Both rebuilt Windows executables
passed all 15 bootstrap/GUI/key milestones, completed both physical callbacks,
and ran the five-command original AT regression. Debug also booted in the normal
window with Auto scale, both LCDs and default terminal input accepting AT/ATI.
No firmware, reference inputs, runtime captures or NVRAM are included in Git.


## Auto canvas, menu controls and reboot lifecycle (2026-09-14)

The previous Auto policy fitted the already reduced natural window. That
feedback prevented a larger zoom when the secondary screen was hidden and
prevented a manual-to-Auto transition from recovering the available resolution.
Auto now retains the desktop/user canvas independently and floors the limiting
width/height ratio after subtracting host controls and display spacing. Its own
SDL resize notifications do not replace that canvas. Auto can exceed the manual
1–16 scale range where the resolution permits it.

The external-firmware menu validator observed 2x with both LCDs at a 944x668
available canvas, 4x after hiding the secondary LCD, then 2x again when restored.
It retained the same canvas throughout. Manual 3x, return to Auto, and an explicit
1000x950 resize also passed pixel comparisons against the original LCD buffers.
The former SIM row and two explanatory footer lines were removed; SIM is now
in Emulation and the footer reads With 🩶 by Tim Abdiukov. Evidence is in
`artifacts/devices/lg-w5200/controls-reset-menu/validation.json` and its window captures.

The two numpad arrangements preserve native matrix events. Phone layout remains
the default (physical Numpad7 sends code 6, digit 1); Original matches PC key labels
(physical Numpad7 sends code 8, digit 7). Both arrangements passed matched input
versus no-input firmware tests, including original GUI message payloads and a
changed original LCD frame. Only the host mapping changes.

Reset and confirmed Delete NVRAM create a new native firmware runtime in the
same window. Three actual 400-quantum boots each passed original scatterload,
vectors, GUI entry and frame assertions. Reset retained saved NOR even when the
initial launch used fresh NVRAM. Delete removed only an isolated test data file,
started the new NOR erased, and prevented the retired runtime saving old bytes.
Current SIM presence/options, durable card files and PIN settings survive phone
resets; card transaction/verification state starts fresh. Phone NVRAM deletion
does not erase the separate SIM card. Startup scripts and pending old commands
are not replayed. See [runtime sessions](runtime-session.md).

The then-current stdin reader was redirected through weak references after each
reboot; it has since been replaced by the shared AT manager, which closes
endpoints on reset. Both retired Machine and Unicorn instances were collected
in the real reset regression. Unsafe/read-only deletion targets and replacement-construction
failures preserve the old session. A diagnostic snapshot failure after a
committed erase finishes attaching the replacement instead of reviving old NOR.
Tests exercise these cases only on temporary storage.

Validation: the full external-firmware suite passed 755 checks in 189.72 seconds.
After final SIM/capture-error fixes, 65 targeted lifecycle/AT/config checks passed
with the external firmware; 109 UI/input checks passed after adding exact Auto
floor and large-resolution cases. Both final executable builds passed all 15 bootstrap/GUI/key milestones, both
key callbacks and five original AT commands against the external image. Their
key-driven framebuffer hash remains unchanged. Package audits passed.


## Toolbar actions and local provider identity (2026-09-14)

Delete NVRAM, Reset and Insert/Eject SIM (F9) now sit immediately left of
Emulation in that order. The dropdown retains its five configuration options.
The action row fits at the minimum window size; a narrow window abbreviates
or omits the duplicate inline title while retaining the OS window title.
Delete still requires explicit confirmation, with Cancel initially selected;
SIM remains a host presence transition, and F9 retains the same behavior.
Neither the action row nor its clicks alter guest LCD buffers or keypad codes.

That iteration changed the built-in provider identity while retaining configured
operator-name overrides. The external firmware's main and secondary idle LCDs
both rendered the configured provider, and the original AT parser returned
the same name through `+COPS`. Local registration remained stable for 1003 ticks
after the unavailable-call check. The dated toolbar validation report and window
capture are retained as ignored artifacts; the run used fresh isolated NVRAM,
never the user's saved data. These historical observations establish matching
provider information across SIM, network, original displays and AT replies.

The 209 relevant UI/configuration/SIM/operator/session/AT/network tests passed
with the external firmware enabled. Both final packages passed all 15 bootstrap/GUI/key milestones, both key
callbacks, and five original AT commands against the external image. Their
runtime summaries confirmed the then-configured SIM provider. Package audits
passed. That profile update retained explicit operator overrides and migrated
only its older preset default.


## Converter digit input and mixed-state numeric thunk (2026-09-14)

The original Menu > Fun (7) > Converter (5) > 8 sequence reproduced the
reported crash exactly: PC 0x0122596A, CPSR 0x60000093, R0 0x40200000 and R1 0.
The input was correctly delivered as double 8.0. A scoped instruction trace
showed Thumb BX PC at 0x01225966 entering ARM at the non-word-aligned address
0x0122596A. The original ARM numeric routine starts at 0x01225968.

ARM ARM A7-33 marks this non-word-aligned Thumb BX PC as UNPREDICTABLE.
The new TENTATIVE word-align-scoped policy therefore applies only at the
profile's evidenced file offset 0x22596E and verifies the 64-byte wrapper/ARM
entry signature on every invocation. It stops before the native branch,
changes only PC and CPSR.T, and yields. The original arithmetic and return
wrapper then execute normally. Unknown instructions remain errors; no generic
invalid-instruction recovery, HLE result, input value or LCD patch was added.
There is one address-specific instruction hook, with no global instruction
observer added. See [Converter compatibility](converter.md) for primary sources,
configuration, strict-mode behavior, and reproduction commands.

The original numeric routine passed 20 external-firmware checks (10 vectors
with each observer backend), including signed zero, negative values, subnormal
values and the largest finite double. Exact results match math.frexp, with
output guards, stack restoration and callee-saved registers checked. The SDL
regression exercised all ten digits, repeated 88 -> 8 -> 0 editing, and 52
original key callbacks. Original LCD captures show 8.00 cm -> 0.08000 m and
88.00 cm -> 0.88000 m. All runtime input/state/captures remain outside Git.

The full external-firmware suite passed 821 checks with no skips in 260.71
seconds. Both rebuilt executables passed the standard 15 bootstrap/GUI/input
milestones and five original AT commands with native observers.

The standalone debug and release Converter runs both completed all eight
navigation/digit transitions and two verified numeric transitions. Each ran
8000 quanta without a crash; both retained the same original 8.00 cm ->
0.08000 m framebuffer as the SDL regression. The reusable package validator
uses a shorter 5000-quantum budget to avoid spending most of the check idling
after the input. Package audits passed and exclude external firmware, reference
inputs, NVRAM and runtime captures. Evidence is under the ignored
artifacts/devices/lg-w5200/converter-package-{debug,release} directories.


## Names/right-softkey discovery (2026-09-14)

The reported PC 0x011F3ECE / read 0x0E is in Voice Memo initialization. The
upper-right virtual Back button sent raw 15, whose original idle short-release
semantic is 0x21C7 (Voice Memo). The actual Names/right-softkey is raw 21,
translated by the original idle resource 0x06F6 to 0x218F. Resource 0x06B7 maps
both keys to Back inside Names; their behavior differs on the home screen.
This disproves the earlier assumption that Soft2 was still unidentified and
that Back/Clear could occupy its position. See [Names evidence](names.md).

The new default upper-right Names / Back button and F3 send Soft2/21. Clear/C
remains code 15 on Backspace and a separate lower button, preserving original
editor behavior. This is a host mapping correction; the distinct Voice Memo
null-read path remains diagnostic rather than receiving a speculative zero-page
alias or memory patch. The actual user NVRAM was copied for isolated validation;
the original saved data is not modified by the investigation.


Validation: 147 existing UI/configuration/physical-input/Converter/language/text
checks passed with the external firmware, followed by the new Names regression
(1 passed). The real-time default-control sequence used virtual Soft2 and F3,
completed 18 native callbacks and three original Names menu opens, compared
Search/Back/reopen frame round-trips, and never entered Voice Memo. A separate
run copied the user's NVRAM, inserted the SIM through F9, delayed opening by
400 ticks and completed the same sequence in 59.89 seconds without altering
the source file. Evidence is in artifacts/devices/lg-w5200/names-default-saved-hot-ready.

The validator waits for both the original frame transition and the next key's
installed descriptor. A fixed 100-tick pause alone was insufficient after hot
SIM startup: firmware can flush a graph before installing its input table.
That was a test-driver race; no production input timing policy was changed.

Both rebuilt packages passed Names/Search/Back/reopen with ten original key
callbacks, the same final phonebook frame, and all 15 firmware milestones.
Their package validator uses deterministic ticks (one per quantum) so a fast
host cannot exhaust its instruction budget before wall-clock-scheduled keys.
Both standard bootstrap/input/AT package checks and content audits passed.


## Ring-tone destructor and expired-context flag (2026-09-14)

The Ring-tone report reproduced with fresh isolated NVRAM at exactly Thumb PC
0x011D4168, writing one zero byte to 0x40C. Native task 63 returns GUI event
0x3808/status 5 for request 0x231B; firmware then closes the ringtone window and
requests its List empty banner. This disproves an initial allocator-corruption
hypothesis: R0=0x400 comes from adding 0x400 to a null argument.

The original destructor at 0x011D3D10 calls free-and-clear, clears the owner,
reloads the null local and calls the stop helper. Native free itself clears the
pointer at 0x01029F6A, matching the reference C. The helper uses this pointer only
for the playing-flag write; it then allocates/sends its original four-byte
0x1A67 audio-stop to task 8. The new independently configurable
mmio.null_ringtone_store policy tolerates only this write after checking both
instruction sequences, register/stack/owner provenance and confirmed RAM bounds.
Other low writes, reads and fetches remain diagnostic; valid live state still
receives the original flag write. The historical bus interpretation remains
TENTATIVE. See [Ring-tone evidence and validation](ringtone.md).

The helper is outside the resident HLE range, so no high-address pointer guard
applies. The fix passed 139 relevant checks with the external BIF and no skips,
plus a copied saved-NVRAM run. Repeated Ring-tone opening/Back completed all
16 physical press/release callbacks and both original task8 audio-stop receipts.
Disabling the policy restored the exact diagnostic. Rebuilt debug/release
packages passed the ringtone path and all 15 firmware milestones, as well as
the existing physical-input and AT baseline validations.

## Game cadence and the uncalibrated 100 Hz default

Original Corsair and Stone Axe use identical stage delay tables decreasing
from 250 to 200. The original game timer wrapper at file 0x1E0C8C / runtime
0x011E0C84 converts these values with floor((13*d+30)/60); runtime request 250
produced 54 native timer ticks in both games. This strongly supports millisecond
delays and 650/3 Hz GSM frame timing. The handoff marked physical tick frequency
UNKNOWN; the chosen 100 Hz default was not a confirmed hardware frequency.

Active gameplay was verified by original game ID/state (Corsair 3/state 4,
Stone Axe 1/state 2), after normal SDL navigation. Fifteen-second source
benchmarks measured Corsair 1.27 FPS and Stone Axe 1.07 FPS at 100 Hz, versus
2.06/1.80 FPS with a 217 Hz diagnostic override. Their intended timer waits
suggest about 4–5 updates/s before processing time, not a claim of measured
handset FPS. Original update execution and LCD MMIO observation add delay
before each timer is rearmed; monotonic elapsed-time accounting alone does
not eliminate that latency.

The earlier animated CORSAIR/STAGE selector is not active gameplay; Confirm,
not a digit selecting the stage, is required to proceed. No production timing
or device behavior changed during this investigation. The repeatable benchmark,
evidence addresses, calibration limits and validation are in
[game-timing.md](game-timing.md).

## Exact game timer units and LCD observation correction

The default real-time rate is now the rational value 650/3 Hz. HostTickClock
retains integer remainder/backlog arithmetic and anchors only when the firmware
timer is ready. Configuration/CLI accept positive integers or rational strings;
existing 100 Hz overrides and deterministic quanta scheduling still work.
Repeated short Machine.run calls preserve the same clock, including equivalent
unreduced programmatic rates such as 1300/6. Snapshots expose exact rate terms.

The observed per-byte LCD task lookup cost is now avoided for repeated one-byte
stores to known data ports 0x10000001 and 0x18000001. Such recent-write records
mark context_sampled:false while retaining address, width and byte value. All
guest instructions, shadows, counters and poll resets remain; first accesses,
command writes, other widths and other MMIO retain fresh diagnostic context.
mmio.lcd_data_context=true restores the expensive per-byte context collection.

With both corrections, 15-second active gameplay samples rendered 42 changed
Corsair frames (2.80 FPS) and 34 Stone Axe frames (2.27 FPS), compared with
1.27/1.07 FPS before correction. These are host measurements, not assertions
about physical-handset FPS. See game-timing.md for the firmware delay evidence,
remaining execution overhead, benchmark commands and artifacts.

Correction validation: **879 tests passed** with `W5200_FIRMWARE` set to the
external reference BIF (`artifacts/devices/lg-w5200/games-final-pytest.log`). This includes exact
rational clock boundaries/backlogs, legacy integer configuration, repeated
short runs, MMIO shadow/context behavior and original firmware regressions.

Rebuilt debug/release EXEs passed their runtime self-tests and original firmware
input, LCD, audio and AT checks. Debug Corsair in the normal window loop and
release Stone Axe reached their native active-game states, rendered changing
frames and passed exact clock accounting. Fixed absolute key schedules in two
headless debug attempts missed menu transitions despite completed callbacks;
those attempts were not counted as gameplay passes. The package validator now
also supports the normal window loop and explicit guest-processing gaps.
See [game-timing.md](game-timing.md) for commands, checks and executable hashes.


## Composer silence and intentionally absent score tracks

The original composer Listen path converts its iMelody into a four-track SMAF
score. The existing audio sink decoded ATR/Awa samples only, so this score
produced no PCM. Native preparation additionally failed after its voice setup
because `sub_20E61E(1,64)` received no sound-chip acknowledgement.

The user's empty-track-pointer hypothesis was checked by executing the original
initializer, parser and validator in isolation. One MTR1 note is valid with
pointers `[T1,0,0,0,0]` and mask1. Four MTR tracks become `[T1,T2,T3,T4,T4]` and
mask15 because the native parser shifts slots1..4 down without clearing slot4.
The inactive duplicate is not an extra track; unused null slots are accepted
native state. Most loops honor the mask, but the metadata scan at runtime
0x01210FB6 reads all five pointers. The one-note preview can therefore fault at
0x2C; four-track Listen reaches the later device-acknowledgement failure instead.
Filling absent pointers would conceal valid native structure semantics.

The bounded composer score adapter retains original parsing, context/handle
ownership, repeats, completion messages and freeing. It implements verified
synthesizer prepare/start/stop/rewind for accepted composer score buffers and
calls the original end-of-media handler using saved/restored native CPU context.
It neither fills absent slots nor relaxes low-address protection. Original
pitch, timing and levels are decoded; generic harmonic voices approximate the
sound, and Yamaha FM instrument timbres remain unsupported. See
[composer audio](composer-audio.md) for evidence, bounds and validation commands.


The final audio review measured 0.27–0.31 seconds of synchronous host rendering
for the 7.5-second captured melody. Its last note sounds through the end, so a
deadline anchored before rendering could truncate roughly 30% of that note.
Real-time score starts now passively sample the monotonic clock after PCM starts,
round upward to preserve the fractional-tick tail, and add only unaccounted host
time to the deadline. Timer delivery, clock accounting and deterministic ticks
remain unchanged. Tests cover rendering delay, prior deterministic offsets,
clock regression, continuous replay and the fractional boundary.


Composer validation: the initial full suite reported 989 passed and one Names
validator timeout. Its screenshots showed the validator had mistaken WELCOME
for the idle screen: the idle key descriptor was installed before the first
home render. The validator now observes original sub_1330D8 calling
sub_1342C0(1), waits for the following LCD flush and checks each native menu-root
transition. It then completed all 18 callbacks and exactly three Names openings;
no production Names behavior or additional delay was introduced.

After the final score-deadline correction, all 225 affected tests passed with
W5200_FIRMWARE set, including native parser semantics, audio PCM, clock and
machine integration, continuous audition, C4 preview, manual Stop and two
identical completed Listens. Both final EXEs passed the normal Composer input
path, nonzero score output, native completion/freeing, all 15 baseline milestones
and all five original AT commands. Final evidence and executable hashes are in
[composer-audio.md](composer-audio.md). An actual WASAPI playback check also
passed. Instrument timbres remain approximate; no firmware data is embedded.


## Normal window closure and console diagnostics

A host window-close event was already a successful stop: SDL QUIT releases held
host controls, Machine.run returns `window_closed` before another CPU quantum,
and the CLI retains exit code 0. No firmware exception was involved. The large
console JSON was the same unconditional final summary used for diagnostic stops;
`NOT_REACHED` entries can simply mean the user closed before those milestones.

After successful session cleanup, `window_closed` now prints a brief message
with the session directory. The full summary, RAM/register snapshots and captures
remain on disk. Writable NVRAM is still saved, audio/WAV finalized, AT input
detached and the UI closed. This terminates host execution at its current point;
it does not synthesize End/Power or claim an orderly guest OS power-off. Real
traps, cleanup failures, budget stops, interrupts and milestone stops retain
their reporting and exit semantics.

The focused regression run passed all 65 checks with the external BIF, including
actual SDL QUIT before the first CPU quantum and after 400 quanta of native
bootstrap/GUI execution. Both returned success, saved matching NOR data and
retained snapshots without printing console JSON. Additional cases verify that
CPU traps (even one whose text is `window_closed`) and save failures still fail,
while budget, interrupt and milestone exits retain their previous behavior.
Evidence: `artifacts/shared/shutdown-tests-final.log` and `tests/test_cli_shutdown*.py`.


## Shared components and an explicit W5200 model

The runtime now composes vendor-neutral CPU/reset, firmware parsing, memory bus,
clock, PCM/codecs and screen capture from `phoneemu`. W5200 defaults/hardware and
its bootstrap, RTOS, device bindings and compatibility policies remain under
`w5200`, with the concrete runtime in `models/lg_w5200`. Historical imports are
retained, and the existing CLI/session explicitly constructs that model.

CPU reset now occurs before image parsing. Scoped W5200 opcode policies attach
after file addresses resolve. The firmware still writes its own CPSR/stacks,
copies executable RAM, clears memory and installs vectors. CPU nominal frequency
remains unknown; the 650/3 Hz native timer is not relabeled as a CPU clock.
BIF header byte order is independent of CPU byte order. Sound remains the existing
bounded device approximation with shared PCM/codec output, not a newly claimed
complete Yamaha chip model. Shared screen descriptors retain W5200's pixels and
can represent other geometries/formats without its flush addresses.

Independent memory tests found a previous partial-page gap: accesses starting
before the confirmed region end, and instruction fetches, could enter page
padding. The shared mapper now guards the region boundary for straddling
reads/writes/fetches, including starts in the preceding page. This adds no global instruction hook and changes no confirmed
RAM extent. Executable RAM remains unified backend storage; unimplemented hardware
cache policies are explicitly rejected. See [architecture](../../shared/architecture.md).


The final memory review added a cross-page case: an ARM926 word access starting
at RAM+0xFFF could overrun a region ending at RAM+0x1001 while bypassing a guard
that began at RAM+0x1000. Guarding from seven bytes before the confirmed end
covers the supported backend's word/doubleword transactions and instruction
fetches without observing an entire valid page. All 46 shared-machine tests
pass, including reads and writes across this boundary, guest-written executable
RAM and explicit host code invalidation.

Sequential before/after release comparisons used the same external BIF, copied
profile, 400 deterministic quanta and isolated NVRAM. All six runs matched
11,237,334 native blocks, 39 ticks, 15 milestones, two key callbacks and both LCD,
WAV and NVRAM hashes. Median whole-process time was 12.815 seconds before and
11.279 seconds after extraction. This noisy short test found no regression; it
is not evidence of a reliable speedup. Evidence is retained in
`artifacts/devices/lg-w5200/architecture-release-benchmark/validation.json`.


The first full refactor run passed 1,089 tests and exposed a language-validator
race. At the calibrated 650/3 Hz timer, its fixed 150-tick spacing could deliver
the next key while a previous menu animation was still visible. Native list
activation alone also precedes completed rendering. The validator now observes
original sub_1DE170, waits for the destination LCD flush, released key and
committed key resources, and verifies the live English cursor before Enter.
It retains all 16 callbacks, original confirmation audio and persisted-English
reboot assertions. No production delay, timer or menu behavior was changed to
satisfy the harness.

Final validation: all 1,145 tests passed in 371.13 seconds with W5200_FIRMWARE
set to the external image; none skipped. This includes the complete existing
firmware suite and the new independent CPU, loader, memory, sound and screen
checks. Both final EXEs passed runtime self-test, 15 bootstrap/GUI/key milestones,
all five original AT commands and normal window closure with saved NVRAM and
brief successful console reporting. Final baseline instruction totals and
frame hashes match the previous executable. See [validation](validation.md).

## Release-host UI validation readiness (2026-09-16)

The new release host reproduced startup races in the Composer, Converter,
Language and Ringtone validators. The Converter's alleged idle capture still
showed WELCOME, and its final frame was the original Enter number editor. Its
zero conversion-thunk count therefore correctly rejected a route that never
entered Converter. Language likewise sent its first F1 during startup loading.
Composer reached its native score initialization but the validator asserted an
LCD change before the original destination flush. No guest trap explained these
failures; original numeric and ringtone policy checks continued to pass.

These validation scripts now reuse the Names regression's evidenced home gate:
observe original sub_1342C0(1), wait for a later main flush, and require the live
home state and idle key mapping. Composer/Converter main/Fun transitions and
Ringtone's Menu/Fun/My Folder transitions also wait for the original active list,
render event, later flush and committed input resources. The native My Folder
list has five entries; capturing it before its render instead recorded the Fun
animation and made the subsequent frame round-trip comparison impossible.
The scripts retain their existing bounded budgets and semantic assertions.
This changes test-driver readiness only; no guest state, timing, opcode policy
or host input behavior is patched. See [release validation](../../releases/v0.1.0.md).

Validation covered all 1,157 test cases without skips: 1,156 passed in the final
full run, and the remaining Ringtone test passed after the final capture fix,
including both two complete original cleanup cycles and the strict-policy
diagnostic. Both rebuilt native-observer EXEs passed all 15 baseline milestones,
five original AT commands and identical LCD/audio hashes.

## Alcatel OT-715 original-instruction bring-up (2026-09-17)

The separate `alcatel-ot715` machine executes the external 6 MiB image from its
original ARM reset vector at zero, through `03C005B0`, native low-memory copies
and remap, `BX 03C008A5`, and OS bootstrap `03C42338`. The observed SVC stack
is `41520`; the original `AAAAAAAA` fill covers `414E0..41A23`. No scheduler,
task creation, GUI, game or real settings-persistence milestone is claimed.

Raw instructions corrected two handoff assumptions. The cold-copy loop at
`03C40D38..50` copies low RAM starting at `5000` to `03000000`, not the reverse.
The graphics surface is allocated dynamically and addressed through
`u32[030DA06C]`; `55430000` is an initial global value, not a demonstrated fixed
framebuffer. Heap initialization proves low RAM through exclusive `60000`.
Physical resource flash at `03A00000` is distinct from mutable `030xxxxx` RAM.
The vector alias becomes RAM on the first protected low store as an explicitly
provisional remap policy; the exact native instruction is retried unchanged.

Native lookup at `03C2145A` requests resource tag `10`, traverses 47 records,
and reaches erased `03FFE014`. The entire final 8 KiB of this supplied image
is `FF`. A separate metadata chain has offsets for tags `10/11/12`, but no
matching payloads were identified. The model reports this exact blocker before
the next native dereference follows `FFFFFFFF`. An isolated empty-tail
experiment instead reached missing-resource error `10003420` and the original
fatal reporter; it did not establish a useful bypass and is not enabled.
Missing board/factory data is supported under this map; alternative bank or
overlay behavior remains unresolved.

Controlled external-firmware tests separately execute the original low IRQ
dispatcher and exception return in ARM and Thumb, and the original NOR erase
and program routines. These establish component behavior, not later normal-boot
milestones. Unknown MMIO reads stop; no globally successful peripheral defaults,
replacement scheduler, graphics/application rewrite, or modem/SIM HLE is active.
See [OT-715 status](../../../OT715_STATUS.md) and [bring-up evidence](../alcatel-ot715/ot715-bringup.md)
for confidence levels, remaining unknowns and reproducible commands.

Writable executable aliases exposed a native cache-invalidation fault when
translation cache removal occurred inside a pre-store callback. Shared aliases
now defer that work until the next instruction using an observer installed
before translation. Ordinary LG mappings do not enable this observer. NOR bus
status is temporary, committed data is synchronized across its views, and
every stopped run restores the array before captures or persistence.

The LG SMS validator also reproduced a pre-existing readiness race: home/menu
entry preceded completed rendering and input readiness. Its test driver now
waits for evidenced native menu/editor dispatch and the subsequent flush while
retaining the existing wall-clock budget and all six original key callbacks.
No LG production timing or guest code was changed for the validator.

The first integrated OT/LG run finished with 1,309 passed, four LG GUI failures
and no skips in 658.01 seconds. Composer, Converter, Names and updated SMS all
passed in a subsequent sequential focused run (four passed, 148.97 seconds),
with unchanged budgets and assertions. A preceding comparison of the same four
checks on archived HEAD `acba5e17` produced three passes and a Composer timeout
in 174.94 seconds, using the same interpreter and native DLL. The evidence
supports existing realtime readiness variability; it is not one clean full-suite
pass or a performance guarantee. SMS's current readiness harness also differs
from archived HEAD. See [LG regression evidence](../alcatel-ot715/ot715-bringup-regression.md)
for the precise blocked state, comparison scope and logs.

### Optional factory resources and baseline clock table

The explicit `--factory-resource-fallback` option now supplies bounded synthetic
board fields for the exact image and erased-directory condition above. It
redirects one native traversal register to a separate read-only directory;
original open/getter/length instructions and consumers still execute. Typed
allowlists and native-code, metadata and descriptor guards reject unsupported
data. The image, NOR contents and erased calibration header remain unchanged.
This is provisional HLE data, not recovered factory configuration.

Native boot completes its initial resource opens, three identified serial write
transactions, and the original timer-based calibration, which stores three
abstract ticks at the default quantum. The serial FIFO completes transactions
after advancing device time; the board endpoint accepts identified write packets
only. No clock-lock flag, endpoint read value or calibration success is invented.

Tag `19` provides one baseline clock row with the native 22-byte stride and two
alignment bytes, an aligned `1901` scalar, one `1902` client mapping and four
`1903` selector bytes. Original `03C023D4` initializes the clock state;
`03C02604` takes its native unchanged-selection path and returns to `03C02480`.
Cached-table guards stop nonbaseline transitions and unsupported clients before
access. The next diagnostic is unsupported structured resource `1A00` at
`03C215BC`. No frequency or sixfold clock-ratio behavior is claimed.
See [factory resources](../alcatel-ot715/ot715-factory-resources.md),
[clock evidence](../alcatel-ot715/ot715-clock-resources.md) and [serial](../alcatel-ot715/ot715-serial.md).

The final OT/component regression run passed 211 tests without skips using the
external image, including 42 focused factory/strict-resource tests. These check
the original clock-init return, alignment, bounds and mutation guards, and
unchanged NOR. Strict mode retains its erased-directory stop.

Final debug and release packages pass their runtime self-tests and reproduce
both OT modes: strict stops at the erased directory; the optional fallback
passes clock initialization and stops at unsupported `1A00`. Both packaged LG
runs complete 400 deterministic quanta, all 15 baseline milestones and two key
callbacks, with raw framebuffer SHA-256
`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`, identical to
the saved pre-change debug/release baseline. This is a deterministic package
regression check, separate from the realtime GUI variability above.

### OT-715 launcher routing and the misleading image-base error

Starting the supplied `.dat` without `--machine` reproduced
`Image base must be page aligned for this backend`. The legacy LG loader read
the file's first word, `00010056`, as a load address. That convention belongs to
LG raw images; OT-715 uses its own fixed memory map and vectors at file offset
`200000`. Rounding that word to a page would load the wrong bytes at the wrong
addresses and would not repair the phone model selection.

The launcher now recognizes the exact eight vector instructions and eight
literal destinations, within the OT-715 machine's existing image-size bounds,
and dispatches to its separate raw loader. This rule is specific to OT-715,
independent of filename or extension. The generic parser, mapping checks and
LG loader are unchanged. Explicit machine/profile/config selections must agree
and take precedence over detection; unrecognized images retain the LG default.
The discovery pass uses both actual CLI parsers' option arities so options placed
before the firmware path do not turn an output directory into the guessed input.
Autodetection does not enable synthetic factory resources or alter storage policy.

The original no-machine launch now executes real reset through OS bootstrap.
Strict mode still reports the known missing resource directory; explicitly
enabling the factory fallback continues through the baseline clock initializer
to unsupported `1A00`, as before.

The targeted loader/launcher regression run passed **94 tests with no skips**
using both external firmware images. It covers matching and near-miss layouts,
renamed files, option ordering, explicit selectors and conflicts, unchanged LG
raw/BIF parsing, native OT reset, and native LG window closure before and after
boot. Missing files and invalid configuration retain normal loader diagnostics.

Both rebuilt EXEs pass their runtime self-tests and auto-select OT-715 from a
plain firmware path: reset through OS bootstrap succeeds, strict mode retains
its resource diagnostic, and the explicit factory fallback reaches `1A00`.
Both LG packages still pass all 15 baseline milestones and two key callbacks,
with the same raw-frame hash recorded above. The release output directory was
held open by another process during collection; a separate staging build was
copied into the existing output directory and validated without stopping that
process.

### OT-715 continuation through native task startup

The next continuation supplies narrowly typed panel, analog/battery, calendar,
storage-reservation, board-option and task-configuration data in the existing
image-specific compatibility directory. It also reconnects the original tag31
record at `03C00A14`; its payload is not synthesized. Original getters, copies,
initializers, RTOS context building and task dispatch continue to execute.
The missing-field policies and native consumers are recorded in
[factory resources](../alcatel-ot715/ot715-factory-resources.md), with separate documents for
each added boundary. The complete NOR image remains unchanged in normal probes.

Native context initialization is now observed before enqueue, since task-create
can dispatch a new task before its public call returns. Scheduler milestones
require the observed TCB install, original stack/frame and native trampoline
entry. A continuation checkpoint has 38 initialized native task contexts, 37
returned creation handles and 51 TCB installs. These observations establish
native scheduler activity; they do not establish a phone UI or a boot timer IRQ.

Added OT-specific devices include delayed ADC acquisition with explicit virtual
battery/ID samples, offline DSP revision/power/frame handshakes, silent output
configuration, disabled comparator configuration, retained memory-range controls,
and the auxiliary serial configuration bank. Unknown data/status accesses remain
localized diagnostics. The selected original LCD driver establishes 100x150
GRAM coordinates. Original scanner, translation and game-coordinate tests now
verify numeric keys, star/hash, arrows and center/select. Isolated component
tests are kept distinct from integrated boot milestones.

The user subsequently requested default HLE. Both the OT profile and its bundled
configuration now enable the compatibility layer; an ordinary detected OT image
uses it without an extra flag. `--no-factory-resource-fallback` selects strict
diagnostics. Explicit CLI values override configuration in either direction.
The exact-image and live-data guards remain active. LG defaults and production
code are unchanged.

A source checkpoint passed 727 selected OT, ARM core, memory/image, routing and
package tests with external firmware, before the later default-selection and
auxiliary-port additions. Default-selection validation then passed 113 focused
external-firmware checks. These are scoped checkpoints, not a new clean full
suite or successful phone boot. Final continuation validation is recorded in
[OT715_STATUS.md](../../../OT715_STATUS.md).

The subsequent native filesystem path identifies fifteen 64-KiB data sectors
from `03A00000` to exclusive end `03AF0000`. The compatibility profile now permits
programming and erasing only that partition; geometry elsewhere remains unknown.
The original packed-byte flash writer deliberately uses four odd halfword loads
whose upper bits are discarded. An exact-image, live-code and operand guard
supplies only the meaningful low byte at those four sites; generic ARM behavior
is unchanged. The original NOR driver then issues commands and polls delayed
status. A later checkpoint completes 23 native program operations with zero
failures and reaches 85 native context installs. Thus the earlier unchanged-NOR
checkpoint no longer describes the full continuation: only the data partition
changes, with code/resources still protected and the input file untouched.

Sparse NVRAM deltas preserve these writes across restart. An existing empty
state file can adopt the newly evidenced partial geometry only after its format,
base, size and firmware hash match. Nonempty geometry mismatches and protected
deltas remain errors. The current callback wait at `03C253B2` depends on a
DSP-side frame service and timer event, rather than an armed compare in the three
general timers. Implementing that path and software IRQ19 now wakes the native
timer task and executes its callback. A further checkpoint reaches 125 context
installs and passes the display task's startup barrier. The native
callback/scheduler are not bypassed.

The continuation through native frame timers, software IRQ19 and command-driven
idle/wake passed 1,025 selected OT, CPU, memory/image, routing and package checks.
Two symlink checks skipped because Windows did not grant symlink creation
privilege; hard-link checks passed. Later focused additions are recorded with
their device evidence. The LG source baseline still passes all 15 milestones
and two key callbacks at 400 deterministic quanta, with unchanged raw framebuffer
SHA-256 `a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`.

The completed source checkpoint passes 1,085 selected tests with two Windows
symlink-privilege skips. Its original analog startup event consumes guarded
`1107` flags while preserving the native uncalibrated rejection, then stops at
missing `1159`. There are 38 initialized task contexts and 130 observed native
context installations; the display event loop is reached, but no GRAM write or
recognizable frame. Rebuilt debug and release EXEs reproduce the same default-HLE
boundary and CPU/milestone/resource state, while explicit strict mode retains
the erased-directory diagnostic. Both packaged LG checks retain all 15 milestones,
two key callbacks and the framebuffer hash above. Staged builds preserve all five
pre-existing user firmware/NVRAM/capture files byte-for-byte.
