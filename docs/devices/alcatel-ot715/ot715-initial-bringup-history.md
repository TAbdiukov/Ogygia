# OT-715 initial bring-up history

This historical checkpoint was recorded on 2026-09-17 during shared emulator
bring-up. It was moved from the LG runtime findings so each device owns its
evidence. Its stopped boundaries, next steps and validation counts describe
that source only; use [current status](../../../OT715_STATUS.md) for supported
behavior and limitations. Embedded LG regression results remain here as
cross-device validation of that OT work.

## Alcatel OT-715 original-instruction bring-up (2026-09-17)

The separate `alcatel-ot715` machine executes the external 6 MiB image from its
original ARM reset vector at zero, through `03C005B0`, native low-memory copies
and remap, `BX 03C008A5`, and OS bootstrap `03C42338`. The observed SVC stack
is `41520`; the original `AAAAAAAA` fill covers `414E0..41A23`. No scheduler,
task creation, GUI, game or real settings-persistence milestone is claimed.

Raw instructions corrected two handoff assumptions. The cold-copy loop at
`03C40D38..50` copies low RAM starting at `5000` to `03000000`, not the reverse.
The graphics surface is allocated dynamically and addressed through
`u32[030DA06C]`; `55430000` is an initial global value, not a demonstrated fixed
framebuffer. Heap initialization proves low RAM through exclusive `60000`.
Physical resource flash at `03A00000` is distinct from mutable `030xxxxx` RAM.
The vector alias becomes RAM on the first protected low store as an explicitly
provisional remap policy; the exact native instruction is retried unchanged.

Native lookup at `03C2145A` requests resource tag `10`, traverses 47 records,
and reaches erased `03FFE014`. The entire final 8 KiB of this supplied image
is `FF`. A separate metadata chain has offsets for tags `10/11/12`, but no
matching payloads were identified. The model reports this exact blocker before
the next native dereference follows `FFFFFFFF`. An isolated empty-tail
experiment instead reached missing-resource error `10003420` and the original
fatal reporter; it did not establish a useful bypass and is not enabled.
Missing board/factory data is supported under this map; alternative bank or
overlay behavior remains unresolved.

Controlled external-firmware tests separately execute the original low IRQ
dispatcher and exception return in ARM and Thumb, and the original NOR erase
and program routines. These establish component behavior, not later normal-boot
milestones. Unknown MMIO reads stop; no globally successful peripheral defaults,
replacement scheduler, graphics/application rewrite, or modem/SIM HLE is active.
See [OT-715 status](../../../OT715_STATUS.md) and [bring-up evidence](../alcatel-ot715/ot715-bringup.md)
for confidence levels, remaining unknowns and reproducible commands.

Writable executable aliases exposed a native cache-invalidation fault when
translation cache removal occurred inside a pre-store callback. Shared aliases
now defer that work until the next instruction using an observer installed
before translation. Ordinary LG mappings do not enable this observer. NOR bus
status is temporary, committed data is synchronized across its views, and
every stopped run restores the array before captures or persistence.

The LG SMS validator also reproduced a pre-existing readiness race: home/menu
entry preceded completed rendering and input readiness. Its test driver now
waits for evidenced native menu/editor dispatch and the subsequent flush while
retaining the existing wall-clock budget and all six original key callbacks.
No LG production timing or guest code was changed for the validator.

The first integrated OT/LG run finished with 1,309 passed, four LG GUI failures
and no skips in 658.01 seconds. Composer, Converter, Names and updated SMS all
passed in a subsequent sequential focused run (four passed, 148.97 seconds),
with unchanged budgets and assertions. A preceding comparison of the same four
checks on archived HEAD `acba5e17` produced three passes and a Composer timeout
in 174.94 seconds, using the same interpreter and native DLL. The evidence
supports existing realtime readiness variability; it is not one clean full-suite
pass or a performance guarantee. SMS's current readiness harness also differs
from archived HEAD. See [LG regression evidence](../alcatel-ot715/ot715-bringup-regression.md)
for the precise blocked state, comparison scope and logs.

### Optional factory resources and baseline clock table

The explicit `--factory-resource-fallback` option now supplies bounded synthetic
board fields for the exact image and erased-directory condition above. It
redirects one native traversal register to a separate read-only directory;
original open/getter/length instructions and consumers still execute. Typed
allowlists and native-code, metadata and descriptor guards reject unsupported
data. The image, NOR contents and erased calibration header remain unchanged.
This is provisional HLE data, not recovered factory configuration.

Native boot completes its initial resource opens, three identified serial write
transactions, and the original timer-based calibration, which stores three
abstract ticks at the default quantum. The serial FIFO completes transactions
after advancing device time; the board endpoint accepts identified write packets
only. No clock-lock flag, endpoint read value or calibration success is invented.

Tag `19` provides one baseline clock row with the native 22-byte stride and two
alignment bytes, an aligned `1901` scalar, one `1902` client mapping and four
`1903` selector bytes. Original `03C023D4` initializes the clock state;
`03C02604` takes its native unchanged-selection path and returns to `03C02480`.
Cached-table guards stop nonbaseline transitions and unsupported clients before
access. The next diagnostic is unsupported structured resource `1A00` at
`03C215BC`. No frequency or sixfold clock-ratio behavior is claimed.
See [factory resources](../alcatel-ot715/ot715-factory-resources.md),
[clock evidence](../alcatel-ot715/ot715-clock-resources.md) and [serial](../alcatel-ot715/ot715-serial.md).

The final OT/component regression run passed 211 tests without skips using the
external image, including 42 focused factory/strict-resource tests. These check
the original clock-init return, alignment, bounds and mutation guards, and
unchanged NOR. Strict mode retains its erased-directory stop.

Final debug and release packages pass their runtime self-tests and reproduce
both OT modes: strict stops at the erased directory; the optional fallback
passes clock initialization and stops at unsupported `1A00`. Both packaged LG
runs complete 400 deterministic quanta, all 15 baseline milestones and two key
callbacks, with raw framebuffer SHA-256
`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`, identical to
the saved pre-change debug/release baseline. This is a deterministic package
regression check, separate from the realtime GUI variability above.

### OT-715 launcher routing and the misleading image-base error

Starting the supplied `.dat` without `--machine` reproduced
`Image base must be page aligned for this backend`. The legacy LG loader read
the file's first word, `00010056`, as a load address. That convention belongs to
LG raw images; OT-715 uses its own fixed memory map and vectors at file offset
`200000`. Rounding that word to a page would load the wrong bytes at the wrong
addresses and would not repair the phone model selection.

The launcher now recognizes the exact eight vector instructions and eight
literal destinations, within the OT-715 machine's existing image-size bounds,
and dispatches to its separate raw loader. This rule is specific to OT-715,
independent of filename or extension. The generic parser, mapping checks and
LG loader are unchanged. Explicit machine/profile/config selections must agree
and take precedence over detection; unrecognized images retain the LG default.
The discovery pass uses both actual CLI parsers' option arities so options placed
before the firmware path do not turn an output directory into the guessed input.
Autodetection does not enable synthetic factory resources or alter storage policy.

The original no-machine launch now executes real reset through OS bootstrap.
Strict mode still reports the known missing resource directory; explicitly
enabling the factory fallback continues through the baseline clock initializer
to unsupported `1A00`, as before.

The targeted loader/launcher regression run passed **94 tests with no skips**
using both external firmware images. It covers matching and near-miss layouts,
renamed files, option ordering, explicit selectors and conflicts, unchanged LG
raw/BIF parsing, native OT reset, and native LG window closure before and after
boot. Missing files and invalid configuration retain normal loader diagnostics.

Both rebuilt EXEs pass their runtime self-tests and auto-select OT-715 from a
plain firmware path: reset through OS bootstrap succeeds, strict mode retains
its resource diagnostic, and the explicit factory fallback reaches `1A00`.
Both LG packages still pass all 15 baseline milestones and two key callbacks,
with the same raw-frame hash recorded above. The release output directory was
held open by another process during collection; a separate staging build was
copied into the existing output directory and validated without stopping that
process.

### OT-715 continuation through native task startup

The next continuation supplies narrowly typed panel, analog/battery, calendar,
storage-reservation, board-option and task-configuration data in the existing
image-specific compatibility directory. It also reconnects the original tag31
record at `03C00A14`; its payload is not synthesized. Original getters, copies,
initializers, RTOS context building and task dispatch continue to execute.
The missing-field policies and native consumers are recorded in
[factory resources](../alcatel-ot715/ot715-factory-resources.md), with separate documents for
each added boundary. The complete NOR image remains unchanged in normal probes.

Native context initialization is now observed before enqueue, since task-create
can dispatch a new task before its public call returns. Scheduler milestones
require the observed TCB install, original stack/frame and native trampoline
entry. A continuation checkpoint has 38 initialized native task contexts, 37
returned creation handles and 51 TCB installs. These observations establish
native scheduler activity; they do not establish a phone UI or a boot timer IRQ.

Added OT-specific devices include delayed ADC acquisition with explicit virtual
battery/ID samples, offline DSP revision/power/frame handshakes, silent output
configuration, disabled comparator configuration, retained memory-range controls,
and the auxiliary serial configuration bank. Unknown data/status accesses remain
localized diagnostics. The selected original LCD driver establishes 100x150
GRAM coordinates. Original scanner, translation and game-coordinate tests now
verify numeric keys, star/hash, arrows and center/select. Isolated component
tests are kept distinct from integrated boot milestones.

The user subsequently requested default HLE. Both the OT profile and its bundled
configuration now enable the compatibility layer; an ordinary detected OT image
uses it without an extra flag. `--no-factory-resource-fallback` selects strict
diagnostics. Explicit CLI values override configuration in either direction.
The exact-image and live-data guards remain active. LG defaults and production
code are unchanged.

A source checkpoint passed 727 selected OT, ARM core, memory/image, routing and
package tests with external firmware, before the later default-selection and
auxiliary-port additions. Default-selection validation then passed 113 focused
external-firmware checks. These are scoped checkpoints, not a new clean full
suite or successful phone boot. Final continuation validation is recorded in
[OT715_STATUS.md](../../../OT715_STATUS.md).

The subsequent native filesystem path identifies fifteen 64-KiB data sectors
from `03A00000` to exclusive end `03AF0000`. The compatibility profile now permits
programming and erasing only that partition; geometry elsewhere remains unknown.
The original packed-byte flash writer deliberately uses four odd halfword loads
whose upper bits are discarded. An exact-image, live-code and operand guard
supplies only the meaningful low byte at those four sites; generic ARM behavior
is unchanged. The original NOR driver then issues commands and polls delayed
status. A later checkpoint completes 23 native program operations with zero
failures and reaches 85 native context installs. Thus the earlier unchanged-NOR
checkpoint no longer describes the full continuation: only the data partition
changes, with code/resources still protected and the input file untouched.

Sparse NVRAM deltas preserve these writes across restart. An existing empty
state file can adopt the newly evidenced partial geometry only after its format,
base, size and firmware hash match. Nonempty geometry mismatches and protected
deltas remain errors. The current callback wait at `03C253B2` depends on a
DSP-side frame service and timer event, rather than an armed compare in the three
general timers. Implementing that path and software IRQ19 now wakes the native
timer task and executes its callback. A further checkpoint reaches 125 context
installs and passes the display task's startup barrier. The native
callback/scheduler are not bypassed.

The continuation through native frame timers, software IRQ19 and command-driven
idle/wake passed 1,025 selected OT, CPU, memory/image, routing and package checks.
Two symlink checks skipped because Windows did not grant symlink creation
privilege; hard-link checks passed. Later focused additions are recorded with
their device evidence. The LG source baseline still passes all 15 milestones
and two key callbacks at 400 deterministic quanta, with unchanged raw framebuffer
SHA-256 `a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`.

The completed source checkpoint passes 1,085 selected tests with two Windows
symlink-privilege skips. Its original analog startup event consumes guarded
`1107` flags while preserving the native uncalibrated rejection, then stops at
missing `1159`. There are 38 initialized task contexts and 130 observed native
context installations; the display event loop is reached, but no GRAM write or
recognizable frame. Rebuilt debug and release EXEs reproduce the same default-HLE
boundary and CPU/milestone/resource state, while explicit strict mode retains
the erased-directory diagnostic. Both packaged LG checks retain all 15 milestones,
two key callbacks and the framebuffer hash above. Staged builds preserve all five
pre-existing user firmware/NVRAM/capture files byte-for-byte.
