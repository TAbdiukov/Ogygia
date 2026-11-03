# Second MED configuration cycle

## Actual helper and retained request

The [second native FIR copy](second-upsampling-fir-copy-evidence.md) completed
all16 stores, keeping the original16 unchanged. The next complete checkpoint
is `runs/cold-unlocked-wt-stop-observer-20261103/second-native-fir-to-afe-config-checkpoint`,
diagnostic SHA256
`e45e7d7f0bd0ea82cc3efd42effeb7a5bea6926ba3080c7f0553aff4677824399`.
At CPU195378139 the essential access is H16 read `80400024` at `080D8FDE`,
with `SP=27F94`, `LR=080D97D3`. Matching RAM/SRAM, authored configuration,
bounded WT history and actual second-FIR/low2-owner sidecars are present.

**CONFIRMED runtime:** the shared configuration word is900; original AFE
operation request1 remains pending. Its first start/read900/reassert900
records and counters are unchanged. The second MED request still carries
the distinct Wood_mid asset `082929AC`, length84, format11 and current native
playing handle12748. The first seven WT notifications remain spent, with the
later native open recorded at `080E8F50`; none is replayed or completed again.

Analog knowledge remains representative1C / known001F / unknownFFE0.
The separate register queue is still producer2/consumer1 with
`(80500208,0)` pending. Neither this helper nor its owner dequeues that request.
AM state/queue remain `(0,0,2,2)`.

## R/W configuration evidence

**CONFIRMED primary:** supplied MT6223 Rev2.10 printed page249 labels
`AFE_AMCU_CON1`, `80400024`, as R/W configuration. BYPASS[11:10] and
ADITHON[8] are unstruck R/W fields. These select interpolation bypass and
dither configuration. The separate `80400020.AAFEON` control requests the
audio engine and periodic DSP sample interrupts. Configuration24 is not an
engine-ready, sample-result, self-clearing acknowledgement or completion port.

The existing AFE model already retained the authored configuration900, with
its explicit passive reserved-lane convention. The first pending-start owner
also recorded its verified900 read/reassert. This extension preserves that
established configuration authority; it introduces no physical reserved-bit
readback or engine-status claim, and does not mark operation1 known-off.

**CONFIRMED raw:** the leaf helper performs four accesses:

1. `080D8FDE`: read900 from configuration24.
2. `080D8FE0..8FE6`: clear mask0C00 and write100.
3. `080D8FE8`: read the authored100 configuration.
4. `080D8FEA..8FF0`: OR0800 and write900.

`080D8FF2` returns to `080D97D2`. The original C `sub_184738`,
lines416258–416262, corroborates `&F3FF` followed by `|0800`; the raw binary
establishes the exact two reads, two widths and write PCs. Neither reference
nor matching family C is compiled into the emulator.

## Narrow owner and retirement

`AFEMEDConfigurationCycle` is intrinsically disabled. It captures this one
second-MED read900/write100/read100/write900 cycle and shares the actual AFE
backing. It routes before the original pending-start owner. Earlier startup
phases delegate without inspecting guest RAM, and the old owner retains its
original request history and strict operation/readback retirement.

Every admitted access requires the actual completed second16 output prefix,
source digest and preserved predecessor-history digest; original AFE
start/config records; partial analog/FF history; all seven spent WT records;
the exact fresh native-open record; and the current distinct MED request,
asset, native handle, return chain and pending-zero queue. Live helper,
copy-return, caller and new-open bytes must match the external unlocked image.

Exact CPU operands include the completed FIR endpoints at the first read,
the native configuration base, setup arguments `(2,0040)`, intermediate
mask0C00, final mask0800, actual SP and return. Unrelated task registers do
not define those operands. Parent snapshots are frozen at first admission
and compared before each subsequent access.

Only the two accepted native writes change the shared configuration:900→100,
then100→900. Reads return that established R/W configuration. Original AFE
start/read/reassert records remain unchanged; operation backing stays1 and
its physical state remains UNKNOWN. No opaque CPU sequence or new timing
policy is used.

Missing, reordered, replayed, changed-width/value/caller or stale-parent
accesses stop before mutating the token or backing. After four accesses,
future configuration accesses delegate to the original pending-start
retirement trap. Disabling this owner also preserves that trap. It never
owns operation20, another AFE start or an analog-zero request.

**UNKNOWN and unsupported:** physical AFE/DSP execution, power stabilization,
samples, IRQs, later configuration or operation control, another DSP reply,
the pending analog-zero dequeue and key/UI acceptance. The previous virtual
ending control0 and first reply2 remain spent inputs rather than retained
readback or new-start credit.

## Validation

The new component/native file passes65 checks. Its union with the second FIR,
original pending-AFE and passive-AFE suites passes302 checks with zero skips
in15.13 seconds. Compilation and whitespace checks pass.

The native regression restores the complete actual checkpoint and executes
the original leaf helper through its return at `080D97D2`. It observes
exactly two H16 reads and two H16 writes at the four PCs above, with no other
device access, ordinary-memory write, guest patch or callback substitution.
RAM/SRAM and every predecessor snapshot stay unchanged. Final backing is900,
with pending operation1 and pending analog queue2/1 preserved.

Tests also cover intrinsic/early defaults, exact types/widths/PC/frame,
altered native operands/code/request, source and parent provenance,
intermediate shared100, reorder/replay and strict future retirement.
External evidence uses `OT208_UNLOCKED_FIRMWARE` and
`OT208_SECOND_MED_AFE_CHECKPOINT`; absent evidence skips rather than passes.
Preparation uses no desktop action, live input, staging or commit.
