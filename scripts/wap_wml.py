"""Compile the ASCII WML 1.1 fixtures used by the terminal receiver."""

import re
from xml.etree import ElementTree


# Page 0 and global codes checked against the local Kannel 1.4.5 tables.
TAGS = {"a": 0x1C, "p": 0x20, "postfield": 0x21, "anchor": 0x22,
        "card": 0x27, "go": 0x2B, "input": 0x2F, "wml": 0x3F}
ATTRIBUTES = {"maxlength": 0x1A, "name": 0x21, "title": 0x36,
              "href": 0x4A, "value": 0x4D, "id": 0x55}
FIXED_ATTRIBUTES = {("method", "post"): 0x1C, ("type", "text"): 0x48,
                    ("enctype", "application/x-www-form-urlencoded"): 0x60}
NO_ESCAPE_VARIABLE = re.compile(r"\$\(([A-Za-z_][A-Za-z0-9_]*):noesc\)")


def compile_wml(deck):
    root = ElementTree.fromstring(deck.decode("ascii"))
    if root.tag != "wml":
        raise ValueError("WML fixture needs a wml root")
    body = bytearray()
    strings = bytearray()
    offsets = {}

    def write_string(value):
        if "$" in value:
            variable = NO_ESCAPE_VARIABLE.fullmatch(value)
            if variable is None:
                raise ValueError("expected a complete noesc WML variable")
            name = variable[1]
            if name not in offsets:
                offsets[name] = len(strings)
                strings.extend(name.encode("ascii") + b"\0")
                if len(strings) >= 128:
                    raise ValueError("WML fixture string table exceeds 127 bytes")
            body.extend((0x82, offsets[name]))  # EXT_T_2, then the string table offset.
        elif value:
            body.extend(b"\x03" + value.encode("ascii") + b"\0")  # STR_I.

    def write_element(element):
        if element.tag not in TAGS:
            raise ValueError(f"unsupported fixture WML tag {element.tag!r}")
        has_content = bool(len(element) or (element.text or "").strip())
        body.append(TAGS[element.tag] | (0x40 if has_content else 0)
                    | (0x80 if element.attrib else 0))
        for name, value in element.attrib.items():
            token = FIXED_ATTRIBUTES.get((name, value))
            if token is not None:
                body.append(token)
            elif name in ATTRIBUTES:
                body.append(ATTRIBUTES[name])
                write_string(value)
            else:
                raise ValueError(f"unsupported fixture WML attribute {name}={value!r}")
        if element.attrib:
            body.append(1)  # END attributes.
        if has_content:
            if element.text and element.text.strip():
                write_string(element.text)
            for child in element:
                write_element(child)
                if child.tail and child.tail.strip():
                    write_string(child.tail)
            body.append(1)  # END content.

    write_element(root)
    # WBXML 1.1, WML 1.1 public ID, US-ASCII, one-byte string table length.
    return bytes((1, 4, 3, len(strings))) + strings + body
