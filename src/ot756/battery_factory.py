"""Explicit full-battery calibration overlay for the supported OT756 image.

Only factory1351's row1 high threshold and its native block checksum change.
The physical image, other rows, voltage conversion/gauge anchors and NOR deltas
remain original. This is virtual calibration, not recovered electrical data.
"""
from hashlib import sha256
from struct import unpack_from, pack

from .firmware import validate_image

POLICY = 'ot756-full-battery-factory-row1-v1'
BANK_BASE = 0x02800000
HEADER, PAYLOAD, PAYLOAD_SIZE = 0x02FFC000, 0x02FFC034, 0x2870
INDEX, DATA, FIELD = 0x03FCC474, 0x02FFCDD8, 0x1351
ROW1_HIGH, OLD_HIGH, FULL_HIGH = 0x02FFCF42, 1418, 1785
# These exact two patches are derived and checked below, never persisted.
PATCHES = ((0x7FC00E,b'\xDA\x20'),(0x7FCF42,b'\xF9\x06'))
# Original native validity, checksum, conversion, gauge and forced-type consumers.
CODE = (
    (0xB4766C,0x48,'c874e47d5050a6915a5b8b7d0171669a1f5b174472f418d0fe3dc2c26b61a646'),
    (0xB47C06,0x80,'c7cbbba9a77c837705ecd45fdacdc6862054b2a8899494ed764452fe1f27324e'),
    (0xB3F8A2,0x1CC,'0270bda508eb20dfa13659b96e3235b03e0fcb50dc3d63d0b9ed4c05a7c1d9b6'),
    (0xB3FF38,0xA0,'c3b838b1ad9a9254a8a28993135b17766cce806154c110fe09290bbb92829c94'),
    (0xB47C90,0x60,'176b7700053778c78628a19cd9c5df13ccb0b94a379e1e59f596a340c5494280'))


def validate_overlay(value):
    if (type(value) is not tuple or len(value) not in (0,2)
            or any(type(pair) is not tuple or len(pair)!=2 or type(pair[0]) is not int
                   or type(pair[1]) is not bytes for pair in value)
            or value and value!=PATCHES):
        raise ValueError('Invalid OT756 immutable battery factory overlay')
    return value


def build_overlay(raw_image, enabled):
    if type(enabled) is not bool or type(raw_image) is not bytes:
        raise ValueError('OT756 battery factory policy requires immutable image/exact boolean')
    validate_image(raw_image)
    if not enabled:return ()
    for start,size,digest in CODE:
        if sha256(raw_image[start:start+size]).hexdigest()!=digest:
            raise ValueError('OT756 original battery factory consumer changed')
    raw=lambda address:address-BANK_BASE
    header,payload=raw(HEADER),raw(PAYLOAD)
    if (unpack_from('<I',raw_image,header+8)[0]!=PAYLOAD_SIZE
            or unpack_from('<H',raw_image,header+0xC)[0]!=0xAA55):
        raise ValueError('OT756 original factory header extent/magic changed')
    body=raw_image[payload:payload+PAYLOAD_SIZE]
    if len(body)!=PAYLOAD_SIZE or unpack_from('<H',raw_image,header+0xE)[0]!=(~sum(body))&0xFFFF:
        raise ValueError('OT756 original factory checksum changed')
    index=INDEX-0x03000000
    if (unpack_from('<HHH',raw_image,index+4)!=(0x13,0x1002,112)
            or unpack_from('<HH',raw_image,raw(DATA)+4)!=(0x13,0x1001)):
        raise ValueError('OT756 original factory tag13/index schema changed')
    first,last=unpack_from('<HH',raw_image,index+0xA+2*(FIELD&255))
    if DATA+4+first!=ROW1_HIGH-2 or last-first!=8:
        raise ValueError('OT756 original 1351 four-row extent changed')
    if unpack_from('<4H',raw_image,raw(DATA)+4+first)!=(1785,1418,1418,1418):
        raise ValueError('OT756 original 1351 calibration rows changed')
    changed=bytearray(body);at=ROW1_HIGH-PAYLOAD
    changed[at:at+2]=pack('<H',FULL_HIGH)
    derived=((raw(HEADER)+0xE,pack('<H',(~sum(changed))&0xFFFF)),
             (raw(ROW1_HIGH),pack('<H',FULL_HIGH)))
    if derived!=PATCHES:raise ValueError('OT756 battery factory derived checksum mismatch')
    return validate_overlay(derived)
