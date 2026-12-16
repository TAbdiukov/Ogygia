# OT-756 native filesystem path audit

The traced OT-756 internal-volume APIs **do not reduce `/a/b/c/d/..` to
`/a/b/c`**. On the file lookup branch, the firmware splits at the final slash
and looks up `..` as a literal filename under `/a/b/c/d`.

The native API can trim a trailing slash, substitute a directory alias from
its catalog, or follow a stored link after matching an entry. The result for
a particular path depends on the catalog. This static review covers the
traced internal-volume routes. Other volume backends remain unverified.

## A final slash after `..`

The traced APIs also **do not reduce `/a/b/c/d/../` to `/a/b/c`**. The
final slash changes what each route passes to the file splitter:

- **File open** trims the slash from its working path. If it reaches file
  lookup, it looks for the literal name `..` under `/a/b/c/d`. Argument
  preparation checks the working string's length and copies it forward
  even if the directory probe missed.
- **Metadata lookup** trims only a temporary copy during the directory
  probe. If it falls back to splitting the original path, the directory
  text is `/a/b/c/d/..` and the final name is empty. The directory lookup
  can stop before the final name is extracted.

These are the strings produced by the traced branches without a catalog
alias. The static trace does not assign a return code.

## Native evidence

The external 16 MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Addresses below are runtime addresses. The evidence comes from static
inspection of original instructions, literals, and call targets.

| Stage | Original functions | Effect on the path |
| --- | --- | --- |
| Open argument preparation | `0x03B2DCC8` → `0x03B2D6B0` → `0x03B730BC` | Checks bit 31 for a numeric file ID. For a pathname, it selects the volume by prefix and carries the resolved name forward in scratch storage. |
| Directory matching and rewriting | `0x03B72E80` → veneer `0x03B6B4E4` → `0x0001612C` | Makes a working copy, removes one trailing slash beyond the root, and compares directory names against the catalog. Its bounded prefix replacement reads the replacement text from a catalog record. |
| File matching | `0x03B72F48`, with splitters `0x03B73604` and `0x03B73668` | Tries the complete path as a directory first. On the file lookup branch it splits at the final slash, resolves the directory text, and compares the final name in that directory. |
| Metadata lookup | `0x03B31578` → `0x03B3144C` | Checks a complete directory name and uses the same file lookup on the internal-volume branch. |
| Resolved-entry handling | `0x03B2F08E` and `0x03B2EF52` | Some opens follow a link or recover a name using metadata from an entry that has already matched. |

The original Thumb call at `0x03B2D73E` joins open to argument
preparation. Calls at `0x03B2D75C` and `0x03B314F6` join open and
metadata lookup to the same file resolver. The trailing-slash store is
at `0x00016158`. Open copies the scratch string forward at
`0x03B731E0`. The whole-directory probe frees its copy at `0x03B72EC2`,
so the fallback still splits the original string. The veneer literal
selects the Thumb entry of the copied directory resolver. Its 332-byte body
at raw offset `0x00FD5688` has SHA-256
`5709520c8513e805a70e72654c1909fb857b6c646ff1939a85d1d553bb6fb6fb`.
See the [native copy and clear tables](reset-evidence.md#native-copy-and-clear-tables).

JBlend RMS ordinarily supplies a suite-derived backing filename to this
layer. See the [OT-756 RMS audit](java-rms-boundary.md#how-jblend-uses-the-recordstore-name)
for the Java name and native filename handoff.

### File open by ID

The resolver tests bit 31 at `0x03B730D6–0x03B730E0`. An ID branches
to `0x03B7310C`, checks the remaining tag bits and can resolve the name
at `0x03B315BC`. The Album helper at `0x03C4395C` passes its original
operand to the same open call at `0x03C43976`. Emulator trace hooks
decode this argument before inspecting it. Numeric IDs are recorded
as values. Pathnames are read only through a bounded RAM or ROM
inspection, and unreadable operands are retained as pointer values.
This keeps the original filesystem and guest memory checks in charge
of the operation.

In the corrected C2 navigation retry, both runs passed the former
file-open stop and logged four tagged IDs from the Album caller at
LR `0x03C4397B` on task `0x1CBC`. Neither run recorded an unmapped
read. [C2 navigation results](openwave-jar-guest-save.md#c2-openwave-navigation).
