# Calibration-setup CALRCOUT stack echo

**CONFIRMED runtime:** after the initial guarded backup, the unlocked native
helper reads`80500404` again at`080EBB2E`. It is the helper
`080EBA8C..080EBC5C`, called from`080EB3FA` in the initial calibration state.
The saved return at`SP+38` is`080EB3FF`; caller returns at`SP+80/+A8` are
`400018D1/400017B3`. Its whole helper SHA256 is
`c5ff30df522977cbfc66fa06617615de46dcb3cf2e0fb313a0d62959885e5a4f`.
Original C `sub_EB7D4`, lines254185–254240, supports the sequence; native
instructions and captured fields are authoritative.

The physical CALRCOUT bits15:13 remain **UNKNOWN**. The initial backup's
unknown RAM lanes at`45A09` remain protected separately. This new read is a
distinct unknown input, not evidence that successive physical values agree.

**CONFIRMED raw dataflow:**

| Read/store | Unknown-lane lifetime |
| --- | --- |
| `080EBB2E` H16 read to R2 | `080EBB30` saves it at`SP+8`; `080EBB32` replaces R2 with known`80500408` |
| `080EBB9A` DWORD read`SP+8` to R1 | Shift right/left3 and clear`78`; `080EBBA4` writes it back, preserving`E000` |
| `080EBBA6/BBA8` | Known load`SP+4` replaces R1; MOV R2=1 replaces remaining NZ flags; final gate`080EBBAA` |
| `080EBBE4` H16 read`SP+8` to R1 | `080EBBE6` writes it only to`80500404`; `080EBBE8` replaces R1 with the known adjacent halfword |

The later device write is an RO echo. The existing BFE owner retains only
the known low13 and discards the read-only high3; it supplies no calibration
result. During an independent execution of the remaining unchanged helper,
all eight high3 possibilities produced identical111 instruction PCs and19
writes under the captured known inputs, except the saved stack bits`E000`
and their ignored RO echo. Final registers/flags were identical on return
at`080EB3FE`. This proves noninterference for that captured operation and
does not enable a DSP command or measurement.

**EMULATOR POLICY:** disabled-by-default `OpaqueBFECalibrationSetup` admits
only the exact initial helper read. It validates the external image, live
helper and initial caller, copied native dispatcher, ordinary SRAM frames,
state0, native arguments and copied ADC fields against known passive BFE
metadata. It keeps three short register-taint windows, ending at
`080EBB36`, `080EBBAA` and`080EBBEA`. IRQ/PC divergence or unexpected stores
inside a window stop diagnostically. IRQs between the windows remain normal
native execution. The echo requires both Board validation and the global
store observer; the normal BFE owner still performs the low13 write.

After admission, the dynamic unknown extent is`SP+8..SP+A`, with only
byte`SP+9` bits`E0` unknown. The initial and masked stores preserve that
uncertainty in either callback order. Architectural reads have exactly two
scoped exceptions: DWORD`SP+8` at`080EBB9A`, and H16`SP+8` at`080EBBE4`.
Each arms the next short register window. All other overlapping guest reads,
all functional-model reads and all instruction fetches stop. Stack-pointer
restoration does not erase old memory; the unknown byte stays protected
after return until a known CPU overwrite covers it.

No new command owner is implemented here. The next native writes are command7
to`5000008A` at`080EBC20` and0 to`58000038` at`080EBC28`, from the external
state0 table at`08236D54/56`. Next-state consumers at`080EB408/EB410/EB414`
read`500000B0/B6/B8`. Previously retained MCU patch-staging bytes at those
addresses are **not calibration-result provenance**; a separate request
owner must invalidate that interpretation before any future result read.
No response, acknowledgement, sample or algorithm result is admitted here.

API: constructor uses `memory_read`, `registers`, `known_calrc_control`,
`known_bfe_value` and optional`enabled`. `unknown_range` is`None` before
admission, then the dynamic half-open stack extent. Install persistent read,
write and fetch hooks after admission. The common guest-read hook must detect
when `check_guest_read` changes `sequence_pending` from false to true and arm
the common control gate. Functional reads call `check_functional_read` and
receive no CPU exception. `write_override` validates the RO echo and returns
false so the normal BFE owner processes it. Use `observe_persistent_write`
separately from the pending global `observe_guest_write`.

Validation:165 BFE/setup/backup checks passed with the external image
configured, including the unchanged helper through all three windows,
stopping before`080EBC20`, and independent strict/provenance/overlap/hook-order
tests. Physical calibration, DSP request completion and GUI progress are not
claimed. Changes remain uncommitted under the user's milestone freeze.
