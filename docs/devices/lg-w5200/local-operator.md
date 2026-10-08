# Local operator-name encoding

The configurable local network uses the same provider name as the synthetic SIM.
The name is limited to 1–16 printable ASCII characters without `%`. This limit
covers the original EF-SPN capacity and prevents the native display formatter
from interpreting the configured name as a template directive. The built-in
local test provider is used by default. This naming helper does not set
registration status or grant any network service.

Original task 64 handler `sub_13FFAC` consumes status event `0x2F01` and copies
payload bytes 12–103 to `0x0813918C`. Its 92-byte operator block has this layout:

| Block offset | Status payload offset | Size | Meaning |
| --- | --- | --- | --- |
| 0 | 12 | 1 | Encoding selector; zero selects ASCII conversion |
| 1 | 13 | 48 | NUL-terminated long operator name |
| 49 | 61 | 11 | NUL-terminated short operator name |
| 60 | 72 | 4 | Country string; empty for the local operator |
| 64 | 76 | 28 | NUL-terminated display template |

`sub_140298` retrieves this block; `sub_140F9C` converts its names for the GUI.
The original idle renderer `sub_132E50` calls `sub_12FD50`, which uses the short
name. Its ten-character capacity cannot contain the twelve-character
Kaleidoscope name. The helper therefore places the full configured name in the
literal display template and its first ten characters in the short field. The
long field retains the full name for the original AT formatter `sub_AA8B4`.
Runtime inspection of `artifacts/devices/lg-w5200/local-phone-realtime/idle.png` confirms a
further original idle limit: `sub_132E50` passes eleven characters and one line
to `sub_12FD50` and then `sub_12F928`. The last routine terminates the label after
eleven characters, so Kaleidoscope appears as Kaleidoscop on this original idle
screen. This is a character-count limit, not host window or pixel clipping. The
SIM and AT long name remain complete; the helper does not change the original
GUI limit.
`sub_12FAB8` recognizes `%p` and `%c`; other percent pairs, including `%%`, are
consumed without rendering. Rejecting percent characters avoids silent name
changes. The helper writes neither ROM strings nor display pixels.

Read-only inspection of the user's existing diagnostic snapshot confirmed that
EF-SPN already supplied Kaleidoscope at `0x08132158`. Its consumer is
`sub_132178`, exposed by getter `sub_132170`. MTS occurs in the external ROM's
PLMN 250/01 table, but was absent from the examined saved NVRAM and diagnostic RAM
apart from the unrelated native task name SSMTS. A correctly populated network
status name is therefore independent of changing the SIM's EF-SPN.

These layout and formatter details are decompiler evidence; end-to-end local
registration and LCD validation are recorded separately with the
[local network policy](local-network.md). Change the name with
`--operator-name Test` or `--set sim.operator_name=Test`; the original
idle display still applies its eleven-character limit.
