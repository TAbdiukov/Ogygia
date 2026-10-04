# OT-715 startup sound allocation follows native heap state

An inserted local SIM performs additional original allocations before the
startup sound. The same native100-byte startup sequence consequently reaches
the DSP transmitter with different control, ring and buffer addresses.
Previously, the startup stream guard required one captured allocation tuple;
that incorrectly stopped legitimate original execution after SIM startup.

The inserted-card run reached the first data packet at tick6480 and native
PC00006022 with these original allocations:

| Object | Earlier absent-card run | Inserted-card run |
| --- | --- | --- |
| Control, linked from03098718 | 0300A994 | 0300A8B8 |
| Ring, linked from control+12 | 0300A9A8 | 0300A8CC |
| Buffer, linked from ring+8 | 030134D0 | 030132B4 |

**CONFIRMED runtime evidence:** both runs use capacity504 and the same first
fourteen-byte payload. In the inserted-card capture, the native ring reports
remaining86, read14 and write100. The original source staging has exhausted
the same100-byte`.SEQ` from03AFB8A0; its source bytes, size and cursor remain
unchanged. The firmware image SHA256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.

The guard now follows the original allocation links, verifies aligned control
and ring pointers, bounds every extent inside OT initialized RAM, and rejects
overlapping control/ring/buffer extents. The control extent16 follows the
original allocation request; the ring descriptor is12 bytes and buffer504.
The first data publication must also prove the exact original exhausted
source. Only after all normal original-code, transmitted-source, payload,
cursor, clock and action checks pass does it retain the allocation tuple.

Later publications must use that same tuple. A retained transaction token
allows mutable guest state to advance during the mailbox delay. The final
endpoint EOF check follows the retained allocation and still requires the
original source, all112 transmitted bytes, native padding and empty ring.
It creates no allocation, changes no pointer, and grants no new DSP command
or completion. The old address constants remain only as historical fixture
defaults; runtime no longer uses them as allocation requirements.

Focused validation passed **111 tests with no skips**, including15 new
allocation checks. They cover both observed and another bounded tuple,
read-only authorization, retained publication state, changed pointers after
the first packet, RAM boundaries, alignment, overlap, corrupted original
source, and terminal completion using the changed allocation. Existing
source, ring, cursor, transport-token and EOF checks remain covered.

Retained-guest continuation at6480 confirmed all eight original DATA frames,
112 bytes, terminal B7, native acknowledgement and stop with the new tuple.
At6770, release reaches a separate timing guard: its native action stamp is
034D while the current frame has advanced to034E. All captured release flags
otherwise match. This is a later scheduling boundary, not an allocation or
payload failure; it needs its own causal validation.

The subsequent [release scheduling correction](ot715-dsp-stream-stop.md)
passes that original queued publication. Retained-guest execution reaches 7770
without a trap, completing release and startup cleanup. Both diagnostic
processes are now closed; complete inserted-card initialization is validated
separately from a new reset.

This fix is confined to the OT startup stream guard and endpoint. The source
staging contract remains deliberately tied to the observed original startup
producer; unrelated sound streams are not authorized by this change.
