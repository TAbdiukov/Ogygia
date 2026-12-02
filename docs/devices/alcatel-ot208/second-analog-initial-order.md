# Second analog cleanup with the retained initial ordering

The second shutdown's known-nonzero analog read and same-word low2 clear now accept the actual initial-cleanup ordering as a separate guarded case. Existing pending-FF restart ordering B remains unchanged. No DSP reply, power-ready value, full-word readback, IRQ, hardware zero or input budget is added.

## Two actual histories

The earlier B route retains firstFF/restartFF with register queue2/2 and leaves the original analog read/low2 clear unissued. The SIM-present Clear route A instead retains completed first read and first1C clear, then the actual queued zero and thirdFF. Its register queue is3/3 with exact FF,0,FF slots. Both current routes have authored low5=1F and unknown upper11 after actual FF, AM4/4, native state2, the genuine second seven-notification/42-read stop, native control3 and VBI839 output.

The source guards distinguish the histories by their complete exact record sets and typed counts. A requires completed original reader/clear, canonical first1C/zero/FF records and an unissued pending-FF restart owner. B retains its original first-unissued and pending-FF proof checks. Mixed histories, lost fields, replayed publication, bool aliases and a changed predecessor hash remain diagnostic. B retains its previous public snapshot values and digest tuple order; only an actually admitted A reader/clear describes the retained initial ordering.

The current object is derived from the sealed second request's stop-byte address, with a bounded aligned ordinary-memory object, rather than a fixed12748 allocation. Its actual state2/stop0 and matching captured native clear are required. The original pre/store/commit, frame, source analog hash, all seven event records and chronology remain part of the existing request owner. Neither an address allowlist nor current registry lookup can rebase a previously captured request.

`AnalogAudioPowerRequest.record_second_shutdown_low2_clear` accepts only the exact typed A tuple or the existing B tuple, the current authoredFF and a fresh unissued second publication. It appends the same existing second1C record format. Every older firstFF/1C/zero/FF or restartFF record remains unchanged. No field or schema is added.

## Fresh and restored receipt state

**CONFIRMED.** On the initial-cleanup route, a fresh model has no pending-FF
restart attribute because the firmware has never issued that restart. The
save-state loader can represent the same unissued receipt as `None`. The
second low2 publisher now checks either representation and validates the
same exact native output history. The native thirteen-instruction regression
covers both forms and reloads the completed save state. Missing required
output receipts still stop with the existing diagnostic.

## Unchanged native proof

The [original nonzero proof](opaque-analog-audio-power-read-evidence.md) and [same-word low2 proof](opaque-analog-audio-power-low2-clear-evidence.md) retain their exact raw code, registers, copied caller, stack and clobber guards. MT6223 Rev2.10 printed311 documents R/W low5 of `AFE_AAPDN_CON`; upper11 remain unknown. All2048 upper assignments take the same nonzero path and echo only back to the same MMIO word when clearing low2. Both Board and global-store observations are still required. The resulting representative1C has mask1F/unknownFFE0 and grants no general full-word read.

## Actual released-Clear execution

The initial strict failure is preserved in `native-sim-sos-analog-next-20261104-170500`: actual H16 at080D8EE8, CPU208233511/device347149188. Its pre-read complete archive is `native-sim-sos-gpt-20261104-170000/pre_analog_nonzero.ppst`, SHA256 `c0a3004f0082b22094be3a338240fc8f8283279955721ccbdc4d6021e11640a2`.

With the three leaf/authority changes, `native-sim-sos-second-analog-20261104-171000` executes the native eight-PC proof and saves `analog_clobbered.ppst`, SHA256 `9640590eb0825bbf2ef810e5a5dea00f19ee7b37b9c7755f2bd51501761de647`, CPU208233518/device347149195 atD978A. Its genuine `pre_low2.ppst`, SHA256 `2414976fd8aa273121269981ffe5d246b122fca700e00e7f6c27f2ee9eeaba5c`, stops at081842AC, CPU208236862/device347152539.

The unchanged production code in the corrected test-source copy then executes the real thirteen-PC low2 path. `native-sim-sos-second-low2-20261104-172000/low2_clobbered.ppst` SHA256 `76fa70f80ffd0bd973209397a28c53954de41c1c1c4cd4ac4ed9975c3b7d4388` stops at081842C4, CPU208236874/device347152551. Its next complete pre-FIR archive is `pre_next_fir.ppst`, SHA256 `6fcaa902dfa87c34084f1e5458706f0de1435182301552b0111347a2cc10269a`, CPU208245073/device347160750 at080D97C4. Both source-change lists are empty.

The single earlier Clear DOWN has exactly one UP, already recorded before these runs. No additional contact is injected. The matrix is released and ring3/4 now retains the release for native processing; editor buffer remains`*` with two earlier native key callbacks. All139 TEST SIM/DMA transfer histories remain. This establishes neither a completed Clear UI action nor112/SOS, sound, physical input or network operation.

## Checks and harness dispositions

The configured final group passes160 cases with zero skips in84.27s:47 new A-order checks plus113 previous B checks. It includes both exhaustive2048-value native math proofs, actual native paths, both store-observer orders, typed/closed authority negatives, unchanged old records/RAM, full normal Machine low2 execution, complete graph roundtrip and fresh authority binding.

The initial harness attempt is preserved as18 failures,4 passes and113 setup errors. Its new atomic assertions captured the default disabled flag before their helper enabled it; the two legacy paths pointed to the following boundary rather than each test's pre-read checkpoint. Only those test/setup choices were corrected. No production change was made for these failures. Correct configured B roots are `second-audio-off-20261103-163926` for the nonzero read and `second-analog-read-20261103-164440` for low2. Immutable v1 and v2 production file hashes are identical.
