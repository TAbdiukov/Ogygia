# OT-756 direct typing

**Emulation → Direct typing** sends committed host text through the native
number, SMS and Openwave address editors. Enable it in the window or set
`allow_any_input=true` as a host preference. Focus the desired editor first.
Numpad digits use the selected Phone or Original arrangement. Arrows, OK,
Backspace/C and the on-screen keypad remain handset contacts.

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --host-set allow_any_input=true
```

Normal text arrives as SDL `TEXTINPUT`. The verified native wide editor accepts
printable BMP characters. Number modes keep the native ASCII repertoire.
Unsupported focus, control characters, surrogates and non-BMP text are refused.

## Original code and execution boundary

The supported image is the 16 MiB TH4 KT18EK00 full dump identified in the
[firmware validation record](validation.md). The original routines are commit
`0x03E60E76`, insert `0x03E62D4E` and redraw `0x03DF4A24`. Insertion takes the
widget ID, byte length and encoded bytes. The leading `0x80` selects big-endian
16-bit characters. Discovery verifies the native controller, focused widget,
visibility, bindings, mode and allocations for the supported group-5 editor.

The GUI task joins its successful receive at `0x0001B930` after releasing
the native gate. The code checks its Thumb/SVC context, task-owned stack,
live 32-byte receive frame and separate 12-byte output. The copied receive
routine maps native `[0x0001B838, 0x0001B960)` to raw
`[0x00FDAD94, 0x00FDAEBC)`. The editor calls use the verified upper-ROM mapping.

The host adapter supplies an eight-byte argument frame and requires 4,096
downward bytes for the actual editor chain. The guest owns allocation, text
insertion, cursor, layout, rendering and IRQ service. Each character uses
commit, insert, commit and redraw. The adapter checks the actual returns and
restores the interrupted CPU, ARM banks, CP15 and original receive objects.
The stack allowance is an emulator guard policy.

## Lifecycle and limits

The queue holds up to 256 characters. Physical input, focus or menu loss,
disable, save, reboot and load discard unconsumed host text. Saving refuses an
active native call. Disposing an unfinished session makes it nonresumable.
Completed edits survive as ordinary guest RAM. Host typing queues and hook
handles stay outside the save-state graph.

<a id="focused-validation-and-partial-native166-result"></a>
<a id="native168-completed-basic-number-insertion"></a>
<a id="enabling-and-reproducing"></a>
<a id="focused-validation-after168"></a>
<a id="native177-idle-number-field-and-native178-ordinary-sms-text"></a>
<a id="reproducing-the-four-reviewed-legs"></a>

## Verified native fields

| Field | Native result |
| --- | --- |
| Basic number editor, view 93, widget 109, mode 9 | Inserting `200` changes `1` to `1200`. A separate idle-field continuation changes `1200` to `12003`. Each unchanged equal-budget control retains its original text. |
| SMS composer, view 236, widget 109, mode 5 | Inserting `A` and `Ж` yields native bytes `80 00 41 04 16` with byte count 5 and cursor 2. The native display agrees with the buffer. The control stays blank. |
| Openwave Enter address, view 346, widget 109, mode 5 | The native editor appends `example.invalid` to `http://`, yielding `http://example.invalid`, 45 native bytes and cursor 22. The control retains the prefix and cursor 7. |
| Openwave Go To URL, view 481, widget 109, mode 5 | Native lowercase mode preserves the exact ROM and C2 URLs, including their uppercase path characters. The confirmed text reaches the stock form's scheme check. [Go To URL evidence](openwave-jar-guest-save.md#active-wap-go-to-url-form-retry). |

The number, SMS and Enter address checks use paired native continuations
with original editor calls, IRQs and renderer output. The complete CPU and
receive objects are restored after each accepted call. General Unicode and
arbitrary editor classes remain outside the verified routes.

## Idle GUI availability and native timer-assisted wake

<a id="native-wake-allocation-and-actual-delivery"></a>

A blocked GUI can wake through its original one-shot timer when host text is
queued and the native blocked wait chain is intact. The adapter borrows a
separate task-owned 512-byte workspace to call
`0x03E38BD8(1, 3, 0, 1, 3)`. The firmware converts the delay to three frame
counts, allocates a 24-byte packet and delivers it to service `0x6000`.
The adapter waits for the actual producer return and restores the worker's
context before the GUI edits. The delivered timer ID must remain unmatched
to the three native animation receipts. A collision stays diagnostic.

## Waking the URL editor after clearing the prefix

The actual **WAP → Enter address** dialog is the native wide editor.
Once the prefix is cleared with the handset's Back control, the GUI can
block while the NOR worker scans settings. For a verified view 346 and
widget 109, the adapter may book the same native one-shot timer at NOR read
return `0x00013AAE`. It checks the mapped wrapper, caller, task stack,
saved continuation, idle flash transaction and blocked GUI receive. The
guest timer and scheduler deliver the wake.

On the unoptimized guest with original Russian and Scarlet settings and
the local test SIM, separate headless runs committed all 9 characters of
`device:mt` and all 13 characters of `device:status` to the native address
confirmation routine. These runs verified text delivery and confirmation.
Separate native probes verify document dispatch and handoff. The rendered
pages remain unverified. The cleared-editor source archive has SHA-256
`e0465f6718a794536f1dc74b59159a6aaad5e8f96f00ba3ef7e1ebc930d87ad6`.
[Memorial page evidence](openwave-mike-tyler.md)

<a id="native211-actual-url-form-and-paired205-direct-typing"></a>
<a id="reproduction-and-evidence"></a>

The native WAP menu selection 3 opens **Enter address** and selection 1
opens Bookmarks. Allow native startup callbacks and previous queued keys to
finish before selecting the address entry. The focused field has the native
`http://` prefix, cursor 7 and capacity 245. [Openwave local URL routes](openwave-file-access.md#short-factory-urls)

## Browser HTML toolkit queue: controlled validation

<a id="preserved-setup-errors-and-revised-native-fixture"></a>
<a id="preserved-route-and-initialization-diagnostics"></a>

HTML toolkit text fields use a separate guarded event queue. The producer
`0x03EC2710` accepts event 2 and a packed UTF-8 character. The native worker
dispatches it through `0x03F02674` and owns insertion and rendering.
The host verifies the active browser, focused DOM input, native heap owners,
text class `0x03FBF238` and original callback for modes 0 through 4.
It keeps one outstanding character until native progress. An accepted
event remains in the guest when host typing is cancelled or detached.
The receive hook checks that the current editor can accept the pending
character before stopping the CPU. A temporarily unbound field, a pinned
allocation, or busy dispatch leaves the original receive running. The adapter
checks ownership again before borrowing the CPU and its task's stack.
The active document index at `0x033952E0` is a halfword. The Openwave
event consumer at `0x03EC266E` and its document consumers read two bytes.
On a retained Go To URL form, the four bytes there were `01 00 01 00`.
Reading the adjacent state as part of the index hid the focused input.
The corrected probe recognized the inline `http://` field and posted `f`
through the native queue. The idle browser did not consume it during the
short check. A handset Right contact made it consume `f` and also inserted
a space, so that sequence did not establish exact inline typing. The
native wide editor uses a different input path.

## Regression coverage

Checks cover native ownership, wake admission, original-code guards, CPU
restoration and SDL handoff. [Text wake tests](../../../tests/test_ot756_text_wake.py) · [Text targets](../../../tests/test_ot756_text_targets.py) · [OT-756 firmware validation](validation.md)
