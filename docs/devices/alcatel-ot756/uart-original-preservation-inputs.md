# Original-preserving diagnostic board inputs

An acquisition of the complete original image must account for native writes
performed during startup. The ordinary launch profile supplies reset-cause
bit 0 and a synthetic equipment identity. Original firmware can record that
reset and correct identity mismatches before its diagnostic task opens UART.
Read-only NOR correctly rejects these writes; it does not make them disappear.

The following external profile overrides select existing virtual board inputs:

```json
{
  "reset_cause": 0,
  "virtual_property_word": 2564,
  "virtual_property_pair": 270472716,
  "virtual_nor_property": "0900170810131b0f"
}
```

Apply them to a separately recorded cold diagnostic profile. They do not change
normal launch defaults or provide diagnostic activation by themselves. The word
and pair already equal the ordinary configured values; the reset cause and
eight-byte identity differ. These values are consistent virtual inputs, not a
recovered physical handset identity. Native acquisition and original-image
equality require separate runtime evidence.

## Reset bookkeeping

Original `B48738` reads halfword `06000818`. Bit 0 makes it return 1 and stores
the sampled reset cause at `5586`. Original `B477EC` tests that bit and calls
`B5CA36(20)`, which prepares a startup-history entry. Later `B5CA6A` writes
the ten-byte history field `111F` and increments its cursor `1121`.

`B48830` also saves the return from `B48738` and passes it to `B5C918`.
Only argument 1 increments and writes the four-byte field `1106`. Explicit
reset cause 0 naturally omits those two conditions on a fresh zeroed machine.
The startup source latch is a separate input: changing only the cable, power
contact or alarm source does not change this reset-cause test.

The existing public NOR trace from cold run `007` records the first nineteen
program operations in two volume sectors. Offline decoding of the original
eight-byte volume headers maps their destinations to those existing objects:

| Original object | Configuration field | Original header, raw offset | Original payload, raw offset |
| --- | --- | --- | --- |
| `2B` | `111F` | `620180` | `630DB8` |
| `2D` | `1121` | `2A02B0` | `2A9898` |
| `12` | `1106` | `2A0160` | `2B1BF8` |

These addresses identify bookkeeping inside existing records. They do not
establish a schema reset or missing-default repair. In particular, `B3651E`
obtains resource fields `1700`, `1701` and `1703` through the original resource
open/getter bridges `AEEED0/AEEEE0`. Their copied implementations follow the
image directory at `03800034` and compute indexed field pointers; this path
contains no factory-slot/NV override. The original fields are `FFFF`, `FFFF`
and `0000`, respectively: the version comparison is equal and the explicit
`1703` header-update condition is false.

## Identity correction

The original active policy slot contains seven two-byte correction syndromes
at decimal payload offsets `1505..1518` (`0x5E1..0x5EE`). Original `CD9D80`
encodes each input halfword using nibble XORs and four parity bits. The explicit inputs above reproduce
all seven syndromes:

| Input halfword | Stored/derived syndrome | Source |
| --- | --- | --- |
| `0A04` | `A4 01` | Property word |
| `160C` | `7C 08` | Property pair, low half |
| `101F` | `1E 0A` | Property pair, high half |
| `0900` | `90 00` | First big-endian identity pair |
| `1708` | `68 0D` | Second identity pair |
| `1013` | `12 0A` | Third identity pair |
| `1B0F` | `AF 0C` | Fourth identity pair |

An offline transcription of the original `CD9DF4` corrector reports zero for
each pair. The ordinary synthetic identity `9a09570600000071` instead reports
a mismatch for all four identity pairs. Original `CDA4C8` combines those
results, marks decimal policy offset `1519` (`0x5EF`) with mask `04`, and queues
a `5F3`-byte update through `B36750` when called without a shared policy buffer. The analogous
property-word/pair callers are `CDA1C8` and `CDA738`.

Syndromes do not uniquely recover the original sixteen-bit inputs. Selecting
consistent replies allows the original corrector to decide that no repair is
needed; it neither modifies stored syndromes nor substitutes a successful
write. This analysis uses the external image and existing public bus-event
metadata. It reads no live guest RAM or ROM and executes no injected guest
function.

## Bounded cold-run evidence, 29 October 2026

Cold run `010` uses the original external image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`,
read-only NOR, alarm latch 8, diagnostic cable UART 0, ADC sample 500 and no
full-battery overlay. Its clock is the recorded 2000-instruction/four-tick
configuration. The input record SHA-256 is
`725a4473b5643a903b40be822d9b429baf3ded2dfb519d791d049769d5da6770`.

At opportunity 8857, after 9,764,641 observed instruction entries and 35,428
ticks, public UART 0 state is armed. NOR has zero program/erase events, zero
completed operations and zero committed sectors. Its 56 unlock attempts
return protection status `82`; no array mutation is reported. This establishes
that the selected cold route reaches an open UART without the earlier startup
or identity-repair writes. It does not establish a diagnostic handshake,
memory-read transaction, completed acquisition or original-image equality.

The stable ignored `run-010-armed-checkpoint.json` has SHA-256
`cd06e258aff4c41b11716fdfc97ca932bfb47aef0182c3dd1a2e4dcb5406da00`.
The offline analysis report has SHA-256
`3deef6d06171d608a357d2f46367520b49457297cae30b7e0baac9d777fe0078`.
Both are under `artifacts/shared/ot756-alternative-uart-research-20261029/`.
The seven syndrome/corrector checks and `git diff --check` pass; they are
separate from the bounded native checkpoint and any later UART validation.
