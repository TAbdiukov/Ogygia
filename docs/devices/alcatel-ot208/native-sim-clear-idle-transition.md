# Native released Clear returns TEST SIM editor to Idle

The existing single Clear press and release now complete through unchanged
firmware. After the second Wood start's actual wait and approved finite reply,
the native RSK callbacks drain the released key and remove the last character.
The native screen changes from2AFA to2AF9 and eventually renders Searching,
Radio and Dir. with its native clock animation. No further contact is needed
for this transition. This is local TEST SIM UI evidence, not a physical keyboard,
radio registration, completed112 call or audio-fidelity claim.

The exact starting state is
`native-sim-sos-second-ff54-20261104-181500/after_start_reply.ppst`, SHA256
`c23a56e71fcad2fef16a18f3426c550170f86d5c5c43219cff0d089ab3f6fa2e`.
The second start's request53059, actual Sleep1778→1780 and its two spent inputs
are retained. The single Clear DOWN was contact24/edge5; its one UP was edge6.
The matrix is already released here, with ring3/4 and two previous Star events.

## Actual release and rendering

The native event table records code11/kind0 at CPU208259090, handler080B24B9,
then code11/kind1 at CPU208385081, handler080B24E5. Raw code identifies these as
softkey wrappers: they set/clear the native button flags, redraw it and invoke
its stored function. Before Clear the RSK down function is080BDE69; its raw
body calls08065AAC(4) and08065A30. The family `wgui_softkeys.c` down/up wrappers
corroborate this structure. The saved event dictionaries retain their actual
decimal handler addresses; an early commentary-only hex transcription of2AB9
was wrong and is not used by the proof or tests.

By CPU208390216, the ring is4/4, the native dial buffer735C is empty and both
screen IDs at712C6 are2AF9. The right-softkey data has returned to the native
Dir. string and dummy callbacks. The pixels at that time still belong to the
old Star editor: the native raster loop at0818F686..0818F6BA is drawing the next
image into RAM. The intermediate RAM canvas hash differs from the last panel
frame, so no host redraw or guest clear is justified or performed.

The normal continuation finishes as
`native-sim-sos-clear-idle54-20261104-182200/bounded_normal.ppst`, SHA256
`c96ac22745da5959352610cadcd537688a3c7aff03ed7c327c6903bb0bdf155e`,
CPU210764074/device387928224. Its native frame73 shows Searching/Radio/Dir.,
with no Star. Native source59CE0,32768 bytes, has RAW SHA256
`01c009a3b7e02ffaad772415e3a40564301ae3232d177cc27ca259041a82ff46`;
RGB SHA256 is`e4040aa257662ce21ec4ac6621e27f197813c0147ab05ef172728fb0d2f74158`.
`last-frame.png` has SHA256
`c97600f6e2a9d5d3e85b81c76e2ae02648060ad6d1f261cd92c660963807613c`.
Both root and the SIM worker inspected these native pixels.

The final released matrix, edge6, ring4/4, four actual callbacks and empty
buffer are mutually consistent. All139 SIM commands/DMA starts remain retained.
The older initial1, first-stop7/42, first-start2, second-stop7/42 and second-start2
histories remain spent; the third-stop provider is still unissued. No direct
buffer write, callback dispatch, GUI rendering, input reply or IRQ was supplied
by the continuation harness.

## Source and checks

The immutable source is
`research/checked-second-keytone-initial-ff-20261104/source`, the checked V54
core plus the exact third programming, second-start and queued-zero/FF changes.
It excludes concurrent future shared-core/VoiceDAC work. The run's full
`source-manifest.json` SHA256 is
`d2476ecd3082180cf82120af4f4e4b03c4258392cb119256ee1c82da2fc192a8`;
driver SHA256 is`e8a611af11d0e18bd25f6861ec0bd0d3a1d44d98918627b0cdc23a0155b02ad9`.
Every recorded source-change list is empty. Relevant exact source hashes are:

| Source | SHA256 |
| --- | --- |
| Machine | `edd915508d15b191b368b27a7472a9b81936df65fece97e32e8f2b930e00d251` |
| State | `f383d15df9a57439144b47956c19e3d7d4ec9a728948b4feb926fc3f59e3e4bd` |
| Second start | `c04235666fe38c53c16accebacbea6111ab4d76fbe0b2c7b4e32d80822a411c2` |
| Queued zero | `cfeb0e25a837635c99d44b00c626228c6fa001a3144eed20aec87b7eaf22e89c` |
| Queued FF | `d4553707e13bf322dbdf147f1b5fe0dc9e27e7822aadb76a23c2fcb19ff0aa0c` |
| Analog authority | `68e7b4496c45d9f0f56d5c201c5be924d0f6b072044fda5ed883d72ff4de2bc9` |

Two configured regressions pass with zero skips in50.14s. One joins the actual
archive, RAM, PNG, native frame and released event/card evidence. The other
normally loads the postreply state, supplies no new input, executes the native
release/render transition to a coherent Idle frame and compares the complete
CPU/RAM/device/clock/ownership graph after save/load. Its correct frame identity
predicate stops after the initial native Idle frame instead of repeating the
whole two-million-admission exploratory bound.

Failed harness predicates remain separate. The182000 run accessed nonexistent
`LCDFrame.index`, recorded no accepted archive and is a nonpass. The182100 run
correctly saved a normal500k-admission state but still showed Star pixels; it is
not visual Clear acceptance. The182200 predicate expected a white empty editor
region, while native Idle has a black background, so it ran its two-million
bound before saving the visually confirmed Idle. These captures are preserved
unchanged; the regression uses actual frame metadata/hashes rather than that
incorrect background assumption.
