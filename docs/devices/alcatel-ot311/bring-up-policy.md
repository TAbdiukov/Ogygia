# OT-311 bring-up policy

Keep execution native. Do not pre-load scatter destinations, stacks or
framebuffer contents. Firmware copies and clears run from the supplied image.

## Virtual inputs

Cold boot currently supplies three labelled board reads so the observed
configuration function can finish:

| Address | Width | Value | Confidence |
| --- | ---: | ---: | --- |
| `0x06000818` | 2 | `reset_cause=1` | TENTATIVE |
| `0x0600080C` | 2 | `cold_memory_flags=0` | TENTATIVE |
| `0x060080D4` | 2 | `board_status=0` | TENTATIVE |

The configuration function at `0x03C1CD7A` reads all three halfwords, then
tests reset-cause bit 0. With bit 0 set it stores the samples to RAM and
returns. Physical meanings remain UNKNOWN. OT-715 uses similar addresses;
that analogy stays TENTATIVE until OT-311 evidence replaces it.

Observed startup polls have labelled handlers, including the inhibit gate,
free counter, serial FIFO, keypad sense/drive, IRQ pending halves, frame
timer registers and ADC `0xEA`/`0xA8`. All other unread MMIO traps. Writes
retain the exact byte image of the architectural store. There is no
range-wide read-zero fallback. See [runtime discoveries](runtime-discoveries.md).

## Missing high image

Do not invent bytes above the supplied dump. Default `high_window_hle`
continues only high-window calls whose caller ABI is established from this
dump. Caller access is default-allow; an unfamiliar caller is not a denial.
Unknown high-window calls trap. `--set high_window_hle=false` stops at
the first fetch into that window. See [truncated image](truncated-image-evidence.md),
[high-window HLE](high-window-hle.md),
[HLE services](high-window-hle-services.md) and
[runtime milestones](runtime-milestones.md).

## Modes

`strict` is the default. `ui-first` is reserved for later explicit, finite
policies. The current boot publishes the firmware clear frame through the
native serial flush.
