# Native MED stop request after the SOS Yes action

The accepted voice-DAC/start wait reaches the actual original Yes-UP handler,
then native messaging and an ordinary24h route reassert. A new playing-stop
request follows. Its coherent90C4 pre-table-jump archive is
`native-nosim-sos-repeat24-to-stop13-20261104-164900/pre-stop13.ppst`, SHA256
`f63e456f174ad5da4a6fb07d51d32a84e9504c1a6199b07c350e744f614b1381`,
CPU207106995/device471001349. No new contact or audio input was supplied.

The current MED message at28078 is the actual16-byte packet
`252441007c150000ec09010000000000`: module37→36, SAP65, message157Ch,
local parameter109EC. All six parameter bytes are `010006000001`; the declared
source ID is0 and its final byte is retained allocator padding. The immutable
receipt keeps every original byte. Native dispatch of this exact packet in a
private CPU fixture follows081ED158→081B5238→0810BE30. It is not a newly
observed live dispatch timestamp.

The original0810BE30 handler and supplied C `sub_10B5EC` around289430 have
the same source-module/state/stop-unfinished/current-format logic. Matching
family `aud_audio.c:3024`, `aud_ilm.c:1360` and `med_struct.h:1014` identify
the stop-by-string request and its source-ID layout. Its frame returns through
0810BEC9 and0810BE55. The latter is also used by shutdown, but this request
has no shutdown flag and the native112 confirmation remains on screen.
Message meaning as a call-origin cleanup is supported by this runtime lineage;
it does not prove a connected call or a network response.

The registered player12748 and its parameter1C9EC still hold Wood_mid
082929AC/84/1. The old play message127D8 has already been freed and reused,
so rereading it as a live Wood request would fabricate ownership. Call setup
also clears the old key callback293E8; the MED stop command does not depend
on that callback. The distinct receipt instead seals the actual registered
player, current owned stop packet/frame/code and completed prior audio source.
Original keytone and shutdown admission paths retain their existing behavior.

The actual AM state is12h with consumed cursor26/26. The analog register
queue is24/23, retaining a second pending13h item behind the earlier consumed
and recorded13h. Current low5 command13h remains distinct from physical
readback, with unknown upper11 maskFFE0h. Neither FF nor low2 cleanup is
invented. The prior epoch completed its real MIDI-off/own opaque clear,
program13 and first native wait/start2 while analog shutdown remained unissued.
A source-bound readiness alternative checks those owned records; ordinary
queries avoid rebuilding public history snapshots, while full save validation
checks the original off/shutdown seals.

The new conditional receipt occupies the existing native pre-store record,
with an immutable digest joined by the real request after its STRB commit.
It creates no actor field, restored request history or new input value.
The same finite seven-notification convention can belong only to a newly
observed native pre/store/commit sequence. Later AM state, MIDI completion,
AFE behavior and remaining queued13h consumption require actual execution;
the admission proof supplies none of those outcomes.

The38 focused checks pass without skips. They include original dispatcher and
ADDPC/STRB/commit execution in private CPU fixtures, changed producer/history
negatives, receipt tampering, validation after expired packet ownership and a
readiness query that performs no public snapshot construction. The62 existing
WT/queued-tone/native-state2/return checks also pass without skips; one initial
command pointed18 fixtures at the wrong directory and was rerun with the exact
recorded pre-end archive. Those private fixtures remain separate from the
installed continuation below.

The installed continuation executes the real fresh pre/store/commit. Immediate
archive creation at the committed store correctly rejects the armed scheduling
transition. Ordinary one-instruction run boundaries retire that gate; it is
never manually disarmed. A normal archive after the first actual notification
restores with the complete covered state graph unchanged.

Unmodified native ISR/HISR/task execution then spends exactly seven independent
notifications and42 H16 reads, controls2 six times followed by0. Its fresh
three-store MIDI-off enqueue and native dequeue reach cursor27/27 with AM2
still retaining the earlier comfort tone. No839 is emitted. The pending second
13h register item remains24/23; it is not forced to drain. Native state2 has
not yet been written for this request.

The complete pre-cleanup archive is
`native-nosim-sos-call-stop13-pre-off-20261104-165300/pre-audio-off13.ppst`,
SHA256 `be84e22783e7b72fcab5b42f8c0af2b67cf68d28ba5e5536dc46e75b3db55c8a`,
CPU207170274/device471149171 at080D9856. Source hashes remain unchanged and
there are no new contacts. The upper14 bits of5800037E remain unknown; the
existing mask3 does not permit a whole-word read. Seven installed checks pass
without skips, including whole-state restore, exact trace reads, preserved old
budgets and creator rejection of lost or substituted ownership receipts.
Only the documented source-bound alternative to the earlier low2-done gate
was added in the external prototype; its exact diff is retained in
`research/checked-sos-wt13-installed-20261104/gate-overlay.diff`.
