# OT-756 Openwave file-input predictions

These estimates were recorded from static inspection before any Task K or L
emulator run. They apply to Openwave 6.2.2.6.i.1.110 on TH42V-3EALRU1. Future
headless observations use L3, with `--epoch-policy runtime-default` and stock
NOR timing. The percentage estimates express uncertainty about branch
reachability in the fixtures. See the [static findings](../../docs/devices/alcatel-ot756/openwave-file-input.md).

## Original test pages

Save this ASCII page as `FP.XHTML` outside the checkout. It uses a reserved
`.invalid` destination and a named, initially empty file input. Capture the
request in the guest before the bearer. The intended test needs no network
service.

```xml
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Form probe</title></head>
<body><form action="http://example.invalid/receive" method="post" enctype="multipart/form-data">
<p>File <input type="file" name="upload" accept="text/plain" /></p>
<p>Text <input type="text" name="note" value="probe A+B" /></p>
<p><input type="submit" value="Send" /></p>
</form></body></html>
```

Save a second page as `FU.XHTML` with the same bytes except for removing the
`enctype` attribute. For a declaration check, an `FXP.XHTML` copy can add the
following first two lines while retaining the multipart POST. All three
local filenames use the same extension and local MIME lookup.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html PUBLIC "-//WAPFORUM//DTD XHTML Mobile 1.0//EN" "http://www.wapforum.org/DTD/xhtml-mobile10.dtd">
```

Keep the file value empty for the primary probe. Activate the companion
button, then inspect the form. If the text element accepts native key input,
a separate trial can use an original harmless guest text fixture to assess the
nonempty builder branch. A manually entered path and picker selection are
different observations. Give any actual wireless transmission its own result.

## Rendering for `FP.XHTML`

| Outcome | Probability | Evidence |
| --- | ---: | --- |
| Distinct file control with a working chooser | 1% | Kind `0x24` exists. A working chooser would require an additional route beyond the verified return at `0x03E75124`. |
| Text-field fallback alone | 2% | The base input kind is `0x1B`. The `file` comparison at `0x03F7E63C` gives the renderer a separate composite case. |
| Ignored | 1% | Disabled and nameless cases exist. This fixture supplies a name and requests no hidden styling. |
| Page rejected | 1% | The existing L3 local route accepts class 26 documents. This page's specific markup still awaits compilation in the guest. |
| Button without chooser, alongside a text element | 95% | The renderer calls its constructor twice at `0x03F5A760` and `0x03F5A7A4`. Both the file-button and `device:picker` paths call the same empty hook. |

## Submission for `FP.XHTML`

**Inferred.** These are mutually exclusive outcomes at the guest network
entry `0x03F11044`. “No request” means that the form attempt never reaches
that point. Whether a packet can leave the emulator is a separate unknown.
An empty multipart body and a multipart body containing ordinary fields are
both possible observations and have separate rows.

| Outcome | Probability | Evidence |
| --- | ---: | --- |
| Multipart with filename only | 1% | The formatter has `filename=`, but the empty-value branch skips the entire part. |
| Multipart with file bytes | 1% | `0x03F481FA` can obtain bytes from a readable nonempty value. The fixture supplies no value and the chooser hook is empty. |
| URLencoded | 4% | The default builder emits URLencoded pairs. This fixture explicitly requests POST multipart, so this would indicate the requested encoding was dropped or the form was compiled differently. |
| No request reached the network entry | 10% | Action selection, origin handling or network readiness can stop the attempt before event `0x52`. |
| Multipart with ordinary fields only | 14% | This is the expected pre-queue body. The file branch skips `upload` and adds `note` as an ordinary part if compilation and collection succeed. |
| Empty body at the network entry | 70% | The traced POST staging route writes code `1`, and event `0x52` substitutes a new zero-length handle for codes `1` and `3`. Compare the staged and network body handles before interpreting the result. |

**Inferred.** At the pre-queue call `0x03F57946`, expect a multipart `note`
part and no `upload` part for `FP.XHTML`. For `FU.XHTML` expect URLencoded
`upload=&note=probe+A%2BB` if the collector includes the empty named value.
Inspect the name/value buffer and type vector to distinguish `upload=` from
an omitted pair. No estimate of end-to-end delivery follows from these bytes.
