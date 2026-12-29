# Easy-EU applicability to the OT-715

This page holds only OT-715 comparison and applicability evidence. General Easy-EU findings are in the [shared Alcatel documentation](../../shared/alcatel-README.md).

## Classification and profile implications

**Confirmed.** Classification **C**, different entry mechanism. The
utility reaches its read loop through an application upload. The
following deltas compare the observed host paths.
[Easy-EU read path](../../shared/alcatel-easy-eu-read-path-notes.md#preliminary-exchange) ·
[OT-715 ROM comparisons](uart-guest-service.md#rom-comparisons) ·
[Alcabus reference](alcatel-serial-protocol-notes.md)

| Item | Easy-EU | OT-715 evidence |
| --- | --- | --- |
| Entry | **Confirmed.** Binary bootstrap and application sender at `0047AE7C` and `0047AF30`. | **Confirmed.** V1.1 `+CPROT` selects the native framed receiver. |
| Framing | **Confirmed.** Helper-side read request `11` and reply `1A` with additive check, with optional `AA` wire mask. | **Confirmed.** Native Alcabus begins with `7E` and uses XOR across the frame. |
| Text `CONNECT` | **Confirmed.** The traced setup waits on byte counts and binary values. It shows no text `CONNECT` check. | **Confirmed.** UART-4 captured the bare word. **Unknown.** Live binary Connect ACK. |

## OT-715 compatibility

- **Unknown.** A chip or model match for the ARM/Thumb entry, the
  application's address map, and whether it uses a checksum table.
  [Application format and device dependency](../../shared/alcatel-easy-eu-application-notes.md#format-and-scope)
- **Confirmed.** The OT-715 main firmware has a native V1.1 Alcabus path
  with `7E` framing and XOR checks. The Easy-EU host follows an application
  upload and expects a distinct `1A` reply. **Unknown.** A ROM-side
  match that loads this span and supplies the device interface it needs.
  [OT-715 ROM comparisons](uart-guest-service.md#rom-comparisons) ·
  [Session classification](#classification-and-profile-implications)
- **Inferred.** A common ARM/Thumb instruction set leaves open reuse across
  handset variants. Since the entry uses device-dependent data, the UART
  and memory map still need a firmware-side match before claiming that the
  same span can run on OT-715.

## Updated unknowns

The OT-715 is outside the [coverage claimed by Easy-EU](../../shared/alcatel-easy-eu-supported-devices.md). Each **Unknown** about Easy-EU applicability on this page concerns an unclaimed handset, with the specific evidence gaps below.

| UART-4 item | OT-715 status after this survey |
| --- | --- |
| Raw flash read | **Unknown.** The utility has one on its uploaded-application path. The native BF51G-1CALCN1 profile has no established flash read. |
| Address map | **Unknown.** Host detection includes a BF5-labelled branch. Its region lengths and applicability to this handset have no native-session confirmation. The regions Easy-EU reports for an attached OT-715 remain unknown. |
| Physical line settings and modem behavior | **Unknown.** Static D2XX and bootstrap settings are known for the utility. The physical OT-715 cable and timing requirements remain unverified. |
| Binary application operations | **Unknown.** The helper-dependent opcode has no established mapping to the OT-715 main firmware's dispatcher. Its known record reads remain unchanged. |
| CONNECT and Connect ACK | **Confirmed.** UART-4 recorded bare `CONNECT`. **Unknown.** The native Connect ACK after that response. The utility's read path supplies no matching exchange. |
