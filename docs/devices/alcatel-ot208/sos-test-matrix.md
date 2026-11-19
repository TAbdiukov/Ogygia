# Native virtual SOS test matrix

The requested scope covers both meanings of hands-free: the firmware's
speakerphone control and a connected wired headset. Each call route must use
native keys, screens, messages and cleanup. These are local emulator tests.
HLE caller access remains default-allow; device data and request histories
still require evidence.

| SIM | Wired headset | Speakerphone off | Speakerphone on |
| --- | --- | --- | --- |
| Absent | Disconnected | Verified native UI, Cancel and return to Home. Connection and speech open. | Verified native speakerphone toggle, Cancel and return to Home. Connection and speech open. |
| Absent | Connected | Verified native outgoing UI, Cancel and return to wired Home. Connection and speech open. | Verified native speakerphone confirmation, Cancel and wired Home return. Connection and speech open. |
| Local TEST SIM | Disconnected | Native Send and outgoing SOS screen. Firmware reports “Unable to connect!” | Speakerphone softkey present. The connection failure precedes its callback. |
| Local TEST SIM | Connected | Native outgoing SOS with the wired icon and released keys. Firmware reports “Unable to connect!” | The corrected Handsf. and Cancel inputs queue before the native failure frame. Neither outgoing callback runs before that frame. |

Accept each cell only after the native outgoing SOS screen, applicable audio
route/control, released key and native cancellation/return have been captured.
Record any explicitly virtual call peer separately from physical network or
audio accuracy. A confirmation prompt or a completed sound-stop sequence does
not establish an accepted outgoing call.

## Confirmed starting points

- The [speakerphone-off NoSIM cycle](no-sim-speaker-off-cancel.md) now has
  native outgoing/Cancel UI, route0 and exact NoSIM Home reentry with all
  contacts released and ring26/26. The predicted new profile0 copy did not
  occur, so no model extension was made for it. Connection/speech remain
  separate from this local UI/control result.
- The accepted [SIM Star](native-sim-star-transition.md) already has its key
  release drained. A100000-admission no-contact continuation preserves it.
- Native no-SIM RSK reaches “Alarmnummer bellen?” with Ja/Nee, screen36EE.
  Firmware supplies112 in its own number buffer. The queued prompt tone must
  run before the queued Yes callback; see [SOS evidence](no-sim-sos-call.md).
- Continued unchanged no-SIM execution now renders “Alarmnummer” with
  Handsf./Annul. controls (native screen2722, frame59). A native LSK press
  and release then displays “Luidspreker is aan” (screen272F, frame63).
  Native RSK then displays “Oproep geannuleerd” (screen272E, frame68), with
  both08E7 cancellation messages and native08E8 replies captured. These
  confirm outgoing, speakerphone and cancellation UI. Native cleanup then
  restores the Home frame, softkey handlers and drained key ring with route
  and speakerphone selectors at zero. See
  [speakerphone cancellation and Home return](no-sim-speaker-on-cancel.md).
- The SIM lane's [second stop](second-wt-registered-stop.md) follows the actual
  player127D8 and completes seven notifications/42 inputs. Subsequent cleanup
  must retain that identity and the original native storage history.
- Its later native Clear release now returns the original display to
  [Searching/Radio/Dir.](native-sim-clear-idle-transition.md), with the ring
  drained and card history preserved. The [first1](native-sim-first-one-transition.md)
  now displays its native glyph with DOWN/UP handled and the ring drained6/6.
  Its [second1](native-sim-second-one-transition.md) now renders native`11`,
  with ring8/8 drained, all10 edges released,9 callbacks and139 card/DMA
  commands preserved. The next saved release now drains and the
  [native editor displays `112`](native-sim-112-release.md). Native Send now
  opens the [outgoing emergency screen](native-sim-sos-outgoing.md).

## Accessory and audio evidence

The connected-headset route is a virtual stable input to EINT0. The first native
interrupt starts software debounce, masks and acknowledges it. Its native
50-tick timer callback later changes the debounce record and unmasks the source;
this must qualify the still-held input before the native deferred AUX callback.
The earlier one-pulse prototype acknowledged the first stage and never reached
AUX. That hypothesis is disproved and its captures are preserved. The explicit
one-conversion raw400 accessory policy now reaches the native EARPHONE2
classifier and the visible “Earphone plugged in!” popup. This is a virtual
sensor input established separately from interrupt mapping. Headset audio
remains open. See
[accessory ADC](headset-adc-input.md) and
[native route outputs](headset-route-analog-ff.md).
An independent no-SIM branch now renders native **“Headset aangesloten!”**
after one plug action, real Bias20/20/0, one ADC400 conversion/getter and
the two captured native FF outputs. It adds no key contact. Its subsequent
native VoiceOn callback,24h/13h outputs and popup timeout now return to stable
NoSIM Home with the headset icon, native Home/SOS handlers and released ring6/6.
See [wired NoSIM Home and VoiceOn ancestry](headset-voice-dac-context.md).
The [wired NoSIM SOS replay](no-sim-wired-sos-midi-stop.md) finishes the
MIDI stop and fresh keypad tone with VoiceOn active. The native confirmation
contains `112`, and both SOS key edges have drained. The subsequent Yes
release runs through a separate audio request and reaches the native
outgoing call screen with the headset icon.
Cancel returns to wired Home from both the speakerphone-off and
speakerphone-on variants. The second path runs the native profile 2 copy and
restores profile 1. The [TEST SIM editor replay](native-sim-sos-outgoing.md)
also recognizes one wired plug, preserving `112` and all card transfers.
The wired replay consumes Send-up, preserves the active route and reaches the
ordinary SIM driver for the call.

The no-SIM prompt's queued ToneOn can overlap a MIDI stop. Preserve the native
queue consumer, flags and AM state updates. The first VAFEON store is an actual
MCU request, with no engine samples or8kHz interrupt supplied. Its next unknown
SHERIF word is confined to an OR1 echo; any supported publication must retain
the upper15 bits as unknown and prove disposal of both affected CPU registers.

Detailed records are [pending ToneOn](wt-stop-pending-native-tone.md),
[voice request](voice-afe-requests.md) and [headset transport](virtual-headset.md).
The binary and native runtime take precedence over family C or OT-756 routing
conventions. The native speakerphone state writes and confirmation are observed
in this image; physical routing, samples and the full cell acceptance remain open.
