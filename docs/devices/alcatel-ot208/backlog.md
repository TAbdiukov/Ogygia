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
| M1-T02 Image mapping | Complete for both supported inputs | STRONG INFERENCE: low reset image/high runtime08000000; explicit remap policy and separate unlocked scatter layout. | Native window copy and image-specific RAM copy/clear assertions pass; physical wiring and RAM capacities remain unknown. |
| M1-T03 Entry candidates | Complete | CONFIRMED runtime: entry0 branchesB4, establishes SVC, copies reset code and reaches high continuation. | Native instructions establish stacks and copy/clear RAM; no task/global prefill. |
| M1-T04 Backend gate | Complete | Existing configurable ARM926 passes six synthetic capability gates. | ARM/Thumb BLX, banked contexts, executable RAM, deterministic stepping and exact MMIO widths. |
| M2-T01 First executable slice | Complete | External image runs to genuine strict blockers with register/access/block diagnostics. | Actual image execution, not just synthetic tests. |
| M2-T02 Narrow bootstrap blockers | In progress | Native reset, NOR query, memory/clock setup and nine scatterload/clear assertions pass. | Continue exact board/IRQ blockers; retain disproved literal/clear derivations. |
| M2-T03 Explicit unlocked variant | Intake and native startup accepted; continuation active | CONFIRMED: five hash-guarded external scatter sections; native logo and clean native L1 dispatch under explicit compatibility policies. | Separate image evidence; cannot substitute its input/outputs for original decryption. See unlocked-variant.md and unlocked-progress.md. |
| M2-T04 Periodic GPT and level IRQ | Model complete; native expiration unaccepted | CONFIRMED documentation/raw countdown and read-clear/bitmap EOI contract; instruction timing and restart are policy. | Independent deadline/controller tests pass; neither strict boot reaches a periodic expiration before its cipher stop. |
| M2-T05 Provisioning and protected records | Explicit compatibility slice implemented | CONFIRMED: exact external clear SECRO is supplied only under provided-clear; virtual NVRAM accepts native-created records with guarded path/seed/checksum provenance. | Strict unlocked still diagnoses essential SE output. These policies are not the hardware cipher; imported ciphertext and native persistent readback remain unsupported. See nvram-evidence.md. |
| M2-T06 NOR mutation and SecSi identity | Bounded volatile slice accepted | CONFIRMED: native halfword programming and one sector erase inside nine evidenced filesystem sectors; ten-byte SecSi transport and virtual test identity pass native validation. | Keep external image immutable; chip erase and persistence remain unsupported. Factory identity/layout are UNKNOWN. See flash-evidence.md. |
| M2-T07 Passive timing and DSP/analog setup | Supported configuration only | CONFIRMED native accesses plus manufacturer maps: TDMA counter wait; exact power-gate aliases; word/halfword PATCH1 and passive AFE configuration. | Physical timing is policy; active TDMA events, DSP execution/completion, sleep requests and audio activity remain open. See tdma-evidence.md and device evidence guides. |
| M3-T01 Tasking | Native creation/dispatch, keypad worker and message exchange confirmed | CONFIRMED nominal-clock cold run:24 native task creations,25 validated dispatches, one keypad worker entry and one L4-to-MMI transfer. DRVHISR is excluded from normal task acceptance. | Continue to native Home/GUI input; no host task/scheduler installation. |
| M3-T02 Queue evidence | Native positive contract accepted for one transfer | Both native statuses0, queue2815C, four words, matching FIFO hash and distinct valid L4/MMI TASK contexts; no evidence gaps. | This callback notification precedes power-on and is not a UI key event. See queue-evidence.md. |
| M5-T01 Authentic frame | Complete for startup logo | CONFIRMED: native 128x128 RGB565 ALCATEL logo, source59CE0, original LCD transfer081A300E; exact buffer hash and integrated PNG capture. | Real image, producing trace, native descriptors and visual inspection pass; this does not establish Home or general composition. |
| M6-T01 Physical key on unlocked firmware | Active bring-up | Factory labels/keymap and IRQ mapping are evidenced; the native keypad worker is entered in cold continuation. Native UI key callbacks remainzero. | Physical host key down/up must reach a native callback and change the rendered frame. Host transport tests or worker entry alone do not pass. |

The locked/original image is intentionally scoped to its native startup logo.
Further locked-image cipher work is shelved at the user's request; the recorded
strict mode2 evidence remains available. Active continuation, tasking and key
milestones apply to the external unlocked package.

Accepted clean checkpoint `runs/power-gates-clean-20261102` records62,563,562
admitted instructions,124,812 native program halfwords, one sector erase,
24 task creations and two validated L1 dispatches. The only rendered frame is
the startup logo; no native GUI key event or visible key transition is accepted.
Detailed scope and validation are in [unlocked continuation](unlocked-progress.md).

The later cold checkpoint `runs/live-unlocked-cal-setup-20261102` reaches
62,988,845 admissions,24 creations,13 validated dispatches and one native
keypad-worker entry. Only the logo is rendered; native MMI queue exchanges
and UI key callbacks remainzero. Bounded continuation captures a calibration
request and currently investigates receive timing before its unknown DSP
measurements. Further work remains uncommitted at the user's request.

The authentic startup frame milestone is complete. The active acceptance target
is a physical key event and visible UI transition. Further diagnostic stops are
progress evidence and do not pass that target.
