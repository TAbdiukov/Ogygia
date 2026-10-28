"""OT756 native diagnostic copy/checksum RPC, independent of emulator memory APIs.

The link must implement exchange(payload: bytes) -> bytes. Commands are issued
one at a time; no firmware identity, guessed flash size or memory alias is used.
"""
from struct import pack, unpack_from


# Original B46D18 reserves count+29 bytes for this C0 command-3 reply and
# rejects allocations above 0x405. This bound is static protocol evidence;
# raising the client limit does not establish native UART acceptance by itself.
MAX_BLOCK = 0x405 - 29


class RPCError(ValueError):
    """A native reply is malformed, failed, or does not verify its data."""


def _range(address, count):
    if (type(address) is not int or type(count) is not int
            or not 0 <= address < 1 << 32 or not 1 <= count <= MAX_BLOCK
            or address + count >= 1 << 32):
        raise ValueError(f'Require a 32-bit address and 1..{MAX_BLOCK} bytes without wrapping')


def copy_request(address, count):
    """Command 3 takes SOURCE, allocated destination, byte count, status output.

Its wrapper swaps r0/r1 before calling the native copy import. Tag 5 asks the
native dispatcher to allocate the destination as part of its reply, avoiding
any assumption about a safe scratch RAM address.
"""
    _range(address, count)
    return (b'\xc0\x03\x02' + pack('<I', address) + b'\x05'
            + pack('<H', count) + b'\x01' + pack('<H', count) + b'\x08')


def checksum_request(address, count):
    """Command 0x29 returns one's-complement additive checksum of [start,end)."""
    _range(address, count)
    return b'\xc0\x29\x02' + pack('<I', address) + b'\x02' + pack('<I', address + count) + b'\x07'


def checksum16(data):
    return (0xffff - sum(data)) & 0xffff


def parse_copy_reply(reply, count):
    if type(count) is not int or not 1 <= count <= MAX_BLOCK:
        raise ValueError(f'Require a block length of 1..{MAX_BLOCK} bytes')
    if type(reply) is not bytes or not reply.startswith(b'\xc0\x03'):
        raise RPCError('Reply is not native diagnostic copy command 3')
    at = 2
    # The original dispatcher inserts 1..3 tag-0x0a alignment bytes before its
    # tag-3 output buffer. Accept zero too for compatible native dispatchers.
    while at < len(reply) and reply[at] == 0x0a and at < 5:
        at += 1
    if at + 3 > len(reply) or reply[at] != 3:
        raise RPCError('Missing native copy output buffer')
    size = unpack_from('<H', reply, at + 1)[0]
    at += 3
    if size != count or at + size + 5 != len(reply):
        raise RPCError('Native copy reply length differs from the requested block')
    data = reply[at:at + size]
    at += size
    if reply[at] != 8:
        raise RPCError('Missing native copy status')
    status = unpack_from('<I', reply, at + 1)[0]
    if status:
        raise RPCError(f'Native copy failed with status 0x{status:08x}')
    return data


def parse_checksum_reply(reply):
    if type(reply) is not bytes or len(reply) != 5 or reply[:3] != b'\xc0\x29\x07':
        raise RPCError('Malformed native checksum command 0x29 reply')
    return unpack_from('<H', reply, 3)[0]


class DiagnosticReader:
    """Read-only commands over an already initialized native diagnostic link."""

    def __init__(self, link, *, verify_checksum=True):
        if type(verify_checksum) is not bool:
            raise ValueError('verify_checksum must be an explicit boolean')
        self.link = link
        self.verify_checksum = verify_checksum

    def read_block(self, address, count):
        data = parse_copy_reply(self.link.exchange(copy_request(address, count)), count)
        if not self.verify_checksum:
            # Framing/XOR and native status/count still belong to the link and
            # reply parser. Acquisition must independently repeat whole blocks.
            return data
        expected = parse_checksum_reply(self.link.exchange(checksum_request(address, count)))
        if checksum16(data) != expected:
            raise RPCError(f'Independent native checksum mismatch at 0x{address:08x}')
        return data
