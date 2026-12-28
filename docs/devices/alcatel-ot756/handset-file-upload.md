# Upload a stored file from the Alcatel OT-756

**Confirmed in emulation.** Stock Openwave `6.2.2.6.i.1.110` on TH42V-3EALRU1
uploaded a 783-byte XHTML file and a 108,981-byte factory JAR over WAP 1.x
and displayed the receipts. **Unknown.** Physical handset delivery, arbitrary
formats, and the size ceiling. [Delivery evidence](bearer-adapter-results.md#u3-full-jar-delivery)

## Set up the handset and server

1. **Inferred on a handset.** Use a SIM and provisioned GPRS APN that can reach
   your server. Select a connection-oriented WAP profile and set its gateway to
   the receiver's reachable IPv4 address and UDP port 9201. Exact menu labels
   remain **Unknown**. [Profile fields](gateway-test-runbook.md#2-set-the-handset-profile)
2. **Confirmed in L3.** The receiver needs connection-oriented WSP over UDP,
   WTP class 2, and segmentation and reassembly (SAR) for large uploads. The
   tested profile uses group size 3 and offers `x-up-1`. The 309,248-byte
   Server SDU covers the full WSP request. The fixture allows 30 minutes of
   inactivity for partial transfers. [Receiver setup](gateway-test-runbook.md#1-start-the-receiver)
3. Run the receiver on a machine you control. Substitute its interface address
   for `LAB_IP` and allow UDP 9201 from your lab's egress range. For Ogygia on the
   same host, keep the loopback bind and enable Internet. [Ogygia setup](README.md#internet)

```text
python scripts/wap_reference_receiver.py --bind LAB_IP --port 9201 --allow-nonloopback --output captures/wap-reference
```

## Open the page and submit

Open `http://origin.test/upload` with **Go To URL** through the WAP profile.
If the first request only connects, open the URL again. [Native GET evidence](bearer-adapter-results.md#u2-post-connect-follow-up)

Use a named `type="file"` input and `POST` with `enctype="multipart/form-data"`.
For your own page, serve XHTML Mobile Profile as `application/vnd.wap.xhtml+xml`
and set `action` to your controlled endpoint. [Working fixture](../../../fixtures/openwave-receiver/SUPLOAD.XHTML)

```html
<html xmlns="http://www.w3.org/1999/xhtml">
<head><title>Upload check</title></head>
<body><form action="http://origin.test/upload" method="post"
            enctype="multipart/form-data">
<p>File <input type="file" name="f" /><br /><input type="submit" value="Send" /></p>
</form></body></html>
```

1. Put the file in a readable directory with a recognized MIME type. Start with
   `F0.XHTML` under `/UD/HTML` or use the existing factory JAR.
   [File transfer](openwave-upload-route-findings.md#6-practical-recipe) · [File types](openwave-upload-route-findings.md#4-attachable-file-types)
2. Focus the **File text field**. Type the absolute URI with one slash after
   `file:`. Try `file:/UD/HTML/F0.XHTML` or `file:/UD/JAVA/A5173381.JAR`.
   Confirm the edit, then select **Send**.
3. Check the receipt's byte count and eight-character SHA-256 prefix.
   At the server, compare the saved attachment's full SHA-256 with the source.

## What the browser and endpoint support

- **Confirmed.** The companion button returns without opening a chooser. An
  empty field contributes no part, and a failed file lookup aborts multipart.
  GET and URL-encoded POST send the value as text. [Form behavior](openwave-file-input.md#k4-submission-and-transport-boundary)
- **Confirmed in ROM.** XHTML forms also support text, password, checkbox,
  radio, select, reset and submit controls. Multiple-file selection, other
  attachment types and broader script or layout compatibility are **Unknown**.
  [Controls](openwave-file-input.md#k3-focus-activation-and-picker-hooks)
- **Confirmed.** The wire POST uses binary `application/vnd.wap.multipart.form-data`.
  The terminal receiver saves the parts and returns an XHTML receipt locally.
  The separate browsing gateway serves GET. [Receiver behavior](gateway-test-runbook.md#6-receiver-limits-and-validation)
- **Inferred for HTTP forwarding.** Use a gateway you control that supports
  WSP POST and SAR. Route the action to your origin and translate WAP multipart
  to HTTP multipart or parse the binary format at the origin. Compare the saved
  attachment. **Unknown.** Forwarding in this test. [Origin workflow](../../../examples/ot756-wap-lab/README.md#verify-the-origin-receipt)
