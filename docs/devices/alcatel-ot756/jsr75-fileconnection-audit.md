# OT-756 JSR-75 FileConnection audit

**Standard JSR-75 FileConnection was unavailable to the tested MIDlet.**
In the supplied OT-756 emulator run, JBlend failed to load the
`FileConnection` class, and the Generic Connection Framework failed to open
the `file:` protocol. This is guest UI evidence from the emulator on
2026-11-19. The supplied report and screenshots do not identify an exact
emulator revision, firmware hash, or application security domain for the run.

## Probe and guest results

`JSR75Probe.jar` contains the `FileProbe` MIDlet and its manifest. It declares
CLDC 1.0 and MIDP 2.0 and requests optional file-read permission in its manifest
and published JAD. The JAR carries no JSR-75 library. On launch, the MIDlet runs
the two checks independently and prints each exception in its **File API probe**
form. See the [probe source](https://github.com/TAbdiukov/jsr75-fileconnection-probe/blob/df6b9758a86ba3646013220191ea8f15ab4d5206/src/FileProbe.java)
and [published JAR and JAD](https://github.com/TAbdiukov/jsr75-fileconnection-probe/tree/df6b9758a86ba3646013220191ea8f15ab4d5206/dist).

| Check | Observed guest result | Capture |
| --- | --- | --- |
| `Class.forName("javax.microedition.io.file.FileConnection")` | `java.lang.ClassNotFoundException` names the requested class. | `Audit-Screenshot1.png` |
| `Connector.open("file:///")` | `javax.microedition.io.ConnectionNotFoundException` reports “The requested protocol does not exist” for `file:`. The capture clips the end of the URL. The source gives the complete argument. | `Audit-Screenshot2.png` |

The captured failures show that the class and protocol were unavailable in
this MIDlet context. Neither check returned `SecurityException`. Adding the optional
permission alone cannot supply a missing class or protocol handler. Class
visibility in other security domains, behavior on other revisions, and physical
handset parity remain open. The probe did not enumerate, read, write, or delete
files, and it did not exercise `RecordStore`.

The firmware's native filesystem and the standard Java API are separate
interfaces. See the [RMS audit](java-rms-boundary.md) for suite storage and
the [native filesystem path audit](native-filesystem-path-audit.md) for
internal-volume lookup. The phone's Openwave browser has its own native
`file:` loader with [verified factory URLs](openwave-file-access.md#short-factory-urls).

For a comparable run, install the pinned `JSR75Probe.jar` through **Interfacing →
Send file to phone…**, then open **File API Probe** from **JBlend → All**. Record
the emulator revision, firmware hash, and application security domain with the
two results. See the [native JAR transfer guide](file-transfer.md#java-applications-and-jblend).

## Artifact provenance

The original report, both PNGs, and the exact supplied JAR are preserved locally
under `artifacts/devices/alcatel-ot756/jsr75-fileconnection-audit-20261119/`.
The bundle's `README.md` presents both screenshots. The report records
`image(20261119-041433).png` and `image(20261119-041846).png` as the original
capture names. The supplied files use the names below.

| Supplied file | Role | SHA-256 |
| --- | --- | --- |
| `ot756-jsr75-fileconnection-audit.md` | Original report and scope | `ca6ee7c646ad3c080766aff533557be6d1d565b621a38224bf095db67d408ce1` |
| `JSR75Probe.jar` | Exact installable probe, 1,229 bytes | `466d2761b1a25a11affc79dbd0f289b39caf9c79f51ed311d29d6bff88d267c5` |
| `Audit-Screenshot1.png` | Guest class-loading failure | `364d56d06c4b8b1617b8cc1d20281a4f3b834925a92bf740d6570b90332806c0` |
| `Audit-Screenshot2.png` | Guest protocol-open failure | `9315a08056fa8b38604c3077c0a4a8dd0741a0bef39f6a2c1a6f968a897d3ee9` |

The supplied JAR matches the published JAR byte for byte at revision
`df6b9758a86ba3646013220191ea8f15ab4d5206`. Its ZIP member CRCs and both PNGs
were checked. This documentation records and inspects the supplied run evidence.
No fresh guest run was performed. The local evidence folder follows the
[repository's artifact layout](../../shared/artifacts.md).
