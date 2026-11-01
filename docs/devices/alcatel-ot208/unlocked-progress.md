# Unlocked firmware continuation

The user has selected the external ALNL1 unlocked package for further milestones
and approved supplying its exact clear SECRO input through an explicit
compatibility policy. Locked-image development is shelved at the authentic logo.
Hardware encryption/decryption remains UNKNOWN; this approval does not establish
or replace arbitrary Security Engine outputs.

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

The actual continuation reaches a second native Security Engine call: encrypt1,
source/destination1D55C, length76C, seedBB13BE00 at62D08, mode14. This operation is
outside the approved SECRO block and remains diagnostic. Its higher-level purpose
is under investigation; the earlier514 supplied words do not justify returning
unknown encryption results. External capture: `runs/approved-unlocked-alarm-fields`.
