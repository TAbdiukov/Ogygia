# Native TEST SIM digit-2 release and 112

**CONFIRMED.** The saved virtual SIM state already contains a released
contact 4 and a pending key-up in the native ring at 9/10. Starting before
the analog cleanup, the firmware finishes the fifth shutdown and clears
the two documented low bits in `80500208`. Both stores are halfwords.
The retained register changes from known low bits `1F` to `1C` with mask
`001F`. The remaining eleven bits of the physical readback are **UNKNOWN**.

The following playback opens the same native MED call as the preceding
request and takes ownership of its own packet. The raw frame matches the
previous request while the packet's ordinary identifier advances from 5 to
6. The allocation is reused, so the model binds the original packet bytes to
each actual request and validates the previous history against the new stop's
receipt. The decompiler's `sub_1B67A0` provides supporting evidence for the
packet-to-player call. Live operands, native code, the queue producer and
consumer, and all 16 FIR and four configuration accesses establish the
request. The existing virtual tone convention supplies one idle value and
one start reply after the new request and wait. The intervening zero and FF
are observed CPU stores under that same request.

At frame 85 the native editor displays `112`. Both digit-2 callbacks ran,
the key ring drained to 10/10, all 12 original contact edges stayed released,
and 139 SIM and DMA transfers were retained. The archive
`native-sim-112-and-send-20261119/visible-112.ppst` restores 110,581 model
nodes. Its raw frame hash is
`38c31cf34b7d934e24321eda1e33bbd71cdac87b703c97b333f8d62491f44f66`.
The subsequent Send attempt is a separate native transition.

The replay test uses `OT208_UNLOCKED_FIRMWARE` and
`OT208_ANALOG_SHUTDOWN_OWNED_FOLLOWUP_STATE` pointing at the original
`native-sim-digit-two-off5-20261105-000500/before-analog.ppst` archive.
