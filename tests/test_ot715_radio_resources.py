"""External native RF getters and bounded virtual data, without RF service."""
import struct

import pytest

from ot715.radio_resources import RADIO_FIELDS, RADIO_GETTERS, RADIO_INDICES, RADIO_METADATA
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware


@pytest.fixture
def radio(abi):
    # Original relocated wrappers execute; only the inherited resource mutex
    # boundary uses the isolated ABI fixture's declared stand-in.
    for start, length in ((0x16000, 0x2000), (0x2F000, 0x2000)):
        abi.memory.map(MemoryRegion(start, length, 'original copied RF fixture', 'rwx', 0))
        abi.write(start, abi.firmware.data[start+0x507188:start+0x507188+length])
    assert abi.call(0x16F2E) == 0
    handles = struct.unpack('<3H', abi.read(0x030986B4, 6))
    assert len(set(handles)) == 3
    assert tuple(int.from_bytes(abi.read(0x0308432C + handle*16, 2), 'little')
                 for handle in handles) == (0x20, 0x21, 0x22)
    yield abi


def native_getter(machine, identifier, *, changed_caller=False, changed_output=False):
    caller, output = RADIO_GETTERS[identifier]
    return_pc = caller+4

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'returned RF getter')
        uc.emu_stop()

    hook = machine._code_hook(returned, return_pc)
    try:
        machine.cpu.set_reg(13, 0x00100FF0)
        machine.cpu.set_reg(14, caller+5 + (2 if changed_caller else 0))
        machine.cpu.set_reg(0, identifier)
        machine.cpu.set_reg(1, output + (4 if changed_output else 0))
        machine.cpu.branch(0x16F97)
        assert machine.run(1, quantum=10000) == 'returned RF getter'
        assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == 0x00100FF0
    finally:
        machine.uc.hook_del(hook)
    return machine.u32(output)


def test_original_compiled_rf_metadata_proves_each_declared_extent(radio):
    for tag, (address, count) in RADIO_METADATA.items():
        assert struct.unpack('<HHH', radio.read(address+4, 6)) == (tag, 0x1002, count)
        assert struct.unpack('<'+str(count+1)+'H', radio.read(address+10, 2*(count+1))) == RADIO_INDICES[tag]
        assert tuple(len(RADIO_FIELDS[tag][i]) for i in range(count)) == tuple(
            b-a for a,b in zip(RADIO_INDICES[tag], RADIO_INDICES[tag][1:]))
    assert RADIO_FIELDS[0x20][0x0A] == RADIO_FIELDS[0x20][0x0B] == b'\0'+b'\xff'*10
    assert RADIO_FIELDS[0x20][0x0C] == b'\xff\xff'*10
    assert all(RADIO_FIELDS[0x21][index][:2] == b'\0\1' for index in (0,4,8))
    assert all(int.from_bytes(RADIO_FIELDS[0x21][index][:2], 'little') >> 8 == 1
               for index in (0, 4, 8))


def test_all_proved_original_rf_initializers_cache_native_typed_pointers(radio):
    for identifier in RADIO_GETTERS:
        pointer = native_getter(radio, identifier)
        expected = RADIO_FIELDS[identifier>>8][identifier & 255]
        assert radio.read(pointer, len(expected)) == expected
    assert radio.factory_fallback.radio_resources.reads == len(RADIO_GETTERS)
    # The original successful release routine consumes exactly these three
    # independently allocated references; no resource handle was supplied.
    assert radio.call(0x16F66) == 0
    assert all(radio.read(0x0308432C+16*handle, 16) == bytes(16)
               for handle in struct.unpack('<3H', radio.read(0x030986B4, 6)))


@pytest.mark.parametrize('mutation', ['caller', 'output', 'cached-handle', 'code', 'metadata', 'data'])
def test_rf_data_cannot_be_borrowed_by_changed_context_or_payload(radio, mutation):
    identifier = 0x2117
    if mutation == 'cached-handle':
        radio.write(0x030986B6, b'\x31\0')
    elif mutation == 'code':
        radio.write(0x03CB8F5A, b'\0\0')
    elif mutation == 'metadata':
        radio.write(RADIO_METADATA[0x21][0]+10, b'\x05\0')
    elif mutation == 'data':
        record = next(row for row in radio.factory_fallback.records if row['tag']==0x21)
        radio.write(record['node']+4+RADIO_INDICES[0x21][0x17], b'\1')
    with pytest.raises(Trap):
        native_getter(radio, identifier, changed_caller=mutation=='caller', changed_output=mutation=='output')


@pytest.mark.parametrize('identifier', [0x210C, 0x210D])
def test_unobserved_rf_field_getters_remain_rejected(radio, identifier):
    handle = int.from_bytes(radio.read(0x030986B6, 2), 'little')
    with pytest.raises(Trap, match='proved native initializer getter'):
        radio.call(0x03C215BC, handle, identifier, 0x00100080)


def test_rf_metadata_length_does_not_grant_additional_data_consumer(radio):
    handle = int.from_bytes(radio.read(0x030986B6, 2), 'little')
    assert radio.call(0x03C21620, handle, 0x210C, 0x00100080) == 0
    assert radio.u32(0x00100080) == 2
    with pytest.raises(Trap, match='initializer owner'):
        radio.call(0x03C215BC, handle, 0x2117, 0x00100080)


def test_identical_relocated_saved_rf_record_cannot_change_immutable_owner(radio):
    row=next(row for row in radio.factory_fallback.records if row['tag']==0x20)
    radio.write(0x0301D000,radio.read(row['node'],row['size']))
    row['node']=0x04001D00
    with pytest.raises(Trap,match='record extent'):
        radio.factory_fallback.radio_resources.validate()


@pytest.mark.parametrize('serial_cable',[False,True])
def test_fixed_rf_record_layout_matches_native_constructor_for_cable_variants(firmware,tmp_path,serial_cable):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    from ot715.radio_resources import RADIO_NODE_OFFSETS
    from ot715.factory_resources import SYNTHETIC_BASE
    from ot715.state import dispose
    m=OT715Machine(firmware,native_hooks='auto',output_dir=tmp_path,
                  profile=OT715Profile(serial_cable=serial_cable))
    try:
        rows={r['tag']:r['node'] for r in m.factory_fallback.records if r['tag'] in RADIO_NODE_OFFSETS}
        assert rows=={tag:SYNTHETIC_BASE+offset for tag,offset in RADIO_NODE_OFFSETS.items()}
        m.factory_fallback.radio_resources.validate_state()
    finally: dispose(m)
