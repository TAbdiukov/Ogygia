# OT-756 uploaded test program feasibility (ROM-B1)

**Verdict — Unknown.** The supplied firmware has a native diagnostic service.
The inspected paths establish the transport and read operations. They leave
an upload-and-run entry and its calling convention unverified. The gate for
writing an uploaded reader remains closed. [Native read evidence](native-serial-flash-read.md)

**Confirmed.** This was a static inspection of the external 16 MiB
`TH42V-3EALRU1` image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The review followed native UART open, frame receive, message delivery and
the command-table boundary. No emulator ran and no test program was written.
[Image identity](../../../src/ot756/firmware.py#L8)

## 1. Native service entry and dispatch

| Finding | Evidence |
| --- | --- |
| **Confirmed.** Native accessory callbacks select the diagnostic UART. The open routine registers driver callbacks. The service then receives the native binary negotiation. | `0x03B3E16A`, `0x03B3E186`, `0x03B3E0E4` and `0x03B3E11C–0x03B3E142`. [Boot accessory](boot-accessory.md) |
| **Confirmed.** The receive path consumes UART bytes, recognizes the diagnostic handshake, checks and deduplicates frames, then stages an accepted message in an RTOS buffer and queues it. The inspected transport path delivers data to the native worker. | `0x03B3DEFA`, `0x03B3DF42–0x03B3DF98`, `0x03B3DE30–0x03B3DE60`, `0x03B3DD70–0x03B3DE2A`. The worker calls the typed dispatcher at `0x03B47284` and `0x03B472E0`. [Framing and session setup](native-serial-flash-read.md#protocol-specification) |
| **Confirmed.** The command table is larger than the two documented read commands. The dispatcher's bounds cover 127 slots, with 122 distinct nonzero pointers. Of these, 114 point into the mapped upper image and eight have runtime addresses outside the two mapped image banks. The two read entries select copy and checksum respectively. | Bounds and lookup at `0x03B46D3A–0x03B46D5E`, table `0x03B8A37C` through `0x03B8A574`, copy `0x03B5D1A8`, checksum `0x03B47C06`. [Mapped image ranges](native-serial-flash-read.md#coverage) |
| **Confirmed.** The separately documented loader populates code RAM from a fixed lower-flash span at startup. The known Wired AT handoff goes through a separate service. Neither reviewed path shows serial bytes supplying the image for that loader. | Startup call `0x03B4862E`, flash-to-RAM copy `0x03CD75BA–0x03CD75CC`, `+CPROT` setter `0x03C0F9AC` and its calls to `0x03D37574`. [Resident loader](runtime-overlay.md#native-request-and-lifetime) · [AT evidence](uart-activation-evidence.md#magic-word-and-at-protocol-leads) |

**Unknown.** Whether any remaining command or a separate service entry
deliberately accepts an application and starts it. The static screen of
table pointers and short in-image Thumb entry prefixes did not classify
every handler or resolve runtime targets. The observed RX-buffer allocation
and indirect dispatch establish message delivery and selection of existing
handlers. An upload verdict requires evidence for a complete intended
route from accepted bytes through placement to execution. Easy-EU's device
list includes OT-756. Its claim does not identify that route in this image.
[Claimed device list](../../shared/alcatel-easy-eu-supported-devices.md)

## 2. Entry state and memory contract

**Confirmed.** The emulator models a TI925T. Each populated native diagnostic
table pointer has its Thumb bit set. The table describes the firmware's own
handler entry state. [CPU model](../../../src/ot756/machine.py#L69)

**Unknown.** A received program's ARM or Thumb entry state, argument and
return registers, completion signal, placement, alignment, capacity and
memory ownership. No upload entry is established from which to derive those
constraints.

## 3. Reply path and UART registers

**Confirmed.** Existing diagnostics send replies through their live service
context. The native TX framing path is `0x03B3D932/0x03B3D9B4`. The service
also calls the serial-send veneer at `0x03B24A38` at both `0x03B3DE78`
(link control reply) and `0x03B3DEBE` (selector reply). The native UART driver
at `0x03B719A0` selects UART 0 at `0x0600A000` or UART 1 at `0x0600A800`.
The byte-register map includes DATA at `+0x00`, status/error at `+0x04`,
line and baud configuration at `+0x08/+0x0C/+0x10`, control at `+0x14`,
flags at `+0x18`, and interrupt status at `+0x1C`.
[Native UART register and driver evidence](uart.md#original-binary-contract)

**Unknown.** Whether a supported uploaded program would inherit a live UART
handle or an execution context allowed to use those ROM routines. Register
addresses are established for the original driver. Ownership and reply
signaling for an uploaded program remain unverified.

**Inferred.** ROM-A remains the applicable acquisition path. Its command
forms and source bounds are documented, and earlier native UART captures
establish matching block reads. ROM-B requires positive evidence for its
own entry and reply contract before implementation. Physical handset use
remains outside this track. [Acquisition runbook](rom-acquisition-runbook.md)

**Validation.** Verified the image hash, command-table bounds and pointer
counts, native callback registrations, receive-to-worker path and existing
TX call sites. This static inspection produced no run cap or checkpoint.
