# OT-715 original SIM warning and input paths

This document records the absent-card investigation. The later optional local
card path now passes the native readiness query; see
[SIM serial evidence](ot715-sim-serial.md) and [host controls](ot715-local-sim-controls.md).
The failure analysis below remains relevant when no card is selected.

The September 27 integrated reset reaches the original SIM-absent/unreadable
screen. The ignored capture
`artifacts/devices/alcatel-ot715/ot715-board-irq-reset/startup-timer-continuation-*` at tick13999
has view stack `[1,2]`, with state8,class6,display/layout4 in view2's
descriptor `0309DB20`. This is original firmware behavior and rendering;
there is no SIM-screen or menu HLE.

## Native entry condition

After the [startup animation](ot715-ui-startup-timing.md), class6 entry
`DA2278` queries service request `04800001` at `DA22A4 -> DC2DDA`.
Raw `DA22AA..DA22D4` selects:

| Query return | Output byte at entry SP | Requested transition |
| --- | --- | --- |
| `0` | `1` | `DC288E(2,7)`: view2,class7 |
| `20` hex | Not consulted | `DC288E(130,7)`: view2,state7 |
| `0` | Anything except1 | `DC288E(130,8)`: view2,state8 |
| Other nonzero value | Not consulted | `DC288E(130,8)`: view2,state8 |

The fresh-reset probe confirms the last transition at12693. It did not record
the earlier query return/output, so the exact branch into state8 remains to
be observed. `DA22A8`, immediately after the query, is the narrow passive probe
for R0 and the output byte at SP. Setting that byte or forcing a successful
query would bypass the original SIM policy and is not justified by this
evidence. Class7's entry also performs further native service4 work; entering
it would not by itself prove menu readiness.

Original state8 entry `DA2504` selects text resource`038C` for widget18 and
resource`0030` for widget25. The rendered Chinese warning reads
`SIM卡不存在 或无法阅读!` (SIM card absent or unreadable). The state8 dispatch
range is entries36..42 in the raw state/event/handler tables at
`03DF8F60`, `03DF95A4`, and `03DFAD3C`.

## Select and Down are intentionally ignored here

**CONFIRMED from raw instructions and tables:** Select becomes UI code13
and Down becomes UI code17 (decimal), as established by the existing
[UI key observer](ot715-ui-keys.md). Original `DF1184` and the byte table
`03E0002C` map these codes to paired key events`0B/0C` and`15/16`
respectively. It publishes through original `DF0B8A`, with message6100,
category`3C`; original UI event translation produces those event IDs.

State8's event-group`F006` maps all of
`13,14,15,16,0F,10,0B,0C` (hex) to `DA255E`, whose entire raw instruction
is `BX LR`. Therefore a consumed Select/Down key with no subsequent menu
change is expected in this screen. It is not evidence of a broken keypad,
display, or scheduler.

Other original paths exist: digit events`07/08` call `DA2568/DA259A` and
request view4,class27; Right's translated UI code19 yields events`11/12`,
whose `DA25CC` handler sets its native context parameters and requests
view2,class15 through `DC28AE`. Their visible outcomes were not followed in
this capture. Later [no-SIM emergency evidence](ot715-emergency-audio.md)
establishes Right → SOS → OK and physical 112 → Phone through the original
voice-unavailable route. These are distinct from ordinary menu dismissal.
No keys, messages or transitions were injected by this review.

## The actual service provider and its input state

**CONFIRMED from raw code and saved RAM:** the service registry entry at
`030D74C8` associates service 4 with object `030D8004`. Its vtable is
`03D4F7CC`; getter slot `+18` hex resolves to Thumb entry `03D403F1`.
The original service dispatcher `D0AA2E` calls this getter for request type 6.

For operation `80` hex, `D403F0` reads the provider's byte at `+0C`.
A nonzero byte is copied to reply `+18` hex and reply status `+13` is set
to zero (`D40476..D4047A`). Zero instead leaves status `20` hex. The
captured object has `+0C=2`, so its current native answer is **status zero,
state 2**. This is a SIM initialization/presence result, not the PIN query:
operations `81..84` separately require provider `+11=1` and read fields
`+0D..+10`. The capture has `+11=0`. This derives the saved state's answer;
it does not replace the still-useful direct observation at `DA22A8`.

Initializer `D3F6D0` sets `+0C=2`. Activation `D402E4` examines the lower
SIM manager through pointer `[030D6D78]`, which is `030D6DEC` in the capture.
That manager's state byte `+2` is also 2. Only manager state 1 takes the
`D40388` store of 1 to provider `+0C`, followed by further native service
initialization. Thus writing readiness into the provider or replacing
the UI query would omit the lower transaction and later security state.

## Why the native SIM initialization fails in the offline configuration

The earlier ignored evidence record
`artifacts/devices/alcatel-ot715/ot715-ui-startup-1280-chain.md` follows the complete original
failure propagation. Native manager initialization submits `5200`, the
service builds request `1280` containing selectors `3F00` and `7F20`,
and the hardware task drives its original `1A12/1A01/1A02` state machine.
The captured final response from `C24ACC` has zero payload length and
status/detail 5. `D4BDDA` classifies this failure, and `D47ADA` emits
`515F` with payload 1. Original handler `D121E4` then sets manager state 2.
The alternative successful initialization event `510A` reaches `D1219C`,
which changes initial manager state 4 to 1. This is the causal input needed
by the provider above, rather than a GUI readiness flag.

**CONFIRMED from raw instructions:** the narrow reason-7 failure is a
missing first received byte:

1. `C21FF6` clears byte `03084694` at `C22026`, installs the serial callbacks,
   calls `C24C6E -> CF091C`, and schedules the original one-unit timer at
   `C220C4`. `CF091C` performs the native `0600C300` control/reset sequence,
   real delay calls, and writes the event mask at `0600C31C`.
2. The receive callback registered in slot 0 is `C21C7F`. During protocol
   state 3 (`[030848A1]`), the callback increments receive count
   `[030848A4]` and sets `03084694=1` at `C21D7C` when the first byte arrives.
   The received bytes live at `0308469C`; the following native code parses
   convention/length/interface fields. Its role as the SIM reset/ATR parser
   is **STRONG INFERENCE** from this path and the higher-level SIM request.
3. Timer handler `C2222E` tests `03084694` at `C22240..C22246`. If still zero,
   it calls `C220DC(1)` and `C221F6(7)` at `C22250`. The latter constructs
   original event `1A02`: payload `+10` is selector `[03000746]`, and
   `+11` is reason 7. The upper state machine implements retries and
   ultimately maps this reason to the observed result 5.

The final saved RAM has first-byte flag zero and receive count zero.
With no local card attached, the [C300 serial device](ot715-aux-serial.md)
provides configuration and an empty initial event latch, with no card receive
bytes or serial IRQ. That absent-card behavior explains this native failure.

The original interrupt path is `C22D48`: a halfword read of `0600C314`
occurs at `C22D4C` and is saved at `C22D50`. Event bit 0 calls `C24D8A`,
which uses the original receive helpers and invokes the registered callback
through `C24C3C`. The interrupt installer `C22D96` uses IRQ bit 8. RX data,
FIFO status, event acknowledgement and timing needed a coherent local device
model at this checkpoint. The later [local SIM endpoint](ot715-sim-serial.md)
supplies the guarded byte transaction lifecycle; an isolated first byte or
unconditional successful response would not implement the subsequent commands.

This narrowed the subsequent fixed-SIM implementation to the OT-715 serial/card
transaction boundary. The absent/unreadable outcome is already produced by the
original firmware. A fixed card must complete the native reset/receive and
subsequent command lifecycle before ordinary menu eligibility can be claimed.
No service response, SIM event, UI transition, or readiness RAM was fabricated
by this investigation.

## Small passive probe set for the next reset

Use `C220C4` for the timer arguments and packet at R1, `C2222E` for expiry,
`C22250` for reason 7, `C22D48` for serial IRQ entry, `C21D7C` for the first
received byte, and `DA22A8` for the actual UI query status/output. Record
registers and the relevant packet/stack along with `03084694`, `030848A4`,
`030848A1`, `03000746`, and retained C300/C31C/event/FIFO device state.
These are observations only; offline execution should not reach the
first-byte store or serial IRQ merely to satisfy a milestone.

Validation was read-only raw-binary/table inspection, saved-RAM inspection,
the fresh-reset passive timer/transition observations, and inspection of the
rendered frame. The decompiled C was used for function relationships only.
No production code changed and no regression tests were run for these notes.
