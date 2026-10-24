# OT-756 emergency-call investigation

**CONFIRMED — native saved-reset continuations, supported external image.**
Firmware SHA256:
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The absent-SIM lineage reaches the phone's original outgoing SOS call screen
after physical `1`, `1`, `2`, Call, then OK. The numeric editor contains ASCII
`112` before Call. The firmware scans, admits and releases every contact
through its original `1680`/`1684` route. The host supplies no dial result,
call-state field, UI callback or screen pixels.

Native206 starts from the current-runtime No-SIM checkpoint203, which normally
loads the original absent-card116 lineage. It executes 5,021 ordinary
opportunities and stops with status0 after the four contacts. Native210
normally resumes206's last saved boundary, waits for its pending native view
transition, then presses OK. After 3,015 opportunities its original LCD shows
“Исход.вызовы” / “Вызов SOS”, the outgoing-call animation, Hands-Free and Cancel.
SIM remains absent and its transaction count remains zero throughout.

The existing virtual external processor completes native reset event `63`,
command `67` with arguments `[5,1]`, and command `66`, including original IRQ
acknowledgement and reply consumption. These are bounded virtual readiness and
configuration endpoints. Cellular registration, an answered call, speech,
microphone input and a real emergency-service connection are unsupported.

## Hands-Free control

**CONFIRMED — native continuation212:** physical OK from210's outgoing screen
is admitted and released normally. The original LCD changes its left control
from “Гром.св” (Hands-Free) to “Тихий” (Quiet), with the outgoing SOS display
retained. The continuation executes another 2,000 ordinary opportunities after
release and stops with status0, no trap, no held contacts and no finalization
errors. In this observed firmware state, OK activates the control directly;
an intervening options list was not observed.

The native switch byte at `032A737C` changes from0 to1. **CONFIRMED — binary:**
original `E00114` toggles this byte; GUI initializer `D70502` reads it and
selects label `08DF` (Hands-Free) for0 or `08DE` (Quiet) for1. This separately
joins the saved native software state to the observed LCD control.

Native code performs another external-processor reset, command `67` with
arguments `[2,2]`, and `66`; replies are consumed through the original handler.
**STRONG INFERENCE:** this exchange reconfigures the phone's hands-free audio
route, consistent with the changed native control. The exact meanings of both
command67 fields and audible output remain unverified. This passes the scoped
virtual switch-without-crash scenario; it is not sound playback support.

## Retained evidence and limits

The model-owned ignored artifact roots are `native-nosim-physical112-206`,
`native-nosim-call-menu-210` and `native-nosim-options-212`. The closed audit
`hle-investigation/native212-semantic-audit/closed-nosim-call-handsfree-progress-r2.json`
has SHA256 `db20bd2d7fa35d32a500d43e40296149f874b5aacc34048c5534b6a85ee41bf8`.
It verifies all 19 ZIPs, every actual blob, CPU/identity/save-work joins,
source-to-first-checkpoint equality and absent-SIM state. The executable/test
fingerprint is `c57feba7cb395f37178e0e1510871832eb6942f5147af2d5fa0ad93143266c1c`,
with native backend SHA256
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.
Native206's successful host stop did not write a final archive; its last saved
boundary is at4,000 opportunities, before the final view transition. Native210
and212 each explicitly retain their final boundary as `progress-0100.ppst`.

These saved-reset continuations use profile quantum1000 and32 virtual ticks
per ordinary epoch. They do not establish a fresh-storage boot or full
regression pass. Full regression remains deferred by the user.
