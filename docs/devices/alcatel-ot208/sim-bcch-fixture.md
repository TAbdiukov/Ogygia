# New-reset local TEST SIM BCCH fixture

## Evidence and selection — 2026-11-04

**CONFIRMED runtime:** after43 native APDUs, unlocked firmware selects `6F74`
and requests `A0 B0 00 00 10`. Its real P3 and DMA descriptor request16 bytes.
The previous shared test-card fixture contains three bytes, so its actual
backend result is `9402` with no payload. The controller correctly stops
diagnostically instead of padding that result or declaring successful DMA.

The clean external `sim-bcch-pre-ins-20261104-025600/boundary.ppst` stops before
the original INS store at `081A94A6`, CPU92,440,237/device103,965,319. Its
SHA256 is `b48c3aa291292a6c2634999d384ee8ec7c672b5b8fdaeb6df1873dc3b55df1e9`;
the capture records `source_changes=[]`. All43 completed transfers, two ATRs,
one native deactivation and previous diagnostic epochs remain present. This
archive retains its original three-byte card.

**CONFIRMED primary specification:** EFBCCH is the transparent `6F74` file
with a16-byte extent, matching the actual firmware request. See
[ETSI TS151011 V4.10.0, §10.3.14, printed page45](https://www.etsi.org/deliver/etsi_ts/151000_151099/151011/04.10.00_60/ts_151011v041000p.pdf).
The specification establishes the geometry; it does not recover this phone's
physical cell information or authorize a network result.

## Labelled new-reset data

Under the user's local TEST SIM authorization and delegated Recommended
choices, a newly constructed OT-208 virtual card uses the tagged fixture
`ot208-empty-bcch16-v1`. Its initial BCCH data is deliberately16 zero test
bytes. This is synthetic card data, not a measured or recovered RF list,
subscriber credential, registration, authentication or network service.

The tag is stored in the existing backend configuration and appears as
`local_card_file_fixture` in this controller's public snapshot. No new device
state field or missing-history import is needed. All other initial file data
and file identifiers remain as before. The shared `SimCard` defaults and
other device models are unchanged.

Archive validation distinguishes exactly two configurations: the original
configuration with its original three-byte geometry, and the tagged new
configuration with16-byte geometry. It rejects a missing/foreign tag, mixed
geometry, missing/extra file, mutable bytearray or untyped configuration. It
does not resize, repair or replace a restored file. An old paused READ16 is
still an old-card error; enabling new defaults cannot turn it into successful
bytes. The next transport acceptance must begin with a new native reset.

## Validation and open work

Regressions check the new-reset label and exact16-byte backend response,
unchanged shared defaults, length/error behavior without padding, both strict
geometry variants, complete new-cold archive round trips, and the genuine
43-command old archive with every old file/record preserved. Direct backend
commands in these tests are explicitly protocol unit tests, not native reset
or SIM-present Home acceptance.

**CONFIRMED fresh native execution:** the separate immutable-source reset
`test-sim-cold-routing-20261104-023439` produces the tagged card through its
actual first ATR and second activation, preserving the first43 transfers. Its
`bcch-pre-ins.ppst` SHA256 is
`378c69a4b5029edaa4b07244cd6e31958c7c91de60273613ae47b098df5a99ca`.
An unchanged native continuation executes READ16, all16 DMA bytes, its original
SIM interrupt/cleanup and status9000. The destination really contains16 zero
bytes. A complete normal archive round trip and every preceding receipt compare
equal. The focused dataset suite passes20 cases without skips, including this
genuine reset-derived native case.

The reset completes46 APDUs before a separate DSP clear-bit0 consumer at
`080ED036` stops diagnostically; see the
[cold-control routing receipts](sim-cold-quiet-routing.md). No clean-source
reset-to-Home result is claimed. **UNKNOWN/open:** complete native SIM
initialization and a SIM-present Home screen remain unestablished. Error
response transport is a separate future slice; a real local-card `9402` must
never be presented as successful payload data.
