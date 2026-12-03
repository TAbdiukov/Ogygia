# Native long-End shutdown call chain

The native long-End handler starts the observed software shutdown route.
The call chain below is corroborated by the Home capture, firmware binary
and reference C. The completed native cleanup and virtual power cut are
verified separately. [Native shutdown results](virtual-rtc-power-off.md)

**CONFIRMED captured Home registration:** in the genuine
`native-home-return-20261103-202222/home-stable.ppst`, End UI code17 has
`[08027B1D,0,08052C11,0]` at `7132C+16*17`. Contact6 reaches this native code
through the already evidenced driver/UI translation. The short down handler
and long handler are different. Shutdown bytes `96A38..96A3F` are initially zero.

**CONFIRMED raw:** long handler `08052C10` reads NVRAM ID38 via `0803A6BC`,
sets `96A3D`, clears/replaces native UI state and invokes cleanup/animation
work. It registers protocol handler `08034B51` for message0A1C, then enqueues
MMI37→L4C10 message0A1B through `08035C3C`. It schedules timer22 with12000 and
callback `08054179`. Original reference C `sub_5297C`, around lines101059–128,
corroborates the same record read, flags, cleanup, message and timer structure.
Its numeric addresses differ from the unlocked image and are not substituted.

**CONFIRMED raw timeout:** `08054178` stops timer22, sets shutdown flag bytes
`96A3A/96A3B/96A3C`, and schedules5000 with callback `0803A261`.
`08009B48`, the animation callback, checks relevant flags and can also enter
that quit routine. `08052C00` records the0A1C response flag.

**CONFIRMED raw quit request:** `0803A260` performs further native cleanup,
stops timer22 and calls LCD control `08138E3C(1,0)`. It installs the09D1 response
handler and enqueues09D0, again through `08035C3C`. Original C `sub_39FCC`,
around lines78598–625, corroborates this shape. Matching family
`ShutdownApp.c` names this stage `QuitSystemOperation`, sends
`PRT_POWER_OFF_REQ` to L4C and describes the earlier animation/detach guard
timers. Family source supports the software purpose; it does not establish
this image's final power-register protocol.

The native contact drives the handler and the original queue and timer code.
Acceptance requires the observed native audio cleanup, filesystem and NVRAM
returns, protocol responses and final RTC control request. The host storage
flush is a separate condition. Physical cut timing and RTC retention remain
unknown. [Native shutdown flow](native-shutdown-progress.md) · [Durable storage](persistent-storage.md)

## Interface follow-up

Wired AT and raw UART channels have separate ownership and validation.
[Verified serial routes and limits](serial-interfaces.md)
