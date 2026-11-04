# NoSIM native speakerphone action

The [native outgoing screen](voice-analog-native13-repeated.md) is retained in
`native-nosim-sos-outgoing-clean-20261104-170500/actual_native_next_frame.ppst`.
Its first LCD commit precedes native installation of the outgoing softkey
callbacks. Ordinary execution installs LSK release08031129 and RSK
release0800E319; the probe waits for that software step before pressing a key.

One internal matrix contact18 down/up passes through the original key worker
and UI10 generic handlers08080B9D/08080BCD. The actual release calls08031128 at
CPU208625205. No callback is directly invoked. The released matrix grows
from26 to28 edges and native callbacks22 to24. This is headless native input
evidence, not physical keyboard or desktop acceptance.

## Confirmed UI and ordinary software state

The actual popup is frame63, native screen272F/272F, with a green check and
Dutch **Luidspreker is aan**. Its archive is
`native-nosim-sos-handsfree-20261104-170600/handsfree_native_frame.ppst`, SHA256
`058357c9f61a0b80fcb83608548c81e54df9503cd5e294437f042236188534f4`,
CPU209777518/device473912064. A normal restore compares all21640 graph nodes
exactly. RGB SHA256 is
`16b3dd07655ecbbe76848e3fc3b5baa9c9ed43503c3c16cbf60dc4a0ac481bdf`.
The source manifest is unchanged.

Read-only native instruction observers replay the legitimate saved callback
entry, recording each original store before and after execution:

| Native store | Actual ordinary RAM change |
| --- | --- |
| 080482DE, STRB | `[LE32(733C)+55F]`,703B7:0 to1 |
| 0800EC92, STRB | 9807A:0 to2 |
| 08048E8E, STRH | 96012:0 to1 |

Each adjacent before/after observation differs by one CPU/device admission.
Command80500208 stays13h, contacts and every earlier virtual stop/start budget
stay unchanged. The resulting normal archive compares21608 nodes exactly;
evidence is in `native-nosim-speaker-state-20261104-170900`.

**STRONG INFERENCE from matched raw and family C:** 08031128 is the family's
`LoudSpeakerFunction` (`CommonStubs.c:1568–1606`). The getter248E0 and setter
482D4 use the actual indirect703B7 byte. The function calls enableEC8C or
disableDCFC, then48E88 and notification1A4F0. This matches the family's
Get/SetHFreeHeld, Enable/DisbleHandsFree and SetLoudSpeaker sequence. Raw
execution and the native popup, rather than C symbol offsets alone, establish
the current action.

## Next output frontier

Before the popup naturally returns and before any cancellation key is sent,
the native MED helper reaches another two-block coefficient copy. The clean
pre-store archive is
`native-nosim-sos-speaker-profile2-pre-20261104-170800/pre-speaker-profile2-store.ppst`,
SHA256 `d4c6a5e11facc3abbf2b5fe822f394da902eee2986030cf27d5ad809cd4217bc`,
CPU209831040/device475951121. Normal restore compares21678 nodes exactly.
At081854FC, R0/R1 select6248E/626AA plus180 bytes, index2; the saved descriptor
begins2/2/2. The original index0 pair remains complete at90 stores. This
capture accepts no index2 output and supplies no new DSP input.

The cancellation-attempt driver stopped at that output before issuing RSK.
Its original report's planned-contact description is corrected explicitly by
`contact-scope-amendment.json`: actual edges remain28, no RSK event occurred.
The clean pre-store capture above is a separate read-only continuation.

These observations confirm the native speakerphone UI action and selected
software route2 with the initial disconnected-accessory state. Coefficient
completion, physical routing, audible speech, network connection, the connected
headset cases and cancellation back to Home remain open. No success or off
event is inferred from this popup.
