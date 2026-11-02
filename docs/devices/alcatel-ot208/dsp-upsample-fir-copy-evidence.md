# Native upsampling FIR configuration copy

`DSPUpsampleFIRCopy` captures one exact MCU-authored configuration copy from
the external unlocked image. Its intrinsic default is disabled. It accepts
only16 ordered halfword stores to`681073B4..681073D2`, a32-byte window ending
at`681073D3`. It provides no general DSP memory map, readback, DSP algorithm,
sample, acknowledgement, completion, status or IRQ.

## Runtime and source evidence

**CONFIRMED runtime:** after three native LCD transfers (two after the logo) and before any host
key event, the MED task reaches H16 write`0088` to`681073B4` at`080D97C4`,
CPU184,939,918, native flash programs285,498. It is preempting MMI after a
native audio-message send, rather than evidence of a key click or an established
synchronous DSP wait. The precise sound purpose remains **UNKNOWN**.

The immutable external checkpoint is
`cold-unlocked-runtime-debug-20261103/post-logo-mmio-before-key-checkpoint`.
Diagnostic SHA256 is
`ea0f23a59e1d454a9776dab0ecb004465103cb8df84c7b76dfb4f1f992827fa6`.
Registers retain caller arguments2/64 in R5/R4, SP`27F94`, and LR`08188097`.
The saved MED return chain continues through`0816CC6D/0813D2F9/0813D36D`.

**CONFIRMED binary:** native helper`080D97B4` loads the literal destination
`681073B4` and source`0823707E`. Its loop copies16 H16 values, incrementing
source and destination by2 and decrementing R0 from15 through−1. The trap is
after the first source load/increment, hence R1=`08237080`. The final native
loop exit is`080D97CC`. Caller`0818808E..08188096` explicitly supplies2/64.

**DISPROVED:** the address is a corrupt runtime table index or code word
mistaken for an ordinary peripheral pointer. The same copy entry bytes occur
at original-image`184DCC`; the original literal at`184E00` also equals
`681073B4`. Supplied C`sub_184DCC`, lines416827–416846, explicitly corroborates
the16 halfword copy. Its source is original`082371E2`, whose32 bytes exactly
match unlocked`0823707E..0823709D`. C`sub_1883F0` around line420289 calls this
helper with2/64. The C is supporting evidence and is never compiled.

The supplied manufacturer memory map classifies`50000000..6FFFFFFF` as the
MCU–DSP interface. That establishes a domain, not permission to emulate every
address in it. The supplied family source gives a much narrower match:

- `l1audio/am.c`, lines1368–1405, defines`UPSAMPLE_FIR[16]` and
  `AM_Write_Upsampling_Coeff`; its MT6223/MT6223P branch selects
  `DSP_PM_ADDR(0,0x39DA)` and writes16 halfwords.
- `l1audio_def.h`, lines537–547, selects`IDMA2_PM0` for MT6223; the family
  `l1d_reg.h`, lines588/595, resolves the address as
  `68100000+(page<<16)+(word<<1)`, giving`681073B4`.
- The external source bytes exactly match those16 signed coefficients. Their
  SHA256 is`2c552fa7a176dc22c785084a13fdc865d2de948429de40cff3794b9b3c194548`.

Thus the bounded MCU copy is **CONFIRMED**. The matching MT6223 family source
strongly supports its upsampling-FIR/program-memory interpretation. It does not
establish the physical bank's full capacity, reset contents, read semantics or
whether the DSP executes this configuration successfully.

## Guarded implementation

The constructor accepts the external image plus ordinary`memory_read` and
`registers` callbacks, with`enabled=False` by default. Even a disabled component
requires the exact supported image identity. No source coefficient bytes are
embedded in emulator source or test fixtures; the image supplies them at runtime.

An enabled store requires the exact ordered address, width2, raw unsigned value
and native PC. The complete live source, copy code and caller code must match the
external image. Per-store operands must be the actual loop values: descending
counter, incremented source, current destination, loaded halfword, caller
arguments2/64, bounded captured MED frame, LR and PC. Saved MED caller returns
must also match. Unrelated saved register contents do not define these operands.

The component records actual bus writes and advances its host index only after
all checks pass. It reads only bounded ordinary memory for provenance. It does
not read or synthesize DSP state, patch guest instructions, force registers,
advance a callback or acknowledge a request. Wrong values/order/widths, altered
source/code/frame, another caller, a seventeenth store or another invocation
remain diagnostic. Reads always delegate to the ordinary unsupported behavior.

`mcu_copy_stores_complete` means all16 MCU bus stores were captured. It is
explicitly distinct from DSP completion. Component/trace snapshots retain only
the bounded16-write history and return detached metadata copies. Future audio
calls after`080D97CC` remain governed by their actual behavior and existing
diagnostic owners.

## Validation

42 component/native checks pass with0 skips. They cover disabled defaults,
exact ordered capture, unsigned halfword preservation, caller/loop registers,
MED frames, live source/code fingerprints, replay/skipping, other addresses,
strict readback, partial ordinary-memory captures and defensive snapshots.

The executable regression starts at the actual trapped first store with the
external firmware/RAM/registers. It runs all16 unchanged H16 stores and exits
the loop at`080D97CC`, R0=`FFFFFFFF`, with source and destination each advanced
32 bytes. Every bus payload comes from the actual external source. No DSP read
occurs, no callee is stubbed and ROM remains unchanged. The test stops before
the later audio/channel work and makes no claim for it.

External checks use`OT208_UNLOCKED_FIRMWARE` and`OT208_UPSAMPLE_FIR_CHECKPOINT`;
unset evidence skips, rather than passes. Firmware, C and captures remain
external. This change is passive MCU output capture and adds no virtual DSP/RF
input. Physical audio, Home acceptance and a host-key visible transition remain
separate milestones.

Machine integration constructs this owner only for explicit unlocked boot-peer
bring-up with startup configuration enabled. Its three additional regressions
bind the real memory/register callbacks, retain strict/non-startup behavior,
and execute the same16 writes through Board routing. RAM, SRAM, ROM, IRQs and
all2216 captured pending request records remain unchanged. Destination reads
still trap. The configured component/Machine union passes45 cases without
skips in4.18 seconds; compilation and explicit whitespace checks pass.
