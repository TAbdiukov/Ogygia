# Opaque cleanup after the call-origin MIDI stop

The [fresh MED stop request](native-call-origin-midi-stop.md) executes its own
seven-notification convention and reaches the real MIDI-off callback with AM2,
cursor27/27 and no839. Its actual pre5800037E read is
`native-nosim-sos-call-stop13-pre-off-20261104-165300/pre-audio-off13.ppst`,
SHA256 `be84e22783e7b72fcab5b42f8c0af2b67cf68d28ba5e5536dc46e75b3db55c8a`.

The comfort tone was already running before this stop. There is no new
ToneOn callback to invent or copy from the earlier epoch. The separate helper
joins the real bound stop actor, its original MED packet/source receipt,
seven-event history and fresh three-store enqueue/native dequeue. This
qualifies the same remaining-tone callback branch; original pending-ToneOn and
ordinary AM0/839 paths keep their existing behavior.

Only the existing native nine-instruction RMW/clobber sequence is supported.
The actual same-word output clears known low2 while unknown upper14 remain
unknown, mask3/FFFCh. Both Board and global store observations must precede
the ordinary register/flags clobber gate. The unchanged per-request publisher
records clear13 as generic clear count10, bound to this stop request digest.
No full-word value, IRQ, DSP response or physical audio-off result is supplied.

The27 focused checks pass without skips, including both store observation
orders, exact original instructions and all16384 possible unknown-upper
patterns using the actual retained R2=27. Installed execution reaches the
clobber gate atCPU207170283/device471149180 and restores the complete covered
state graph. The45 original ordinary/pending-ToneOn cleanup checks also pass
without skips. Retained validation uses the actor's closed entry/frame/request
records, avoiding expired frame reads or bounded diagnostic-history dependence.
The normal archive adapter must invoke `off.validate_state()` for each row.

Continuous unchanged execution saves
`native-nosim-sos-off13-to-end-20261104-165400/native-off13-clobber.ppst`,
SHA256 `2efa431304a1a51c5cb92aeef2780d5f62e290196e6bf51b728440f6032ca603`,
then reaches the original native state2 byte store at0813D328. Its complete
pre-store archive is `pre-native-end13.ppst`, SHA256
`5825670644553073038cf44c22af9b5fec7af99017f81050673cfcb6378a4928`,
CPU207172636/device471151533. Source hashes remain unchanged, all contacts
remain released and no new input was supplied. Native state2 is a separate
actual store/commit milestone; this cleanup alone does not claim it or a
connected SOS call.
