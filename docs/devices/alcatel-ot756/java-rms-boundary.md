# OT-756 Java Record Management System storage

The supported OT-756 image uses a native guest filesystem for Java Record
Management System (RMS) storage. Original code constructs `/UD/JAVA/RMS/`,
and the runtime initializes that root when starting a built-in Java title.
The native open wrapper checks the input and converts its text before joining
it to the root. That check establishes conversion and size constraints.
Whether the running Java library or the filesystem also enforces containment
within the authorized suite directory remains unresolved. The evidence does
not establish a path traversal vulnerability or demonstrate containment.

## Image and address conventions

The inspected external image is 16 MiB with SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The supplied C was inspected as a decompiler reference. The image was used
as the authority for instructions, literals and branches. Upper-image
`0x30……` code labels from the reference are based at `0x30000000`.
Use the same image offset from `0x03000000` for runtime addresses in this table.
The root and limit field addresses are already runtime RAM addresses.

| Runtime address | Observed behavior |
| --- | --- |
| `0x03C45E2E` | Resolves filesystem categories. Category 28 returns `/UD/JAVA` and category 29 returns `/UD/JAVA/RMS`. |
| `0x03B17828` | Requests category 29, terminates the result and adds the root's trailing separator. |
| `0x03B187C4` | Runs storage initialization, including configuration and construction of the root at `0x033C0A50`. |
| `0x03B186BC` | Sets the internal size field at `0x033C0AF8`. The configuration lookup failure branch stores 51,200 bytes. |
| `0x03B121B4` | Checks the name pointer and supplied length, requires successful conversion, then joins the native filename to the initialized root before mode-dependent filesystem dispatch. |
| `0x03B1228E`, `0x03B122B8` | Close and I/O wrappers. They work with an existing handle. |

The native instructions at `0x03B121B4` check the result of
`0x03B18950` in mode 0 before constructing the path. The converter accounts
for destination capacity and the wrapper requires consumption of the
supplied 16-bit code units. The check is about representability and complete
conversion. It does not compare the resolved destination against the
authorized suite directory at this point. The static review did not establish
the interpretation of every native caller's filename or the lower filesystem's
containment contract.

Both results of the property `0xE101` lookup write the same 32-bit field at
`0x033C0AF8`. Success stores the configured value. Failure stores 51,200
bytes. A native getter reads the field and later size accounting consults it.
The configured value on other boots, per-suite accounting and the available
space reported to a MIDlet remain unverified.

## Which boundary owns the name

- The MIDP API defines the RecordStore name as a logical identifier scoped
  to the suite. Its public name and sharing rules specify observable Java
  behavior. They do not specify how this firmware encodes identifiers as
  native filenames. See the [MIDP 1.0 RMS specification](https://docs.oracle.com/javame/config/cldc/ref-impl/midp1.0/jsr037/javax/microedition/rms/package-summary.html)
  and [MIDP 2.0 RMS specification](https://docs.oracle.com/javame/config/cldc/ref-impl/midp2.0/jsr118/javax/microedition/rms/package-summary.html).
- Native JAR installation computes suite identity and provisions a suite
  RMS path. This is evidence that suite context exists during install.
  Whether the Java open, delete and list paths consistently carry an
  authorized suite identity and encode a logical name as a safe native
  filename is unverified. See [native JAR installation](jar-transfer-evidence.md#native-registration-completion-and-replacement).
- Host import separately constrains the selected file's basename, builds a
  path from a known media category and inspects JAR members in memory. These
  checks run at transfer time. A RecordStore identifier passed later at
  runtime is outside their scope. The RMS path is in the guest volume.
  The emulator persists guest NOR changes in an image-bound host container.
  See [file transfer](file-transfer.md) and [NOR storage](storage-evidence.md#native-volume-and-protection-boundary).

## Dynamic checks on 2026-11-19

An isolated Thumb run executed the original category resolver for 28 and 29
and the original root constructor. The validated image was mapped read-only
and executable at `0x03000000`. The stack and output were private scratch
RAM. With Unicorn 2.1.4 and a maximum of 4,096 instructions per call, all
three returned status zero and produced the corresponding strings in the
table. No filesystem, disk or host-path operation took place in this
isolated check.

A separate headless replay restored the historical native138 launch
continuation and its matched no-input control at work quantum 209,423.
The replay used emulator revision `cc43099`, a local test SIM and the
archived profiles. Each branch ran for 500 more quanta. Passive PC hooks on
the launch branch observed one storage initializer call, one configuration
call, two category resolver entries and one root-construction call. The
resulting root was `/UD/JAVA/RMS/` with a NUL terminator. The control kept
the field zero with none of those calls. Both runs reached the bounded work
limit. The open, close and I/O wrappers were not observed in that window.
The replay introduced no new input or RAM writes from the host.

Independent inspection of the historical archives reproduced the field
change. Each archive identity and the digest of its ordinary RAM blob
were checked before reading the two fields:

| Native138 archive | Quantum | Root | Size field |
| --- | ---: | --- | ---: |
| Launch `progress-0009.ppst` | 209,423 | Uninitialized | 0 |
| Launch `progress-0010.ppst` | 209,923 | `/UD/JAVA/RMS/` | 51,200 |
| No-input control `progress-0010.ppst` | 209,923 | Uninitialized | 0 |

The launch and control archives are in the ignored
`artifacts/devices/alcatel-ot756/native-gulos-physical-input-138/` and
`native-gulos-physical-control-138/` runs. The two replay inputs, both
`progress-0009.ppst`, have SHA-256
`29543fbbc7c2fbd5a27eaf87c3d07f5319fb5b4fe6c923d5e742a0ef8c8b14a9`
and `493fba0410a8d681709dc65e3975c5f68637af09eb354f1a977c03fabcb177a6`,
respectively. The broader GUI and Java runtime scope is recorded in
[the game evidence](games-evidence.md#native-vm-constructor-and-startapp-observations).
The size field agrees with the static fallback value. The snapshots
alone cannot identify which configuration branch supplied it.

With the exact external `OT756_FIRMWARE` configured, 267 existing package,
transfer and installer-status tests passed with zero skips. They exercise
the emulator's host input checks and controlled native installer/transfer
fixtures. These results do not cover a live MIDlet passing a RecordStore
name to the filesystem.

## Remaining assurance

For suite isolation, evidence needs to join an ordinary RecordStore
operation to its authenticated suite identity and resulting native name.
The resolved filesystem object needs to remain under the authorized
suite directory, and the same rule must cover lookup, create, delete and
enumeration. A size check, a path prefix and an installer-created directory
each establish different facts. None alone proves the containment invariant.
No traversal reproduction was performed in these checks.
