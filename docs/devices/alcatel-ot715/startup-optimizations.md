# OT-715 startup optimizations

**Emulation → Optimizations** stores a separate OT-715 preference. Missing
or empty preferences select **Optimized defaults on first startup only**.
An explicitly saved mode applies to windowed and headless launches.
`--startup-settings` overrides it for one session.

| Mode | Behavior |
| --- | --- |
| Original firmware defaults every startup | Restores the managed settings to the values in the supported KK188451 image. Applying this selection asks before rebooting. |
| No action | Leaves the guest settings to the original firmware. |
| Optimized defaults on first startup only | Applies the optimized values when the committed NOR is still at its baseline, including after an NVRAM reset. This is the default. |
| Optimized defaults every startup | Reapplies the optimized values at startup. Applying this selection asks before rebooting. |

Saved phone data remains in the normal NVRAM file. **No action** keeps any
settings saved previously. Original and optimized modes require writable
NVRAM. A session that opens existing read-only storage skips the selected
startup changes.

The terminal reports each change accepted by the native settings API.
The three input-mode records appear together as one change, for example
`Input mode (0x62c5-0x62c7): PinYin (0x000100) -> Latin (0x010000)`.

## Managed settings

| Native setting | Supplied image | Optimized |
| --- | --- | --- |
| Display language | Chinese S | English |
| Settings → Input mode | PinYin | Latin |
| Settings → Keypad lock | Automatic | Manual |
| Games → Keypad (Up / Down / Left / Right / Action) | 6 / 4 / 2 / 8 / 5 | 2 / 8 / 4 / 6 / 5 |
| WAP active profile | Profile 1 | Profile 1 |
| WAP Profile 1 bearer | GPRS/GSM | GPRS only |
| WAP Profile 1 homepage | `http://wap.monternet.com` | `http://gtrxac.fi/` when empty or still at the factory value |
| WAP Profile 1 gateway | `10.0.0.172:9201` | Virtual `127.0.0.1:9201` when empty or still at the factory value |

Manual keypad lock prevents automatic locking and keeps the manual lock
available. Games Sound follows the phone's saved setting. Select **Original** in
the Emulation numpad row for PC keys whose digits match the phone digits.

## Native evidence

The WAP preset retains custom homepage and gateway values and the four other
profiles. The Internet menu chooses the actual host gateway and independently
enables the connection. **Original firmware defaults every startup** restores
the managed Profile 1 fields to the factory values, including the carrier
homepage. APN, credentials and unrelated browser settings remain guest settings.
[Internet setup](README.md#internet) · [WAP startup evidence](wap-startup-validation.md)

The startup hook runs on the original UI task's stack at
`03DE0D28`, from boot caller `03DAD699`, before the firmware selects its
language. It reads the settings with `03C127C6`, submits changed values with
`03C12968`, and resumes the original language callback. The firmware owns
the NOR commits and subsequent settings reads. Startup applies the records
directly through those APIs, without sending phone keys.

The WAP fields use the original partial-record reader `03C127D0` and writer
`03C12990`, with the offset in R3. The active profile is one byte in `910A`.
Profile 1's GSM and GPRS availability bytes are at `910E+1` and `910E+13F`;
the profile stride is `1EF`. Its homepage occupies the first 100 bytes of `9108`.
Its gateway occupies the first 13 bytes of `910F`: count 2, then two big-endian
port/IPv4 pairs. These changes run before the native WAP worker loads its
profile caches, and the original filesystem commits them to NOR.

- Explicit language selection uses `622B = 01`. Record `6205` selects Chinese
  S (`90`) or English (`04`). [Native language evidence](ot715-native-settings-persistence.md)
- Input mode uses the one-byte records `62C5`, `62C6` and `62C7`. The
  native selector maps PinYin to `00 01 00` and Latin to `01 00 00`.
  Startup also calls `03DD99A6` to refresh the active input flag, as the
  native menu does when saving a changed selection.
- The automatic keypad-lock view uses `6277`. The native Settings entry
  showed Automatic selected at `01` and wrote Manual (`00`) after keypad input.
- The five native game key codes are stored in `B100`. The firmware loads
  them in direction order at `030DA119`. [Game input evidence](ot715-games-ui-progress.md)

The firmware-backed startup check applies the optimized values from reset
and opens a separate cold session with only the committed NOR file. The
original-default mode reads back the optimized bytes before restoring the
supplied image's values. The native Input mode menu shows Latin selected
after an optimized boot.

A separate NOR-only cold boot entered native Killer Expo and reproduced
Up, Down, Left and Right movement with physical digits 2, 8, 4 and 6.
Physical digit 5 fired a native projectile.
