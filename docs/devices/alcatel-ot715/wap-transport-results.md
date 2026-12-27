# OT-715 V4 transport results

**Confirmed. Delivered with differences.** The native browser established
WSP, displayed the compiled two-card fixture's first card, and posted the
typed form value. It rejected the text WML deck. The verified browser-idle
archive and the READY verdict from `e68dc518` supplied the preflight
inputs. [Readiness](wap-bearer-boundary.md#verdict)

## Adapter and controls

**Confirmed.** The existing `--wap-udp-adapter`, `--wap-udp-replay`,
`--wap-udp-trace` and loopback guard now have a shared host transport.
OT-715 exposes capture and replay through the headless CLI and live UDP through
Ogygia's Internet menu. Its stack-facing
hooks are the five WDP platform operations selected in V2. Open schedules
the native `0x11` queue event through `0x03E7A9AC`. The receive pump at
`0x03E6A864` checks the native WAP task and stack, calls the original
packet-ready entry `0x03E5ACF6`, and restores the interrupted caller
registers and CPSR on return. The WDP pull bounds the copy by the guest
capacity. Host socket polling and replay occur after the machine advances
a quantum. The test used only `127.0.0.1:9201` and the terminal receiver.
[WDP boundary](wap-bearer-boundary.md#v23-adapter-placement)

| Flag-off control | Result | Label |
| --- | --- | --- |
| OT-756 | Epochs 466,839 → 467,381, POST handoff 466,869, zero NOR operations. The normalized state and all 15 changed NOR sectors match the two ledger digests. The 512 post-handoff epoch cap fired. | Confirmed |
| OT-715 | Quanta 153,120 → 156,512, zero NOR programs and the same `0%` LCD frame as the V1 preflight baseline. The entire archive matches after excluding `created_utc`. Stopped at the matching wait frame. | Confirmed |

[Control hashes and run caps](../alcatel-ot756/speed-ledger.md#v4-delivery-and-flag-off-controls)

## Stages

All delivery runs began at `C:/tmp/ot715-ready-profile/browser-idle.ppst`
(quantum 153,120). The output directories below are relative to `C:/tmp`.
The resume commands use the PowerShell function in the
[run commands](#run-commands). A fresh invocation establishes its own
receiver session from the clean browser archive.

| Stage | Result | Label | Evidence | Resume command |
| --- | --- | --- | --- | --- |
| W1. Session | Passed | Confirmed | Receiver Connect, native state 2 and guest Ack. `ot715-v4-w1/end.ppst`, q157,624. Socketless W1 replay matched the trace byte for byte. | `Invoke-Ot715WapStage session 24 12000` |
| W2. Text deck | Rejected after a delivered and acknowledged Reply | Confirmed | The LCD showed `数据未被支持` (Data not supported). `ot715-v4-w2/end.ppst`, q158,778. | `Invoke-Ot715WapStage deck 36 14000 @('--receiver-profile', $textProfile)` |
| W2. Compiled deck | Passed | Confirmed | Receiver logged a 138-byte WSP Reply as `application/vnd.wap.wmlc`. The guest acknowledged it and painted the first card. `ot715-v4-w2-compiled/end.ppst`, q158,778. | `Invoke-Ot715WapStage deck 36 14000` |
| W2. Bundled profile | Passed | Confirmed | `profiles/ot715.json` selected compiled WML directly. The 138-byte Reply was acknowledged and the LCD hash matched the original compiled run. `ot715-wml-default-profile/end.ppst`, q158,778. | `Invoke-Ot715WapStage deck 36 14000` |
| W3. Form POST | Passed on the automated repeat | Confirmed | Receiver decoded `[["message", "Hi there+"]]`. The guest acknowledged the 102-byte compiled WSP Reply and painted the acknowledgement. `ot715-v4-w3-repeat/end.ppst`, q161,520. In the first attempt the POST arrived before the wall cap and the acknowledgement paint remained pending. `ot715-v4-w3/end.ppst`, q160,435. | `Invoke-Ot715WapStage form 90 24000 @('--submit-form')` |
| W4. File leg | Not applicable: no file input found | Confirmed | No file leg ran. V1's device-wide attachment capability remains Unknown. | — |

## Session

**Confirmed.** The first datagram left at quantum 156,507. It was a 485-byte
class-2 WTP Invoke with TID `0x1521`, GTR and TTR set and WSP Connect
`01 10` (version 1.0). The first nine bytes were
`0e 15 21 12 01 10 1b 83 41`. Its SHA-256 is
`1998811c333335080c2a192c6d0b06d5e779346e439c769a4489edc0d45e2455`.
The complete datagram is in the first `out` record of
`C:/tmp/ot715-v4-w1/wap-udp.jsonl`. The Connect contained 27 capability
bytes and 449 header bytes.

```text
03 80 be 40 03 81 be 40 02 82 b0 02 83 03 02 84 01
09 86 10 78 2d 75 70 2d 31 00
```

**Confirmed.** The guest offered 8,000-byte Client and Server SDUs, protocol
options `0xB0`, Method MOR 3 and Push MOR 1. The extra `0x86` entry is
retained above as wire bytes. The receiver allocated session 1 and
returned capabilities `03 81 be 40 03 80 89 30`, comprising Server SDU
8,000 and Client SDU 1,200. The guest matched the peer and local port in
the original WDP dispatch, stored session state 2 at
`0x03EBB440` in context `0x030D03C8` at quantum 157,364, and sent
WTP Ack `18 15 21`. The W1 replay reached the same state and epoch
without a socket.

## LCD and POST evidence

**Confirmed.** The bundled profile rerun and the original compiled deck run
produced the same LCD SHA-256
`46a8d240a6be04a6d73c6244c676b320e8d36b60acaea1897032ed1cfa181216`.
The final capture `C:/tmp/ot715-wml-default-profile/016-endpoint.png`
reads as follows with the original line break in the link.

```text
WML check
First card. Next
card
```

**Confirmed.** The native form editor displayed `Hi there+` before
submission. The received WSP POST used TID `0x14D0` and URL
`http://origin.test/submit`. The 21-byte urlencoded body was
`message=Hi%20there%2b`. The receiver decoded the literal plus sign
and the space. Its acknowledgement frame
`C:/tmp/ot715-v4-w3-repeat/037-endpoint.png` reads as follows.

```text
Form receive
The receiver
logged the
submission.
Open form
```

## Text WML rejection

**Confirmed.** The receiver sent WSP Reply `04 20 01 88` for text WML
and `04 20 01 94` for compiled WML. Both Replies were acknowledged with
WTP `18 15 22`. Here `0x20` is OK, `0x01` is the header length, and
`0x88` and `0x94` are the WSP media short-integers. The original V4 traces
and the follow-up traces agree. [Media encoding and receiver sources](wap-receiver-runbook.md#wire-evidence)

| ROM path | Observed or decoded behavior | Label |
| --- | --- | --- |
| `0x03E92268–0x03E92296` | Outbound encoding recognizes both MIME names. This is the routine previously identified in V1 as the WML media dispatch. | Confirmed |
| `0x03E9464A` → `0x03E9288C` | The inbound WSP Reply parser calls the Content-Type decoder. At q158,268 the decoder received one byte, `88` for text or `94` for compiled. R0 at `0x03E92914` held the decoded media integer. | Confirmed |
| `0x03E9293A–0x03E92940` → `0x03E929B0` → `0x03E92A76–0x03E92A78` | Text media `0x08` reaches the default case, which stores internal type 0. The LCD then displays `数据未被支持` (Data not supported), a string at `0x03F67926`. | Confirmed |
| `0x03E929D8–0x03E929DC` → `0x03EB8A54` | Compiled media `0x14` stores internal type 1. At q158,312 the browser entered the WBXML parser from LR `0x03E942C9` and rendered `WML check` and `First card. Next card`. | Confirmed |
| `0x03E928C8–0x03E928F2` → `0x03E92706` | The alternate literal-MIME classifier recognizes `application/vnd.wap.wmlc` at `0x03ECF78B`. There is no text-WML match and the fallback at `0x03E92888` returns zero. Charset parameters are processed after media classification at `0x03E92A86–0x03E92AB0`. | Confirmed |

**Confirmed.** On this ROM, the text WML reply is rejected during media
classification, before its deck body is parsed. The receiver's two encodings
already select their respective media correctly. The compiled reply is the
working choice for the OT-715 fixture. Each follow-up began from the same
browser-idle archive and stopped after the method reply and LCD settle.
[Follow-up caps, captures and commands](../alcatel-ot756/speed-ledger.md#w2-media-decoder-follow-up)

## Unknowns

| Item | Open question | Label |
| --- | --- | --- |
| File leg | V1 found no file input in the traced tables. Other native attachment paths remain open. | Unknown |

## Validation

**Confirmed.** The focused OT-715 CLI, boot-observer, WDP, OT-756 adapter
and reference receiver checks passed 198 tests and 12 subtests. Four
existing CLI symlink checks were skipped because this Windows session
could not create symlinks. The live and replay checks used the original
KK188451 ROM and native browser. The two disabled controls are recorded
separately in the ledger.

**Confirmed.** In the follow-up, enabling the Internet menu's controller in
the headless fixture delivered the compiled Reply and produced the same LCD
hash as the W2 run using the CLI adapter. This run used the original KK188451
firmware and the unchanged terminal receiver. The window tests also verified
that the menu routes the toggle to the OT-715 session and that the gateway
probe exchanges WSP 1.0 Connect and Disconnect with the receiver.

## Run commands

**Confirmed.** The retained headless driver performs native keypad
navigation and uses the V3 receiver on a local socket. Use a fresh
timestamped output directory per invocation. The archive contains guest
state, and the receiver keeps its session in the host process.
For the text comparison, prepare `$textProfile` using the profile-copy steps
in the receiver runbook. The driver starts its own receiver on port 9201.
[Text WML profile setup](wap-receiver-runbook.md#select-a-receiver-profile)

```powershell
$env:OT715_FIRMWARE = 'C:\firmware\___103_KK188451 (BF51G-1CALCN1).dat'
$env:PYTHONPATH = 'src;scripts;.venv\Lib\site-packages'
$browserIdle = 'C:/tmp/ot715-ready-profile/browser-idle.ppst'
function Invoke-Ot715WapStage($Stage, $Seconds, $Epochs, $Options = @()) {
    $destination = 'C:/tmp/ot715-v4-' + $Stage + '-' + (Get-Date -Format yyyyMMdd-HHmmss-fff)
    py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-v4-tools/trace-wml-profile.py --firmware $env:OT715_FIRMWARE --checkpoint $browserIdle --out $destination --stage $Stage --seconds $Seconds --epochs $Epochs --wap-udp-adapter 127.0.0.1:9201 @Options
}
```

**Confirmed.** Replay from the same browser-idle epoch uses the original
W1 trace as input.

```powershell
py -V:Astral/CPython3.14.7 -u C:/tmp/ot715-v4-tools/drive.py --firmware $env:OT715_FIRMWARE --checkpoint $browserIdle --out C:/tmp/ot715-v4-w1-replay-repeat --stage session --seconds 24 --epochs 12000 --wap-udp-replay C:/tmp/ot715-v4-w1/wap-udp.jsonl
```

The earlier skipped attempt remains in commit `4872b683`.
