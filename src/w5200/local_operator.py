"""Encode the original 92-byte network operator-name record.

This is payload[12:104] of native status event 0x2F01. It contains names only;
registration, PLMN, SIM readiness and unsupported service outcomes are supplied
by the separate local network policy. See docs/devices/lg-w5200/local-operator.md for evidence.
"""

OPERATOR_BLOCK_SIZE = 92
LONG_NAME_OFFSET = 1
LONG_NAME_SIZE = 48
SHORT_NAME_OFFSET = 49
SHORT_NAME_SIZE = 11
COUNTRY_OFFSET = 60
COUNTRY_SIZE = 4
TEMPLATE_OFFSET = 64
TEMPLATE_SIZE = 28


def validate_operator_name(name):
    """Return a name safe for both EF-SPN and the original idle formatter."""
    if (not isinstance(name, str) or not 1 <= len(name) <= 16
            or any(not 0x20 <= ord(char) <= 0x7e for char in name)):
        raise ValueError('sim.operator_name must be 1 to 16 printable ASCII characters')
    if '%' in name:
        raise ValueError("sim.operator_name cannot contain '%': the firmware operator formatter treats it as a directive")
    return name


def encode_operator_block(name):
    """Build a bounded ASCII record with the complete configured name.

    The original idle path formats the short field, which holds ten characters.
    Its separate literal template retains the full SIM provider name; the
    original idle formatter still limits output to eleven characters. Neither
    firmware strings nor LCD pixels are modified.
    """
    encoded = validate_operator_name(name).encode('ascii')
    result = bytearray(OPERATOR_BLOCK_SIZE)
    # Byte zero selects the native ASCII-to-display-character conversion.
    result[LONG_NAME_OFFSET:LONG_NAME_OFFSET + len(encoded)] = encoded
    short = encoded[:SHORT_NAME_SIZE - 1]
    result[SHORT_NAME_OFFSET:SHORT_NAME_OFFSET + len(short)] = short
    result[TEMPLATE_OFFSET:TEMPLATE_OFFSET + len(encoded)] = encoded
    return bytes(result)
