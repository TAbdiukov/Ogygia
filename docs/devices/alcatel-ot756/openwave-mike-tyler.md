# OT-756 Openwave Mike Tyler memorial

The original Alcatel OT-756 Openwave browser contains the Mike Tyler
memorial at `device:mt`. The native browser returned a 42-byte card
containing two text runs, “For Mike Tyler” and “1962-1997”. The older
`device:duuuuuude` address reached the unknown-action fallback with
no document.

## Native URL tests

The tests used original firmware TH42V-3EALRU1, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`,
with Openwave `6.2.2.6.i.1.110`, port `6.2.ALCATEL`. Each URL went
to the native internal dispatcher at `0x03ECA6A8` in a fresh disposable
copy of an initialized browser snapshot. Two cases also exercised the
parent navigation function at `0x03F32A94`. The probes used no keypresses,
filesystem opens, or queued network requests.

| URL | Dispatcher outcome |
| --- | --- |
| `device:mt` | Called memorial handler `0x03F37D74` and returned the 42-byte card. The parent navigation function handed all 42 bytes to the document handler at `0x03EC1E1C`. |
| `device:duuuuuude` | Recognized the `device:` scheme, set the unknown-action flag `0x10`, and returned no document. Parent navigation reached fallback `0x03EC22EC`. |
| `device:unregistered-audit` | Negative control. Returned the same unknown-action flag with no document. |
| `device:status` | Positive control. Called its own handler at `0x03F363EC` and returned a 495-byte document. |

The dispatcher probe verifies the document handoff. Separate headless runs
entered `device:mt` and `device:status` through the native URL editor and
confirmed the exact strings. A complete submission-to-LCD run remains
unverified. [Native URL entry evidence](direct-typing.md#waking-the-url-editor-after-clearing-the-prefix)

## ROM evidence

The internal action table at `0x03FA8CA8` contains 94 rows.
The row at `0x03FA8D58` references `device:mt` at `0x03FA8B7F` and
the Thumb handler at `0x03F37D75`. The original card returned by the
handler matches ROM interval `[0xFA8B88, 0xFA8BB2)` byte for byte.
The older spelling is absent from the table and the whole-ROM
ASCII string scan.

The six probe results are in `mike-tyler/results.json` under the
ignored `artifacts/devices/alcatel-ot756/openwave-file-audit/`
directory. See also [Openwave browser file access](openwave-file-access.md).
