# Startup external-port boundary

The implemented policy is `ot756-external-port-unavailable-and-owned-config-v2`.
It models two bounded configuration registers and supplies an explicitly virtual
unavailable input to one original startup consumer. The physical peripheral's
identity and presence are **UNKNOWN**. This policy establishes no audio, SIM,
radio, AT, command, reply, transfer-completion or IRQ10 service.

The version2 extension shares the existing E800 backing with the later
[native sparse configuration lease](channel-config.md), admitting only reset
or unavailable port states. The original configuration/probe lifetime and
native unavailable route below are unchanged.

## Later limit of the unavailable policy

**CONFIRMED — binary,048p4 saved-state inspection and native049/050:** the
initial STATUS0 branch skips installing B24CE7 in source10's native slot and
skips its unmask. The saved slot3C330 remains default C00529 and mask bit10
is set. The enclosing B48C56/B48C5A caller discards error11001020 and continues.
Later B2544C still performs pin/reset configuration and waits on event group
315F6BC/mask1 without checking the earlier availability result. The native
timeout callback B24F32 wakes that wait with byte315F700=1, leading to the
original event11/tag9025 error policy. An unavailable peripheral therefore
does not currently provide a boot-compatible route.

**CONFIRMED — binary:** IRQ10 would defer through B24CE6/B24BC0 into the indexed
interface. Readiness event1/B24EBB differs from event63/B253C0. The latter
consumes two halfwords; `[0, mode1..4]` is a consuming-code-compatible success
shape that can signal this wait. It is **TENTATIVE virtual response policy**,
not recovered hardware output. Physical identity, timing, further protocol
and acknowledgement semantics remain **UNKNOWN**. No available endpoint,
packet, interrupt, reinitialization or callback is supplied by this finding.

Normal completion needs a successful original initializer/reinitialization,
or an earlier saved-state replay under a separately reviewed available-port
policy. A late Boolean flip/IRQ would retain a default native vector; changing
saved vectors, groups, timeout bytes or fatal flags is not an implementation.
See the [bounded startup look-ahead](startup-lookahead.md) and
[public logger continuation](error-log-timestamp.md). M4 remains partial.

Evidence refers to the supported 16 MiB external image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All intervals below are half-open. The image is a raw file, with no container
offset. These are bounded original upper-ROM translations, not a global
decompiler-address alias.

| Raw file interval | C/decompiler reference | Runtime interval/state | Backing, permissions and lifetime |
| --- | --- | --- | --- |
| `[0xB24D56, 0xB24EBA)` | `sub_30B24D56`, supplied C lines 284891–284970 | `[0x03B24D56, 0x03B24EBA)`, Thumb | Original image, RX, supported mapping lifetime |
| `[0xB24FA0, 0xB24FF8)` | Literal pool used by that initializer | `[0x03B24FA0, 0x03B24FF8)`, data | Original image, read only, supported mapping lifetime |
| `[0xB48C42, 0xB48C5E)` | Calls inside `sub_30B48830` | `[0x03B48C42, 0x03B48C5E)`, Thumb | Original image, RX, supported mapping lifetime |
| `[0xBBA1E2, 0xBBA1F4)` | `sub_30BBA1E2`, supplied C lines 419685–419689 | `[0x03BBA1E2, 0x03BBA1F4)`, Thumb | Original image, RX, supported mapping lifetime |

## Configuration and native failure

**CONFIRMED — BINARY:** the initializer masks interrupt source10, then performs
these halfword read/modify/write operations. They contain no status predicate or
poll. The field names describe only the observed algebra; their physical
purpose and a requested clock prerequisite remain **UNKNOWN**.

| Register | Original read/store PCs | Native operation | Modeled effect |
| --- | --- | --- | --- |
| `0x0600E810` | `0x03B24E1E` / `0x03B24E28` | `(old & 0xC7FF) + 0x2000` | Stored configuration; selects bits11–13 as4 |
| `0x0600E800` | `0x03B24E2A` / `0x03B24E34` | `(old & 0xFF7F) + 0x80` | Stored configuration; sets bit7 |

Both initial values are0 by **virtual policy**, not recovered physical reset
values. The component owns these fields separately from generic board storage.
It admits the original ordered RMW sequence, checks the native source register
and exact computed value, and supplies no ready bits or timing side effects.

**CONFIRMED — BINARY:** the following native code writes pin configuration
`0x0600801C=7`, then `0x06008030=3` and `0x8003` around original delay calls.
At `0x03B24E66` it calls the status helper, whose halfword `LDRH` at
`0x03BBA1E6` reads `0x02000000` and tests bit3. The helper's false branch
returns0. The initializer then takes its original branch at `0x03B24E6C`,
returns error `0x11001020` through `0x03B24EB2`, and skips port uploads,
IRQ10 handler installation and source10 unmasking. Its platform caller at
`0x03B48C5A` immediately calls another original routine, overwriting the error.

The modeled status0 is a **virtual unavailable input** to that exact consumer.
It is not a recovered physical status value or a successful acknowledgement.
The endpoint does not change guest registers, RAM, pins, IRQ masks/causes or
board time. Native instructions consume the input and execute the failure path.
A controlled original-instruction fixture validates that return sequence;
it is separate from an original-reset milestone run.

## Guards and unsupported traffic

Every admitted access requires the supported image's actual raw-byte identity,
full original initializer and relevant literals, the bounded caller interval and
complete helper body. Canonical immutable images can reuse a host-only identity
proof pinned to the exact image/data/raw objects. Mutable, fake or subclassed
image objects must pass actual raw-byte hashing on each access. All code bytes
are still compared on each admitted access.

The original context must be Thumb SVC. Configuration uses LR
`0x03B24E1D`, base register `r0=0x0600E800`, `r4=r5=0`, `r6=0x400`, and
`r7=0x0315F6B0`. The full `0x18`-byte native caller frame is bounded writable
RAM outside copied executable intervals; its saved caller LR at `SP+0x14`
must equal `0x03B48C5B`. The same stack owns the RMW sequence.

The unavailable read additionally requires PC `0x03BBA1E6`, LR
`0x03B24E6B`, `r0=0x02000000`, `r4=0x06008020`, both completed configuration
stores, both final pin values and source10 still masked. Other registers are
unchanged from the initializer contract above. Other callers of the same helper
are unsupported, including the later query with LR `0x03B24ECB`.

**CONFIRMED — BINARY, NOT IMPLEMENTED:** the success branch writes
`0x02000000=0x0909`, uploads a native stream descriptor and accesses indexed
address/data ports `0x02100000` / `0x02180000`. Stream edge accesses at
`0x02080000` are halfwords; the ARM bulk loop at `0x03BBAB50` uses eight word
stores across `[0x02080000, 0x02080020)`. Its IRQ10 handler writes `0x0909`
and polls status bit3 until clear, with a native loop bound of10,000. Thus
generic ready/read-clear/acknowledgement semantics are **UNKNOWN**, despite
the startup predicate. Neither those commands nor any reply, IRQ or adjacent
register is enabled. Only the status page is mapped for the bounded status
read; other addresses in it remain strict diagnostic stops.

## State and lifecycle

State identity includes the component policy before any replacement machine is
constructed or adopted. The class allowlist, live machine ownership, typed
fields, exact per-stage configuration and full active frame are validated.
Reachable saved values are `{0,0}`, `{0x2000,0}` and `{0x2000,0x80}` in
their corresponding RMW stages. The separately guarded post-A8 configuration
also permits `{0x2000,0x2080}` only in the unavailable stage. Unknown attributes cannot introduce stale
channels, pending replies or other services. Restoration reconstructs the
excluded host-only image cache and preserves probe count.

After the unavailable probe, the saved owner SP is historical evidence; the
returned native frame and pin settings may be reused by later guest code.
Another status access still has to satisfy the complete live access guard.
Reset creates a new component with zero configuration, no owner and no probes.
This component has no pending operation and persists no data to NOR.

Bounded investigation records live under ignored
`artifacts/devices/alcatel-ot756/hle-investigation/e810-routes/`; they are not
packaged runtime dependencies. Focused tests are in
`tests/test_ot756_external_port.py`. Native startup, task dispatch, Home and
settings durability remain separately measured outcomes.

## Original-reset validation

**CONFIRMED — NATIVE RUN WITH HLE:** run `m3-context-observation-005/`
starts at original reset on fingerprint
`23a2b8beb9e7c820b4b2e6951a4485b7f2596cac02323d3327cfb4991781edcd`.
The native ordered RMW and status query execute naturally. One unavailable
probe is recorded. Passive guarded observations see error `0x11001020` return
to `0x03B48C5A`, the next native call, and retirement of the first instruction
at `0x03B4790C`, which overwrites that error with its own flag pointer.
There are no observer errors. This establishes continuation through this
boundary under virtual policy; the physical peripheral remains UNKNOWN.

The overall run stops diagnostically at a later unsupported zero-byte memory
import, LR `0x03B74CDD`. It does not establish task dispatch, Home or a completed
boot. See [current status](OT756_STATUS.md) for exact commands, overlapping test
counts and source identities.

Focused validation with `OT756_FIRMWARE` configured passed172 cases across
`test_ot756_external_port.py`, `test_ot756_machine.py`,
`test_ot756_serial_state.py` and `test_ot756_startup_lifecycle.py`
(`140.65s`, no skips). A final independent run of the103 external-port cases
passed on frozen executable/test fingerprint
`23a2b8beb9e7c820b4b2e6951a4485b7f2596cac02323d3327cfb4991781edcd`
(`37.30s`, no skips):

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_external_port.py -q
```

The ignored validation manifest records exact commands, XML/log hashes, file
hashes and the small saved-field diagnostic tightening made during the first
batch. These are focused checks and controlled fixtures; no full repository
suite or original-reset result is claimed by these test totals.

## Native post-A8 stored configuration

**CONFIRMED — BINARY / PASSIVE CAPTURE / CONTROLLED FIXTURE:** the native
`0x1928` branch reads E800 at `0x03B27D2E` and stores
`(old & 0xDFFF) + 0x2000` at `0x03B27D3A`. The
[stateless endpoint](../../../src/ot756/external_port_completion.py) shares the
existing halfword: `0x0080` becomes `0x2080`, and repeats are idempotent. It
supplies no readiness, reply, callback, RAM write, IRQ or time advance. Physical
peripheral identity and bit13 purpose remain **UNKNOWN**.

Capture029 identifies task1007/TCB`0x1F7C`, stack`0x0314BC28+0x640`,
SP`0x0314C178`, original entry`0x03B3D6A1` and initialized saved return
`SP+0x14=0x03B27E25`. Admission requires original code/literals, exact native
register/mask operands, Thumb SVC/gate0, completed unavailable port and inactive
validated ChannelConfig0 or9. Opaque PUSH fields and the retired startup frame
are not reopened. The existing policy/class/schema is unchanged, so ordinary
progress archives remain compatible.

**CONFIRMED — SELECTED TESTS:** `external-port-completion-focused-001` passed
227/0FAIL/0ERROR/0SKIP:12 new original-RMW/archive/negative cases,103 retained
external-port and112 channel-configuration cases (`122.63s` console,
`123.5242967s` host), unchanged fingerprint
`499733caa6b0781c8ff9f536e8497869d536fbfca2c2cbf93277de2eff4d59b9`.
This selected batch repeats earlier scopes; it is not a full suite.

**CONFIRMED — RESTORED NATIVE CONTINUATION WITH HLE:** ordinary run030 restores
028 progress9 (`8d4cb9d7…2295ac`) through the normal returned replacement. The
native RMW leaves FIELD`0x2000`/CONTROL`0x2080`, stage unavailable/probe1, while
both prior TX/RX journals remain unchanged. Completed NOR operations increase
144→154 with no pending operation; `native_settings_verified` remains false.
LCD counters remain10,240 wire words/20,480 pixels. The whole run is **FAIL1**
at the next selector read (`PC03B725EE/LR03B725E1/SP0314C168`,
R10`0314BC28`, CPSR`40000033`) after81,668 opportunities. This does not prove
whole callback completion, settings transaction/reopen durability, NoSIM/Home
or M4 completion. Full regression remains user-deferred.

Ignored closure evidence: `host-performance/native030-port-completion-closure-review.json`;
controlled tests: [test_ot756_external_port_completion.py](../../../tests/test_ot756_external_port_completion.py).

The 2026-10-29 original cold diagnostic-cable/alarm run007 reaches the same
`B27D2E` read and `B27E25` return at the deeper SP `0314C110`. UART0 is already
natively armed, but no UART traffic has yet been exchanged. This exposed the
endpoint's obsolete fixed `0314C178` stack-depth check. The original `B27D1E`
leaf uses a 24-byte PUSH frame; its stored CONTROL RMW has no dependency on a
particular stack depth. Admission now proves an aligned current frame within
the same original task1007 stack, with its actual `SP+14=B27E25` saved return.
The exact TCB/profile/entry/R10, code, register operands, gate, shared-register
state and transaction ownership checks remain. Only the existing stored
halfword is read or updated; CPU, RAM, UART, IRQ, clocks, native callbacks and
reported results are unchanged by this endpoint.

The focused depth-witness and retained native-RMW/archive selection passes
**27 checks, zero failures/errors/skips**, with the external supported image
configured for the retained cases. Fifteen new pure host-witness cases cover
both observed depths, frame bounds, alignment, caller/owner rejection and
absence of register/memory effects. They have no CPU engine or live guest
memory backing. Run007's original trap remains preserved; a later cold run
must establish the repaired execution path and UART handshake separately.
