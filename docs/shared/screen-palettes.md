# Monochrome LCD palettes

Ogygia applies these palettes to the live monochrome LCDs and user screenshots.
Firmware display data, automatic frame captures and save states use the original
grayscale intensities. The W5200 uses the same palette on both LCDs, with two
intensity levels on its outer display. Use **Screen** to preview or apply an
alternate palette. Every supported monochrome phone offers the same presets.
Ogygia remembers the selected palette for each model. On Windows, the choice
is stored under `%LOCALAPPDATA%/ogygia/<machine-id>/screen-palette.txt`.
A phone uses its default until you apply a palette. An explicit
`screen_palette` in a host config or `--host-set screen_palette=<id>` takes
precedence at launch. Applying a palette in **Screen** updates the saved
choice.

| Palette | Preference ID | Dark pixel | Light background | Basis |
| --- | --- | --- | --- | --- |
| LG Blue | `lg-blue` | `#0F243A` | `#AAE0F4` | The default for W5200. LG documents electroluminescent backlighting for both panels in Table 3-7. A September 2002 hands-on review describes blue illumination on both screens, and a period review roundup describes it as light blue. [LG service manual](https://www.opweb.de/pdf/lg--w5200--service--ID260.pdf#page=28) · [Mobile-review](https://mobile-review.com/review/lg-w5200e.shtml) · [Helpix](https://www.helpix.ru/lg/w5200/pressing.html) |
| OT-715 Blue | `ot715-blue` | `#111842` | `#759FEF` | The default for OT-715. Alcatel's manual describes four gray levels. July 2002 launch coverage reports blue illumination and a September 2002 hands-on review describes it as dark blue. [Alcatel user manual, p. 53](https://manualzz.com/doc/6934644/alcatel-lucent-ot-715-owner-manual) · [Redes&Telecom](https://www.redestelecom.es/comunicaciones/alcatel-muestra-su-nuevo-one-touch-715/) · [Mobile-review](https://mobile-review.com/review/alcatel-715.shtml) |
| Siemens C45 | `siemens-c45` | `#39200C` | `#F6C155` | Siemens lists an amber display LED for the C45 and documents it in the backlight circuit. Contemporary hands-on coverage calls the display amber. [Siemens display LED parts list](https://device.report/m/799dd34668941a431a5d59b01111af7aecc7e6f009fe7a17faf7354232220bc9.pdf#page=16) · [Siemens service manual, backlight](https://firmware.center/firmware/Siemens/A50%20%28Stingray%29/Service%20Docs/A50%28C45%29%20-%20SRD%20L2.5e.pdf#page=42) · [iXBT C45 review](https://www.ixbt.com/mobile/review/siemens-c45.shtml) |
| Alcatel OT-311 | `ot311` | `#3D260E` | `#EFA62F` | A period specification describes amber illumination. A 2002 review shows the warm yellow-orange LCD in use. [Mobile-review OT-311 specifications](https://www.mobile-review.com/phonemodels/alcatel/alcatel-311.shtml) · [GSMOnline OT-311 review and photographs](https://gsmonline.pl/artykuly/alcatel-ot-311-test-recenzja) · [Museum of Everything](https://museumofeveryth.ing/mobilephones/alcatel-one-touch-311-2001/) |
| Green | `green` | `#1B2C15` | `#B1CF70` | A period alternative based on the green Nokia 3310 display shown in Nokia's first-quarter 2003 presentation. [Nokia, slide 8](https://www.nokia.com/system/files/files/q1-2003-preso-pdf%20%281%29.pdf#page=8) |
| Amber | `amber` | `#3F1C09` | `#FFB348` | A period alternative based on the orange display pictured in Siemens' SL45i manual and the amber illumination observed on the SL45 in a 2001 hands-on review. [Siemens user guide cover](https://www.instructionsmanuals.com/sites/default/files/2019-05/Siemens-SL45i-en.pdf#page=1) · [iXBT](https://www.ixbt.com/mobile/review/siemens-sl45.shtml) |
| Grayscale | `grayscale` | `#000000` | `#FFFFFF` | Neutral view using the emulator's decoded grayscale intensities directly. |
| One Day | `one-day` | `#202829` | `#B9B1EF` | An Easter egg inspired by the supplied artwork, with dark ink, a violet middle shade, and a pale lavender background. |

The period presets approximate a lit LCD. The same per-channel color ramp
colors the menu swatch and the LCD. One Day uses four artwork-inspired levels,
from dark to light `#202829`, `#45416E`, `#635EC6`, and `#B9B1EF`.
The background is lightened for legibility on the LCD.

## Reuse in new phone models

Expose a monochrome `PixelFormat` as the screen descriptor's `format` and
supply decoded grayscale frames to the shared window. Packed and vertical
bitplane LCDs inherit **Screen**, the full palette list and host config
support. The default is Grayscale. A device can set
`PhoneWindowSpec.default_screen_palette` to any preset ID for its startup look.
The shared window applies palettes only to monochrome panels on mixed-screen
devices.

See the [OT-715 palette verification](../devices/alcatel-ot715/ot715-display-input.md#ot-715-blue-palette-verification).
