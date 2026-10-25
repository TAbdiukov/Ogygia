# Native MIDI player check

The user cancelled this investigation on 2026-10-26. Native MIDI playback was
**not reached or accepted**. [Custom host MIDI playback](host-midi.md) is separate.

**CONFIRMED — controlled native file-API execution:** run338 entered the
original file-open APIs `C4395C` and `B2DCC8`, then exhausted
its 3,000-opportunity reader-oracle allowance before returning. Its retained
report says `FAIL` for this diagnostic timeout; no guest Trap was observed.
The run used 6,427 receive-wait opportunities plus 3,000 file-open opportunities.

The final executing CPU was at `0x0003C75C`, with SVC SP `0x0314DC98` and
R10 `0x0314DB38`. The suspended GUI wait frame and mutex owner were not captured;
this does not establish a filesystem deadlock or model defect. The borrowed call
remained active. No return or CPU restoration was fabricated, and the final save
was refused as `SKIP_ACTIVE_NATIVE_CALL`. Only the initial checkpoint is reusable.

Proposed direct-player run340 was **never launched** and was cancelled by the user.

The earlier [294R4 reader result](sound-resource-boundaries.md) remains valid:
original native APIs completed for three WAVE files and their bytes matched the
reconstruction. This supersedes the earlier diagnostic IRQ-tail failure. Its
narrow allowance applies to that diagnostic caller, without widening production
NativeAT guards or proving phone-player playback.

The [sanitized evidence summary](evidence/native-midi-check-20261026.json) records
exact code/image identity, final work and ignored manifest paths. Full traces,
source guards, firmware, audio and runtime captures remain ignored. No further
native execution, tests or builds were performed for this cancelled check.
