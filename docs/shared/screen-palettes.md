# Monochrome LCD palettes

Ogygia applies these palettes to the live monochrome LCDs and user screenshots.
Firmware display data, automatic frame captures and save states use the original
grayscale intensities. The W5200 uses the same palette on both LCDs, with two
intensity levels on its outer display. Use **Screen** to preview or apply an
alternate palette for the current window. For a startup preference, set
`screen_palette` in a host config or pass `--host-set screen_palette=<id>`.

| Palette | Preference ID | Dark pixel | Light background | Basis |
| --- | --- | --- | --- | --- |
| LG Blue | `lg-blue` | `#0F243A` | `#AAE0F4` | The default for W5200. LG documents electroluminescent backlighting for both panels in Table 3-7. A September 2002 hands-on review describes blue illumination on both screens, and a period review roundup describes it as light blue. [LG service manual](https://www.opweb.de/pdf/lg--w5200--service--ID260.pdf#page=28) · [Mobile-review](https://mobile-review.com/review/lg-w5200e.shtml) · [Helpix](https://www.helpix.ru/lg/w5200/pressing.html) |
| OT-715 Blue | `ot715-blue` | `#111842` | `#759FEF` | The default for OT-715. Alcatel's manual describes four gray levels. July 2002 launch coverage reports blue illumination and a September 2002 hands-on review describes it as dark blue. [Alcatel user manual, p. 53](https://manualzz.com/doc/6934644/alcatel-lucent-ot-715-owner-manual) · [Redes&Telecom](https://www.redestelecom.es/comunicaciones/alcatel-muestra-su-nuevo-one-touch-715/) · [Mobile-review](https://mobile-review.com/review/alcatel-715.shtml) |
| Green | `green` | `#1B2C15` | `#B1CF70` | A period alternative based on the green Nokia 3310 display shown in Nokia's first-quarter 2003 presentation. [Nokia, slide 8](https://www.nokia.com/system/files/files/q1-2003-preso-pdf%20%281%29.pdf#page=8) |
| Amber | `amber` | `#3F1C09` | `#FFB348` | A period alternative based on the orange display pictured in Siemens' SL45i manual and the amber illumination observed on the SL45 in a 2001 hands-on review. [Siemens user guide cover](https://www.instructionsmanuals.com/sites/default/files/2019-05/Siemens-SL45i-en.pdf#page=1) · [iXBT](https://www.ixbt.com/mobile/review/siemens-sl45.shtml) |
| Grayscale | `grayscale` | `#000000` | `#FFFFFF` | Neutral view using the emulator's decoded grayscale intensities directly. |

The sources establish the color families and relative appearance. The RGB
endpoints are emulator approximations of a lit LCD, and intermediate intensities
are interpolated per channel. The same mapping colors the four shades on each
menu swatch and preserves the order of light and dark pixels on the LCD.
