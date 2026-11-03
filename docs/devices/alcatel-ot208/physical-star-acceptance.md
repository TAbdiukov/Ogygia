# Physical host-key acceptance

The internal headless Star route now passes from a fresh reset with the normal
unlocked profile: native no-SIM standby changes to the number editor and visibly
renders `*`. The final source manifest confirms no class upgrades, guest patches,
reused NVRAM or source changes during the run. See
[native transition evidence](native-star-ui-transition.md).

The normal shared window's on-screen Star button also reaches that native
editor, confirmed by the user and matching native RAM/PNG evidence. Physical
keyboard acceptance remains pending: neither this clickable contact nor the
internal probe proves physical scancode delivery.
No cursor, focus or OS key automation is used to perform the remaining test.

## Unified-window procedure

Normal launches now use the [shared host UI](shared-host-window.md).
**F7** is Star; **F3** selects the save-state slot. Resume a compatible genuine
no-SIM archive to avoid repeating the full bootstrap:

```powershell
$env:PYTHONPATH = 'src'
$starCapture = "$env:LOCALAPPDATA\w5200emu\ot208\runs\shared-key-$(Get-Date -Format yyyyMMdd-HHmmss)"
.\.venv\Scripts\python.exe -m ot208 `
  "C:\Users\Tim\Downloads\208FW\OT208_ALNL1_Unlocked" `
  --config profiles\ot208-unlocked.toml --load-state C:\captures\ot208\standby.ppst `
  --window --trace key,lcd,input,assertion --output $starCapture
```

After the restored native “Plaats SIM” appears, select the title bar and press
the physical keyboard's F7 once. The expected native result is the number
editor with `*`. Close normally after checking it. Its keyboard record must
precede a fresh contact7 delivery, the actual native dispatcher and the visible
frame; a mouse-owned contact or an event after a diagnostic stop cannot supply
keyboard acceptance. See [save-state scope](save-states.md) for archive coverage
and compatibility requirements. The second playing-stop boundary remains
unsupported for subsequent interaction.

## Shared-window manual results

The strict shared-F7 attempt `shared-ui-physical-star-20261103` is rejected:
a mouse-owned `Virtual:*` arrives before any physical keyboard record. The
probe stops at standby194,613,970 admissions with no native key callback.
The user's report that F7 changed nothing is consistent with that stopped
capture. It does not establish a broken firmware Star mapping.

The subsequent normal, unfiltered shared-window run
`shared-ui-normal-warm-20261103` accepts the user's actual on-screen Star
button. The user confirms `*` and closes the window normally. Contact7 down/up
precedes native dispatch, editor replay and native frame19. RAM, raw framebuffer
and PNG match; result is `window_closed` without error. Three configured
capture checks pass without skips. Diagnostic SHA256:
`e60be10c829e739ae1763846c1bebe897493341449638844d6c79695283a297d`.
It contains zero raw keyboard events, so this is accepted **host-button**
evidence and physical keyboard acceptance stays open. Later contacts remain
queued behind the next audio stop. No cursor, focus or OS-key automation was
performed for either run. See [the native chronology](native-star-ui-transition.md#shared-window-and-warm-state-acceptance).

## Historical dedicated F3 probe

The following standalone probe retains its legacy diagnostic window and F3
binding. It is distinct from normal unified-window launches above.

The fully traced cold validation took 508.5 seconds, about 8m29, in the recorded
development environment. Actual launch time varies; wait for the native screen
instead of using that duration as a deadline.

From `C:\Projects\w5200emu`, start the bounded physical-key probe with a fresh
external capture directory:

```powershell
$starCapture = "$env:LOCALAPPDATA\w5200emu\ot208\runs\physical-star-causal-$(Get-Date -Format yyyyMMdd-HHmmss)"
.\.venv\Scripts\python.exe scripts\probe_ot208_physical_star.py `
  "C:\Users\Tim\Downloads\208FW\OT208_ALNL1_Unlocked" `
  --output $starCapture
```

Wait for the native no-SIM screen, “Plaats SIM”, and the explicit Ready message.
Select the emulator's title bar yourself, hold physical **F3** for about one
second, then release once. The unlocked mapping makes F3 Star/contact7. This
probe admits only that keyboard contact; on-screen keypad actions cannot supply
its keyboard proof. The expected native result is number-entry screen36ED with
`*` and Save/Delete softkeys.

The probe pauses automatically at the committed native glyph frame. If F3 is
still held, it waits for the real keyup without advancing guest execution.
It then saves matching diagnostics, RAM, frames, trace and source hashes.
Close the frozen window normally after checking the result. A release IRQ may
remain pending; this test does not claim the firmware processed physical keyup.
The editor's kind0 callback is its own replay of the triggering key.

This is a test milestone stop, not a new audio reply or an assertion bypass.
The normal unlocked profile and all finite input limits are unchanged. The
later [second playing-stop timeout](second-playing-stop-timeout-evidence.md)
remains unsupported. No cursor, focus or OS-key automation is used.

The verified internal run is stored outside the repository at
`runs/source-cold-native-star-final-20261103`. Its diagnostic SHA256 is
`3004dc142cea0a4a076e3d8c61bef55200bf040327b06b23085f0611cdf130e8`;
its result is `headless_native_star_visible`, with native buffer735C beginning
UTF-16 `2A 00 00 00` and screen36ED. This is the expected firmware outcome,
not a substitute for the real F3 records below.

Acceptance needs the user's physical action plus the resulting records:

- Host-scancode trace contains the real F3 press/release and contact7 edges.
- Native dispatcher executes code18 through the registered firmware handler;
  editor-generated replay is distinguished from host edges.
- Native screen changes36E5→36ED and its ordinary text buffer contains `*`.
- The original LCD frame changes and visibly renders the character.

The earlier normal-window attempt `physical-star-20261103-131613` renders the
glyph and has user confirmation, but does not pass physical F3 causation:
its first contact7 has no keyboard-scancode predecessor, and the actual F3
events arrive only after the firmware assertion. The preserved trace is a
negative regression for the bounded probe; late F3 cannot claim that earlier
native dispatch or frame. See [the recorded chronology](native-star-ui-transition.md#window-contact-confirmation-and-rejected-late-f3-correlation).

Use the selected compatibility profile and preserve the separate finite audio
input limits. This test establishes one key-caused transition; later audio
operations, SIM-present Home and arbitrary continued interaction have their
own unsupported boundaries. Firmware remains external and unchanged, and
the current commit hold remains in force.

## Probe validation

The standalone probe compiles and its command help runs without constructing a
window or emulator. Its29 focused offline checks pass with zero skips when
`OT208_PHYSICAL_STAR_RUN` selects the preserved late-F3 capture above. Positive
trace/observer fixtures are explicitly synthetic unit evidence; they do not
establish physical keyboard acceptance.

The checks cover fresh host/contact causality, the real post-assertion negative
recording, missing/repeated/held/wrong input, mouse ownership overlap, ignoring
all forwarding after freeze, glyph-before-keyup capture, source-manifest coverage
and status redraws that do not recreate the window or change focus. Independent
review found no guest patch, internal input injector, model upgrade or hardware
input expansion in this probe. Tested script SHA256 is
`96ad2143faa92a01863f21915e749ed1781595ab04ddf21f17614a6a7703bd49`.

The normal-profile live validation `physical-star-causal-20261103-134328` is a
separate reset run and is **rejected** for physical-key acceptance. It reaches
the verified no-SIM boundary, but a non-F3 owner invalidates the test before any
keyboard-down/contact forwarding. The diagnostic retains frame14 at standby,
zero native callbacks and only the two boot-power edges. The user's reported
glyph is preserved as an observation but cannot replace these capture facts.
Start/end source hashes match; no state or input is fabricated to repair it.
Diagnostic SHA256 is
`9d1b8a469246a88fd3de0797927837b7635fc43de83c54e1e7d4d911ad6179d0`.
