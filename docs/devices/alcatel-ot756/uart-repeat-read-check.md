# Bounded UART repeat-read check (EEU-8)

## Input and scope

**Confirmed.** The headless run on 29 December 2026 (UTC) used Ogygia
`5a4b3ae8` and the external
TH42V-3EALRU1 image with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The requested block was `0x03800000–0x0380007F` on the emulated upper flash
bank, corresponding to image offsets `0x800000–0x80007F`. The ROM block's
SHA-256 is `820eb3882ae6e667aeba118c3bc3eaefd2fcfa7288488723d734757d35c4b29e`.
The client had only the loopback UART 0 endpoint. A separate offline verifier
read the ROM file. Easy-EU was outside scope.

**Confirmed.** The run cold-booted with the documented diagnostic cable and
alarm inputs, no SIM, no startup settings preset, and the normal 2,000 guest
instructions and four raw ticks per quantum. The virtual UART clock multiplier
was 16 and Fast NOR was enabled. The writable NOR started from a private copy
of `run-018/phone.nv` with SHA-256
`d06b27ef9101c3f8e91d0b9ba4e0fdc796ddd271b14ee05e8858ec8b643d9402`.
The run logged native program/erase attempts and successful commits during
this boot. The starting copy already contained writes from `run-018`.

The observer ran the unchanged `scripts/dump_ot756_uart.py` with the
equivalent of this command. Repeat integrity uses two separate command-3
reads and validates the frame XOR and native status/length for each.

```powershell
./.venv/Scripts/python.exe scripts/dump_ot756_uart.py --tcp 127.0.0.1:19568 --region 0x03800000:128 --block-size 128 --reads 2 --max-attempts 2 --integrity repeat --transfer-baud 115200 --handshake-settle 5 --timeout 175 --output artifacts/devices/alcatel-ot756/eeu8/run-01/client
```

## Fresh run

| Finding | Evidence |
| --- | --- |
| **Confirmed.** UART 0 armed at quantum 8,602. The client started at 8,802 and received selector `1E`. | `run-01/progress.jsonl`, `run-01/wire.jsonl` |
| **Confirmed.** The guest acknowledged one command-3 request on sequence `02` after 14.10 s. The 195 s wall cap stopped guest execution at quantum 12,007. The run ended after 195.08 s including cleanup. | `run-01/wire.jsonl`, `run-01/run.json` |
| **Confirmed.** No data frame arrived. The client recorded a closed TCP endpoint and then refused another wire request in the invalidated session. The two attempt records therefore represent one transmitted request and zero samples. | `run-01/client/attempts.jsonl`, `run-01/comparison.json` |
| **Confirmed.** The guest attempted and committed **2,242 halfword programs** and issued **zero erase requests**. All programs followed the request ACK. Destinations ranged from `0x02800240` to `0x02E2018E`, outside the requested upper-bank block. No operation was pending when the run stopped. | `run-01/nor.jsonl`, `run-01/run.json` |
| **Unknown.** Whether this boot would have returned a valid block and accepted a second independent read. | No valid data samples were available for comparison. |

## Independent comparison of the earlier wire evidence

**Confirmed.** The archived `client-020` wire capture contains two distinct
command-3 requests for the same block, two native ACKs, and two valid replies.
The offline verifier decoded the two transactions, compared each reply to the
archived per-attempt file, and compared each 128-byte payload to ROM.

| Request and response sequence | Payload length | Bytes different from ROM |
| --- | ---: | ---: |
| `02` | 128 | 0 |
| `82` | 128 | 0 |

**Confirmed.** The pair took 687.87 s in archived run `020`, which recorded
25,811 completed NOR programs across seven sectors and no erases over its full
run. Those totals describe that whole boot. The archived pair confirms a second
independent upper-bank read under that configuration. Fresh repeated-read
completion remains open, as do full-image and physical-handset acquisition.

## Artifacts and longer test

The fresh capture and offline comparison are under the ignored directory
`artifacts/devices/alcatel-ot756/eeu8/`. The historical inputs are under the
existing `uart-cold-acquisition-20261029/` directory beside it.

| Evidence file under `eeu8/` | SHA-256 |
| --- | --- |
| `run-01/run.json` | `b11d392d93d86bfd2972676d74be80f603ce5db6b141be19f9740e602a727b77` |
| `run-01/wire.jsonl` | `6fa7bb7abbc7267fb38ba6fb0a9d954f26b0506b0335f152398a1c8c0e0ffb39` |
| `run-01/nor.jsonl` | `f0542bcdbae0908dd908c0ae783bd015440d523c2d4d205c88138630c8172272` |
| `historical-020-comparison.json` | `4807eeb739456bb501f97a8ab39ae6d744c7c4d41ac8098a7e216404f8df805a` |

**Inferred.** The fresh launch took about 117 s before negotiation and the
earlier pair took about 688 s after negotiation. These give a planning estimate
of about 805 s (13.4 min), or 40.3 min with the track's ×3 correction. The
longer run below was left unstarted. Expect a 128-byte acquisition and two
128-byte comparison samples on success. At the fresh log's roughly 244 bytes
per program and the earlier total of about 26,000 programs, the NOR log would
take about 6.3 MB (decimal), plus the isolated NOR file and small UART logs.
The comparison command also works on an incomplete run.

```powershell
$env:OT756_FIRMWARE = 'C:/firmware/ot756.bin'
$env:PYTHON_JIT = '1'
$checkPath = 'artifacts/devices/alcatel-ot756/eeu8'
$seedPath = 'artifacts/devices/alcatel-ot756/uart-cold-acquisition-20261029/run-018/phone.nv'
./.venv/Scripts/python.exe "$checkPath/run_check.py" $env:OT756_FIRMWARE $seedPath "$checkPath/run-02" --wall-seconds 950 --quanta 80000 --client-timeout 800
./.venv/Scripts/python.exe "$checkPath/compare.py" $env:OT756_FIRMWARE "$checkPath/run-02"
```

**Validation.** The focused UART CLI, protocol, RPC and acquisition selection
reported 123 passes and exited zero. Windows emitted a Unicorn access-violation
diagnostic during firmware fixture setup. A separate host-only run passed
all 86 CLI, protocol and acquisition checks. The longer live check was skipped.
