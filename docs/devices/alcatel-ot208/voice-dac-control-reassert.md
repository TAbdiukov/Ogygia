# Same-word voice-DAC control reassert

After the actual [native13/first-wait/Yes-UP sequence](voice-dac-native-wait.md),
the firmware recalculates its audio route. Its next unsupported command is
another H16 write24h to8050010C at0818425E. The clean normal pre-store archive
is `native-nosim-sos-yes-pre-repeat24-20261104-164600/pre-repeat24.ppst`,
SHA256 `c645aa53a328c69cc0af326b6f2243c8f666acd079698622e78e9c1089000320`,
CPU207097112/device470991466. There are no extra contacts or input credits.

MT6223 Rev2.10, printed308, defines MIXED010C BIAS/DAC and the other analog
enable fields as R/W controls. This is an authored command, not a power-status
acknowledgment. Supplied original C416087–416155 recalculates the route,
enqueues13h and writes24h for the voice-DAC buffer source. Matching-family
`l1audio/afe2.c:2093` corroborates the same assignment on every such update.
The actual native second store follows the identical instruction/helper.

Once the original24h and actual13h receipts both validate, a same-word24h
halfword reassert is an ordinary control write. It keeps both receipts and
their digests unchanged and requires the current retained route to remain24h.
It creates no new history field, counter, DSP input, IRQ, sample or readback
authority. A changed route, malformed width or missing ownership still fails.
Ordinary reasserts do not use a caller authorization whitelist.

A separate read-only replay records the real native message headers at send
entry in `native-nosim-sos-yes-messages-20261104-164700/proof.json`:
37→10 message093Bh, then10→37 messages090Dh/093Ch and later0A0Eh.
Those numeric module/message fields are observed values, not a simulated
network response. Its inspected native PNG still shows the Dutch112
confirmation; an outgoing or connected-call screen is not yet established.
Any following13h write must be observed and assessed separately.

The11 new installed/detached checks and34 original route checks pass together
without skips. The original second24h STRH executes and normal full-state
restore remains identical; all ordinary RAM, first-route/13 receipts, spent
start inputs and contact history remain unchanged. Native continuation saves
the accepted reassert atCPU207097113/device470991467, then reaches a new
playing-stop caller at080E90CE before the next13h output can execute.
`native-nosim-sos-repeat24-to-stop13-20261104-164900/pre-stop13.ppst` is the
coherent earlier90C4 boundary, SHA256
`f63e456f174ad5da4a6fb07d51d32a84e9504c1a6199b07c350e744f614b1381`.
That fresh call-origin stop is a separate unsupported audio request; this
control reassert supplies no notification or stop completion for it.
