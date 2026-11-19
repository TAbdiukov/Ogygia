# OT-756 Java Record Management System storage

The supported OT-756 image uses a native guest filesystem for Java Record
Management System (RMS) storage. Original code constructs `/UD/JAVA/RMS/`,
and the runtime initializes that root when starting a built-in Java title.
The native open wrapper checks the input and converts its text before joining
it to the root. That check establishes conversion and size constraints.
In the verified indexed JBlend implementation, the public RecordStore name
stays a logical lookup key. JBlend derives the backing filename separately
from suite metadata. Authorization across all suite operations and other
native callers remains outside the verified route.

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
authorized suite directory at this point. See the
[indexed lookup trace](#how-jblend-uses-the-recordstore-name) for the
provenance of the filename in the ordinary JBlend RMS route.

Both results of the property `0xE101` lookup write the same 32-bit field at
`0x033C0AF8`. Success stores the configured value. Failure stores 51,200
bytes. A native getter reads the field and later size accounting consults it.
The configured value on other boots, per-suite accounting and the available
space reported to a MIDlet remain unverified.

## Internal-volume path lookup

The traced native internal-volume open and metadata lookup paths have
no parent-directory rewrite that turns `/a/b/c/d/..` or `/a/b/c/d/../`
into `/a/b/c`.
The directory resolver can trim a final slash and substitute a prefix
using a stored alias. The file lookup splits at the final slash and
compares the remaining name with the selected directory's entries.

| Stage | Original functions | Effect on the path |
| --- | --- | --- |
| Open argument preparation | `0x03B2DCC8` → `0x03B2D6B0` → `0x03B730BC` | Prepares a working string for the internal-volume path. The string branch selects by volume prefix and passes a scratch buffer to the copied directory resolver before continuing. |
| Directory matching and rewriting | `0x03B72E80` → veneer `0x03B6B4E4` → `0x0001612C` | Makes a working copy, removes one trailing slash beyond the root, and compares directory names against the catalog. Its bounded prefix replacement reads the replacement text from a catalog record. |
| File matching | `0x03B72F48`, with splitters `0x03B73604` and `0x03B73668` | Tries the complete path as a directory first. On the file lookup branch it splits at the final slash, resolves the directory text and compares the final name as text in that directory. |
| Metadata lookup | `0x03B31578` → `0x03B3144C` | Checks a complete directory name and uses the same file lookup on the internal-volume branch. It has no independent parent-directory reduction before the shared lookup. |
| Resolved-entry handling | `0x03B2F08E` and `0x03B2EF52` | Some opens follow a link or recover a name using metadata from an entry that has already matched. Those operations depend on the stored entry. |

### A final slash after `..`

The slash matters because open and metadata lookup carry the resolver's
working copy forward differently:

| Entry path | What happens to `/a/b/c/d/../` without a catalog alias |
| --- | --- |
| Open with a path string | Argument preparation copies the path to scratch. The directory resolver replaces only the final slash with a NUL terminator, leaving `/a/b/c/d/..`. The caller checks the scratch string's length and copies it forward even if the directory probe missed. If lookup proceeds to the file split, the directory is `/a/b/c/d` and the final name is the literal `..`. |
| Metadata lookup | The first catalog comparison receives the original string. The shared resolver's whole-directory probe trims only its temporary copy. On a directory miss, the split routines work from the original path with its final slash. That split produces directory text `/a/b/c/d/..` and an empty final name if lookup reaches that step. |

Neither branch removes the `d/..` components. Catalog matches and stored
aliases can affect which branch completes, and the directory lookup can stop
before a final name is extracted. The static trace does not assign a return
code for the example. Other volume backends and entry points remain outside
scope. RMS ordinarily supplies a suite-derived filename here. See
[the JBlend name trace](#how-jblend-uses-the-recordstore-name).

The original Thumb call at `0x03B2D73E` joins open to argument
preparation. Calls at `0x03B2D75C` and `0x03B314F6` join open and
metadata lookup to the same file resolver. The trailing-slash store is
at `0x00016158`. Open copies the scratch string forward at
`0x03B731E0`. The whole-directory probe frees its copy at
`0x03B72EC2`, so the fallback still splits the original string.
The veneer literal selects the Thumb entry of the copied directory
resolver. Its 332-byte body at raw offset `0x00FD5688` has SHA-256
`5709520c8513e805a70e72654c1909fb857b6c646ff1939a85d1d553bb6fb6fb`.
The instructions, literals and call targets were checked statically.
See the [native copy and clear tables](reset-evidence.md#native-copy-and-clear-tables).

## Which boundary owns the name

- The MIDP API defines the RecordStore name as a logical identifier scoped
  to the suite. Its public name and sharing rules specify observable Java
  behavior. They do not specify how this firmware encodes identifiers as
  native filenames. See the [MIDP 1.0 RMS specification](https://docs.oracle.com/javame/config/cldc/ref-impl/midp1.0/jsr037/javax/microedition/rms/package-summary.html)
  and [MIDP 2.0 RMS specification](https://docs.oracle.com/javame/config/cldc/ref-impl/midp2.0/jsr118/javax/microedition/rms/package-summary.html).
- Native JAR installation computes suite identity and provisions suite
  RMS storage. The indexed runtime also selects storage by suite. The
  installation record alone cannot establish authorization when an
  application requests access. See [native JAR installation](jar-transfer-evidence.md#native-registration-completion-and-replacement).
- Host import separately constrains the selected file's basename, builds a
  path from a known media category and inspects JAR members in memory. These
  checks run at transfer time. A RecordStore identifier passed later at
  runtime is outside their scope. The RMS path is in the guest volume.
  The emulator persists guest NOR changes in an image-bound host container.
  See [file transfer](file-transfer.md) and [NOR storage](storage-evidence.md#native-volume-and-protection-boundary).

## How JBlend uses the RecordStore name

The ordinary `openRecordStore(String, boolean)` route does not shorten a
path-like name by interpreting a parent directory component. It delegates to
another overload that invokes `checkNameValidity`. For a non-null name, that
method reads the same field as JBlend's `String.length()` and requires 1–32
UTF-16 code units. Its success path reads only the length and returns void.
The opener uses the same String in its cache key with the suite vendor and
name, and passes it to the indexed record store manager as the logical name.
The manager checks the name in a string-keyed table of stores.

File lookup uses a different input. The indexed manager stores the vendor
and suite names in its constructor. Its `openRecordStoreFile` method loads
those two fields and asks `nativeGetFileNameBySuite` for a backing filename
using a file-kind selector. The native helper uses the suite identity hash
in hexadecimal and a file-kind suffix. The per-store logical name does not
enter that filename construction. The resulting filename goes to the RMS
`RandomAccessFile` constructor, whose native open binding reaches the
wrapper in the first table. This distinguishes name validation, name lookup
within RMS, and the separate lookup of the suite's backing files.

| Evidence | Location in the pinned image or archived class metadata |
| --- | --- |
| Public two-argument opener and the delegated overload | JBlend bytecode `0x02F66F50` and `0x02F66F58` |
| Length check | JBlend bytecode `0x02F6705C`, 42 bytes, SHA-256 `0fe5f988aba837639ad32a097a72c35f579266ed7c537315a93a68fc7a90568b` |
| Indexed manager's name lookup | `isExistRecordStore` bytecode `0x02F6FFB4`, forwarding the name to `StringKeyHashtable.containsKey` |
| Suite filename request | `openRecordStoreFile` bytecode `0x02F6FC2C`, 75 bytes, SHA-256 `f155068fb8e17d50c142a1a99a0385f45289a26ae2389922d4ef09737351e920` |
| Native filename and open bindings | `nativeGetFileNameBySuite` at `0x02F0FCE8` reaches suite filename helper `0x03B12664`. `RandomAccessFile.nativeOpen` at `0x02F0FF3C` reaches `0x03B121B4`. |

The ROM method records and references were located using class descriptors
in the existing `native-gulos-initializer-resume-143/progress-0005.ppst`,
SHA-256 `bff6f0684c242905bcc72c861f7af4000debe8dba83c7bf1ee2253fda4709b92`.
The archive RAM blob matched its manifest digest. The implementation was
then read from the original image, and the compact bytecode operations
were checked against the original interpreter. The firmware and Java
code were not executed for this review.

The shipped Gulo's Tale class provides two ordinary inputs for this API.
Its four open calls load `GulosTale` or `Sound` directly as a String
constant and pass a Boolean create flag. Those call sites perform no
application-side name transformation. See
[the built-in package identity](games-evidence.md#original-resource-and-package-identity).

## Java development on this image

The pinned built-in Gulo's Tale JAR declares CLDC 1.0 and MIDP 2.0. Its
classfiles reference `Class.getResourceAsStream` and RMS open, read,
add, update and close operations. This makes bundled resources and per-suite
save data practical API targets for new MIDlets. The existing host transfer
workflow can install development JARs through the native installer.
See [built-in package evidence](games-evidence.md#original-resource-and-package-identity)
and [the file transfer guide](file-transfer.md).

Shared-file access through `FileConnection` is optional under JSR 75.
The inspected image contains no literal `FileConnection`,
`FileSystemRegistry` or `microedition.io.file.FileConnection.version`
markers in ASCII or UTF-16. A literal scan can miss packed or indirect
metadata. Treat the API as unverified on this build. On devices that
implement it, the version property is the standard capability check and
file access remains subject to the phone's permissions.
See the [JSR 75 specification](https://jcp.org/aboutJava/communityprocess/final/jsr075/index.html)
and [Oracle's FileConnection API guide](https://www.oracle.com/technical-resources/articles/javame/fileconnection-apis.html).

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

The indexed open trace establishes where the logical name is used and
where a suite-derived filename reaches the native wrapper. A complete
suite-isolation claim would also need to verify authorization of the
selected identity, the resolved filesystem object, and the other RMS
operations and native callers. The static checks above cover the pinned
firmware and the traced ordinary open route.
