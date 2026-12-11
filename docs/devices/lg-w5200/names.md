# Names and the right softkey

The historical reported Names crash was a host key-mapping problem. The upper-right
virtual button sent `Back`/raw 15. On the original home screen, its short
release starts Voice Memo. At the time of that report, initialization trapped at
0x011F3ECE. The right softkey that opens Names is raw 21.

The default upper-right button reads **Back** and sends Soft2/21, which opens
Names from the idle screen. Physical **F11** sends the same key; F3 cycles host save-state slots. **Clear / C**
remains separately accessible beside the volume buttons and through Backspace;
the legacy logical/config key name `Back` is retained so existing editor bindings and scripts still work.
The default virtual keypad has 28 controls in ten rows.

## Original key evidence

In the firmware-built idle key table, each raw key's slot byte is at
0x08141A44 + 8 * key and its resolved resource pointer at slot + 4:

| Raw key | Resource | Original ROM row | Result |
| --- | --- | --- | --- |
| 21 | 0x06F6, type 22 | 0x013CB070: `15 00 8F 21` | 0x218F, Names |
| 15 | 0x0719, type 24 | 0x013CB528: `0F 00 00 21 C8 21 C7 21` | no initial action, 0x21C8 hold, 0x21C7 short release |

The original idle dispatcher handles 0x218F by opening the phonebook handler
at 0x011DD18D. It handles 0x21C7 by selecting mode 3 and opening the Voice Memo
handler at 0x011F3D59. The decompiler corroborates this in its idle event cases
8591 and 8647 (reference C lines 330274-330315); the actual key table and
executed instructions are stronger evidence. In the Names menu, resource
0x06B7 maps both 21 and 15 to 0x2186 (Back), which explains why Clear sometimes
appeared to act as the right softkey.

## Voice Memo initialization

The Clear/C hold report and a headless V309 replay with a local test SIM
reached the same Thumb instruction, `LDRB r1,[r1,#0x0E]` at `0x011F3ECE`,
in task 64 while raw key 15 was still down. The one-byte read at `0x0000000E` failed
with `r1=0`. The original constructor clears its 0xE4-byte object, takes r1
from the cleared field at object offset 0x28, and stores the incoming message's
context into that field later at `0x011F3F10`. The replay captured the real
context pointer `0x08132440` in the message payload at offset 0x10.

The compatibility hook uses that incoming pointer for the early load. It
checks the firmware SHA-256, Thumb opcode, allocation and message pointers,
the still-empty context field, and the RAM bounds. The original instruction
reads the byte and the original constructor performs the later store. Other
invalid accesses remain diagnostic.

The headless regression checks that a physical Backspace press held on the
original Home screen reaches the guarded read and produces a native LCD
update before release. The original recording screen and countdown were
observed. Microphone capture and saved memo playback remain outside this
validation. Run it with `W5200_FIRMWARE` set and
`python -m pytest tests/test_voice_memo_firmware.py`.

## Reproduction

Use an external firmware image and isolated runtime data:

```powershell
.\.venv\Scripts\python.exe scripts/validate_names_ui.py C:\path\to\w5200.bif --output artifacts/devices/lg-w5200/names
$env:W5200_FIRMWARE='C:\path\to\w5200.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_names_firmware.py tests/test_display_input.py
```

The runtime validator uses the default bindings and simulated SDL mouse and physical-scancode
key events; it never substitutes phonebook UI or injects a semantic GUI event.
Firmware and saved phone data remain external inputs. Regression tests skip
when W5200_FIRMWARE is absent.


The Names correction checkpoint on 2026-09-14 passed 148 relevant checks,
including the new Names regression, with external firmware enabled. A separate
copied-NVRAM run inserted the SIM
through F9 and passed the same 18-callback sequence, three Names menu opens,
and Search/Back/reopen comparisons. Neither run entered Voice Memo; the source
NVRAM was unchanged. The test waits for the original next-key descriptor as
well as the frame change, avoiding keys during graph installation.

At the original Names checkpoint, both debug and release packages passed
Names/Search/Back/reopen through the then-current F3 binding and rendered
matching original phonebook frames. The package validator below now uses F11,
which preserves the same native right-softkey code 21. Run:

```powershell
.\.venv\Scripts\python.exe scripts/validate_names_package.py C:\path\to\w5200.bif --mode debug
.\.venv\Scripts\python.exe scripts/validate_names_package.py C:\path\to\w5200.bif --mode release
```

These package checks use deterministic test timing. Normal window runs retain
elapsed-host-time timers; the real-time SDL tests cover that production path.
