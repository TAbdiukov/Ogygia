"""Decode HTTP multipart and the WSP multipart emitted by the OT-756."""

from email import policy
from email.parser import BytesParser


WAP_FORM = "application/vnd.wap.multipart.form-data"
MAX_PARTS = 32
WSP_MEDIA = {
    0x82: "text/html",
    0x83: "text/plain",
    0x9D: "image/gif",
    0x9E: "image/jpeg",
    0xA0: "image/png",
    0xC5: "application/vnd.wap.xhtml+xml",
    0xDA: "application/octet-stream",
}
WSP_PARAMETERS = {0x85: "name", 0x86: "filename", 0x97: "name", 0x98: "filename"}


def uintvar(body, offset):
    value = 0
    for offset, byte in enumerate(body[offset:offset + 5], offset + 1):
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            if value <= 0xFFFFFFFF:
                return value, offset
            break
    raise ValueError("Invalid WAP multipart uintvar")


def wsp_value(raw, offset):
    if offset >= len(raw):
        raise ValueError("Missing WSP header value")
    first = raw[offset]
    if first <= 31:
        length, start = (first, offset + 1) if first < 31 else uintvar(raw, offset + 1)
        end = start + length
        if end > len(raw):
            raise ValueError("WSP header value overruns its part")
        return raw[start:end], end
    if first >= 0x80:
        return first, offset + 1
    start = offset + (first == 0x7F)
    end = raw.find(b"\0", start)
    if end < 0:
        raise ValueError("Unterminated WSP text value")
    text = raw[start:end]
    try:
        decoded = text.decode("utf-8")
    except UnicodeDecodeError:
        decoded = text.decode("latin-1")
    return decoded, end + 1


def disposition_parameters(value):
    # Openwave uses a bounded disposition with a token followed by text
    # parameters. Accept the standard typed Name and Filename tokens too.
    if isinstance(value, str):
        header = BytesParser(policy=policy.default).parsebytes(
            f"Content-Disposition: {value}\r\n\r\n".encode("utf-8"),
        )["Content-Disposition"]
        return dict(header.params)
    if not isinstance(value, bytes) or not value:
        return {}
    _, offset = wsp_value(value, 0)
    params = {}
    while offset < len(value):
        key, offset = wsp_value(value, offset)
        item, offset = wsp_value(value, offset)
        key = key.lower() if isinstance(key, str) else WSP_PARAMETERS.get(key)
        if key in {"name", "filename"}:
            if isinstance(item, str):
                params[key] = item.strip('"')
            elif item == b"":
                params[key] = ""
    return params


def wsp_headers(raw):
    details = dict(header_hex=raw.hex(), media_type=None, field_name=None, filename=None)
    try:
        media, offset = wsp_value(raw, 0)
        if isinstance(media, bytes):
            media, _ = wsp_value(media, 0)
        if isinstance(media, str):
            details["media_type"] = media
        elif isinstance(media, int):
            details["media_type"] = WSP_MEDIA.get(media, f"WSP token {media:#x}")
        while offset < len(raw):
            name, offset = wsp_value(raw, offset)
            value, offset = wsp_value(raw, offset)
            if name in (0xAE, 0xC5) or (isinstance(name, str) and name.lower() == "content-disposition"):
                params = disposition_parameters(value)
                for key, label in (("name", "field_name"), ("filename", "filename")):
                    if key in params:
                        details[label] = params[key]
    except ValueError as error:
        # Lengths still delimit the part. Preserve its bytes and raw headers.
        details["header_diagnostic"] = str(error)
    return details


def wap_parts(body):
    count, offset = uintvar(body, 0)
    if count > MAX_PARTS:
        raise ValueError(f"WAP multipart exceeds {MAX_PARTS} parts")
    parts = []
    for _ in range(count):
        header_length, offset = uintvar(body, offset)
        length, offset = uintvar(body, offset)
        start = offset + header_length
        end = start + length
        if not header_length or end > len(body):
            raise ValueError("WAP multipart part exceeds the HTTP body")
        parts.append((wsp_headers(body[offset:start]) | dict(format="WAP multipart", offset=start), body[start:end]))
        offset = end
    if offset != len(body):
        raise ValueError("WAP multipart lengths do not cover the HTTP body")
    return parts


def http_parts(content_type, body):
    # Kannel uses LF delimiters. BytesParser handles those and CRLF
    # without normalizing the bytes of a binary attachment.
    headers = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii")
    message = BytesParser(policy=policy.default).parsebytes(headers + body)
    if not message.is_multipart() or message.defects:
        raise ValueError(f"Invalid HTTP multipart framing ({message.defects})")
    parts = []
    for part in message.iter_parts():
        if len(parts) == MAX_PARTS or part.is_multipart():
            raise ValueError(f"Expected at most {MAX_PARTS} flat HTTP multipart parts")
        data = part.get_payload(decode=True)
        if data is None or part.defects:
            raise ValueError(f"Invalid HTTP multipart part ({part.defects})")
        params = {}
        for disposition in part.get_all("Content-Disposition", []):
            params.update(disposition.params)
        mime = part.get_content_type() if part.get("Content-Type") else None
        details = dict(format="HTTP multipart", headers=list(part.raw_items()), media_type=mime,
                       charset=part.get_content_charset(), field_name=params.get("name"),
                       filename=params.get("filename", part.get_param("name")))
        parts.append((details, data))
    return parts
