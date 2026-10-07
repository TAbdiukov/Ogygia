# Native IAL tone output

The supported image contains ten IAL melodies. Their original ARM interpreter
is separate from the DSP SEQ stream: a melody is copied by the native file
adapter into allocated RAM, then `03C26168` starts the interpreter and
`03C26020` reads its commands. No host renderer executes a decoded IAL score
in place of these instructions.

## Original frequency and timing path

**CONFIRMED:** `03C25F9E` splits a pitch byte into octave and pitch class,
loads halfword `1707[pitch_class]`, and shifts it right by `8-octave`.
`03C25D7A` selects prescalers `2,8,64,512` from `03C47F4A`, using thresholds
`65535,397,50` at `03C47F44`. It computes
`floor(13000000/(frequency*prescaler))<<2 | selector`; the 13,000,000 constant
is present at `03C2608C`. This is a firmware tone-domain constraint, not
evidence of the ARM processor's physical clock.

Duration uses the original tempo, duration code and modifier fractions.
`03C25F9E` divides the integer milliseconds by its original double constant
9.23 and stores a countdown. `03F0D30E` calls `03C26446` through `03F35F30`
every second frame-handler iteration. The existing board compatibility clock
uses eight phases per frame and 5200/3 phases per second; a countdown unit
therefore occupies sixteen phases, approximately 9.23077 ms. CPU instruction
budgets and host audio callbacks do not advance this countdown.

The original modifier bytes at `03C47F52..03C47F59` specify `1`, `3/2`,
`7/4` and `5/3`. The separate iMelody exporter/analysis decoder assigns the
nominal `;` notation `2/3`; that convention is not used to schedule playback.
None of the ten stored IAL assets uses modifier3. Component tests execute the
original playback conversion for all four modifier values.

When the native countdown expires, `03C26446` calls `03C0291C`, which retains
control bit14, writes the lower fourteen frequency bits to `0600B000`, and
sets enable bit15. A rest clears bit15 at `03C2653A`. Native callbacks consume
the next original command. The terminal path disables the oscillator and
enters state4, whose dispatch at `03C263F6` calls `03C02DE6`; state2's
`03C02E08` is a different sound path. Cancellation uses the original `03C25D22` and
`03C0293E` sequence. The emulator supplies no completion packet or artificial
timer deadline to the firmware.

## Missing factory data and explicit approximations

The supplied image's factory directory ends in erased flash, so resource1707
is absent. **MODEL FIT, 8 October 2026:** a twelve-halfword table is derived by
rounding thirty-two times the original DSP C4..B4 tuning at `03FEA72A` to integer
Hz. The preceding factor sixteen was one octave below matched Bip bip/Ring2
output; held-out Ring3 notes corroborate the shared correction. See the
[field evidence and remaining waveform uncertainty](ot715-ringtone-field-evidence.md).
The original octave shift and integer divider calculation execute unchanged.
These are approximate tuning values, not recovered factory bytes.
Only the exact original `03C25FFC` pitch-table caller, bounded pitch/octave
loads, and admitted native IAL request can consume them.

**CONFIRMED:** format0 chooses mode25 at `03C03B90`. The original
`03C03C5A → 03C03164 → 03C02ED4` route reads resource1700 row25 as signed
calibration bytes. ROM metadata `03C46605+25` is4, so the native code adds
its adjustment byte, clamps the result to0..63, and programs the PWM path.
**PROVISIONAL:** only the observed non-ramping preview's volume7 column is
supplied, using63, the maximum of that original six-bit clamp. Other columns,
mask1702 mode25 consumers, unrelated callers and ramping forms remain blocked.
This permits native gain initialization; it is not a measured acoustic gain.

Host output follows committed `0600B000` note/rest/disable writes. Frequency
is calculated by inverting the original divider equation; duration follows
the native countdown and board frame period. The waveform is an explicitly
approximate [quarter-duty pulse](ot715-ial-waveform.md), constrained by shared
even-partial and fourfold-null patterns across matched recorded notes.
Electrical PWM shape, analogue filtering,
speaker response, physical gain and phase behaviour at register retuning
remain unknown. The host master volume remains a host setting.

The [host edge correction](ot715-audio-edges.md) smooths the substitute
oscillator's transitions. Pitch, native countdown and completion remain
unchanged; the window is host presentation rather than an established analogue
envelope. Live output follows the enabled register until an original rest,
retune or disable, including when slow ARM execution exceeds the predicted
finite capture extent. Finite captures retain their original sample extent and
waveform suffix. See [host-throughput evidence](ot715-ringtone-pacing.md).

## State and validation

The native source pointer, interpreter state and countdown are ordinary guest
RAM. The device model retains request ownership, last register value and the
current note's guest origin/deadline. Restoring reconstructs the remaining
finite capture and resumes an enabled live oscillator even after its predicted
deadline; the original firmware owns its stop. Phase derives from the saved
guest origin. Host mixer handles and decoded admission caches are excluded.
The expanded synthetic
factory layout has a distinct archive identity so older cached native pointers
cannot silently reference moved records.

Focused tests execute the original resource wrapper, pitch conversion,
division and duration code against the external image; register-output tests
check timing-domain separation, bounded synthesis, cancellation, residual
phase, unsupported forms and unchanged protected image bytes. Native preview,
state and phone milestone validation results are recorded with the final
implementation validation rather than inferred from these component tests.

The focused tone/factory/audio selection passed **128 tests** with the external
supported image. This includes original state4 jump-table dispatch, rejection
of unrelated1707 and mode25 callers, corrupted code and malformed saved
ownership/counters/candidates, and failed-load isolation of the current mixer.

Native physical-key trials in ignored
`artifacts/devices/alcatel-ot715/ringtone-preview-20261006/` established:

- `native-ial-completion-state`: Rendez-vous produces22 notes and five rests
  across its two original passes, then one original disable/completion. An
  active-note complete-state roundtrip at phase14105 preserves the guest
  identity and note origin14104/deadline14744. All18 protected-NOR checkpoints
  remain unchanged.
- `native-ial-suspens-fresh`: uninterrupted fresh reset reaches Home at phase9568,
  then physical navigation opens Sounds and Suspens. It produces16 notes and
  eleven rests, followed by one original disable/completion. Active-note
  save/load and leaving Sounds with C pass; all31 protected-NOR checkpoints
  remain unchanged. Startup plus tone output contains172923 mono signed16
  frames at22050Hz, without a host-output error.
- `native-ial-switch-cancel`: physical selection Rendez-vous → Suspens →
  Rendez-vous followed by C produces three starts and three cancellations,
  each through the original interpreter-disable path. No tone remains active;
  active-note state roundtrip and all26 protected-NOR checkpoints pass.
- `native-ial-other-eight`: a valid current-layout Sounds checkpoint is resumed,
  then physical selection `-12,1,1,1,1,1,2,2` reaches Cucaracha, Danse, Bip bip,
  Ring, Ring2, Ring3, Film and Mozart. Each receives a bounded4000-phase dwell
  before switching or leaving with C. The eight original format0 descriptors
  (`90A3A30F`, `10`, `11`, `12`, `13`, `14`, `16`, `18`) produce eight starts,
  55 register notes, 21 rests and eight original cancellations/disables. The
  final tone is inactive with no deadline;257268 captured signed16 frames
  have no host-output errors. All33 protected-NOR checkpoints and all recorded
  production source hashes remain unchanged. The private
  `bounded-ial-summary.json` records each selected source, exact descriptor,
  native request/start time and observed note/rest count. This is an additional
  post-init playback/cancellation trial, not eight fresh-reset runs or a full
  playback-completion test for those melodies.

These are instrumented correctness trials. Their wall times include capture,
complete-state construction and parallel work, so they are not host-speed
benchmarks. All ten IAL catalogue assets have now started through native UI
selection and produced register-driven host audio. Rendez-vous and Suspens
also have complete two-pass playback and active-note save/load evidence; the
other eight have bounded playback and cancellation evidence. Complete
end-to-end playback of every catalogue melody is not claimed.

IAL support remains separate from VOX compressed audio. Supported original
VOX/Games resources now use their own [independent GSM-HR decoder and guarded
stream1 transport](ot715-vox-playback.md); neither path establishes the other's
physical output calibration or the original DSP ISA.
