# OT-208 bring-up backlog

The supplied architecture-neutral handoff is external reference input. This
backlog was created after running its scanner and before selecting a CPU
backend. Firmware, C exports and generated raw inventories remain outside Git.

| Task | Status | Evidence / hypothesis | Acceptance and falsification |
| --- | --- | --- | --- |
| M0-T01 Input identity | Complete | CONFIRMED: original image 4,194,304 bytes, SHA-256 `899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0`; original C 16,737,982 bytes, SHA-256 `3a5a1c76ac56d51bc6795b94f8d228d9d6c5af82e583e8264c756aa1deb5fbea` | Scanner recomputes both hashes; changed input invalidates image-specific assertions. |
| M0-T02 Provenance / IDA | Partial | CONFIRMED: supplied original files and prepared handoff; C header says Hex-Rays 9.3.0.260421 / detected GNU C++. UNKNOWN: IDA processor settings and database load base. | Record unknowns explicitly; never infer settings from filenames. |
| M0-T03 Supplied scanner | Complete | CONFIRMED: `ot208_recon_scan.py --firmware IMAGE --c ORIGINAL_C --out OUTPUT` ran successfully on original inputs. | Reproducible external manifest and all eleven inventories. |
| M0-T04 Evidence inventories | In progress | Generated rows are leads; promote corroborated entries into the ledger and memory/MMIO/function maps. | Review every inventory, preserve exact access widths and confidence. |
| M0-T05 Image structure | Open | UNKNOWN: raw/container, compression, additional processors. | Inspect entropy, header, strings and independent code regions; disprove whole-image decoding if pointers/branches fail. |
| M1-T01 ISA and byte order | Open | UNKNOWN until multiple independent byte streams decode coherently. | Compare candidate decoders/endianness, branches, literals and state transitions. Reject a candidate that cannot explain startup and distant routines. |
| M1-T02 Image mapping | Open | UNKNOWN: reset alias versus runtime address. | Validate multiple absolute literals, branch destinations and tables. Preserve competing hypotheses. |
| M1-T03 Entry candidates | Open | UNKNOWN: file offset zero is not automatically reset. | Execute coherent basic blocks with minimal initial state; let firmware initialize registers/RAM. |
| M1-T04 Backend gate | Open | Depends on M1-T01..03, not handset name. | Test evidenced ISA/state transitions, banked state, deterministic stepping, exact MMIO widths and executable RAM before committing to a backend. |
| M2-T01 First executable slice | Open | Depends on evidence gate. | External image loads, firmware establishes bootstrap state, first genuine unsupported access produces registers/history/snapshot. |
| M2-T02 Narrow bootstrap blockers | Open | Each blocker requires raw instruction and C searches. | Implement one supported transition, add regression, rerun image and retain disproved hypotheses. |
| M3-T01 Tasking | Open | UNKNOWN: native RTOS versus absent services. | Two firmware tasks exchange a message; no blanket external success. |
| M5-T01 Authentic frame | Open | UNKNOWN: LCD interface, geometry, pixel format. | Capture firmware-produced frame and producing trace; synthetic decoder tests alone do not pass. |
| M6-T01 Physical key | Open | UNKNOWN: event path and codes. | Physical key down/up reaches firmware and changes native frame. |

First acceptance target is an authentic frame, then a physical key event and
visible UI transition. A diagnostic stop is progress evidence, not either target.
