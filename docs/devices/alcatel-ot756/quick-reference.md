# OT-756 file, logging and UART quick reference

## Upload a file via WAP

**Confirmed in Ogygia.** Use a controlled connection-oriented WAP 1.x
gateway on UDP 9201. Open an XHTML multipart POST form, edit the
**File** text field, type a path such as `file:/UD/HTML/F0.XHTML`, confirm
it, and select **Send**. The XHTML file and factory JAR both arrived
byte for byte. Physical handset WAP delivery remains **Unknown**.
[Handset upload guide](handset-file-upload.md)

## Store arbitrary bytes as XHTML

**Confirmed in Ogygia.** Give a copy of the file an `.XHTML` suffix. Choose
**Interfacing → Send file to phone… → All files**. With HTML document
import enabled, Ogygia saves the original bytes under `/UD/HTML`.
Import accepts nonempty files up to 262,144 bytes. For named OBEX PUT,
use the same suffix in **User Data → HTML**. Use regular XHTML when the
file needs to render.
[Emulator import](file-transfer.md#experimental-html-documents) ·
[Named PUT details](jar-guest-save-findings.md#c2-over-obex-file-transfer)

## Inspect local files with WMLScript and hex

- **Confirmed in the native VM probe.** Load the factory page with
  `URL.loadString("file://a_wap.xhtml", "text/html")`. The script used
  `String.charAt` and an ASCII lookup to produce `3C 3F 78 6D`, then
  `WMLBrowser.setVar` exposed it to `$(hex)` in compiled WML.
  [Complete 1,922-byte XHTML hex readout](openwave-wmlscript-hex-preview.xhtml) ·
  [Native probe](openwave-wmlscript-file-access.md#wmlscript-hex-preview-without-save-as)
- **Confirmed in the native VM probe.** `URL.getScheme` and `URL.getPath`
  inspect a URL. `URL.isValid` also returned true for a missing file.
  `WMLBrowser.go` queued navigation and reached the Java download handler
  in the JAR probe. `URL.loadString` requires matching text MIME in the
  tested path. Launching a compiled script from a page remains **Unknown**.
  [URL helpers and navigation](openwave-wmlscript-file-access.md#wmlscript-routes-to-local-jars)
- **Host tool.** Run `python scripts/ot756_xhtml_dump.py pack sample.bin hex-pages`,
  open `hex-pages/0.xhtml`, and follow **Next**. Use `unpack` to recover
  the original bytes. [Commands and round-trip checks](openwave-wmlscript-file-access.md#streaming-xhtml-generator-and-parser)

## Read and write files over OBEX via IrDA

**Physical handset, user-confirmed.** Enable **Tools → Infrared**,
align the ports, and run `obexftp -i -l` on a host with working IrDA.
Use `-c` to choose a directory, `-g` to retrieve a file and `-p` to
send one. Ogygia models the Infrared menu and activation. Optical
transfer requires physical IrDA hardware.
[ObexFTP manual](https://manpages.debian.org/unstable/obexftp/obexftp.1.en.html) ·
[Infrared evidence](infrared.md) · [OBEX folders and file I/O](jar-guest-save-findings.md#c2-over-obex-file-transfer)

## Capture firmware logs

**Confirmed in Ogygia.** Add `--dcc-log` to a windowed or headless launch.
Native DCC packets go to stderr. Use `2>ot756-dcc.log` to save them.
[Logging commands and output](debug-channel.md#command-line-logging)

## Send and receive UART bytes

**Confirmed in Ogygia.** Choose **Interfacing → Wired AT / UART 0 / UART 1**
and select **Console**, **Command line** or **TCP socket**. For Wired AT,
send `AT` and press Enter for `OK`. Choose either Wired AT or raw UART 0
because they share a port. Initialize UART 1 with **Tools → Infrared**.
[UART setup and CLI options](uart.md)
