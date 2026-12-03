# OT-756 runtime evidence

The [operating guide](README.md) covers ordinary launch and controls. The
[compatibility status](OT756_STATUS.md) records supported behavior and limits.
This page connects the native findings that establish those results to their
detailed evidence. [Regression coverage](validation.md) records the independent
test scope. Firmware, captures, save states and runtime storage remain external.

## Firmware, reset and memory

<a name="ot-756-bring-up-and-validation-history"></a>
<a name="archived-implementation-status-log"></a>
<a name="original-status-page-introduction"></a>
<a name="retained-nor-and-serial-foundation"></a>
<a name="historical-active-queued25-programming-and-seeded-original-reset039"></a>
<a name="historical-v6-checkpoint-and-native033"></a>
<a name="historical-native026-unchanged-code-continuation"></a>
<a name="v5-protected-tail-execution-checkpoint"></a>
<a name="native4002-entry-and-group-barrier-wait-checkpoint"></a>
<a name="protected-lower-nor-execution-checks"></a>
<a name="earlier-cache-and-native-continuation-004"></a>
<a name="memory-and-virtual-policy-decisions"></a>

The supported raw image is 16 MiB, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Its scoped reset alias runs the original instructions at PC zero. Native
scatterload copies four ranges and clears five before kernel entry. The
firmware sets its banked stacks and dispatches its own tasks. Reset
remapping and initial board values are emulator policies. The binary-derived
executable and resource windows, mutable RAM and calibration storage have
separate backing. The decompiler's base is an address convention.
[Reset evidence](reset-evidence.md) · [Memory contracts](memory.md)

| Half-open guest range | Modeled backing and boundary |
| --- | --- |
| `[0,0x1000)` at reset | RX view of original raw `[0xC00000,0xC01000)` until the observed scatter store |
| `[0,0x60000)` after remap | Independent RWX RAM for native vectors, code, stacks and heap clear |
| `[0x03000000,0x033CEBB8)` | Independent RWX RAM with the original bounded copy/clear extent |
| `[0x033FE000,0x033FF608)` | Independent copy/transform RAM with exact original metadata bounds |
| `[0x03800000,0x04000000)` | RX view of the original upper image half |
| `[0x02800000,0x03000000)` | Bus-owned lower NOR. Program/erase ownership is restricted to the 54 × 128 KiB software sectors below `0x02EC0000` |
| `[0x02EC0000,0x03000000)` | Protected original-NOR execution and command view, guarded by live ARRAY ownership and observed instruction identity |

Known `0x0400xxxx` imports use guarded virtual ABIs. Physical aliasing and
backing remain unknown. The protected lower-NOR model checks original
ARM/Thumb instruction extents, preserves guest vectors and restores
mapped array or adjacent RAM bytes after rejected transactions.
[Protected NOR execution](flash-execute.md) · [ROM import boundaries](rom-library.md)

## Native copied-code RAM and hash-tail investigation

<a name="historical-v5-direct-relocation-callers-and-native032"></a>
<a name="historical-v4-structured-ft17-lanes-and-native031"></a>
<a name="historical-native029-owned-byte-lanes-checkpoint"></a>
<a name="historical-native028-one-byte-nor-tail-checkpoint"></a>
<a name="two-copied-initialized-data-fields-checkpoint"></a>

The native loader copies the exact 5,640-byte runtime overlay, then hashes
and transforms four smaller ranges. The copied code and transformed bytes
are independent of their lower-NOR source. A zero-byte hash finalizer
requires its own live caller and metadata proof. An unaligned ARMv4 word
load at the region's end minus two reads the aligned containing word and
rotates it by 16 bits.
[Runtime overlay](runtime-overlay.md) · [Hash-finalizer ABI](rom-library.md#native-hash-finalizers-zero-byte-tail)

## Native startup configuration and services

<a name="general-service-availability"></a>
<a name="source1-command-and-native-timer-worker-chain041"></a>
<a name="native1007-auxiliary-configuration-checkpoint"></a>
<a name="native3001-sequential-initializer-checkpoint"></a>
<a name="owned-empty-directory-prefix-checkpoint"></a>
<a name="protected-c000-worker-and-armv4t-interworking-checkpoint"></a>
<a name="owned-query-api-and-native-irq-checkpoint"></a>
<a name="startup-services-and-finite-ea-verification"></a>
<a name="earlier-serial-f0-checkpoint-and-native-continuation-008"></a>
<a name="earlier-serial-e0-checkpoint-and-native-continuation-007"></a>
<a name="earlier-pair-table-checkpoint-and-native-continuation-006"></a>
<a name="earlier-external-port-checkpoint-and-native-continuation-005"></a>
<a name="earlier-table-copy-continuation-003"></a>
<a name="earlier-guarded-hle-checkpoint"></a>

The native resource path opens, reads and closes the expected objects,
allocates its own providers and writes the original configuration. The
model retains known exact-width stores and returns only the documented
virtual board fields. Caller-independent passive reads and memory
primitives keep their argument/ownership checks. Serial setup preserves
the native EA/F0/E0 request, cleanup and return paths. The controlled F0
run consumed the E0 error, drained the failed transaction and let the
native wrapper leave its output word zero and set fallback flag 1.
[Platform services](platform-services.md) · [Serial requests](serial-evidence.md) · [General HLE availability](hle-availability.md)

The native lower workers use original executable NOR, copied initializers,
empty-directory handling, and the actual group barrier before return.
Setup register values remain owned by the documented producers and do not
authorize extra callbacks or resource mutations.
[Lower worker](lower-worker.md) · [Data initialization](copied-data.md) · [Directory prefix](directory-prefix.md) · [Lower initializers](lower-initializers.md) · [Worker 4002](worker4002.md) · [Auxiliary configuration](aux-serial-config.md)

### Native window configuration and first dispatch

Resource-derived window setup and its bounded stored-bit baseline preserve
the original allocation, callback registration, RAM writes and both
enclosing returns. Following original reset in run 015, the firmware
restores and dispatches its newly admitted context through the original
ARM restore, trampoline, saved entry and next instruction.
[Window configuration](window-config.md)

### Native interrupt-setup checkpoint

The native initialization pair retains the write-only stores, handler
installation and original RAM/return instructions. IRQ admission and status
remain device-owned.
[Interrupt setup contract](irq-setup.md)

### Sparse channel configuration checkpoint

The native channel initializer performs the nine ordered halfword
read-modify-writes, its resource and RAM operations, and registration before
return. Its external port has one E800 backing. The physical role of this
configuration remains unknown.
[Channel configuration](channel-config.md) · [External port](external-port.md)

## Native dispatch, interrupt ownership and time

<a name="historical-bounded-continuation-and-timer-v2-checkpoint"></a>
<a name="m3-acceptance-production-native043-plus-supporting-contracts"></a>
<a name="historical-production-native-m3-attempt042"></a>
<a name="historical-disabled-timer-pairs-and-original-reset038"></a>
<a name="historical-source1-frame-snapshot-and-original-reset037"></a>
<a name="historical-opt-in-source1-clock-and-original-reset036"></a>
<a name="historical-mailbox-control-v2-and-seeded-original-reset035"></a>
<a name="historical-v3-coherence-guard-and-native030"></a>
<a name="historical-native027-free-counter-programming-checkpoint"></a>

Original firmware installs its IRQ handlers and executes architectural
exception entry, nested save/restore and return. Interrupt ownership
follows live native frames and device transactions. Retained events may
share a quantum, but each device cause is admitted and retired separately.
[Native IRQs](irq-evidence.md) · [Nested IRQs](nested-irq.md) · [Source 0](source0-mailbox-availability.md) · [Source 1](source1-nesting.md)

The production M3 run starts from original reset with fresh writable NOR
under its recorded legacy timing profile. It reaches the source-19 waiter
after source-0 generation-2 expiry and executes native selection, saved
frame restore, callback/free/poll and architectural IRQ return. The
milestone stops at a host diagnostic boundary after the actual native
return and next instruction.
[M3 criteria and scope](native-m3.md)

The ordinary clock profile uses `counter32768`, `instruction-budget`,
2,000 instructions and four raw ticks per epoch. A legacy archive retains
its captured profile. Timer-history host acceleration preserves native
accesses, state and clocks. Deadline reads are passive and expired
programming retains its first pending cause.
[Virtual time](virtual-time.md) · [Deadline timer](deadline-timer.md) · [Queued timer](queued-timer.md) · [Timer history benchmarks](performance.md)

IRQ-origin and ordinary SDK logger timestamps remain tied to their exact
owning contexts. The ordinary mode-0 logger and finite task-1002 caller use
distinct live proofs even when a stack address recurs. Original instructions
publish the logger records and retire native cancellation.
[Error logger](error-log-timestamp.md) · [Queued cancellation](queued-error-disable.md) · [Clock/lifecycle comparisons](clock-lifecycle-2026-10-27.md)

## Native display, Home, SIM and applications

<a name="historical-progress"></a>
<a name="latest-saved-continuation"></a>
<a name="m4-property-continuation002-first-input-returns-serial-route-blocked"></a>
<a name="m4-continuation-observation001-log-calls-complete-hash-property-blocked"></a>
<a name="lcd-startup-checkpoint-dc3bede"></a>
<a name="earlier-board-and-lcd-continuation"></a>
<a name="archived-guide-progress"></a>

The virtual LCD ID `0x0773` selects an original panel path. Native traffic
establishes 16-bit and paired 18-bit pixel packing and original ARM redraw
paths. The logical projection and orientation are model policies. Native
IRQ2 scanning and callbacks consume original keypad press/release inputs.
[LCD redraw](lcd-transparency.md) · [Native keypad](native-keypad.md)

The camera-themed startup frame and the original Russian absent/unreadable
SIM notice were reached through native rendering. The inserted test card
uses the original IRQ8 ATR/file-read path. These observations are distinct
from Home, which the firmware reaches through the original initializer and
caller return under the recorded pristine-card run.
[Boot display and SIM evidence](boot-progress-2026-10-23.md) · [SIM model](sim-card.md) · [Home acceptance](home-acceptance.md)

Native menus, number/SMS/browser URL fields, prompted language selection,
practical first-level Gulo's Tale with shortcuts, and scoped Camera/Video
routes have their own display/input checks. The accepted photograph and
recorded H.263 clip use deterministic virtual camera input. Native discard
and physical exit/reopen are observed for the temporary captures. General
album-save durability, hardware sensor behavior and general playback
remain outside those results.
[Menus](menu-leaf-type.md) · [Input fields](direct-typing.md) · [Game](games-evidence.md) · [Photo](camera.md) · [Video](video-camera.md)

## Storage, interfaces and power

<a name="historical-foundation-validation"></a>
<a name="decisions-and-open-limits"></a>

The documented language selection reaches both native setters and drain,
then an independent NOR-only cold run reads those values and reaches
English Home. Native file import and JBlend installation verify their own
storage objects and reboot results. Firmware/profile inputs, committed NOR,
volatile RAM and full save-state identity remain distinct.
[Settings persistence](settings-evidence.md) · [Storage](storage-evidence.md) · [File import](file-transfer.md) · [JAR import](jar-transfer-evidence.md)

Wired AT uses the original producer, UART0 and parser. The verified recovery
route survives bounded NUL/FF input, returns native `ERROR` to an unknown
command, then returns `OK` to `AT`. UART1 has its separate initialization
requirements. Native Infrared driver expiry and re-enable have distinct
virtual timer coverage from optical exchange.
[Wired AT and UART](uart.md) · [Infrared](infrared.md)

Sound command/upload/close and native completion remain distinct from
approximate host PCM generation. Native logical-file reads verify the
recovered WAVE payloads. The documented physical held-End path completes
native storage retirement and power-off. A retained off window admits no
guest work or serial input until Reset or a state replacement.
[Sound and logical files](sound.md) · [Power and stopped window](runtime-errors-and-power.md)

## Milestones

The operating guide and [compatibility status](OT756_STATUS.md#milestones)
separate reset/scatterload/resource acceptance, native dispatch (M3),
native Home, bounded input and application routes, recorded persistence,
and off/restore behavior. Packaging smoke tests establish startup of the
recorded binaries. Firmware runs establish their own scope, and full
regression results are recorded separately.
[Validation](validation.md)
