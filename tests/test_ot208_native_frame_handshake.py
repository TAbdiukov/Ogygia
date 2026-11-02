"""Known frame-kick1 must reach the native handshake assertion unchanged.

Zero/1234 are isolated comparison inputs only. These tests supply no live DSP
completion, override flag or runtime policy and do not execute calibration.
"""
import os
import struct

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
import unicorn.arm_const as arm

from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from test_ot208_sherif import build_context


MARKER, CONSUMER, ASSERTION = 0x50000232, 0x08197418, 0x081D3EAC
SP, RETURN = 0x40008000, 0x40009000
PRODUCER, PRODUCER_SOURCE, PRODUCER_SIZE = 0x400031F8, 0x0827F788, 0xF4


@pytest.fixture(scope='module')
def image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    return load_unlocked(path)[0].data


def native_consumer(image, *, marker=1, override_bit=0, authored_producer=False):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000),
                          (0x40000000, 0xA000), (0x50000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0xB9E36, struct.pack('<H', override_bit))
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for n in range(15):
        cpu.reg_write(ids[n], 0x1000 + n)
    memory = build_context(image)['memory'] if authored_producer else None
    reads, writes, stops = [], [], []
    def read(cpu, access, address, width, value, user):
        if address >= 0x50000000:
            assert (address, width) == (MARKER, 2)
            response = memory.read_override(address, width) if memory is not None else marker
            cpu.mem_write(address, struct.pack('<H', response))
            reads.append((address, width, response))
    def write(cpu, access, address, width, value, user):
        if address >= 0x50000000:
            assert memory is not None and (address, width, value) == (MARKER, 2, 1)
            pc = cpu.reg_read(ids[15])
            assert pc == 0x400032B0 and memory.write_override(address, width, value, pc=pc)
            writes.append((address, width, value, pc))
    def code(cpu, pc, width, user):
        if pc in (ASSERTION, RETURN):
            stops.append(pc)
            cpu.emu_stop()  # Observe before executing the assertion handler or fixture return.
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    if memory is not None:
        assert memory.try_activate() and memory.word_known_mask(MARKER) == 0
        with pytest.raises(Trap, match='no prior MCU-authored value'):
            memory.read_override(MARKER, 2)
        offset = PRODUCER_SOURCE - 0x08000000
        cpu.mem_write(PRODUCER, image[offset:offset + PRODUCER_SIZE])
        cpu.reg_write(ids[6], 0x50000220)
        # Execute native MOVS/STRH only, without the earlier opaque read.
        cpu.emu_start(0x400032AF, 0x400032B2, count=2)
        assert memory.word_known_mask(MARKER) == 0xFFFF
        assert memory.known_words[MARKER] == 1
    cpu.reg_write(ids[13], SP)
    cpu.reg_write(ids[14], RETURN | 1)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xF0000033)
    cpu.emu_start(CONSUMER | 1, RETURN + 2, count=100)
    assert len(stops) == 1 and reads == [(MARKER, 2, 1 if authored_producer else marker)]
    return dict(cpu=cpu, ids=ids, stop=stops[0], reads=reads, writes=writes, memory=memory,
                arguments=tuple(cpu.reg_read(ids[n]) for n in range(4)),
                lr=cpu.reg_read(ids[14]), sp=cpu.reg_read(ids[13]))


def test_actual_native_frame_kick_mcu1_remains_known_and_reaches_assertion(image):
    result = native_consumer(image, authored_producer=True)
    assert result['writes'] == [(MARKER, 2, 1, 0x400032B0)]
    assert result['stop'] == ASSERTION and result['lr'] == 0x0819748F
    assert result['arguments'][2:] == (3912, 1)
    filename = result['arguments'][1] - 0x08000000
    assert image[filename:filename + 32].split(b'\0', 1)[0] == b'l1\\l1d\\m12160.c'
    assert result['memory'].word_known_mask(MARKER) == 0xFFFF
    assert result['memory'].known_words[MARKER] == 1  # No fabricated acknowledgement/clear.


@pytest.mark.parametrize('marker,override_bit,expected', [
    (1, 0, ASSERTION), (0, 0, RETURN), (0x1234, 0, RETURN), (1, 1, RETURN),
])
def test_isolated_native_marker_comparisons_and_override_bit_are_distinct(image, marker, override_bit, expected):
    result = native_consumer(image, marker=marker, override_bit=override_bit)
    assert result['stop'] == expected and result['writes'] == []
    assert result['cpu'].mem_read(0xB9E36, 2) == struct.pack('<H', override_bit)
    if expected == ASSERTION:
        assert result['arguments'][2:] == (3912, 1) and result['lr'] == 0x0819748F
    else:
        assert result['sp'] == SP  # Native return and frame cleanup, without handler replacement.
