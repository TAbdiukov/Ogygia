# OT-756 WMLScript VM access to local files

This report covers `file:` requests made by the original Openwave WMLScript
VM. The browser report records ordinary navigation and the factory URLs.
The tests use the same original firmware and initialized browser snapshot.
[Openwave browser file access](openwave-file-access.md#validation)

## WMLScript hex preview without Save As

In the initial four-byte check, the original VM read the factory XHTML
as text and formatted its first four characters as `3C 3F 78 6D`.
The script put that string in the browser variable `hex`. A compiled WML
card's variable token expanded to the same text using Openwave's document
resolver. The native Save As dispatcher and callbacks were never entered.

The probe started standards-format compiled WMLScript through its
original firmware entry point on the later initialized browser
snapshot. Each case used a fresh disposable instance. The script
made an ordinary `URL.loadString` call and the probe let the original
async worker open the file and deliver its response. The tests used no
keypresses and made no changes to the firmware.

| Local URL | Requested MIME | Native result |
| --- | --- | --- |
| `file://a_wap.xhtml` | `text/html` | Opened `/SDM/HTML/a_wap.XHTML`. All 1,922 response bytes matched the factory file. The VM received a string. |
| `file://a_ok` | `image/gif` | Rejected the MIME argument before queuing a request or opening the 276-byte GIF. |
| `file://a_ok` | `text/html` | Opened the GIF, then returned status 406 and no script body when the returned MIME disagreed. |
| `file:/SDM/UD/SOUND/tada` | `audio/midi` | Rejected the MIME argument before queuing a request or opening the 192-byte MIDI. |

The formatting script used `String.charAt` and a printable ASCII lookup
to calculate two hex digits per character. The standard String library
has no numeric character-code function. The firmware compiled a WML
card containing `$(hex)`, and its resolver expanded the resulting token
against the browser's live variables. Page-driven script launch and
LCD layout remain unverified. See §§9.3, 9.5, 10.14 and 11.2 of the
[WMLScript standard libraries](https://www.openmobilealliance.org/tech/affiliates/wap/wap-194-wmlscriptlibraries-20000925-a.pdf)
and §10.3.1 of the [WML 1.3 specification](https://www.openmobilealliance.org/tech/affiliates/wap/wap-191_104-wml-20010718-a.pdf).

The tested path supports a hex preview of known ASCII text served with
its matching text MIME type. The MIME gate excludes the factory 3GP
type `video/3gpp`. [Browser file-access results](openwave-file-access.md#confirmed-reads)

## Static XHTML output

The full dump uses one native `URL.loadString` read of
`file://a_wap.xhtml`. WMLScript uses the returned string's length,
takes 16-character slices, and calculates the offsets and hex digits.
It maps printable ASCII, tabs, line feeds and carriage returns to their
original byte values. The script provides the XHTML markup as string
constants.

The script streams the header and each row through the same browser
variable because the VM has a 4 KiB arena. The host harness records those
native writes and the final VM return verbatim in order. For validation,
it decodes the dump and compares the result to the file the firmware read
and to the factory file at raw ROM interval `[0xA37B5F, 0xA382E1)`.
[Open the static XHTML dump](openwave-wmlscript-hex-preview.xhtml).

All 121 rows decoded to the original 1,922 bytes. The last row is
`0780  0D 0A`. The finished XHTML is 6,776 bytes, and Openwave's native
XHTML compiler accepted it and preserved every row. No Save As callbacks
ran. LCD rendering remains untested.

The XHTML SHA-256 is
`2bf5bc4e214c6d3a499a9eeb6ddda948cbb6cf109a9d03d4855ff5ae47a7baef`.
The native trace is in `wmlscript-full-dump-sliced/results.json` under
the ignored audit directory.

## Streaming XHTML generator and parser

The host tool converts an explicitly selected binary file into linked
XHTML pages with 256 source bytes per page. Start at `0.xhtml` and follow
the relative **Next** links. The formatter preserves byte offsets across
pages. Use `-` in place of the input filename to read a binary stream
from standard input. [XHTML dump tool](../../../scripts/ot756_xhtml_dump.py)

```powershell
python scripts/ot756_xhtml_dump.py pack sample.bin artifacts/ot756-hex
python scripts/ot756_xhtml_dump.py unpack artifacts/ot756-hex artifacts/recovered.bin
```

`unpack` also accepts one complete XHTML dump, including the
firmware-generated example above. It parses hex rows in order and writes
them incrementally. For generated page sets it checks the page count,
total byte count and SHA-256 against the manifest. Source and output
stay on the host. The tool has no fixed total file-size limit and needs
enough disk space for the XHTML pages and any reconstructed file.

The native `URL.loadString` call takes a URL and MIME type and delivers
one complete text response to the VM. It has no byte-range argument.
The generator operates on bytes already available to the host. Its pages
use ordinary XHTML links and literal hex rows.

The CLI checks recovered a 1,000,001-byte input stream and the
1,922-byte factory XHTML dump byte for byte. They also covered empty
input, exact page boundaries, an existing destination, and missing
or altered pages. The native XHTML compiler preserved all rows on the
tested full and final pages and retained the first page's relative
`1.xhtml` link. Page navigation and LCD layout remain untested.

## Script launch limits

No working inline JavaScript or `javascript:` execution path was
established in this Openwave 6.2 build. Openwave lists ECMAScript among
its version 7 additions. The OT-756 dispatches compiled WMLScript
responses as `application/vnd.wap.wmlscriptc`. None of the 37 inventoried
factory XHTML pages invokes a script, and the factory ROM file catalogues
contain no compiled WMLScript file. Launching a compiled script from a
local file URL remains unverified.
[Openwave Mobile Browser 7 datasheet](https://www1.lasalle.edu/~beatty/430/wireless/toolkit/client_tech_and_sdk/pdf/DS_MobileBrowser7.0_0103.pdf)

## JAR and JAD retest

The same compiled WMLScript probe called `URL.loadString` for the
factory archive, the factory descriptor URL and the standalone copy.
None entered the Save As dispatcher or callbacks.

| Request | Requested MIME | Native result |
| --- | --- | --- |
| `file:/SDM/UD/JAVA/gulostale.JAR` | `application/java-archive` or `application/java` | Invalid script value. No request queued and no file opened. |
| `file:/SDM/UD/JAVA/gulostale.JAR` | `text/vnd.sun.j2me.app-descriptor` | Opened the JAR. The response callback compared its canonical MIME `application/java` and returned integer 406 with no script body. |
| `file:/SDM/UD/JAVA/gulostale.JAD` | `text/vnd.sun.j2me.app-descriptor` | The local worker opened `gulostale.JAR`. The same MIME check returned integer 406 with no script body. |
| `file:/UD/JAVA/HEXCHECK.JAD` | `text/vnd.sun.j2me.app-descriptor` | The local worker checked the directory and `HEXCHECK.dsc`, then returned its lookup error 33. The script received the error and no body. |

The standalone copy was created with the original native file API as
Java descriptor media type 35. The probe independently reopened it
through the filesystem and checked the bytes against the factory ROM.
Omitting the suffix from `file:/UD/JAVA/HEXCHECK` produced the same
lookup error. The Openwave local MIME table includes media type 35 as
`text/vnd.sun.j2me.app-descriptor`. The tests establish a lookup
failure for this file. The `A5173381.JAD` factory link was also tried.
The worker selected `A5173381.JAR` and exceeded the call budget before
returning a result to the VM.

In a separate response control, the probe supplied the genuine
318-byte descriptor and its matching MIME to the native response
handler at `0x03EF1B54`. The MIME check passed. The script returned a
string with all 318 original bytes, SHA-256
`a58eb3371748105f5708f5b98b8669feed2d8e8abc77fe04e78559e50791e8a2`.
This control exercised response handling and VM delivery. Its body came
from the probe fixture.

The results are in `wmlscript-java-read/`, `wmlscript-java-link-read/`,
`wmlscript-standalone-jad-v2/`, `wmlscript-standalone-jad-stem/` and
`wmlscript-jad-response-control/`, each with a `results.json` in the
ignored audit directory.

## Native script evidence

- The script initializer at `0x03EF5C80` validates the compiled program
  and its named entry. The VM dispatcher `0x03F0C048` calls
  `URL.loadString` at `0x03F5B834`. For a nonempty argument it
  requires a single `text/*` MIME type.
- The queue at `0x03F4E81C` adds the MIME to the Accept header.
  The worker at `0x03EF15A4` calls the local loader at `0x03EF12CC`.
  The response callback at `0x03F4E9AC` checks the returned MIME
  before supplying the body to the VM continuation.
- The formatting probe exercised `WMLBrowser.setVar` at
  `0x03F2126C` and read the value back through `0x03F08754`.
  The compiler at `0x03EB4B50` produced the WML variable token.
  The probe passed that token, the compiled string table, and the live
  variable context to the document resolver at `0x03F2563C`.
  The read traces and formatting result are in
  `wmlscript-compiled-read/results.json` and
  `wmlscript-hex-preview/results.json` under the ignored audit directory.
