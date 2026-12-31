# LG W5200 WAP transport

LG's service manual assigns Class 10 GPRS to the G5200 variant only. The W5200
uses GSM circuit-switched data (CSD) for its documented dial-up WAP profile.
[LG service manual, section 2.1](https://www.manualslib.com/manual/732847/Lg-G5200.html?page=9) · [LG W5200 user guide](https://gscs-b2c.lge.com/downloadFile?fileId=KROWM000029347.pdf#page=66)

## Native observations

On `W5200P16_7_V309_040827.bif` (SHA-256
`a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`),
the stock Internet menu opens the WAP browser. A Continuous profile with
security off uses WTP and a WSP 1.0 Connect, followed by a WSP GET of
`http://wap.test/` and acknowledgements of the replies. The original LCD draws
the reference gateway's 138-byte compiled WML deck. Selecting **Next card**
draws the second card from that deck. Confirming the native exit prompt returns
to the handset's Internet menu.

Task 75 sends its data requests to task 57 through the original Thumb message
send at file offset `0x296d8`. The BIF maps file coordinates from `0x00fffff8`.

| Thumb return offset | Event | Payload | Observed use |
| --- | --- | --- | --- |
| `0x282ac5` | `0x4905` | 108 bytes | Start. The scoped CSD profile supplies a zero first byte. |
| `0x281eb5` | `0x4903` | 24 bytes | Send a UDP datagram. |
| `0x27e9b9` | `0x4902` | 4 bytes | Release a receive credit. |
| `0x282e49` | `0x4907` | 1 byte | Firmware PPP stop request path. |
| `0x27f193` | `0x4701` | 1 byte | Task 75 notifies task 64 after browser exit. The observed menu exit uses this path without a PPP stop request. |

The send descriptor contains two IPv4 addresses, two little-endian ports, a
payload length, a leading offset, a used span and an indirect buffer pointer.
Task 75's receive path accepts the same layout with addresses and ports reversed.
In the run without the adapter, the handset followed its original unavailable
call route.

## Inferred interface and virtual inputs

The opt-in adapter checks the image, native caller, task, event and size before
consuming requests. It forwards plain connection-oriented port `9201` datagrams
unchanged through the shared UDP transport. The emulator supplies a virtual
start reply (`0x4906`), send completion (`0x4904`), receive indication (`0x4901`)
or stop indication (`0x4908`) from task 57. It uses the original RTOS message
allocator and queue sender. The original buffer allocator (`0x26264`) and free
routine (`0x26370`) preserve the guest heap contract. The native browser
acknowledges received buffers before the adapter delivers the next one.

The host socket substitutes for the CSD and PPP link. The emulator supplies no
modem dialing, RF, or online service credentials. The phone's WTP, WSP, WML
parser and keypad remain the firmware's own. The scoped browser-exit message
also releases the virtual bearer so the idle handset can be saved. Internet is
off at startup unless explicitly enabled, and loopback is the default gateway.
The shared gateway settings also allow an explicitly selected non-loopback
endpoint.

**Listen to dial-up** optionally renders the virtual start event as connection
tones and short prefixes of forwarded and delivered datagrams as distinct FSK
bursts. It follows the actual timing and direction of the bridged traffic.
The synthesized audio plays through the host speaker at the emulator volume.
`audio.wav` continues to capture handset audio only.

## Headless verification

Use the same firmware input documented for the device. The regression starts
with fresh phone storage, enters the profile using the native keypad and text
handler, checks both LCD frames, and verifies the emitted UDP traffic against
the WSP 1.0 reference receiver. [Internet setup](README.md#internet)

```powershell
$env:W5200_FIRMWARE = 'C:\firmware\W5200P16_7_V309_040827.bif'
$env:PYTHON_JIT = '1'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_w5200_wap_udp.py
```

Headless adapters write `wap-udp.jsonl` to the run output by default.
`--wap-udp-trace` selects a new path. `--wap-udp-replay` injects capture ingress
by its original scheduler quanta and uses no socket. Reproduce the same initial
storage, timing and input when collecting and replaying a trace.
