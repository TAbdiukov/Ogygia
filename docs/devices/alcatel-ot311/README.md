# Alcatel OT-311

## Status and scope

The external KJ155000 repair dump and its original 7z archive load by SHA-256
or by the ARM vector table at file offset 0. Native reset, MMIO initialization,
scatter copies, low-RAM remap and the first Thumb configuration reads execute
from that image. Early boot then calls library entries in the missing
`0x03DA0000`–`0x03DFFFFF` window. Default `high_window_hle` continues those
calls with guarded HLE, a virtual factory directory and descriptor-window NOR
commands. Native UI then clears and flushes the first 96×65 frame through the
`ot311` palette. Frame IRQs, the timer walker and the service startup flag
now run. Headless save states restore that idle phone. The no-SIM screen
and a host key transition remain open.
[Runtime milestones](runtime-milestones.md) · [Firmware identity](firmware-identification.md) · [Truncated image](truncated-image-evidence.md) · [Bring-up policy](bring-up-policy.md) · [High-window HLE](high-window-hle.md)

The shared `"ot311"` LCD palette is implemented. Firmware bounds and the
native flush establish a 96×65 panel packed as nine 96-byte vertical pages
at `0x03000320`. Pixel bytes leave through serial FIFO `0x06009808`.

## Run and configuration

Supply the raw dump or the original 7z. Identity is independent of filename.

```powershell
.\.venv\Scripts\python.exe run.py C:\firmware\ot311_v103_KJ155000_repair.7z --machine alcatel-ot311 --headless --max-quanta 400 --output C:\captures\ot311-boot
.\.venv\Scripts\python.exe run.py C:\intake\ot311\firmware\311_v103_KJ155000_repair.bin --machine alcatel-ot311 --headless
.\.venv\Scripts\python.exe run.py C:\firmware\ot311_v103_KJ155000_repair.7z --machine alcatel-ot311 --headless --max-quanta 2000 --save-state C:\intake\ot311\checkpoints\idle-2000.ppst
.\.venv\Scripts\python.exe run.py C:\firmware\ot311_v103_KJ155000_repair.7z --machine alcatel-ot311 --headless --load-state C:\intake\ot311\checkpoints\idle-2000.ppst --max-quanta 200
```

`--machine alcatel-ot311` or `--profile alcatel-ot311` selects the device.
Automatic detection matches the vector table. Profile fields live in
`profiles/alcatel-ot311.json` and may be overridden with `--config` or `--set`.
Unknown profile keys are rejected.

A normal launch publishes the firmware clear frame and then idles while the
UI and service tasks wait for the next message. The launch does not invent
the absent `0x03DA0000`–`0x03DFFFFF` bytes. `--set high_window_hle=false`
restores the missing-image diagnostic.

## Controls and host features

The shared window palette for this model is `ot311`. The first native flush
is a cleared panel. Keypad drive `0x06000824` and sense `0x06000820` answer
the firmware scan with no key pressed. Headless runs write `trace.jsonl` and
`summary.json` under the selected `--output` directory. `--save-state` writes
a complete archive after the run stops. `--load-state` restores CPU, RAM,
HLE task contexts, devices and the descriptor NOR window, then continues.
The original firmware is still required. This model has no shared window
slots yet.

## Validation and limitations

Validated on the repair dump SHA-256
`3289063dcb3a5ff87413c07dec833d5e7164d1b3d145befb3c8f9213e0d49579` and archive
SHA-256 `5254dbd159a0ab0dd061a33e29857abf3900698b892c52edd7990d0d6ba22320`:

- raw and 7z intake produce the same runtime image
- reset vectors, 43 early MMIO halfword writes, four scatter copies, low remap
- Thumb reads of `0x06000818`, `0x0600080C` and `0x060080D4`
- guarded high-window HLE, callback tasks, native panel flush and the first
  `ot311` frame
- frame IRQ delivery, the native timer flag, the ADC ready poll and the
  service flag-16 receive
- idle keypad sense `0x7F` and retained drive writes
- save and restore of a post-bootstrap phone and of the 2000-quantum idle
  checkpoint, including HLE task contexts and pending queues

Unknown MMIO reads and unknown high-window calls trap. Reset-cause,
cold-memory flags, the `0x060080D4` sample, virtual factory payloads and
high-window HLE returns are labelled inputs. Do not treat OT-715 register
meanings as OT-311 facts. See [runtime milestones](runtime-milestones.md).

## Evidence index

- [Runtime milestones](runtime-milestones.md)
- [High-window HLE](high-window-hle.md)
- [High-window HLE services](high-window-hle-services.md)
- [Firmware identification](firmware-identification.md)
- [Truncated image](truncated-image-evidence.md)
- [Bring-up policy](bring-up-policy.md)
- [Shared save states](../../shared/save-states.md)
- [Backlog](backlog.md)
- [Runtime discoveries](runtime-discoveries.md)
- Current blockers are listed on the [runtime milestones](runtime-milestones.md#current-known-blockers)
  and [backlog](backlog.md) pages
- [Evidence ledger](evidence-ledger.csv)
- [Memory map](memory-map.csv)
