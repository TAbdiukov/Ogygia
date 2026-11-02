# Native MCU/AHB idle sleep and eligible interrupt wake

## Hardware and native evidence

**CONFIRMED primary:** MT6223 Rev2.10 section8.2.4,
[printed page281](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=281),
defines SLEEP_CON bits0–3 as write-only stop requests for MCU, AHB, host DSP
and slave DSP clocks respectively. Their defined resets are0. MCU/AHB resume
on an interrupt request; MCU can also resume on reset. The AHB can temporarily
resume for an AHB-master request, then sleep again. The table does not define
physical readback or an automatically cleared readable latch.

**CONFIRMED raw:** copied native IDLE `40000E74` reaches either of two exact
halfword stores to80000114:

| Store | Native value | Immediate post-store boundary | Requested scope |
| --- | --- | --- | --- |
| `40000F10` | 3 | `40000F12` | MCU and AHB clocks |
| `40000F16` | 1 | `40000F18` | MCU clock only |

The native task disabled IRQ/FIQ through its LockIRQ helper before these
stores. At F12 it branches to F18, then moves saved R5 into R0 and calls
RestoreIRQ at `40000F1A`. A wake must therefore allow execution to resume
while CPU I/F bits are still set. Requiring the CPU to accept an exception
before waking would prevent the native restore path from executing.
There is no WFI instruction substituted for this store sequence.

The matching public family
[`IdleTask`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1c/idle_task.c#L294)
describes clock suspension until IRQ arrival and the same DCM sleep choices.
The preceding [EMI fence](idle-emi-fence-evidence.md) is a separate guarded
ordering operation, not the sleep operation itself.

**CONFIRMED raw future clear:** the native common IRQ dispatcher reads the
existing request shadow at `0812702C`, masks out low bits0/1, and writes it
back at `08127032`. This is the path which can clear the retained MCU/AHB
request bits in the current model. Manufacturer WO access still makes that
readback an explicit request-shadow policy, not observed silicon readback.
The sleep controller neither manufactures zero nor clears that shadow on wake.

## Controller and execution boundary

`MCUIdleSleep(..., enabled=False)` defaults off. When selected, only the
two exact native value/PC/width combinations above can arm a pending request.
Unsupported DSP-stop bits, widths and other callers remain diagnostic. Native
zero writes delegate to the existing startup/IRQ-clear owner. The controller
does not provide SLEEP_CON readback.

Admission verifies the exact external unlocked image, full live copied IDLE
body/literals, unchanged KAL caller `08101AD4+30`, saved return
`SP+24=08101AE3`, source registers and bounded native stack. The current
TCB pointer is read from40006594. Its native TASK magic, IDLE name, priority255,
entry40000E75 and stack bounds must agree. For value3, native DCM state at
40006130 must be2, reached after the real clock-switch call. All provenance
reads stay in ordinary memory.

The Board's successful store validation sets `sequence_pending`, but does not
increment a committed request or immediately block execution. The parent's
post-store code gate must call `commit_instruction` at F12/F18, before admitting
that next instruction. The controller checks unchanged code/task/frame/registers
and masked Thumb-SVC context, then records the request and sets `sleeping=True`.
The machine stops execution there. This commits the actual bus store without
executing a later native branch or pretending the request was ignored.

The controller never advances time, runs instructions, changes guest memory,
sets a CPU mode, injects an interrupt, reads cause or acknowledges a line.
The parent maintains separate accounting:

- `instruction_clock` remains true pre-instruction admissions.
- `device_clock = instruction_clock + sleep_elapsed_ticks` drives the existing
  timer/TDMA domains using their existing ratios and epochs.
- While sleeping, only actual existing device deadlines advance the device
  offset. CPU admissions remain fixed. Device callbacks create their normal
  request levels; there is no synthetic task, timer expiry or wake IRQ.

`wake(controller_snapshot, time)` independently verifies the controller's
pending/level/request formula, masks, active arbitration state and eligibility.
Its timestamp must equal the actual device-clock callback. The current policy
requires a real eligible unmasked source with no active claimed source,
independently of CPU I/F bits. A masked or in-service request does not wake this
model. That controller-level selection is explicit emulator policy; the primary
does not settle every physical mask/wakeup wiring detail. Source requests remain
untouched so the native cause/EOI path handles them normally after CPSR restore.

AHB-master temporary wake, physical clock settling, reset handling and DSP-stop
semantics are outside this component. No DMA transfer start is currently
accepted, so no DMA bus request is silently satisfied. The device-clock offset
is deterministic virtual time, not a claim about CPU cycles or measured latency.

## Checked API

```python
controller = MCUIdleSleep(
    external_firmware_data,
    memory_read=diagnostic_memory_read,
    registers=lambda n: cpu.reg(n),
    clock=device_clock,
    enabled=False,
)
controller.write_override(address, width, value, pc=cpu.reg(15), sp=cpu.reg(13))
controller.commit_instruction(poststore_pc, r0=cpu.reg(0), r1=cpu.reg(1),
    r2=cpu.reg(2), cpsr=cpu.cpsr, sp=cpu.reg(13))
controller.wake(interrupts.snapshot(), time=device_clock())
```

`set_request` aliases `write_override`; `observe_instruction` aliases
`commit_instruction`. `sleeping`, `sequence_pending` and `snapshot` expose
host execution state. Snapshots preserve the first committed request alongside
latest request/wake, counts and elapsed device ticks. These historical records
are not physical register-latch readbacks.

## Validation and controlled continuation

All48 cases in `tests/test_ot208_idle_sleep.py` pass with the external image,
including actual native H16 stores1/3 and their first post-store boundaries.
They cover disabled default, exact access/source/context, TCB/caller/stack
guards, no commitment before post-store, IRQ mask/arbitration consistency,
monotonic device time, native zero delegation, repeated requests and snapshot
preservation. Native fixture writes are CPU stores; the controller makes none.
Parent device-clock integration checks are reported separately.

**CONFIRMED controlled hot continuation, not yet a fresh reset-to-sleep run:**
the verified value3 store completes at device time69,920,869. CPU execution
then remains blocked while existing devices advance87,323 device ticks to
70,008,192. At that exact boundary, real TDMA hardware line1 becomes eligible:
request mask2, asserted mask2, controller active=None and can_deliver=True.
The CPU's committed CPSR is still F3. One request and one wake are recorded;
the interrupt controller request is not acknowledged by this operation.

Execution resumes through the native RestoreIRQ path and actual exception
entry. It next stops at the separate clock-recovery EMI read `24000000` at
`40000F7E`:69,920,908 true instruction admissions and70,008,231 device ticks.
The parent offset remains87,323, keeping the two counters distinct. This
controlled continuation is saved in the live external directory
`runs/cold-unlocked-virtual-battery-20261102`; its name does not turn the
hot upgrade into cold-run acceptance.

At this F7E stop the retained SLEEP_CON request shadow is still3. The recorded
MMIO tail includes the native sleep write and MCUCLK read0 at F56; it contains
no SLEEP_CON read/zero clear yet. The common native IRQ clear described above
is still future at this boundary. A preliminary assumption that it had already
cleared was rejected by the actual request shadow and access log.
The displayed frame is still the first startup logo. No new GUI frame or
host-key UI transition is claimed. All changes remain uncommitted under the
user's visible-milestone hold.

**CONFIRMED subsequent fresh source-cold verification:** session75676,
saved externally at `runs/cold-unlocked-native-sleep-20261102`, reaches the
same still-strict F7E recovery read from reset. It records69,920,903 true CPU
admissions and70,008,231 device ticks, with87,328 sleep ticks. The single
native request wakes on actual TDMA hardware line1 at70,008,192, with no CPU
instructions admitted during the blocked interval. The five-tick difference
from the earlier hot continuation is retained rather than conflating their
counter histories.

At this cold checkpoint the native kernel clock is44, UEM's timer remaining
count is74, one initial EMI fence has completed,183 task dispatches validate,
and125,598 NOR halfwords have been programmed. The runtime still has one logo
frame and zero native UI key events. This accepts the reset-to-first-sleep/
wake path; the recovery fence and future timer expiry/GUI progression remain
separate requirements. Source-cold execution took166.98 seconds in that test;
host duration is performance data, not a modeled hardware timebase.
