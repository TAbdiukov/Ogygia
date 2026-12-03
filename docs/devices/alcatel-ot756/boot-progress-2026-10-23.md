# Native boot display and SIM evidence

<a name="native-boot-continuation-2026-10-23"></a>
<a name="contracts-and-evidence"></a>
<a name="native-runs-and-next-boundary"></a>
<a name="earlier-focused-validation"></a>

The supported image runs its original startup graphics and SIM paths.
The [runtime evidence map](status-history.md) describes the shared contracts.
[Home acceptance](home-acceptance.md) covers the original Home initializer
and return as a separate milestone.

## Allocation, graphics and startup imports

The specialized native NOR consumers use the original pool geometry,
live allocation class/header/tag and ownership. Generic imports remain
independent of allocation metadata. The copied native move16 veneer
reads a configured halfword from `0x0600F804` through the Board.
Its physical role is unknown. Native GIF callbacks, row conversion and
drawing render the camera-themed startup frame.
[ROM imports](rom-library.md) · [GIF library](gif-library.md)

The resource-derived window writer runs its sixteen address halfwords,
CONTROL and ENABLE stores. Their observed native ownership establishes
configuration, with physical DMA/IRQ behavior still unknown. The original
copied NOR writer and nested IRQ/mailbox/deadline contracts preserve
their separate frame and ownership checks.
[Window configuration](window-config.md) · [Copied NOR writer](nor-byte-tail.md) · [Nested IRQ](nested-irq.md) · [Deadline timer](deadline-timer.md)

## Native No-SIM partial milestone

The original application requests text resource 1663 and renders the
Russian absent/unreadable SIM notice, its title and the status bar.
The PNG captured from the native LCD has SHA-256
`893c8099be1058a1f695c86cf937f0ce149287badb5a1dab18ee0e92ab3c2699`.
The same-quantum Source0 dispatcher can claim an already pending timer
cause at original FIRST. Executed text and original LCD writes prove the
notice. A separate later timer-body refusal in the recording leaves
the notice as a partial milestone, and the corrected no-input continuation
retains its exact pixels.
[Pending-peer admission](source0-mailbox-availability.md#pending-peer-admission-within-one-cpu-quantum) · [Application activity](source0-mailbox-availability.md#application-activity-does-not-authorize-timer-inputs)

## Inserted-card continuation

Original reset reaches ATR through native IRQ8. The native bank-0 timer
handler uses source 21 with status 4. An independent saved continuation
proves Source1 depth-2 ownership during a native timer callback. A bounded
run reaches 113 native SIM commands and 14 read file IDs while the native
camera animation remains visible. Later original LCD redraw and IRQ2
scanner/callback evidence establish their own GUI and SELECT transitions.
The complete Home gate uses the separate native initializer and caller
proof.
[Local SIM](sim-card.md) · [Bank 0](card-timer-bank.md) · [Source1 nesting](source1-nesting.md) · [Native keypad](native-keypad.md)
