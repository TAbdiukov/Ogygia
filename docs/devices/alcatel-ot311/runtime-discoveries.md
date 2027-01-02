# OT-311 runtime discoveries

## 2027-01-01 — native reset through missing high image

**Image.** Repair dump SHA-256
`3289063dcb3a5ff87413c07dec833d5e7164d1b3d145befb3c8f9213e0d49579`, also
loaded from the original 7z.

**CONFIRMED.** CPU reset at PC 0 in ARM supervisor state fetches the alias of
the file-offset-0 vector table and enters `0x03C01198`. That handler writes
43 MMIO halfwords, including `0x06002898/0x0600289C=0xFFFF`,
`0x06000000=0x10` and the `0x06008000` block.

**CONFIRMED.** Scatter helper `0x03C25834` copies:

| Size | Destination | Source |
| ---: | --- | --- |
| `0x458` | `0x00000000` | `0x03C00000` |
| `0x9F0` | `0x03060000` | `0x03C01550` |
| `0xE8` | `0x00002B00` | `0x03C00458` |
| `0xB44` | `0x00003200` | `0x03C00540` |

The first store to the reset-visible low alias traps write-protect; the
emulator remaps page 0 to independent RAM and retries. After remap the four
copies match the source bytes. SP is `0x00003D7C`.

**CONFIRMED.** Thumb code at `0x03C0140C` calls `0x03C1CD7A`, which reads
halfwords `0x06000818`, `0x0600080C` and `0x060080D4`. CPSR is `0xF3`.

**CONFIRMED.** Later native execution reaches `PC=0x03DFC248` with
`LR=0x03C1DC0F`. That address is outside the supplied dump.

**Disproved.** Treating the repair dump as a complete 2 MiB image, or padding
the high window with `FF`, lets the CPU fetch garbage. The supported policy
is a diagnostic stop.

**Disproved OT-715 analogy.** OT-715 vectors sit at file `+0x200000` and use
eight identical `LDR pc,[pc,#0x18]` opcodes. OT-311 vectors sit at file 0 and
the eighth opcode is `LDR pc,[pc,#-4]`.

**TENTATIVE.** TI925T/ARMv4T matches the observed ARM/Thumb boot and `BX`
interworking. Historical silicon remains UNKNOWN.

**UNKNOWN.** LCD drive, keypad, timers, NOR commands, and whether a complete
2 MiB dump exists for this KJ155000 build.
