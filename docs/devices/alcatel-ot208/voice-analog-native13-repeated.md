# Native13 reads and the NoSIM outgoing screen

The [first confined read](voice-analog-native13-runtime.md) is retained
unchanged. The next clean pre-read is archive23e737b8 at
CPU207334520/device471469066. Its current command remains13h and the actual
consumed queue is25/25 after another native13h reassert. The same nonzero
branch and known-AM2 clobber apply for all2048 unknown upper11 patterns.

`OpaqueVoiceAnalogNonzeroRead` now admits a fresh same-request read only after
the previous confinement closes. It preserves every original receipt field,
entry register tuple, frame, parent digest and last-PC value. Proposed current
read data exists only in the already pending `_step`; archive creation rejects
that pending sequence even though the first read is completed. The final
native gate appends a completed `repeated_reads` row containing the actual
known registers, full frame, source hashes, queue bytes and admission clock.
There is no numbered-second token, new hardware input credit, publication,
IRQ, physical full-word readback or missing shutdown/low2 record.

Current queue cursors and slots are observed ordinary native RAM. Exact final
ring contents are checked against the retained baseline using at most four
slot replacements; this does not claim observation of every intervening
enqueue/store. Hot admission checks the latest closed receipt and current
owned sources. Explicit archive validation checks the complete retained list.
Older V58 first-only records remain unchanged and load normally.

The third clean pre-read is
`native-nosim-sos-analog13-third-read-20261104-170300/pre-third-native13-read.ppst`,
SHA256 `91060ae7f8740e8d9a65a2df7c6537b4e63f4ac0ac57ed450264f0dc8e9fbe4b`.
Only scratch words at SP+10/+14 differ, now000BB5E4/40003575. Their meaning is
not inferred. A bounded private CPU memory-read trace confirms the nonzero
path skips those words: it reads80500208, the four saved words at SP+18 through
SP+24, then ordinary AM45BAC. Fresh repeats retain the full actual frame while
checking all used saved registers/returns; the original first-read item check
stays exact. Changed skipped scratch converges; changed used words reject.

The final leaf suite passes72 checks with zero skips, including37 original
checks and35 reuse cases. Four installed checks pass with zero skips in36.18s:
actual third-read/gate, normal complete-state restore, and creator rejection
of changed first, earlier-repeat or latest-repeat proof. A separate capture
regression passes with zero skips; four installed cases were deselected for
that capture-only command. No skipped fixture is counted as a pass.

## Clean native outgoing screen

With no new contacts, unchanged firmware progresses through seven completed
repeat records to native frame59 at CPU208390114/device472524660. Screen IDs
are2722/2722 and the native UTF16 buffer still contains112. The inspected PNG
shows Dutch **Alarmnummer**, the call animation and **Handsf. / Annul.**
softkeys.10747 RGB565 pixels differ from the confirmation frame. Raw pixel
SHA256 is `7e08ba524c7e4bec0410e72ac35f64fe0c1884a5a795b3e721607e38b65ead2b`;
RGB SHA256 is `bb6aee79fc505bbcd2d449f115039910dd80f126b1fc6bc8c123f398f503872c`.

The clean run is `native-nosim-sos-outgoing-clean-20261104-170500`, with
source_changes empty and error null. Its actual outgoing archive is
`actual_native_next_frame.ppst`, SHA256
`22293f711c60ec390e4110c917af9d6685a52f76caf0d3f3bd9cc5d7e522edb1`.
Normal restore compares all21564 graph nodes exactly. The released matrix's
26 edges and22 native key callbacks are the original retained history; the
last callback remains UI10/kind1/08080BCD. No duplicate Yes input was added.

The earlier170400 run saved the same native screen/archive but its capture
script failed while merging an already present RGB hash into its final report.
That failed harness artifact is preserved; the clean repeat above fixes only
the report construction and also verifies the outgoing archive's full graph.

This confirms the native NoSIM outgoing-call UI. It does not establish a
network connection, speech, speakerphone routing, headset audio or cancellation
back to Home. Those remain subsequent executable milestones.
