# Retired TEST SIM: observed GPT0 IRQ recovery

The fully cleaned139-transfer TEST SIM route now recognizes a third, separately tagged observed wake cause in its existing IRQ EMI-discard owner. V1 CTIRQ2 and V2 CTIRQ1 source dictionaries and their old receipts remain unchanged. V3 records a genuine GPT0 level wake, with its own monotonic expiry counter derived from retained same-cause records. No timer, IRQ, SIM data, response, DMA completion, status word or policy input is created.

## Native and primary evidence

The exact copied helper at40000F48 matches the image source0827D4D8. AtF76 it authors DCM state3; F7A/F7C form24000000; F7E performs the original H16 read; F80 overwritesR0 with3; F82 calls the unchanged clock-switch veneer. The inherited guard still pins copied bytes, complete native frame/returns, preserved registers/flags, store-free tail and ordinary synchronous bus/NOR proof. The scalar and its physical bus meaning remain unknown; the representative is permitted only because the native value is discarded before use.

Family `l1/l1c/idle_task.c`, lines517â€“540, corroborates the IRQ-side discarded volatile halfword before changing the clock. The supplied MT6223 primary manual section3.15 (printed156â€“158) documents EN15, repeat MODE14, period/reload and read-clear timeout status. This change never reads the status register for proof. It inspects the already running timer model's snapshot. Its instruction clock remains the existing labelled emulator timing convention, with physical frequency unknown.

The firmware-installed IRQ table/inverse map routes logical GPT10 to actual hardware9; the current SRAM row is `(9,080E3795,08233044)`. This existing native mapping explains controller mask200; it is distinct from the TDMA event-enable bit domain. The previous CTIRQ pulse is not reused to explain the timer wake.

## Closed V3 source

Fresh actual49 status and completed IDLE receipts must still bind all139 native payload/STOP/ACK histories, START0 and an idle card. The same native Sleep3 request must have committed and then awakened on hardware9 alone. Both the actual wake observation and current controller retain pending0/asserted200/requests200, matching mask/mode and a deliverable level.

The observed configuration is GPT0 C000, period9, prescaler4,34667 instructions per base tick, running with remaining9/status1. GPT1 is inactive. A positive actual expiry count and the elapsed scaled phase must freshly explain the wake: phase0 equals16 times the actual current tick minus wake tick, before the next prescaled countdown tick. Live timer fields are checked at admission and again at the native clobber. The retained proof stores stable expiry/configuration facts, not a cached successful validation or a rewritten live phase. This allows the real phase to advance during the one-instruction discard while preserving exact source equality.

Every new record still requires strictly fresh status/IDLE/sleep epochs and native clocks, read at wake+39. GPT expiry counts are compared only against earlier GPT records; CTIRQ1 and CTIRQ2 retain independent event counters. The512-record cap and active-sequence archive ban remain unchanged. The only constructor addition is optional host callback `timers_snapshot=None`, excluded even when absent and rebound to the actual timer owner after load. No persistent guest field or schema identity is added.

## Actual held-Clear replay

`native-sim-sos-gpt-pre-20261104-165600/pre-read.ppst` SHA256 `3e3bb85b6bf1b9007123a456f8cd6ca0139008cadf773cad614f772bdf45d3de` stops beforeF7E at CPU208229339/device347145016. It retains status139, completed IDLE6, earlier IRQ5, native sleep1881 and GPT expiry115. The wake is347144978. At the accepted read device347145017 the existing timer phase is624; at the clobber it advances normally. The earlier165500 helper ended at its first budget return and asserted, with no accepted archive; that harness failure remains separate.

The immutable V50 source plus the three root-approved timer callback/binding joins produced `native-sim-sos-gpt-20261104-170000/gpt_clobbered.ppst`, SHA256 `52bae7dce925c5a6a56f17f05891925677876d89b80f1077df3bee0886d5299b`, CPU208229341/device347145018 atF82. Existing five IRQ records, all139 SIM/DMA records and native audio histories remain. The source-change list is empty.

After that checkpoint the driver queued exactly one release of the already held Clear24, edge5â†’6, without another press. `released_clear.ppst` SHA256 `a18e0778419c2b1362cc598ce765cc1d8bc65611d0ee498b2c1e3ca03574f918` retains that actual released matrix. Native execution then reached `pre_analog_nonzero.ppst`, SHA256 `c0a3004f0082b22094be3a338240fc8f8283279955721ccbdc4d6021e11640a2`, CPU208233510/device347149187 at080D8EE8. The editor still contains`*`;112/SOS and the later Clear callback are not established here. No physical keyboard, sound or network acceptance is claimed.

## Validation

The initial46 GPT cases passed with zero skips in104.79s, including isolated native discard, unchanged RAM and old records, actual normal Machine execution, complete graph roundtrip, fresh callback binding and malformed-archive rejection. A same-GPT-counter replay negative was then added. The final exact-source configured group combines47 GPT checks and120 existing CTIRQ/cause/enable-bit checks; all167 passed with zero skips in205.93s on the frozen candidate source.

A preliminary import-location assertion compared a resolved AppData path with an unresolved redirected working directory and aborted; it provides no test pass. The final runner resolves both paths and asserts imports under its immutable source before pytest. No behavior was changed for that harness correction.
