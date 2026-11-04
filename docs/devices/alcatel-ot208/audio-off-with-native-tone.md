# MIDI-off clear while a native tone remains active

The no-SIM SOS prompt has an independently queued ToneOn callback. After the
actual [ToneOn state write](pending-tone-native-return.md), the firmware's
MIDI-off callback clears AM bit10h from12h and leaves state2. It therefore
skips the839 output and AFE clock-off call. These are executed native branches;
the emulator does not create a stop notification or substitute AM0.

`native-nosim-sos-limiter-to-off-v2-20261104-163100/pre-audio-control2.ppst`
is the genuine pre-read archive, SHA256
`ed80b8c5afaa4807f35442f0ca7c9888865b17ca16614c9581550fc41ba71e63`.
At080D9856, CPU206910673/device470349091, AM is2/0/25/25,
flags45B77/78 are0/1, R1=400h, R2=25 and LR=080D983B. The native
callback frame retains45BAC/080D977F and the original copied caller return.
The prior branch's R1=45B74/R2=80320000/LR=080D9853 and AM0 remain unchanged.

The generic same-word clear now admits this additional executed path only
with the retained ToneOn admission, all four actual dequeue/state receipts,
their request/programming hashes, native code, the distinct MIDI-off enqueue
and dequeue and the original seven WT notifications/42 reads. No caller access
policy is introduced. The proof qualifies confinement of unknown data; it
does not provide a physical or DSP status value.

The nine unchanged instructions read5800037E, clear its low two bits, echo the
result to the same port and overwrite the affected register and flags before
the next branch. The publisher retains representative0/known mask3 with all
upper14 bits unknown. Every one of16384 possible upper-bit patterns converges
to R1=2 and CPSR20000033. A future essential whole-word read remains diagnostic.
Both real Board and global-store observations are required; no ordinary RAM,
IRQ, key input or previous budget changes.

The focused29 checks pass without skips: actual native instruction execution,
both observer orders, a normal installed complete-state roundtrip, all upper-bit
patterns and malformed proof/operand/code/frame/authority cases. The prior
AM0 path also passes its16 existing checks without skips. Continuous immutable-source execution captures
the completed clear at080D978A, CPU206910682/device470349100:
`native-nosim-sos-off-tone-to-next-20261104-163200/audio-clear-gate.ppst`,
SHA256 `68a021f062c278148c1dd9c793fc3fb6c84d072d482f2c8fd7438ef0ee2882f8`.

The next complete archive stops before the native end-handler's actual state2
store at0813D328, CPU206913326/device470351744, SHA256
`02fd5de8f966aa176ee461f82087f919c90220da8ee0b55c84b73e593ca240af`.
Its current AM state remains2 and no839 has occurred. Source hashes are
unchanged, callbacks remain20 and frame56 remains the SOS confirmation.
Completion-observer support for this later branch is a separate step; an
outgoing/connected call, speech, speakerphone and headset acceptance remain open.
