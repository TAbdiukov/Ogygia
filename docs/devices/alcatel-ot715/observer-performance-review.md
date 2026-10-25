# OT-715 observer performance review, 2026-10-26

This review separates useful observer optimizations from the unfinished live
VOX throughput investigation. None of these changes alters guest instructions,
board clocks, interrupt deadlines, audio formats, decoding or final PCM.
Continuous realtime Yeah, Cow and Cuckoo playback remains a separate acceptance
criterion; passing observer tests or an isolated benchmark does not establish it.

## Filtered LCD trace accounting

The existing compiled LCD observer previously called Python's production
`Trace.__call__` for each accepted byte, even when neither `lcd` nor `lcd_bytes`
was selected for file output. The optional companion now performs that exact
filtered accounting in C for the canonical tracer. It retains event sequence,
recent-event insertion order, counts and suppression thresholds, including the
first 100 byte events and each 10,000th event. Controller histories, GRAM and
pixels retain their existing publication boundaries.

Detailed LCD tracing, custom tracers, replaced methods and injected state retain
the original three-argument observer path. The new four-argument export is
optional; the ABI2 entry point and source/output provenance checks remain intact.
Python integers retain unbounded arithmetic rather than narrowing to C counters.

An alternating original/filtered/filtered/original replay of 100,000 payload
bytes produced identical complete-state hashes in all four runs. Process times
were 1.203/1.578 seconds for the original accounting and 0.563/0.594 seconds for
the filtered accounting. This isolates observer cost; it is not a phone playback
measurement or a calibrated speedup under arbitrary host workload.

The new 23 filtered-trace cases cover thresholds, ordering, counters, file output,
method/subclass/injected-state fallbacks, old companions and the absence of
Python trace calls on the canonical filtered path. They pass with the matching
compiled companion. Evidence, generated libraries and recordings remain ignored
under `artifacts/devices/alcatel-ot715/review-20261026/`.
