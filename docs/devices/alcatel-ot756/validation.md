# OT-756 firmware validation

The full repository regression at `c0f97ec7bf85135a683c34764125971b204bf5e5`
ran on 4 December 2026 with 64-bit CPython 3.15.2 on Windows. The OT-756
test modules recorded **8,872 passed, 2 skipped, zero failed or errored**.
The two skips were resource-inspector tests that require Windows permission
to create file and directory symbolic links.

The run used the external 16 MiB TH4 KT18EK00 full image, product
`TH42V-3EALRU1`, with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The OT-756 native clock-history helper was built from the tested source.
FFmpeg and ffprobe were available for the offline media checks.

## Verified coverage

| Area | Representative check |
| --- | --- |
| Native firmware execution | The original receive IRQ interrupts native base-zero bootstrap allocation. [UART test](../../../tests/test_ot756_uart.py) |
| Boot and saved state | Home notices require the native initializer, its return, and a committed foreground owner. Archive checks exercise policy identity, validation before adoption, and supported historical layouts. [Boot progress tests](../../../tests/test_ot756_boot_progress.py) · [UART clock state tests](../../../tests/test_ot756_uart_clock_archive.py) |
| Input and transfer | The URL editor wake checks require the original NOR read-return context and blocked GUI ownership. File-menu and transfer-session tests verify native ownership boundaries and host action delivery. [Text wake](../../../tests/test_ot756_text_wake.py) · [File menu](../../../tests/test_ot756_file_push_menu.py) · [Transfer session](../../../tests/test_ot756_file_push_session.py) |
| Offline export | FFmpeg chapter escaping, inter-track gaps and a lossless PCM round trip passed. [Sound anthology test](../../../tests/test_ot756_sound_anthology.py) |

These checks combine firmware-backed execution and controlled fixtures. Native
screen, playback and peripheral acceptance are documented by route.
[Compatibility results](OT756_STATUS.md)

## Running the device tests

Supply the supported external image and keep firmware, generated helpers and
test output outside commits. Set `OT756_FFMPEG` to the external `ffmpeg.exe`
with `ffprobe.exe` available beside it for offline media coverage.

```powershell
$env:OT756_FIRMWARE='C:\firmware\ot756-full.bin'
$env:SDL_VIDEODRIVER='dummy'
$env:SDL_AUDIODRIVER='dummy'
.\.venv\Scripts\python.exe -m pytest tests -o 'python_files=test_ot756*.py' -p no:faulthandler
```

The full repository command also runs shared tests outside the device-specific
file pattern. [Project validation instructions](../../../README.md#build-and-validate)
