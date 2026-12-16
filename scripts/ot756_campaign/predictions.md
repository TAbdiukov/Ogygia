# OT-756 Phase 6A static receive predictions

Use the original 74-row provider and stock NOR timing. Omit the optional
Type header for these cases so each name chooses its first matching row.
Start from the retained re-enable directory records with free metadata and
payload capacity and no pre-existing test name unless specified. Statuses
are provider bytes. A success prediction assumes a fully accepted Body,
successful close, and completed storage work. Verify an accepted file by
native readback through EOF and by SHA-256 after a cold NOR reopen. For
an ordinary-file result also require zero visits to `0x03EC6FC0` and
`0x03B025BC`.

| Case | Expected provider status and check | Expected final path or cleanup | Confidence and reason |
| --- | --- | --- | --- |
| C1 · optional `CTL3.MID`, 192-byte factory MIDI, Melody | `0x20`, selector 5 → `0x03B4DA72` | `/UD/SOUND/MELO/CTL3.MID` | The CTL.MID and CTL2.MID L3 controls are durable. The short CTL3.MID replay verified cached lookup and EOF before the queued writes. Enable this case with `--control`. |
| C2 · `FX.XHTML`, 305-byte archive, HTML | `0x20`, selector 43 → `0x03C3681C` after reader setup | `/UD/HTML/FX.XHTML` | High for the code path. The size and category gates pass, the directory exists, and the selector applies no XHTML format check. |
| C3a · `FX.WML`, 305-byte archive, HTML | `0x20`, selector 44 → `0x03C3681C` after reader setup | `/UD/HTML/FX.WML` | High for the code path. The WML selector uses the same acceptance branch. |
| C3b · `FX.WMLC`, 305-byte archive, HTML | `0x20`, selector 45 → `0x03C3681C` after reader setup | `/UD/HTML/FX.WMLC` | High for the code path. The compiled WML selector uses the same acceptance branch. |
| C3c · `FX.WMLSC`, 305-byte archive, HTML | `0x20`, selector 46 → `0x03C3681C` after reader setup | `/UD/HTML/FX.WMLSC` | High for the code path. The compiled WMLScript selector uses the same acceptance branch. |
| C3d · `FX.JPA`, 305-byte archive, Camera | `0x20`, selector 30 → `0x03C3681C` after reader setup | `/UD/PHO/CAM/FX.JPA` | High for the type gate and close branch, medium for completion. Camera admits media 24. The Album move still has ordinary metadata work to complete. |
| C4a · `FX.MID`, 305-byte archive, Melody | `0x4F`, selector 5 → `0x03B4DA72` | Delete `/UD/INBOX/FX.MID` | High. The ZIP signature fails the MIDI header check. |
| C4b · `FX.GIF`, 305-byte archive, Image | `0x4F`, selector 24 → `0x03C351B6` | Delete `/UD/INBOX/FX.GIF` | High. The ZIP signature fails GIF87a/GIF89a before the second property check. |
| C4c · `FX.AMR`, 305-byte archive, Recorded Melody | `0x4F`, selector 2 → `0x03C35DC6` | Delete `/UD/INBOX/FX.AMR` | High. The length passes and the body fails the narrowband AMR signature. |
| C5 · Repeat C2 after its file is committed | `0x43` at named open, with no close selector reached | Preserve the first `/UD/HTML/FX.XHTML`. No new Inbox object. | High. A successful final-name lookup rejects the new open. If a rival creates the target after preflight, the later no-replacement rename also returns `0x43` and deletes the new Inbox object. |
| C6 · Optional `FX.JAR`, 305-byte archive, Java | Expect `0x4F`, selector 40 → `0x03CF0B00` → `0x03B0264E`. If Java accepts, expect `0x20` and the category-28 callback. | Expected Inbox deletion. If accepted, `/UD/JAVA/FX.JAR` reaches the Java notification before any claim about final installation. | Medium for rejection. The fixture has a manifest version and README with no MIDlet entry or suite attributes. The precise Java acceptance result remains open. |
| C7 · `FX.XHTML`, 108,981-byte GulosTale archive, HTML | `0x20`, selector 43 → `0x03C3681C` after reader setup | `/UD/HTML/FX.XHTML` in a fresh case | High for the row ceiling and close branch, medium for completion. The length fits and the selector checks reader setup. Total file growth, durable readback and reclamation time remain open. |

C7 uses XHTML to hold the type and destination constant with C2. WML,
WMLC and WMLSC have the same ceiling. Run C7 against a fresh case so C5's
occupied-name result stays distinct. Image and Recorded Melody give C4
writable destinations that admit GIF and AMR. C6 stays optional and
installer-linked. C5 tests early rejection with an already committed
target. A late collision is a separate condition.

The [OT-756 receive report](../../docs/devices/alcatel-ot756/java-obex-export.md#phase-6a-static-predictions)
records the firmware branches behind these predictions. The
[guest storage report](../../docs/devices/alcatel-ot756/openwave-jar-guest-save.md#phase-5-scheduled-storage)
records the measured receive controls, storage costs and settling evidence.
