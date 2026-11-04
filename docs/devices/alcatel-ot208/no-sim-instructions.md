# Use the OT-208 without a SIM

**Recommended for performance:** use the supported **unlocked ALNL1** firmware
without a SIM to avoid local test-card processing. Wait for
**Insert SIM / Plaats SIM**, with **Options / Opties** and **SOS**.
Tap and release **Enter (OK)** to open **Menu options / Menu-opties**, then use
the arrows and Enter to browse. **No code is required on this unlocked image.**
For English, follow [Change language](language-instructions.md).

The ordinary unlocked profiles already select the no-card startup policy.
For interactive use:

```powershell
.\.venv\Scripts\python.exe run.py --machine alcatel-ot208 C:\firmware\OT208_ALNL1_Unlocked --config profiles/ot208-unlocked-interactive.toml --window
```

**Phone → Start without SIM…**, immediately above **Change language…**, displays
the same short guide inside the shared window. Both guides only show text and
leave key presses and settings to the phone. Instructions are bundled in
[no-sim-guide.json](../../../devices/alcatel-ot208/no-sim-guide.json).

The [native warm Home/menu evidence](native-menu-settings.md) confirms the
no-SIM standby frame, released OK contact, native key callbacks and the rendered
menu. This establishes menu access for the supported ALNL1 image, not every
application or a general bypass code for other firmware. The locked image
retains its startup-logo support limit. No SIM implementation or startup policy
is changed by this guide.

The recommendation avoids the local card's native transaction/DMA workload;
it does not claim a measured speedup. The earlier [`*1` capture](native-star-one-transition.md)
establishes text in the number editor, not a required no-SIM startup code.

## Host-guide validation — 2026-11-04

The guide/shared-window/registry and cross-device window/input suites pass476
checks on an isolated snapshot containing only this change, and skip73 checks
requiring an unconfigured external OT-756 image. These are host regression
results, not a new firmware-menu execution. The wheel contains both exact guide
JSON files. Both dialogs were rendered and visually checked at488×437 with all
instructions and the Close button on screen, without desktop input automation.
