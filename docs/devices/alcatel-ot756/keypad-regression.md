# OT-756 host keypad verification

The shared phone window has a dedicated full-width **Call / End (alt)** row
and separate main Call and End contacts. The physical numpad uses the selected
Phone or Original layout. [Host controls](host-window.md) · [Native keypad](native-keypad.md)

<a id="full-repository-attempt"></a>
<a id="affected-case-repair-check"></a>

## Host-only keypad check

The SDL dummy-video and audio fixture constructs and closes the actual OT-756
window and host key map. Its 18 host tests verify the alternate row, empty
center cell, 24 unique controls, icon and label fit, both numpad arrangements
with Num Lock on and off, independent pointer and keyboard ownership, focus
release and close cleanup. It uses a synthetic sparse contact matrix and RGB
frame. Original keypad callbacks and menu rendering are verified separately.
[Native key evidence](keypad-evidence.md) · [OT-756 firmware regression](validation.md)
