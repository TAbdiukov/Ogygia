# Native CPU control confinement, V38

2026-11-04. These two independent owners supply no new virtual peripheral input.
They preserve the unknown register lanes while allowing only the native
arithmetic, same-word output and register/flag disposal proved by the binary.
Strict essential reads and later unvisited consumers remain diagnostic.

## Feeling_Off analog nonzero test

**CONFIRMED:** after the separate [resource99 stop](shutdown-resource99-stop.md),
the CPU's actual `FF@80500208` request leaves documented R/W low controls`1F`
known. Upper eleven physical read bits remain unknown. Every compatible H16
value is nonzero, so no virtual zero or power-completion result is required at
the native `080D8EE8` test.

`OpaqueShutdownAnalogPowerRead` binds the continuously observed stop13,
completed off13 clear, separate Feeling_Off FF record, sealed request identities,
native object state2, AM26/26 and unchanged register queue24/24. It reuses the
exact eight-PC nonzero/return/clobber path through `080D978A`. The read register
and NZCV converge before the caller can use them; there is no ordinary or MMIO
store on this path. Representative31 is confined to that sequence, with known
mask`001F` and unknown mask`FFE0`.

**CONFIRMED installed execution:**
`runs/native-shutdown-analog-nonzero-20261104-033000/pre-boundary.ppst` reaches
the next native low2 read at `081842AC`, CPU216871009/device541231841. The normal
archive includes the completed new proof and all previous histories. Its
immutable runtime source has no changes, guest patches, contacts or new input
credits. The following low2 clear and final shutdown controls are still open.

## First native mode2 SHERIF clear

See the [raw/C/primary and exhaustive evidence](opaque-dsp-bit0-clear-evidence.md).
The actual local TEST SIM cold boot reaches uninitialized H16 `5800037A` at
`080ED036` with native mode2. The separate old OR1 owner remains unissued.

`OpaqueDSPBit0Clear` checks that exact L4 task, caller, native frame, code and
mode. It confines all sixteen initially unknown bits through the original
bit0 clear and same-word H16 echo, then proves register/flag convergence at
`08196AFC`. Board and global store observations are both mandatory. The
authority helper records representative0/known mask1/unknown mask`FFFE`; it
does not publish a fully known zero or increment the full-word-write cursor.
The legacy OR1 read site delegates to its existing owner.

**CONFIRMED installed execution:**
`runs/sim-mode2-clear-native-20261104-033500/pre-boundary.ppst` completes the
nine native instructions, CPU92745847/device104270929, and saves a coherent
normal archive. No new DSP response, IRQ, physical mode result or card data is
supplied by this clear.

Continuing unchanged firmware from that state reaches CPU100327183 before a
strict diagnostic at IRQ vector18 during FM sample770. The GPIO LDRH has
returned its guarded NACK bit, but extraction is incomplete (769 masks
completed). R0 is representative`4000` with unknown mask`BFFF`; a real modeled
timer IRQ intersects this live opaque register. No upper lanes are declared
known and no interrupt is deferred. This is the next diagnostic boundary,
not SIM-present Home acceptance. The capture is
`sim-mode2-clear-next-boundary-20261104-033600`, with unchanged immutable source.

## State and validation

V38 requires both independent root records. An exact V37 selected profile
retains every stop/start/FF, BPI and cold-receive record and adds only fresh
unissued observers. Older configurations keep their previous exact migration
rules. No missing execution history is reconstructed.

The configured component union passes97 checks without skips: all2,048
unknown-upper analog values and all65,536 initial SHERIF halfwords execute the
unchanged native sequences to convergence, alongside actual-frame, source,
width, ordering and immutability regressions. Arithmetic fixture values are
explicit test inputs, not live peripheral outputs. Installed Machine/archive
checks separately cover real routing, partial authority and full-state restore:
all10 new Machine cases pass without skips. The18 resource99 stop/archive
predecessor cases also pass under V38; their whole-register authority rejection
remains strict while the new independent owner may accept this exact confined
nonzero read.
