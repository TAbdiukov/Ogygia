# OT-715 startup key resource 130D

Resource `130D` is one logical keypad-code byte. The supported compatibility
profile supplies `19` (hex), an existing entry in the original firmware key
table. This is a **TENTATIVE virtual-board choice**, not recovered factory
data. It does not hold, release or inject a key. Strict mode still stops when
the erased resource tail prevents the original lookup.

## Original consumers

The raw image establishes these widths and control flow:

| Executed address | Original operation |
| --- | --- |
| `03C0A576` | Call native tag13 convenience getter `03C2186E` with ID `130D` |
| `03C0A57A` | Load exactly one byte from the returned pointer |
| `03C0A57C` | Pass that byte to original matrix-query routine `03C0A9A4` |
| `03C0A584` | Store the real query result at `03080010` |
| `03C0A586` | Skip the held-key path unless the result equals one |
| `03C0A58A..594` | Get the same byte again, store it at `0308001D`, and call the native repeat/event scheduler |
| `03C0A5AC` | Query the configured key again while servicing the held-key state |
| `03C1CC32..38` | Another conditionally reached getter, byte load and call to the same matrix query |

The matrix query first opens original resource tag16, retrieves `1602`, closes
the handle and tests the original halfword. Its early-return condition is
preserved. It then searches the 25-byte original table at `03C46F7E`. The
selected entry's index is divided by five to obtain a sense line and a drive
line. The native code first drives all five lines high, reads `06000820`,
selects a line using the original five masks at `03C46F79`, waits through the
original delay routine and reads the sense register again. It returns one
only for the matching physical low contact, and restores the drive value.

Code `19` appears at table index four, which the native routine maps to drive
four, sense zero. The normal key-event path also treats `19` specially at
`03C0A91A` and `03C0A948`. Its interpretation as a startup/power key is an
**inference**; no host key name or keyboard binding is introduced here.
With no physical contact held, the original startup query returns zero and
skips the repeat/event scheduling branch. With the selected matrix contact
held, it returns one and reaches that original scheduling call. Other held
contacts do not manufacture a match.

## Bounds and guard policy

The existing exact-image, erased-tail and native-resource-descriptor guards
apply. Both getter and length calls validate the complete owned tag13 record,
the inspected native consumers and their literals, the complete matrix-query
routine and the original key/mask tables. The data has length one and remains
read-only in the synthetic resource region. No executable bytes, resource
return codes, task state or NOR contents are changed by this addition.

The original table search lacks a separate not-found check before using the
divided index to read its five-byte mask table. Once this synthetic resource
has been consumed, a guard at `03C0A9DE` verifies that the requested code is
one of the original valid entries before the search executes. All existing
valid key codes remain allowed; unused `FF` entries and an unknown code stop
before an out-of-range row. Live code, table and resource bytes are rechecked
there, including after the native getter has returned. The ordinary cached
last-key variable is allowed to change through native input handling.

## Validation

`tests/test_ot715_startup_key_resource.py` contains 21 external-firmware
tests: original getter and one-byte length; real contact/released/other-contact
scans; both native startup branches; original NOR immutability; modified code,
literals, key tables and synthetic data; invalid scan codes; and mutation
after lookup. Only the shared isolated fixture's RTOS mutex boundaries are
stand-ins. Resource lookup, table division, matrix MMIO, scan delay, native
branches and return values execute the external firmware instructions.
The pressed-key test stops at the original scheduler entry rather than
fabricating allocation or event completion. These tests skip when
`OT715_FIRMWARE` is absent.
