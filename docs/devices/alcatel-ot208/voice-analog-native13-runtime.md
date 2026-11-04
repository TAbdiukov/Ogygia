# Native13 read: installed execution and next frontier

The [known13 nonzero proof](voice-analog-native13-nonzero.md) executes in the
installed emulator from the genuine pre-read archive24ceef29. At the final
080D978A instruction gate, R1 is the known ordinary-RAM AM state2 and CPSR is
20000033. The gate is before its conditional branch executes: CPU and device
clocks advance by8, from207174721/471309267 to207174729/471309275.

The actual gate archive is
`native-nosim-sos-analog13-nonzero58-v3-20261104-170000/actual_native13_nonzero_gate.ppst`,
SHA256 `299eb60ac2db9802abb6c89805ad874f24d6ed76a457c454bfd4f40bffc4dd4e`.
Normal restore compares all21532 graph nodes exactly. Ordinary RAM/SRAM,
original stop/opaque-clear/voice/analog histories, IRQ state and matrix history
are unchanged by the confined read. Known mask1Fh/unknown maskFFE0h remain;
the owner publishes no new command, physical result or IRQ.

Two earlier integration attempts reached the older analog-shutdown reader
before this owner and trapped without issuing its receipt. Those failed
captures are retained. The final dispatch places the filtered80500208 owner
before all older analog readers, and skips it for other ports. On that final
Machine source6465ce10, all5 installed checks pass with zero skips in26.60s:
actual read/gate and full restore, unrelated known configuration read, and
three creator-side proof-corruption rejections. The separate37 leaf checks
retain their isolated-execution scope.

Continued native execution reaches another080D8EE8 read, rather than the
anticipated081842AC low2 helper. A read-only observer captures its real
pre-read archive at CPU207334520/device471469066:
`native-nosim-sos-analog13-second-read58-20261104-170100/pre-second-native13-read.ppst`,
SHA256 `23e737b85237a3625273ea1a46d151024696044c87b21c6bef62f5074c0ec271`.
Its normal restore compares21531 nodes exactly. AM2/27:27, flags, player2,
ring4:4 and the copied0x48-byte frame remain the same. Another ordinary13h
reassert advances the consumed register queue from24/24 to25/25. Several
known retained CPU registers differ. The first one-shot owner correctly does
not supply another read.

Both successful source manifests are unchanged. No contacts, new policies,
guest patches, fabricated missing shutdown12 or low2 publications were added.
Frame58 still shows the112 confirmation. Repeat-read support, connected SOS
call and speech remain separate unverified steps.
