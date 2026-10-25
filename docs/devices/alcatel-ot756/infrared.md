# OT-756 Infrared control

**CONFIRMED, scoped native control scenario with the test SIM:** activation,
a deliberately shortened inactivity timeout, native disable and physical
re-enable are observed. Re-enable keeps the original timer duration and remains
enabled for 500 further ordinary opportunities. Production timeout defaults
are unchanged.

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

Natural full-duration expiry remains unmeasured. Earlier diagnostic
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

## Shortened timeout and ordinary re-enable

Native232 changes only live R0 from 255 to 1 at the guarded original timer call
`D9673A`. Complete CPU banks/CP15, flags, PC, the captured 24-byte caller frame
and work remain unchanged apart from that one scalar. The original firmware
converts 1 to 217, books timer `0823`, receives its matching
class6000/subtype0/code66 packet, then returns 0 from the native close routine.
The disabled checkpoint has driver state 0, service flags `00000000` and
SIREN clear. General UART armed state is recorded separately.

Native234/236 use physical C press/release to dismiss the actual notifications
558 and 556, then require the actual Tools menu's Infrared19 selection before
physical Select. The original warm driver opens again. Its initializer waits
for the native filesystem/NOR worker; the no-input continuation lets that work
finish without supplying a result or editing memory. The untouched request 255
then books timer `0B02` with interval 55,251 and the matching native global ID.
Driver state 1, SIREN and UART armed remain valid for 500 additional ordinary
opportunities before the final saved boundary. The final continuation stops 0
after 18,053 opportunities, with no finalization errors.

These legs use canonical CPU1000/device32 settings throughout. Native232 ends
raw2 after its successful disable because its original host route guard does
not admit the observed notification input state. Native234 and the first236
leg also retain their bounded raw2 results. The guarded physical follow-ups
and final acceptance are separate evidence; earlier results are preserved.
No duration edit occurs during re-enable. Natural255-duration expiry, optical
communication, IrLAP and timer-packet deallocation remain unclaimed.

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
claim. These native cases do not establish a full regression result.

The external228 interruption/progress proof is
`hle-investigation/native228-semantic-audit/host-interrupted-positive-timer-progress.json`,
SHA256 `fc051741f064116d7dc96bca1202156164a53ac382bdd64f2bed94fd1245f8e7`.

The closed native232 shortened-timeout proof is
`hle-investigation/native232-semantic-audit/closed-shortened-timeout-disabled-proof.json`,
SHA256 `a8cb739ba4b822cbdeb75bc7a19d68c89e9cff4561d5e06a74aae1adbc3a6d92`.
The native234/236 physical-prefix proofs are
`hle-investigation/native234-semantic-audit/closed-physical-prefix-proof.json`
and `hle-investigation/native236-semantic-audit/closed-physical-prefix-proof.json`,
SHA256 `19c51ce72615d4e917e6e051a1781eb66dcdcfe75955a01674e20c083940af28`
and `f6af523c1448dfc254d3a0b3f2cf82e547a72dfb66ee3d8d5670fde0352c0022`.

The final ordinary re-enable/stability proof is
`hle-investigation/native236-tail-semantic-audit/closed-native-reenable-stability-proof.json`,
SHA256 `4dc57566616601d1b5f686e5361f0be2a37446d665c5d079399ecab94143411b`.
It verifies all 12 final-leg ZIPs and their actual blobs, complete CPU metadata
and saved work, with immutable runtime fingerprint
`aa12960690917d04b2835ac53a449c96d7da66cb2b64b533d93ec51b64769b48`.

The independent final archive/CPU, call/return, live timer/driver and 500-epoch
join is `hle-investigation/native236-tail-independent-audit/closed-original-duration-reenable-proof.json`,
SHA256 `f0a25f6c6f044469258b2634f5ef89242d1d9ec2fc4a41f8d142a87ba1c7101a`.
It verifies all final 43 blobs and matches each earlier archive to the sealed
full audit. Its unchanged tail GRAM is not claimed as newly rendered pixels.
