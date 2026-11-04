# Native Star editor with the local TEST SIM

The unlocked firmware now renders `*` in its native editor after the already
released internal Star contact. This is a headless local TEST SIM transition,
not physical keyboard acceptance, real subscriber credentials, network
registration or physical audio/DSP execution.

The accepted external run is
`native-sim-star-glyph-20261104-155000`. Its normal complete archive,
`native_editor_body_pixels_changed.ppst`, has SHA-256
`e05c3720097fa547e762a46f4d8e0d42972b4e1b8ef71e800b9ca0d26e8e7c5c`.
The checkpoint is at CPU208107642/device340088224, frame56. Native screen IDs
are `2AFA/2AFA`; the UTF16 buffer at `735C` begins `2a000000`.

The exported native PNG was visually inspected: it shows a black Star, red
cursor and Save/Clear softkeys. There are64 black interior pixels within
`[110,88,121,99]`. The full RGB565 canvas exactly equals ordinary RAM
`59CE0..61CDF`; decoding it produces the exported128×128 RGB image.

| Artifact | SHA-256 |
| --- | --- |
| RGB565 canvas | `7c7043adfad82e886450f2d4b57fc3931bf01c1cc9fef5f82e2d633725f7d900` |
| Decoded RGB | `33c0332d7f083c3d33edc1d788a90bc6db680e4e549fddd37f144222f3432055` |
| Native PNG | `664820cbd29ec3b4a44470f51741a1d6601aafb17ec03995269d031b5bf8dab0` |

Two original callbacks are recorded literally: code18/kind0 to `08027E7D` at
CPU206912924, then code18/kind0 to `08065C6D` at CPU207707508. The key's earlier
matrix history is retained, including contact7 press/release. This continuation
adds no contact. The matrix is released, cached banks are allFF and the contact
IRQ is clear. The accepted glyph's driver ring at `42E38/39` is read2/write2:
the buffered release is already consumed. The earlier read1/write2 statement
was a stale transcription from the partial154500 capture; the original
captures remain unchanged.

The path retained all139 native SIM/DMA payload/STOP/ACK histories and all2740
pending DSP requests. Previously selected finite inputs remain spent as
initial audio ACK1, first WT stop7 notifications/42 reads and first Wood tone2
inputs. The native Sleep2 call/return is at kernel1703→1705 and the sole start
reply binds request51337. Second stop/start providers remain unused. Receive
continuation remains8208 words for the existing job. No new status, card data,
IRQ, audio reply, policy selection, guest-memory patch or reconstructed token
was introduced by the final glyph continuation.

The immutable execution tree is external
`research/sim-ctirq-enable-continuation-20261104/source`: the previously checked
SIM cause tree, the six checked native MED padding consumers, and the corrected
TDMA enable-bit proof. Its source manifest and each run's before/after check
report no changes. HLE caller access remains default-allow with no denials.
The captured profile in `diagnostic.json.settings` is the reproduction profile;
later active-profile defaults do not reinterpret this state.

The preceding `native-sim-ctirq-enable-20261104-154500` capture is preserved with
its original prematurely named `native_sim_star_visible` result. Frame52 was a
partial blank editor with Save/Back and a red cursor: the buffer already held
`*`, but it had zero black interior pixels. Its separate
`disposition-amendment.json` explicitly rejects rendered-Star acceptance. The
later155000 run normally loads that archive and waits for actual native glyph
pixels. No original proof or image was replaced. An initial export helper also
failed before loading the machine because the immutable tree omitted a scripts
directory; the corrected helper uses local pixel inspection and makes no claim
for that failed attempt.

Normal loading verified all CPU registers, both RAM regions and native pixels
against the capture. A normal save/reload compared every CPU, graph, binary
blob and alias exactly:109250 graph nodes, fingerprint
`6a872f80e31c4f34c1260ab350ee21806b9a9bbe29f92d57e4474fffb4b170d7`.
This comparison executes no guest instruction or new contact. The focused
regression uses `OT208_NATIVE_SIM_STAR_RUN` plus the external unlocked firmware
and keeps the partial-frame rejection separate from the rendered glyph.
All six focused capture/pixel/budget/normal-state checks passed with zero skips
in46.22s against the exact immutable execution source. Compilation and whitespace
checks passed; the independent enable-bit group passed120 checks with zero skips.

The separate `native-sim-star-release-drain-20261104-160000` witness normally
loads the accepted glyph on that same immutable source and executes100000 more
native admissions without contacts, policy changes or errors. The ring stays2/2,
the Star editor/frame56 and both native callbacks remain intact, and all139 SIM
transfers are retained. Its normal `after-release-window.ppst` archive has SHA256
`1f7f694eb9e36a01518ef9b26b894561fe92c27773665a467543cb3c17045f40`, at
CPU208207642/device346828783. This bounded release/stability witness does not
exercise another key route or establish physical keyboard behavior.

Final immutable common source `d4673247`: 114 passed in 235.46s (0:03:55).
The gate includes padding/semantic negatives, actual FIR16/MED4 and
full-state restoration, actual DTIRQ-disabled native recovery, rendered
SIM pixels/full-state checks, default-allow HLE contracts and the
earlier no-SIM cold first-tone wait/reply/native-handler continuation.
All Python source hashes remain unchanged.
