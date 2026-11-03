# Cold first-tone player and MED request provenance

On2026-11-04 the persisted cold boot completed its first software audio stop
and the [stopped-audio receive epoch](receive-native-stopped-audio.md). A fresh
native FIR copy then exposed two software allocation differences: the player
handle is12700 instead of12748, and the current MED primitive is12820 instead
of127D8. The latter old address contains unrelated data. Neither address is a
DSP result or an audio status word.

## Actual source and native prefix

`persistent-cold-wt-stopped-pre-second-fir-20261104-103400/pre-second-fir.ppst`
is a genuine pre-store archive, SHA256
`49a83aababb26cbc94be723525d1325b7dfa988cc489f170703d659925852bba`.
At PC080D97C4, CPU85656486/device147164525, the original first FIR16 and first
WT seven notifications/42 reads remain intact. The actual first stop recorded
byte12701; its native clear and new-open stores address that same byte. The
fresh player is3/0 and the distinct Wood resource is082929AC/84. The analog
state is the observed partial1C scheduling path, with queue2/1 and its zero
still pending. No pendingFF scheduling phase is substituted.

Unlocked raw081B671C preserves the incoming ILM in R6, then loads its local
parameter pointer from[ILM+8] into R4 at081B672C. Its field loads at67AE..67B4
supply the asset, length and format to081B6280. That helper's saved registers
and the nested081B6304 frame preserve this R4 at27F94+A4. The actual frame
also retains ILM28078 at+AC, return081B62D3 at+9C and081B67BB at+B4.
The ILM words are00412425/0001157A/00012820/0, independently joining its
local parameter pointer to the saved native caller. The primitive's full36
bytes are sealed, including refcount1, length24h, Wood asset and format11.
The supplied original C corroborates this field flow at sub_1B725C,
lines470480–528, and its format11 parser route at470155–185; its function
addresses differ from the unlocked raw image.

The first new FIR admission seals these facts in an immutable descriptor.
Its handle comes from the actual first-stop receipt, not today's registry.
Its MED pointer comes only from that exact first-store stack/ILM join, not an
address range or an inferred allocation offset. The FIR16 and MED four-access
900→100→900 sequence execute unchanged; later programming owners reuse this
same sealed descriptor. Original legacy snapshots retain their previous shape.

The installed native prefix ends at080D8FF2, CPU85656593/device147164632.
Its normal archive is
`persistent-cold-first-tone-med-prefix-20261104-110000/after-med.ppst`, SHA256
`1353dea9d2cc80399ba87ff18fd972b17edfcc1050f3b9447a13950f3b86c32c`.
Full-state restore retains the descriptor, backing aliases, old histories and
budgets. There are3381 receive words and1132 pending MCU commands: firmware
queued four additional commands after the earlier1127 callback return.

## State contract and current limit

State policyV48 declares the nullable FIR receipt. Only an exactly identified
older archive with an unissued copy or the proved legacy12748 copy can lack
it; a partial or completed cold copy without its seal is rejected. Current
archives require the field. Missing or changed pointer/source/caller evidence
and retrospective older-schema receipt imports reject through the normal
loader. The trusted graph-node capacity remains a separate host codec limit.

The combined programming/state/legacy suite passed312 cases without skips in
312.61s. Subsequent focused factory roundtrip and parent/type/history-drop
checks passed without skips. The queued-tone leaf passed51 component cases;
its installed native three-read and nine-read cases each passed with complete
graph restore. The frozen manifest records these groups separately.

An intermediate checkpoint stops coherently before logical1128's receive read:
`persistent-cold-first-tone-med-prefix-20261104-110000/pre-pending-receive.ppst`,
SHA256`7e7c3c37c4d1e2fed81664d3a4027fb680e1156d0c7e2a53605055f1e1a3ebb7`,
CPU85658514/device147308660 at0818365E. Flags2/2 and AM0/0/3/2 identify
the newly queued START packet. The separate
[pending-tone receive proof](receive-pending-first-tone.md) executes its three
deferred and nine following main reads without changing earlier budgets or
supplying a tone reply.

The subsequent unchanged native operation OR1 echo and900 configuration tail
complete, retaining known bit0 and unknown upper15. The native838 output is
captured separately. Normal pre-operation/pre-VBI/pre-idle archives are in
`persistent-cold-first-tone-op-vbi-20261104-120500`; its source comparison is
unchanged. The final `pre-idle.ppst` has SHA256
`0414c2437465065009ff52d6e3e9e2c2186ea33502011d87a81e3fe97ab94286`,
CPU85665353/device147315499 at081880E6, SP27FA4. AM is10/0/3/3,
the analog queue remains2/1/partial1C, and all four programming actors retain
the same cold descriptor. There are3393 receive words and1136 pending native
commands. The original first-tone idle/start inputs are still unused.
Cold Star and host keyboard acceptance remain open; no engine completion or
physical audio result is claimed.

All captures use normal archives and immutable external source copies with
no source changes, new contacts, guest patches or reconstructed history.
