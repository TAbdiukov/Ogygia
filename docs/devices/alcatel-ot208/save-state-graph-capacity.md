# Complete OT-208 state graph capacity

The trusted OT-208 adapter permits500000 graph nodes. Other adapters retain
the100000 default; archives cannot choose their own budget. The ZIP-member
bound remains100000 and the uncompressed byte bound remains256MiB.
The [complete persisted cold Star archive](persisted-cold-star-archive.md)
contains354133 nodes, retains all histories/aliases and passes normal restore
plus a256-admission twin continuation. No device schema or input budget changes.

## Historical TEST SIM increase to200000

The evidence below records the earlier200000-node limit, subsequently reached
by the cold Star route and superseded by the bounded500000 limit above.

The continuously observed local TEST SIM run exceeded the shared default
100,000-object save-state graph limit. Native execution continued; this was a
host archive limit, not a firmware exception or a new peripheral response.
The last ordinary checkpoint at CPU140491790 contains99,870 nodes. An unchanged
1,200,000-instruction replay reaches CPU141691790/device155674336, where the
original codec rejects saving with `State graph exceeds supported size`.

The first trusted OT-208 state-adapter increase selected `MAX_GRAPH_NODES=200000`. The codec
accepts only an exact integer in1..200000 from its installed adapter. Other
adapters retain the100000 default. An archive cannot request a higher budget.
Capture, direct graph restoration and normal archive loading enforce the same
adapter limit. The100000 ZIP-member bound and256MiB uncompressed byte limit
remain unchanged. This changes no state identity, schema, compatibility policy,
guest instruction, input budget or device clock. All histories and aliases
remain part of the archive; no truncation, deduplication or request reconstruction
is used.

The genuine CPU141691790 checkpoint now saves100,030 complete nodes in231 ZIP
members. Its normal archive is14,955,944 bytes, SHA256
`ba839b35d218993651eaa39d244b688bbcbf0dc73ecadfbb27f1e09144cc05af`.
The native replay uses the original frozenV47 source with only the codec and
trusted adapter capacity additions. The complete state reloads through the
normal loader. Full CPU, memory, blobs, graph aliases, device histories and
clocks compare exactly before and after a further2,000-admission twin
continuation. Existing SIM/DMA, receive-input and keypad histories remain
unchanged by saving.

External evidence is under
`research/checked-v47-graph-capacity-20261104/source-manifest.json` and
`research/graph-capacity-native-tests-20261104/`. The seed is
`runs/test-sim-after139-20261104-083000/checkpoint-140491790.ppst`, SHA256
`e7a8084cb1f3b9645be8b71e8904c8999c11f371931371231ce392060f56d70f`.
The separate original-codec rejection is retained in
`runs/sim-archive-frontier-check-20261104-093500/proof.json`; it is not a successful
archive.

Validation:47 shared/capacity cases pass, zero skipped, with10 external/native
cases deliberately deselected. The configured native OT-208 case separately
passes in134.15seconds. These checks cover exact limits and types, ordinary
adapter refusal of a100001-node archive, preserved distinct objects and aliases,
untrusted archive budget metadata, and unchanged ZIP/member byte guards. The
finite200000 bound was later reached by the cold Star route; this earlier evidence supplies no
SIM-present Home, physical card, network registration or additional virtual
hardware input claim.
