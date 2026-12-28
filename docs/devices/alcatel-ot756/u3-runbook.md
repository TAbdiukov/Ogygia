# OT-756 U3 loopback delivery check

## Start the campaign

From the repository root in Command Prompt or PowerShell, run these commands
in order. The runner uses the recorded checkpoint and firmware paths by
default and checks that the selected Python can import the driver.

```powershell
.\scripts\ot756_campaign\run_u3_l3.bat preflight
.\scripts\ot756_campaign\run_u3_l3.bat smoke
.\scripts\ot756_campaign\run_u3_l3.bat run
```

**Confirmed.** The selector tests the checkout's virtual environment and
registered Python interpreters. It adds the checkout's installed packages
only to a matching Python major and minor version. Set `OGYGIA_PYTHON`
to a specific development interpreter to override selection. The minimum
version is Python 3.11.

If the external inputs are elsewhere, supply `--firmware` and
`--checkpoint` to the first three commands, or set `OT756_FIRMWARE`
and `OGYGIA_U3_CHECKPOINT` once. The profile defaults to
`fixtures-ready.json` in the campaign directory above F2. Use
`--profile` for a different location.

**Confirmed.** The runner manages the receiver and driver in the same
window. Keep that window open. It owns `127.0.0.1:9201` and writes to a
new `out/u3/<timestamp>/` directory. Leave other receivers on port 9201
stopped. `--keep-awake` requests Windows system execution state for the
duration of the run. Each command accepts `--dry-run` to print the plan.

**Confirmed in the ledger.** The retained staged U1 handshake took
21.573 seconds. A complete U2 from the loaded form took 1,205.590 seconds,
covering epochs 428,671 through 475,272. That averages about 38.7 epochs
per second. The smoke uses the same F0 route with one automatic pause and
resume at POST handoff. [L3 U1 and U2 measurements](speed-ledger.md#l3-task-u-rerun) ·
[Successful U2 elapsed time](speed-ledger.md#l3-u2-post-connect-follow-up)

**Confirmed.** The live Windows smoke paused at the native POST handoff,
restored the pair with a fresh receiver, and returned `DELIVERED` in
1,035.143 seconds. The exact 828-byte entity and 783-byte F0 attachment
matched, and the handset displayed the reply. This clears the smoke
gate for starting U3 with `run`.
[Smoke checkpoints and wire comparison](speed-ledger.md#native-u2-smoke-and-checkpoint-restore)

**Confirmed.** A fresh U3 passed in 9,139.523 seconds (about 2 h 32 min).
The 109,046-byte entity, 108,981-byte attachment and native reply matched.
There were 27 group ACKs, zero retries, and 13 gaps of about 7.6 to 14.8
minutes between a group ACK and the next segment. These timings are for
that L3 run. [Full U3 run and timing](speed-ledger.md#native-u3-full-jar-delivery)

**Confirmed in the runner.** U3 defaults to 12 hours (43,200 seconds) of
active wall time across attempts. The U2 smoke cap is six hours. The
inactivity cap is 30 minutes and periodic checkpoint attempts occur every
20 minutes. Deferred Select waits are excluded from inactivity accounting.
Each warm GET or form-reload observation defaults to 4,096 epochs.
Commands accept `--total-seconds`, `--stall-seconds`,
`--checkpoint-seconds`, `--progress-seconds`, `--keep-checkpoints`,
`--prepare-epochs` and optional `--observation-epochs`.

**Confirmed.** The receiver uses the runner's inactivity cap for
unfinished SAR transfers. Earlier runs stopped at 8,230 bytes when the
native gap before PSN 7 exceeded the receiver's former 120-second
transaction lifetime. A checkpoint taken after that expiry has no
partial reassembly to restore. Use a new run or a checkpoint from
before the expiry.
[U3 stall evidence](bearer-adapter-results.md#u3-sar-transaction-expiry)

## Stop, inspect and resume

Press Ctrl-C once and wait for the checkpoint message and terminal
prompt. Keep the terminal open while the save completes. The driver writes
an end archive on a cooperative stop, and a cap or stall writes
`diagnosis.json` with the WSP state, browser queue, epoch and last 20
datagrams. A periodic checkpoint outside a resumable boundary is
diagnostic. The runner keeps the newest three published pairs by default.

**Confirmed on the host.** The receiver snapshot preserves the WSP session,
WTP chunks, group ACK state, and unread datagrams. Publication waits for
the guest and transport files and their hashes. On restore, the terminal
binds the same loopback destination and associates the saved session with
the replacement client socket. A synthetic 109,046-byte POST restored in
the middle of a three-segment group and completed byte for byte.
**Confirmed in L3.** A pre-POST restore continued through five group
ACKs. **Unknown.** Completing the full JAR transfer after restoring a
partially sent native U3 transaction.
Before the handoff, or without a valid pair after a crash, resume starts
from F2/loaded.ppst. After receiver completion it uses the last valid
pre-completion pair and may repeat data from that point.

```powershell
$run = Get-ChildItem .\out\u3 -Directory | Sort-Object Name | Select-Object -Last 1
.\scripts\ot756_campaign\run_u3_l3.bat status --directory $run.FullName
.\scripts\ot756_campaign\run_u3_l3.bat resume --directory $run.FullName
.\scripts\ot756_campaign\run_u3_l3.bat summarize --directory $run.FullName
Get-Content (Join-Path $run.FullName summary.txt)
```

For an earlier campaign, set `$run` to that directory instead. Resume uses
the recorded firmware, profile and commit. To extend an exhausted total
cap, add a larger `--total-seconds` value to the command in `RESUME.txt`.

## Interpret and share the result

| Outcome | Next action |
| --- | --- |
| `DELIVERED` | Paste `summary.txt` whole. It confirms the expected entity, attachment and native reply paint. |
| `DELIVERED_WITH_DIFFERENCES` | Paste the summary with its difference list and keep the receiver receipt and paint frame. |
| `NOT_DELIVERED` | Paste the summary and keep the segment's diagnosis and trace. Use `RESUME.txt` if the run stopped before completion. |
| `INCONCLUSIVE` | Paste the summary and inspect the cap and first-datagram status before extending a limit. |

**Confirmed in the output format.** `driver.log`, `receiver.log`,
`status.json` and `summary.txt` are at the top of the run directory.
Each attempt keeps its epoch-stamped `wap-udp.jsonl`, `post-segments.json`,
and received files under `segments/`. Treat a resumed trace as a suffix of
its paired checkpoint. Resumable transport state is in `checkpoints/`.
The summary is ASCII and at most 60 lines. It describes the current
checkpoint branch and lists wall time and absolute epochs for attempts.
Paste the summary without the raw JAR, firmware, or checkpoint files.

**Unknown.** The cost of adding the native body-reader and Java installer
hooks on the emulator. The runner reports the accepted wire segment sizes
and contiguous entity offsets. Native reader requests, short chunks and
installer hits are marked not checked.
