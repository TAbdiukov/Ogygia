# OT-715 Infrared and native AT access

## Connect

Infrared activation currently has no host AT endpoint. This is an intentional
coverage boundary: the native IrDA/IrCOMM link still needs host negotiation.
For native AT, use the separate wired channel below, or **Interfacing → Wired AT
→ Attach cable and reboot**, wait for boot, then select **Console** and send `AT`.

Start the phone with its external image and an explicit virtual wired cable:

```powershell
.\ogygia-release.exe C:\firmware\ot715.dat --sim --at-socket wired=127.0.0.1:7150
python examples/at-client.py 7150
```

The endpoint is **127.0.0.1:7150**, raw TCP, one client. Enter sends a CR-terminated
line. `AT` returns the original firmware's `OK`. `AT+CGMI`, `AT+CGMM`,
`AT+CGMR` and `AT+CGSN` query its manufacturer, model, version and handset
identity. Calls, live radio and arbitrary modem commands remain outside the
emulated hardware coverage; an existing command in the parser is not proof its
entire service route is supported. SIM presence is optional for identification.
Wait for startup to finish before sending commands. The original driver's
initialization discards early input; if an early command gets no reply, send
`AT` again after boot. Repeated identical configuration writes now preserve
incoming UART data and cannot trigger the preceding initialization trap.

`--at-socket wired=127.0.0.1:0` selects and prints a free port. Reset/load closes
the listener and client; reopen the endpoint afterward. This option supplies
an explicit boot-time virtual cable. It does not model cable hotplug. The
validated OT profile field `serial_cable` defaults to false; the CLI enables it
when requesting the endpoint. It requires factory-resource compatibility.

Infrared need not be enabled for wired AT. Original firmware rejects Infrared
activation while its wired transport is attached. Test the Infrared menu in a
separate run without a wired endpoint request.

The shared dedicated terminal uses `--at-console wired`. For the terminal running
the emulator instead, use `--at-stdio wired`, wait for boot, type `AT` and press
Enter. Replies on stdout come from the original firmware; diagnostics use stderr.
In the GUI, open **Interfacing → Wired AT** and choose **Attach cable and reboot**.
After rebooting, reopen **Wired AT** to choose a connection. The cable action then
reads **Detach cable and reboot**.
Detach retains committed phone storage, closes the endpoint, and restarts native
accessory detection with the cable absent; it does not emulate hotplug or replay
the launch-time endpoint request. A failed replacement retains the current guest.
Console, command line and socket are exclusive owners of the same native UART
adapter. The only advertised OT AT channel is `wired`.
Decoded UART1/SIR bytes belong to the IrDA/IrCOMM stack, whose host negotiation
is not implemented; raw AT is not advertised for Infrared. See
[shared AT interfaces](../../shared/at-interfaces.md).

## Why this boundary

`0600A814` is CR in native UART1's PL010-style bank. Original `03C1F264` sets
SIREN and clears low-power SIR. The emulator now implements the byte-register
banks, FIFOs, delayed transfers, modem signals and split IRQs described in
[UART evidence](ot715-async-serial.md). The original Infrared initialization
executes, rather than being replaced by a successful menu return.

The firmware contains an IrDA/IrCOMM stack. Optical/IrLAP/TinyTP negotiation
would add another protocol boundary before AT, so the host bridge uses the
phone's **original wired UART0 transport**. It supplies bytes only. There is
no host AT interpreter and no generated OK/identity response.

## Original producer and parser route

The explicit cable enters through the PMIC/factory accessory detector:

```text
PMIC E0 bit6 → original cable callback03C20FDA
  → logicalADC9/hardwarechannel7 → native1988 completion
  → original factory-bound classifier → class14 and accessory notification
  → 03DF1ABC → transport4500 event → 03E25CA6/UART0 open
host bytes → UART0 FIFO → IRQ24 → original RX software ring
  → 03C4C1E0 → native8014 event → 03C4D57C line assembly
  → 03C4C0A4 original parser → 03C4B938/native TX ring
  → UART0 DATA/IRQ25 → delayed host bytes
```

Original `03C647E6` requires DSR before attaching the receive callback; native
low`7F12` reads inverted CTS/DSR flags. The virtual peer asserts both, with
DCD absent. CTS-only allowed bytes into the ISR but left the AT parser detached.
Missing factory130B selects native fixed baud. Compatibility supplies selector7
only for the exact wired caller: the original switch configures divisor29,
nominal19200. No auto-baud result or parser success flag is fabricated.

The absent factory thresholds and connector inputs are explicitly provisional,
guarded compatibility policy. [Accessory source and guards](ot715-serial-accessory.md)
records the raw-code path and uncertainty. Original AT object, task events,
allocation, parsing, formatting and output all execute normally.

## Reproduce validation

Use new private output directories and the supported external image:

```powershell
python -O scripts/validate_ot715_serial.py C:\firmware\ot715.dat --output artifacts/devices/alcatel-ot715/serial-at
python -O scripts/validate_ot715_serial.py C:\firmware\ot715.dat --no-cable --output artifacts/devices/alcatel-ot715/serial-ir
```

Read-only native code probes require RX, line assembly, parser and TX calls for
each complete AT reply, together with actual UART byte counts. Complete state
restoration is followed by another native `AT` exchange after explicitly reopening its endpoint and connecting a new TCP client.
Protected code/resources and external image hashes are checked. Captures,
states, NOR and raw firmware remain outside commits.

The confirmed query replies are `ALCATEL`, `ONE TOUCH 715`, `V:10 3` and
`990715000000013`, each with native OK. The IMEI uses the existing guarded
numeric virtual factory identity; it is not a new AT-level substitution.

## Inactivity deactivation

Selecting Infrared again while active shows the original already-active notice;
it does not disable or restart the port. The phone arms its own one-shot timer
on activation. Its expiry dispatches event62, closes the UART through the
original driver and shows resource1600, the deactivation notice. A subsequent
selection activates the port again.

The Infrared validation runs three activation → already-active → expiry →
reactivation cycles. It checks the original popup requests, show returns, live
text resources and subsequent LCD writes, rather than treating a closed register
as proof that the notice appeared. It also saves an active port, restores it,
and verifies the same native expiry and notice.

To avoid waiting several minutes per test, the test-only helper moves the
already armed original timer forward in the native RTOS delta list. It preserves
every unrelated deadline; the original timer worker, IRQ, queued event and close
consumer execute normally. Production timeout settings are unchanged. Observed
native delay 255 converts to 55,251 counts; the real-time unit remains uncertain,
so this proves the lifecycle, not an exact five-to-ten-minute hardware timeout.

## Final-source validation, 2026-10-06

- Fresh SIM-present and SIM-absent runs each passed all five queries and another
  `AT` after full save/load, with original RX/line/parser/TX observations and
  exact incoming byte counts. Protected NOR and the external image were unchanged.
- Three native Infrared activation/already-active/expiry cycles and restored
  active-state expiry passed, including original resources 1599/2056/1600 and
  visible LCD notices. Re-selection did not duplicate an open or timer arm.
- Fresh native Killer Expo and language-persistence writer/cold-reader passed.
  The original startup sound capture retained SHA256
  `a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`.
- The final UART/host/whole-state selection passed 86 tests with no skips;
  shared CPU/memory/state/session/LG AT tests passed 197 with no skips.
- The first broad OT run recorded 4069 passes, 75 failures and four skips.
  All failures were outdated mock-device interfaces; their corrected selection
  passed 191 tests with four Windows symlink-privilege skips. A final broad run
  was stopped at the user's request after passing beyond halfway without a
  reported failure. It is incomplete, not an all-green full-suite result.
- Debug and Release built and passed staged/installed runtime self-tests.
  Both installed packages completed 30,000 quanta with repeated early AT input,
  then native identification queries: zero UART blocked accesses, overruns or
  dropped bytes. Both LG package smokes reached their native nonblank frame.

These are functional checks, not host-speed comparisons: parallel validation
load substantially changed wall time. Captures/reports are private artifacts
under each device; firmware, saves and build output are excluded from commits.

Remaining boundaries: optical SIR pulses, full host IrDA link, low-power SIR,
loopback, break, physical UART oscillator accuracy, auto-baud edge hardware and
cable hotplug are unsupported. Unknown register accesses remain diagnostic
blockers. Save states from the preceding idle-only UART policy are incompatible;
native persistent NOR remains usable.

## Shared endpoint validation, 2026-10-06

`tests/test_at_firmware_endpoints.py` used the supported external image and
boot-time cable to perform `AT` and `AT+CGMI` through the shared loopback socket,
then through the dedicated SDL terminal. Both returned the original `OK` and
`ALCATEL`. Read-only probes observed original RX, line assembly, parser and TX
calls for every reply; UART consumption matched each exact CR-terminated input.
Closing the terminal left the channel Off, and the external image hash was
unchanged. The OT case passed with a real SDL terminal window; the final
two-device selection passed both cases using SDL's dummy display. Protocol and
lifecycle checks do not substitute for screenshot inspection of the host UI.

The migrated `scripts/validate_ot715_serial.py` also passed a fresh SIM-absent
run using the shared manager and socket. All five existing queries retained
their original replies and RX/line/parser/TX evidence. After full save/load,
the manager closed the old endpoint and a newly opened socket completed another
native `AT`; protected NOR and external image hashes remained identical. The
private report is under
`artifacts/devices/alcatel-ot715/unified-at-native-proof/serial-report.json`.
This wired validation did not run new Infrared expiry cycles. UART1/SIR remains
an IrDA/IrCOMM protocol path without a supported host AT endpoint.
