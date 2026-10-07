# Optional analog watcher resources

The default OT-715 compatibility profile supplies `116D=0` to disable an optional periodic
analog watcher through the original firmware's own zero-period branch. Its
unknown threshold `116C` has placeholder storage and a pointer for native
initialization, but semantic guest reads of that value stop. The current
complete virtual factory header permits only the original bounded byte-sum
integrity scan to read these opaque bytes; it does not expose a new threshold
consumer. No calibrated threshold,
analog sample, message event, scheduler result or ADC completion is fabricated.
`--no-factory-resource-fallback` selects strict OT-715 mode. LG behavior remains unchanged.

## Raw evidence

The original tag-11 kind-1002 index table at `03F0BFE8` assigns two bytes each
to `116C` and `116D`: their offsets are 490, 492 and 494. Native initializer
`03C1BCA4` opens/caches their pointers via the original resource getter at
`03C1BCE2` and `03C1BCF0`, into `030808A8` and `030808AC`. It then returns zero
itself. The decompiler loses these getter arguments and describes some later
pointer dereferences as reads at `FFFFFFFF`; the binary establishes the actual
cached pointers.

`116C` is an unsigned threshold (**CONFIRMED**): callbacks `03C1BE2C` and
`03C1BF10` load it with `LDRH` and compare unsigned in opposite directions;
message-state handlers `03C1BF2C` and `03C1C038` also compare a message halfword
against it. Its physical meaning, units, calibration and valid sample range
remain **UNKNOWN**. It is not classified as a boolean or inferred from a
misleading decompiler global name.

`116D` supplies a periodic-request magnitude (**CONFIRMED**). For example,
`03C1BE70..78` loads this halfword and stores it into descriptor `030808DC`;
`03C1BF5C..62` writes the zero-extended value as a complete word. Native helper
`03C095A0` checks request pointer `+8`: if nonnull and its first u32 is zero,
`03C095B0..B2` executes its own `MOVS r0,0; POP`. It does not modify the request
flags or call the underlying scheduling/acquisition routine `03C08AE4`.
The same native helper distinguishes a null descriptor as a one-shot request;
zero period is not a blanket success response for all requests.

Thus zero is a supported disabled-period branch, used here as a **TENTATIVE
explicit offline policy**. Physical period units remain unknown. The known
watcher request at `030808C4` carries channel/selector byte eight at offset
`0x14`; its electrical endpoint has not been inferred from that number. This
change does not add an ADC channel sample or bypass the existing strict serial
endpoint behavior.

## Guarded boundary

`watcher_resources.py` is composed only when the factory fallback is enabled. The
common original image, tail-link and compiled-index guards remain active. This
watcher adds signatures derived from the external image for its initializer,
state handlers, literal pools and request helper, plus exact payload checks.
Cached pointers must still reference the supplied fields.

The `116C` field is pointer-cache only: byte, halfword or wider guest loads that
overlap its two-byte storage stop with PC/address/width and an unknown-calibration
message. Host diagnostics may inspect it. A future semantic consumer must be
understood before this guard can be relaxed.

At the known request helper, a periodic request must use the established
`030808DC` descriptor and its full u32 must actually be zero. This checks the
upper halfword too, rather than assuming that a native halfword store cleared it.
An unexpected descriptor or nonzero period stops. A null-descriptor one-shot
request retains the native path; any unknown ADC transaction or later threshold
read still stops independently. The guard never changes a CPU register or return
value.

## Validation and limits

External-firmware tests execute the original getter/length functions and verify
both u16 extents. The native request-helper test observes execution at
`03C095B0`, verifies original return zero and unchanged request bytes, and fails
if `03C08AE4` is entered. Mutation tests cover both fields, native code, cached
pointers, alternate descriptors and nonzero periods. Genuine guest loads test
threshold rejection, including a word overlapping the field.

The real-reset checkpoint `03C257B0` observes the original initializer returning
zero with both native pointers cached and the full six-MiB NOR image unchanged.
This proves initialization and the disabled request contract. It does not claim
that a watcher request was scheduled in that boot, that its physical input is
emulated, or that the surrounding application is complete.
