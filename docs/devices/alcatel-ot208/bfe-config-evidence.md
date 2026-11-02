# Passive baseband front-end configuration

`BFEConfiguration` retains selected halfword configuration fields. It supplies
no RF samples, DSP execution, calibration result or ready event. Unknown widths,
reserved fields, calibration starts and unowned registers stay diagnostic.

## Native counterpart and register widths

CONFIRMED raw: original `sub_EBE94` corresponds to unlocked `080EC17C`;
original `sub_EC118` corresponds to `080EC400`. The offset change is local and
must not be generalized to the image. Original reference C lines254638–254729
supports these routines; native halfword instructions are the width authority.

Unlocked `080EC180/188` first reads `80410010/14`, then `080EC18E/192/196`
reads `80500300`, `80410018/1C`. Its first write sequence at
`080EC22C/232/238/23E/242` retains the native read/modify/write results. It next
reads `80410060/64/68`, `80500400/404/408`, then writes the six fields at
`080EC370/374/378/37C/380/384`. `080EC38A` writes0 to `80410000`.
These are configuration operations; the function does not start BBTX calibration.

## Documented fields and limits

The manufacturer [MT6223 Rev2.10 register tables](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=232)
were checked visually on pages232–235,241–242 and299–301. The following masks
describe this component's passive retained fields. Reserved bits read as zero
and reject nonzero writes; that reserved-bit policy is explicit.

| Address | Register | Retained mask | Documented field reset |
| --- | --- | --- | --- |
| `80410000` | BFE_CON | `0001`; only0 accepted | `0000` |
| `80410010` | RX_CFG | `03F7` | `0000` |
| `80410014` | RX_CON | `0FFF` | `0000` |
| `80410018` | RX_PM_CON | `FFFF` | `8D0B` |
| `8041001C` | RX_FIR_CSID_CON | `F0FF` | `0023` |
| `80410060` | TX_CFG | `00F1` | `0000` |
| `80410064` | TX_CON | `0701` | `0000` |
| `80410068` | TX_OFF | `BF3F` | `0000` |
| `80500300` | BBRX_AC_CON | `1F7F`; named RSV7 kept0 | `0000` |
| `80500400` | BBTX_AC_CON0 | `3FFF` | `0000` |
| `80500404` | BBTX_AC_CON1 | writable `1FFF` only | low13=`0`; high3 UNKNOWN |
| `80500408` | BBTX_AC_CON2 | `1FEF` | `0000` |
| `80410020..5C`, stride4 | RX_RAM1 coefficient fields | `03FF` | `0000` |
| `80410070..AC`, stride4 | RX_RAM0 coefficient fields | `03FF` | `0000` |

BBTX control0 bit15 is read-only CALRCDONE, reset0. Bit14 starts calibration
and remains unsupported. Control1 bits15:13 are read-only CALRCOUT with an
unspecified reset. Writes cannot establish either read-only output; their echo
bits are discarded. Control1's ordinary full-register read therefore remains
diagnostic, including after a write. No calibration-complete bit is synthesized.
The control1 diagram resets CALRCCNT to0 while the same page's prose calls22 a
default and calibration programming value. The model follows the diagram's0
as an explicit reset choice; this is not an unambiguous physical measurement.
Calibration starts remain diagnostic under either interpretation.

## Guarded nonessential CALRCOUT representative

The separately approved opaque policy applies only to external unlocked
ui-first execution. Its full composed image hash and immutable/live native
function bytes are checked. The exact function span `080EC17C..080EC3AA` has
SHA-256 `b8b84b78837ad5ed7c1dcab82763ddcb5a59b1882dda0d2fd7adda9fc88bccd7`.
Only the halfword read at `080EC25A` may use this policy; other callers remain
strict.

CONFIRMED isolated raw proof:30 arbitrary retained-register configurations,
each with all eight possible CALRCOUT high-three-bit values, produce identical
native PC sequences, final registers/CPSR, writable outputs and observable RAM.
The only differences are the ignored read-only echo at `080EC380` and its freed
stack lane. The proof includes the native revision branches. The external-only
regression is `tests/test_ot208_calrcout_noninterference.py`.

The policy chooses representative0 for those nonessential read-only bits and
returns the actual retained writable low13 bits. Physical CALRCOUT remains
UNKNOWN in diagnostics. This is an explicit representative for a proved ignored
writeback, not a measured analog result or a generic read-by-PC workaround.
The native instructions and their writable outputs remain unchanged.

## Writable-control metadata for the later native backup

**CONFIRMED runtime/raw:** the later unlocked state-machine function
`080EB304` reads `80500404` at `080EB3C0`, then stores the halfword at
`45A08` via `080EB3C2`. Original referenceC `sub_EB04C` atlines253750ff
confirms this configuration backup and subsequent restore. The unknown
CALRCOUT high-three-bit lane therefore persists in ordinary RAM; the earlier
freed-stack/ignored-writeback proof does not authorize this new read.

`calrcout_control_value()` exposes only the already retained writable low13
bits as metadata for a separate bounded policy. It validates the stored value,
does not invoke a register read, does not increment read/opaque counters and
never establishes high-three-bit readback. Snapshot metadata states writable
mask`1FFF` and unknown mask`E000`. Ordinary `80500404` reads still require
the existing earlier call guard or stop diagnostically. The following native
`80500408` read can use the existing exacthalfword configuration interface;
its documented passive fields are already separately modeled.

Any separate initial-backup policy must preserve unknown bits in the RAM
shadow and reject future consumers until separately evidenced. These metadata
accessors alone provide no new opaque read, restore permission, calibration
result, readiness or DSP measurement. Tests verify all eight possible ignored
RO write lanes leave the same known control metadata, invalid backing is not
silently masked, counters remain unchanged, and full404 reads remain strict.

## Identity boundary and validation

`080EC38E` reads halfword `80500004`. Its value and physical analog revision
are UNKNOWN; this component leaves it unowned. Native comparisons with `8C01`
and `8D00` only select a workaround involving `80500500`; they do not establish
the phone's identity. A separately selected virtual board revision is distinct
from this component's passive fields and from recovered hardware evidence.

The initial control slice passed28 component checks with external unlocked firmware configured.
They cover reset/mask retention, exact widths, unsupported starts/reserved bits,
read-only write echoes and strict generic output reads. Independent fixtures
check the opaque policy's profile/image/PC/code guards. An isolated raw native
call performs the actual RMW sequence and reaches the unknown revision read at
`080EC38E`, with no calibration start. This is not a full-boot or RF milestone.
The separately checked opaque proof covers240 raw function executions.

The actual unlocked continuation reaches the same revision boundary after
62,564,848 admitted instructions. Only the native startup frame is accepted;
this configuration slice does not establish a GUI key event or radio operation.

## Native coefficient-table writes

CONFIRMED runtime: after an explicitly selected virtual analog revision, native
`080EC40E` writes halfword `FFFF` to `80410020`. Raw `080EC400` reads a signed
halfword count from external ROM `0826DDB8`, copies that many halfwords to
word-spaced `80410020` fields, then repeats from `0826DDD0` to `80410070`.
Both supplied counts are11; each documented bank has16 entries. No coefficient
read, filtering result or RX sample is required by this initialization loop.

The [manufacturer's section5.2.5.1](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=230)
specifies ten-bit coefficients, agreeing with register diagrams showing bits9:0.
Detailed register prose gives a conflicting nine-bit signed range. That
contradiction is preserved: the external native table includes `012A` (298),
which a signed nine-bit interpretation would change to a negative value.
The ten-bit field interpretation is STRONG INFERENCE, not a claim of measured
silicon behavior or a tested FIR response.

The component accepts exact halfword field encodings `0000..03FF` and valid
ten-bit signed extensions `FE00..FFFF`. It retains field bits9:0, rejects other
reserved encodings, and records each complete architectural write payload
separately. Thus `FFFF` remains `FFFF` in bus metadata while field readback is
`03FF`; `012A` remains298. Coefficients are loaded from the external image at
runtime and are not embedded in the emulator.

Extension validation:71 component checks plus30 independent opaque-proof cases
pass,101 total. The latter execute240 raw function runs. The component checks
include an isolated real-image execution of both `080EC400` loops, comparing all
22 actual addresses, widths and payloads to the externally read tables. This
accepts passive configuration only; active RX/TX windows, samples and DSP/RF
outputs remain unsupported.
