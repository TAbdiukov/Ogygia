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

## User-run emulator validation

Set the external firmware path to the verified 16,777,216-byte image. Its
SHA-256 is `fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
In the current workspace the local guard and profile are under the ignored
`artifacts/devices/alcatel-ot756/rom-a2/` directory. The guard starts headless
with read-only NOR, checks every quantum for a program or erase attempt, and
attempts an `end.ppst` checkpoint after stopping. `stop.json` gives the actual
stop reason, attempts, committed operations and any save error. The launcher
was syntax-checked and has not been run against the guest.

```powershell
$env:OT756_FIRMWARE = 'C:/firmware/TH4_010_KT18EK00_355178001642896_TH42V-3EALRU1_full.bin'
$env:PYTHON_JIT = '1'
$romA2 = 'artifacts/devices/alcatel-ot756/rom-a2'
./.venv/Scripts/python.exe "$romA2/guarded_emulator.py" --firmware $env:OT756_FIRMWARE --config "$romA2/protected-profile.json" --output "$romA2/live-validation" --wall-seconds 15000 --quanta 700000 --offset 0x800000 --length 0x10000
```

**Inferred planning estimate.** At the provisional per-chunk rate, 66 chunks
and a cold boot take about 225 min with the ×3 correction. The command caps
guest stepping at 15,000 s or 700,000 quanta, with checkpoint cleanup
afterwards. If a compatible diagnostic-ready, protected checkpoint becomes
available, append `--checkpoint PATH` and keep the same bounds. An already
negotiated session is unsuitable for a new client. On success expect a
65,536-byte image, a roughly 1 KiB sidecar and a wire transcript. The mock
transcript was 394,922 bytes. The emulator archive size is unmeasured for
this launch. Treat a missing checkpoint or nonzero NOR write count as a
failed validation. Keep the stop report even if the client never starts.

## User-run full image

Use a fresh checked diagnostic session with the same protection and address
map after the 64 KiB validation matches and the NOR report is clear. For an
already guarded emulator ready to accept a new handshake on UART 0, the
exact full-range client command is:

```powershell
./.venv/Scripts/python.exe scripts/ot756_rom_acquire.py --profile ot756 --tcp 127.0.0.1:19568 --reference $env:OT756_FIRMWARE --offset 0 --length 0x1000000 --output "$romA2/full/acquisition" --timeout 900 --wall-seconds 432000
```

To run the guard and the client together in this workspace, use this command
instead. The guard launches the same range against its local UART endpoint
and reserves the remaining wall budget for the client. Its limits are
432,000 s or 20,000,000 quanta, with end checkpoint processing after the stop.

```powershell
./.venv/Scripts/python.exe "$romA2/guarded_emulator.py" --firmware $env:OT756_FIRMWARE --config "$romA2/protected-profile.json" --output "$romA2/full" --wall-seconds 432000 --quanta 20000000 --offset 0 --length 0x1000000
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

**Confirmed.** Add `--resume` to the full client command after restarting on
the same unchanged guest image. Use the same output directory, profile, range,
reference and loopback endpoint. The client checks the saved byte offset and
running SHA-256 in `resume.json`, then continues at the next chunk. Bytes
written beyond the last verified checkpoint are discarded after prefix
validation. The first three checked chunks supply the progress ETA on each
invocation. The guarded launcher also accepts `--resume-client` with an
appropriate fresh diagnostic session and the same guard output directory.
[Resume and progress](../../../scripts/ot756_rom_acquire.py#L221)

**Inferred output budget.** A completed acquisition produces exactly 16 MiB
in `firmware.bin` and a `firmware.bin.json` sidecar of roughly 1 KiB.
The text transcript would be about 96 MiB at the mock run's
394,922 bytes per 64 KiB. Real counts depend on fragmentation, retries and
byte stuffing. Keep the binary, transcript, checkpoint and resume data local.

Paste back the final `MATCH` or `MISMATCH` line and `firmware.bin.json`.
Also paste `stop.json` when using the guard so the result can be checked
against the NOR log and checkpoint result. If the run stops before a
comparison, paste the failure line and `stop.json` and retain the partial
image and `resume.json` for continuation.
