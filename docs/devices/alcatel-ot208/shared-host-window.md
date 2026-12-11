# OT-208 shared host window

Normal OT-208 sessions use
`phoneemu.window.SharedPhoneWindow` through `ot208.shared_window`. The former
diagnostic `OT208Window` and physical-F3 probe retain their historical bindings
for reproducible evidence; they are not the normal launch interface.

## Native display and input

The host view reads the existing `LCDFrameCapture.last_frame`: the complete
128×128 native RGB image after the model has applied a native partial transfer.
It never drains frame events, reads a guessed framebuffer, draws a handset UI
or changes native capture metadata. Shared scaling and rotation affect host
presentation only. The CLI still writes the original PNG/RGB565 files and frame
metadata to an external, unique capture directory.

The unlocked logical keypad uses the
[composed native matrix/KeyInfo/factory-label map](unlocked-keypad-mapping.md).
Only contact transitions reach `machine.set_contact`; original firmware owns
matrix sampling, IRQ handling, native messages, callbacks and drawing.
Keyboard and mouse owners merge so releasing one owner cannot release another.
Menu, focus and normal close release running contacts; a stopped session drops
host latches without changing the stopped guest or its diagnostic.

The green call and red hang-up icons match the OT-756 controls. A gap half
the height of a button separates the navigation and call buttons from the
number pad.

| Host control | Unlocked phone action |
| --- | --- |
| F5 / F6 | Left / right softkey, contacts18 /24 |
| F7 / F8 | Star / Hash, contacts7 /21 |
| Enter or keypad Enter | OK, contact15 |
| Arrows | Up / Right / Down / Left, contacts16 /17 /3 /14 |
| F10 / F11 or Escape | Green call / red hang-up, contacts 8 / 6 |
| Number row | Native digit contacts |
| Numpad | Shared Phone/Original arrangement; multiply=Star, decimal=Hash |
| F2 / F3 / F4 | Shared save / select slot / load controls, never phone contacts |

The original variant retains its historical contact interpretation. These
unlocked table findings do not prove corrected original-image labels. Its
normal launch is still restricted to the logo.

The earlier F3 physical test used the historical diagnostic window. Its
rejected capture does not establish physical-key acceptance. In the normal
shared window Star is now F7; dummy-SDL tests and internal contact evidence
remain separate from real physical-key acceptance.

## Configuration and lifecycle

The **SIM** menu offers **Insert SIM** or **Eject SIM** for unlocked ALNL1
sessions with the local SIM startup profile. F9 toggles the same selection.
The phone restarts using the configured local test card or no-card profile.
The menu also contains [Why start without a SIM?](no-sim-instructions.md), including
on the locked image where insertion and ejection are disabled. The **Phone**
menu contains [Change language…](language-instructions.md). Both guides use
the scrollable text dialog and consume host input while open.

`--scale auto` is the normal shared-window default. Explicit scales from 1 to 12
are available. The [shared sizing rules](../../shared/shared-host-window.md)
enlarge the keypad at higher zoom levels and account for it in Auto.
`--host-config FILE.json|FILE.toml` and repeated `--host-set key=value`
use the common validated host preferences. Hardware policies remain in
`--config` and `--set`, including the required explicit ALNL1 unlocked profile.
Both firmware variants use native keypad input. The window silently ignores the
global `allow_any_input` preference.

```powershell
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --config profiles/ot208-unlocked.toml --window --host-set rotation=0 --output C:\captures\ot208-shared
```

**Phone → Reboot phone** and changing the SIM selection construct a fresh machine
from the same external firmware. A normal reboot keeps the selected SIM state. Both actions archive
the previous diagnostic and RAM under `sessions/<id>` and use a new frame
directory. Without an explicit storage path, runtime storage
is volatile. With [external storage](persistent-storage.md), rebooting flushes and
cold-restores the selected native NOR/virtual-record timeline; this alone does
not prove a complete second boot or changed-setting durability. The exact locked-image logo cap is reapplied
after every reboot. Its persistent window status reads “Locked: startup logo is
the support limit”; the diagnostic retains the full support-limit message.

After a milestone, work budget or diagnostic stop, the LCD and host chrome
remain available, while host keypad forwarding and guest execution stop.
This prevents late host edges from changing an already saved diagnostic.
**Reboot phone** remains usable. `--exit-on-stop` closes immediately. Ctrl+C in the
terminal closes the session with exit status 130 and retains any trap
diagnostics already written.

The phone reboots to apply SIM changes. Native AT, direct typing and
portable NVRAM operations remain unimplemented. [Raw UART endpoints](serial-interfaces.md) are available with
their stated limits. Unsupported actions report an unavailable notice and do not
modify the phone. Open ROM is unavailable in this OT-208 session: a separate
launch is required, so a selected ALNL1 package cannot silently lose its
explicit variant/configuration. The CLI attaches the model's five-slot store;
F2/F3/F4 and the Emulation menu save, select and load complete states. See
[save-state usage](save-states.md). A loaded native frame is presented directly;
only subsequently emitted transfers enter the new capture sequence.

Running saves release host sources through normal matrix transitions. If the
guest stopped while a host contact was held, its frozen provenance is retained
and saving is refused; later host releases cannot alter the recorded guest.
Rebooting or loading a state can replace that phone. Close remains available. Capture paths
cannot alias firmware, configuration or state inputs. An invalid archive leaves
the active phone unchanged; a display error after validated adoption pauses the
new phone with consistent UI/store references and an explicit notice.

## Validation

The focused shared-window/CLI/launch-policy suite passes69 checks with no
skips, using dummy SDL for UI tests and the external original image for the
existing logo regression. Test doubles are labelled as host-only evidence.
Coverage includes original and unlocked native contact maps, asymmetric native
pixels without draining captures, merged input ownership, shared shortcut
separation, stopped-state preservation, Reset/capture generations and host
configuration precedence. These checks are not physical keyboard acceptance.

A real original-image CLI launch using `--window --scale 1 --exit-on-stop` and
the dummy SDL driver rendered the native logo, then stopped at081A3010. The
external run `shared-window-original-logo-20261103` has diagnostic SHA256
`ec7d533f0250a6ccb89a97efaf8812fcbdcb04cb5e213ef300367d08a0a894e0`.
Its first RGB565 frame retains SHA256
`00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885`.
No visible desktop window or operating-system input was automated.

The subsequent launcher/window/state-control group passes90 checks with zero
skips. The normal, visible shared-window run
`shared-ui-normal-warm-20261103` then loads the genuine standby archive and
accepts the user's on-screen Star button. Native code18 dispatches through
08027EC1, followed by the editor's replay through08065C6D. Frame19 visibly
contains `*`; native RAM, RGB565 and PNG agree. The user confirms the glyph and
closes normally; result is `window_closed` with no error. Diagnostic SHA256:
`e60be10c829e739ae1763846c1bebe897493341449638844d6c79695283a297d`.
Three configured capture regressions pass with zero skips using
`OT208_SHARED_UI_RUN`.

This confirms the clickable host keypad path. The run has zero raw keyboard
scancode records, so keyboard acceptance remains open. Later contacts enter
the native ring but produce no additional MMI dispatch; they wait behind the
second audio stop. Neither more successful keys nor general audio completion
is inferred from those queued events.

## Native Home return preview — 2026-11-03

The genuine `native-home-return-20261103-202222` archives now pass five
configured headless shared-window checks with zero skips. Both
`home-return.ppst` (SHA256
`b55d8201d4e2673861d946db7e07161f87db08c9454aa16a3e860ab185356cda`)
and `home-stable.ppst` (SHA256
`5b4a1f139b0d2fc8e650700834d67fedd16c95551a9624c42e69056f544c46af`)
load through the normal complete-state loader with the full current unlocked
profile. The existing 128×128 native Home frame is shown by the shared window
at2× scale; every displayed LCD pixel matches nearest-neighbor scaling of
`LCDFrame.rgb`. The native canvas retains RGB565 SHA256
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`.

Synthetic SDL F2/F4 events exercise only the normal host save/load actions and
five-slot store. Complete machine fingerprints agree after save, normal load
and window rebinding, including CPU/memory/NOR/clocks, spent finite inputs
1/7/2/7/2/7/2, both cycle3 power outputs, all8208 receive words and2740 pending
DSP requests. The early Home archive preserves its actual key ring5/6;
the later stable archive preserves6/6. The UI does not consume that pending
native record on the guest's behalf.

The tests forbid firmware execution, contact publication and frame draining.
Stopped preview, presentation and close leave the guest fingerprint unchanged.
Only the dummy SDL driver runs: this validates native Home presentation and
complete host state controls, without a visible desktop window, operating-system
input, another native key or a physical-key acceptance claim.

## Native TEST SIM standby preview — 2026-11-04

The normal CLI/shared window also accepts the complete
[SIM-present Idle archive](sim-native-standby.md), using its exact historical
settings JSON and external firmware. The external run is
`canonical-sim-shared-cli-20261104-122600`. It uses `--window --mute --scale 1
--max-quanta 1 --exit-on-stop`, normal `--load-state`/`--save-state`, and dummy
SDL video/audio. A host-only presentation observer saves offscreen surfaces;
no event, key, contact, cursor or operating-system input is injected.

All three presented LCD crops match the native128×128 RGB and RAM exactly,
including Searching, Radio and **Dir.** The original inspection PNG has the
same RGB SHA256f2dc9f…8922e. This corrects the earlier Menu transcription;
it supplies no new handler semantic. The host keypad and SIM indicator use
the normal shared interface, with live card insertion still unavailable.

One requested quantum returns normally through native IDLE after311 admitted
instructions, CPU206862495→206862806 and device334968224→334988224. No extra
100000 instructions are forced to fill the request. Exit2 is the documented
`budget_exhausted` result, with no error. Frame51, all139 card/DMA transactions,
8208 spent virtual words,2740 pending DSP requests, one initial playback reply,
zero WT/keytone inputs, two boot edges and zero native keys remain intact.

The ordinary `resumed.ppst` SHA256 is
`1868e4a815513b741a86b3056d875ae60c16ca2cd43b6f531db6c731b99e168b`.
Normal reload/save preserves its complete109058-object graph, CPU/memory/blobs
and clocks, fingerprintdfd0d678…13fda; the roundtrip archive SHA256 is
`db187e6094624efe4b311503030484c6b0c42b820fee08d3b8c17dee6a5971fb`.
This is one passing executable external acceptance case in71.98seconds, with
unchanged source/input hashes. It establishes normal shared presentation and
resumption, without a SIM-present key transition or physical-key claim.
