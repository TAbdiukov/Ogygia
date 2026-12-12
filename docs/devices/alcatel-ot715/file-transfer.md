# Send files to the OT-715

Choose **Interfacing → Send file to phone…** and select a file. The request
stays queued while the phone is on another screen. Return to Home or
**Insert SIM** and sending starts automatically when storage is ready. Wait for
**Saved and verified** to confirm the transfer. Writable persistent NVRAM is
required. Use an explicit `--nvram` path if you change capture directories
between launches.

| File extensions | Native destination |
| --- | --- |
| IMY, IAL, SEQ, VOX | Melodies (`/user_data/MELO`) |
| PIC | Pictures (`/user_data/ICO`) |
| ANI | Animations (`/user_data/ANI`) |

Use a nonempty file smaller than 1 MiB. Its name before the extension
must contain 1–36 ASCII letters, digits, spaces, underscores or hyphens.
The extension is uppercased on the phone. The native creator rejects
an existing name. The transfer preserves the selected file's bytes.
For imported ringtones, reopen **My setup → Sounds** to refresh the list.
Playback and display depend on the file contents and emulator media support.

The shared panel shows bytes accepted by the firmware, storage work,
and exact readback. **Hide** keeps the transfer running. Select its
status on the emulator window to reopen it. **Cancel** drops a queued request
or stops an active send before the final write is issued. The emulator waits
for a safe native return, closes any open file and drains storage. A partial
file can remain. Final storage and readback run to completion once the final
write has been issued. Reboot or state load retires the in-flight transfer.

## Native behavior and host policy

The supported KK188451 image has original Melodies, Pictures and Animations
directories in its user-data descriptors at `03AF249C`, `03AF24E4` and
`03AF252C`. Its received-file move routine at `03C799EC` selects the same
directories by media type. The host chooses a destination from the selected
extension and sends the original file bytes through the native filesystem
APIs. The transfer does not provide an optical IrDA link or wired protocol.

At a guarded GUI receive boundary, the bridge borrows the original GUI task's
stack and calls the Thumb open/create routine at `03C145CE`. Native import
callers use exclusive-create flags `0x1A` and permission bits `0x700`.
Writes use `03C156FE`, which returns the accepted count through a word
pointer. After native close at `03C14C62`, the bridge waits on the original
storage query at `03C12E56` with the firmware's 100-unit sleep. The empty queue
permits native lookup, reopen and byte-for-byte readback through EOF at
`03C1510A`. A second drain and successful host persistence precede the saved
notice. The native filesystem allocates and closes the handle, and the original
NOR worker executes its own writes and erases.

When the GUI waits for a message, the bridge can request a one-shot through
`03DED3C8` from another task's committed kernel wait return. The firmware
allocates and delivers the real timer packet. Tag 1 and argument 0 follow the
native GUI timer route, with no animation action at this receive boundary.
The bridge matches the returned timer ID and packet, then restores the borrowed
CPU contexts and argument space before their native continuations. The host
does not change the timer list, queue records, file directory bytes or LCD
pixels directly.

## Validation

Set `OT715_FIRMWARE` to the external KK188451 image and run:

```powershell
python -m pytest -p no:faulthandler -q tests/test_ot715_file_transfer.py
```

The firmware regression cold-boots Home, queues a multi-chunk SEQ from the
carousel and checks that it waits there. It cancels one queued request and
lets another complete after returning to Home. It also checks duplicate-name
rejection and cancellation during a native write. Another guest boots on the
same NOR file and verifies the exact complete and partial files from no-SIM
standby. The regression uses the original external image for both boots.

A separate headless replay of the same 1,032-byte SEQ used native keypad
contacts to open **My setup → Sounds**. The original list contained 47 entries
after the import, up from the stock 46. A 93-byte IMY also completed native
create, write, drain and exact readback from Home. Its trace observed the
original one-shot timer return and the matching GUI packet before opening the
file. These checks establish storage and SEQ list visibility. Imported audio
playback and picture or animation rendering need separate checks.

### PC Suite samples

The OT-715 PC Suite disc ships source media in the Customization Tools
cabinet. Test copies were converted from those sources to the phone formats
below. The VOX used the disc's original `ExportVox.dll` encoder. The other
files were prepared with test converters.

| PC Suite source | Phone file | Bytes |
| --- | --- | ---: |
| `Butterfly.mid` | `PC Butterfly.SEQ` | 252 |
| `Flute.mid` | `PC Flute.IAL` | 179 |
| `Musicbox.mid` | `PC Musicbox.IMY` | 553 |
| `COW1.wav` | `PC Cow.VOX` | 1,156 |
| `big_boss.png` | `PC Big Boss.PIC` | 1,348 |
| `dog.anim` and `dog1.bmp` through `dog4.bmp` | `PC Dog.ANI` | 148 |

From a fresh SIM-present Home boot with external KK188451 firmware, the
headless transfer controller saved and verified all six files in the native
directories. An independent no-SIM cold boot using the saved NOR reopened
each file with the same native ID and exact bytes through EOF. Direct
submissions of the disc's MID, WAV, PNG and ANIM sources were refused by the
extension check. These results cover file transfer and storage.
