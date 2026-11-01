# Passive AFE startup configuration

**CONFIRMED raw:** unlocked `080D8D1A..080D8D9A` uses halfword accesses to
initialize `80400000/0C/14/18/20/24` and `80500100/104/108/10C/110/200/204/208`.
It writes `7FFF` to `80400040`, then zero to44 following coefficients at four-byte
spacing through `804000F0`. Helper `081843B8` writes `40@80500104` and
`80@8040000C`. Supporting original reference C `sub_D8C8C` is at lines235482ff;
`sub_184670` is at416212ff. Raw widths/values take precedence over guessed types.

The [manufacturer register definitions, sections6.2 and9.2.6–7](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=247)
corroborate passive configuration separately from operation enables. Voice/audio
starts generate periodic interrupts. The equalizer coefficients are write-only.
Analog power and AGC controls also require behavior beyond retaining a setting.
Those starts are intentionally unsupported. Zero resets are used only where
documented; `80500108` has a nonzero reset field and requires its native write
before model readback. `80500004` revision/identity is not implemented.

`AFEConfiguration` is a standalone helper; it returns `None`/`False` for unowned
addresses so the board can diagnose them. Owned accesses require exact16-bit
width and the narrow native startup values. Configuration reads retain accepted
values, while coefficient reads trap. No audio samples, interrupt, calibration
result, ready state or identity value is supplied. This records supporting
evidence and independently checked behavior; machine wiring and actual native
startup acceptance are separate steps.
