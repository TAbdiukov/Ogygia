# Runtime feature milestones

The active input is the external ALNL1 unlocked package. The locked image stays
capped at its native logo. The user lifted the commit hold on2026-11-04 and
requests coherent groups of important checked fixes. Desktop cursor and key
automation remain disabled. The expanded scope authorizes labelled virtual SIM, audio,
storage and power policies; it does not establish physical chip behavior.

| Milestone | Current evidence | Acceptance still required |
| --- | --- | --- |
| Home/keypad | No-SIM Home, `*`, `*1`, End back to Home, further `*#06#` keys; user-confirmed on-screen Star; exact persisted cold Home and first cold `*` with complete large state; warm Menu-opties/Settings/Display | Current-source reset-to-key lineage, shared physical keyboard acceptance and further menu leaves |
| `*#06#` | Five actual matrix keys, original secret handler/response and native identity frame47 | Physical keyboard sequence remains separate |
| Local test SIM | Native ATR/BCCH,139 transactions, Idle/Searching with Radio/Dir.; first key's allocated stop, cleaned DMA/IDLE, observed CTIRQ1/2 discard and second status/IDLE loop; complete large states | Pending Star's MED/audio layout and first visible SIM-present key transition; RF/network registration unsupported |
| Audio | Reusable budgets, native key tones and Feeling_Off via host PCM; cold allocated stop/receive/programming, first0→native start1/poll1→Sleep2 return→2 and visible editor | SIM-present first key and further formats/routes; physical DSP unknown |
| Persistence | Atomic NOR/records, native protected-file operations, exact cold Home from a persisted seed; single-source post-shutdown reset→Home; native English selection, changed-data export and English Home after fresh cold boot | Other settings and additional storage/reboot routes |
| Interfaces | Shared raw UART endpoints and bounded loopback transport | Native receive IRQ and AT activation/exchange |
| Shutdown | Native cancellation, Feeling_Off cleanup, masked SIM return, NV/FS returns, RTC request, virtual power-off/frozen state, durable commit and full persisted reboot to Home | Other shutdown sequences; physical PMIC behavior unknown |
| Performance | Measured write-dispatch, RGB projection and bounded event traces; busy T0 trace bytes fall about89%; private request lookup uses31.964% less process CPU in its measured native window, with exact states/events | Further workload-specific measurements preserving clocks and diagnostics |

Each new WT stop has its own request and budget. Native software executes the
eight-slot AM and four-slot register-queue wraps, same-word partial clears and
first sleep. Consumed slots retain stale bytes; native fresh stores, rather
than assumed zero-filled slots, prove new tokens. Five new epochs reach the
native IMEI screen without resetting old budgets. Native shutdown has a distinct
verified caller frame; work on that path continues separately.

See [fresh audio requests](fresh-audio-request-cycles.md),
[host MIDI audio](host-midi-audio.md), [persistent storage](persistent-storage.md),
[serial wires](serial-interfaces.md), [shutdown lookahead](shutdown-lookahead.md)
and [performance](performance.md). The [local TEST SIM Idle](sim-native-standby.md)
is confirmed by original pixels, raw/C screen identity and complete-state
continuation. Component tests do not establish the pending
complete firmware acceptance routes.

The persisted cold boot reaches the exact native no-SIM Home checkpoint with
1124 pending new scan commands and3357 deliberately virtual words. A separate
later continuation reaches1644 pending commands/4929 words before input1644.
The original164 commands also remain pending as DSP work; test words are not
physical RF measurements or DSP completion. **DISPROVED:** this background
job must finish before Home. See [receive job epochs](receive-job-epochs.md)
and [cold Home evidence](persistent-cold-boot-evidence.md#confirmed-native-cold-home).
That seed is distinct from the later accepted post-shutdown container.

The current SIM and shutdown frontiers use
[CPU control confinement](cpu-control-confinements-v38.md): native code can
discard unknown lanes or prove nonzero from already known low bits without
inventing an entire peripheral word. Essential unknown behavior still stops
diagnostically. The [interrupt-safe continuation](fm-irq-spill-evidence.md)
preserves unknown saved copies while the native timer, SIM logger and FM
extractor execute. The first NVRAM caller context now joins its native saved
register frame without inventing a BPI setup history. Its separately proved
deferred caller executes the selected triplet; later original-job words pass
the completed-DMA IDLE fence after an actual native status read. No pending
card reply is consumed to pass it. The reply later wakes the separately proved
IRQ-side fence; a subsequent CTIRQ1 wake is independently checked while the
next card reply remains pending. A later published response requires another
prospectively observed source, rather than reconstruction from current bytes.
The shutdown branch passes its
[final analog/AFE cleanup](shutdown-final-cleanup.md) and separate
[SIM masked return](shutdown-sim-off-probe.md), then executes its native
NV/FS and RTC path. The [virtual board cut](virtual-rtc-power-off.md) and one
external durable commit are accepted for this observed route. The explicit
`profiles/ot208-unlocked-shutdown.toml` matches its captured settings; this
does not establish other key/shutdown sequences. The observed route's exact
storage now also passes a continuous fresh reset→Home run; the native English
selection survives a separate cold restart. See [reboot evidence](post-shutdown-cold-home.md)
and [native menu persistence](native-menu-settings.md).
