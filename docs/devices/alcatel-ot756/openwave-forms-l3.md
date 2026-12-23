# OT-756 Openwave L3 form campaign

- **Confirmed.** The source in `src/ot756`, the device guide and the earlier browser audits provide no OT-756 HTTP/WSP or packet-data bearer emulation. The native browser still builds and queues requests. The campaign observes `0x03F57946` and stops the attempt at `0x03F11044` if it reaches that entry. [Earlier transport check](openwave-jar-guest-save.md) · [Trace ABI](openwave-file-input.md#k4-submission-and-transport-boundary)
- **Confirmed.** L0 verified eight authored ASCII pages with exact SHA-256 values. All are stored as `.XHTML` so the typed bridge can import them into `/UD/HTML`. F5 retains HTML syntax, no DOCTYPE, the Windows-1251 declaration, external script tag and inline submit attribute. [Fixture hashes](../../../fixtures/openwave-forms/SHA256SUMS)
- **Inferred.** The L3 plan estimates 10,400–12,000 NOR operations for imports. The optimistic import calculation is 395 s. The earlier 167.568 s typed XHTML result gives 1,341 s for eight imports at that pace. The optimistic smoke estimate including hub entry, F0 and the F2 load is **785 s**, above the 600 s gate. [Typed bridge measurement](openwave-jar-guest-save.md)
- **Unknown.** Native form rendering, interaction and submission results are pending. Guest execution was deferred at the smoke gate. F7's URL may lose the query before local lookup. Compare the staged and local loader URLs.

| Order | Fixture | Question |
| --- | --- | --- |
| 1 | F0 | XHTML-MP baseline for text, password, checkbox, radio, hidden and submit |
| 2 | F2 | Minimal named file element and multipart POST |
| 3 | F3 | Same markup with the unknown type `zzz` |
| 4 | F4 | XHTML-MP upload form with two additional text fields |
| 5 | F5 | HTML 4 upload layout and Windows-1251 declaration |
| 6 | F6, optional | Default encoding when `enctype` is omitted |
| 7 | F7, optional | Local GET to `file:/UD/HTML/F0.XHTML` |

## Run from a settled Home checkpoint

Set `OT756_FIRMWARE` and pass a settled Home `.ppst` with its sibling profile JSON. The earlier settled `MIDI_L3/finished.ppst` is a candidate seed. Use a disposable output directory outside the seed directory. The launcher applies `--epoch-policy runtime-default` and stock NOR timing through the runner. [L3 seed and policy](speed-ledger.md)

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756.bin'
$env:OGYGIA_PYTHON = 'C:\path\to\venv\Scripts\python.exe'
scripts\ot756_campaign\run_forms_l3.bat C:\captures\MIDI_L3\finished.ppst C:\captures\forms-l3 --smoke
scripts\ot756_campaign\run_forms_l3.bat C:\captures\MIDI_L3\finished.ppst C:\captures\forms-l3
```

Use the same input and output to resume. `--prepare-only` stops at `fixtures-ready.ppst`. `--smoke` runs F0 and stops F2 after loading. A regular run resumes F2 and continues in order. `--optional` includes F6 and F7. Exit 2 reports a stall and writes the ledger. A later invocation skips the stalled case and can continue the remaining cases. Ctrl+C records a pause, with completed stages and the last safe bridge checkpoint retained.

## Reading results

- `preparation.json` keeps the hash-bound import journal. `fixtures-ready.ppst` holds the hub, with all eight files imported in one session. Each case restores from its own machine copy. The case cap is 480 s and the campaign cap is 5,400 s including preparation. A 60 s heartbeat reports elapsed time and NOR progress.
- Each case's `results.json` records the route, NOR operations and epochs, native focus witnesses, LCD frames and submission attempts. Soft-key crops carry labels that are still unrecognized. Any unexpected chooser is recorded in LCD frames for entry and category transcription. The probe types one harmless ASCII character and uses a fresh loaded state for the default submission.
- The request trace gives method code, URL, native header fields, exact body length and up to 256 body bytes in hex. `STAGED ONLY`, `NO TRACE` and `NETWORK ENTRY` identify which boundary was observed. The local F7 case reports native opens and the URL at lookup when available. The output `ledger.md` can be regenerated with `report --out`.
