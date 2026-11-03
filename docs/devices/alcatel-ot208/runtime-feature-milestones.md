# Runtime feature milestones

The active input is the external ALNL1 unlocked package. The locked image stays
capped at its native logo. The user lifted the commit hold on2026-11-04;
desktop cursor and key automation remain disabled. The expanded scope authorizes labelled virtual SIM, audio,
storage and power policies; it does not establish physical chip behavior.

| Milestone | Current evidence | Acceptance still required |
| --- | --- | --- |
| Home/keypad | No-SIM Home, `*`, `*1`, End back to Home, further `*#06#` keys; user-confirmed on-screen Star | Shared physical keyboard acceptance and further menu coverage |
| `*#06#` | Five actual matrix keys, original secret handler/response and native identity frame47 | Physical keyboard sequence remains separate |
| Local test SIM | Native ATR, SELECT and22-byte GET RESPONSE through timed send/receive DMA | Further SIM files, initialization and SIM-present Home |
| Audio | Reusable per-request budgets through epochs4..8, original native cleanup and deferred HostAudio PCM | Further assets/formats/routes; physical DSP remains unknown |
| Persistence | Atomic NOR/records, fresh cold native protected-file read/checksum/update twice | Complete reboot/settings-change/reboot |
| Interfaces | Shared raw UART endpoints and bounded loopback transport | Native receive IRQ and AT activation/exchange |
| Shutdown | Actual native OK/End→Home→long-End handler; genuine shutdown-caller stop captured | Further native cleanup/final power control, flush and off window |
| Performance | Earlier measured improvements retained; full-state comparisons | Further workload-specific measurements preserving clocks and diagnostics |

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
