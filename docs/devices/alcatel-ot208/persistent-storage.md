# Native persistent storage

OT-208 can store its native filesystem volume and the ownership records needed
by the separately approved virtual NVRAM codec in one external container.
The original firmware still performs file operations, checksums, NOR command
sequences and reads. This feature supplies no hardware cipher or filesystem HLE.

## Operation

Persistence is explicit; omitting `--storage` keeps the existing volatile mode.
Use the unlocked virtual-NVRAM profile and a path outside the repository and
external firmware package:

```powershell
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --config profiles/ot208-unlocked.toml --storage C:\phone-data\ot208.json --window --output C:\captures\ot208
```

`--nvram` aliases `--storage`. `--storage-read-only`/`--read-only-nvram` loads
the existing container but diagnoses any attempted durable change. It requires
an explicit storage path. Locked-image launches retain their native logo cap
and reject this unlocked-only storage capability.

Cold startup and shared-window Reset restore storage into a fresh phone before
its first instruction. Reset flushes the previous phone first. A complete
`--load-state` archive instead supplies the phone's current data; it is not
overwritten by a second cold-storage load. Subsequent flushes can therefore
persist that archive's selected storage timeline. Save-state destinations are
protected against aliasing the durable container.

Flushes run on the host thread after CPU execution returns: periodically at
approximately one host second, and at stop, close, Reset and state replacement.
Host time controls only disk I/O scheduling, never guest clocks. An incomplete
NOR command, pending mapped command restoration, active cipher operation or
MMIO transaction defers the write. Reset/state replacement is refused until
required pending work can be saved. A failed commit preserves the old file,
keeps the current guest intact and reports a separate storage error. This is
not a native filesystem-drained or physical power-off indication.

The shared NVRAM import/export/delete menu remains separate and unsupported;
the container is not a generic imported-phone NVRAM format.

The [verified virtual shutdown](virtual-rtc-power-off.md) reaches the native
NV/disk/FS returns and both RTC commands before the virtual cut. The host then
commits the completed NOR/virtual-record pair once. A fresh reset restores
identical mapped filesystem bytes and all four registered records/two paths
with clocks0. This establishes durable data at reset, not a complete second
boot or changed-setting persistence. A required flush failure retains its
separate storage error even when the native power-off request is accepted.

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

**CONFIRMED component and actual native-data restoration:** the genuine
`native-home-return-20261103-202222/home-stable.ppst` archive, SHA256
`5b4a1f139b0d2fc8e650700834d67fedd16c95551a9624c42e69056f544c46af`,
supplies all nine native filesystem sectors and four protected blocks belonging
to two paths (15,200 registry bytes). Export and fresh cold restore preserve
the complete native ARRAY, mapped volume, registry and path geometry exactly.
A stored protected block then passes the unchanged codec's read/transform/
checksum checks; arbitrary ciphertext remains rejected. No guest instruction
or input is supplied by this restoration test. This original component result
is distinct from the later native cold-Home acceptance below.

The external review artifact is
`research/persistent-home-native-20261103/phone-storage.json`, 50,152 bytes,
SHA256 `eeeb4fceeab81f191cf809c2bf3e4ff47d2da48000a170468e5c4c41f4618409`.
Its `proof.json` explicitly retains `native_cold_boot_acceptance=False`:
restoring native-created data is not yet evidence that a full cold restart has
consumed every native filesystem/NVRAM path successfully.

**CONFIRMED native cold restart:** the later immutable-source cold run consumes
the stored protected files through two native read/decrypt/checksum operations
and two same-byte update/encrypt operations. ARRAY contents, registry ownership
and the original container remain unchanged. Subsequent guarded continuation
of this persisted seed reaches the exact native Home checkpoint and original
pixels; see [cold-Home evidence](persistent-cold-boot-evidence.md#confirmed-native-cold-home).
The separate later post-shutdown container now reaches the same Home through
an independent single-source clocks0→Home run; see its
[native reboot receipts](post-shutdown-cold-home.md). The original Languages
menu also selects English and exports a changed container. A separate new
machine consumes that exact container from clocks0 and renders native
**Insert SIM / Options / SOS**, with all17 no-SIM guards passing. This proves
durability for that setting; see [native language evidence](native-menu-settings.md).

Regression coverage includes coupled volume/registry readback, unknown
ciphertext, failed `fsync`/replace with retry, malformed metadata/checksums,
protected extents/path aliases, pending-work deferral and host Reset/load/close
routing. Firmware, records, storage containers and runtime captures stay
external. Desktop automation remains disabled.
