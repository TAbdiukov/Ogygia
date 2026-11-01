# Unlocked firmware continuation

The user has selected the external ALNL1 unlocked package for further milestones
and approved supplying its exact clear SECRO input through an explicit
compatibility policy. Locked-image development is shelved at the authentic logo.
Hardware encryption/decryption remains UNKNOWN; this approval does not establish
or replace arbitrary Security Engine outputs.

Use the checked-in explicit configuration for active continuation:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --config profiles\ot208-unlocked.toml --window
```

It enables the two user-approved policies below. The firmware/package remains
external; strict profiles still stop on unsupported Security Engine outputs.

## Approved clear provisioning policy

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m ot208 C:\firmware\OT208_ALNL1_Unlocked --set variant=alnl1-unlocked --set ram_size=0xa000 --set mode=ui-first --set secro_policy=provided-clear --window
```

This explicit policy validates the complete image/SECRO hashes, native wrapper
and ABI, mode, seed and every ordered source word. It supplies exactly514 words
from the external package, then disarms. Guest instructions perform all stores
to1E5A8 and return normally. No ROM or RAM task/global table is patched.
Diagnostics label supplied provisioning compatibility and the still-unknown
hardware cipher. Every other operation remains diagnostic in this profile.

Validation:46 provisioning/component/native-copy checks pass. The actual native
return at080D691E is observed only after every guest destination store; the full
2056-byte destination exactly matches the external SECURE_RO input. An actual
continuation performs76,642 native NOR program halfwords before the following
new NVRAM-encryption boundary.

## RTC alarm fields

The first approved provisioning probe completes514 ordered SECRO data pairs,
then stops on a new native read16 at80210030, PC081A6A86. Raw reader
081A6A84..081A6AA4 loads second/minute/hour/day/month/weekday/year alarm fields
at30/34/38/3C/44/40/48 into a guest-owned seven-byte structure. Supporting original
C is FBF0C, lines272455 onward. The corresponding setter1A72AC writes and checks
these fields. The [manufacturer RTC register definitions](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=173)
agree on these exact halfword registers.

The model retains those alarm settings independently of the calendar, with its
existing zero-reset/immediate-write/frozen-clock policy. It does not fabricate
alarm interrupts. Thirty RTC tests pass, including alarm/calendar isolation,
exact widths and still-unsupported holes.

The clear-only continuation reaches a second native Security Engine call: encrypt1,
source/destination1D55C, length76C, seedBB13BE00 at62D08, mode14. This operation is
outside the approved SECRO block and remains diagnostic. Its higher-level purpose
was identified as protected native NVRAM creation; the earlier514 supplied words
alone do not justify returning unknown encryption results. External capture:
`runs/approved-unlocked-alarm-fields`.

## Approved virtual runtime storage

The user separately approved a virtual reversible encoding for firmware-created
NVRAM records. `nvram_policy=virtual` requires unlocked/ui-first/provided-clear.
This public emulator format is not the physical chip cipher. Imported ciphertext
is rejected before outputs; only completed records issued by this runtime for
the same path/seed can be decoded. State is volatile and the registry is bounded.

Before a call, the read-only context guard verifies native code fingerprints,
caller/frame layout, file pathname, encryption flags, seed pointer, packed size,
live source hash, checksum and padding. The transport validates every source
word and the correct output port. An odd word count requires both native
source-only zero writes before registry enrollment. Native instructions perform
all checksum/preprocessing, output stores and filesystem calls.

CONFIRMED actual run: both ST33A000 and ST33B000 records complete475 virtual
encoding words and two source-only trailer writes. The next stop is an exact
halfword zero write at80000314, PC081AC6F8. External capture:
`runs/virtual-unlocked-nvram-first`. This is progression past provisioning and
initial protected storage, not yet native tasking or a key/frame transition.

Validation:116 codec/context/transport/native-provisioning checks pass;
compileall and whitespace checks pass. No arbitrary SE operation is enabled.

## UART gate no-op

Raw unlocked081AC6F8 corresponds to original1ACDE0: the UART gate helper
selects bits8/100 for channels0/1 and leaves the selected mask zero for channel2.
The documented PDN_SET1 write-one-to-set register80000314 therefore treats that
exact halfword zero store as a no-op. Existing retained state is preserved;
other widths remain diagnostic. Two focused configuration checks pass.

An actual fresh unlocked run then reaches50,498,540 admitted instructions and
108,045 native program halfwords before a new NOR AA/55/88 sequence at00002A80.
External research capture: `runs/live-unlocked-20261101`. Further diagnostic
continuation can reuse the paused guest while models are refined; milestone
acceptance still requires an independent clean-start verification.

## Security-sector identity and native validation

The native AA/55/88 sequence enters the selected flash driver's SecSi view;
byte loads read exactly offsets100..109 and AA/55/90/00 exits. This is the
ten-byte NVRAM LID0050 `IMEI IMEISV` request. Its logical-to-physical sector
mapping and the handset's factory identity remain UNKNOWN. Strict models supply
no data; the explicit virtual-storage profile supplies a labelled virtual slot.

Disproved policies: erasedFF bytes complete transport but fail the native
seven-byte checksum; copying the image's unmodified identity default also fails.
Descriptor5234 selects external native default082321B6, ten bytes with SHA-256
`161b0b20a90c8e9b9d3437317d97ce2a5d05014b5908995d112c3da59915be21`.
Its stored check byte is0 while actual native080CBB2C computes2.

The virtual slot now preserves that external default's first seven bytes and
last two bytes, deriving byte7 by the proved native rule: for each packed byte,
add its low nibble and the decimal digit sum of twice its high nibble; the
check digit is the negative total modulo10. Independent raw execution confirms
100 vectors. Identity bytes are read from the external runtime image, never
bundled; the guest's validator, resource flags, globals and instructions are
unchanged. This virtual test identity is not a recovered factory IMEI.

A new clean boot passes SecSi and the native identity check, reaching60,723,406
admitted instructions and124,025 native program halfwords. The next actual stop
is a sector-relative AA/55/80 erase-setup command at00002800. The nine-sector
native allocation remains the mutation boundary. Validation:113 configured
NOR/variant checks pass, including native-default identity and checksum guards.
The user's seven-minute commit hold was observed before committing this slice.
