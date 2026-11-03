# Native UART receive lookahead

This is an executable development experiment. Production host endpoints still
reject interrupt-driven receive; this work does not establish an AT service,
general UART interrupt delivery, hardware timing or resumable new UART policy.

## Evidence

**CONFIRMED:** the original native Home archive accepts an explicitly supplied
six-byte wire buffer `41 54 0D 0A 0D 0A` into the existing UART0 receive queue.
An explicitly requested logical source7 uses the firmware-installed mapping to
hardware line6. No line number is seeded into guest memory. The unchanged
firmware reaches H16 IIR `80130008` at `08101F5A` and stops diagnostically.

The separately captured pre-read state is external under
`research/uart-native-receive-20261104/pre-iir.ppst`, SHA256
`c16f08e25b67be0eda37637169593ace85a36979b34c2ded24f39975f92dcc23`.
It is at CPU200737721/device435950843. The capture runs an immutable `626339b`
source copy; its manifest records no source changes or guest patches. Its
source archive already contains the deliberately supplied wire bytes and IRQ;
this is not another physical-input acceptance or a fresh firmware reset.

UART1 has a separate genuine boundary in the same research directory's
`uart1/pre-iir.ppst`, SHA256
`bbd8a5b9de34d90f3acb48b7f366c4eaa8a8b907f627ed71355d826f94e5989d`.
It starts from native Home, accepts its own six explicitly supplied bytes and
native logical9 pulse, then stops at08101FCA, CPU200737742/device435950864.
Its immutable-source manifest also reports no changes or guest patches.

The [primary MT6223C manual](https://d148k72crfmm2d.cloudfront.net/wp-content/uploads/2019/08/MT6223C.pdf),
printed pages119–121, documents RX data cause4, its priority ahead of TX-empty,
and FCR trigger selection1 as six bytes. Actual native setup has FCR47, IER0F,
LCR3 and six queued bytes. This is stronger than importing another chip's
generic UART trigger thresholds. Physical byte arrival/baud and RX timeout
timing remain **UNKNOWN**.

**DISPROVED:** the reference C's absent cause4 branch establishes the unlocked
ISR's behavior. C `sub_1019BC`, lines278777–278807, shows causes0/2/6/12 but
omits cause4. Unlocked raw `08101F74..08101F84` explicitly compares4, checks its
native flag, and calls `081AC418`. Runtime follows this branch. Reference C is
supporting evidence and is neither compiled nor substituted for instructions.

**DISPROVED:** the interrupt-controller claim must remain active at this IIR
read. The actual dispatcher first reads cause at80020040, masks the mapped
line through80020024 and acknowledges it through80020044. The IIR prestate
therefore has `active=None`. A preliminary regression guard rejected this
valid native state; the corrected guard requires the actual request plus this
exact dispatch suffix and the firmware-installed mapping. It does not infer a
new interrupt from an idle controller.

## Bounded executable component

`OpaqueUARTRXCause` is intrinsically disabled and not installed by normal
Machine construction. Its development route supplies one representative4 only
after the exact native code, six known bytes, configuration, clean virtual
line, mapped request/dispatch and native register/stack guards agree. Only
low5 IIR bits are classified; upper11 remain unknown. It supplies no bytes,
IRQ, timeout, line error, modem output or repeated cause.

The original LSLS/BMI/LSLS/LSRS path converges at08101F64. All2048 upper-bit
patterns give the same final R0=4/R1=0 and flags; the intermediate carry can
depend on an unknown bit and is discarded by the final shift. No guest write
is allowed while the unknown value is live, and untouched registers and the
queue are sealed throughout the representative execution.

UART1's distinct native path also loads contextF760 and computesF7C0 before
converging at08101FDA. Its exact code and context literal are checked against
the external image. All2048 upper patterns converge independently, including
the different register and flags clobber; the UART0 path is not reused by
assuming a constant address offset.

Each explicit test-only Machine route then executes200,000 more original
instructions. Six real H16 RBR reads at081AC480 consume each channel's exact
supplied bytes; unchanged native code copies them to ordinary buffers,
including411C8 for UART0.
TX remains empty and native key count is unchanged. There is no generated
`OK`, AT interpretation, guest-memory patch or callback shortcut.

The focused component/native regression file passes46 checks with zero skips
using `OT208_UNLOCKED_FIRMWARE`, `OT208_UART_RX_STATE` and `OT208_UART1_RX_STATE`.
The initial UART0-only23-check result remains a narrower earlier result.
These are development
fixtures, including explicit test-only routing, rather than production endpoint
or complete save-state acceptance. Repeated bursts, short-buffer timeout,
error priorities and a fully serialized receive owner require separate work.
