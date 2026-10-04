# Native resource131D flags

The actual task initialization stopped on missing `131D` in the original
resource getter, reached through `03C345B0`. The binary establishes a one-byte
field: `03C345B4` performs `LDRB`, and `03C345B8` stores the result at
`03092B42`. The ID and cache literals are at `03C34690` and `03C34694`.
The C representation agrees with this direct load/store, but the following
branch behavior comes from original instruction bytes.

The default OT-715 compatibility profile supplies one provisional zero byte. This is an
explicit flag policy, not a recovered default:

| Bit | Confirmed native use | Zero policy |
| --- | --- | --- |
| 0 | `03C32604` loads the cached byte; shift-left31 and `BPL` at `03C32610` select its early return. The other path compresses runs of halfwords, allocates a message and queues it. | Retain the native early return before the optional message copy. |
| 1 | `03C254AE` fetches `131D` again. `LDRB`, shift-left30 and `BMI` at `03C254B8` decide whether to skip the subsequent `03C1C2EA` condition. | Execute that original condition; its return value and subsequent branch are unchanged. |
| 2–7 | No use established by these consumers. | Zero; further meanings remain unknown. |

The bit0 path is strongly inferred to be an optional display-data export or
diagnostic copy. The drawing caller at `03C32732` invokes the actual native
display transfer `03C1A4B6` before calling this helper at `03C32740`. Disabling
the message copy therefore does not replace or suppress that earlier drawing
operation. The recipient and broader bit1 semantics remain unresolved; this
compatibility behavior does not claim a complete diagnostic protocol.

Both getter and length lookup check the owned tag13 record and the exact known
consumer instructions/literals against the supported raw image. Once this
synthetic field is read, the cached consumer additionally verifies that its
byte remains zero. Changed payloads, cached flags or consumer code stop with
an explicit trap before exposing an unsupported optional path. All guards
belong to the OT715 factory-resource compatibility profile; strict mode and LG
behavior are unchanged. No instruction or return code is patched.

The 17 external-firmware tests in `test_ot715_resource_flags.py` execute native
getter/length, cache initialization, the bit0 return and the bit1 branch up to
its genuine condition call. They also cover live code/literal, payload and
cache mutations, unchanged NOR and the still-unknown adjacent `131E` field.
With `OT715_FIRMWARE` unset these tests skip. Integrated real-reset execution
subsequently passed `131D` and reached a separate missing analog field `116C`.
