# Native MIDI completion with an independent tone

The [pending-tone audio-off clear](audio-off-with-native-tone.md) leaves the
ordinary AM tone bit2 set. The MIDI end-handler still completes its own player:
the genuine pre-store archive stops at0813D328 with the Wood handle in state5.
One unchanged native STRB writes state2, observed at0813D32A,
CPU206913327/device470351745. No839 is emitted, and AM remains2/0/25/25.
The independent tone is not a reason to manufacture an AM0 or an AFE-off event.

The completion observer now verifies this executed branch through the retained
ToneOn admission/dequeue/state receipts, the separate real MIDI-off queue token,
the actual end-handler store/commit, command3 and the matching same-word
partial-clear publication for this exact twelfth WT request. Seven virtual
notifications/42 reads remain the entire input budget. This extension supplies
no additional status, event, completion callback, ordinary-memory write or key.
The established AM0/839 completion branch is unchanged.

The normal archive validator joins the completed stop with its own completed
opaque-clear actor, including both actual store observations and the request
digest. This retained join remains valid after a bounded diagnostic recent list
has rolled over; no current stack or expired MED packet is reread to reconstruct
old evidence. Missing completion/store/frame/source fields are rejected.

The final focused18 checks pass without skips: actual native STRB and complete
save/restore, nine missing retained-clear negatives and eight malformed current
publication/state/control cases. The38 existing WT/manager checks also pass
without skips. The preceding callback-return correction and opaque AM2 clear
have separately recorded checks and source copies.

Continuous execution next reaches another real Wood FIR copy at080D97C4,
CPU206921300/device470359718. The current MIDI player has been opened natively
for the new request; the analog shutdown observer remains unissued because the
independent tone kept AM2 active. Its clean pre-FIR archive is
`native-nosim-sos-tone-before-next-fir-20261104-163400/pre-next-fir.ppst`,
SHA256 `983714d3491c8e69ab7eb1f5fd5e1090f3b60393ac69bb645a6ea27348a8ee71`.
Source hashes are unchanged. Supporting that fresh programming source is a
separate step. Native key callbacks remain20 and frame56 remains the SOS
confirmation; no outgoing/connected call, speech or accessory acceptance is
claimed.

The final source adds two archive-format negatives for malformed retained
digests. A separate immutable replay of that exact final source reaches the
same clocks and native states, with no source changes:
`native-nosim-sos-tone-native-state2-v2-20261104-163500/native-midi-state2.ppst`
has SHA256 `808a77e385b343bb529cc432ba026cb1ec80f990f1f94d90c82bcefcd7946b83`;
its `pre-next-fir.ppst` has SHA256
`2c65ca323eb7ef57b437f4bd1844def8cb754e28992751a636ca4285b859c246`.
