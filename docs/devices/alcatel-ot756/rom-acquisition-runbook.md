# OT-756 native ROM acquisition (ROM-A2)

**Confirmed.** This client uses ROM-A1's alloc-to-reply `0x03` read form
and the independent `0x29` checksum over each chunk. The `ot756` profile
reads the lower and upper 8 MiB banks in file order. The chunk ceiling is
1,000 bytes. The last chunk of each bank is 608 bytes. The client uses
numeric loopback TCP and the existing native diagnostic handshake.
[ROM-A1 specification](native-serial-flash-read.md#protocol-specification)

**Inferred.** EEU-8's NOR programs came from background filesystem work.
The valid read path excludes the NOR writer. That finding and the mapped
image coverage permit the read client. A live run still needs to start from
unmodified flash under read-only NOR, with the factory overlay off. Treat
any observed native program or erase attempt as a stop condition and keep its
address and guest context. A matching byte range alone is insufficient when
a NOR write or erase was recorded. Physical handset work remains out of
scope and requires separate review of flash endurance and irreversible
failure risks. [NOR attribution and coverage](native-serial-flash-read.md#background-write-investigation)

## Validation and duration

| Result | Evidence |
| --- | --- |
| **Confirmed.** Synthetic loopback matched 65,536 bytes byte for byte in 67 checked chunks. Total time was 0.461 s, with the first 3,000 bytes taking 0.0234 s. | `artifacts/devices/alcatel-ot756/rom-a2/mock-checks/test_full_chunked_image_and_st0/acquisition/firmware.bin.json` |
| **Confirmed.** The focused suite had 131 passes. It exercised a dropped reply, bounded retries after a bad payload or checksum, interruption and resume, and the first mismatch offset. The two additional firmware-execution fixtures were deselected. | `tests/test_ot756_rom_acquire.py`, existing host protocol, RPC, acquisition and CLI tests |
| **Confirmed.** An offline inventory of 3,177 local save-state manifests found no native diagnostic UART profile. The earlier protected cold run reached an open UART. That run did not establish a successful protected read. | `artifacts/devices/alcatel-ot756/rom-a2/checkpoint_inventory.py` · [Prior protected boot](uart-original-preservation-inputs.md#bounded-cold-run-evidence-29-october-2026) |
| **Unknown.** No emulator validation match or mismatch was obtained. The live run was deferred. The stock cold-boot estimate alone is 66 min, or 198 min after the track's correction. Even on a warm session, the archived copy-only rate below would put 64 KiB above the cap before adding checksums. No cap fired and no new emulator checkpoint was created. | Cold-boot budget in the acquisition track and archived `client-020/report.json` |

**Inferred planning estimate.** Archived `client-020` measured two 1,000-byte
copies in 8.14 s on each bank in its `q2000-t4-window8` phase. That is
approximately 4.07 s per copy. Using one copy interval as a placeholder for
the separate checksum gives `16,778 chunks × (4.07 + 4.07) s × 3`, or
about **114 hours of transfer**, already corrected. The 66-min cold startup
allowance adds 3.3 corrected hours, for **about 117 hours total** if a
protected session becomes ready. These are provisional estimates. The
synthetic timing measures host behavior, and a protected emulator rate for
both commands is still unknown. Recalculate with the same policy after a
successful protected validation using the sidecar's `timing_sample`.

## Windows launchers

Use a checkout with the launchers on the machine doing the acquisition. With
64-bit CPython 3.15 installed, prepare the repository venv once if needed.
[Source setup](../../../README.md#quick-start)

```powershell
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Use `-Firmware` for the external 16,777,216-byte image. The launcher checks
SHA-256 `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Both launchers use the repository venv by default. `-Python` selects another
CPython 3.15 executable with the runtime dependencies installed. `-Plan`
checks the input and prints the settings without starting the emulator.

### 64 KiB validation

```powershell
$firmware = 'D:\Firmware\TH4_010_KT18EK00_355178001642896_TH42V-3EALRU1_full.bin'
.\scripts\Start-OT756RomValidation.ps1 -Firmware $firmware
```

**Inferred planning estimate.** At the provisional per-chunk rate, 66 chunks
and a cold boot take about 225 min with the ×3 correction. The command caps
guest stepping at 15,000 s or 700,000 quanta. The launcher runs headless with
read-only reference NOR and stops on a native program or erase attempt. It
attempts `end.ppst` after stopping, including after a failure. Results go to
`artifacts/devices/alcatel-ot756/rom-acquisition/validation/` by default.
`-OutputDirectory` takes a new directory for another validation, and
`-Checkpoint` accepts a compatible protected state before negotiation.
On success expect a 65,536-byte image, a roughly 1 KiB sidecar and a wire
transcript. The mock transcript was 394,922 bytes. The emulator archive
size is unmeasured for this launch.

### Full image

Both launchers print a path to `paste-back.txt`. That file includes the
comparison or failure line, `stop.json`, and the sidecar when present. The
full launcher checks the validation image and receipt, requires zero NOR
write attempts and completed operations, and checks for the validation
checkpoint before starting its own fresh diagnostic session.

```powershell
.\scripts\Start-OT756RomAcquisition.ps1 -Firmware $firmware
```

It uses the default validation directory above. Pass `-ValidationDirectory`
if you chose a different one. Output defaults to
`artifacts/devices/alcatel-ot756/rom-acquisition/full/`. The limits are
432,000 s (120 hours) or 20,000,000 quanta, followed by checkpoint cleanup.
Both launchers accept `-Port`, `-WallSeconds` and `-Quanta` to set explicit
limits. To run the client directly against an already guarded emulator
awaiting native negotiation, the full-range client command is:

```powershell
.\.venv\Scripts\python.exe scripts/ot756_rom_acquire.py --profile ot756 --tcp 127.0.0.1:19568 --reference $firmware --offset 0 --length 0x1000000 --output 'artifacts/devices/alcatel-ot756/rom-acquisition/client-only' --timeout 900 --wall-seconds 432000
```

**Confirmed.** `--dry-run` prints the map without a connection. `--probe-only`
uses a separate new output directory and negotiates without sending an RPC.
Use a fresh guest diagnostic session after a probe. A fully acknowledged but
unexpected RPC payload or bad checksum can repeat on the healthy link. With
an unfinished exchange the client closes the link and requires another
successful native handshake before sending another request. When the
endpoint stays in the old session, the verified prefix is still available
for an explicit restart. [Exchange state](../../../scripts/ot756_uart_protocol.py#L195) ·
[Client session](../../../scripts/ot756_rom_acquire.py#L104)

**Confirmed.** Add `-Resume` to the full PowerShell command to start a new
protected session and continue an interrupted acquisition. Use the same
output, firmware, validation directory and port. Evidence for the resumed
invocation goes in a new `resume-*` subdirectory of the full output. For the
direct Python client use `--resume` with the same output directory, profile,
range, reference and loopback endpoint. The client checks the saved byte
offset and running SHA-256 in `resume.json`, then continues at the next chunk.
It discards bytes beyond the last verified checkpoint after prefix validation.
The first three checked chunks supply the progress ETA on each invocation.
[Resume and progress](../../../scripts/ot756_rom_acquire.py#L221)

**Inferred output budget.** A completed acquisition produces exactly 16 MiB
in `firmware.bin` and a `firmware.bin.json` sidecar of roughly 1 KiB.
The text transcript would be about 96 MiB at the mock run's
394,922 bytes per 64 KiB. Real counts depend on fragmentation, retries and
byte stuffing. Keep the binary, transcript, checkpoint and resume data local.

Paste back `paste-back.txt` from the launcher, or the terminal error if setup
stops before producing that file. Keep the local `acquisition/` directory for
resume and the checkpoint or raw transcript for any further diagnosis.
