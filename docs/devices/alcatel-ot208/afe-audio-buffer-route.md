# Native voice-DAC buffer selection

During the [pending-tone first Sleep2](keytone-start-with-native-tone.md), the
native AFE task writes1240h to MIXED0204/80500204 at08184166.
The clean complete pre-store archive is
`native-nosim-sos-buffer-pre-20261104-164000/pre-buffer-config.ppst`, SHA256
`25f4aeb8ea7173c438da1b0de9b0d69456bf25a0f2845bf2dd0655c2496d4982`,
CPU206931173/device470671457. The previous authored value is1120h.

The MT6223 primary manual, printed310–311, identifies this register as
AFE_AAC_CON. APRO_SC is R/W bit13, ADEPOP bit12, ABUFSELR bits10:8,
ABUFSELL bits7:5 and ACALI bits4:0. Bits15:14 and11 are reserved.
The new value preserves ADEPOP=1, changes both buffer selectors from1
(their respective audio DAC channels) to2 (voice DAC), and leaves ACALI0.
It sets no reserved bit. This is routing configuration, not a measurement,
operation status, IRQ, start acknowledgement or evidence of audible speech.

Raw0818415E–66 ORs240h into the preserved1000h value and performs the
H16 store. Supplied original C around416040–416085 independently shows
`AFE_AAC_CON & F81Fh`, followed by OR240h for its voice-DAC source.
The matching family `l1audio/afe2.c` around2035–2052 and2075–2092 names
the source selection and its two buffer fields. Runtime determines the
executed value and path.

The ordinary AFE latch accepts1240h alongside its existing1120h, retains
the actual authored value and uses no caller allowlist or request token.
Widths remain exactly H16, and unseen words remain diagnostic. Operation,
analog-power, reserved-bit and physical-completion policies are unchanged.
The focused tests include the actual unchanged store, no ordinary RAM/IRQ/
input-budget changes, complete save/restore, active-operation independence,
width rejection and rejection of unseen values. Later native controls and
the still-unused start reply2 remain separate evidence steps.

The15 focused checks and87 existing AFE checks pass without skips. Continuous
immutable execution stores1240h once and saves
`native-nosim-sos-buffer-to-vapdn-20261104-164100/native-buffer-route.ppst`,
SHA256 `570052341cf182303e846c39abb860c7fefc903e9d14350ba7a56ff9722c1309`.
The next clean archive is before8050010C=24h at0818425E,
CPU206931204/device470671488, SHA256
`68a2814deeaa341c30c03fdfcb3e977cc7c812929eb547e2ecd05dd973ff283e`.
Native code has already enqueued80500208=13h at producer23/consumer22;
its actual13h is retained and is not replaced with an older FF convention.
No new power output or sleep-return/start reply has yet been accepted.
