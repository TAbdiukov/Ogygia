# Native persistent storage

OT-208 can store its native filesystem volume and the ownership records needed
by the separately approved virtual NVRAM codec in one external container.
The original firmware still performs file operations, checksums, NOR command
sequences and reads. This feature supplies no hardware cipher or filesystem HLE.

## Operation

The unlocked profile saves phone data to
`%LOCALAPPDATA%\ogygia\ot208\ot208.nv` by default. When `LOCALAPPDATA` is
unset, Ogygia uses the home directory as its base. Windowed and headless
launches use the same file, independent of the capture directory.
Use `--nvram` or `--storage` to choose a different file outside the
repository and external firmware package:

```powershell
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --config profiles/ot208-unlocked.toml --storage C:\phone-data\ot208.json --window --output C:\captures\ot208
```

`--read-only-nvram` (alias `--storage-read-only`) opens the default or selected
container read-only and diagnoses any attempted durable change. `--no-storage`
keeps phone data in memory until the app closes and supports in-window reboots.
The launcher lists and ignores storage options for
the recognized locked image, which stops at its native logo.

Cold startup and **Phone → Reboot phone** restore storage into a fresh phone before
its first instruction. Reset flushes the previous phone first. A complete
`--load-state` archive instead supplies the phone's current data; it is not
overwritten by a second cold-storage load. Subsequent flushes can therefore
persist that archive's selected storage timeline. Save-state destinations are
protected against aliasing the durable container.

Flushes run on the host thread after CPU execution returns: periodically at
approximately one host second, and at stop, close, Reset and state replacement.
Host time controls only disk I/O scheduling, never guest clocks. An incomplete
NOR command, pending mapped command restoration, active cipher operation or
MMIO transaction defers the write. Reboot or state replacement is refused until
required pending work can be saved. A failed commit preserves the old file,
keeps the current guest intact and reports a separate storage error. This is
not a native filesystem-drained or physical power-off indication.

The [verified virtual shutdown](virtual-rtc-power-off.md) reaches the native
NV/disk/FS returns and both RTC commands before the virtual cut. The host then
commits the completed NOR and virtual records together. A fresh reset restores
the mapped filesystem and record ownership before the first CPU instruction.
A required flush failure retains a separate storage error even when the native
power-off request is accepted. Independent native boots verify [post-shutdown Home](post-shutdown-cold-home.md) and [changed-language durability](native-menu-settings.md#confirmed-changed-setting-cold-reboot).

### Shared NVRAM menu

**NVRAM → Export…** writes a portable `.ppnv` archive containing the running
phone's committed NOR volume changes and virtual record ownership. Export works
with or without a local backing file, including read-only sessions. Wait for
native NOR and codec operations to finish if an export is refused.

**NVRAM → Import…** validates the archive against the exact unlocked image and
boots the phone with those saved bytes and records. The default or selected
backing file receives the imported data immediately. With `--no-storage`, the
imported data stays in memory until the app closes or the user exports it.
Import keeps the current compatibility options, SIM, and startup preferences.

**NVRAM → Reset NVRAM** asks for confirmation, then removes the configured local
storage file, clears the runtime's NOR changes and virtual records, and
reboots from the supplied firmware baseline. Any later writes use the
configured path. Import and Reset refuse a read-only backing file and keep the
current phone on validation or storage failure. The locked firmware stays at
its logo and has no portable storage. See the [shared NVRAM format](../../shared/nvram.md).

## Format and ownership

`ot208.persistence.OT208PersistentStorage` exposes `restore(machine)`,
`flush(machine)` and `snapshot()`. It installs no CPU or MMIO hook and is a
CLI-local host attachment, outside complete phone-state graphs. `restore`
requires genuine reset clocks0, remap0, an untouched ARRAY and a fresh codec.
Warm-archive loading remains the complete-state adapter's responsibility.

The bounded version1 container identifies the exact unlocked image SHA256 and
stores only changed bytes in the nine admitted native NOR sectors covering
`3A0000..3F7FFF`. All code, factory/provisioning inputs and the immutable
`FirmwareImage.data` remain protected. Restore updates both the FlashBus ARRAY
and its mapped view through the existing `machine.write` path. Nothing outside
those filesystem sectors is restored.

The same atomic document stores the virtual codec's registered blocks, seeds,
native path geometry, plaintext/ciphertext hashes and create/update provenance.
It validates the public reversible transform, native two-lane checksums,
caller/path/stride metadata, creation ownership, registry accounting and all
size bounds before adopting data. Unknown imported ciphertext is not added to
the registry and remains diagnostic. Hashes are integrity checks, not a claim
of authenticated hardware storage or cryptographic security.

Pending operations, CPU/RTOS state, hardware histories and diagnostic codec
counters are not cold storage. On restart those remain fresh; only completed
semantic registry ownership and path geometry survive. This is distinct from
a [complete save state](save-states.md), which retains the whole guest graph.

The temporary file is written in the destination directory, flushed and
`fsync`ed before atomic replacement. Failed serialization, flush or replacement
does not publish a new cached digest. Firmware/scatter sections, configuration,
state archives, capture outputs, hardlink aliases, symlinks and repository paths
are protected. Compressed payloads are bounded and checked for exact length,
hash, trailing data, duplicate sectors and duplicate JSON fields.

## Current evidence

Export and cold restore preserve all nine native filesystem sectors and the
four registered blocks from two native paths in the verified Home state.
The native cold run reads, decodes and checksums the stored protected files,
updates them with the same bytes, and reaches the exact native Home
checkpoint. The filesystem contents and registry identities match the source
container. [Native cold-Home evidence](persistent-cold-boot-evidence.md#confirmed-native-cold-home)

An independently verified post-shutdown container reaches the same Home from a
fresh reset. A container exported after choosing English in the native
Languages menu cold boots a separate phone to **Insert SIM / Options / SOS**,
with all 17 no-SIM checkpoint guards passing. [Post-shutdown reboot](post-shutdown-cold-home.md) · [Changed-setting run](native-menu-settings.md#confirmed-changed-setting-cold-reboot)

Regression coverage includes closing and relaunching with the default backing
file, file-backed and in-memory menu export, bad-import
refusal, import, confirmed reset and ordinary reboot through the native reset
window copy, as well as coupled volume/registry readback and unknown
ciphertext, failed `fsync`/replace with retry, malformed metadata/checksums,
protected extents/path aliases, pending-work deferral and host Reset/load/close
routing. Firmware, records, storage containers and runtime captures stay
external. Desktop automation remains disabled.
