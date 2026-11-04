# Compact retained audio source views

The new VAPDN observer joins the original route, analog zero and queued output
through their actual retained receipts and hashes. The original owners remain
fully serialized and independently validated. The new observer retains compact
parent identities and its own native context/stores, avoiding another nested
copy of the older source histories.

The final twelve-key zero-parent view includes an independently derived
post-zero analog hash. That hash comes from the zero actor's already retained
pre-output source and actual CPU-zero receipt; it does not reconstruct a missing
request or read an expired native frame. It closes a provenance gap found in
review while still allowing later native metadata to append.

A read-only benchmark loads the genuine pre-VAPDN state
`e7f10b71041f6125418150180074074eaa20d4c6f4e233aad4f6af949d374a6f`
on immutable `checked-vapdn-route63-v3-20261104/source`. Five alternating
trials of200 calls compare the complete new getter against an equivalent
getter that first copies the whole zero snapshot. Both perform the same
historical validation/hash and return exactly equal data.

| Measurement | Full snapshot then projection | Compact getter |
| --- | --- | --- |
| Median time per complete getter | 5.015ms | 3.617ms |
| Zero-parent JSON payload | 30,062bytes | 539bytes |

The measured getter latency falls27.9% (1.39× throughput). All24,782 canonical
model nodes, CPU state, memory and clocks remain identical; no guest step or
input occurs. The external report is
`research/vapdn-complete-parent-performance-v3-20261104/proof.json`.
This measures this provenance getter, not overall emulator or save/load speed.

An earlier10.07× result measured only the original eleven-key extraction
before the additional historical integrity check. It remains an intermediate
measurement and must not describe the final complete getter. The first timing
draft also included a redundant verification call and is marked superseded.
