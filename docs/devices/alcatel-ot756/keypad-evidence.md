# OT-756 matrix, logical keys and native routing

These findings use the external raw 16 MiB image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All instruction/table observations below are **CONFIRMED — BINARY** unless
qualified. This investigation executed no guest instructions, fixtures or boot.
It establishes neither a live selected GUI client nor an M5 menu/input pass.
The separate native startup-contact route remains documented in
[startup inputs](startup-inputs.md).

Later execution evidence is in the [native keypad contract](native-keypad.md):
virtual source2 status, actual SELECT press/release routing and the remaining
screen-construction stop. That later evidence supersedes only the execution
limits above; the physical-label confidence distinctions below remain.

## Backing and address records

Container-relative offsets equal raw offsets. These bounded source spans use
the already verified upper-image backing from [reset evidence](reset-evidence.md).
C addresses are analysis labels, not an additional physical mapping. Code is
Thumb where decoded; spans may also contain literal/jump tables. Backing is the
hash-checked immutable image, mapped RX for the image lifetime. Tables are used
as read-only data within that ROM mapping.
All intervals are half-open.

| Role | Raw file span | C/decompiler span | Runtime span |
| --- | --- | --- | --- |
| Drive/mask/logical tables, data | `[0xB86F88,0xB86FAB)` | `[0x30B86F88,0x30B86FAB)` | `[0x03B86F88,0x03B86FAB)` |
| Contact scan/status/snapshot/transition code | `[0xB47D7C,0xB48334)` | `[0x30B47D7C,0x30B48334)` | `[0x03B47D7C,0x03B48334)` |
| Client router code | `[0xB4C0EC,0xB4C3C8)` | `[0x30B4C0EC,0x30B4C3C8)` | `[0x03B4C0EC,0x03B4C3C8)` |
| Client direction translation code | `[0xE3CBC6,0xE3CC54)` | `[0x30E3CBC6,0x30E3CC54)` | `[0x03E3CBC6,0x03E3CC54)` |
| Character/key conversion code | `[0xE3DA8C,0xE3DAFC)` | `[0x30E3DA8C,0x30E3DAFC)` | `[0x03E3DA8C,0x03E3DAFC)` |
| Conversion tables, data | `[0xE4F274,0xE4F2C0)` | `[0x30E4F274,0x30E4F2C0)` | `[0x03E4F274,0x03E4F2C0)` |
| ASCII key consumer fragment | `[0xE758D2,0xE7596A)` | `[0x30E758D2,0x30E7596A)` | `[0x03E758D2,0x03E7596A)` |

The matrix-table span SHA-256 is
`76427c73926c0e38def10243331c24d1e7097aa6e790f4d91b08511bfd346bdf`;
the conversion-table span SHA-256 is
`e0537b4a4b353bb8ea060c6d3f698d5f5da913d3f765e0c4d9e6a8cae38bf46f`.
The ignored read-only audit and bounded witnesses are under
`artifacts/devices/alcatel-ot756/hle-investigation/keypad-routes/`.
They are investigation aids, not packaged runtime dependencies.

## Exact matrix and numeric semantics

Five drive bytes at raw `0xB86F88` are `1E 1D 1B 17 0F`; five
repeated-scan masks at raw `0xB86F8D` are `0F 0F 0A 14 1A`.
The 25-byte table at raw `0xB86F92` uses index `5*sense + drive`:

| Sense / drive | 0 | 1 | 2 | 3 | 4 |
| --- | --- | --- | --- | --- | --- |
| 0 | `0D` | `04` | `0B` | `00` | `0A` |
| 1 | `08` | `13` | `09` | `18` | `07` |
| 2 | `0C` | `06` | `16` | `12` | `15` |
| 3 | `02` | `14` | `03` | `10` | `01` |
| 4 | `19` | `FF` | `17` | `05` | `0F` |

Table values are hexadecimal: 24 non-FF codes and one FF sentinel at `(4,1)`.
The drive-indexed masks admit **15** positions, popcounts `4+4+2+2+3`.
They exclude nine valid codes plus FF from repeated scanning; exclusion does
not establish an absent physical switch. Seven sense bits are sampled, but
lines 5/6 have no entries in this table and remain released under the current
virtual endpoint policy. Electrical ghosting/diodes remain **UNKNOWN**.

Original `0x03E3DA8C` converts ASCII `30..39` into logical `00..09`.
Independently, `0x03E758D2` accepts digits, star and hash; its jump targets load
logical `00..09`, `0A` and `0B`. These software semantics are confirmed.
The corresponding named physical contacts are **STRONG INFERENCE — BINARY**
when client translation is absent; handset legends and a causal native
scan-to-text/menu run remain unverified.

| Numeric action | Logical code | Sense | Drive |
| --- | --- | --- | --- |
| 0 | `0x00` | 0 | 3 |
| 1 | `0x01` | 3 | 4 |
| 2 | `0x02` | 3 | 0 |
| 3 | `0x03` | 3 | 2 |
| 4 | `0x04` | 0 | 1 |
| 5 | `0x05` | 4 | 3 |
| 6 | `0x06` | 2 | 1 |
| 7 | `0x07` | 1 | 4 |
| 8 | `0x08` | 1 | 0 |
| 9 | `0x09` | 1 | 2 |
| Star | `0x0A` | 0 | 4 |
| Hash | `0x0B` | 0 | 2 |

Startup selector `0x1508` still supplies **`0x17` (23 decimal)**, contact
`(sense=4,drive=2)`. Drive-2 mask `0A` excludes it from repeated scans.
Its physical Power label remains **UNKNOWN**; its validated startup polling
scope is unchanged.

## Original scan, messages and client filtering

`0x03B47DD2` scans drive 4 down to 0, using `STRH` to `0x06000824`
at `0x03B47DE0`, original wait `0x03B5E6A8(1)`, and `LDRH` sense
`0x06000820` at `0x03B47DE8`. A low bit selects a contact; the final
drive write is zero. Active-low contact selection is **STRONG INFERENCE**.
The native 20-byte contact message carries event `0x1680` and sense/drive
at payload `+16/+17`. `0x03B480AC` translates those indices and routes a
new logical-key event; the two layers have different payloads.

`0x03B47EE0` builds five masked sense bytes, compares them with RAM
`[0x03166B08,0x03166B0D)`, and publishes changed snapshots through
`0x03B47EA2`: native 24-byte allocation, event `0x1682`, five bytes at
`+16..+20`. **`0x1682` is a snapshot, not release or UI readiness.**
`0x03B48214` compares transitions, checks contact/client masks, routes lows
as `0x1680` and highs as `0x1684`, and limits the repeated path to one
active contact through native RAM `0x03166B18`.

While native scan-active byte `0x03166B14==1`, `0x03B47F5A` increments
pacing byte `0x03166B0F` to 10; the next call sets 11 and defers the next
snapshot scan. This is a counted cadence, not a measured debounce duration.
Delayed `0x1681` and repeat-candidate `0x1683` paths use native owned message
timers; physical timing and actual task-side dispatch remain unobserved here.

Router `0x03B4C0EC` requires an active selected client index below 3 and
its 228-byte record at `0x0316932C + 228*index`. Optional per-client key
translations, distinct event masks and recipient ownership control publication;
client key/flags are written at `+16/+17` with flags 8. The router does not
handle the matrix `0x1682` event. Native allocation, queues and callbacks must
remain guest-owned; a physical contact is not a direct GUI message.

## Navigation candidates and preserved contradiction

Original `0x03E3CBC6` constructs client remaps for logical codes
`0C/0D/13/14`. Argument 3 maps them to `13/14/0D/0C`; other nonzero
arguments map them to `14/13/0C/0D`; zero clears translation. GUI/text
consumer `0x03E3DB74` groups their converted `10..13` values. This supports
a four-direction family as **STRONG INFERENCE — BINARY**. Individual upright
Up/Down/Left/Right assignments are **TENTATIVE**, and live client selection
is **UNKNOWN**. It does not establish upright physical labels. The later
user-requested [host window](host-window.md) adds explicit tentative virtual
bindings without upgrading this evidence or asserting IRQ2.

The 25-pair conversion table at raw `[0xE4F274,0xE4F2A6)` contains
**duplicate input `0x18`**: first `18→0C`, later `18→0F`. Original
`0x03E3DAB2` uses first match, so the later entry is unreachable by that lookup.
Logical `0x19` also converts to `0x0C`. Preserve these bytes and first-match
behavior; do not silently deduplicate them or assign OK/Menu names from them.
OK/Menu and physical key labels remain **UNKNOWN**. MIDP key-name strings
alone do not establish handset contacts.

## Extra contact and Personal/Camera identity

The additional 2026-10-19 review is **STATIC — ORIGINAL BINARY** for the same
image identified above; no emulator, tests or native key interaction ran.
Logical `0x19`, contact `(sense=4,drive=0)`, normally shares logical `0x18`'s
UI code `0x0C` and native `6100/3C` subcodes `07/08`. It has a distinct branch:
`[0x03E3DAC8,0x03E3DAEA)` calls `DF4B2C`, tests returned byte `+0xC==0x0D`,
then calls `E00F28`. If `(result & 0x10802)==0`, it returns UI `0x17` instead,
whose subcodes are `15/16` (global events 37/38, decimal). The snapshot byte
belongs to row 2 of twelve native context rows. `E00F28` builds a bitmap with
**STRONG INFERENCE — BINARY** telephony semantics: native kind 1 with
secondary states `0/6`, `1/2`, or `3` contributes `2`, `0x800`, or `0x10000`.
States `4/5` contribute none, so this predicate does not prove every kind 1
record is absent. The exact physical identity of `0x19` remains **UNKNOWN**;
an alternate phone/end-family action is **STRONG INFERENCE — BINARY**.

Logical `0x0F` has configurable-shortcut evidence. In the reviewed native
view 27 callback table, its UI `0x14` subcodes `1D/1E` become global events
31/32 (decimal) and route through
`D9132C/D9133A → D90C8C/D90CA4 → E085DA(1/0)`. Native settings
`0x6032/0x6033` (literal `0x6003` plus `0x2F/0x30`) select the short/long
action before
`DEEB10(action,0x14,pressKind)`; fallback action 45 selects context 5/view 102.
This is a configurable action, not an unconditional camera launch. Ordinary
`0x18/0x19` instead route through `D912F8/D912F0 → D90652/D90632` to
context 5/views 133/130.

The [original Alcatel manual](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf),
printed pages 9–10 and 49, shows 23 front controls. Its Operator/Personal/Camera
names describe **one** operator-dependent, configurable button with a camera
icon, below the left softkey and above Send. It shows no separate extra button
between Send/End or below the numeric pad. Thus Personal is not evidence for
naming contact `0x19` a second physical shortcut.

The host arrangement uses `camera=0x0F`, `accept=0x18`, and
`alternate_phone=0x19`, labelled **Call / End (alt)** below the numeric keypad,
with an empty center cell between Accept and Deny at the user's request.
These are explicit tentative virtual bindings and placement; 24 non-FF firmware
contacts do not establish 24 fitted handset switches. Native conversion,
configured actions and client routing remain unchanged.

Ignored witnesses under `hle-investigation/keypad-routes/` retain the bounded
original bytes and hashes: `extra19-native-semantics-static-2026-10-19.json`
SHA-256 `556427c4f6fbcc6e4312fd08db1be153d8d42997bff70a42c210cf345a9fa25d`,
`ot756-special-key-shortcut-route-static-2026-10-19.json` SHA-256
`6be23c0cc2b908f6da169445d83dcc3b127482fab9426216632d5ca9dc7e549b`,
and the manual review
`ot756-original-manual-2026-10-19/manual-key-geometry-evidence-2026-10-19.json` SHA-256
`75e638aa48d8080bec8007e8e86625fa72942dd711a7b1e687517d5121c86b40`.

## Source 2 status and acknowledgement boundary

`0x03B47E68` installs Thumb handler pointer `0x03B47E1B` at low slot
`0x0003C310`, bracketed by mask helpers receiving 4 (source 2). The handler
reads **one halfword** from `0x06004014` at `0x03B47E1E`:

- Captured bit 15 set: return without scheduling scans or the final wait.
- Bit 15 clear and native byte `0x03166B17==0`: bit 1 defers first-contact
  scanner `0x03B47DD3`; bit 0 defers release publisher `0x03B47D7D`.
  Both use argument zero and can both be queued.
- Bit 15 clear: invoke the original wait before returning.

The release publisher requests a native 16-byte `0x1684` message without
contact coordinates. Deferred work uses original `0x03B76B1C`, which appends
callback/argument under the native gate and writes halfword 2 to `0x060028B8`.
No host handler call is justified.

Peripheral edge latching, bit-15 meaning, clear-on-read effects,
acknowledgement/rearm and source-level lifetime remain **UNKNOWN**. The reviewed
handler has no explicit status write; `0x03B4276C` performs software wake
bookkeeping, not a keypad acknowledgement. Neither W1C nor read-clear behavior
is established. The polling endpoint therefore asserts no source-2 IRQ; IRQ
enablement awaits a proved protocol. Host-window keys are implemented as
provisional polling contacts. The later [18 host-only checks](keypad-regression.md)
validate their host ownership/layout/numpad behavior, using synthetic table/LCD
data without native CPU execution. Causal menus, native press/release/repeat
acceptance and M5 remain unverified.
