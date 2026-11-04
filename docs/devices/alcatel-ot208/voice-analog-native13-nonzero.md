# Native13 nonzero analog-control confinement

After the [same-word13 reassert](voice-dac-analog-reassert.md), unchanged
firmware reaches a halfword read of80500208 at080D8EE8. The clean archive is
`native-nosim-sos-repeat13-pre-analog-20261104-165700/pre-voice-analog-read.ppst`,
SHA256 `24ceef296295fac16e1a7a6ff221d0950fb453ac30dff606cf6149556a1a1d65`,
CPU207174721/device471309267. Its capture records no new contacts, policy,
guest patches or reconstructed history, and no source changes.

The actual MCU command is13h. Only the documented R/W low5 bits are known;
upper11 remain unknown (`known1Fh`, `unknownFFE0h`). Every possible upper-bit
pattern is nonzero, so the native compare takes the same nonzero return.
R1 is then overwritten by an ordinary-RAM load of the actual AM state2 at
080D9784, before the caller's compare/branch at080D9788/080D978A. The final
CPSR is20000033. The eight post-read instruction gates retain all other known
registers, copied-code identity and the captured native frame. Any intervening
store or divergent instruction is rejected.

`OpaqueVoiceAnalogNonzeroRead` confines a representative13h to this proven
path. It binds the actual call-origin stop's seven notifications/42 reads,
native state2, own completed opaque clear and original voice24h/13h receipts.
The live AM2/27:27 and consumed register queue24/24 are derived from that
stop's retained queue baseline; neither an AM0 state nor a missing839 output
is invented. Known kernel-retained R2/R3/LR are captured rather than assumed
zero. Completed validation uses the owned history and does not reread an
expired frame or require the global command to remain13h after a later native
output.

The37 focused checks pass with zero skips. They include isolated execution of
the actual nine native instructions, all2048 upper-bit patterns, all16 initial
NZCV combinations, retained-register variations, source/frame/queue/code
negatives, store rejection and completed-history lifetime checks. This private
CPU enumeration is a confinement proof, not an observed device read. Whole
Machine execution and archive acceptance are a separate integration check.

This owner supplies no physical full-word readback, power result, IRQ, write or
low2 publication. The genuine unissued shutdown12 and old1C ledger remain
unchanged. A later native read or13h-to10h clear needs its own observed path and
exact authority receipt. Frame58 remains the112 confirmation; connected SOS
call and speech acceptance remain open.
