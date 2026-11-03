# Source-cold internal STAR probe

Run the current source from reset through native no-SIM standby, one internal
STAR contact press/release, and the firmware's number editor with a visible `*`:

```powershell
.venv\Scripts\python.exe scripts\probe_ot208_key_transition.py `
  "C:\Users\Tim\Downloads\208FW\OT208_ALNL1_Unlocked" `
  --output "$env:LOCALAPPDATA\w5200emu\ot208\runs\source-cold-star-20261103"
```

Use a **new external output directory** for each run. Existing paths and paths
inside the repository are refused. The firmware is external runtime input and
is never modified. Runtime NOR/NVRAM bytes are saved only in that external
capture directory. No prior runtime state is loaded.

The script uses `profiles/ot208-unlocked.toml` without overrides, including its
explicitly selected, separately approved compatibility policies. It creates the
normal machine once, before reset, and performs no class upgrades, guest memory
patches, direct firmware callback calls, queue writes or manual interrupt unmasking.
Unknown behavior retains the model's diagnostic stop.

The native setup boundary `0801C642` must have the recorded no-SIM screen,
installed key callbacks, keymap, empty key ring and released matrix. The native
KBD interrupt registration and mapping must already exist. Only then does the
script call the internal contact API once for contact7. The normal automatic
boot power-contact press/release remains in the history. Contact7 is released
once, after the continuous native WT observer verifies the actual playing-stop
store at `080E90D0`; it is not flipped immediately after injection.

Driver code `0A` translates through the image's actual key table to MMI code18
(`12` hex), STAR. The success check requires native MMI dispatches of that code
with kinds1 and0, the ordinary editor buffer containing `*`, screen IDs
`36ED/36ED`, and a changed native frame with dark pixels inside the white editor
body. The editor itself replays the stored key, so these dispatch kinds are not
claimed to be physical down/up events. The separate contact edge history records
the internal press and release.

The pixel check observes firmware pixels; it does not draw a glyph. It excludes
the bars, border row110 and red cursor. Captured blank editor frames15 and17
have no qualifying interior pixels; the later visible STAR frame23 has64,
bounded by `[110,88,121,99]`. The check also saves the earlier changed editor
frame separately from the final visible-STAR proof.

`--max-admissions` defaults to250000 bounded `machine.run` calls, each allowing
at most `--quantum` instructions (default100000). These run admissions differ
from the CPU instruction-admission counter. Progress reports both counters,
frames and native dispatch count, at most every250 calls or roughly30 seconds.
The actual boot can take several minutes. Exit0 means the full visible-STAR
check passed; exit2 preserves an incomplete budget/other stop; exit1 records a
diagnostic or source-consistency failure. An operator interruption also preserves
the current capture.

The output includes every native frame and its metadata, the no-SIM baseline
identity, first changed editor and final STAR proofs, trace, matching diagnostic,
low RAM/SRAM/reset window, runtime NOR, authored SHERIF map and capture hashes.
The manifest records the profile, input identity, Git state, source hashes and
native helper hash. Source hashes are compared again at completion; a change
during the run prevents a successful exit.

This is an **internal headless probe**. Physical host-key acceptance remains
OPEN: the script creates no desktop window, sends no OS key or cursor action,
and does not establish that a physical keyboard key reaches the emulator.

The completed normal-profile run `source-cold-native-star-final-20261103`
exits0 after508.507s,196,608,230 instruction admissions and19 native frames,
with result `headless_native_star_visible`, no error and identical start/end
source hashes. No model upgrade, guest patch or reused NVRAM is present.
It takes the pending-FF scheduling order and consumes the approved keytone
idle0/start2 once each. The final frame visibly contains `*` and matches the
native RAM framebuffer. See [complete acceptance evidence](native-star-ui-transition.md#complete-normal-profile-reset-acceptance)
for capture hashes, dispatch records and the five configured regression checks.

Preparation checks passed: compilation/help, three existing captured-frame
metrics, two pixel comparisons, three positive-budget guards, refusal of an
existing output, and two repository-path rejection checks. These checks did not
construct or execute an emulator; they are separate from the completed native
run and its actual capture/source hashes above.
