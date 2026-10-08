# Local registration without network service

With `network.local_registration=true` (the default), an inserted, initialized
test SIM registers with one local simulated cell.
The original firmware leaves Searching and shows the configured local operator.
`--operator-name` / `sim.operator_name` overrides the built-in provider for both SIM
and network identity. The original idle screen limits labels to 11 characters;
SIM and AT retain all 16 supported characters. Names must be printable ASCII
without percent signs, which the native formatter reserves.

There is no real RF, network authentication, bearer, call, SMS or data service.
Original service establishment requests receive native unavailable cause 0x3203;
a dial attempt returns original NO CARRIER and leaves no active call. Unknown
messages are not silently changed into success. This does not claim complete
coverage of every menu or protocol. This local mobility policy opens no host network connection. Optional AT
endpoints have their own [host transport](../../shared/at-interfaces.md).

`--set network.local_registration=false` restores the earlier radio behavior.
Registration still requires card presence, verified PIN and original SIM
readiness. It uses the IMSI's three MCC digits and two MNC digits, matching the
synthetic SIM's EF-AD. Card removal clears native registration and operator.
Hot reinsertion can stall in the existing native SIM transport, also reproduced
with this policy disabled; restart the emulator for a fresh card initialization.

## Native contracts

Offsets are reference-file function offsets; the runtime loader adjusts them
for the image container. Absolute data pointers are not adjusted.

| Request | Native source → endpoint | Response | Behavior |
|---|---|---|---|
| 0501, 136 bytes | 61→19 | 0506, 168 bytes→61 | Local cell scan completion |
| 0505, 148 bytes | 61→19 | 0508, 168 bytes→61 | Registration after SIM readiness |
| 1802, 4 bytes | 21/23/24/26→19 | 180B, 8 bytes→requester | Unavailable service, cause 0x3203 |

All event numbers in this table are hexadecimal. Original sub_CEF0C defines the
registration payload: MCC/MNC at 0/2, LAC at 4, absent optional 132/20-byte records
at 8/140, cell at 160 and circuit-switched service at 162. Original 71BE8 consumes
it, 70A08 cancels search timers, and 72388 builds 124-byte 2F01 status. Original
GUI/AT fanout continues; the host supplies only its [operator record](local-operator.md)
in verified registered home-PLMN messages to those consumers.

Original CAE80's unavailable branch sets 3203 and CB42C constructs 180B.
Classes 1/2 map to protocol 3/task 21, class 4 to protocol 9/task 26, class 8 to
protocol 11/task 24 and remaining classes to protocol 15/task 23. Transaction,
initiator and source consistency are preserved/checked. Calls are tested through
the original AT parser; SMS/SS mappings have contract tests, not end-to-end claims.

Requests are consumed by tail-calling original 29AFA with original LR/SP and
native allocation ownership. Responses use 29740/296D8 on a safe native stack,
restoring stack bytes and complete CPU context only after the same task returns.
The queue is bounded and altered instruction contracts trap. Unknown messages
continue through existing handlers. No per-instruction observer is added.

## Validation

```powershell
$env:W5200_FIRMWARE='C:/path/to/firmware.bif'
.venv/Scripts/python.exe -m pytest -p no:faulthandler tests/test_network.py tests/test_network_firmware.py tests/test_battery.py
.venv/Scripts/python.exe scripts/validate_local_phone.py C:/path/to/firmware.bif --output artifacts/devices/lg-w5200/local-phone
```

The real-time SDL validation captures native idle pixels, checks original
operator/battery state, queries CREG/COPS, rejects a call and observes 1,000 further
firmware ticks without repeated mobility requests. The earlier ten-second
measurement used the former 100 Hz setting; current `650/3` Hz timing gives
about 4.62 virtual seconds for the same tick criterion. The separate network regression
checks all four native search timers, 1,600 ticks of stable registration, failure
context restoration, alternate operator naming and SIM removal. A round quantum
exercises bounded safe-point sampling recovery without bypassing RTOS locks.
Image-dependent tests skip when `W5200_FIRMWARE` is unset; those skips are not
passes. Recorded results belong to their development checkpoint.
