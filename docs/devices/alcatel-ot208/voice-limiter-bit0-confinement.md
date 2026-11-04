# Unknown voice-limiter word: native OR1 confinement

The [no-SIM SOS tone path](no-sim-sos-call.md) reaches a real MCU VAFEON1
request, then reads unknown SHERIF word580003B6. It does not establish a zero
initial word, a DSP limiter result, voice samples or an8kHz interrupt.

## Actual boundary and source

`native-nosim-sos-voice-to-limiter-20261104-162000/voice-request.ppst`, SHA256
`37261a717273d57bb96222d71d0c61715ee4d50d128952dd25e6e7d5872b32e9`,
retains the native80400000=1 store at080D91A2. Its clocks are
CPU206907333/device470189150, before080D91A4. A subsequent host-only diagnostic
mistake treated the `known_words` property as a function; that failed attempt
is preserved and supplied no further guest input.

A fresh normal restore captured
`native-nosim-sos-limiter-pre-20261104-162200/pre-limiter.ppst`, SHA256
`cb65bd30afbfb5d73313f3cadf605f525b68f921360ea74007d8a51b2bb0d425`,
before080D91A6 at CPU206907334/device470189151. Authoritative metadata has
no value and known mask0. Continuing unchanged rejects the essential read.
The request, twelfth WT7/42 budget, pending native tone and released matrix
are retained. There is no new contact, policy selection or history repair.

Raw080D918C performs VAFEON OR1, then atD91A6 loads H16[580003B6] intoR1.
AtD91A8 it ORsR1 into knownR0=1 and atD91AA echoesR0 to that same port.
The supplied family `afe2.c:762–775`, `AFE_TurnOn8K`, names the second
operation `DP_8K_LIMITER_CTRL |= 1`; `l1audio_def.h:1712–1713` selects
DPRAM2 index1DB for MT6223. The actual unlocked literal establishes address3B6.
This is not the analog voice-power register8050010C.

## Unknown lanes stay unknown

The opaque owner uses zero solely as a register representative to execute the
proved same-port transformation. It records no initial zero knowledge. After
both the actual Board store and global native store observation, the partial
publisher retains representative1 with known bit0 and unknown upper15 bits.
Publication waits for both observations in either order; malformed writes or
changed sources cannot publish a bit. It does not implement the DSP limiter.

The exact native return path isD91A8→D91AA→D91AC→08184E40→E42→E44→E52→E54.
AtE40 ordinary AM state10h clobbersR0. AtE54 MOVS2 clobbersR1. The guard closes
beforeE56, with both registers and flags independent of the unknown word.
The caller frame and all ordinary RAM remain unchanged throughout confinement.
An all65536-halfword executable proof reaches that same path, final registers
and CPSR20000033; its sole native store is `(input | 1)` to580003B6. The odd
outputs have32768 possibilities; the model does not promote them to known1.

The source receipt joins the real pending VAFEON record, original WT request,
pending-tone admission and actual tone dequeue. Completed history retains
those source identities and its saved frame instead of inspecting freed MED
storage. A whole word already authored by the MCU delegates to the existing
ordinary SHERIF service for every caller. Unknown/partial future reads remain
diagnostic. This is data-flow confinement, not an HLE caller allowlist.

The focused tests cover all65536 raw values, both observation orders, changed
sources/flags/code/frame, invalid widths/ports/results, full-known delegation
and missing-history rejection. Installed Machine/save-state validation and
the actual subsequent native call frontier are separate integration evidence;
no outgoing call, tone completion, speech, speakerphone or headset result is
claimed by this leaf.
