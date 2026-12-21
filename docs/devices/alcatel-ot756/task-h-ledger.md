# L3 Task H receive ledger

L3 uses runtime-default instruction epochs and stock NOR timing. H1, H2, H3 and the retained C7 baseline each started from a copy of the finished CTL.MID checkpoint. The provider harness set the session directory directly and submitted Name and Body with no Type header.

| Control | Assessment | Result |
| --- | --- | --- |
| L3 H0a, host routing | Confirmed in code and tests | The default switch is true. Normal `.jar` sends enter the native Java workflow. The four document suffixes or an explicit API document name select HTML import. |
| L3 H0b, 305-byte row comparison | Confirmed fields, inferred tail origin | Offset 27 is the staging flag byte. Offsets 39–44 are the filename-field tail. Clock, file ID, filename and payload match. |
| L3 H0c, 644-byte Hello fixture | Confirmed offline, then accepted in H2 | ZIP integrity passed. The original standalone suite checks accepted the manifest and returned 0 at `0x03B02978`. |
| L3 H1, `Hello.XHTML` | Confirmed | 3,712 NOR operations, zero collection, 390.393 s. Cold matched 644 bytes and ID `0x80000677`. Both monitored Java entries had zero visits. |
| L3 H2, `Hello.jar` | Confirmed in the running firmware | Selector 40 returned 1, acceptance was 1, and provider status was `0x20`. `/UD/INBOX/Hello.JAR` became `/UD/JAVA/017E1E50.JAR`. Native `0x5318` reached JBlend and success event `0x86` reported app 3. The installer returned about 13 s after send. `0x03EC6FC0` had zero visits. |
| L3 H2, final cold state | Unknown after drain | At cutoff, 13 jobs remained queued. The cold bank still held the exact staged Inbox file. Confirm final path, bytes and catalogue after a separate settled continuation. |
| L3 H3, same GulosTale payload | Confirmed | Cold NOR matched all 108,981 bytes at `/UD/HTML/FX.XHTML` and ID `0x80000677`. H3 used 117,911 operations in 4,854.795 s. There were 62,359 outside collection, 2,214 fewer than C7. Both routes spent 55,552 operations in two collection passes. H3 recorded zero provider and Java visits. |

## H0 offline evidence

- **L3 H0a.** `DOCUMENT_IMPORT_DEFAULT = True` in `src/ot756/file_transfer.py` feeds the CLI default and `run_windowed` in `src/ot756/session.py`. The dashboard launch setting also defaults to enabled. The shared chooser calls `backend.request(path)`. `prepare_file` uses a document only for an explicit `document_name` or one of XHTML, WML, WMLC and WMLSC. A normally selected JAR uses category 28/media 36. After native verification and flush the bridge calls `0x03B025BC`. Tests cover the default and override, the chooser delivering a JAR path, explicit document import and Java staging through callback admission. This was a host code and test check.
- **L3 H0b.** [Record bytes and writers](openwave-jar-guest-save.md#phase-7-typed-direct-create). Scratch reuse is the simpler explanation for the tail values. A passive write trace at the create and move scratch buffers would settle each byte's prior origin.
- **L3 H0c.** The retained Phase 7 source has SHA-256 `4b5377b46e1cfd0638dbf758cc972bf8108efb4f8fa7695aa51a38cf6f299678`. Manifest entries are `MIDlet-1: H,,H`, `MIDlet-Name: H`, `MIDlet-Vendor: H`, `MIDlet-Version: 1.0`, `MicroEdition-Configuration: CLDC-1.0`, and `MicroEdition-Profile: MIDP-2.0`. The entry `H.class` is present.
- **L3 H0c prediction.** `0x03B0264E` opens the standalone JAR, parses through `0x03B0102A` and reads the name and vendor through `0x03B00F80`. The mode-0, JAR-only property check at `0x02F2CB48` finds `MIDlet-1` and checks the CLDC/MIDP values. Admission was expected with an idle Java service and a free slot. Browser OTA statuses 5–8 describe descriptor mismatch, parse failure, missing required properties or compatibility refusal on a separate path. Provider selector 40 receives an acceptance boolean and the underlying suite check has its own signed status. H2 observed status 0, with no property failure.

## Reproduction

Use the original image in `OT756_FIRMWARE` and set `PYTHONPATH=src`. Keep the 644-byte input, checkpoints, their sibling profiles, and output outside commits. A file named Hello.jar can contain different bytes. Use the retained Phase 7 `source.jar` or a matching copy.

```text
python scripts/ot756_campaign/task_h.py H1 MIDI_L3/finished.ppst H1_OUT --hello PHASE7_HELLO_HTML_L3/source.jar --plan
python scripts/ot756_campaign/task_h.py H1 MIDI_L3/finished.ppst H1_OUT --hello PHASE7_HELLO_HTML_L3/source.jar --run
python scripts/ot756_campaign/task_h.py H2 MIDI_L3/finished.ppst H2_OUT --hello PHASE7_HELLO_HTML_L3/source.jar --run
```

H1 and H2 also accept the finished C2 checkpoint. Use CTL.MID to match the direct run's starting state. Replace `--run` with `--resume` to continue a capped case from the same inputs and output directory. The scripts emit heartbeats every 60 s. H2 ends by 120 s after the notification send or after the installer returns and the provider callback unwinds, whichever comes first.

L3 H1 receipt SHA-256 `c91a94f4974ec817c7d727162ce7b20e2dcc2c33ec586090a8f0951131ac77a9`. L3 H2 receipt SHA-256 `56bb85838c9ed3ac4f31281426c382e1b792ff8a5b3a974aac6c8db44d162077`. The H2 receipt's early name-length probe sampled before its load. The following native branch and acceptance establish the nonzero length. The published script samples after the load.

L3 validation used the external image. 255 focused tests passed with zero skips. The initial missing-Pygame setup was resolved with the installed regression environment. H1 and H2 ran to their stated endpoints. A resumed H2 segment independently reproduced the move, notification, success event and cold Inbox observation.

## Run the full GulosTale comparison

Use finished CTL.MID and its sibling profile, plus the settled C7 receipt and its matching final NOR backing. In the retained campaign the final backing is `C7/resume-1.nv`. The script extracts the original 108,981-byte archive directly from the supported firmware image.

```powershell
$env:PYTHONPATH = 'src'
python scripts/ot756_campaign/task_h_large.py MIDI_L3/finished.ppst C7/results.json C7/resume-1.nv H3_OUT --plan
python scripts/ot756_campaign/task_h_large.py MIDI_L3/finished.ppst C7/results.json C7/resume-1.nv H3_OUT --run
```

`--plan` checks the start state and cold C7 evidence offline. Use a fresh output path for `--run`. The runner saves the machine and bridge continuation together and emits a heartbeat every 60 s. To continue after a cap or interruption, keep that output directory and change `--run` to `--resume`. The default segment budget is 7,200 wall seconds. Use `--seconds` for shorter segments.

The completed run writes `comparison.md` and `results.json` in the output directory. They compare cold bytes, native IDs, total NOR work, operations per collection pass, work outside collection and the difference from C7. Use `--compare` with the same paths to rebuild these reports offline from `completed.json` and its cold NOR backing.

The user-run H3 receipt `H3/results.json` has SHA-256 `5de48bf94e1f5941ec4702c81eff7963c9c40b3cb7a00abe28d4e0377fc38721`. Its `bridge-0.nv` backing has SHA-256 `c5fa7c07122724c32bbf53c4669cb0f390346bec014585303d1996f7dedd02e7`. An offline rebuild from copies of the retained inputs reopened both NOR backings and reproduced the Markdown and JSON reports byte for byte. [GulosTale findings](openwave-jar-guest-save.md#gulostale-cold-nor-comparison).
