# Native sound volume refresh

## Reproduced boundary

External KK188451 SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`
at source `aab0b20` stops in **OK → My setup → Sounds** with:

```text
OT715 sound resource1700 update requires its exact native1918 mode11 index-zero caller
```

A fresh reset with a copy of the user's saved NOR, SIM inserted, default factory
HLE and elapsed timing reproduces the exact failure. The native retained
selection is Hummel, catalogue index31; the failure precedes new preview
resource reads. The original inputs and protected firmware remain unchanged.
The failure occurs at guest17080 (9.853846 modeled seconds), approximately
28.044 host seconds after the diagnostic run's origin. This measures the
particular input/run, not the ARM clock or a benchmark of complete startup.

## Original producer and correction

All addresses/event identifiers below are hexadecimal. **CONFIRMED from raw
instructions and runtime:** native volume event190F carries `(0,6,3)` through
`03C04D42`. The handler caches its two levels at0307EC04, checks current
selector3, active group0 and format1, then computes primary6+1=column7.
Its call `03C04DF2 → 03C02ED4` saves return03C04DF7. The calibration routine
requests resource1700 through03C21880 and the original getter03C215BC.

The former guard admitted only the **different** event1918/key-tone refresh
caller03C045C7 and column0. It also read the packet from that caller's stack
layout. The190F packet is at getterSP+30, while the former SP+38 location is
the ROM entity descriptor in this producer. This was an emulator admission
error, not a missing melody file or corrupt native allocation.

`SoundResourceGuard` now distinguishes the exact190F caller. It binds the
sound task19A0, original parent stack, event/payload, entity-table control and
current packet, non-ramping format1/state3/group0, cached volume and current
mode11. It reuses the existing provisional eleven-byte zero calibration row;
no new calibration values or universal success response are introduced.

The original continuation first reads signed column7 at03C02EF2. **CONFIRMED:**
when0307EBA5.bit3 is set, it then reads column8 at03C02F6C; otherwise it reads
column10 at03C02F72. The reproduced flags8A choose8. The previously absent
column8 observer is added, with exact ordered column and instruction checks.
The native flag packing, signed parameter producer03C029E2, queue copy,
enqueue return and delayed0243/E100 transport execute unchanged.

This property update precedes the next1905 descriptor and can apply while a
startup mode remains retained. Requiring an active new melody descriptor
would create a false prerequisite. Likewise it must not acquire supersession
ownership from an unrelated historical key tone. Its token has no key
generation; the existing1918 ownership checks remain intact. A full native
queue still fails and grants no later transport authorization.

## Saved state and diagnostics

Complete states retain the exact candidate/read plan, copied parameter slots
and one-use completion tokens. Restoration validates their structure, legal
RAM/alignment, column order and ownership before replacing the playing phone.
Both old six-field1918 candidates and the new explicit190F candidate shape
are supported. New hooks/code checks come from the running implementation,
not a weaker old saved code cache. Factory layout, NOR policy and archive
identity are unchanged by this correction.

`scripts/trace_ot715_ringtone_preview.py` has passive observers for the volume,
cancel and same-mode start callers, shared row reads and both limit branches.
It reports registers, stack, event packet, mode, volume and format. Its selected
entry reader uses the original retained user-view stack, since transient UI
dispatch globals can point at another controller while the menu is visible.

Private reproduction, original disassembly and before/after captures are under
`artifacts/devices/alcatel-ot715/sound-update-20261006/` and
`artifacts/devices/alcatel-ot715/resource1700-update-20261006/`; captures,
external images and user NOR are excluded from commits.

## Remaining boundaries

The exact copied-NOR elapsed run now passes its190F update, repeated selection
and C without a trap. Longer guest-time dwells still produce no preview PCM:
the original API queues1905, but its sound consumer/file parser is not reached.
Startup setup also has no DATA in that run. This is a separate upstream
dispatch/lifecycle boundary, not evidence of a working audible preview or a
mixer failure. It is not bypassed with readiness flags or synthetic completion.

A retained silent Sounds checkpoint with final source isolates the gate:
native1906 reaches03C04292 at17104, its format1 branch calls03C03492(1) and
queues driver event2A08 through03CD9140/03CD91B6. It stores0307EB9B=7;
03C02C3C installs event-set1004 at17112, disabling group6's bit0 and routes
101E/1020. Original1905 is successfully queued at17112 and the API returns0
at17120, but03C041E6 is not reached through45231. Neither completion03C043B2
nor event-set1005 restoration03C043A2 is observed. The exact next discriminator
is2A08 ownership/dequeue and the original driver action/completion producer;
it is not permission to fabricate that completion. This replay preserves
protected bytes and has no resource1700 trap, with zero generated PCM.

A bounded raw-code follow-up resolves the other end of that request:
03CD9100 uses03C41510 to resolve logical recipient2000, retaining handle28
and pool/ROM descriptor03C4595C at03098740 in this checkpoint. Original
03C03492(1) allocates16 bytes and sets event2A08 at packet+0C, the sender
halfword loaded from0307EC16 at+8 and recipient handle28 at+0A. Publication
is03CD91B6 →03C41610 → copied Thumb0000A8B6; it
does not itself complete the request. The current queue timeline does not
observe that recipient's dequeue/driver entry, so it cannot distinguish a
queue-routing failure from a later driver state-machine wait. The recipient
control0306CADC belongs to task1B20/group0, distinct from sound task19A0/group6;
its group record0306D194 references logical descriptor03C45C4C. The next
dispatch probe is00009950, conditioned on task1B20 and the same2A08 packet,
recording selected callbackr0. A STOP-like
03CD8688 handler checks03098715, cancels action7 and rearms action6, but
its exact association with2A08 is not yet verified. These are next tracing
points, not authorization for an invented response.

An independent elapsed current-layout IAL checkpoint trial plays Bipbip,
Ring2 and Ring3, then switches to Alert.SEQ. It produces253363 PCM frames and24
host submissions without audio errors, passes three IAL cancellations and the
SEQ DATA/STOP/RELEASE/cleanup lifecycle, and preserves guest state across
active-note, streaming and pending-playback save/load.

A final fresh copied-NOR reset with additional queue probes produces startup,
Hummel and Schubert audio:1338655 PCM frames, three host submissions, two native
SEQ streams and184 DATA transfers. That heavier elapsed observation changes
startup ordering: startup now completes before the menu, so the retained-mode
190F update is not reached. It is positive playback evidence on final source,
but does not erase the earlier queued-without-consumer result. Instrumentation
overhead can affect host-time-driven execution; deterministic passivity tests
prove no direct guest writes, not identical elapsed scheduling.

Other original03C02ED4 callers, mode25 volume refresh, ramping170F and
same-mode SEQ return03C03C33 remain separately guarded: derived control flow
alone does not authorize an unobserved runtime form. Supported VOX now has an
independently established [GSM-HR decoder and separate native ownership](ot715-vox-playback.md).
Original DSP instruments, physical output calibration and melody launch timing
remain unresolved as recorded in the [preview evidence](ot715-ringtone-previews.md).

## Validation

Focused checks execute the original190F primary+1 calculation, resource getter,
both signed-load branches, flag packing, successful/full native queues and
completion. Negative cases reject wrong event, task, owner, mode, volume,
ramp state and producer. Saved-state checks cover legacy/new candidates,
malformed tokens and failure without retiring the current mixer. The final
targeted state/update/probe/tone selection passes178 checks; the original
resource suite separately passes72. An earlier expanded selection had two
diagnostic expectations from an in-progress probe edit; the current21 probe
checks pass. These separate runs are not aggregated into one full-suite result.

The final uninterrupted full suite passes6248 tests, skips27 and fails0 in
1712.29 seconds, using normal Python and both external firmware paths. Skipped
checks are not counted as passes. All155 production/config and291 test/tool
fingerprints match before/after this run; the full log and run metadata are
under the shared publication evidence directory below. A trailing empty line
in one new test was removed after that run; its four original-instruction
cases were rerun with the external firmware and passed.

Final-source native Killer Expo initialisation, update/render and the physical
6/4/2/8/5 controls pass, including nine paired movement/save-load comparisons
and disabled joystick fallback. Physical Tools → Settings → Languages → English,
confirmation and C produce original622B=01/6205=04 writes with delayed NOR
completion. A separate fresh process starts at PC/time zero using only saved
NOR deltas and recovers English through the original getter/menu path. All
three runs preserve protected code/resources and retain the unchanged startup
PCM. Evidence is `sound-volume-milestones-20261006/summary.json` under the
device's private artefact directory.

Both `scripts/build.ps1 debug` and `scripts/build.ps1 release` pass and install
to the usual `dist/w5200emu-debug` and `dist/w5200emu-release` folders. Staged
and installed runtime self-tests pass. Eight bounded package smokes cover both
builds, OT SIM/no-SIM reset and LG interactive/audio/AT paths. OT startup remains
67294 PCM frames with WAV SHA256
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`.
Package audits compare all144 bundled Python modules to current source,
support files to the checkout, and stage to installation. Installation
preserved existing user data and ten external inputs. A subsequent separate
native application run exited normally and updated six files in the installed
Release `latest/` capture/NOR directory; the final audit retains those current
files and records their hashes separately from the installation baseline.
External inputs and all other protected user files remain unchanged.
Package/build/preservation evidence
is under `artifacts/shared/sound-volume-publication-20261006/`.
