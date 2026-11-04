# Native post-cancel VAPDN route producer

The next read after the [voice-DAC zero](voice-dac-zero-native-acceptance.md)
is H16 `8050010C` at `081AD6AA`. The retained ordinary latch establishes
low6=`24h`; upper10=`FFC0h` remain unknown. The MT6223C primary register
table, printed page308, describes MIXED+010Ch as voice analog power controls.
This proof supplies no analog state, power completion, calibration or sound.

Original unlocked code reads ordinary microphone/device flags and the
eight-byte table at `08236F68`. The actual device argument1 selects `25h`.
Every possible unknown upper10 value differs from that target. The native
comparison's Z outcome is therefore invariant; later instructions replace
the varying flags. No opaque value is spilled before the real POP replaces
R5 with saved `80500100` at return `08183FEC`.

An isolated original-code check covers all1024 upper patterns. Every pattern
has the same path, six stores, final registers and flags. This is a
counterfactual confinement test, separate from the actual installed replay.
The selected owner retains the full real frame, native task/code, original
24/13/zero identities and compact zero-parent hashes. It observes both the
Board and global-memory callbacks independently and preserves exact widths.
While the sequence is pending, unrelated reads or writes remain diagnostic.

The real installed sequence performs these six stores:

| Address | Width | Value | Native PC |
|---|---:|---:|---|
| `8050010C` | 2 | `24h` | `081AD706` |
| `SP+14h` | 4 | `8050010C` | `081AD708` |
| `SP+18h` | 2 | `25h` | `081AD70C` |
| `45B94` | 4 | `8050010C` | `081AD794` |
| `45B98` | 4 | `25h` | `081AD796` |
| `45B7C` | 4 | `27` | `081AD79C` |

The full DWORD copied from the local item retains its actual upper half;
the H16 store does not manufacture zero padding. The cursor advances from
26/26 to27/26, preserving the other ring slots. These are actual observed
producer writes, rather than reconstructed intermediate queue history.

The clean seed is `native-nosim-cancel-pre-vapdn62-20261104-172400/`
`pre-cancel-vapdn24.ppst`, SHA256
`e7f10b71041f6125418150180074074eaa20d4c6f4e233aad4f6af949d374a6f`.
Actual replay reaches `08183FEC` in67 CPU/device admissions, at
CPU215750682/device610831506. The resulting archive is
`native-nosim-cancel-vapdn-producer63-20261104-173000/`
`actual-vapdn-producer-gate.ppst`, SHA256
`c4f6b5ec59b98d42fc045dc40a14d1836c2fa802743502109cbe3fa2a64fe6dd`.
Its24795-node graph restores exactly. Source hashes do not change; prior
24/13/zero records, released contacts and native callbacks remain exact.

The retained analog-source hash is independently joined to the zero owner's
actual captured source and publication. Its compact callback view adds one
derived hash, rather than duplicating captured histories or rebasing them on
later metadata. The original producer receipt/source keys remain unchanged;
the earlier actual archive still loads. Typed queue/task checks reject Boolean
or floating-point aliases for saved integer fields.

The final31 original-code/source cases,9 migration/binding cases and9
installed native/full-state cases pass without skips (49 cases,104.40s).
The first prototype rejected a software header byte with an
incorrect expected1; the actual byte is0. That failed source/log remains
external, and the corrected producer has its own immutable source/capture.
The first completed-state validator also lacked the independent retained
analog-hash join; review caught it before this slice was accepted.
The pending `25h` command's hardware consumer is a separate frontier. This
producer does not grant it readback or output authority and does not yet
establish completed Home return, a physical route or connected speech.
