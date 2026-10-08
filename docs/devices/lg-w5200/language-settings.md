# Language confirmation and saved-preference compatibility

The practical keyboard route from the main screen is **F1 → click phone 4 →
phone 3 → phone 4**. From Russian, **Down once → Enter** selects English;
**Backspace (C)** goes back. Wait for each screen to open and use clicked phone
digits, since the default PC numpad follows phone geometry. Other languages use
Up/Down then Enter. **Phone → Change language** only shows this guide.

The normal firmware sequence Menu -> Settings (4) -> Phone settings (3) ->
Language (4) -> English (second row, Down then OK) now completes. The original
GUI uses English and restores that preference after reboot. Physical keypad
shortcuts open the settings submenus; the language radio list uses Down/OK.

## Reported failure and bounded audio policy

The preserved user snapshot stopped at native task 8, PC `0x01210FB6`, with a halfword
read from `0x0000002C`. The original SMAF synthesizer was preparing the confirmation
sound after language selection. Original initialization deliberately zeroes five
track pointers; parsing the 239-byte MTR1 score fills only slot 0 and sets active
mask 1. Earlier loops honor the active mask; this later loop dereferences absent
slots. Original instructions and the reference C agree. This is not failed
language allocation or an unaligned CPU load.

The historical low-address bus behavior remains unknown. The emulator keeps
low-page reads and instruction fetches protected. This confirmation resource
is outside the bounded Composer score device
described in [Composer playback](composer-audio.md), so the separate
`mmio.unsupported_smaf_failure` policy returns failure (-1) at the verified
native audio-start boundary, letting the original caller reset, mute,
switch off the amplifier and return. It does not fabricate successful playback,
clear guest request bits, change the language preference, or replace GUI code.

`mmio.unsupported_smaf_failure=true` enables this default, tentative device
compatibility policy. Disabling it retains strict diagnostic behavior for further
hardware investigation. Its scope requires:

- Original Thumb start-entry and caller/error-path instruction fingerprints.
- Validated native task 8 context and channel 4 state/format/start-request agreement.
- Consistent resource header, pointer, bounded length, repeat and volume arguments.
- A checksum-valid MMMD container with the recognized format-0 MTR score framing.

ATR audio tracks, unknown/malformed containers, unrelated callers and other
channels do not match. Host mute, speaker failure and output volume do not decide
whether the guest receives this response. Supported original sampled audio and
host key clicks retain their existing behavior. The unsupported synthesized
confirmation sound is currently unavailable; this change does not implement
SMAF instruments or claim historical hardware failure semantics.

`audio.start_policy` records each explicit failed score startup. In the validated
language run two score transactions took the original reset -> mute -> amplifier
off -> return path on the same native task and with the original stack restored.
All 16 key callbacks returned. The guest retains a start-request bit at the final
snapshot; this is not a pending stop or a host-generated acknowledgement.

## Saved settings and the second compatibility gap

The original getter/setter `sub_13AEB0`/`sub_13AEBC` uses byte `0x081325BA`. The original
resource table `0x0800C45C` maps value 0 to the Russian token and value 1 to English;
`sub_530A0` also updates byte `0x080D7A55`. The confirmed run changes both to 1. The
original save helper sends the settings block to native task 63 and its data
appears in NVRAM. Record placement is dynamic and is not hardcoded by the emulator.

Rebooting saved NVRAM exposed another branch of the already supported packed NOR
writer. ARM LDRHNE at file offset `0x1FEFA8` reads an odd source address in main RAM
while handling an odd destination. Its following original instructions discard
the high source byte and form `(source_low_byte << 8) | 0xFF`, decrement the
NOR destination to an even address and consume one source byte. The captured
example reads source byte `0x1F` and constructs halfword `0x1FFF`.

The existing `bytewise-scoped` halfword policy now admits that exact configured
site as well as the existing trailing repair site `0x1FEFFC`. It verifies the complete
surrounding instruction sequence, ARM/NE condition, distinct register operands,
odd destination, mode != 2, mask register `0xFF`, and source extent inside configured
RAM. Other odd halfword reads still diagnose unsupported ARMv4 behavior. This is
a scoped compatibility choice, not a general architectural claim about ARM7 odd
LDRH. Synthetic instruction tests prove the original instructions retain only
the low byte and preserve flags, and reject mismatched sites/predicates/code.

## Verification and reproduction

`artifacts/devices/lg-w5200/language-reported` preserves the original crash. The source runs in
`artifacts/devices/lg-w5200/language-final` and `artifacts/devices/lg-w5200/language-reboot-fixed` validate original
English menu frames, preference bytes equal to 1, callback completion and native audio
cleanup. The latter boots a separate copy of an earlier English test's saved settings;
the user's NVRAM remains untouched.

```powershell
.\.venv\Scripts\python.exe scripts/validate_language_ui.py C:\path\to\firmware.bif --output artifacts/devices/lg-w5200/my-language
.\.venv\Scripts\python.exe scripts/validate_language_ui.py C:\path\to\firmware.bif --nvram artifacts/devices/lg-w5200/my-language/phone.nv --check-saved --output artifacts/devices/lg-w5200/my-language-reboot
$env:W5200_FIRMWARE='C:\path\to\firmware.bif'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_language_firmware.py tests/test_audio_policy.py tests/test_cpu.py
```

The validator uses SDL dummy and simulated physical scancodes, follows the
firmware's normal menus and waits for its own popup timer. It asserts the original
language state, all key callback returns and each observed native cleanup return.
`tests/test_language_firmware.py` repeats selection and a separate saved-NVRAM
boot. This validates persistent phone settings, not a complete host save-state
slot. No firmware image, reference C, captured resources or saved settings are
compiled or embedded into the emulator.

At the language-persistence checkpoint, the complete suite passed 542 checks in 83.83 seconds with the external firmware. This includes the normal UI language change and an independent saved-English reboot, both CPU observer backends, original audio-wave output and the existing bootstrap/key/AT regressions.
