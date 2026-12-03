# OT-756 saved boot state evidence

The loader adopts a replacement only after validating the firmware identity,
CPU and backend identity, exact policy combination, and complete archive
graph. A restored guest retains its original reset lineage. Use the
[operating guide](README.md) for supported launch settings, and use the
[Home result](home-acceptance.md) and [language persistence result](settings-evidence.md)
for independent reset and durable-storage acceptance. [Complete save states](../../shared/save-states.md)

## Declared pre-bank compatibility

The pre-bank decoder accepts only the explicitly supported historical
identity combinations. It verifies the exact Board and Aux attachments,
typed phase-specific registers and an idle host and bus boundary before
restoring memory. An archive that predates the live card configuration
bank must omit the bank entirely. Its replacement retains the pristine
constructor bank. Native accesses subsequently own its initialization.
Saved CPU, RAM, NOR, timers and the old auxiliary snapshot retain their values.

The explicit older mailbox and Source0 pairing also requires an idle, empty
mailbox and a retired Source0 owner with no live event, handler or program.
The decoder preserves retired timer and owner history. Current archives
require the explicit typed components and their exact fields.
[Card-channel bank evidence](card-channel.md#live-configuration-bank) · [Legacy mailbox tests](../../../tests/test_ot756_mailbox_legacy_state.py)

## Four-register v1 to five-register v2

The historical v1 bank has four registers. A proven retired Aux29 owner
allows the replacement to derive only `C30C` from the saved A000 snapshot.
Other live saved values are preserved, and dormant banks stay empty. The
temporary restore receipt is host-only and consumed before adoption.
Current banks require all five keys. Mixed identities, foreign owners,
aliased storage and serialized receipts stay diagnostic.
[Native no-byte cleanup](card-channel.md#native-no-byte-cleanup) · [Archive comparisons](../../../tests/test_ot756_card_channel_five_register_state.py)

## First native A8 receive and the pre-RX composition

The declared pre-RX mailbox/Source0 combination omits the receive fields
and dedicated RX history. A valid old archive restores with those components
in their empty constructor state. Time and pending device work remain as
saved. The real A8 continuation uses the normal loader, then observes reply
delivery, native IRQ and copy, ACK, deferred handling and registered parser
clear at `5038`. This verifies the transport path and a complete-state
continuation. [Native mailbox continuation](dsp-mailbox.md#controlled-checks-and-native-continuation)

## Record-C and descriptor continuation

The Record-C and channel-2 descriptor replays establish the original
native frame and ordered NOR work. The separate A800 byte read at
`0x0600A818`, PC `0x03B71A18`, belongs to another channel.
[Record-C and NOR ownership](nor-byte-tail.md) · [A800 peripheral policy](a800-serial.md)

## A800 continuation and host-only compression cache

A normal restored guest executes the native A800 open, configure and close
calls. A completed NOR operation and a successful state save each have
their own acceptance scope. The host compression cache for committed sectors
is rebuilt empty on restore. Guest state and archive identity depend on the
sector contents. [Compression comparison](performance.md#reusing-compressed-committed-nor-sectors)

## Task1007 timeout and public logger

The timeout continuation preserves task1007's event 11 and tag `0x9025`.
Native primary and ring log publication use the matching HIGH/LOW samples
and retain frame 2609. The original kernel wait returns with its timeout
byte set. This saved lineage used an unavailable external-port owner. The
normal native startup route establishes its own service ownership.
[Public logger contract](error-log-timestamp.md) · [External-port paths](external-port.md)

[Current device regression](validation.md) records suite coverage and skips.
