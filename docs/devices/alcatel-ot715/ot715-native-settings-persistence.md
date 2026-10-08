# OT-715 native settings persistence candidates

**MILESTONE_PERSISTENCE is CONFIRMED for the original Language setting.**
Physical keypad input changed Chinese S to English; the original firmware
updated its native records and completed delayed NOR transactions. A separate
process loaded the saved NOR deltas, booted through the real reset vector and
returned English from the original getter, with English checked in the original
UI. This path adds no setting, storage or menu HLE. Other setting and application
save paths remain candidates requiring their own runtime evidence.

Addresses below are physical/runtime executable addresses. Evidence comes from
the external six-MiB image with SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The C representation locates related functions, but omits their storage
arguments; original Thumb instructions establish the ABI and values here.

## Default IRQ-filter revalidation, October 5

A new fresh writer followed the physical Tools/Settings/Language route,
selected English with OK and left with C. Original delayed durable commits
were `622B=01` at phase11075, `6205=04` at11076 and `541C="en"` at11077;
all jobs retired by11078. A separate process started at PC/time/quanta zero,
loaded only the saved NOR deltas and returned1/4 through original getters.
Native English selection1 was checked at10589 and visibly rendered by10688.
Both workers returned0, with unchanged source, image/configuration hashes and
all protected NOR checks. Complete save states were not used by the reader.

The default guarded IRQ filter and helper `120d6b81…9889` were active. Reports
are ignored under `artifacts/devices/alcatel-ot715/held-c-final-20261005/persistence/`.
These concurrent behavioral proofs are separate from quiet boot-speed trials.

## Confirmed native storage boundary

| Original entry | Arguments and behavior |
| --- | --- |
| `03C127C6` | Read: R0 = record ID, R1 = destination bytes, R2 = requested length; wrapper sets offset zero |
| `03C12968` | Update: R0 = record ID, R1 = source bytes, R2 = length; wrapper selects offset zero and ordinary update mode |
| `03DDA310`, `03DDA32C`, `03DDA382` | UI helpers: R0 = record ID, R1 = value; copy one byte onto the native stack, then call `03C12968` |
| `03DDA348`, `03DDA364` | Corresponding two-byte and four-byte UI helpers |

The generic storage wrapper maps the original record ID into the mounted
filesystem's record index. The ID is not a NOR offset or a factory-resource
address. Its original locking, validation, allocation and NOR calls execute.
Observe the native return before calling an update successful; entering the
wrapper alone proves only an attempted update.

The default OT compatibility profile permits the evidenced data extent
`[03A00000,03AF0000)`, fifteen 64-KiB blocks. Code, resources and the erased
factory tail stay protected. Unlocks do not override host protection; writes
still require the original command sequence, status polling and delayed commit.
See [NOR and persistence](ot715-flash.md) for geometry and delta-file rules.

## Menu candidates

From the observed original home screen, OK opens the Phonebook carousel; three
physical Down presses select Personal Settings, and the next Down selects Tools.
Personal Settings is a separate customization list, not the language menu.
These positions depend on the observed carousel, not a host menu shortcut.

The original menu table at `03DFE644` contains ten-byte entries. Its parent-18
cycle is `[19,20,21,22,23,24,109,110]`; entry 24 (title ID `0502`) leads to the
Settings submenu. Its child cycle begins `[25,65,82,83,84,85,86,87,...]`.
Entry 83 (title ID `0140`, parent 24) invokes action `3A`; the original action
switch at `03D57596` reaches `03D57A08`, which requests inherited group `66`.
That group's entry callback is `03D83AEC`, the language selector below.
The table action is not itself a callback-group number: entry 87's action `66`
dispatches a different group.

**Tools -> Settings -> Language is CONFIRMED by native frames and RAM** in the
`milestones-fresh-20261004` capture session. `tools-list` has eight entries, with
Settings at index 5 (entry 24). `tools-settings-list` renders Settings (`设置`)
and Language (`语言`) at index 3 (entry 83), following Service, Billing and Screen
Display. Its fourteen visible entry IDs are
`[25,65,82,83,84,85,86,87,88,89,93,94,95,96]`; native filtering omits entry 92.
Capture paths are under the ignored
`artifacts/devices/alcatel-ot715/milestones-fresh-20261004/` directory.
Native availability checks at `03DD76F8` can change those positions. Match entry
IDs 24 and 83 in the captured view-data byte list at `+22` before choosing an
index; rendered frames remain authoritative for names and actual navigation.

These original initializers and apply routines read and compare a retained
selection before updating a one-byte record:

| Record | Initializer | Apply routine | Title resource ID |
| --- | --- | --- | --- |
| `6276` | `03D83A46` | `03D83A90` | `04AD` |
| `6277` | `03D8CA7E` | `03D8CACA` | `03FA` |
| `629C` | `03D8BE86` | `03D8BEDC` | `04AA` |

These are **CONFIRMED binary call/record relationships**. Their displayed names
are still **UNKNOWN**; the names must come from the original rendered UI before
using any of them as a named-setting milestone.

The confirmed Language entry reaches this original selector:

- `03D83B34` builds an option list from up to five available packages. Original
  tables at `03E54C6C` and `03DFEAC4` enumerate resource tags `74` through `78`.
- Its selector title ID is `050E`, and its first option uses string ID `00C5`.
  The original `language-list` frame confirms title Language (`语言`) and five
  choices: Automatic (`自动搜寻`), English, Malaysia, Chinese S and Chinese T.
- Apply routine `03D83C1E` uses record `622B` for automatic/explicit selection.
  Selecting the first item writes zero; an explicit item writes one and stores
  its package ID in record `6205`. Original refresh `03DE0D28` follows.
- Exit/apply callback `03D83C52` invokes that routine before releasing its
  allocations. Entry helper `03D83AEC` requests context `84`, view `010D`
  (`FF + 0E` in the original Thumb instructions). Its compiled view table maps
  entry event zero to `03D83B34` and exit event one to `03D83C52`.

The native Language UI uses OK to change its checked option while remaining in
the selector. In the observed Chinese S -> English change, that step produced
no storage setter or additional NOR completion. The original exit/apply callback
must also run: leave the Language view with physical C, then observe the setter
and transaction. Treat a changed check mark alone as an uncommitted selection.

The supplied linked directory contains all five tags `74` through `78` before
its erased final record. Package presence alone does not prove every internal
field is usable, or mean all five become visible choices. The `language-list`
native initializer returned `622B = 1`, `6205 = 90` (hex) and selected index 3.
Its view data at `0309E484` retained index 3 in bytes `+0C/+0D`; pointer `+08`
led to the four original explicit package IDs `[04,15,90,91]` at `0300A6EC`.
Those correspond to the four displayed languages in order. Changing from
Chinese S to English therefore should write `622B = 1`, `6205 = 04`; these
are original selector bytes, not factory-directory tag numbers.
`language-english-committed` captures those two native one-byte setter entries
at device time 95149, followed by native record `541C` receiving `"en"`.
After physical C, NOR completions increased from 9140 to 10261, with no failure,
no pending transaction and the protected tail unchanged. A setter entry and
changed NOR array alone would not earn the persistence milestone; the following
fresh-process getter and UI check complete its proof. Do not manufacture a
language or bypass its original lookup.

The separate `milestones-persistence-20261004` process began at real reset
PC zero, time zero and quantum zero, loading the same saved NVRAM file with
`fresh_nvram=False` and without loading a save state. Its initial committed NOR
array matched the first process's saved array byte for byte (SHA-256
`ad8e93d44a0a629df6d63dceedd004a075c5158d2964244e84a0a7abd69248d2`).
`nor-reload-proof.json` records that cold-load check and unchanged protected
bytes. The 43,936-byte original input delta file is retained as `input-phone.nv`
in the ignored session directory; the second process's normal native writes do
not replace the evidence of its starting storage state.

`persisted-language-list.json` then captures original Thumb getter returns at
device time 65817: `03D83BB4` returns `622B = 01`, `03D83BC6` returns
`6205 = 04`, and `03D83BEE` retains selected index 1 in view bytes `01/01`.
These are passive observations of original settings getter instructions, not
HLE reads or injected RAM. The paired PNG at time 66552 renders Languages with
English checked. The captured NOR is in array state, has no pending transaction
or failure, and protected bytes remain unchanged. This establishes native
user-setting persistence across a real process restart; game-save persistence
has not been established by this Language experiment.

## Passive observations and restart proof

The fresh automated validation on 2026-10-05 rechecked this route using the
default CPU work allowance and isolated storage. Its helper waits for the
original Language initializer's committed return and visible native frame,
then uses physical Up/OK/C. OK callback `03D83C8A` changes only view byte
`+0C`; byte `+0D` retains the previous choice until apply. In this change they
were 1/3, which lets original `03D83C1E` detect the changed selection.

Storage setters return zero after RAM queue admission, so that return alone
is not durable. The passive helper follows each original metadata/data copy
through `03C131A6`, its real `03C12026` filesystem writer, successful result
at `03C12224` and committed queue retirement at `03C122C0`. Native task `1860`
retired `622B=01`, `6205=04` and `541C="en"` at phases 11075/11076/11077;
their NOR completion counts increased 4/4/7, with no pending operation or
failure at 11078. An earlier tool stopped after only the first record and its
cold reader correctly exposed the uncommitted package value. No fixed delay,
completion-count target or host record replacement is used.

The separate process started at PC/time/quantum zero with only the saved
NOR delta file. Its original getter returned `622B=01`/`6205=04` at 10589;
the original initializer returned at 10599, and native Languages frame 10688
visibly showed English checked. Source, configuration, protected storage and
the external image remained unchanged. Both processes exited zero. Captures
are under the ignored
`artifacts/devices/alcatel-ot715/milestones-visible-durable-language-final-20261005/`.
The 36,920-byte preserved `input-phone.nv` has SHA-256
`0e200113293bac9daa5335288cbf84a66269ad3343226fbb139a7586f1805a6f`;
its loaded committed NOR array has SHA-256
`af8f66624a8fb79492ad19c6ca83a615b864e8058f4737ae1c1fe1754d858927`.
See [milestone validation](ot715-milestone-validation.md) for tool checks,
readiness predicates and separately retained failed attempts. These diagnostic
runs do not measure normal release speed.

The original selector initializer offers cheap, address-specific return hooks:

| Hook PC | Original evidence available before this instruction |
| --- | --- |
| `03D83BB4` | R0 is the just-returned native read of record `622B` |
| `03D83BC6` | R0 is the just-returned native read of record `6205`, reached only for explicit selection |
| `03D83BEE` | R0 is the initialized selected-list index; R4 points to the original view data, whose byte `+0C` holds the same index |

Generic one-byte getter helpers return at `03DDA10A` (`03DDA0EC`),
`03DDA12A` (`03DDA10C`) and `03DDA16A` (`03DDA14C`). At those POP instructions
R0 already holds the loaded byte. To associate a generic return with a record,
retain its entry ID, native stack/LR and current task identity; scheduling may
interleave other calls. The selector-specific return PCs above avoid that
ambiguity. Observer hooks must remain passive and verify unchanged original
code, Thumb state, bounded native view/stack data and matching caller context.

To earn a user-setting persistence milestone:

1. Reach and identify the original setting screen through physical keypad input.
   Capture its current selection and the original getter's value.
2. Change and confirm the option, then leave its view if its native apply routine
   runs on exit (Language uses C). Record the original setter's ID, source bytes,
   length and return, then the NOR command, status polls and completed mutation.
3. Save committed NOR deltas, close the process and start a fresh machine from
   the real reset vector with the same external image and NVRAM file. Do not
   load a complete save state or inject guest RAM/registers.
4. Re-enter that setting. Show its original getter returning the new value and
   the original UI selecting it. Confirm that protected NOR and the supplied
   firmware file retain their original hashes.

Saving arbitrary host-written bytes, restoring RAM, observing a setter entry,
or merely retaining the NVRAM filename does not establish this milestone.
Unsupported transactions should expose the precise next boundary; no blanket
storage success or replacement GUI is justified by this investigation.

## Current default diagnostic-policy restart proof, October 5

A new isolated writer/cold-reader pair passed with `timer0_board_clock=true`
and `sound_diagnostics=true`. Physical Tools → Settings → Languages navigation,
English selection, OK and C executed the original UI and apply code. The writer
observed original `622B=01` and `6205=04` writes at phase 18128, followed by
`541C="en"` at 18160. Native filesystem task `1860` retired all three copied
packets at 18960/18968/18970; by 18976 NOR was in array state with no pending
transaction or failure. Queue admission alone was not accepted as durability.

The separate reader started at PC/time/quantum zero and loaded only the writer's
NOR deltas. Original getters returned `622B=01` and `6205=04`; the initialized
language view retained selection 1/1 and rendered English checked. The preserved
input delta SHA-256 is
`c61208b94cf927fb6fc756af85dba4daa26e564883b6efe69853aa14db59c4c7`;
its loaded NOR array SHA-256 is
`63528031dba0dea646883df89ad177742171f91bc6ba4c849fbb09d2199f4fe4`.
Source, configuration and external firmware hashes remained unchanged, and
every saved checkpoint retained protected NOR. Both processes exited 0;
diagnostic process durations were 39.3615s and 42.2057s, including loading and
observation overhead rather than measuring ordinary release boot speed.

The immediately preceding default-policy writer also passed, but its reader
stopped in the validation tool while a native menu redraw temporarily supplied
no menu object. The helper now passively reobserves that transition instead of
dereferencing `None`; it does not alter the phone or force a menu. All 72 focused
tool checks passed before the complete fresh pair above was rerun. Reports,
source guards, `input-phone.nv` and visible frames are retained under the ignored
`artifacts/devices/alcatel-ot715/diagnostic-default-persistence-recheck-20261005/`.

This establishes native user-setting persistence under the diagnostic sound
policy, not recovery of key/game sound hardware. Unsupported sound requests
from checked callers take documented original API error paths before queue/DSP
ownership. The strict post-DATA action6 stop recorded at that checkpoint is
historical: later [key-tone lifecycle evidence](ot715-key-sound-stream.md)
establishes the scoped native1918/pre-DATA callback STOP, cancellation and
retained FIFO routes. Unproved callers and structural errors remain strict.
See [sound diagnostics](ot715-sound-diagnostics.md) and
[frame-timer evidence](ot715-frame-timer.md). No game-save persistence is claimed.
