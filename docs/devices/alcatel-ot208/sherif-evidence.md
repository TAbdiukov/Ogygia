# Known MCU-authored SHERIF data memory

The optional `KnownMCUSherif` component retains known MCU-authored halfwords
after the existing guarded boot exchange. **STRONG INFERENCE:** the observed
windows contain software-defined shared data RAM. Their complete physical
capacity and the absent DSP's behavior remain **UNKNOWN**. This component does
not initialize unobserved words or generate DSP acknowledgements, algorithm
results, interrupts or changes to other memory.

## Hardware and family evidence

The [MT6223 Rev2.10 manual, section3.2](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=37)
identifies the broad MCU/DSP interface region but does not establish the exact
RAM slices implemented here. The manufacturer
[MT6235 Rev1.02, April7,2008, sections6/6.2](https://device.report/m/837a6e5dbf115a2f5135b69f3e048a029357c78113ef9941a6efa707ada9a8ab.pdf#page=261)
separates software-defined dual-port RAM at50000000/58000000 from hardwired
APB control/status registers. Its first eight words support DSP event reports;
DSP-side writes can request interrupts. It permits halfword/byte access and
excludes32-bit accesses. Its published capacity figures and utilization tables
conflict, so its dimensions are not transferred to this handset.

Supporting family source is the external `mtek-hack-hack/mtktest` repository,
revision `98370766a36fffb8b0dde1cc6dd144599ea184f6`. Within
` mtktest --username qq413187589/N65/N65_V1`:

- `l1/l1d/l1d_reg.h`, lines331,369–383,457–458 and534–535, defines halfword
  dual-port access and the50000000/58000000 SHERIF windows. Its7FE end constants
  are family evidence, not confirmed handset capacity.
- `l1audio/l1audio_def.h`, lines755–756 and844–891, distinguishes those data
  pointers, DSP task-report words and the separate8030/8032 hardware controls.
- `drv/src/irdbg_drv.c`, `IRDBG_Init/Start/Stop`, explicitly treats its selected
  SHERIF words as software flags. Its layout is not assumed to be this release's.

## Native scope and handoff

**CONFIRMED supplied-image evidence:** the external unlocked129-record
post-ready table writes master offsets through284 and slave offsets through4EA.
Direct original-C field references extend through28C/502, and the real unlocked
parameter helper executes stores through502. C remains supporting evidence.
These observations justify conservative half-open byte slices:

| Slice | Last supported halfword start |
| --- | --- |
| `50000010..5000028E` | `5000028C` |
| `58000010..58000504` | `58000502` |

Both banks' first eight words remain outside this component. Master halfword
starts08A..0FC, inclusive, also remain reserved for the guarded patch/mailbox
path. All803x control registers and600x/680x DSP bridges stay unowned, including
the separately guarded unknown60100000 word. Nothing here bypasses that word's
persistent unknown-data guard.

The constructor is disabled by default and requires the exact external unlocked
image identity. Activation requires typed metadata proving all of:

- Completed boot peer with44 patch records,3 chunk acknowledgements and the
  exact complete129-record native post-ready table.
- Completed12-store DSP parameter initialization,18 parent stores and3 reads.
- Completed18-store native audio request, including its header and17 parameters.
- The existing opaque-word guard's verified native return/register discard.

Before readiness, owned accesses return `None/False` so existing strict handlers
retain responsibility. Activation copies actual authored-word callbacks once,
in peer → later configuration → audio order. Later stores override earlier
table values. Excluded protocol/control entries are not imported. Invalid seed
records reject the whole handoff without partially initializing the model.
After handoff, one authoritative mutable map supplies data readback; old shadows
and seed callbacks cannot overwrite it. Loss of the readiness proof stops.

Only aligned exact halfwords are accepted. An MCU store makes precisely its
word known. Reading an unwritten word stops diagnostically, including words
where a DSP-produced response might otherwise be expected. No reset zeros or
time-dependent DSP changes are supplied. Diagnostic snapshots report hashes,
counts, bounded extents and excluded/overridden seed records.

Component checks cover every prerequisite, late-write coherence, no reseeding,
atomic rejection, scope/width boundaries and strict unknown reads. An external
native-tail regression executes `08185100..0818510C`, retaining the two actual
95 stores at580003FC/58000400. Its readiness metadata is an explicit synthetic
fixture; complete boot/prerequisite execution requires separate runtime evidence.
No firmware bytes or reference C are embedded or compiled.

## Partially known debug-control echo

**CONFIRMED runtime:** ordinary data retention passes the two95 stores, then
the strict unwritten-read boundary catches `580004F8` at `08185148`. No value
is returned by ordinary SHERIF memory. This field's native RMW sets bit2 and
echoes the other bits; a separate bounded instruction/return-discard policy
owns that exceptional sequence. The memory component does not authorize or
execute the unknown read itself.

Its fixed `record_debug_assert_update(value=4, pc=0818514E)` interface requires
an already-active component and a currently uninitialized `580004F8` word.
It records representative4 with known mask0004 and unknown maskFFFB. Thus the
written bit is known, while the other15 bits remain unknown. Repeated records,
other values/callers or lost readiness reject without learning additional bits.
The caller's global guest-write observer records this update once; the board
policy must intercept the initial store before ordinary full-word retention.
An accidental direct generic store at this exact initial PC is rejected.

`known_words` exposes fully known words only. `word_known_mask(address)` reports
mask0/0004/FFFF without activating, reading a representative or consulting a
seed callback. Every generic read of the partial word stops, including after
the bounded policy has completed; there is no old-shadow fallback. A later
ordinary full MCU overwrite supplies all16 bits, restores maskFFFF and permits
normal readback. This is a full overwrite, not an invented DSP update.

Snapshots separate partial representatives/masks from the full-known-word hash
and counts. Adding the partial record does not change that hash. The held-class
upgrade helper initializes masks only for words already retained by the earlier
full-word component; it does not activate, reseed or reconstruct event history.
Tests cover strict partial reads, exact fixed-record admission, duplicate and
invalid rejection, full overwrite, snapshot isolation and seed non-disclosure.

## Partially known audio-parameter echo

The separate bounded DP_AUDIO_PAR policy owns the initial `5800021E` read at
`08185520` and its OR3/store at `08185526`. Ordinary SHERIF memory still does
not supply that unknown initial word. Its fixed
`record_audio_par_update(value=3, pc=08185526)` callback records representative3
with known mask0003 and unknown maskFFFC, only after activation and only for
this currently uninitialized word. It follows the same single-observer update,
strict generic-read and excluded-seed rules as the debug-control echo.

The two words retain independent masks. Completing one bounded policy cannot
make the other word's unknown bits known. A later full native `8000` store at
`081851C0` supplies all16 audio-parameter bits and restores maskFFFF through
ordinary MCU store handling. Tests verify exact fixed-call rejection, mask3,
withheld generic readback and this full overwrite. No DSP-produced value is
created by either partial update.
