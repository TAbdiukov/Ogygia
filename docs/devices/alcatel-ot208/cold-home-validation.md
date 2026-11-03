# Persisted cold Home and SIM fence validation

## Checked group, 2026-11-04

This group joins the native persisted Home/RF continuation, post-shutdown
registered-IDLE caller proof, structured host tracing and the separate V46
pending-card IRQ fence. The primary image is the external ALNL1 package,
composed SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
No firmware, reference C, storage or runtime capture is included in Git.

The independent source tree is
`f62a26f8fa7c2bfd8420b79534504fa112c5c15f`, based on20c02f5. It deliberately
excludes later SIM publication, cold-key audio and new post-shutdown timing
work. All external check reports retain source hashes and no source changes.

| Gate | Result and scope |
| --- | --- |
| RF credit/output/input interval |147 passed, zero skipped:27 packet,31 resume and89 existing cases |
| Updated prior credit-chain expectations |3 passed, zero skipped;33 deselected |
| Native persisted cold Home |6 passed, zero skipped; exact checkpoint/pixels, pending jobs, full graph,256 native steps and shared dummy-SDL projection |
| Post-shutdown IDLE deferred |36 new plus24 historical DRVHISR cases passed, zero skipped |
| V46 pending-card IRQ fence |60 leaf plus12 installed Machine/archive cases passed, zero skipped |
| Structured Trace |4 focused cases passed, zero skipped;25 compiled OT715 LCD-observer cases also passed |
| Frozen integration |59 passed,25 skipped in307.50seconds; the external harness initially omitted the optional compiled LCD library |
| Corrected compiled-observer harness |All25 previously skipped cases passed in2.00seconds after copying the hash-verified existing library; Python source unchanged |

The frozen59 include the six Home cases,36 IDLE cases,12 installed V46 cases,
four Trace cases and one genuine V45 power-off/full-graph/repeated-run case.
Counts overlap the component groups and must not be added as independent
coverage. The initial25 skips are preserved as skips, followed by the separate
successful rerun. The compiled DLL remains external to Git; its SHA-256 is
`e42c15bb78e064e9792fa693999473345ddc03ecf680f9f84cf6bc06a37eeabc`.

The separately checked original-tail routing adds only the four-line dispatch
condition and its33-case regression file to this frozen tree. That overlay
executes all original164's final reads without spending a replacement word.
Its evidence and the next strict boundary are in
[the post-shutdown reboot record](post-shutdown-persisted-reboot.md).

## Acceptance boundaries

[Cold Home](persistent-cold-boot-evidence.md#confirmed-native-cold-home) is a
real firmware screen with its exact native setup and no host-created pixels.
Its background RF job remains pending. Its first key reaches a different
allocated audio player; the older Home/key/IMEI acceptance does not establish
this new cold-key route. The separate exact post-shutdown container has not
yet completed a full reboot to Home or a changed-setting durability cycle.

[V46](pending-sim-dma-irq-fence.md) executes the native discarded read after a
real CTIRQ1 wake while the TEST SIM response remains pending. A later
published response is a different source phase and stays diagnostic in this
group. No SIM-present Home, physical card/RF accuracy, DSP completion,
physical keyboard sequence or additional audio completion is claimed.
