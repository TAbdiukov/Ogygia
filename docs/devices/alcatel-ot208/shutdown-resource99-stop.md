# Feeling_Off native stop and cleanup

2026-11-04. This supersedes the earlier strict stop after the separate
[Feeling_Off start and queued FF](shutdown-audio-queued-ff.md). It does not
establish final power-off, physical DSP operation or a new host-input milestone.

**CONFIRMED runtime:** the unlocked image reaches its own playing-stop producer
for resource `99` (`Feeling_Off_mid`, external ROM `0828AC8E/0355`). The actual
player parameter is `1C9EC=[0828AC8E,0355,1]`, its parser cursor is `0828ACED`,
and all sixteen channel pointers are NULL. Retired MED packet `127D8` and local
parameter `10E68` are no longer source authority. The new native caller has
SP `27FF4` and saved returns `081B5EA9/0810BEC9/0810BDBB`; it is distinct from
the earlier Wood keytone and shutdown callers.

The unchanged table branch at `080E90C4` reaches byte store `080E90CE`
(`12749=1`) and commit `080E90D0`. A separate actor continuously observes all
three stages. Start-request and programming-request hashes are sealed at the
actual pre-instruction, checked again at store/commit and retained in archives.
There is no held-flag bootstrap or later reconstruction of source identity.

The supplied C's `sub_21AC28` (lines 574028–574043) corroborates waiting for
native object state2 with `Sleep(2)` and assertion2019 on timeout. Its function
offsets differ from the executable. Raw CPU instructions and the actual player,
caller and callbacks determine the executable guards; the C is not compiled.

`shutdown_wt_stop_policy='strict'` remains intrinsic and shipped-profile default.
The explicitly selected `virtual-feeling-off-stop` policy supplies one separate
finite sequence: seven WT19 notifications through native CIRQ31, with six
control2 events followed by control0. The exact ISR/HISR/task consumes six H16
test words per event, 42 total. These are deliberate virtual mailbox/control
inputs, not recovered DSP measurements or physical completion. The preceding
twelve stop budgets and twelve completed start histories are retained; the
unused Wood tone12 controller is not reset or credited.

**CONFIRMED selected-policy execution:**
`runs/native-shutdown-resource99-stop-20261104-031100` was made from a coherent
pre-producer archive using an immutable source copy. It records no source
changes, guest patches, contacts or history reconstruction. Fresh store/commit
at device ticks `541043051/541043052` led to exactly seven events, native
enqueue/dequeue `25→26`, CPU VBI `0839`, and the real end-handler's object
state2. At CPU `216868429`, device `541229261`, execution was stopped before
the next essential analog read at `080D8EE8`.

The intervening `5800037E` clear is CPU-only confinement. It reuses the exact
nine-instruction same-word mask3 store and register/flag clobber proof under the
new serial13 request. Both Board and global store observations are required;
the appended SHERIF clear counter becomes10. The representative is0, known
mask3 and unknown mask`FFFC`; upper fourteen bits remain unknown and an
ordinary subsequent full read is diagnostic. No DSP result or extra reply is
supplied by this clear.

Older source validation uses detached historical views only after the new
actor proves its actual byte1/producer-clear0/control3 transitions. Actual old
snapshots, request hashes, input records and budgets remain unchanged. Late
source replacement, malformed typed receipts and unproved rewrites reject.

V37 archives require the separate stop and CPU-clear roots and the sealed
source fields. An exact older V36 configuration can add only fresh unissued
actors under the strict new policy. A selected new policy cannot silently load
an older configuration identity.

**Remaining boundary:** `80500208` still has CPU-authored low controls`1F`, with
upper eleven bits unknown. Its nonzero path may be provable without a new
virtual zero; it remains diagnostic until that distinct caller/convergence
proof is installed. The passive final-shutdown observer has no storage-return
or final RTC-command receipts at this point. Audio state2, a blank display and
queue drainage do not establish final native shutdown.

Validation uses the external image and genuine pre-producer state. Component
tests execute the unchanged native producer and all seven ISR/HISR/task events;
their isolated IRQ-bank/timing metadata is explicitly labelled as a virtual
fixture. Installed Machine tests additionally exercise actual routing, full
archive roundtrips, old-history preservation and corrupt/missing receipt
rejection. No firmware or runtime archive is included in the repository.
