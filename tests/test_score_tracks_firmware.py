"""Original score-pointer semantics using external firmware and synthetic notes.

Set W5200_FIRMWARE to the runtime image. Only parser routines execute here:
there are no MMIO mappings, HLE callbacks, firmware patches, or captured assets.
"""
from binascii import crc_hqx
import os
import struct

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import (
    UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
)

from w5200.loader import Firmware


pytestmark = pytest.mark.skipif(
    not os.environ.get("W5200_FIRMWARE"),
    reason="Set W5200_FIRMWARE to an external runtime firmware image",
)

MEDIA = 0x08160314
TRACK_TABLE = 0x0815FF9C
INPUT = 0x08010000
ERROR = 0x0800F000
STACK = 0x087FF000
RETURN = 0x09000000


def _chunk(tag, content):
    return tag + len(content).to_bytes(4, "big") + content


def _synthetic_score(track_count):
    # Independently constructed inert Yamaha setup, not the handset's patch.
    # The native parser requires its format marker for MTR1..4 containers.
    setup = bytes((255, 240, 18, 67, 3, 0, 0, 3)) + bytes(12) + bytes((247,))
    prelude = b"".join(bytes((0, 0, operation, value)) for operation, value in (
        (0x31, 0), (0x30, 2), (0x37, 127), (0x32, 0),
    ))
    tracks = []
    for track_id in range(1, track_count + 1):
        # One synthetic note per track, lasting 10 * 10 ms; no stored melody.
        sequence = prelude + bytes((0, 0x28 + track_id, 10, 10, 255, 0)) + bytes(4)
        body = bytes((0, 0, 0x10, 0x10, 0xAA, 0xAA))
        if track_id == 1:
            body += _chunk(b"Mtsu", setup)
        body += _chunk(b"Mtsq", sequence)
        tracks.append(_chunk(b"MTR" + bytes((track_id,)), body))
    payload = _chunk(b"CNTI", bytes(5)) + b"".join(tracks)
    data = b"MMMD" + (len(payload) + 2).to_bytes(4, "big") + payload
    return data + (crc_hqx(data, 0xFFFF) ^ 0xFFFF).to_bytes(2, "big")


class OriginalScoreParser:
    def __init__(self):
        self.firmware = Firmware(os.environ["W5200_FIRMWARE"])
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.cpu.mem_map(self.firmware.base, (len(self.firmware.data) + 4095) & ~4095)
        self.cpu.mem_write(self.firmware.base, self.firmware.data)
        self.cpu.mem_map(0x08000000, 0x800000)
        self.cpu.mem_map(RETURN, 4096)

    def call(self, file_offset, args=(), fifth=0):
        cpu = self.cpu
        cpu.reg_write(UC_ARM_REG_CPSR, 0x30)  # Isolated Thumb routine ABI.
        cpu.reg_write(UC_ARM_REG_SP, STACK)
        cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        cpu.mem_write(STACK, struct.pack("<I", fifth))
        for register, value in zip(
            (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args,
        ):
            cpu.reg_write(register, value)
        address = self.firmware.base + file_offset - self.firmware.payload_offset
        cpu.emu_start(address | 1, RETURN, count=1_000_000)
        assert cpu.reg_read(UC_ARM_REG_PC) == RETURN, "Original parser exceeded instruction budget"
        return cpu.reg_read(UC_ARM_REG_R0)


@pytest.mark.parametrize("track_count", [1, 4], ids=["absent-tracks", "normalized-last-slot"])
def test_original_parser_accepts_absent_tracks_and_normalizes_track_ids(track_count):
    parser = OriginalScoreParser()
    cpu = parser.cpu
    # Verify original initialization rather than relying on Unicorn's zero RAM.
    cpu.mem_write(MEDIA, bytes((0xA5,)) * 44)
    assert parser.call(0x20FC9C) == 0
    assert bytes(cpu.mem_read(MEDIA + 4, 20)) == bytes(20)
    assert bytes(cpu.mem_read(MEDIA + 36, 4)) == bytes(4)

    data = _synthetic_score(track_count)
    cpu.mem_write(INPUT, data)
    cpu.mem_write(ERROR, bytes((0xA5,)) * 4)
    assert parser.call(0x20FD44, (0, INPUT, len(data), 0), fifth=ERROR) == MEDIA
    assert bytes(cpu.mem_read(ERROR, 4)) == bytes(4)

    descriptor = bytes(cpu.mem_read(MEDIA, 44))
    pointers = struct.unpack_from("<5I", descriptor, 4)
    first = TRACK_TABLE + 64
    expected = ((first, 0, 0, 0, 0) if track_count == 1 else
                (first, first + 64, first + 128, first + 192, first + 192))
    assert pointers == expected
    assert descriptor[36] == (1 << track_count) - 1
    assert descriptor[40] == 1
    # This original validator skips absent slots using the presence bitmask.
    assert parser.call(0x210210, (MEDIA,)) == 100
    for pointer in pointers[:track_count]:
        assert struct.unpack("<H", cpu.mem_read(pointer + 44, 2))[0] == 0xAAAA
        assert struct.unpack("<I", cpu.mem_read(pointer + 48, 4))[0] == 10
