# OT-715 read-only serial client

## Scope and usage

**Unknown.** A raw flash-read operation for BF51G-1CALCN1. The binary
dispatcher exposes record and category getters, and its complete database
session exchange remains unverified. The client leaves flash range capture
disconnected from the live profile. The sole live data query reads the
manufacturer through `AT+CGMI`. It is for validation only.
[Guest verdicts](uart-guest-service.md#revised-verdicts) · [Native AT identification](ot715-serial-accessory.md#original-at-and-infrared-are-separate-routes)

**Confirmed.** The client probes with `AT` and requires an `OK` line.
`--probe-only` stops there. The default continues to manufacturer
identification. `--check-framing` also requests the transient V1.1 handoff
and checks for a valid Connect ACK. The profile supplies the fixed probe,
read command and link controls. There is no raw-command input. An operation
outside the read allow-list raises before transmission. Each invocation
records UTC timestamps, hex bytes and printable ASCII to a new transcript.
`--timeout` is in seconds per exchange and `--slow` multiplies it.
`--dry-run` creates a transcript with the exchange plan and opens no endpoint.
[Client source](../../../scripts/alcatel_serial_backup.py)

From the repository root, set `OT715_FIRMWARE` to the external BF51G-1CALCN1
image. The following launch uses a disposable output directory and a fresh
native boot. Run the client commands in a second shell once the emulator
reports Home.

~~~powershell
$uartOutput = "artifacts/devices/alcatel-ot715/uart4-$((Get-Date).ToString('yyyyMMdd-HHmmss'))"
.\.venv\Scripts\python.exe run.py $env:OT715_FIRMWARE --machine alcatel-ot715 --sim --headless --deterministic --fresh-nvram --max-quanta 27000 --output $uartOutput --at-socket wired=127.0.0.1:7150
~~~

~~~powershell
.\.venv\Scripts\python.exe scripts/alcatel_serial_backup.py tcp://127.0.0.1:7150 --profile ot715 --timeout 3 --slow 6 --probe-only
.\.venv\Scripts\python.exe scripts/alcatel_serial_backup.py tcp://127.0.0.1:7150 --profile ot715 --timeout 3 --slow 6 --check-framing
.\.venv\Scripts\python.exe scripts/alcatel_serial_backup.py serial:COM7 --profile ot715 --dry-run
~~~

**Confirmed.** TCP is restricted to literal loopback addresses or `localhost`.
The latter is mapped to `127.0.0.1` without a name lookup. `serial:COM7`,
`serial:/dev/ttyUSB0` and `/dev/ttyUSB0` select a local port through optional
pyserial. Supply `--transcript PATH` to choose a new log file. Without it,
the client prints the unique log path it created in the current directory.
[Host endpoint evidence](uart-exposure.md#1-host-endpoints)

**Inferred.** Start from a fresh text session for repeated framing checks.
The framing check can leave the guest in binary mode, and a TCP disconnect
does not change its UART modem inputs.
[Guest handoff](uart-guest-service.md#rom-comparisons) · [UART modem inputs](uart-exposure.md#4-line-settings-and-modem-signals)

## Profile and mock results

| Profile item | Evidence or choice |
| --- | --- |
| Wired port | **Confirmed.** `ot715` uses `wired` on guest UART0 at `0x0600A000`. [UART banks](uart-exposure.md#2-uart-banks) |
| Physical serial defaults | **Inferred.** 19,200 baud, 8 data bits, no parity and one stop bit use the wired UART compatibility settings. **Unknown.** The physical cable's required settings and modem-line behavior. [UART line settings](uart-exposure.md#line-settings-from-the-reference) |
| Probe and read allow-list | **Confirmed.** `AT` and `AT+CGMI` returned native responses on the loopback socket. The latter is the sole application data read admitted by the profile. [Probe and identification excerpts](#transcript-excerpts) |
| Framing | **Confirmed.** The ROM checks marker `7E`, XOR and a two-byte data length. The profile records the data and control types, Connect parameters, and the 260-byte ROM payload limit. It accepts the observed bare `CONNECT` result during the transient handoff. [ROM comparisons R1–R4](uart-guest-service.md#rom-comparisons) |
| Address map and binary read operations | **Unknown.** Flash read command and address range. The profile has no binary application operation or address map. [Guest verdicts](uart-guest-service.md#revised-verdicts) |

**Confirmed against the mock.** Tests covered the text probe and manufacturer
query, the V1.1 connection handshake (including a bare `CONNECT`), data
framing, checksum rejection, no transmit on a refused operation, dry-run,
and rejection of non-loopback endpoints. A test-only reader exercised chunk
capture, retry on a dropped reply, resume with a verified prefix, and abort
on checksum mismatch. Resume uses the committed offset and running SHA-256.
Completed mock capture writes `.bin` and `.json` with the range, chunk size,
elapsed seconds and SHA-256. Its progress line includes an ETA.
[Mock tests](../../../tests/test_alcatel_serial_backup.py)

## Bounded smoke runs

**Inferred.** The archived V1b checkpoint lacks the virtual cable and the
headless CLI lacks a checkpoint restore option, so the smoke used cold
boots. The 27,000-epoch cap gives `27,000 / 232 × 3 ≈ 349 s`, within the
10-minute limit. Each run also had a 360-second wall cap.
[Checkpoint compatibility and speed](uart-exposure.md#5-checkpoints)

| Run | Result | Stop |
| --- | --- | --- |
| 1 · Cold boot with the guest NOR set read-only | **Confirmed.** It trapped at epoch 1,760 after 1.59 s, on an unmapped/protected 2-byte access at `0xFFFFFFFA` (access code 21, reported value `0`). No socket client ran. **Inferred.** Rejection of native startup NOR writes likely contributed, given the read-only policy and the successful disposable boot. | Trap. Neither budget cap was reached. [NOR policy](../../../src/ot715/flash.py#L300) |
| 2 · Cold boot with fresh, in-memory NOR | **Confirmed.** A passive `BootMeasurement` observer recorded native Home at epoch 11,040 (32.91 s from the observer's reset). The existing `wired` bridge listened on `127.0.0.1:31834`. The two client invocations ran in order, with an 18 s deadline per exchange. The probe returned `OK`, identification returned `ALCATEL` followed by `OK`, and the guest sent bare `CONNECT` in response to the handoff. | The framing exchange hit its 18 s deadline. The emulator stopped when both clients exited, after 57.89 s at epoch 21,824. Neither emulator budget cap was reached. [Home observer](../../../src/ot715/boot_measurement.py#L148-L176) |

**Confirmed.** The first client version waited for a line terminator after
`CONNECT`. That byte did not arrive and the client never sent the binary
Connect frame. The final client handles the observed result word and the
mock verifies the following Connect/ACK exchange. **Unknown against the
guest.** The revised branch's Connect ACK and subsequent binary
application replies. The two permitted emulator runs are exhausted.

### Transcript excerpts

**Confirmed.** All ten probe lines and the first 30 identification lines
are below. Column spacing is compacted. Full transcripts and run metadata
are in the local temp directory `ogygia-uart4-h9r3nskm`. In the remainder
of the identification transcript the guest completed `OK`, echoed the
handoff command, and sent the seven bytes `43 4f 4e 4e 45 43 54`
(`CONNECT`) with no trailing bytes before timeout.

~~~text
profile=ot715 endpoint=tcp://127.0.0.1:31834 timeout=18s dry_run=False plan=probe
2026-12-29T02:01:31.209+00:00 TX 41 54 0d |AT.|
2026-12-29T02:01:31.241+00:00 RX 41 |A|
2026-12-29T02:01:31.247+00:00 RX 54 |T|
2026-12-29T02:01:31.247+00:00 RX 0d |.|
2026-12-29T02:01:31.258+00:00 RX 0d |.|
2026-12-29T02:01:31.262+00:00 RX 0a |.|
2026-12-29T02:01:31.266+00:00 RX 4f |O|
2026-12-29T02:01:31.269+00:00 RX 4b |K|
2026-12-29T02:01:31.271+00:00 RX 0d |.|
~~~

~~~text
profile=ot715 endpoint=tcp://127.0.0.1:31834 timeout=18s dry_run=False plan=probe, manufacturer identification, binary connection handshake
2026-12-29T02:01:31.485+00:00 TX 41 54 0d |AT.|
2026-12-29T02:01:31.486+00:00 RX 0a |.|
2026-12-29T02:01:31.506+00:00 RX 41 |A|
2026-12-29T02:01:31.510+00:00 RX 54 |T|
2026-12-29T02:01:31.511+00:00 RX 0d |.|
2026-12-29T02:01:31.519+00:00 RX 0d |.|
2026-12-29T02:01:31.523+00:00 RX 0a |.|
2026-12-29T02:01:31.528+00:00 RX 4f |O|
2026-12-29T02:01:31.531+00:00 RX 4b |K|
2026-12-29T02:01:31.533+00:00 RX 0d |.|
2026-12-29T02:01:31.533+00:00 TX 41 54 2b 43 47 4d 49 0d |AT+CGMI.|
2026-12-29T02:01:31.535+00:00 RX 0a |.|
2026-12-29T02:01:37.299+00:00 RX 41 |A|
2026-12-29T02:01:37.303+00:00 RX 54 |T|
2026-12-29T02:01:37.306+00:00 RX 2b |+|
2026-12-29T02:01:37.311+00:00 RX 43 |C|
2026-12-29T02:01:37.314+00:00 RX 47 |G|
2026-12-29T02:01:37.317+00:00 RX 4d |M|
2026-12-29T02:01:37.320+00:00 RX 49 |I|
2026-12-29T02:01:37.323+00:00 RX 0d |.|
2026-12-29T02:01:37.326+00:00 RX 0d |.|
2026-12-29T02:01:37.330+00:00 RX 0a 41 |.A|
2026-12-29T02:01:37.331+00:00 RX 4c |L|
2026-12-29T02:01:37.332+00:00 RX 43 |C|
2026-12-29T02:01:37.334+00:00 RX 41 |A|
2026-12-29T02:01:37.335+00:00 RX 54 |T|
2026-12-29T02:01:37.336+00:00 RX 45 |E|
2026-12-29T02:01:37.337+00:00 RX 4c |L|
2026-12-29T02:01:37.338+00:00 RX 0d |.|
~~~
