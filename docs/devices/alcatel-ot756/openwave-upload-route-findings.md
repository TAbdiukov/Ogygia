# OT-756 Openwave form upload findings

For setup and a working XHTML form, see [Upload a stored file](handset-file-upload.md).

## 1. Question and short answer

Can stock Openwave `6.2.2.6.i.1.110` on TH42V-3EALRU1 attach a file already
stored on the handset to a form submission? **Confirmed in L3.** On this
outbound leg, Openwave reads a guest file and attaches its exact bytes to a
WAP multipart POST. The loopback receiver saved both `F0.XHTML` and the
factory GulosTale JAR byte for byte and Openwave displayed both replies.
**Confirmed.** The earlier JAR guest-save study used a harness-supplied
filesystem destination such as `GULOSAVE.BIN` to make a guest-local copy.
**Unknown.** A stock initiator for the earlier local copy and upload
delivery from a physical handset remain open.
[F2 results](openwave-forms-l3.md#f2-factory-jar-result) ·
[JAR guest-save findings](jar-guest-save-findings.md) ·
[Native U3 delivery](bearer-adapter-results.md#u3-full-jar-delivery)

The OT-715 findings compare the OT-756 multipart staging evidence with the
OT-715's loopback WML and urlencoded form delivery.
[Cross-device table](../alcatel-ot715/wap-transport-findings.md#4-cross-device-table)

The verified image SHA-256 is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
**Confirmed** denotes a retained observation or an addressed ROM finding.
**Inferred** denotes an expectation based on those findings. **Unknown**
denotes an open question, including steps marked **Unobserved**.

## 2. Mechanism from field to session sender

1. **Confirmed in L3.** F2 supplies a named file field `f`, a Submit control,
   and a POST with `enctype="multipart/form-data"` to
   `http://example.invalid/upload/`. The production of entity bytes was
   observed at the browser boundary with this reserved fixture URL.
   [F2 markup](../../../fixtures/openwave-forms/F2.XHTML) ·
   [Clean campaign](openwave-forms-l3.md#clean-campaign-results)
2. **Confirmed in ROM and L3.** The compiler shares the HTML and XHTML-MP
   form path (`0x03EB4B50`). The classifier at `0x03F3FFC8` reads `type`
   and selects kind `0x24` for `file` at `0x03F400AE`. Layout at
   `0x03F5A73A` builds a text element and a companion button. The button
   calls `0x03E75124` from `0x03EB959A`. The hook is a single `bx lr`, and
   the F2 trace returned to the form without a chooser.
   [Classifier and focus](openwave-file-input.md#k2-input-type-decoding) ·
   [Native trace](openwave-forms-l3.md#native-call-traces)
3. **Confirmed in ROM and L3.** The native editor accepted
   `file:/UD/HTML/F0.XHTML` and, in a separate F2 replay,
   `file:/UD/JAVA/A5173381.JAR`. The collector at `0x03F2AD10` marks a file
   value `f`. The builder at `0x03F48104` decodes the value at `0x03F48134`
   and calls loader `0x03EF121C` from `0x03F481FA`. Resolver `0x03EF12CC`
   passes the suffix after `file:` to the native lookup. The single-slash
   form takes the absolute branch at `0x03F1F356`. Lookup requires usable
   MIME and a readable `body` member, using sidecar or directory lookup
   (`0x03F1F4C8`, `0x03F1F8AC`) and reader `0x03EBC364`.
   [Field collection and submission](openwave-file-input.md#k4-submission-and-transport-boundary) ·
   [Local lookup](openwave-file-input.md#transport-headers-and-attachable-set)
4. **Confirmed in ROM and L3.** The builder at `0x03F4821A` appends the
   loader's MIME and exact bytes with the field name and filename basename.
   It skips an empty file value at `0x03F481E4`. A failed nonempty load
   aborts the build at `0x03EEC2CC`. Finalizer `0x03ED2DB0` uses binary
   serializer `0x03F3C3CC` for `application/vnd.wap.multipart.form-data`.
   The entity starts with a part count, then header and data lengths for
   each part as WSP uintvars. The part's Content-Type precedes the rest of
   its headers and then its data bytes. The staged descriptor at
   `0x03F57946` keeps the entity at `+0x14`.
   [Multipart builder](openwave-file-input.md#k4-submission-and-transport-boundary) ·
   [F2 factory JAR](openwave-forms-l3.md#f2-factory-jar-result)
5. **Confirmed in ROM and L3.** The call at `0x03EF0CD2` hands off the
   request to `0x03F11044`. R0 still carries the request handle. The separate
   POST body handle at `[SP]` points to a zero-length allocation. The ROM
   path through `0x03ED54C0` and `0x03F42170` queues both handles.
   [Handoff and queue](openwave-file-input.md#transport-headers-and-attachable-set)
6. **Confirmed in ROM.** The connection-oriented branch goes through
   `0x03F42792 → 0x03F159D0 → 0x03F15400 → 0x03F1B1E0`. It queries the
   retained entity at `0x03F1B244` and uses `0x03ED56E8 → 0x03EF1F00` for
   body reads. The connectionless branch at `0x03F42744` builds its POST
   from the explicit buffer, which was empty in F2. **Inferred.** A
   factory-profile GPRS POST would choose the session branch once a
   bearer opens. The checkpoint's connectionless flag was clear, and Q3
   returned class 1 at the SMS eligibility check for class 4 or 8.
   [Session selection](openwave-file-input.md#session-mode-and-size-limits) ·
   [Passive Q3](openwave-forms-l3.md#q3-passive-transport-capture)

## 3. Evidence table

| Claim | Label | Evidence (commit, fixture, address) |
| --- | --- | --- |
| The named file input selects kind `0x24`. Its companion button returns without a chooser. | Confirmed | `53ba2457`, `253090cc`, F2. Classifier `0x03F400AE`, layout `0x03F5A73A`, picker `0x03E75124`. |
| A readable absolute `file:` URI supplies the body and MIME to the binary multipart builder. | Confirmed | `53ba2457`, `d0fd6475`, F2. Loader `0x03EF121C`, absolute branch `0x03F1F356`, append `0x03F4821A`, serializer `0x03F3C3CC`. |
| F2 attached all 783 bytes of `F0.XHTML` as `text/html` in an 828-byte entity. | Confirmed | `e2898833`, F2 and F0. Loader `0x03EF121C`, staging `0x03F57946`. |
| F2 attached the entire 108,981-byte factory JAR in a 109,046-byte entity, with zero monitored Java import hits through handoff. | Confirmed | `fc81a03a`, F2 and `A5173381.JAR`. Field `f`, filename `A5173381.JAR`, `application/java-archive`, data offset 65. Append `0x03F4821A`, handoff `0x03F11044`. Part SHA-256 `b0336b6443442648daa9a55488d4179abb2af5ac189e9edd3a99715e9262d2aa`. |
| F3's unknown input type and F6's default POST encoding included the typed URI as a field value. F7 appended it to the local GET URL and returned error 33. | Confirmed | `e2898833`, `471decb2`, F3/F6/F7. Ordinary part `0x03F48234`, URLencoded builder `0x03F48268`, GET resolver `0x03EF12CC`. |
| The staged entity and the explicit empty POST buffer are separate. Q1 observed a handle and length read, with zero payload reads in its window. | Confirmed | `fc81a03a`, `129c42aa`, Q1 F2 JAR. Descriptor `+0x14` at `0x03F57946`, handoff `0x03F11044`, Q1 reads at `0x03ECBD74` and `0x03ECBD7A`. |
| The session sender can request retained body ranges. The connectionless POST builder uses the explicit buffer. | Confirmed | `cf7710bc`, `e47acc00`, F2 path in ROM. Session query `0x03F1B244`, reader `0x03EF1F00`, connectionless builder `0x03F13374`. |
| Factory proxy records specify port 9201, forced WTP SAR and group size 3. F2's Server SDU Size proposal is 309,248 bytes for the outgoing PDU. | Confirmed | `e47acc00`, ROM record keys `0x03336D1D–0x03336F69` and retained F2 RAM. WSP proposal `0x03F140CC`, ConnectReply update `0x03F13564`. |
| Q2 copied the exact staged entity in 76 reads and returned zero on a separate EOF read. | Confirmed | `93631d4a`, `129c42aa`, harness-driven Q2 F2 JAR. Reader `0x03EF1F00`, copy `0x03EF1F86`. Staged and copied entity SHA-256 `ac385de13eab744364596010eaf8b88410f5607b0aca8755102401a3fdfeda8f`. |
| Q3 observed the POST handoff and lookup of bearer index 0, class 1. Both POST senders, the refill sites and the body reader had zero hits in that passive window. | Confirmed | `129c42aa`, Q3 F2 JAR. `0x03F11044`, lookup `0x03F12260`, return `0x03F12268`, caller LR `0x03F1F08F`. [Task Q evidence](openwave-forms-l3.md#q3-passive-transport-capture) |
| Named PUT and the emulator's typed bridge both stored archive bytes under an `.XHTML` name. | Confirmed | `839585c2`, `66ea8be7`, C2/C7 and H3. C2 stored 305 bytes at `/UD/HTML/FX.XHTML`. C7/H3 each preserved all 108,981 GulosTale bytes through cold NOR reopen. Named open `0x02EF511A`, provider end `0x02EF5528`. [Guest-save comparison](jar-guest-save-findings.md#4-closed-routes-and-remaining-evidence) |
| The factory profile used connection-oriented WSP over the virtual bearer. | Confirmed | U3 at `e4a17abb` reached `0x03F42792` and transmitted the multipart request through WTP SAR. The clear connectionless selector and class 1 lookup fall outside the SMS check at `0x03F1F08E`. |
| Fresh U3 delivered the exact staged JAR entity and displayed the reply. | Confirmed | `e4a17abb`, F2 JAR at TID `0x03BD`, PSNs 0–80 and 27 group ACKs. Native method Reply at `0x03F1549E`. [U3 delivery](bearer-adapter-results.md#u3-full-jar-delivery) |
| Multipart delivery from a physical handset and HTTP translation to a separate origin. | Unknown | U2 and U3 exercised the terminal receiver on loopback. [Delivery scope](#7-delivery-status) |
| A native HTTP-direct POST path for this browser. | Unknown | `e47acc00`, F2. Both identified branches build WSP for the `http:` action. Strings near `0x03B1DE50` have no established link from browser profile selection to a request formatter and body send. |

## 4. Attachable file types

The confirmed types arrived in the loopback receiver. The inferred cases follow
from the ROM loader's requirement for a readable `body` member with MIME, the
document suffix shortcuts at `0x0001D9F8–0x0001DA32`, and the media map at
`0x03F7B680`. Sidecar metadata can supply its own MIME. A successful local
read or OBEX receive is evidence about that operation alone.
[Attachable set and lookup prerequisites](openwave-file-input.md#transport-headers-and-attachable-set)

| Type and ordinary location | Label | Form part evidence or expectation |
| --- | --- | --- |
| `.XHTML` in `/UD/HTML` | Confirmed | F2 delivered `F0.XHTML` as `text/html` over loopback. |
| `.WML` in `/UD/HTML` | Inferred | `text/vnd.wap.wml` from the suffix shortcut. |
| `.WMLC` in `/UD/HTML` | Inferred | `application/vnd.wap.wmlc` from the suffix shortcut. |
| `.WMLSC` in `/UD/HTML` | Inferred | `application/vnd.wap.wmlscriptc` from the suffix shortcut. |
| `.JAR` in `/UD/JAVA` | Confirmed | F2 delivered `A5173381.JAR` as `application/java-archive` over loopback. |
| Standalone `.JAD` in `/UD/JAVA` | Inferred | Ordinary lookup expects key `jad` at `0x0001D94C`. The retained `HEXCHECK.JAD` lookup failed. Media 35 can supply `text/vnd.sun.j2me.app-descriptor` if metadata selects it. A same-stem JAR can win the lookup. |
| `.JPG` in `/UD/PHO` | Inferred | `image/jpeg`. A prior local read supports the MIME mapping. |
| `.GIF` in `/UD/PHO` | Inferred | `image/gif`. A prior local read supports the MIME mapping. |
| `.PNG` in `/UD/PHO` | Inferred | `image/png`. A prior local read supports the MIME mapping. |
| `.BMP` in `/UD/PHO` | Inferred | `image/bmp` from the media map. |
| `.WBP` in `/UD/PHO` | Inferred | `image/vnd.wap.wbmp` from the media map. |
| `.JPA` in `/UD/PHO` | Inferred | Media 24 lacks a MIME row for the ordinary fallback. |
| `.PIC` in `/UD/PHO` | Inferred | Media 8 lacks a MIME row for the ordinary fallback. |
| `.ANI` in `/UD/PHO` | Inferred | Media 21 lacks a MIME row for the ordinary fallback. |
| `.MID` in `/UD/SOUND` or typed in `/UD/INBOX` | Inferred | `audio/midi` or `audio/sp-midi` for the sound mapping. A prior `MIDICTRL.MID` read supports `audio/midi` for typed Inbox MIDI. |
| `.IMY` in `/UD/SOUND` | Inferred | `audio/iMelody` from the media map. |
| `.AMR` in `/UD/SOUND` | Inferred | `audio/AMR` from the media map. |
| `.MP3` in `/UD/SOUND` | Inferred | `audio/mp3` from the media map. |
| `.WAV` in `/UD/SOUND` | Inferred | `audio/wav` from the media map. |
| `.SEQ` in `/UD/SOUND` | Inferred | Media 1 lacks a MIME row for the ordinary fallback. |
| Ordinary `.BIN` in `/UD/INBOX` | Inferred | An unmapped file cannot supply MIME through ordinary lookup. `JARTEST.BIN` failed browser lookup despite exact native filesystem readback. The first failed gate is unknown. |

## 5. Size and session limits

**Confirmed in ROM and retained F2.** The send buffer defaults to 1,450
bytes (`0x03F5FD5C`, word at `0x03F5FDA8`). Usable space subtracts bearer
overhead and four bytes. The Server SDU Size proposal is 309,248 bytes
(`0x03F140CC`). ConnectReply can replace the proposal (`0x03F13564`).
The check at `0x03F1B270` counts the entity and WSP prefix together.
[Task P limits](openwave-file-input.md#session-mode-and-size-limits)

| Sizes accepted | Sizes refused | Sizes unknown |
| --- | --- | --- |
| **Confirmed, loopback delivery.** 783-byte XHTML part in an 828-byte entity, and 108,981-byte JAR part in a 109,046-byte entity. The latter used a 109,141-byte WSP request and 27 group ACKs. [U3 delivery](bearer-adapter-results.md#u3-full-jar-delivery) | | |
| **Confirmed, U4 with virtual arena.** A 308,970-byte installed JAR delivered intact in a 309,037-byte entity with the opt-in 1 MiB Openwave arena. The 309,132-byte WSP request fit the negotiated Server SDU by 116 bytes. [U4 delivery](bearer-adapter-results.md#u4-installed-jar-delivery) | **Confirmed, U4 with stock heap.** The separate 309,037-byte multipart allocation failed at `0x03ECBF2C` before WSP handoff. [Stock heap evidence](speed-ledger.md#u4-slot-3-native-runs) | |
| | **Confirmed, ROM.** A PDU above the session limit is refused. With SAR off, a PDU above the usable send buffer is refused at `0x03F1B27C`. Even a 1,450-byte entity exceeds usable space at the default buffer. The initial refusal emits `0xA0` and returns `0x2002` at `0x03F1B28E–0x03F1B2B8`. | |
| **Confirmed, session sizing.** U2 sent its 828-byte entity in one Invoke. U3 sent a 109,141-byte WSP request over SAR. | | |
| | | **Unknown.** Maximum body the browser can stage and deliver, behavior with a lower negotiated peer limit, and full per-call native refill offsets and returns. The positive-count refill preserves full offsets, and the zero-count append branch can narrow them at `0x03F15E1A`. |

The stock allocator analysis gives an optimistic 291,792-byte attachment
ceiling for the U4 serializer and envelope. The largest upload that works
from the fixed U4 seed is still unmeasured. [Stock heap research record](openwave-stock-heap.md)

## 6. Practical recipe

1. **Inferred on a handset.** Use a named OBEX PUT over the handset's IrDA
   File Transfer service. Select its FTP Target
   `F9EC7BC4-953C-11D2-984E-525400DC9E09`. With the returned Connection ID,
   use SETPATH into `User Data` then `HTML` from the root. PUT the leaf name
   `F0.XHTML` with the byte Length, omit Type to select by suffix, and send
   the bytes as Body and End-of-Body. This targets `/UD/HTML/F0.XHTML`.
   The named PUT witness starts at the native provider boundary, with the
   directory selected by the harness. The physical IrDA transaction is
   **Unobserved**. [Exact named PUT protocol and status codes](jar-guest-save-findings.md#c2-over-obex-file-transfer)
2. **Confirmed emulator alternative.** Select **Interfacing → Send file to
   phone… → All files** and choose an `.XHTML`-named input. The experimental
   HTML import is enabled by default and stores the bytes under `/UD/HTML`.
   A 262,144-byte ingress limit applies to this format. The cold comparisons
   used archive bytes under an `.XHTML` name, and the forms campaign used
   this bridge to import its exact XHTML fixtures.
   [Bridge and limits](file-transfer.md#experimental-html-documents) ·
   [Campaign preparation](openwave-forms-l3.md#preparation-and-resume-observations)
3. **Confirmed fixture markup.** Serve a page like F2 from the controlled
   fixture server. **Inferred handset setup.** With a working lab APN, use
   the handset's connection-oriented WAP profile with the controlled
   gateway address and UDP port 9201. Set the form `action` to the upload
   endpoint on the controlled origin, for example `http://origin.test/upload/`,
   and configure the controlled gateway to route it to that origin. This
   is the exact F2 staging fixture.

   ```html
   <html xmlns="http://www.w3.org/1999/xhtml"><head><title>Input probe</title></head>
   <body><form action="http://example.invalid/upload/" method="post" enctype="multipart/form-data"><p>
   File <input type="file" name="f" /><br /><input type="submit" value="Send" />
   </p></form></body></html>
   ```

   [F2 fixture](../../../fixtures/openwave-forms/F2.XHTML) ·
   [Controlled WAP receiver lab](../../../examples/ot756-wap-lab/README.md#run-the-controls-and-jar-test)
4. **Confirmed in L3, inferred on a handset.** Open the form. Edit the
   File text field, type `file:/UD/HTML/F0.XHTML` with one slash after
   `file:`, confirm the editor, and activate **Send**. For the factory
   archive control, type `file:/UD/JAVA/A5173381.JAR` in the same field.
   [Native F2 path replay](openwave-file-input.md#shared-resolver-with-wmlscript) ·
   [Factory JAR replay](openwave-forms-l3.md#f2-factory-jar-result)
5. **Inferred handset verification.** At the controlled receiver, correlate
   the submit with WSP/WTP traffic and compare the decoded attachment with
   the source bytes. The F2 entity hash applies to the reassembled WAP
   entity. Compare the attachment hash after any HTTP translation.
   [Origin receipt and byte comparison](../../../examples/ot756-wap-lab/README.md#verify-the-origin-receipt)

## 7. Delivery status

**Confirmed.** The retained connection-attempt LCD frame read “Идет
соединение GPRS...” (“Connecting via GPRS…”). The bearer lookup was the
last monitored event in the passive Q3 window, with zero sender hits.
[Connection-attempt display](openwave-file-input.md#session-mode-and-size-limits) ·
[Passive Q3](openwave-forms-l3.md#q3-passive-transport-capture)

- **Unknown — Unobserved.** A physical handset bearer, its negotiated Server
  SDU Size and SAR state, and the WSP POST and reply. A bidirectional capture from a
  fresh session on a controlled bearer can show Connect and ConnectReply,
  the accepted limit, WTP segment sequence and ACKs or aborts, and the
  reassembled entity for the small and factory JAR controls.
- **Unknown — Unobserved.** Gateway delivery and HTTP representation at the
  controlled origin. Compare the gateway's WAP entity with the staged
  entity, then correlate the origin receipt and compare the file length
  and SHA-256. The staged F2 part contains both the parameterized
  disposition and a redundant parameterless `form-data` entry. How a
  particular gateway handles them remains open.
- **Unknown — Unobserved.** The complete native body-reader offset and
  return trace, and behavior below the required peer limit. Correlate
  firmware probes with receiver captures for the accepted and refused
  size cases. Test any candidate native HTTP-direct profile for a device-side
  HTTP request line, headers, and body send before attributing HTTP to the
  handset.

The [Task S receiver and handset runbook](gateway-test-runbook.md) supplies the
controlled delivery fixture. The [Task T bearer study](bearer-adapter-design.md)
identifies the candidate loopback boundary. The
[remaining transport observations](openwave-file-input.md#remaining-transport-observations)
and the [receiver conformance procedure](../../../examples/ot756-wap-lab/README.md#interpret-the-result)
describe the evidence needed.

**Confirmed (GPRS follow-up).** The emulator established WSP and later rendered a WML deck fetched from a separate HTTP origin. [Browsing results](bearer-adapter-results.md#live-wml-browsing)

**Confirmed (Task U).** U2 delivered the exact F0 multipart entity. A
fresh U3 delivered the exact factory JAR over WTP SAR with zero retries.
Openwave displayed both receiver replies. [U2 follow-up](bearer-adapter-results.md#u2-post-connect-follow-up) · [U3 delivery](bearer-adapter-results.md#u3-full-jar-delivery)

## 8. Reproduction and limits

Use the external verified firmware, a development Python environment, and
retained checkpoints with their sibling profiles. The form commands select
L3 (`runtime-default` and stock NOR timing) internally. Start with the
campaign's `fixtures-ready.ppst` or `F2/loaded.ppst`. Q2 and Q3 specifically
reuse Task Q's staged `handoff.ppst` and matching receipt. The historical
clean preparation took about 66 minutes. The retained deferred-key wait
took about 285 seconds. This summary used static and retained evidence only.
[Checkpoint workflow](openwave-forms-l3.md#run-from-a-checkpoint) ·
[Timing and Task Q caps](speed-ledger.md#l3-task-q-ledger)

**Static classifier, picker, loader, builder, sender and size gates.**
The static audit checks the ROM anchors. For the profile snapshot values,
the Task P report also identifies the retained F2 `memory/03000000.bin`
words (`0x0331A2CC`, `0x0331A2F0`, `0x0331A3FC` for proxy settings and
`0x0331AB70 + 0x3C` for the SDU default).
[Static command](openwave-file-input.md#reproducing-the-static-checks) ·
[Profile and snapshot](openwave-file-input.md#session-mode-and-size-limits)

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:OGYGIA_PYTHON = 'C:\path\to\venv\Scripts\python.exe'
$env:PYTHONPATH = 'src'
python scripts/audit_ot756_openwave_forms.py
```

**Picker and XHTML attachment, form controls, and factory JAR attachment.**
The first command traces picker and path from `F2/loaded.ppst`. The launcher
uses the saved ready checkpoint when the original seed and campaign output
match, and reuses the completed receipts. `--optional` includes F6 and F7.
The JAR verifier uses a fresh output folder and stops at the POST entry.
[Trace](openwave-forms-l3.md#native-call-traces) ·
[Campaign and resume](openwave-forms-l3.md#run-from-a-checkpoint) ·
[Verifier](openwave-forms-l3.md#verify-the-factory-jar-in-f2)

```powershell
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py trace --out C:\captures\forms-l3 --case F2
scripts\ot756_campaign\run_forms_l3.bat C:\captures\retained\fixtures-imported.ppst C:\captures\forms-l3 --resume --optional
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py verify-f2-jar --campaign C:\captures\forms-l3 --firmware $env:OT756_FIRMWARE --out C:\captures\f2-jar
```

**Q1 handoff, Q2 body comparison and Q3 passive window.** Use the existing
Task Q output if it has a matching staged checkpoint. The `--plan`
commands are static. The Q1 monitor ended at its 2,000-epoch cap in 32.3
seconds, inside its 120-second wall limit. Q1 also has separate 600-second
restore caps for URI preparation and the handoff stage. Q2 ended at the
body comparison and EOF within its 600-second cap. Q3 stopped at its
120-second wall cap after 6,869 epochs in 120.006 seconds. Repeating Q2 or
Q3 replays the same staged checkpoint and replaces its receipt. These
probes describe replay from the saved input state. The historical Q3
command records its endpoint in the receipt. For a new run, also capture
an end checkpoint and record the stopping cap and resume command in the
speed ledger.
[Task Q commands](openwave-forms-l3.md#task-q-handoff-and-body-copy) ·
[Caps and stopping points](speed-ledger.md#l3-task-q-ledger)

```powershell
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py verify-f2-jar --save-handoff --plan
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py verify-f2-jar --save-handoff --campaign C:\captures\forms-l3 --out C:\captures\f2-task-q
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py body-copy-f2-jar --out C:\captures\f2-task-q
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py capture-q3-f2-jar --out C:\captures\f2-task-q --plan
& $env:OGYGIA_PYTHON scripts/audit_ot756_openwave_forms.py capture-q3-f2-jar --out C:\captures\f2-task-q
```

**Named PUT and cold bridge comparison.** For this separate ingress check,
start with the recorded finished L3 MIDI control checkpoint. Use retained
durable C2/C7 receipts when available. In the H3 command, `C7/` stands for
the retained case directory, such as `RECEIVE_OUT/C7/`. Resume the provider
campaign with the original inputs and `--resume`. Resume H3 with the same
paths and `--resume` in place of `--run`.
[Guest-save reproduction](jar-guest-save-findings.md#reproduction-and-limits) ·
[L3 seed](speed-ledger.md#resume-the-stock-control) ·
[H3 cap and resume](task-h-ledger.md#run-the-full-gulostale-comparison)

```powershell
python scripts/audit_ot756_provider_receive.py campaign MIDI_L3/finished.ppst RECEIVE_OUT --run --mode durable --include-large --include-java
python scripts/ot756_campaign/task_h_large.py MIDI_L3/finished.ppst C7/results.json C7/resume-1.nv H3_OUT --run
```

## 9. Conflicts found

| Topic | Existing accounts | Disposition |
| --- | --- | --- |
| Named PUT provider completion | The earlier receive-and-typing table says physical or provider-level completion is open. The later guest-save findings report C2 and C7 completion through the native provider with cold readback. [Earlier receive table](openwave-jar-guest-save.md#receive-and-response-typing) · [Later receive findings](jar-guest-save-findings.md#3-stock-named-put-routes) | **Confirmed.** The reports cover different evidence stages. L3 closed provider completion for those cases. Physical IrDA delivery remains unobserved. |
| Legacy fixture names | The original plan names `FP.XHTML`, `FU.XHTML` and `FXP.XHTML`. The L3 report uses the checked-in F-series bundle. [Original plan](../../../scripts/ot756_campaign/forms_predictions.md) · [Run fixtures](openwave-forms-l3.md#preparation-and-resume-observations) | **Confirmed.** These are proposed versus executed fixtures. The stale “Three cheapest observations” section is already absent from the file-input guide. Use F2 for the multipart trace and F6 for default encoding. |
| Small-body size | The transport forecast models a 783-byte **entity**. The campaign reports an 828-byte entity containing a 783-byte **part**. [Forecast](../../../scripts/ot756_campaign/transport_predictions.md) · [Campaign](openwave-forms-l3.md#clean-campaign-results) | **Confirmed.** These numbers are different measurements. The F2 observation uses 828 bytes at the entity boundary. |
| POST entry as the endpoint | The form verifier stops at the POST entry. The Q ledger has a later passive observation from the staged checkpoint. [F2 verifier](openwave-forms-l3.md#verify-the-factory-jar-in-f2) · [Q ledger](speed-ledger.md#l3-task-q-ledger) | **Confirmed.** The runs stop at different boundaries. Q3 reached the bearer lookup and its passive window left the sender unobserved. |

### Numbers cross-checked

- 783-byte XHTML part and 828-byte entity, 108,981-byte JAR part at offset
  65 and 109,046-byte entity, 76 Q2 reads plus EOF, and the separate part
  and entity SHA-256 values. [F2](openwave-forms-l3.md#f2-factory-jar-result) ·
  [Q2](openwave-file-input.md#function-level-body-read)
- Port 9201, SAR group size 3, 1,450-byte buffer, and 309,248-byte Server SDU
  Size proposal. [Session limits](openwave-file-input.md#session-mode-and-size-limits)
- 305-byte C2 archive, 108,981-byte C7/H3 archive, and 262,144-byte XHTML
  ingress limit. [Guest-save findings](jar-guest-save-findings.md#reproduction-and-limits)
- Q1's 2,000 epochs in 32.3 seconds and Q3's 6,869 epochs in 120.006 seconds.
  [Speed ledger](speed-ledger.md#l3-task-q-ledger)
- U3's 109,141-byte WSP request, PSNs 0–80, 27 group ACKs, zero retries,
  and 9,139.523-second wall time. [Native U3 ledger](speed-ledger.md#native-u3-full-jar-delivery)
