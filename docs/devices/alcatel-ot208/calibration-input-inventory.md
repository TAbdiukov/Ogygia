# Bounded calibration-input inventory

The read-only inspection was limited to the two user-provided input folders
under Downloads. It did not search unrelated Downloads or personal data.

| Provided folder | Files enumerated | Total bytes |
| --- | --- | --- |
| `208FW` |20 |414,924,374 |
| `Alcatel-OT-208-Firmware-Emulator-Handoff-Kit` |49 |48,614,154 |

Counts include duplicate expanded inputs, archives, IDA databases and generated
static reconnaissance. Archive members were inspected in memory without
extracting firmware into the repository. No source input was changed.

## Input identities and provenance

| Input, relative to the folders above | Bytes | SHA-256 |
| --- | --- | --- |
| Original JRD23/MT6223 `.BIN` |4,194,304 | `899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0` |
| Original `.BIN.c`, `208FW/208-AIO` |16,737,982 | `3a5a1c76ac56d51bc6795b94f8d228d9d6c5af82e583e8264c756aa1deb5fbea` |
| `208FW/OT208_ALNL1_Unlocked.7z` |2,044,838 | `6ea75ffe3791f793e8bdb266511de2036b1972e92b1575cfec309d43f03b3d05` |
| `208FW/208C_SATURN_CUUA_V1.1_CDMA-UA.7z` |3,174,191 | `af465613ad2757f11a3a5d482974d47f0d740603873766e5e08cc9494ed2d47e` |
| Expanded `208C_SATURN…Jul-21-2011_nouserdata_riffdump.bin` |8,388,608 | `33c53c734758cddbea8b5418e48fb33749c969d3a0efe670207aaf3d70fbbd10` |
| `208FW/208-AIO/JRD23…BIN.zip` |2,488,250 | `58ecc696996961bbce32af367ffa99d105a25b72ade786b47ba7fbff91e292da` |
| Kit `Alcatel-OT-208-Firmware-Emulator-Handoff.zip` |2,586,164 | `3e014fb6d37d336ebd9851027d00c3edc81e936bf8cc1d4cfaaafd4037bb9994` |

CONFIRMED: the four original-image copies in `208FW`, `208-AIO`, the kit
root and the arranged kit's `firmware/ot208-runtime-image.BIN` match the first
hash. The unlocked archive contains exactly the five scatter sections and
`scat.sca`; every decompressed member matches the expanded section identity
in the [unlocked variant evidence](unlocked-variant.md). It supplies no extra
ADC/DSP capture. The CDMA archive contains only its8MB image, matching both
expanded copies. The `.BIN.zip` contains decompiler C only; the handoff ZIP
contains documents and reference C.

STRONG INFERENCE: the differently named208C/SATURN image is a Qualcomm-family
CDMA platform, rather than this MT6223 GSM target. Its binary contains Qualcomm,
QSC, MSM, REX and CDMA identifiers, with no MAUI/MT6223 identifier found in the
targeted check. The filename's `riffdump` label is not proof of matching OT-208
hardware provenance, acquisition conditions or command7 behavior. Neither it
nor its IDA/decompiler representations establish MT6223 calibration outputs.

## No matching measurement evidence

No supplied ADC/DSP transaction capture, calibration measurement log or
matching physical command7 trace was found within this bounded inventory.
The two Python tools arrange the handoff or perform static binary/C scanning;
they are not hardware capture programs. Generated CSV/JSON files are static
scanner output. The arranged `runtime-discoveries.md` is an unfilled template,
not an observed device trace. Instructions describing future captures are
requirements for work, not evidence that those captures were supplied.

The original image does contain filesystem/NVRAM data. Its `3A0000..3F7FFF`
range has187,471 non-FF bytes out of360,448, SHA-256
`39a25edfef7f3bd26a6baa3967c44c8e49feb9f836b6e43cae819b98c2552277`.
Targeted metadata checks found NVRAM/NVD_DATA/FAT12 markers and the known
`ST33A000/B000` SIM-lock filenames. No matching RF measurement record was
identified. Filesystem contents are not proven ADC/DSP measurements; their
presence does not authenticate an output for the current calibration request
or justify substituting them for a physical result.

The original IDA `.id0`, `.id1` and `.nam` files were present but locked:
read access was denied, so their contents/hashes were not obtained. No user
application was closed to access them. This is a stated inspection limit.

This inventory adds no compatibility policy, imported ciphertext support,
provisioning substitution or generated measurement. Firmware, archives,
reference C, databases and captures remain external; no input bytes or copies
are included in Git. The document remains uncommitted under the milestone hold.
