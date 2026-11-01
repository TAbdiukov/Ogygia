# OT-208 bring-up backlog

The supplied architecture-neutral handoff is external reference input. This
backlog was created after running its scanner and before selecting a CPU
backend. Firmware, C exports and generated raw inventories remain outside Git.

| Task | Status | Evidence / hypothesis | Acceptance and falsification |
| --- | --- | --- | --- |
| M0-T01 Input identity | Complete | CONFIRMED: original image 4,194,304 bytes, SHA-256 `899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0`; original C 16,737,982 bytes, SHA-256 `3a5a1c76ac56d51bc6795b94f8d228d9d6c5af82e583e8264c756aa1deb5fbea` | Scanner recomputes both hashes; changed input invalidates image-specific assertions. |
| M0-T02 Provenance / IDA | Partial | CONFIRMED: supplied original files and prepared handoff; C header says Hex-Rays 9.3.0.260421 / detected GNU C++. UNKNOWN: IDA processor settings and database load base. | Record unknowns explicitly; never infer settings from filenames. |
| M0-T03 Supplied scanner | Complete | CONFIRMED: original scanner ran and verified wrapper reproduced stable hashes. | External manifest and all nine CSV inventories reviewed. |
| M0-T04 Evidence inventories | In progress | Reviewed ledger/memory map committed; generated rows remain leads. | Preserve exact widths and confidence; expand MMIO/function records with each native arrival. |
| M0-T05 Image structure | Partial | CONFIRMED: raw executable reset, distant code and resources; 1024 entropy blocks reviewed. UNKNOWN: additional processor payloads and all embedded compression. | Do not generalize coherent main image execution to every embedded region. |
| M1-T01 ISA and byte order | Complete | CONFIRMED: little-endian ARM/Thumb, ARMv5+ BLX; exact historical core UNKNOWN. | Startup and distant routines agree; ARMv4T-only and BE reset hypotheses rejected. |
| M1-T02 Image mapping | Complete for first image | STRONG INFERENCE: low reset image/high runtime 08000000; explicit remap policy. | Native window copy and high continuation verified; physical wiring remains unknown. |
| M1-T03 Entry candidates | Complete | CONFIRMED runtime: entry0 branchesB4, establishes SVC, copies reset code and reaches high continuation. | Native instructions establish stacks and copy/clear RAM; no task/global prefill. |
| M1-T04 Backend gate | Complete | Existing configurable ARM926 passes six synthetic capability gates. | ARM/Thumb BLX, banked contexts, executable RAM, deterministic stepping and exact MMIO widths. |
| M2-T01 First executable slice | Complete | External image runs to genuine strict blockers with register/access/block diagnostics. | Actual image execution, not just synthetic tests. |
| M2-T02 Narrow bootstrap blockers | In progress | Native reset, NOR query, memory/clock setup and nine scatterload/clear assertions pass. | Continue exact board/IRQ blockers; retain disproved literal/clear derivations. |
| M2-T03 Explicit unlocked variant | Complete through its next cipher request | CONFIRMED: five hash-guarded scatter sections; its own native logo and801 bounded volatile program halfwords. | Separate image evidence; cannot substitute its input/outputs for original decryption. See unlocked-variant.md. |
| M2-T04 Periodic GPT and level IRQ | Model complete; native expiration unaccepted | CONFIRMED documentation/raw countdown and read-clear/bitmap EOI contract; instruction timing and restart are policy. | Independent deadline/controller tests pass; neither strict boot reaches a periodic expiration before its cipher stop. |
| M3-T01 Tasking | Native creation/dispatch confirmed; message milestone open | CONFIRMED:24 native task creations in a clean strict run; controlled unlocked continuation reaches native scheduler and validated L1 dispatch. | Continue to keypad worker and two firmware tasks exchanging a message; no host task/scheduler installation. |
| M5-T01 Authentic frame | Complete for startup logo | CONFIRMED: native 128x128 RGB565 ALCATEL logo, source59CE0, original LCD transfer081A300E; exact buffer hash and integrated PNG capture. | Real image, producing trace, native descriptors and visual inspection pass; this does not establish Home or general composition. |
| M6-T01 Physical key on unlocked firmware | Active bring-up | Label/keymap and native IRQ path established; the explicit unlocked variant requests mode14 after801 program operations. | Resolve its provisioning boundary under an explicit supported policy; physical key down/up must reach a native callback and change frame. Host tests alone do not pass. |

The locked/original image is intentionally scoped to its native startup logo.
Further locked-image cipher work is shelved at the user's request; the recorded
strict mode2 evidence remains available. Active continuation, tasking and key
milestones apply to the external unlocked package.

First acceptance target is an authentic frame, then a physical key event and
visible UI transition. A diagnostic stop is progress evidence, not either target.
