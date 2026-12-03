# Native SIM editor11

The native SIM editor renders `11`, with Save/Clear softkeys, after one
second-`1` DOWN and its actual UP. Both the native buffer and two rendered
glyphs are confirmed. All contacts are released and the native key ring is
drained. This capture verifies the headless internal-matrix transition for
the second digit. The following captures verify [native digit 2 and `112`](native-sim-112-release.md) and [the outgoing SOS screen](native-sim-sos-outgoing.md).

The second contact used the documented digit1/contact11 mapping, DOWN edge9
and UP edge10. It was not pressed or released again while the native audio
path was unblocked. The captured producer led through WT4 seven notifications/
42 H16 inputs, native audio-off/mask3, real state2, analog4 nonzero/low2,
[program5's owned request](native-programming-epoch-owned-request.md),
[Tone4's first wait](keytone-epoch-owned-request.md) and its
[CPU zero/FF plus single start2](keytone-power-epoch-owned-request.md).
The original native callbacks then updated the buffer and drained that UP.

`runs/native-sim-second-one-visible-20261104-210000` starts from the genuine
single-reply archive6d7eeac0…cfae8 on exactly the same immutable production
source, `research/checked-keytone-power-epoch-initial-v2-20261104/source`.
The continuation adds no contact, policy, patch or hardware reply. Its source
manifest reports `source_changes=[]`. An earlier observed frame81 still had
only the first glyph, despite the buffer already containing11 and ring8/8;
that partial rendering is not counted as visible11 acceptance.

The accepted frame82 has168 dark body pixels, bounds93,80..118,102. The native
PNG was inspected and shows two black `1` glyphs, a red cursor and Save/Clear.
Its native framebuffer source59CE0 matches the exported raw canvas exactly.

| Evidence | Value |
| --- | --- |
| Complete checkpoint | `coherent-boundary.ppst` |
| Archive SHA256 | `97762dd6116ad0287e9a07f8dd8c7d055903aff277460272d14a1ea580de3907` |
| CPU / device | `212415053 /397290112` |
| PC | `08138C10` |
| Canvas SHA256 | `164baaa020c6c794f781d1ab4ccdf4e320b979ba306b741a30fdf8ff024c0d8a` |
| RGB SHA256 | `82e02897e0ab3ba1b07f984cd34787ead729a959edff70f0d6cee2f7d2a6fa52` |
| Native UTF16 at735C | `310031000000` |
| Native ring at42E38/39 | `08/08` |
| Matrix / edges / native callbacks | released /10 /9 |
| Latest native handlers | code1 DOWN08031C65; UP08031C71 |
| TEST SIM commands / DMA transfers | `139 /139` |

Earlier finite inputs and their complete request/wait/output histories remain
recorded. No digit2 or Send contact was introduced into this capture. The
focused acceptance regression checks native pixels/RAM/handlers/contact
history and complete normal save/load plus64-admission twin continuation;
it passed two configured cases, zero skips, in104.44s. Exact source hashes
and the log are recorded in the ready manifest.
