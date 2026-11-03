# Runtime feature milestones

The active input is the external ALNL1 unlocked package. The locked image stays
capped at its native logo. The user lifted the commit hold on2026-11-04;
desktop cursor and key automation remain disabled. The expanded scope authorizes labelled virtual SIM, audio,
storage and power policies; it does not establish physical chip behavior.

| Milestone | Current evidence | Acceptance still required |
| --- | --- | --- |
| Home/keypad | No-SIM Home, `*`, `*1`, End back to Home, further `*#06#` keys; user-confirmed on-screen Star | Shared physical keyboard acceptance and further menu coverage |
| `*#06#` | Five actual matrix keys, original secret handler/response and native identity frame47 | Physical keyboard sequence remains separate |
| Local test SIM | Native ATR/BCCH,72 test-card transactions, IRQ/FM resumption, initial and deferred native receive records | Completed-DMA IDLE fence, further initialization and SIM-present Home |
| Audio | Reusable per-request budgets, native key tones and Feeling_Off score through deferred HostAudio PCM | Further assets/formats/routes; physical DSP remains unknown |
| Persistence | Atomic NOR/records, fresh cold native protected-file read/checksum/update twice | Complete reboot/settings-change/reboot |
| Interfaces | Shared raw UART endpoints and bounded loopback transport | Native receive IRQ and AT activation/exchange |
| Shutdown | Native cancellation, Feeling_Off programming/start/stop, low2 clear, final queued zero and AFE cleanup | Later retained-zero SIM probe, final storage/RTC control, flush and off window |
| Performance | Measured write-dispatch, RGB projection and bounded event-trace improvements; full-state comparisons | Further workload-specific measurements preserving clocks and diagnostics |

Each new WT stop has its own request and budget. Native software executes the
eight-slot AM and four-slot register-queue wraps, same-word partial clears and
first sleep. Consumed slots retain stale bytes; native fresh stores, rather
than assumed zero-filled slots, prove new tokens. Five new epochs reach the
native IMEI screen without resetting old budgets. Native shutdown has a distinct
verified caller frame; work on that path continues separately.

See [fresh audio requests](fresh-audio-request-cycles.md),
[host MIDI audio](host-midi-audio.md), [persistent storage](persistent-storage.md),
[serial wires](serial-interfaces.md), [shutdown lookahead](shutdown-lookahead.md)
and [performance](performance.md). Component tests do not establish the pending
complete firmware acceptance routes.

The persisted cold boot independently reaches1096 captured new scan commands
and1096 native software results/3288 deliberate virtual words, following the
actual native credit additions to1096 and1644. The original164 and all1096 new radio
commands remain pending as DSP work; test words are not physical RF
measurements or DSP completion. Output/input1097 remains diagnostic. See
[receive job epochs](receive-job-epochs.md). A supported no-SIM Home and saved
state do not establish this later cold-boot path's completion.

The current SIM and shutdown frontiers use
[CPU control confinement](cpu-control-confinements-v38.md): native code can
discard unknown lanes or prove nonzero from already known low bits without
inventing an entire peripheral word. Essential unknown behavior still stops
diagnostically. The [interrupt-safe continuation](fm-irq-spill-evidence.md)
preserves unknown saved copies while the native timer, SIM logger and FM
extractor execute. The first NVRAM caller context now joins its native saved
register frame without inventing a BPI setup history. Its separately proved
deferred caller executes the selected triplet; later original-job words reach
the completed-DMA IDLE fence. No pending card reply is consumed to pass it.
The shutdown branch separately reaches its
[final analog/AFE cleanup](shutdown-final-cleanup.md), followed by a new SIM
caller which remains diagnostic.
