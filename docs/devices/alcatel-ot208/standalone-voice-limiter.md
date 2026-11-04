# Standalone native voice-limiter echo

After the actual headset profile1 coefficient pair and VLB update, firmware
issues its first VAFEON1 at080D91A2 without a new MIDI-stop request. The clean
next pre-read is
`native-headset-standalone-limiter-pre-20261104-171100/pre-standalone-limiter.ppst`,
SHA256 `9a2de2d8c0e2fa174f6a7a7863ce17a106402f025038ae54567cff5f9e8d8a1e`,
CPU209690949/device365709143, PC080D91A6. Normal restore compares110005 nodes
exactly. No new contacts, policy inputs or source changes occurred.

The actual retained VoiceAFERequests record contains the preceding native
H16 write1, prior authored0, full registers, frame pointer and code hash.
SP40005C24 holds `(0,8184E05,4,4,45BAC,D977F)`. Current AM is16/0/4/4 and
its latest slot contains8184E05/0. Raw080D976A–080D977C loads that native
callback/argument, advances the consumer and calls it. The AM bytes at the
read are observed current state; no producer/dequeue receipt is reconstructed.

The new conditional `standalone_voice_source` binds this actual VAFE1 record,
AM bytes, callback code and a captured genuinely unissued current WT owner.
The callback-only `native_stop_unissued` query checks the real private
pre/store/request/input/stage fields omitted by the public WT snapshot.
It adds no actor field or virtual-stop history. Enabled and disabled pristine
WT owners are both eligible; an issued or damaged pending-tone source never
falls back to the new mode. The old stop-backed NoSIM source keys and behavior
remain unchanged.

This ancestry check supports the same existing opaque data-flow proof. The
unknown H16 at580003B6 is ORed with1, echoed only to that word, and clobbered
through the unchanged native path before08184E56. Both Board and global native
store observations are required before the existing publisher learns bit0.
All other fifteen bits remain unknown. Representative0 is confined register
data, not a physical read value, engine reply or additional virtual input.

The actual installed gate archive is
`native-headset-standalone-limiter-20261104-171200/actual_standalone_limiter_gate.ppst`,
SHA256 `65b2dbbb0121185a405b5210f0669181b2666342063de4ed55d469dfb810c1c3`,
CPU209690958/device365709152. The original write publishes mask1/unknownFFFE;
ordinary RAM, IRQ/matrix state and every retained MIDI-stop history are
unchanged. Current WT4 remains unissued. A normal save/load compares all110013
graph nodes exactly. Completed validation uses the owned record without
acquiring a later MIDI parent or rereading an expired frame.

The focused component/native-isolated gate passes58 checks with zero skips:
25 new standalone cases and33 old NoSIM controls. These include every initial
U16 pattern, same-port upper-bit echo, final register/flag convergence, both
store-observer orders and malformed ancestry negatives. Five installed checks
pass with zero skips in62.14s, covering the actual gate/whole graph, continued
full-word uncertainty and creator rejection of missing source/root or promoted
authority. An initial fixture-only method-name error is retained separately;
the corrected fixture and unchanged production pass together.

This confirms CPU request capture and unknown-bit confinement. It supplies no
MIDI notifications, DSP completion,8kHz interrupt, sample, speech or physical
headset/audio result.
