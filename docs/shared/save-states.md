# Resumable save states

Both phones use the same five-slot controls: **F2** saves the current slot,
**F3** cycles slots 1 through 5 and wraps to 1, and **F4** loads the current
slot. The shared Emulation menu provides the same actions and displays the
selected slot. Phone/Call moved to F10; LG's right softkey/Back moved to F11.

The default directory is
`savestates/<machine-id>/<firmware-sha256>/slot1.ppst` through `slot5.ppst`.
Set `save_state_directory` in an editable host file or with
`--host-set save_state_directory=PATH`. These controls follow the familiar
five-slot convention; files are not interchangeable with PPSSPP save states.
The original external firmware is still required when loading a state.

## Captured guest state

A version-1 ZIP container holds a safe JSON state graph and hashed binary
memory blobs. The manifest records the UTC timestamp, selected slot, exact
firmware identity, backend/version and configuration identity. It contains no
pickled objects; JSON data is never imported or evaluated as host code. Memory
blobs necessarily include the original guest ARM/Thumb instructions.

State coverage includes mapped non-MMIO storage, CPU registers and all ARM
banked registers/SPSRs, backend CP15 state, device queues, timers, NOR, SIM,
active native callbacks and resident HLE kernel objects. The machine rebuilds
its native hooks and device connections rather than serializing host pointers.
Host trace streams, block-history buffers and output handles are excluded.
Device counters and polling state remain captured where they affect assertions
or runtime behavior.

Host keyboard sources are released before saving so a held host key does not
remain stuck after a later load. Loading releases the current host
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

Removing LG's retired terminal `at.enabled` preference does not invalidate
existing version-1 archives. Its adapter accepts only the two historical
configuration hashes differing in that boolean and drops the retired terminal
booleans during restore. Firmware, CPU/backend and every other configuration
identity check remain exact. Host script queues and live endpoint buffers are
discarded; already executing native AT message work retains its saved CPU/stack
context. New archives contain no terminal-enablement preference.

OT archives identify the selected NOR policy (the default bounded status-read
fallback or experimental deadline-only completion) and the native source-zero
dispatch snapshot policy. Older OT states without these policies are rejected;
their in-flight flash/interrupt timing cannot be silently converted. Persistent
NOR delta files remain usable. OT compatibility states also identify the
[full virtual battery](../devices/alcatel-ot715/ot715-virtual-battery.md) input
and V3 reporting policy (`connected-full-native-report-v3`, input800,
connected classification1). Its one-use missing-calibration producer and
packet authorization survive an in-flight save; loading neither duplicates
the queued native packet nor grants another report. Older battery-policy
archives reject. Loading also retains an ADC conversion already in flight.
The separate `display-timer-130c-v1` factory-layout identity rejects preceding
archives whose later tag13 pointers predate130C and its alignment padding.
Pending130C producer/lookup state and native timers are retained; runtime hooks
are rebuilt for the clone. These compatibility checks do not invalidate
independently stored user NOR deltas.
Strict OT states have no battery provider. New states preserve a pending flash deadline,
remaining status-read budget where applicable, and
an open dispatch snapshot, including causes arriving before its final drain.
LG's adapter and archive policy are unchanged.

OT's optional [Cyberpoint hack](../devices/alcatel-ot715/ot715-cyberpoint.md)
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
OT's separate active LCD and game RAM surface geometry when loading gameplay.
New records are restricted by the model adapter's existing class allowlist.

Persistent NVRAM is a separate file lifecycle. Loading does not write that file
or replace its path/read-only permissions from the current profile. The guest
NOR contents rewind to the saved point; a later normal writable flush can
persist those rewound contents. Use separate NVRAM files for experiments where
you want to retain the newer phone data.

Reset boots the firmware again and retains phone storage; a save-state load
resumes the captured CPU/device state. Diagnostic snapshots and framebuffer
captures remain inspection artifacts and cannot be loaded as save states.

OT startup sound states retain their original sequence and musical completion
deadline. A load reconstructs the unplayed PCM tail at the saved phase. Audible
output starts with resumed execution after retiring the previous mixer owner;
a failed load leaves the original session playing. Muting does not change the
saved guest deadline or acknowledgement.

OT VOX states retain the validated native stream1 request, accepted encoded
frames, ring/cleanup ownership and board-time playback epoch. Loading rebuilds
the independent GSM-HR history and emits only the accepted unplayed PCM tail;
cancelled requests cannot restart. SDL queues and decoder pointers are excluded.
The explicit VOX transport/codec and virtual clock policies reject preceding
OT archives; persistent NOR remains usable. See
[VOX replay validation](../devices/alcatel-ot715/ot715-vox-validation.md).

## New models and validation

Every new driver needs an explicit state adapter with a bounded class allowlist,
hook reconstruction and format/version handling. Adding its device-definition
JSON alone does not establish complete state coverage.

The focused checks passed 26 cases with both external reference images,
including a fresh-process load and suspended LG tick/key callbacks followed by
matching CPU/RAM hashes after 40 quanta. Save/load reanchor the host clock;
archive processing and time away do not catch up into guest timer delivery.
The tests also restore a pending native OT frame-handler return observer.
They also cover registered callable device histories and LG's guest waiter
output address, while keeping host functions and output handles excluded.

A fresh OT post-boot state preserves the original startup sound history and
matches 500 continuation quanta with polling caching off/on, including CPU
banks, RAM/NOR, IRQ/timers, factory guards, SIM, bus history and display. Loading
that checkpoint and sending physical OK/Down/OK reaches the original SMS
submenu with three completed key-tone lifecycles. F2/F3/F4 and host rotation
were exercised on the running phone. These checks do not prove every possible
application state can resume; new model/peripheral states still need coverage.

See [host settings](device-contracts.md), [shared architecture](architecture.md)
and [phone documentation](../README.md).
