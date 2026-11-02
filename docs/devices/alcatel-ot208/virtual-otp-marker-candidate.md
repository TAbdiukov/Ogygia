# Approved one-byte virtual provisioning-marker policy

The user explicitly approved one virtual `FF`
input at the unlocked firmware's logical OTP offset `0A`. The physical OTP
byte, its provisioned meaning and its relationship to the original handset
remain **UNKNOWN**. `virtual-unprovisioned` names an emulator policy; it does
not establish a physical erased or factory value. The active unlocked profile
explicitly selects this separate essential input; component/profile defaults
remain strict. Its implementation and regression checks were prepared before
approval. Enabled real-firmware continuation has its own acceptance record.

The proposed input extends no stored identity region. The existing ten-byte
virtual test identity at emulated bus offsets `100..109` stays unchanged.
In particular, the ROM byte after its native default is the start of another
record, not evidence for this flag. No RAM, instruction or assertion is patched.

## Actual dependency and native consumer

**CONFIRMED runtime:** after the MED runtime parameter and audio copies, the
native reader reaches copied PC `00002A88` with an individual byte read from
`0800010A`. The first controlled capture stopped at73,969,508 admissions;
the independent clean source run stops at73,969,503, device clock85,494,585,
with456 validated task dispatches and186 sleep/wake pairs. It still has only
the original startup-logo frame and no native UI key event.

The call is device1, logical offset `0A`, length1, destination `25904`.
Its source is a separate direct call from unlocked `080D2D0C`, uniquely
matching original `sub_D2E70`; reference C lines229054–229095 support the
one-byte request. It is not a wider read of NVRAM LID `0050`, and no separate
SVN record at this byte has been established.

The unchanged native chain is:

`080D2D0C → 0818DCA8 → 081A5C9C → copied 00002D80 → copied 000029F0`.

At the actual read, SP is `25874`. The saved returns at offsets `24`, `3C`,
`64` and `8C` are `2D93`, `081A5CDF`, `0818DCED` and `080D2D23`; other
saved arguments bind the exact device, mode, offset, length and destination.
The consumer's ordinary-memory validation record is at `25A60`. Its first
eight bytes have SHA-256
`a3eace5ee036cdf54706d79693d786eaf5cc171d2c5731e4cc6b23b7d8927266`.
The candidate requires that exact current configuration rather than assuming
the flag is harmless for other records.

**CONFIRMED isolated native execution:** with successful transport and that
record unchanged, byte0 reaches the existing native assertion call at
`080D2D68`; all255 nonzero byte values, including `FF`, return normally at
`080D2D6C`. The code explicitly tests `FF`, then zero, then the record's
fields. Failed transport also reaches the assertion. The byte therefore is
an essential provisioning/security input, not a discarded debug scalar.
Choosing `FF` deliberately selects an existing native branch. It is not a
recovered historical value or a noninterference exemption.

## Guarded interface and limits

`src/ot208/virtual_otp_marker.py` provides:

```python
VirtualOTPMarkerInput(
    external_composed_image,
    memory_read=machine.read,
    registers=machine.cpu.reg,
    flash_snapshot=machine.flash.snapshot,
    enabled=False,
)
```

The enable property is read-only. `read_override(offset, width, *, pc, sp)`
returns `None` by default without consulting runtime callbacks. If explicitly
enabled, it returns the fixed `FF` only once, after all these checks:

- Exact composed unlocked-image SHA-256
  `4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
- Offset `10A`, width1 and both supplied/live PC `2A88`, with the actual
  byte-loop registers, one-byte destination and bounded low-RAM stack.
- NOR state `AMD_SECSI`, a real entry count and the final ordered global
  `AA/55/88` command history, at their exact halfword widths.
- The existing separate ten-byte identity region's exact size and hash,
  unchanged live consumer/wrapper code, copied reader/dispatcher code and
  literals, saved caller chain and current validation-record hash.
- The consumer local is still its native initialized zero before the read.

The checked copied windows are `29F0+CC ← 08270080` and
`2D80+50 ← 08270410`; the native windows are `080D2D0C+64`,
`0818DCA8+5C` and `081A5C9C+4C`. All guard reads use bounded ordinary memory.
The model has no write callback. It cannot enlarge SecSi regions, alter the
ordinary flash array, provision a factory identity, supply another byte or
acknowledge any command. A repeated exact request remains diagnostic pending
its own runtime evidence. All other sites delegate to the ordinary NOR owner.

The FlashBus adapter asks this policy before the existing strict
SecSi reader, then uses the bus's existing temporary read-view restoration.
The normal exact entry/exit protocol and unknown-byte diagnostics remain in
[flash evidence](flash-evidence.md). Profile/CLI selection is a separate root
integration, selected by `otp_marker_policy=virtual-unprovisioned` only in the
explicit unlocked compatibility profile.

## Validation and remaining acceptance

The candidate file and existing SecSi transport suite pass109 checks with the
external unlocked image configured:79 candidate cases plus30 transport cases.
These cover disabled behavior, one-use scope, wrong widths/types/callers,
every saved argument/return, live code/literal mutations, incorrect entry
history, identity-region changes, validation-record changes and immutability.

Two tests execute real external image code. One checks all256 hypothetical
byte inputs against the unchanged consumer. The other executes the actual
copied LDRB/store loop with the candidate input, verifies the sole native
byte store, and restores the temporary flash read view. Neither embeds image
bytes or compiles the C representation.

An independent offline check against the actual captured stack and NOR state
admits the hypothetical candidate while the disabled form supplies nothing.
Its metadata-only external report is
`research/secsi-marker-guard-review.json`, SHA-256
`88cbb22b2d3ccc9c3c8929c1b4d5f9bf559f6f9246a68e6057a0bb23dd512576`.
The independent consumer review is recorded externally in
`research/secsi-marker-native-review.json`. These are review experiments,
not live activation. A clean enabled firmware run, later GUI frame and host
key transition remain separate acceptance work.

The selected adapter/profile group subsequently passes147 focused checks,
including eight full-machine native FlashBus entry/read/exit cases. The user
then approved the fixed input. Controlled continuation of the clean captured
run issues exactly one virtual marker, takes the firmware's ordinary nonzero
branch and reaches a later ADC polling wait. This verifies the approved gate
in that continuation; a new enabled cold run and Home/input acceptance remain
separate. The current marker's physical value and meaning are still UNKNOWN.
