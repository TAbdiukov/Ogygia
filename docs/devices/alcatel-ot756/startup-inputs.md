# OT-756 startup contacts and native power decision

These contracts concern the supported external 16 MiB image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Physical switch labels, electrical reset values and keypad IRQ acknowledgement
remain **UNKNOWN**. The implemented route supplies bounded virtual board inputs;
original instructions perform startup admission and choose whether to continue
or shut down. Admission is a separate milestone from native task dispatch/Home.

## Matrix and logical-ID correction

**CONFIRMED — BINARY:** the configured selector `0x1508` byte is **`0x17`
(23 decimal)** at raw `0x7FDCB9`. Earlier unprefixed references to logical
"17" meant this hexadecimal value. Decimal 17 is `0x11`, which is absent from
the actual table. The `0x17` entry occurs at index 22 of the 25-byte table at
raw `0xB86F92`, giving **sense 4, drive 2**. Its physical label is **UNKNOWN**.

Original software reads halfwords at sense `0x06000820` and the drive latch
`0x06000824`, and writes halfwords to the drive latch. Five drive bytes at
raw `0xB86F88` are `1E,1D,1B,17,0F`: each clears one low drive bit.
The software tests a zero sense bit as a held contact. Active-low selection is
**STRONG INFERENCE — BINARY**; table contents and operations are confirmed.
With only contact `(4,2)` held and drive `0x1B`, the seven-bit sense result is
`0x6F`. End-of-scan drive zero selects all five low drive lines under this
policy; it does not mean that no drive is selected.

`ot756.keypad.Keypad` implements policy `ot756-polling-contact-matrix-v1`.
It loads the tables from the hash-checked external image, retains the full
halfword drive latch and exposes only the 25 table positions. Physical contact
changes affect sampled sense bits; they do not create native messages or
change startup flags. Independent-contact union, initial drive zero, initially
released contacts, released unrepresented sense lines 5/6 and zero bus bits
7..15 are **virtual policy**, without a physical ghosting/diode claim.
Native scan delays, debounce, filtering, allocation and routing remain guest
instructions. Unsupported register widths and contacts fail clearly.

The original periodic scan uses the five masks at raw `0xB86F8D`, producing
`sample[drive] = mask[drive] & sense & 0x7F`. It stores five sample bytes,
compares them with `[0x03166B08,0x03166B0D)`, then uses the native allocator
and publisher at `0x03B47EA2` to send event `0x1682`, with those bytes at
message offsets 16 through 20. That event is a matrix snapshot, not a release
or UI-readiness signal. Masks do not establish that excluded contacts are absent.

## Hold through all native checks

The original startup contact checker `0x03B48348` first opens tag `0x17`,
gets selector `0x1702` and closes its handle. The supplied field is a zero
halfword, allowing the physical scan. Native instructions translate the logical
ID through the table, drive the selected column, wait, read sense and restore
the low drive bits. Resource handles, returned pointers and message ownership
are not replaced by this contact endpoint.

Three instruction-confirmed phases require a stable held contact:

1. `0x03B478D8` checks it after capability filtering. An absent result clears
   source bit `0x10` in the native merged halfword at `0x03167FE8`.
2. Platform code repeats the check at `0x03B489D0` up to eight times, with
   original waits. Any absent result can clear that source before admission.
3. `0x03B48F4C` checks again. A present result causes original `STRH` at
   `0x03B48F5A` to publish accepted mask **`0x0001` (bit 0)** at `0x031680BE`.

The passive release boundary is the next instruction entry, `0x03B48F5C`,
after observing that original store complete and the accepted bit actually set.
The observer verifies Thumb SVC, original code identity and the immediately
preceding store. It then releases the host-owned contact and records
`STARTUP_ADMISSION`. It writes neither accepted/source flags nor a success
return, and uses no fixed hold delay. A manually entered function fixture cannot
stand in for the original reset-to-admission route. Actual validation and later
stops are recorded in [status](OT756_STATUS.md).

## Explicit investigation inputs

Defaults are `startup_latch: 0` and `hold_startup_contact: false`. Under the
modeled cold baseline, no admitted startup source legitimately leads the native
code to its OFF path. Holding a contact alone does not manufacture a source.
For the source-`0x10` investigation, save this explicit JSON profile:

```json
{"machine":"alcatel-ot756","startup_latch":16,"hold_startup_contact":true,"counter_ticks_per_opportunity":32}
```

Then run with independent diagnostic storage:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --config C:\external-config\ot756-startup.json --fresh-nvram --output artifacts/devices/alcatel-ot756/startup-input-check --stop-at STARTUP_ADMISSION --max-quanta 10000
```

Source 16, the initially held physical contact and 32 raw counter ticks per
returned CPU opportunity are **virtual investigation policy**, not recovered
factory reset inputs or clock calibration. This is the tested profile for the
10,000-quantum recipe; using the default one-tick policy can exhaust that budget
before the original timed checks finish. Original capability `0x1501`
bit zero permits source `0x10` in this image. No retained reset cell, recovery
magic, readiness mask or accepted power flag is forced. A successful named stop
proves only its recorded admission boundary, not Home or persistence.

**CONFIRMED — NATIVE_RUN UNDER HLE:** `hle-checkpoint-admission` reaches
the original accepted-mask store and releases the contact at the named boundary
with this profile. Its source fingerprint is
`a8a66d869d158cc434530e4e34153f3a67b270febead159bf7f333e6f85d6168`.
The run starts at original reset, with the separately documented memory HLE,
serial completion and virtual revision policies; absent imported instructions
are not executed by that result.

## Native OFF and remaining input boundary

**CONFIRMED — BINARY:** platform `0x03B48A00` enters `0x03B42790` when
the native accepted-source decision is zero. That routine writes halfword
`0x10` to `0x06000800`, invokes its original delay helper with argument 64
(rounded up to two raw counter ticks), polls bit 1 of
`0x06000804` while set, writes `1` to `0x06000800`, then loops at `0x03B427B0`.
`PowerControl` supplies only this guarded command/poll/command contract under
policy `ot756-native-cold-shutdown-virtual-prepare-v1`; its two-raw-tick prepare
delay and busy-bit completion are **virtual policy**. Polling does not finish
the operation. The host recognizes the original permanent loop after the
modeled OFF command; this outcome is not Home or ordinary power-key behavior.

The delay helper leaves volatile LR as `0x03BB9C01`: its nested `BL` at
`0x03BB9BFC` sets LR, and `POP {r4,r5,pc}` at `0x03BB9C00` restores PC
without restoring LR. Native status/OFF accesses confirm that value; the outer
shutdown return frame still retains `0x03B48A05` at `[SP+12]`. Earlier guards
that expected direct-call LR `0x03B427A5` were corrected. Argument 64 is a delay
input, not a GPIO-pin operation. `hle-checkpoint-cold-off` observes the original
command sequence and permanent loop with source zero and no held contact under
the explicit virtual policies. It passes only that scoped OFF outcome.

The startup source latch also has mixed original access widths: the pre-scatter
helper reads word `0x0600080C`, while `0x03B477DC` later reads a halfword.
Both consume the modeled source input. Correcting the later width does not
authorize other registers or make the entire aperture readable.

## Stored PWM configuration after admission

**CONFIRMED — BINARY / NATIVE_RUN UNDER HLE:** original held-contact
continuation reaches halfword configuration at `0x06008800/04/08/0C`.
The first strict read is at `0x03B70786`, not the earlier transcribed
`0x03B70486`. Low ten bits hold channel-1 duty/period and channel-2 duty/period,
respectively; native resource `0x1B09` supplies channel-2 period/configuration.
The modeled `PwmConfig` stores only guarded original accesses. Initial zero
values, reserved zero bits and the bounded register policy are **virtual policy**;
no channel-1 period write is authorized. Percentage/fade callers and native
duty/period comparisons support a PWM/backlight role as **STRONG INFERENCE**.
Waveform, frequency, physical divider meaning and visible brightness remain
**UNKNOWN** or unimplemented. The `hle-pwm-resume` run observes native RMW
traffic before stopping at the separate, unimplemented `0x0600D800` register;
stored configuration does not complete that next device or establish LCD output.

The source-2 handler reads halfword `0x06004014`; its status bits enqueue native
scan/release work. Cause acknowledgement and complete edge semantics remain
**UNKNOWN**, so the keypad endpoint asserts no IRQ and leaves that register
diagnostic. Host-window keys, interactive menus, repeat/press/release acceptance
and M5 remain unsupported. See [resource evidence](resources.md) for table and
native ABI details, and [serial evidence](serial-evidence.md) for the separately
owned startup transport.
