# OT-756 Openwave L3 form campaign

[Upload route findings, delivery limits and reproduction](openwave-upload-route-findings.md)

## Clean campaign results

The user ran all seven cases from a settled Home seed in `ot756-forms-clean-20261225-143919-113`. The typed bridge imported and verified the seven fixture pages and hub once, then saved `fixtures-ready.ppst`. Each case restored that checkpoint, followed its native hub link, and saved a matching LCD frame with zero NOR operations during navigation. Every case finished as `COMPLETE`. The generated ledger is 19 lines.

| Case | Default submission | Typed `A` | Typed `file:/UD/HTML/F0.XHTML` |
| --- | --- | --- | --- |
| F0 | URLencoded POST, 59 bytes | No file field | — |
| F2 | WAP multipart POST, 1 byte | Build failed | WAP multipart POST, 828 bytes with exact fixture bytes |
| F3 | WAP multipart POST, 27 bytes | WAP multipart POST, 28 bytes | WAP multipart POST, 57 bytes with the percent-encoded URI in a text/plain part |
| F4 | WAP multipart POST, 96 bytes | Build failed | WAP multipart POST, 926 bytes with exact fixture bytes |
| F5 | WAP multipart POST, 88 bytes | Build failed | WAP multipart POST, 923 bytes with exact fixture bytes |
| F6 | URLencoded POST, 2 bytes | URLencoded POST, 3 bytes | URLencoded POST, 32 bytes with the percent-encoded URI |
| F7 | Local GET with `?f=` | Local GET with `?f=A` | Local GET with the encoded URI, error 33 |

The LCD crops show `Измен.` and `Меню` on the file text fields and on F3's unknown-type text field. These fields accepted a character. The companion buttons show `Выбор` and `Меню`. Select called the picker hook and returned without a chooser in every file-input case. F0's text and password controls opened editors, its checkbox and radios toggled, and the hidden control was skipped during focus. The first F0 text-field probe cancelled its queued character during the editor handoff. The per-case receipts preserve the focus, Select and Back frames.

The POST sizes are from the staged descriptor for `http://example.invalid/upload/`. The separate explicit body argument at the network entry was empty in every captured POST. The multipart file parts in F2, F4 and F5 each contained the full 783-byte XHTML fixture. [Transport boundary](openwave-file-input.md#k4-submission-and-transport-boundary)

The plan estimated 2,565 seconds for preparation plus the smoke observations, so the 600-second smoke gate handed the run to the user. Preparation took 66 minutes and the accounted campaign wall time was 4 hours 31 minutes. The user's local run set wall caps of 38,400 seconds per case and 460,800 seconds overall. The completed run exceeded Task L's original 90-minute campaign target.

A separate F2 replay from this run's loaded checkpoint staged the exact factory JAR with zero hits at the monitored Java import sites. [F2 factory JAR result](#f2-factory-jar-result)

## Preparation and resume observations

- **Confirmed.** The source in `src/ot756`, the device guide and the earlier browser audits provide no OT-756 HTTP/WSP or packet-data bearer emulation. The native browser still builds and queues requests. The campaign observes `0x03F57946` and stops the attempt at `0x03F11044` if it reaches that entry. [Earlier transport check](openwave-jar-guest-save.md) · [Trace ABI](openwave-file-input.md#k4-submission-and-transport-boundary)
- **Confirmed.** L0 verified eight authored ASCII pages with exact SHA-256 values. All are stored as `.XHTML` so the typed bridge can import them into `/UD/HTML`. F5 retains HTML syntax, no DOCTYPE, the Windows-1251 declaration, external script tag and inline submit attribute. [Fixture hashes](../../../fixtures/openwave-forms/SHA256SUMS)
- **Inferred.** The optimistic L3 import estimate uses 395 s for eight fixtures. The run-dependent import cost can exceed that estimate, especially during NOR reclaim. The separate cold WAP allowance uses the observed 31-minute startup. [Typed bridge measurement](openwave-jar-guest-save.md)
- **Confirmed.** The first L3 smoke attempt verified seven imports before the original 32-minute preparation cap. F5 alone took 28,982 NOR operations. The bridge journal saved the hub file in its flush phase.
- **Confirmed.** A clean L3 run successfully imported all eight fixtures. The post-import foreground transition took about 31 minutes and advanced the NOR count from 108,603 to 128,770. The later captures reached the homepage and the GPRS-unavailable menu. The repeated `open WAP` heartbeat covered stock guest work and waiting for its foreground document.
- **Confirmed.** One L3 resume reached the homepage at epoch 410,823 with an empty request queue and the native dispatch flag still set. The flag cleared under stock execution by epoch 411,175. Waiting for that flag before queueing the hub URL let the campaign compile and paint `FHUB.XHTML` from the saved browser checkpoint. The resulting `fixtures-ready.ppst` retained all eight fixtures.
- **Confirmed.** A later F0 attempt opened `/UD/HTML/F5.XHTML` and waited for the F0 paint. During keypad tracing, the router acknowledged Down before Openwave applied the focus change. The harness now waits for each native focus change and checks the actual queued link URL before looking for a matching document paint.
- **Confirmed.** The corrected L3 route restored the same ready snapshot, queued `file:/UD/HTML/F0.XHTML`, and captured its matching LCD paint after 15,949 epochs and zero NOR operations. The probe witnessed the initial text field's focus. That probe stopped before the remaining control interactions and form submission.
- **Confirmed.** F0, F2, F3, F4 and F5 compiled and painted. F2, F4 and F5 show a text field and a separate `Перейти...` button. Each pair shares the same compiled element locator. F3 shows a text field with no companion button. F0's submit control lies below the first LCD frame.
- **Confirmed.** The original control scan observed the initial focus only. Fresh F0 and F2 traces acknowledged keypad input at the handset router. The native pump queued the input behind a deferred Select packet (`0x800000D4`) in the priority queue at `0x03397400`. The timer at `0x03392C8C` remained set. The same block occurred in a live F2 session before any restore of the loaded snapshot.
- **Confirmed.** In the retained F2 snapshot the native timer was reprogrammed for raw tick 6,887,456. The stock callback at `0x03F10044` ran at epoch 440,014, about 285 wall seconds after restoring epoch 428,745. The priority head still held the deferred Select while the browser finished dispatch. The earlier probes reached their caps before this callback. The runner now waits for the native timer and priority packet before another key. A consumed Select can leave Openwave busy while its editor is open. Stock L3 timing is unchanged.
- **Confirmed.** A bounded L3 replay closed the text editor with Back and moved focus to the companion button with Down. At epoch 442,526 the focus had reached tag 5 while the Down dispatch was still busy. The runner now waits for that dispatch before sending another contact.
- **Confirmed.** In the F2 L3 trace, `Перейти...` called and returned from picker hook `0x03E75124` with field identifier `4` and null `accept` and `value`. No chooser appeared. Submitting the typed path `file:/UD/HTML/F0.XHTML` called loader `0x03EF121C` and opened the fixture. The staged binary WAP multipart POST contained all fixture bytes in its 828-byte body. The network entry had a separate zero-length explicit body argument.
- **Confirmed.** The F0 campaign reached focus on every visible control, including the submit button below the first viewport. The 2,400 s case wall cap expired after the first control probe completed and while the next deferred key was pending. The earlier runner recorded this deadline as a terminal stall.
- **Confirmed.** The next F0 run finished the remaining control probes and reached the network entry for the default submission. The following F2 run saved the control probes and default submission before reaching its wall cap during the separate `a` attempt.
- **Confirmed.** The all-fixture run's F7 path submission reached the queued `file:` resolver at `0x03EF12CC` with its full encoded query. The guest tried a sidecar lookup with the query still in the name and reported local error 33 for that URI. The prior runner watched the multipart loader and missed this terminal observation. Resume can recover the error from the saved trace. [Local loader paths](openwave-file-access.md)
- **Confirmed.** F7 resume recovered error 33 from the capped receipt and exited successfully. A separate headless replay from the confirmed value reached the resolver at epoch 469,804 and observed a fresh matching error at epoch 469,825. The ledger records the case as `COMPLETE` with a `LOCAL ERROR` path outcome.
- **Confirmed.** F2, F4 and F6 recorded `NO EDITOR` on the original typed and path attempts. Replaying the F2 focus checkpoint with the editor binding wait accepted the native capitalized value `A`. The file pair contained `A` and the native builder rejected it as a file value.
- **Confirmed.** F5's original typed character was discarded during the editor handoff. A headless replay observed the same cancellation, then admitted one character on the newly bound editor and saved the confirmed value `A`.
- **Confirmed.** F4 saved the confirmed file-field value, then stalled on the second Down contact before Submit. On replay, that contact moved the viewport from 0 to −18 while the selected tag stayed at 6. A later contact scrolled from −36 to −54 while the selected tag stayed at 8. Six Down contacts moved the selection from tag 5 to Submit at tag 11.
- **Confirmed.** F4 resumed from the saved edit and observed the build failure for `A`. Its guest-path probe reached the network handoff with all fixture bytes in a 926-byte staged WAP multipart body. F6, with no `enctype`, staged its guest path as the percent-encoded field value in a 32-byte `application/x-www-form-urlencoded` body.
- **Confirmed.** The L3 launcher exited 0 with all seven cases `COMPLETE` in a validation copy that reused matching campaign receipts and included the headless F4 and F6 replays.
- **Unknown.** Whether any bearer would transmit the staged body. Earlier F7 default and short-text receipts captured staged URLs and file opens without a resolver URI.

| Order | Fixture | Question |
| --- | --- | --- |
| 1 | F0 | XHTML-MP baseline for text, password, checkbox, radio, hidden and submit |
| 2 | F2 | Minimal named file element and multipart POST |
| 3 | F3 | Same markup with the unknown type `zzz` |
| 4 | F4 | XHTML-MP upload form with two additional text fields |
| 5 | F5 | HTML 4 upload layout and Windows-1251 declaration |
| 6 | F6, optional | Default encoding when `enctype` is omitted |
| 7 | F7, optional | Local GET to `file:/UD/HTML/F0.XHTML` |

## F7 local GET error 33

The stock TH42V-3EALRU1 worker passes the text after `file:` to its local resource lookup. The absolute-path normalizer at `0x03F1F2B4` searches backward for the final dot in that text before copying the stem. Its input still contains the query. F7's encoded field value contains the literal dot in the second `F0.XHTML`, so the selected stem includes the query.

Each headless control restored the same F7 confirmed-edit snapshot with stock L3 timing. The harness supplied only the URL at the native queue boundary. The native form replay independently submitted the same long URL. None of the controls programmed or erased NOR.

| Queued URL | Observed outcome |
| --- | --- |
| `file:/UD/HTML/F0.XHTML` | Opened the fixture and compiled its exact bytes. |
| `file:/UD/HTML/F0.XHTML?f=A` | Normalized to `/UD/HTML/F0`, opened the fixture and compiled its exact bytes. |
| `file:/UD/HTML/F0.XHTML?f=file%3A%2FUD%2FHTML%2FF0.XHTML` | Normalized to `/UD/HTML/F0.XHTML?f=file%3A%2FUD%2FHTML%2FF0`, missed the sidecar and directory lookup, and returned error 33. |

The long URL gave zero returns at both queued lookup boundaries, `0x03EF16E2` and `0x03EF1702`. The alternate backend at `0x03E73498` returns zero in the original ROM. The worker loads `0x21` at `0x03EF172E` before calling the local error handler. The observed resolver and error instructions match the firmware image. This predicts the same internal result on a handset running this build with the same files and request. The physical handset has yet to be tested. [Alcatel OT-756 WAP guide](https://www.telefonguru.hu/manuals/alcatel_756_en.pdf#page=33)

### Error payload and browser display

A headless keypad replay and two queued controls observed the original callback at `0x03F4CA68` receive the request handle, error 33 and two zero arguments. The request body slot was zero. The queued controls used the exact F7 URL and an absent `/UD/HTML/F33MISS.XHTML`. All three trials returned error 33 and dispatched the bundled `internal:error-noresp` page with internal status 200 on a separate request handle. In this Russian-language profile, the later LCD frame displayed “Идет соединение GPRS...” (“Connecting via GPRS…”). The original failure was already recorded at the local resolver before that screen appeared.

Use `local_error.url` and `file_opens` in the case receipt to distinguish a missing resource from a misconstructed path. The earlier WMLScript probe recovered integer 33 and a zero body handle when `URL.loadString` failed on a descriptor that the native filesystem could open. [WMLScript JAR and JAD retest](openwave-wmlscript-file-access.md#jar-and-jad-retest) · [WMLScript standard libraries, §10.14](https://www.openmobilealliance.org/tech/affiliates/wap/wap-194-wmlscriptlibraries-20000925-a.pdf#page=43)

## Run from a checkpoint

Set `OT756_FIRMWARE` and pass a `.ppst` with its sibling profile JSON. A post-import checkpoint reuses every fixture whose committed NOR bytes match the manifest. A settled Home checkpoint such as `MIDI_L3/finished.ppst` imports the missing files through the typed bridge. Use a disposable output directory outside the seed directory. [L3 seed and policy](speed-ledger.md)

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:OGYGIA_PYTHON = 'C:\path\to\venv\Scripts\python.exe'
scripts\ot756_campaign\run_forms_l3.bat C:\captures\retained\fixtures-imported.ppst C:\captures\forms-l3 --prepare-only
scripts\ot756_campaign\run_forms_l3.bat C:\captures\MIDI_L3\finished.ppst C:\captures\forms-l3-from-home
```

Use the same input and output to resume. `--smoke` is optional. It runs the F0 baseline and stops F2 after loading so you can check the first controls and file page before committing to the full run. Both modes perform the same one-time preparation. A regular run resumes F2 after a smoke run and continues in order. `--prepare-only` stops at `fixtures-ready.ppst`. `--optional` includes F6 and F7.

The batch launcher previews the selected cases before it starts the run. Its preview includes F6 and F7 when invoked with `--optional`.

Use `--resume` to keep existing output and skip the confirmation. Otherwise, if generated files exist, enter `y` to delete them and restart from the seed, or press Enter to keep them and resume. The confirmation does not reserve the output directory. If another invocation updates the files while the prompt is open, restart the command to review the new output before cleaning it. If a running invocation holds the lock, let it finish or cancel it before retrying. The lock is released on process exit and its marker file may remain.

With a `READY` preparation receipt, pass the original seed and the same output directory. The runner checks the saved hash and restores `fixtures-ready.ppst` for each pending case. An older stall that opened a different fixture can resume from that checkpoint and records the original observation in `prior_wrong_link`.

The control checks reuse saved `loaded.ppst` files and retain earlier receipts as `legacy-control-results.json` or `control-results-v2.json`. They wait for a native focus or scroll witness, capture viewport changes, and mark cases `INCOMPLETE` when submit focus is unobserved. The text element and its companion button are tested separately. Navigation to Submit also waits for focus or a viewport move before sending the next key. Resume recovers the earlier `native focus change, last bound view 1` stall when a confirmed edit is available and retains the diagnostic in `prior_submit_focus_stall`.

Exit 2 reports a cap, stall or incomplete observation. The campaign continues through incomplete cases and records why each one stopped short. A case wall cap now records `CAPPED`. Resume with the same seed and output to run the remaining observations from their saved checkpoints. The runner also recognizes the old `STALLED` wall-cap diagnostic. Use `--resume --case F0` to resume only F0. Ctrl+C records a pause with completed stages retained.

Each invocation allows 40 minutes per case. Prior attempts still count against the cumulative eight-hour campaign cap. Preparation has a cumulative 150-minute cap. If preparation reaches it, increase that budget to resume the saved bridge checkpoint. An earlier `Openwave is already dispatching a request` receipt can resume from its saved foreground browser. The observed cold import and WAP startup took about 66 minutes combined.

## Reading results

- `preparation.json` keeps the import and WAP startup checkpoints with their hashes. A resumed startup continues the pending WAP or Homepage wait without pressing Select again. The 60 s heartbeat includes the guest epoch, view, task, NOR queue, reclaim phase and LCD writes. `--plan` lists the current preparation, case and campaign caps.
- Hub entry is a harness-supplied URL through the original local request queue. The harness checks the queued URL and the compiler body that backs the foreground view. The retained L3 probe verified the route with the exact C2 archive, through compilation and LCD paint. The campaign uses it to read `/UD/HTML/FHUB.XHTML`. Cases restore `fixtures-ready.ppst` and follow the page's links with the keypad. The earlier stock Go To URL tests hit the scheme rejection before local lookup. [URL editor evidence](openwave-jar-guest-save.md#full-editor-checkpoint-retry)
- Each case's `results.json` records the route, NOR operations and epochs, native focus witnesses, LCD frames and submission attempts. Soft-key crops carry labels that are still unrecognized. Any observed chooser is recorded in LCD frames for entry and category transcription. Default, `a` and guest-path submissions use separate checkpoints. Once the editor returns to the form with a typed value, the runner saves that state so a cap during Submit can resume there. The path probe enters the existing `file:/UD/HTML/F0.XHTML` in an empty field, includes F3 as a plain-text control, and records native opens and whether the exact F0 bytes appear in the staged or handoff body. `SKIPPED` and `VALUE NOT CONFIRMED` identify missing prerequisites.
- The request trace gives method code, URL, native header fields, exact body length and up to 256 body bytes in hex. `STAGED ONLY`, `NO TRACE` and `NETWORK ENTRY` identify which boundary was observed. The local F7 case reports the resolver URI and ends at a successful native resolver return or a matching `LOCAL ERROR`. The output `ledger.md` can be regenerated with `report --out`.
- A text probe waits for the native editor to bind before it sends characters. If the editor changes after the input was queued, the probe retries once when the adapter confirms that it cancelled the whole batch before delivery. Resume retries older `NO EDITOR` and discarded-input results from their saved focus checkpoints and retains the prior attempt in the receipt. Completed control and submission observations are reused.

## F2 factory JAR result

The L3 replay in `ot756-f2-jar-20261225-205403-706/results.json` restored the clean campaign's `F2/loaded.ppst`. The native editor retained `file:/UD/JAVA/A5173381.JAR` exactly. The form passed that URI to the synchronous loader at `0x03F481FA`, and the guest opened the archive under `/UD/JAVA`. The loader returned 108,981 bytes with MIME `application/java-archive`. The builder used the same body handle when appending the part at `0x03F4821A`.

The staged `application/vnd.wap.multipart.form-data` POST to `http://example.invalid/upload/` was 109,046 bytes. The single part used field name `f` and filename `A5173381.JAR`. The part body began at byte offset 65. The verifier compared all 108,981 part bytes with the factory archive in the external firmware image. The exact comparison passed, with SHA-256 `b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`.

The replay reached the network entry at `0x03F11044`. The archive handler `0x03EC6FC0`, descriptor handler `0x03EC6F04`, staging entry `0x03F47738`, stage validation `0x03F47B68`, continuation `0x03F47A38`, and notification `0x03B025BC` each recorded zero hits through that boundary. The separate explicit body argument at the network entry was empty. A later U3 run delivered the exact entity over loopback and displayed the reply. [Resolver and dispatch evidence](openwave-jar-guest-save.md#static-resolver-and-raw-read-boundary) · [U3 delivery](bearer-adapter-results.md#u3-full-jar-delivery)

## Verify the factory JAR in F2

The `verify-f2-jar` probe restores the clean campaign's `F2/loaded.ppst`, enters `file:/UD/JAVA/A5173381.JAR` through the native editor, and submits once. The probe uses a new output directory and stops at the network entry. It compares the bytes of the entire length-delimited WAP multipart part with the verified 108,981-byte archive from the firmware image. The receipt records the part length and SHA-256, the exact comparison, and the hit counts for Java import sites through the handoff. A failed or incomplete observation exits 2.

```powershell
$env:PYTHONPATH = 'src'; & $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py verify-f2-jar --campaign C:\captures\forms-l3 --firmware $env:OT756_FIRMWARE --out C:\captures\f2-jar
```

## Native call traces

Replay from a saved `loaded.ppst` to collect the picker and path call arguments. These bounded probes write `F2/native-trace.json` and their own capture folders. They reuse the verified guest files and leave the case results and campaign budgets intact.

The regular campaign reuses completed picker and path observations from that receipt when the firmware, loaded checkpoint, control and relevant fixture match. The case receipt identifies the source and its capture directory. The default and literal `a` submissions remain separate observations.

```powershell
$env:PYTHONPATH = 'src'
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py trace --out C:\captures\forms-l3 --case F2
```

The receipt lists monitored addresses, hit counts and up to six examples per site. Each example includes the guest epoch, task, PC, LR, SP, R0–R7 and eight stack words, with decoded arguments where the ROM establishes their meaning. Before and after snapshots show focus, scroll position, the deferred timer and its native deadline, and both queue states. A monitored address with zero hits is an unobserved boundary. The ordinary campaign also includes this trace when it reaches a companion-button or guest-path probe. A short `--seconds` cap is enough to capture the initial queue state. Leave the default budget in place to give the native deferred keys time to retire.

## Task Q handoff and body copy

Set `OT756_FIRMWARE` and `OGYGIA_PYTHON` as for the factory-JAR verifier. From
the repository root, use the original clean L3 campaign and a fresh external
output folder.

```powershell
$env:PYTHONPATH = 'src'
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py verify-f2-jar --save-handoff --plan
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py verify-f2-jar --save-handoff --campaign C:\captures\forms-l3 --out C:\captures\f2-task-q
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py body-copy-f2-jar --out C:\captures\f2-task-q
```

The second command prepares the confirmed native URI in its own capped
restore. It then restores that state for Q1 so the handoff and window have
a separate ten-minute cap. The user completed Q1 in `ot756-task-q`.
The third command runs a fresh Q2 replay every time from `handoff.ppst` in
the same output folder. It needs no typed input and can finish quickly. The
console reports chunk progress, elapsed time, and the verified SHA-256 on
PASS. Each run rewrites `body-copy.json` with its UTC start and finish times
and refreshes the ledger. A failed or incomplete probe exits 2 with a
diagnostic in its receipt. [Evidence and limits](openwave-file-input.md#function-level-body-read)

### Q3 passive transport capture

```powershell
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py capture-q3-f2-jar --out C:\captures\f2-task-q --plan
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py capture-q3-f2-jar --out C:\captures\f2-task-q
```

The plan verifies the ROM anchors and, when given an output folder, checks
the saved handoff hash. It opens no emulator and writes no capture. The
capture command restores that handoff with disposable NOR backing and
observes stock instructions and RAM stores. The default window is 120 s
after restore. Use `--seconds` for a different cap up to 600 s.

`q3-transport.json` records site hit counts and time-ordered events with
PC, LR, task, epoch, tick, and decoded fields. It records the selected bearer
and overhead, SDU checks and SAR, transaction IDs and offset stores, refill
arguments, body offsets, and return counts when those sites run. A zero
hit count means the site was unobserved in the window. A window can complete
with zero body reads. Direct refill calls remain blocked until the live
inputs are documented. The L3 capture observes no network connection or
gateway.

**Confirmed (L3, passive).** The user ran the 120 s window from epoch
466,839 to 473,708. Task `0x1CBC` reached the staged POST handoff with
request handle `0x032FE7B8` and looked up bearer index 0, class 1. Both
lookup events had LR `0x03F1F08F`, from the ROM check for SMS
connectionless eligibility. All other monitored sites had zero hits.
**Unknown (L3).** A live bearer and a native transport trace are needed
to correlate the negotiated peer limit and SAR, the send latch, the
transaction `+0x54` initialization and advances, and the actual refill
arguments with gateway traffic. The ROM zero store at `0x03F609AE`
was outside the observed path. No network connection or gateway was observed.

The [Kannel WAP upload lab](../../../examples/ot756-wap-lab/README.md)
defines the live-bearer controls, packet capture, and origin SHA-256 check.
