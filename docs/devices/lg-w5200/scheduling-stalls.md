# LG timer and input scheduling stalls

## Reproduction and cause (2026-10-23)

The supplied external image, SHA-256
`a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`,
returned its original `ERROR` for raw `ATTHISDOESNOTEXIST\r`. Six cold/boot
timing cases, using instruction quanta of 10,000, 100,000 and 1,000,000,
also answered a subsequent `AT\r` with `OK`. The unknown-command parser itself
was not consistently broken.

A longer warm-SIM run did reproduce the reported loss of responsiveness after
malformed AT exchanges and ordinary digit input, with Direct typing disabled.
Native timer callbacks stopped at tick 8,193 while elapsed host ticks continued;
later AT bytes and physical key transitions remained queued. No AT, SIM,
network, audio or input callback was suspended. The native task was task 4,
with adequate stack headroom, FIQ enabled and scheduler notification depth
`state+5 == 1`. This was a real rejection by the existing callback safety gate.

The original notification helper at SRAM `00FE542C` clears that depth normally.
Instruction-by-instruction observation of the captured original idle path found
a repeating 400-instruction cycle, including safe intervals. The default
100,000-instruction quantum repeatedly stopped at the same unsafe phase.
The previous recovery shortened only every 32nd deferred quantum by one
instruction, slowly walking backward through a long unsafe interval. Five such
probes had not released the queued work during the observed stall.

A diagnostic replay of the captured RAM and active SVC registers retained the
stall for another 100 ordinary quanta (21.15 seconds). Changing only the
instruction quantum to 9,973 allowed the original AT `OK` and queued tick
completion within 10 quanta (0.214 seconds). This diagnostic is not a complete
save-state replay; fresh-firmware regression checks provide the executable
coverage. Captures remain local under
`artifacts/devices/lg-w5200/at-stall-independent` and
`artifacts/devices/lg-w5200/at-stall`.

## Sustained AT admission

An independent deterministic control maintained about 1 KiB of raw unknown AT
input across 240 scheduler quanta. The original parser repeatedly emitted
`ERROR`, but AT allocation/send admission always preceded queued timer/key
callbacks. Completed native ticks stayed at 15 while due ticks reached 39;
both queued physical-key callbacks remained unstarted. They resumed after the
AT stream stopped. This reproduces starvation without a parser error or a
critical-section sampling problem.

## Correction

After eight unsuccessful ordinary admission checks, the emulator samples up
to 256 consecutive original instructions inside one scheduler quantum. It
stops as soon as the complete existing safety gate accepts the current task,
or a normal CPU event occurs. Exhausting that bounded window returns to
ordinary execution before another attempt. Virtual ticks, host input and
quantum accounting advance once per outer quantum, rather than per sampled
instruction. Guest lock depths, FIQ masks, stack bounds and callback return
ownership are unchanged. NOR command-store restoration still runs at each
instruction boundary inside the probe.

Admission now alternates between pending native timer/key callbacks and new
SIM/network/AT work. Initial device ordering and suspended-service guards are
preserved. Sustained raw AT input consequently leaves time for original timer
and physical-key helper execution.

`tests/test_safe_point_sampling.py` uses an independent real-CPU polling loop
with the observed 400-instruction period. It checks prompt recovery, original
register restoration, all rejection gates, bounded retries, unchanged timer
accounting and CPU-event interruption. `tests/test_at_fairness_firmware.py`
uses the external image and exact raw unknown-command traffic. The latter
failed before the correction with native ticks stuck at 15, and passes after
the correction with timer/key progress during the stream and a subsequent
original `AT` response. The first focused run passed all 38 sampling, AT and
native traffic checks with `W5200_FIRMWARE` supplied.

`tests/test_at_liveness_firmware.py` separately starts with a fresh SIM/Home
screen, checks exact `ATTHISDOESNOTEXIST`, another unknown command and a line
without an AT prefix, then requires a new native `AT` response and physical
digit input after each. All four digits must reach the original GUI, change
the framebuffer and leave its held count at zero. The functional case passed
in 18.91 seconds. It does not select a particular critical-section phase.

The captured native stall also recovered with the production correction at the
unchanged 100,000-instruction quantum: the queued native ticks and original
`AT` response completed within 10 outer quanta (0.255 seconds in that replay).

## Rapid Up/Down in Messages (2026-12-17)

A headless elapsed-time run on the same V309 image opened the original Messages
menu and alternated physical Up and Down. Under sustained input the host queued
presses and releases faster than it delivered them. After 60 Up/Down pairs and
15 seconds of recovery, task 64 had received the same 61 key edges the host had
completed, including the two menu-opening edges. Most later edges were still
waiting on the host. The native GUI mailbox had a waiting receiver and the menu
was still drawing. A shorter baseline burst eventually drained and accepted a
new key. These observations establish a long input delay from the host backlog.

Between native callbacks the guest resumes normal execution. On the elapsed-time
path, that often used a full 100,000-instruction slice before the host could
check admission again. While a key callback is queued or running and task 64
exists, the emulator now caps these CPU slices at 1,000 instructions. This
gives queued keys and ticks more frequent admission opportunities. The original
key helper still sends each message through the native queue. FIFO order,
safe-task admission, and the monotonic timer source are preserved. Deterministic
runs retain their configured instruction cadence for quantum-based scripts.

The headless regression opens native Messages, sends 48 alternating physical
key edges 25 ms apart on a controlled host clock, and checks that task 64 receives
them in order within a fixed CPU slice budget. It also verifies that the guest
held count clears, native time advances, and a subsequent right softkey renders
native Home. With the old 100,000-instruction slices, only nine of the 48 edges
reached the GUI within the same budget in the comparison run.

In a separate elapsed-time stress run, the shorter slices delivered all 240
navigation edges from 60 Up/Down pairs. The backlog cleared about 10 seconds
after the burst, and a fresh Up tap changed the menu frame. This wall time is
specific to the test host and its load. A separate synthetic run queued all 48
edges at one clock instant and later hit a four-byte unmapped read at
`0x20259030`, from `ldr r2, [r4, #8]` at `0x01028B58` in the native timer-list
insertion routine. The cause of the invalid link remains unresolved. The paced
regression and the elapsed-time stress run completed without this diagnostic.

```powershell
$env:W5200_FIRMWARE='C:\firmware\W5200P16_7_V309_040827.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_rapid_navigation_firmware.py -q
```

## OT715 optimization assessment

LG-specific profiling found the DSP initialization poll and shared handshake
hooks negligible in the measured cold/steady/AT scenarios. Framebuffer capture
and decoding took about 3 ms across 15 steady-state flushes. The larger display
cost was the MMIO transport: 28,660 original LCD byte writes in 100 quanta still
entered Python, accounting for roughly a second of profiled callback work.
OT715 register addresses, DSP completion latches and LCD geometry are not LG
device evidence.

A RAM-only shared-storage experiment used the existing `mem_map_ptr` path and
read exactly the backing storage used by Unicorn. A 500-quantum comparison
matched full banked/CP15 CPU state, confirmed memory hashes, NVRAM, both display
results, RTOS counts, callbacks and MMIO state. Isolated captured-stack/TCB/state
reads were 2.33 times faster in CPU time, but whole-emulator timings were mixed
and the final pair was slower. The production mapping is therefore unchanged;
no overall speedup is claimed. LG-specific guarded LCD-write batching remains
a separate optimization candidate requiring device/observer equivalence tests.
Profiling and A/B evidence stays under
`artifacts/devices/lg-w5200/at-stall-independent`.

These findings identify emulator scheduling defects. They do not establish
that every previously reported boot or menu freeze has the same cause, or
extend the scope of the separate Direct typing hack.
