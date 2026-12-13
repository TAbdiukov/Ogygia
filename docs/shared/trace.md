# Ogygia trace metadata

`phoneemu.trace.Trace` records event rows, a64-row recent history, sequence
numbers and per-event rate-limit counts. Category filtering affects the JSON
file; it does not suppress recent history or counters. Diagnostic-only tracing
never substitutes a device response or advances the guest clock.

First UI key milestones appear on the console during initial device bring-up
while input is being validated. For established devices, successful first-key
milestones such as the LG W5200's `frame_after_key` and the OT-715's
`MILESTONE_FIRST_KEYPAD_IRQ` are recorded in the diagnostic trace and run
summary. An explicit stop at one of these milestones reports
`milestone_reached` on the console and records the exact milestone in the
run summary.

Rate-limit keys use category, event, target, address and task. Existing hashable
scalar values keep their exact keys. Structured JSON-compatible metadata uses
a separate immutable key containing its container type and canonical JSON.
The original event fields remain unchanged. Nested lists/maps/tuples can
therefore be logged and counted without becoming dictionary keys themselves.
The detached key cannot change when its source container later changes.

The OT-208 post-shutdown cold reboot exposed this issue at the original native
queue send, copied PC40003E30/CPU28778668. Its queue observer reports task
`{tcb:154612,name:L4,entry:135497653}`. The former tuple key contained that
dictionary and raised a host `TypeError` before any firmware diagnostic. The
failed traced capture remains external at
`runs/post-shutdown-persisted-reboot-20261104-064900`; the following no-trace
investigation is a separate diagnostic run, not traced-launch acceptance.

Four focused checks cover that exact native event/rate limit, unchanged scalar
keys, canonical detached nested metadata, distinct container kinds and filtered
event history. Further real traced boot evidence belongs in the device's
runtime findings. JSON-incompatible payloads remain unsupported; this change
does not discard fields or invent a new serialization for arbitrary objects.
