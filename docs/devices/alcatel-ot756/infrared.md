# OT-756 Infrared control

**CONFIRMED — native saved-reset continuation214:** with the test SIM present,
physical navigation reaches Tools → Infrared. The original Select press and
release are admitted through the native keypad route. Original `B49096` opens
the driver and returns1 at `B490F8`; the native state query returns1. The driver state is1,
service flags are `01010000`, and UART control/prescale are `7B`/6 with the
port armed. No host call supplies an application result or changes its flags.

This allows native Infrared activation. Infrared transmission, reception and
communication with another device remain unsupported.

## Native timeout

The original activation path books timer `0823` through `D9673A` → `E38BD8`,
with arguments `[255,4,0,0,66]`. Its actual converted interval is55,251 native
kernel ticks. The final bounded delta-list walk independently sums to55,251;
the target slot's local delta17,201 is not the complete interval. Its packet
is class6000/subtype0/code66, senderFFFE/recipient0062. These are native
software timer quantities, not a recovered duration in seconds.

Expiry, native driver close and re-enable are **NOT_YET_OBSERVED**. Diagnostic
continuations215/218 exposed separate passive Source0 ownership restrictions
during a genuine nested Source1 interrupt. The [descendant-owner corrections](source0-mailbox-availability.md)
retain exact actual bus-service guards. Continuation221 passes those checks
but stops at original HIGH store `176C0`: accelerated clock steps have reached
frame3956 while native code programs absolute target3950 with loaded0. The
deadline owner rejects the wrapped distance2,715,642 before committing the
pair. This failed diagnostic is retained; no timer expiry or close is claimed.
Probe227 confirms the mismatch with more requested CPU work: native cache3949,
target3950, loaded0/decrement1, but commit frame3955. It preserves the original
Trap. Probe228 instead uses normal32-tick steps while IRQ work is active and
1,024 only at a conservative quiet boundary. Its first1,000 opportunities
execute normally and reduce the original timer's stored cumulative delta
55,251→55,027. It is then host-interrupted for cost, with three healthy closed
checkpoints retained; there is no final saved boundary or completed timeout.

The next check uses the operator-authorized timer shortcut: shorten the first
native inactivity request, then execute the original conversion, timer queue,
expiry, message and driver close. Re-enable must keep the normal request.
This investigation does not change production timeout defaults.

## Evidence

Supported external firmware SHA256:
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
The ignored model-owned activation run is `native-infrared-activation-214`,
STOPPED0 after1,550 opportunities with no finalization errors. All five archives
and their actual blobs verify. The closed proof is
`hle-investigation/native214-semantic-audit/closed-native-activation-timer-proof.json`,
SHA256 `2b1db02315f58312ec0881693ae599fd933286593903e129bffdde62ef9ef404`.
Its executable/test fingerprint is
`efe0b75c139b5ffe56729f348058a10ee386b9d6dcf54444d4ed7468da79afee`;
native backend SHA256 is
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.

The closed221 failure proof is
`hle-investigation/native221-semantic-audit/closed-active18-grid-blocker-proof.json`,
SHA256 `a0fcab489b8ddd0ccd1a45e1f55c21688c274f7ca708cf220c0214bf16b9a0f9`.
Its diagnostic uses the public [virtual time allowance](virtual-time.md),
1,024 device ticks per ordinary epoch instead of the normal32. This is a
virtual speedup policy, with no physical clock calibration or equivalence
claim. Full regression remains deferred.

The external228 interruption/progress proof is
`hle-investigation/native228-semantic-audit/host-interrupted-positive-timer-progress.json`,
SHA256 `fc051741f064116d7dc96bca1202156164a53ac382bdd64f2bed94fd1245f8e7`.
