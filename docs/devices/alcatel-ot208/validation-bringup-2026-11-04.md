# Checked OT-208 continuation groups, 2026-11-04

All firmware, diagnostic captures, source copies and complete states are
external development inputs. The exact unlocked ALNL1 image is supplied at
runtime; neither image bytes nor decompiler C are compiled into the emulator.
The tests below use configured external fixtures. Skips are not passes.

## Receive credit, deferred caller and final shutdown cleanup

An independent immutable source tree, Git tree
`4b7c8b9f0b29775a22b32345a46b892cae11fe4d`, passes170 checks with zero
skips in860.96s. Its source hashes remain unchanged before/after execution.
Documentation edits made after that source freeze do not change production
or test files. This is a validation duration under concurrent development
load, not an emulator performance measurement.

The configured group contains the final-zero, final-cleanup and installed
Machine/archive suites; second empty-credit and append-only native-credit
suites; bounded trace projection; and registered deferred-caller component
and installed suites. Native execution uses original ARM/Thumb instructions,
normal MMIO routes and complete state save/load.

| Family | Confirmed real boundary | Remaining limit |
| --- | --- | --- |
| Registered deferred receiver | Three selected virtual words execute through the original callback and result publication at CPU101223769/device112748851 | Later SIM completed-transfer fence and SIM-present Home |
| Second receive job | Empty1096 result and original CPU credit return1096→1644; all3288 test words and1096 pending commands retained | Own output/input1097 remains separately guarded |
| Final shutdown cleanup | Original queued analog zero, one explicitly selected test input and original AFE clear; later normal SIM pre-read archive at CPU221963901/device546324733 | Later SIM caller, final NV/FS drain, RTC command and board-off acceptance |

The group checks wrong caller/code/frame/width, missing or rewritten source,
replay and stale timing rejection; partial/completed full-graph roundtrips;
fresh callback/authority bindings; monotonic passive cursor behavior; and
preservation of every earlier spent input, pending DSP request and unknown
control mask. It supplies no physical RF sample, DSP completion, card data,
new contact or final storage/off event.

Detailed evidence is in [registered receive callers](receive-nvram-caller-context.md),
[receive credit](receive-job-epochs.md) and
[final shutdown cleanup](shutdown-final-cleanup.md). Existing no-SIM Home and
native IMEI acceptance remain separate from these initialization/shutdown
branches.

## Completed-transfer fences and native virtual power-off

The independent immutable Git tree
`c7bc557419472628be47d50b7aeb9b90dc11ba1d` passes228 configured checks,
zero skips, in709.65s, with unchanged production/test source hashes.
Documentation changes after this freeze do not change executable/test files.
The group covers installed completed-DMA IDLE and IRQ fences; exact older
history migration; shutdown's retained-OFF masked return; saved-hook replay;
the virtual RTC actuator; native one-store power-off and external storage
restore; CLI/window/audio/state controls; and existing native Home/Hash/IMEI.

The accepted real power-off capture is
`runs/native-virtual-power-off-20261104-061500/powered-off.ppst`, SHA256
`d5aafd11e68b0d9a77ae1f3fbfe9f2cad9282af77c6ab8488a6d7f68a31f4e78`.
The original H16 store at080DC686 is followed by the virtual cut at080DC688,
CPU227402971/device551763803. The full22,566-node model restores exactly;
three further run calls preserve the complete phone without advancing time.
The external completed storage pair commits once and restores identical
filesystem bytes and four registered records/two paths at fresh clocks0.

Four real-archive SDL-dummy checks verify native pixels, frozen input/audio,
shared slot save/load, Reset availability and a normal CLI loaded-off session
with its actual external storage flush. The separate100-case host group
covers paused serial endpoints and required flush failures. These tests do
not automate the desktop or establish physical keyboard acceptance.

SIM boot still stops at a later pending-card CTIRQ1 fence after75 completed
card transactions; its new category is a separate investigation. Physical
PMIC behavior, full post-shutdown reboot, changed-setting durability and
shared physical-keyboard acceptance remain outside this group's result.
See [virtual power-off](virtual-rtc-power-off.md),
[IRQ recovery](sim-dma-irq-recovery-fence.md) and
[the current milestone scope](runtime-feature-milestones.md).
