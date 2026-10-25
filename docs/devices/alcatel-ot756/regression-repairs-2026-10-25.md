# Focused regression repairs, 2026-10-25

The full run started 2026-10-24 closes with 15,797 passes, 58 failures, 34 skips
and no errors. Its exact tree, image identities, command, report hash and missing
coverage are retained in [validation closure](validation-2026-10-24.md).
No assertion that this gate passes is made. The user subsequently deferred
another full run while allowing focused checks.

All 58 failing cases were inspected in 22 test files. These repairs change test
prerequisites or expectations for already implemented behavior; no production
guard was weakened to make a failure disappear.

| Area | Cases | Finding and repair |
| --- | ---: | --- |
| Host/CLI, sparse instruction mocks, OT-715 write fixture |25| Declare iterable serial requests, diagnostic-profile argument, real raw/native channel metadata, newly invoked GIF/CP14 checks and owned board/pending fields. Preserve exact history/CPU/unknown-channel checks. The OT-715 fake now implements post-write notification; independent LCD/NOR writes publish reads without invalidating the unrelated Devices gate cache. |
| State/legacy/scalar |8| Use complete supported legacy schemas and29/18 identity catalogs, rejecting hybrid identities. Use actual clock types for scalar checks. Old snapshots that omit a pristine SIM transport adopt its instruction origin at the restored core boundary; fixtures explicitly declare that origin before full CPU/RAM/graph comparison. |
| Legacy error and hardware/API fixtures |11| Legacy serial-error fixtures explicitly disable the newly default full-battery protocol. Use an independent IRQ source rather than claiming a UART-owned one. Known memory ABI services accept retired caller restrictions; retain stronger actual address/backing/code/transaction negatives. |
| ROM cache, external-port snapshots, mailbox tail |14| Restored live-card validation legitimately primes a fresh image cache; prove its new owner and one hash instead of demanding laziness. Exclude the timer's host attachment from deepcopy while asserting it belongs to the current machine. R10 is inherited opaque application state, so replace its invalid negative with a consumed body-port corruption and add two preservation cases. |

The original full run and its failure traces remain under ignored shared
artifacts. New tests do not alter native boot, clock, UART or save-state outcomes.
Later feature changes have their own source identities and focused validation.

## Repair checks

All commands use `.venv/Scripts/python.exe -m pytest -p no:faulthandler` with
the exact selector lists in their JSON reports under
`artifacts/shared/ot756-port/`. All three external image variables are explicit.

| Report | Outcome | Scope |
| --- | --- | --- |
| `focused-099-regression-repairs-20261025` |66PASS/5FAIL/0SKIP/0ERROR|71 selected repaired/control cases; earlier failures retained |
| `focused-100-regression-repair-followup-20261025` |8PASS/2FAIL/0SKIP/0ERROR|Three OT-715 fakes repaired; two new positive counter tests still expected no protocol progress |
| `focused-101-counter-read-receipt-20261025` |2PASS/0FAIL/0SKIP/0ERROR|The accepted counter read must produce its exact receipt and mark last30, while preserving CPU/RAM and every other timer field |

This closes the original 58-case repair groups across retained and affected-only
checks, with added safety/preservation coverage. These overlapping selections
must not be added as a new full-suite total. No full rerun occurred afterward.

Report SHA256 values:

- 099: `e747630c5263ea274f6dca39782727e8c419ee02cd804658744fb50b4f60d918`.
- 100: `e595c7857221e6f984da36302fbfb85f3c9f040e038de304e833eb8d6ef75661`.
- 101: `61721bf3ba2bf47c0b659fd97cec064ac5e6ffb46678403b7bac33ba03b307b9`.

## Later targeted feature checks

The rational clock policy passes 36 new native/controller/state cases in
`focused-102-time-grid-20261025` and 417 retained clock/timer/IRQ cases in
`focused-104-clock-siblings-20261025`, both zero failures/errors/skips. Exact
commands and source fingerprints are recorded in the respective reports.
AT/UART development and its native acceptance remain separately documented in
[UART/AT evidence](uart.md). A focused pass does not establish unseen firmware
routes, optional skipped exports or a clean repository-wide gate.

The joint timer-bank2, retired-SPI-poll and host batch
`focused-106-bank2-serial-host-20261025` reports **416 PASS, 2 FAIL**, with
zero errors/skips. All 39 new bank2 cases, 37 time-grid cases, 21 new SPI cases
and the retained hardware/host checks pass. The two failures are exact catalog
count expectations after adding one explicit inactive-bank2 predecessor.
`focused-107-legacy-catalog-20261025` passes all **52** affected/retained catalog
checks after that fixture repair. The predecessor's identity is asserted before
the original order/count checks; incompatible hybrid configurations still reject.
These reports validate immutable selected source and native-library identities;
their overlapping totals are not a replacement full gate.

The Force UART0 service-start follow-up passes its six new host cases and the
retained native-AT, force-wire, raw-host and shared-interface cases in
`focused-108-force-uart0-start-20261025`: **126 PASS, 1 FAIL**, zero errors/skips.
The single failure expects the former visible caption `Interface`; the menu
now renders the requested `Interfacing`. Updating that exact caption assertion
preserves the checks against obsolete labels. Its affected-only run,
`focused-108-r2-interfacing-caption-20261025`, passes **1** case. These 127
distinct selected checks pass across the retained and repaired results.

`focused-109-shared-ram-live-code-20261025` passes **197** checks, including
29 new shared-RAM/live-code guard cases. The separate saved-work comparisons
retain complete CPU, save manifests and all mapped-memory/blob hashes; their
timing results and limits are in [performance](performance.md).

`focused-110-uart-timer-irq-20261025` reports **45 PASS, 22 FAIL**, zero
errors/skips. All retained UART/modem cases pass. The new controlled timer-body
fixture leaves its configured UART's uninstalled TX IRQ unmasked, causing
recursive unrelated interrupts before the helper boundary. The diagnostic
captures source25 at ARM PC `0x15C`, native depth `0x65`, with the existing
TX-empty cause still pending. The fixture now masks only that uninstalled
port's RX/TX sources, preserving causes and CPSR.I-clear. No production guard
or work budget changes. All **22** affected cases pass in
`focused-110-r2-uart-timer-irq-fixture-20261025`.

The optional native history validator's selection closes with **204 distinct
checks passed**: `focused-111-native-clock-history-20261025` has203 PASS and one
new fixture FAIL, then `focused-112-native-clock-history-busy-20261025` passes
that single affected case. The fixture had left its own Source1 cause unmasked;
the existing arbiter correctly executes zero polling instructions and requests
IRQ entry. Declaring the real dispatcher's in-service mask preserves the pending
cause and CPSR.I-clear, and exercises all300 original instructions/100 reads.
Production code is unchanged by that repair. All55 new cases and149 retained
checks pass across these reports, with zero skips/errors.

`focused-113-clock-history-packaging-20261025` passes **34** checks with no
failures/errors/skips: ten new optional-builder/provenance cases and24 existing
package-staging cases. The final [build and native-menu closure](validation-2026-10-25.md)
records the packaged results separately from regression coverage.
