"""Original B7 ID filtering and .SEQ word boundaries, without DSP replies."""
import struct

import pytest

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import ResourceAbiMachine, firmware  # noqa: F401


@pytest.fixture
def sound(firmware):
    machine = ResourceAbiMachine(CPUModel('TI925T'),
        reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    machine.load_image(firmware, format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'isolated sound RAM', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'isolated return/stack', 'rwx', 0))
    machine.actions = []
    machine.action_active = False

    def query_action(uc, address, size, data):
        assert machine.cpu.reg(0) == 6
        machine.actions.append(('query', 6))
        machine.write(machine.cpu.reg(1), bytes((machine.action_active,)))
        machine.cpu.return_call(0)

    def schedule_action(uc, address, size, data):
        machine.actions.append(('schedule', machine.cpu.reg(0)))
        machine.cpu.return_call(1)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'native sound handler returned')
        uc.emu_stop()

    # Only the action registry/scheduler boundaries are fixture stand-ins.
    # The B7 load, comparisons, branches and state8 store execute unchanged.
    hooks = [machine._code_hook(query_action, 0x03CDB2FC),
             machine._code_hook(schedule_action, 0x03CD8530),
             machine._code_hook(returned, 0x00100000)]

    def call(pc, *args):
        machine.cpu.set_reg(13, 0x00100FF0)
        machine.cpu.set_reg(14, 0x00100001)
        for index, value in enumerate(args):
            machine.cpu.set_reg(index, value)
        machine.cpu.branch(pc | 1)
        assert machine.run(1, quantum=1000) == 'native sound handler returned'
        assert machine.cpu.reg(13) == 0x00100FF0
        return machine.cpu.reg(0)

    machine.call = call
    yield machine
    for hook in hooks:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('identifier', [0, 1, 0x7F, 0xFF])
@pytest.mark.parametrize('active', [False, True])
def test_original_b7_matching_id_enters_completion_state_and_ensures_action6(sound, identifier, active):
    packet = 0x03010000
    sound.w32(0x03097728, packet)
    sound.write(packet, struct.pack('<HH', 0x02B7, identifier))
    sound.write(0x03098715, b'\3')
    sound.write(0x03098733, bytes((identifier,)))
    sound.action_active = active
    sound.call(0x03CD8C28)
    assert sound.read(0x03098715, 1) == b'\10'
    expected = [('query', 6)] + ([] if active else [('schedule', 0xAA55AA55)])
    assert sound.actions == expected
    assert sound.read(packet, 4) == struct.pack('<HH', 0x02B7, identifier)
    assert sound.read(0x03098733, 1) == bytes((identifier,))


@pytest.mark.parametrize('state,kind,expected_id,received_id', [
    (0, 0, 0, 0), (3, 1, 0, 0), (3, 0, 0, 1),
    (3, 0, 1, 0), (3, 0, 0xFF, 0xFFFF), (3, 0, 0, 0x100),
])
def test_original_b7_unmatched_or_inactive_stream_does_not_complete(sound, state, kind, expected_id, received_id):
    packet = 0x03010000
    sound.w32(0x03097728, packet)
    sound.write(packet, struct.pack('<HH', 0x02B7, received_id))
    sound.write(0x03098715, bytes((state,)))
    sound.write(0x0309872B, bytes((kind,)))
    sound.write(0x03098733, bytes((expected_id,)))
    before = sound.read(0x03098714, 0x30)
    sound.call(0x03CD8C28)
    assert sound.actions == []
    assert sound.read(0x03098714, 0x30) == before


@pytest.mark.parametrize('column', range(14))
def test_original_receive_dispatch_table_calls_b7_handler_in_every_column(sound, column):
    raw = sound.firmware.data
    sound.memory.map(MemoryRegion(0, 0x40000, 'original copied receive dispatcher', 'rwx', 0))
    for start, end in ((0xC6A4, 0xCCB8), (0x2EDE8, 0x2EDF8), (0x31B50, 0x31B88)):
        sound.write(start, raw[0x507188 + start:0x507188 + end])
    packet = 0x03010000
    sound.w32(0x03097728, packet)
    sound.write(packet, struct.pack('<HH', 0x02B7, 0x73))
    sound.write(0x03098715, b'\3')
    sound.write(0x03098733, b'\x73')

    def dispatched(uc, address, size, data):
        sound.pending = ('stop', 'native sound handler returned')
        uc.emu_stop()

    hook = sound._code_hook(dispatched, 0xC7CA)
    try:
        # Start at the already-filtered B7 branch. Original table arithmetic,
        # target load, ARM/Thumb call trampoline and complete B7 handler run.
        sound.call(0xC7AC, column, 0xB7, 0x0309772C)
    finally:
        sound.uc.hook_del(hook)
    assert sound.read(0x0309772C, 1) == bytes((0xB7 - 0x81,))
    assert sound.u32(0x03093DF4) == 0x03CD8C29
    assert sound.read(0x03098715, 1) == b'\10'
    assert sound.actions == [('query', 6), ('schedule', 0xAA55AA55)]


def test_original_seq_scanner_finds_final_word_on_instruction_boundary(sound):
    raw = sound.firmware.data
    assert raw[0xFB880:0xFB884] == b'.SEQ'
    section = raw[0xFB898:0xFB8A0]
    assert section[0] & 0x3F == 0x1E and section[2] & 0x3F == 1
    length = int.from_bytes(section[3:6], 'little') * 2 - 8
    assert length == 100
    data = raw[0xFB8A0:0xFB8A0 + length]
    assert data[-2:] == b'\xfe\1'
    source, count = 0x03010000, 0x03011000
    sound.write(source, data)
    sound.w32(count, length // 2)
    assert sound.call(0x03C03CB0, 0x01FE, source, count) == 1
    assert sound.u32(count) == 49


@pytest.mark.parametrize('two_word_opcode', [2, 0x17])
def test_original_seq_scanner_skips_matching_value_in_parameter_word(sound, two_word_opcode):
    source, count = 0x03010000, 0x03011000
    sound.write(source, struct.pack('<4H', two_word_opcode, 0x01FE, 0x0016, 0x01FE))
    sound.w32(count, 4)
    assert sound.call(0x03C03CB0, 0x01FE, source, count) == 1
    assert sound.u32(count) == 3


@pytest.mark.parametrize('repetitions', [1, 2])
def test_original_seq_staging_retains_final_word_only_on_last_repetition(sound, repetitions):
    raw = sound.firmware.data
    sound.memory.map(MemoryRegion(0x20000, 0x20000, 'original relocated copy helpers', 'rwx', 0))
    sound.write(0x20000, raw[0x527188:0x547188])
    data = raw[0xFB8A0:0xFB904]
    source, output = 0x03010000, 0x03011000
    sound.write(source, data)
    sound.w32(0x0307EBAC, output)
    sound.w32(0x0307EBBC, source)
    sound.w32(0x0307EBC8, len(data))
    sound.write(0x0307EBE1, b'\1')
    sound.write(0x0307EBE3, bytes((repetitions,)))
    sound.call(0x03C03CF4, 0)
    expected = data[:-2] * (repetitions - 1) + data
    assert sound.read(output, len(expected)) == expected
    assert int.from_bytes(sound.read(0x0307EBB0, 2), 'little') == len(expected)
    assert sound.read(0x0307EBB2, 2) == bytes(2)
    assert sound.u32(0x0307EBCC) == len(data)
    assert sound.read(0x0307EBE3, 1) == b'\0'
    assert sound.read(0x0307EBD9, 1) == b'\xff'
