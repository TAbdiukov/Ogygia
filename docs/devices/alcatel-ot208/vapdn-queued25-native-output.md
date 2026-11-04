# Native queued VAPDN25 output

The [closed producer](vapdn-route-native-producer.md) reasserts24h and
actually queues25h for8050010C. A later native copied queue writer reaches
`080D8EAA` with R0=`25h`, R1=`8050010C` and its actual consumed ring27/27.
The clean pre-store archive is
`native-nosim-cancel-pre-queued25-20261104-173200/pre-queued-vapdn25.ppst`,
SHA256 `755eb1906796199ac039daedf6354680ef8f88284d72982f3154adc13ea6dd4f`,
at CPU215908229/device610989053. The earlier diagnostic run missed that
read-only boundary because its external hook checked R4 instead of R1;
the failed harness and diagnostic remain preserved.

The owner retains this separate canonical H16 CPU event in an optional
`queued_output` within its existing source record. All previous producer
fields, first24/13/zero receipts, six store records and frame bytes remain
exact. There is no new persistent actor field, virtual input or Analog
publication. The Board changes its ordinary command latch to25h only after
the decoder accepts the actual CPU store.

The decoder joins the complete producer digest, its specifically written
ring slot, actual consumed cursor, copied18-word frame, current registered
task descriptor, native writer code and timestamps. It preserves the full
local DWORD while observing the real H16 bus width. The consumed cursor is
an observed final state; it does not fabricate timestamps or unseen queue
operations. Missing producer history, wrong slot/width/value/frame/source,
duplicate output and damaged retained receipts remain diagnostic.

The documented low6 command controls remain separate from physical upper10
unknown lanes. The new output supplies no physical readback, power transition,
engine completion, ADC value, sound, IRQ or network result. Historical
validation uses the owned records and immutable code, without rereading an
expired native frame. Older Bias validation can borrow25h only from this
typed successor on the same shared control dictionary; it creates no Bias
receipt or retrospective event.

The27 new component/original-instruction cases and31 producer cases pass
without skips. Eight installed cases also pass on the final integration,
including full-state restore, missing/damaged source rejection and a direct
wrong-phone/wrong-type Bias-owner check. The state adapter independently
joins current25h to the actual receipt, even when Bias is not the validator
that encounters the shared control first.

The real store is one admission, reaching CPU215908230/device610989054 at
`080D8EAC`. It changes no ordinary RAM, prior receipts or released input
history. `native-nosim-cancel-queued25-home63-20261104-174000/`
`actual-queued-vapdn25.ppst`, SHA256
`812447cc113211982e840d21141893374bcb98e54b3f59021e5dcd603a85be43`,
restores all24801 nodes exactly. Its immutable source has no changes.

Twelve more admissions reach the next clean boundary,80500208 H16 read at
`080D8EE8`, CPU215908242/device610989066. The complete pre-read archive is
`native-nosim-cancel-pre-low2-20261104-174100/pre-native-analog-low2.ppst`,
SHA256 `2752d2776178504e55b6368b94c5a1b3d14c7454e1c0be70bb452f332256a1cc`.
Executing that read still reaches the previous generic shutdown guard;
the new source has not received another analog read or output. Native frame68
and the exact30 contact edges/26 callbacks remain unchanged. Completed Home
return, physical routing and connected speech remain open.
