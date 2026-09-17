# OT-715 configuration halfword 06000810

The first observed access to `06000810` is a read-modify-write, not a status
poll. Original Thumb `03C1FBF6` executes:

```text
03C1FBF8  LDR  r0, =06000800
03C1FBFA  LDRH r1, [r0, #10]
03C1FBFC  LDR  r2, =0000FFFE
03C1FBFE  AND  r1, r2
03C1FC00  ADD  r1, #1
03C1FC02  STRH r1, [r0, #10]
```

Those original bytes and the two literal words at `03C1FC50` were checked
against the raw image. The function then reads resource `120B`, inverts its
byte, calls the existing native board-serial routine `03C1B57A`, and stores
one at `03084184`. The latest real-boot trace contained no preceding access
to `0810`; the first read occurred at this exact PC after the startup barrier.

Setting bit zero and retaining the upper fifteen bits is **CONFIRMED**.
Configuration storage is a **STRONG INFERENCE**. The electrical meaning of
bit zero, all other fields and the physical reset value remain **UNKNOWN**.
There is no evidence here for a ready flag, completion event, IRQ or power
transition, and the device implements none of those effects.

`SystemControl` exposes the exact halfword as retained configuration. A real
halfword write establishes subsequent readback, including its upper bits.
In strict mode its initial value is unknown and a read stops. The OT-715
compatibility profile provisionally chooses reset zero, but that value is
readable before the first guest write only at Thumb PC `03C1FBFA`. The live
12-byte instruction sequence and eight literal bytes must still match the
original bit-zero RMW. A different PC, ARM state, changed mask/instruction or
missing code evidence stops. Thus no other initial consumer receives a
blanket zero for unexplained status bits. The upper-bit reset choice remains
**TENTATIVE**, even though this caller only copies them back unchanged.

Other access widths, shifted accesses and values outside a halfword stop.
The route covers only `06000810..06000811`; existing reset-cause, DSP, input
and other control-register ownership is unchanged. The compatibility behavior
is confined to the OT-715 machine. Trace events distinguish a provisional
initial read from readback established by a real write; snapshots expose the
retained value and whether a guest write has occurred.

`tests/test_ot715_misc_control.py` has 18 tests. Five execute the original
external instruction sequence with initial values zero, one, `8000`, `A5A4`
and `FFFF`, proving that only bit zero is set and executable NOR remains
unchanged. Other tests cover strict unknown reset, retained guest writes,
PC/state/code guards, repeated reads and unsupported widths/values. The five
native tests skip without `OT715_FIRMWARE`; no firmware input is embedded.
