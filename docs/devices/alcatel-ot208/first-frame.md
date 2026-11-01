# Authentic first-frame acceptance

The original external 4 MiB image renders the **ALCATEL mobile phones** startup
logo and its website as a 128x128 frame. The emulator captures the firmware's
RAM pixels at its original LCD transfer; it does not redraw the logo in host code.
This establishes the startup frame, not Home, task-message exchange or an
interactive key transition.

The corrected normal feature-bit policy8000 produces this same frame before
its later enabled mode2 cipher boundary. The former flag0 policy is disproved
for full boot and is retained only as historical/negative evidence.

## Reproduction

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\ot208.bin --headless --stop-at first-frame --output C:\captures\ot208-first-frame
```

The run returns **0** at PC `081A3010`, the instruction after the completed
halfword transfer store at `081A300E`. `diagnostic.json` records one completed
LCD transfer and its descriptor/hash; trace contains native startup assertions
and panel commands. A unique output `frames/<run>/` contains the first/last PNG,
RGB565 bytes and per-frame metadata. The generated PNG was visually inspected.

Firmware SHA-256:
`899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0`.

Frame/source RGB565 SHA-256:
`00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885`.

## Native transfer evidence

| Register / source | Guest-produced value |
| --- | --- |
| `90000050` selected layers / flags | `80000010`: layer0 selected |
| `90000054` ROI position | `00800080` |
| `90000060` ROI dimensions | `00800080`: 128x128 |
| `90000070` layer control | `0` |
| `90000074` layer position | `00800080` |
| `90000078` native buffer | `00059CE0` |
| `9000007C` layer dimensions | `00800080` |
| Native framebuffer | 32768 original RAM bytes, little-endian RGB565 |

Native panel packets end in column/row windows 0..127 (`2A/2B`) and pixel
command `2C`. Capture validates the window dimensions, relative ROI/source
positions, full source extent and complete initial display coverage. Later
partial transfers preserve already-produced pixels. No uninitialized host
framebuffer is substituted for missing firmware drawing.

The logical coordinate bias128 and immediate idle after the completed copy
are explicit emulator policies. Only one selected layer with zero control is
accepted; unknown transforms, alpha and multilayer composition trap. Physical
controller identity/orientation and oscillator calibration remain unproved.

## Validation and continuation

Real-image regressions assert the exact framebuffer hash, completed-store
boundary, empty MMIO transaction, PNG export and native RTC initialization.
Independent decoder/capture/window tests cover colors, stride, source bounds,
partial updates and host scancodes. The milestone slice passed131 relevant
tests with the external image; unset-input skips are not passes.

Continuing the same image proceeds through backlight/PWM setup, a native
24-bit timestamp read via a word register, and a later halfword watchdog
refresh. It then reaches the Security Engine. The strict runner stops rather
than invent transformed data. [Runtime discoveries](runtime-discoveries.md)
retain that blocker and all preceding disproved hypotheses.
