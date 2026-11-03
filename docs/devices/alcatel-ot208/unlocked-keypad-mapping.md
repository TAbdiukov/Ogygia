# Unlocked keypad mapping and first headless native transition

## Native table composition

**CONFIRMED raw and captured RAM:** the external ALNL1 image has SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The executed map pointer42DD8 is0823C1E8. Its35 byte entries map matrix
contacts to driver codes, not directly to MMI UI codes.

Unlocked08039304 calculates `082535CC+8*driver_code`;0803935C loads the UI
code from row+2 into the event. Each row starts with its driver code. Thus
row0825361C is `(000A,0012,000B,020A)`: driver10 becomes UI18.

Factory test label pointers at0827650C select the21 ASCII labels beginning
0825604C. Their corresponding H16 UI-code array is at082561BC:

`10,12,11,14,20,15,16,13,17,1,2,3,4,5,6,7,8,9,18,0,19`.

Labels are `LSK,Up,RSK,LF,OK,RT,Snd,Dn,End,1..9,*,0,#`. Combining these
labels with KeyInfo and the matrix map gives:

| UI label | UI code | Driver code | Contact |
| --- | ---: | ---: | ---: |
| LSK | 10 | 20 | 18 |
| RSK | 11 | 21 | 24 |
| Up | 12 | 14 | 16 |
| Down | 13 | 15 | 3 |
| Left | 14 | 16 | 14 |
| Right | 15 | 17 | 17 |
| Send | 16 | 22 | 8 |
| End | 17 | 23 | 6; aliases13,20,27,34 |
| Star | 18 | 10 | 7 |
| Hash | 19 | 11 | 21 |
| OK | 20 | 18 | 15 |
| 0 | 0 | 0 | 0 |
| 1 | 1 | 1 | 11 |
| 2 | 2 | 2 | 4 |
| 3 | 3 | 3 | 25 |
| 4 | 4 | 4 | 10 |
| 5 | 5 | 5 | 1 |
| 6 | 6 | 6 | 22 |
| 7 | 7 | 7 | 9 |
| 8 | 8 | 8 | 2 |
| 9 | 9 | 9 | 23 |

Unsupported matrix entries remainFE. The host does not fill a guest keymap
or bypass conversion. Contact6, already used by native boot-power evidence,
is the selected End alias. Physical wiring/debounce remain separately unknown.

## Executed Star route and screen identity

**CONFIRMED runtime:** complete external capture
`cold-unlocked-wt-stop-observer-20261103/headless-native-key-first-changed-frame-checkpoint`
has diagnostic SHA256
`336bb471e48d59c86b13f8b7cb00ee3b22841aa526e3045730ad2d97a03c6a9b0`.
It retains internal contact7 down/up, native ring records00/0A and01/0A,
read/write indices2/2, no held contacts and one native UI callback:
UI18,kind1,handler08027EC1 at CPU195393952.

Frame15 at CPU196215293 differs from the prior no-SIM image by1543 pixels.
Its native RGB565 SHA256 is
`87d98b282efd605e5613fc0da526cfcc5d7960fd8d82bdd89ff8463304da8450`.
The native screen fields712C6/712C8 are36ED. The image shows an empty
number-entry editor, cursor and Dutch Save/Back softkeys, rather than Options.

Raw08027EC0 matches supporting reference C `sub_27DB4`, not the C function
at the same numeric offset. It calls0800DA9C, matching `sub_D990` near
lines38531–38574. That routine enters screen14061/36ED, draws a category with
31-character buffer735C and softkey IDs667E/662B, then replays the saved
triggering key as kind0. At frame15, saved key7352 is18 and735C is still empty;
the category's first draw precedes that replay.

The new editor's UI18/down callback slot7144C contains08065C6D. Native
08065C74 loads character2A and calls08065A58, independently confirming Star.
The subsequent live continuation reached the native replay and rendered `*`;
that later observation does not turn this internal test into physical host-key
acceptance. The earlier startup-melody and keytone inputs retain their separate
approved limits; correcting host labels adds no DSP response or guest event.

## Host change and validation

Normal launches now use the [shared phone window](shared-host-window.md):
F5/F6 are softkeys, F7/F8 are Star/Hash, F10/F11 are Send/End, and F2–F4 are
reserved for host save-state controls. The native contact table above is unchanged.

The historical `OT208Window(...,variant='alnl1-unlocked')` selects these contacts. F1/F2 are
LSK/RSK, Return/keypad Enter are OK, arrows match all four native directions,
Escape is End, F3 is Star and F4 is Hash. The21 visible buttons include Send
and all digits. Keyboard and mouse owners still merge per contact; repeat,
focus loss, close and release handling remain covered.

The default `variant='original'` preserves the historical original layout.
Locked-image launches remain logo-limited; this change does not claim its
historical labels are corrected. A separate variant proof is required before
changing them.

64 window checks pass with zero skips, including an external-image test that
reconstructs every unlocked button through the three tables. SDL uses the
dummy video/audio drivers. No desktop, cursor, OS key, synthetic guest message,
manual interrupt mask or live firmware input is used by those tests. No actual
physical host-key/UI-transition acceptance is claimed.
