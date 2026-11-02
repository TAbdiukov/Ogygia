# Native key-down is waiting for audio stop

## Frozen runtime evidence

**CONFIRMED runtime:** the external complete checkpoint
`runs/cold-unlocked-playback-observer-20261103/headless-lsk-down-up-buffer-checkpoint`
contains both native contact records. Its diagnostic SHA256 is
`313ed469e6c306c7ff2c30c5c951746aac24b74cf9fee17e8b7794d57fc0faa4`.
The matching low RAM, SRAM, trace and UI observer remain external.

The host performed an explicitly internal headless contact7 down/up test. It
did not deliver a desktop or physical host-key event. The released checkpoint
has no held contacts, cached matrix `42DF0=FFFFFFFF`, and these ordinary native
ring fields:

| Field | Captured value |
| --- | --- |
| First record at `42DF8` | `00 0A`, down for mapped key10 |
| Second record at `42DFA` | `01 0A`, up for mapped key10 |
| Read/write bytes at `42E38/42E39` | `01/02` |
| MMI getter at `46510` | `080E9195` |
| MMI key continuation byte at `46343` | `00` |

Thus down has already been popped; up is still buffered. The earlier tentative
reading of the released indices as `00/02` is **DISPROVED**. The earlier held
checkpoint's `00/01` was valid at that earlier instant and must not be applied
to this later state. Likewise, the getter is now installed, so missing
driver-to-UEM delivery is **DISPROVED** for this down event.

## Native MMI call has not returned

**CONFIRMED raw and captured stack:** normal `ProcessKeyPad` at `08030DFC`
stores the supplied getter, calls it at `08030E20`, and passes an admitted
event/key to `08039304` at `08030E60`. That routine admits a first down for the
key and calls the registered preprocessing chain at `08039364`.

The actual MMI saved stack, beginning at `29244`, retains these return sites:

| Stack location | Native return | Meaning from unchanged raw instructions |
| --- | --- | --- |
| `293E8` | `08030E65` | Waiting for `08039304` to return |
| `293D0` | `08039369` | Waiting for preprocessing `08030BDC` |
| `293C0` | `08030BEF` | Waiting for registered preprocessing callback |
| `293B0` | `0800498B` | Waiting for `08004868` |
| `293A0` | `0800490D` | Waiting for `080050A0` |
| `29380` | `080050FB` | Waiting for native media service `081ECCF0` |

The inner stack continues through `081ECD61/081ED5CB` into the native queue
wait. It has not returned to `08030E64`, and consequently has not reached the
next getter call at `08030E1A`. Up being buffered is consistent with this
executed call chain. It does not establish a lost keypad interrupt, failure to
rearm notification, or filtering of the down event.

The UI observer's later key-callback count remains zero. That counter must not
be presented as evidence that the normal native MMI down path never ran.

## Concrete audio dependency

**CONFIRMED runtime and raw:** MED TCB `280AC` is sleeping within helper
`0821AE48`. Its saved stack retains `0821AE7D`, `080E90E1`, `081B5EA9` and
`0810BEC9`. The helper polls the first byte of ordinary native object `12748`
for2, sleeps2 native ticks between attempts, and retains the native bounded
assertion. The object's captured first bytes are `03 01`: state3 and an
authored stop request. Its native callback fields include:

| Offset from `12748` | Captured value |
| --- | --- |
| `14` | `0001C54C`, codec data pointer |
| `18` | `081B58D9`, native media callback |
| `20` | `0813D2F9`, native end handler |
| `24` | `0813D36D`, native command producer |

The unchanged stop routine `080E908C` writes the stop byte and calls the poll
at `080E90DC`; it does not itself supply state2 for the playing case. Native
end handler `0813D2F8` contains the real state2 stores. Command producer
`0813D36C` processes stop/end work before that end handler is valid. Writing
state2 directly would skip that work.

The original reference C corroborates this structure: `sub_E90F0` at
lines252196–252228 and `sub_21AC28` at lines574028–574042 describe the stop
request and bounded poll; `sub_13D868` at lines343484–343517 describes the
native end handler. These are supporting evidence; the unlocked raw addresses
and captured runtime state control this finding.

**CONFIRMED native registration:** RAM `FC90` contains notification19 and
`FC80` contains handler `080DCBB1`. The associated task-level handler at
`FC00` is `080DCD15`. Raw `080DCBB0` reads DSP control `5800041C`, consumes
native synth-buffer work, and signals the task-level path. Raw `080DCD14`
fills the native buffers and handles end commands. At this checkpoint the
native buffer head/tail bytes `6B63C/6B63D` are still `00/00`.

The matching family `l1audio/dspsyn.c` names these paths `DSPSYN_Tick` and
`DSPSYN_Tick_Task`; lines629–632 register the task event handler and hook
`DP_D2C_WT`. `l1audio_def.h` line692 defines that notification as19. The family
describes software purpose, not an observed DSP notification or an authorized
virtual input.

**CONFIRMED primary, raw and installed registration:** logical source31 is
DSP2-to-CPU. The captured inverse map selects physical31, whose installed
record is `(31,080E9BAD,08230CFC)` with label `L1D_DSP22CPU`. This differs
from source3 and from the keypad source. Native slave ISR `080E9BAC` reads
halfword `80320010` and inspects the DSP mailboxes at `58000004/08/0A/0C`.
Ordinary nonzero notifications from `08/0A` and the nonfatal `0C` branch call
`080F1090`, then clear the consumed mailbox using a native halfword store.
For notification19, `080F1174..080F119C` matches the registered slot, sets
ordinary native pending bit0 at `FCA8`, and activates the registered HISR.

**UNKNOWN:** which mailbox/status bit and external DSP cadence produce19.
The primary fixed-source table establishes source identity, not a mailbox
payload or a timer. The AFE's documented sample-service interrupt targets the
DSP; it is not evidence for a CPU notification19. The initial native sleep2
loop is a bounded wait, and command-budget value18 is not an established
hardware deadline. No source31 interrupt may be inferred from the key timing.

**UNKNOWN:** physical DSP execution, its notification timing and subsequent
playback/stop replies. The approved single initial playback test reply does
not establish or supply a notification stream, buffer consumption, stop
completion or audio samples. No such values, interrupts, queue writes or
state2 writes are introduced here. The keypad routing and status model remain
unchanged. A physical host-key event and a key-caused visible UI transition
remain open acceptance work.

## Validation and limits

This is a read-only comparison of the complete external released checkpoint,
unchanged unlocked binary, supplied reference C and family source. No live
CPU advancement, desktop operation or firmware mutation was performed by the
investigation. Existing keypad-route checks remain the validation for routing;
this document does not claim a new emulator behavior or completed input
milestone.
