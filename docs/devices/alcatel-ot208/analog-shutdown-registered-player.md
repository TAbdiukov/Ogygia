# Fourth analog cleanup after a registered-player stop

The SIM-present second-`1` route reached real state2 and queued its single UP
before `080D8EE8`. Its complete pre-read archive is
`runs/native-sim-second-one-off4-20261104-201500/next-boundary.ppst`, SHA256
`3758417bf376c068962be00eeed65cf3d6e2d112b60cdf80de1a82017ce95b89`,
at CPU212028267/device393229261. The actual player is `127D8`, state2/stop0;
the legacy `12748` allocation is zero. The AM queue is8/8, the retained analog
register queue7/7 and WT ring4/4. The existing generic guard still required
state2 and native-clear ownership at the legacy address, so the unmodified
read remained diagnostic.

`AnalogShutdownCycle` now derives this original-order cycle4 identity from the
validated stop's actual retained request byte. The native state and clear
must belong to that same player. The unchanged source guards still require
the consumed callback, exact queue baseline, seven-event stop, completed dual
audio-off clear, old pending AFE record and all previous shutdown/zero/FF
records. No current registry or expired MED packet supplies history.

The first read reuses the original eight-PC known-nonzero confinement proof.
Authored FF establishes low5=`1F`; the reserved upper11 remain unknown for
every combination. The later13-PC low2 path performs the real same-register
store of representative`1C` and reaches `081842C4` only after both Board and
global observations. The native code, copied frames, registers, flags and
clobber gates are unchanged. No full-word readback, zero read, physical power
result, IRQ, sound or new virtual reply is supplied.

The authority's `record_shutdown_cycle_low2` method retains its original B
history branch. The new original-order cycle4 branch requires the exact
initial FF/1C/zero/FF and second1C/zero/FF records with no pending-FF restart,
plus the existing serial3 shutdown and its paired tone3 outputs. Mixed,
missing, replayed or reordered histories reject atomically. Publication only
appends the actual serial4 CPU1C record; prior records and mask`FFE0` stay
unchanged. Only this method is composed into the historical source, preserving
the separate VoiceDAC fields and methods.

The native run `runs/native-sim-second-one-analog4-20261104-202000` reports no
source changes and saves these normal complete boundaries:

- `after-nonzero.ppst`, SHA256
  `f44376159195f1292351623df43058e724dd656c501c25f80a1bbd41ea5e17a9`,
  CPU212028275/device393229269 at `080D978A`.
- `before-low2.ppst`, SHA256
  `b46a543a312bdebd7ba09fcfec3b9e8afb49e7c1bd422cde4e3a02435903af68`,
  CPU212030847/device393231841 at `081842AC`.
- `after-low2.ppst`, SHA256
  `3fe366e45ef60bd86e7faddddb7447b5c0830db3ae0ceca72a5811e05ea137c3`,
  CPU212030859/device393231853 at `081842C4`.
- `before-fifth-fir.ppst`, SHA256
  `9c7dedbf619f9d32b1d9676d528ab7d81bd148d7afdf75a5984865cc5d219c23`,
  CPU212039058/device393240052 before the next native store at `080D97C4`.

The matrix remains released with10 edges and the real UP still pending in ring
7/8. The buffer contains one `1`; visible `11`, digit2 and Send are not yet
accepted. All139 local TEST SIM transfers and earlier input budgets remain
recorded. No new contact was added during this cleanup.

Before archive hardening,24 new component cases passed with zero skips in18.10s,
including the actual readonly native path and a clearly labelled constructed
low2 caller fixture. The full39-case historical B group passed with zero skips
in31.56s, including its actual native post-cleanup archive comparison and
bounded later-output negatives. Logs are
`research/checked-analog-shutdown-registered-20261104/components-first.log` and
`legacy-B.log`. Installed native/full-state checks and the pure retained-hash
validator are recorded separately, preserving these pre-hardening results.

The pre-hardening installed group subsequently passed four cases, zero skipped,
in181.16s. Its immutable source and report remain in
`research/analog-shutdown-registered-before-hardening-20261104` and
`research/checked-analog-shutdown-registered-installed-20261104/installed4.log`.

The final pure `AnalogShutdownCycle.validate_state()` joins the stored stop
request hash and producer-queue hash to their actual retained records. It
validates typed native stages, owned entry/frame bytes, the source authority,
the closed nonzero clobber proof and exact append-only publication prefixes.
Completed nonzero-only history must retain its closed progress and original
predecessor digest. After low2 publication that older digest is not rebased to
the new analog word. Later legitimate native reopen/invalidation and recorded
output appends remain valid; expired RAM, the current registry, registers and
clocks are never consulted. Existing partial opaque-sequence archive bans remain.
No saved field, callback, public snapshot label or input budget is added.

With both root-owned per-row validation calls installed, the final configured
group passed89 cases, zero skipped, in271.18s:44 new component/retained-proof
checks,39 historical B checks and six installed native/full-state/corruption
checks. The actual post-reopen pre-FIR archive is used to test retained
validation without guest-memory access. Stop/queue hash loss, missing nonzero
history, altered frame/progress and lost publication are refused. The log is
`research/checked-analog-shutdown-registered-hardened-final-20261104/hardened-final.log`.
