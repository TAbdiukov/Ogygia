# Free-counter filtering review, 2026-10-28

No additional counter filter or delay-cycle omission is enabled. The current
free counter remains constant during an ordinary CPU interval, but current
read frequency does not justify adding another default interval publisher.
The [earlier clock-domain correction](ot715-host-performance.md#september-27-startup-profiling-and-overhead-reductions)
already removed the formerly dominant free-counter wait. This review does not
change that timing policy, compare-counter calibration or peripheral progress.

The corrected 500-quantum profile after a 9,000-quantum warmup records 768 calls
to `Timers.read`: 741 from the device bus and 27 internal read-for-write calls.
All timer reads together consume 0.0015822 cumulative seconds of a 3.883-second
profile. Those are instrumented attribution costs, including all timer addresses;
they do not establish a whole-phone improvement or the complete callback cost.

A separate fresh deterministic SIM reset using external firmware SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`
counted the actual timer reads over 12,000 quanta, ending at tick 11,999 with
`budget_exhausted`. A wrapper delegated every read to the original timer method
and counted its actual PC, address and width. Frame dumps and host playback
were disabled; original CPU/device progress remained active. The report retains
the 100 most common timer PC/address/width keys, including the following
free-counter consumers; its total of all timer reads is 38,211.

| Original load site | Address/width | Reads |
| --- | --- | ---: |
| `03C37A74`, `03C37A76` | `0600D000`/2 | 9,962 each |
| `03CF105E`, `03CF1060` | `0600D000`/2 | 7,848 each |
| Other listed free-counter consumers | `0600D000/4/8`/2 | 1,298 |
| Listed free-counter reads | | 36,918 |

These bounds put free-counter reads between 3.08 and 3.18 per quantum; the upper
bound includes every timer access. A straightforward three-limb
slice publication would itself transport 36,000 values over the same budget,
before current owner, accessor, instruction and diagnostic proofs. That is a
cost comparison to investigate, not proof that every possible filter is slower.
No native-counter prototype was promoted or assigned a speedup on these data.
The counting run overlapped independent development and took 84.464 host seconds;
its time is excluded from performance evidence. This bounded run is not a
complete-boot acceptance test.

The profile remains under the ignored
`artifacts/devices/alcatel-ot715/optimization-port-20261028/candidate-profile-normal/`;
raw fresh-read counts are under ignored
`artifacts/devices/alcatel-ot715/counter-inspection-20261028/fresh12000.json`.
The existing native free-counter delay tests retain their separate correctness
scope. Further delay omission still needs an OT-715-specific complete-cycle
proof and compatible execution policy; OT-756 cycle shapes do not supply one.
