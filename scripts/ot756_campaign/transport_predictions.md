# OT-756 L3 transport predictions

**Inferred.** Estimates recorded from the Task N evidence at `cf7710bc`, before
any Task P replay, on TH42V-3EALRU1. They concern the L3 profile and stock
Openwave `6.2.2.6.i.1.110`. The copy and size forecasts are conditional on the
selected profile getting a usable bearer and reaching its sender. The events
overlap. The 783-byte case specifies an entity of that size. In the retained
F2 fixture, attaching the 783-byte `F0.XHTML` produced an 828-byte entity.

| L3 forecast | Probability | Basis or discriminator |
| --- | ---: | --- |
| Connection-oriented WSP selected | 85% | Expect the retained request handle to be used by `0x03F42792`. Record the selected profile and mode before the PDU branch. |
| 783-byte entity fully copied | 90% | It can fit a small send buffer including normal framing. Compare all copied bytes with the staged entity. |
| 109,046-byte entity fully copied | 20% | The request needs a large session allowance and correct continuation offsets. Compare all copied ranges, including above `0xFFFF`. |
| 109,046-byte entity refused for size | 65% | The session and send-buffer checks can intervene before the full copy. Record the limit comparison and request outcome. |
| Narrowed refill offset used during the large send attempt | 25% | This requires reaching the continuation at `0x03F15E1A`. Record the original offset and the argument passed to the body reader. |
| Native HTTP request path exists for this browser | 25% | HTTP vocabulary alone is ambiguous. Look for a reachable HTTP request formatter, body write and profile selection. |

**Unknown.** The current L3 emulator can establish reachability within a
bounded continuation, but has no packet-data bearer. A complete packet or
server-side result requires a bearer and an independent capture.
