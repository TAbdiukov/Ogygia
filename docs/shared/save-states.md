# Resumable save states

LG W5200, Alcatel OT-208, OT-715 and OT-756 share five slots. In **Emulation →
Save states**, click a numbered square or focus the slot row and use Left or
Right. An outline marks the selected slot, and saved slots are teal with a dot.
The row below the slots has **Save state (F2)** and **Load state (F4)**.
Load is available when the selected slot has a save.

**F2** saves the selected slot, **F3** cycles through slots 1 to 5 and wraps to 1,
and **F4** loads the selected slot. The menu and the shortcuts share one
selection. The LG W5200 uses F10 for Phone/Call and F11 for its right softkey.

The default directory is
`savestates/<machine-id>/<firmware-sha256>/slot1.ppst` through `slot5.ppst`.
Set `save_state_directory` in an editable host file or with
`--host-set save_state_directory=PATH`. These controls follow the familiar
five-slot convention; files are not interchangeable with PPSSPP save states.
The original external firmware is still required when loading a state.

OT-311 currently uses the same archive format from the headless CLI:
`--save-state PATH` writes after the run stops, and `--load-state PATH`
restores the phone before continuing. Shared-window slots are not available
for this model yet.

The OT-208 adapter retains device clocks, uncertainty, native request and
ownership histories, and spent virtual-input budgets together with CPU and
memory. Restore requires the matching external image, backend version and
compatible policy configuration. Diagnostic RAM and JSON dumps cannot supply
missing history. See [OT-208 complete save states](../devices/alcatel-ot208/save-states.md).

The OT-756 window uses these five-slot controls with its model-owned version-2
adapter. Its tested scope includes reset/scatter, pending NOR/serial/
cold-OFF preparation, guarded memory-import policy/history and NOR source
ownership, physical contacts, stored board configuration and LCD controls/wire
capture. LCD state includes raw 16-bit or packed 18-bit GRAM cells with parallel
format tags, the logical cursor, projection validity and an incomplete paired
sample/entry. Restore retains that pending half without completing a pixel;
host image output and firmware caches are reconstructed rather than archived.
Active-game save/restore and later application-lifecycle acceptance remain unverified. LCD policy identity is checked
before live replacement; older projection policies are incompatible.
Version-1 OT-756 diagnostic states are incompatible. OT-715-specific application and peripheral examples
below describe OT-715. See [OT-756 scope](../devices/alcatel-ot756/README.md).
The OT-756 adapter also declares [restricted idle-mailbox compatibility](../devices/alcatel-ot756/saved-boot-progress.md)
for one older version-2 policy pair, preserving saved boot progress while rejecting active older transactions.

## Captured guest state

A version-1 ZIP container holds a safe JSON state graph and hashed binary
memory blobs. The manifest records the UTC timestamp, selected slot, exact
firmware identity, backend/version and configuration identity. It contains no
pickled objects; JSON data is never imported or evaluated as host code. Memory
blobs necessarily include the original guest ARM/Thumb instructions.

The configuration identity is model-specific. Host presentation and output
paths are retained from the active session rather than restored from the
archive. LG's identity excludes display geometry, numpad/binding preferences,
NVRAM path/mode and playback volume, but still includes its native direct-typing
setting. OT-715 identifies device work/timing and compatibility policies; host
presentation preferences are reapplied after successful loading. An archive's
captured native LCD/application geometry remains guest state and is distinct
from the host scale or rotation.

State coverage includes mapped non-MMIO storage, CPU registers and all ARM
banked registers/SPSRs, backend CP15 state, device queues, timers, NOR, SIM,
active native callbacks and resident HLE kernel objects. The machine rebuilds
its native hooks and device connections rather than serializing host pointers.
Host trace streams, block-history buffers and output handles are excluded.
Device counters and polling state remain captured where they affect assertions
or runtime behavior.

A model may provide `read_memory_for_archive` for non-consuming inspection of
its declared ordinary storage regions. The shared container checks the returned
byte extent. OT-208 uses this path for representative shadow bytes whose
uncertainty is recorded separately; archiving them does not make them known
hardware values. Functional/model reads and original CPU reads retain their
uncertainty guards after loading. Other models retain the ordinary read path.

Host keyboard sources are released before saving so a held host key does not
remain stuck after a later load. Successful loading releases the current host
audio and closes AT endpoints. Channels remain Off; remembered socket settings
do not enable them. Host staging and unsent commands are discarded, while guest
UART state and native callbacks are restored. A failed load retains the original
endpoints. New captures go into a separate state-load output
directory; previous captures are retained. Host-clock fraction and pending time
are retained, while resumed elapsed timing anchors to the current host clock
and excludes time spent away from the emulator.

## Loading and phone storage

The complete archive, hashes, model, firmware, backend and configuration are
validated before replacing the active guest. Loading constructs a fresh machine
and its hooks, applies the saved guest state, then commits the replacement.
A corrupt file, unsupported format or identity mismatch leaves the active phone
running and reports the failure.

LG states now identify the original scanner's `native-single-selection-v1`
key policy. Earlier archives lack the held-source and selection tracking needed
to balance key releases and are incompatible. Reboot the phone and create fresh save
states after upgrading; persistent NVRAM remains usable. See
[boot key rollover](../devices/lg-w5200/boot-key-rollover.md).

Within that input policy, LG's adapter also accepts retired terminal
`at.enabled` metadata differing only in that boolean and drops the retired
terminal booleans during restore. Firmware, CPU/backend and every other
configuration identity check remain exact. Host script queues and live endpoint
buffers are discarded; already executing native AT message work retains its
saved CPU/stack context. New archives contain no terminal-enablement preference.

OT-715 archives identify their model adapter and compatibility policies separately
from the shared container version. A policy change can invalidate an earlier
CPU/RAM archive because native pointers, cached resources or in-flight work
cannot be repaired by constructing a new board. Create fresh OT-715 save states
after resetting into the current compatibility profile; persistent NOR delta
files remain usable.

The authoritative policy identity is `configuration()` in
[`src/ot715/state.py`](../../src/ot715/state.py). It covers the selected NOR
completion and IRQ dispatch policies, virtual identity, factory integrity and
resource layouts, radio/shutdown ownership, IAL/melodic/percussion rendering,
VOX transport and clock, key/file-sound cancellation, CPU work and timing
settings. Required identities must match before the active phone is replaced.

| State area | Device evidence and compatibility boundary |
| --- | --- |
| Flash and native dispatch | [Flash bus](../devices/alcatel-ot715/ot715-flash-bus.md) and [asynchronous audit](../devices/alcatel-ot715/ot715-early-start-audit.md): retain pending deadlines, remaining status-read budget and open native dispatch snapshots |
| Battery and factory container | [Virtual battery](../devices/alcatel-ot715/ot715-virtual-battery.md): current `native-calibrated-virtual-battery-v4` observes original reports from ADC input 800; earlier substituted battery archives are rejected |
| Display timer resources | [Factory resources](../devices/alcatel-ot715/ot715-factory-resources.md): `display-timer-130c-v1` identifies the added field, padding and shifted pointers; pending native lookup/timer work is retained |
| Factory identity | [IMEI evidence](../devices/alcatel-ot715/ot715-imei.md): virtual identity and cached guest results must agree |
| Native sound lifecycle | [VOX](../devices/alcatel-ot715/ot715-vox-playback.md), [C-key cue](../devices/alcatel-ot715/ot715-c-key-sound.md), [ringtone fields](../devices/alcatel-ot715/ot715-ringtone-field-evidence.md) and [shutdown](../devices/alcatel-ot715/ot715-shutdown.md): retain original ownership and acknowledgements with the matching acoustic policy |

An in-flight ADC conversion is retained. Strict OT-715 states have no virtual
factory battery provider and require their matching strict configuration.
These compatibility boundaries do not change LG's adapter policy or
independently stored user NOR deltas.

OT-715's optional [Cyberpoint hack](../devices/alcatel-ot715/ot715-cyberpoint.md)
must match when loading a state. Enabled states retain their guarded Games
chooser and require the same enabled policy; loading across the two settings
is rejected before replacing the current phone. Disabled states keep their
existing configuration identity. Enabled states from the earlier one-byte
direct-access hack require a new state because their native chooser differs.
The hack's guarded guest ROM overrides are
never written to persistent NOR or the external firmware.

Saved object identity takes precedence over constructor aliases. Distinct
saved data records remain distinct even when a fresh model initially shares
their objects; references to the same saved node remain shared. This preserves
OT-715's separate active LCD and game RAM surface geometry when loading gameplay.
New records are restricted by the model adapter's existing class allowlist.

Persistent NVRAM is a separate file lifecycle. Loading does not write that file
or replace its path/read-only permissions from the current profile. The guest
NOR contents rewind to the saved point; a later normal writable flush can
persist those rewound contents. Use separate NVRAM files for experiments where
you want to retain the newer phone data.

Reset boots the firmware again and retains phone storage; a save-state load
resumes the captured CPU/device state. Diagnostic snapshots and framebuffer
captures remain inspection artifacts and cannot be loaded as save states.

OT-715 startup sound states retain their original sequence and musical completion
deadline. A load reconstructs the unplayed PCM tail at the saved phase. Audible
output starts with resumed execution after retiring the previous mixer owner;
a failed load leaves the original session playing. Muting does not change the
saved guest deadline or acknowledgement.

OT-715 VOX states retain the validated native stream1 request, accepted encoded
frames, ring/cleanup ownership and board-time playback epoch. Loading rebuilds
the independent GSM-HR history and emits only the accepted unplayed PCM tail;
cancelled requests cannot restart. SDL queues and decoder pointers are excluded.
The explicit VOX transport/codec and virtual clock policies reject preceding
OT-715 archives; persistent NOR remains usable. See
[VOX replay validation](../devices/alcatel-ot715/ot715-vox-validation.md).

## New models and validation

The following records describe the original save-state implementation
checkpoint. Later peripheral and compatibility validation belongs to the
linked device notes above; the counts below are not a current full-suite result.

Every new driver needs an explicit state adapter with a bounded class allowlist,
hook reconstruction and format/version handling. Adding its device-definition
JSON alone does not establish complete state coverage.

The focused checks passed 26 cases with both external reference images,
including a fresh-process load and suspended LG tick/key callbacks followed by
matching CPU/RAM hashes after 40 quanta. Save/load reanchor the host clock;
archive processing and time away do not catch up into guest timer delivery.
The tests also restore a pending native OT-715 frame-handler return observer.
They also cover registered callable device histories and LG's guest waiter
output address, while keeping host functions and output handles excluded.

A fresh OT-715 post-boot state preserves the original startup sound history and
matches 500 continuation quanta with polling caching off/on, including CPU
banks, RAM/NOR, IRQ/timers, factory guards, SIM, bus history and display. Loading
that checkpoint and sending physical OK/Down/OK reaches the original SMS
submenu with three completed key-tone lifecycles. F2/F3/F4 and host rotation
were exercised on the running phone. These checks do not prove every possible
application state can resume; new model/peripheral states still need coverage.

See [host settings](device-contracts.md), [shared architecture](architecture.md)
and [phone documentation](../README.md).


The OT-756 direct-typing adapter remains host-owned. Its original native
timer-assisted GUI wake creates a real guest timer/message through the phone's
API; an active borrowed producer or editor call still blocks save before any
state mutation. After real CPU/frame/output restoration, save cancels pending
host text while an already-created native one-shot may retire normally. The
timer and editor data use ordinary guest state; no host queue, hook handle,
adapter object or extra state-identity field is serialized. Received timer
packet provenance is read from the guest's actual native receive, including
after host cancellation or a normal replacement load. Native177 normally
reopens completed text in a new process and types another character through
the original APIs. A specifically archived pending wake timer is not claimed
as a separate tested boundary. Browser/custom editor and active-game state
acceptance remain outside these checks.

The OT-756 [file import adapter](../devices/alcatel-ot756/file-transfer.md) is
also host-owned. A selected but unconsumed file may be cancelled before saving;
an active native import, queue-drain wait or return handoff blocks saving.
Ordinary native filesystem queues and cached file data belong to the complete
guest graph and resume normally. Restoring that graph does not reconstruct a
host transfer receipt or imply that queued storage work has reached NOR.
JPEG baseline sessions retain their complete immutable source bytes. Historical
catalog-only identities cannot introduce those external sources.
