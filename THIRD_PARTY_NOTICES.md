# Third-party notices

The original emulator implementation is licensed under Apache License 2.0 in
[LICENSE](LICENSE). Components supplied by other projects retain their own
licenses. The packaged executable is not a statement that every bundled
component is Apache-licensed.

The user-supplied handoff ZIP, decompiler C/reference evidence, firmware image,
and outputs containing firmware-derived content are outside the project Apache
grant. They are not third-party open-source runtime dependencies. This project
does not assert a license or redistribution permission for them. Firmware is
loaded from a user-supplied path and is not embedded in the executable.

## Runtime and packaging components

The versions below describe the recorded packaging environment; they are not
a claim about every later build. Unmodified license files are retained in
`licenses/`; the manifest records
the source and SHA-256 of each retained file.

| Component | Observed version | License evidence and retained text |
| --- | --- | --- |
| Unicorn native engine | 2.1.4 | Upstream explicitly identifies the native engine as GPLv2. See [GPL text](licenses/unicorn/COPYING), [upstream README](licenses/unicorn/UPSTREAM-README.md), [LGPL component text](licenses/unicorn/COPYING.LGPL2), [GLib notice](licenses/unicorn/COPYING_GLIB), and upstream authors/credits in the same directory. |
| Unicorn Python distribution | 2.1.4 | Installed wheel metadata says BSD, while its README identifies the included native engine as GPLv2. The exact metadata is retained in [METADATA.txt](licenses/unicorn/METADATA.txt). The bindings metadata must not be used to relabel the native engine. |
| pygame-ce | 2.5.8 | LGPL-2.1-or-later in the upstream versioned README; [LGPL text](licenses/pygame-ce/LGPL.txt). Dependency notices are retained in `licenses/pygame-ce/dependencies/`. |
| SDL / SDL_image / SDL_ttf / SDL_mixer | 2.32.10 / 2.8.12 / 2.24.0 / 2.8.2 | Versions queried from the installed pygame runtime. Exact-version license files are retained alongside pygame's dependency notices. |
| libxmp / WavPack | 4.6.3 / 5.6.0 | Versions queried from the installed DLLs. Their versioned upstream copyright and license texts are retained in `licenses/pygame-ce/dependencies/`. |
| FreeSans default font | Embedded revision 0.4 | pygame includes `freesansbold.ttf`. Its embedded metadata identifies Copyright 2002 Free Software Foundation and GNU General Public License; [extracted metadata](licenses/pygame-ce/FreeSans-embedded-NOTICE.json) preserves the exact terms, copyright, and license URL. No font exception or license-version choice is inferred from those fields. |
| Pillow | 12.3.0 | [Installed LICENSE](licenses/pillow/licenses/LICENSE) includes the MIT-CMU Pillow/PIL terms and the wheel's incorporated-library notices. Preserve the entire file. |
| py7zr | 1.1.4 | LGPL-2.1-or-later. The Windows packages carry the wheel metadata and license files for py7zr and its dependencies under `_internal`. [Upstream distribution and source](https://pypi.org/project/py7zr/1.1.4/) |
| CPython | 3.14.7 | [Installed LICENSE.txt](licenses/python/LICENSE.txt) includes the PSF terms, historical notices, and Windows distributable-code notices. [Installed documentation license page](licenses/python/incorporated-software-licenses.html) preserves additional incorporated-software acknowledgements. |
| Tcl/Tk | 9.0, included by the inspected CPython/PyInstaller build | [Installed license.terms](licenses/tcl-tk/license.terms), retained from `tcl/tk9.0/demos/license.terms`. Inclusion in future builds depends on PyInstaller's collected modules. |
| PyInstaller | 6.22.3 | [COPYING.txt](licenses/pyinstaller/licenses/COPYING.txt) includes GPLv2-or-later, the bootloader exception, and Apache-2.0 terms for runtime hooks/additional runtime modules. The bootloader exception applies to the identified PyInstaller files; it does not change other dependencies' terms. |
| altgraph | 0.17.5 | [MIT license](licenses/altgraph/LICENSE). Build dependency. |
| packaging | 26.3 | [License choice](licenses/packaging/licenses/LICENSE), [Apache-2.0](licenses/packaging/licenses/LICENSE.APACHE), [BSD-2-Clause](licenses/packaging/licenses/LICENSE.BSD). Build/runtime inclusion depends on the frozen dependency graph. |
| pyinstaller-hooks-contrib | 2026.7 | [Installed LICENSE](licenses/pyinstaller-hooks-contrib/licenses/LICENSE). Build hooks have their own terms as stated in that file. |
| pefile | 2024.8.26 | [MIT license](licenses/pefile/LICENSE). Build dependency. |
| Themyscira libgsmhr1 | GSM codec libraries r5 | Independent GSM-HR decoder sources are retained in `src/ot715/native/gsmhr`. The upstream project declares its work public domain in [its unchanged notice](licenses/gsm-codec-lib/UPSTREAM-LICENSE), and identifies the HR engine's ETSI GSM 06.06 derivation in [its library documentation](licenses/gsm-codec-lib/HR-codec-library.txt). [Provenance](licenses/gsm-codec-lib/PROVENANCE.json) records the exact source archive, original file hashes and our modifications. This separate dependency is not relicensed by the project Apache grant. |
| pywin32-ctypes | 0.2.3 | [BSD-3-Clause license](licenses/pywin32-ctypes/LICENSE.txt). Build dependency. |

This software uses SDL and the FreeType project. The included dependency texts
also preserve acknowledgements for image, compression, font, and audio libraries.
The pygame dependency-notice collection is a superset: inclusion of a notice does
not claim that every optional codec is used by this emulator.

## Provenance and source locations

[manifest.json](licenses/manifest.json) records each license's exact local or
upstream source and content hash. [installed-components.json](licenses/installed-components.json)
records installed package metadata. Missing license files in the Unicorn and
pygame wheels were obtained from the exact upstream release tags; copied notices
were not rewritten. Upstream source locations:

- [Unicorn 2.1.4](https://github.com/unicorn-engine/unicorn/tree/2.1.4)
- [pygame-ce 2.5.8](https://github.com/pygame-community/pygame-ce/tree/2.5.8)
- [Pillow 12.3.0](https://github.com/python-pillow/Pillow/tree/12.3.0)
- [CPython 3.14.7](https://github.com/python/cpython/tree/v3.14.7)
- [PyInstaller 6.22.3](https://github.com/pyinstaller/pyinstaller/tree/v6.22.3)

The original emulator sources and build scripts accompany this project.
Upstream source links identify dependency projects; they are not a substituted
license text, a source-code offer, or a claim that a binary-only redistribution
fulfills every dependency's source-distribution requirements. Preserve applicable
license notices and corresponding-source materials when redistributing a bundle.

The notice collector is `licenses/collect.py`; run it with the build environment's
Python after dependency changes, review the resulting versions/manifest, and
update this document. It copies license metadata and downloads versioned upstream
texts; it does not modify the dependency implementations.

The OT-715 VOX adapter adds a separate full 16-bit precision entrypoint to libgsmhr1
while preserving the standard 13-bit entrypoint, and supplies explicit prototypes
for modern C compilers. It compiles the selected independent decoder sources
with `scripts/build_ot715_vox_codec.py`. It does not compile supplied firmware,
handoff or decompiler C, or redistribute the original Alcatel PC Suite converter
used as external comparison evidence. The generated library and build identity
are recreated locally; no original audio recordings are bundled.
