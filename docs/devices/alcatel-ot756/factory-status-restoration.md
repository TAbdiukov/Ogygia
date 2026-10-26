# Factory status shadow restoration

The original copied FT17 writer reads the lower NOR's halfword status twice in
its busy loop. The status aperture shares backed executable storage, so each
read temporarily projects the bus value and restores committed ARRAY bytes
before another instruction. Previously every restoration also stopped and
restarted the CPU backend at an unchanged successor, even when the executing
copied code was in disjoint ordinary RAM.

Under `instruction-budget` execution, two exact original read/successor pairs
can restore the shadow and continue the same backend call:

| Retired original load | Original successor |
| --- | --- |
| `0003C6D2: LDRH R0,[R5]` | `0003C6D4: CMP R0,R4` |
| `0003C708: LDRH R0,[R5]` | `0003C70A: CMP R6,0` |

Every guest instruction, watchdog service store and status read still executes.
This change removes backend stop/retry overhead; it does not omit busy cycles,
advance a timer, complete a program/erase, change a register or fabricate a
return. The legacy execution policy keeps its original retry boundaries.

Admission requires one pending **read-only** shadow, actual retired load and
live Thumb/SVC successor, busy status zero loaded into R0, R5 matching the
current owned factory program/erase address, no suspended/completed operation,
no pending bus/repair/crossing/retry work, and the entire original live FT17
copy. Its ordinary RAM code page is disjoint from the restored factory data
page. Original machine/memory read methods are required before inspecting the
copy. The existing ARRAY restoration and translated-code invalidation execute,
and the same CPU snapshot invariant is checked before continuing.

Any store clears the host-only read-origin flag and retains the existing
rollback/retry path. Ready/error reads, other instruction sites, changed code,
foreign callbacks/owners, mixed work and legacy execution also retain it. No
saved fields, archive identity, execution permission or compatibility policy
changes. Factory writes remain bounded by the separate
[native two-slot policy](factory-policy-slots.md).

Validation on 2026-10-27 passes **18 focused tests, zero skipped**, with external
firmware configured. Both original LDR/CMP pairs execute without a backend
retry; both legacy pairs retain it. Tests retain write/crossing/ready/foreign
fallbacks, ensure replaced readers are never invoked by the optimization, and
compare complete guest state, service-write counts and independent busy archive
replacements after equal native instruction budgets.

An immutable native continuation starts from genuine Q2320 in
`factory-bounded-profile-001/source.ppst`, SHA-256
`b9cb39465ff9328ad1a5d5235a1f44d78558d097b1ffafa0d51be2661fd945a0`,
and executes the same 200 ordinary q16000 epochs without overrides. Its native
reference final archive has SHA-256
`3b4134b55fba65257974345a696a1cec0778e80e229a873cf4a925383609e00a`.

| Observation | Retained reference | Both exact pairs |
| --- | ---: | ---: |
| Guest epochs | 200 | 200 |
| Board ticks / corrected guest seconds | 6400 / 6400÷32768 | 6400 / 6400÷32768 |
| Completed native instructions | 2545064 | 2545064 |
| Original keyed-service writes | 69763 | 69763 |
| CPU backend calls | 141031 | 1724 |

Full CPU banks/CP15, CPU adapter, configuration identity, memory mappings, all
44 archive blobs and the complete 660-node represented graph match. A strict
raw graph audit finds exactly one difference: the root's diagnostic
`requested_instructions` allowance, which falls because fewer internal retries
request a remaining budget. No guest or device field is normalized.

The candidate takes 64.1383 host wall seconds / 59.875 process seconds. The old
reference was profiled and took 138.0146 / 125.9531 seconds. These measurements
overlap independent work and have different profiling overhead; they establish
the backend-call reduction, not an isolated speed ratio. The optional WorkMeter
was attached before model hooks and counted equal completed work; replaced HLE
bodies are excluded. The native backend SHA-256 is
`4b67c1ef430b912c24ab0daceb5ad7435f6bcdcca3478704aab49cf2871b38ce`.
The ignored complete proof is
`clock-validation-20261027/factory-status-restore-candidate-004/report.json`.
This local continuation is separate from the required fresh lifecycle and full
regression gates. Firmware, runtime snapshots and captures remain uncommitted.

The candidate source starts from factory-contract commit `4a5e4a5` plus these
restoration changes and the still-provisional corrected runtime defaults.
Measured `flash_execute.py` SHA-256 is
`7feec7f86bd642160775c25c77581e6150c8d2d3534ea664e1b7307a3dca429a`;
the complete comparison report is
`13383b8afd5e093b3763e4819a0a51e3a986aa9810981288a98d7eb704d0dfc6`,
and the focused 18-case JUnit report is
`e16b8bb7922cb7630968f141b4381e2e238c69bb1dc1bc3dd7db00d79bcff8c5`.
