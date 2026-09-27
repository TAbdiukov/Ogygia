"""Original resource wrapper and serial divisor/configuration instructions."""
import struct

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.async_serial import AsyncSerialPort
from ot715.serial_baud import CALLER_REGISTERS, HANDLE_GLOBAL, PORT_STATE, RETURN_PC
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def serial(abi):
    raw = abi.firmware.data
    abi.memory.map(MemoryRegion(0, 0x40000, 'original relocated driver/helpers', 'rwx', 0))
    abi.write(0, raw[0x507188:0x547188])
    abi.write(0, raw[0x200000:0x201000])
    handle = open_tag(abi, 0x13)
    abi.write(0x03084322, struct.pack('<H', handle))
    abi.w32(HANDLE_GLOBAL, 1)
    # Isolated fixture supplies an already opened port, with the configuration
    # and128-byte ring capacities established by the real cold-reset opener.
    # No configuration routine, resource result or divider is replaced.
    base = 0x03081F50 + 0x10DC
    abi.w32(base, AsyncSerialPort.BASE)
    abi.write(base + 0x1A, bytes((1, 0, 1, 0, 0x29, 0, 0, 0, 3, 0, 0, 3)))
    for offset in (0x2C, 0x1060):
        abi.write(base + offset + 0x18, struct.pack('<H', 128))
    abi.serial_port = AsyncSerialPort(offline=True)
    abi.map_device(0x0600A000, 0x1000, abi.serial_port, 'fixture serial channel1')

    def returned(uc, address, size, data):
        abi.pending = ('stop', 'native serial configured')
        uc.emu_stop()

    abi._code_hook(returned, RETURN_PC)
    abi.serial_handle = handle
    yield abi


def begin_serial(machine):
    machine.cpu.set_reg(13, 0x00100FF0)
    for index, value in enumerate(CALLER_REGISTERS, 4):
        machine.cpu.set_reg(index, value)
    machine.cpu.branch(0x03C1FEBB)


def test_original_getter_byte_load_baud_switch_and_hardware_stores(serial):
    begin_serial(serial)
    assert serial.run(1, quantum=10000) == 'native serial configured'
    guard = serial.factory_fallback.serial_baud
    assert guard.loads == guard.applications == 1
    assert guard.snapshot()['phase'] is None
    assert serial.u32(0x00100FF0) == 7
    port = serial.serial_port
    assert port.values == {port.DIVISOR_LOW: 0x29, port.DIVISOR_HIGH: 0,
                           port.LINE_CONTROL: 0x70, port.CONTROL: 0}
    assert port.writes == 3
    assert serial.cpu.reg(0) == 0
    assert serial.cpu.reg(13) == 0x00100FF0
    assert serial.factory_fallback.read_ids["0x131e"] == 1
    for address, expected in guard.code + guard.low_code:
        assert serial.read(address, len(expected)) == expected


@pytest.mark.parametrize('mutation', ['caller', 'handle', 'mode', 'record', 'selector',
                                     'caller-code', 'copied-code', 'port', 'deferred-config'])
def test_serial_selector_does_not_escape_its_original_configuration_context(serial, mutation):
    begin_serial(serial)
    guard = serial.factory_fallback.serial_baud
    if mutation == 'caller':
        serial.cpu.set_reg(4, 0)
    elif mutation == 'handle':
        serial.w32(HANDLE_GLOBAL, 0)
    elif mutation == 'mode':
        serial.uc.reg_write(UC_ARM_REG_CPSR, (serial.cpu.cpsr & ~31) | 0x1F)
        serial.cpu.set_reg(13, 0x00100FF0)
    elif mutation == 'port':
        serial.w32(PORT_STATE, 0x0600A000)
    elif mutation == 'deferred-config':
        serial.write(PORT_STATE + 0x1082, b'\1')
    else:
        address = {'record': guard.record[0] + 8, 'selector': guard.pointer,
                   'caller-code': 0x03C1FEC0, 'copied-code': 0x6E90}[mutation]
        serial.write(address, bytes((serial.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='serial baud131E'):
        serial.run(1, quantum=10000)
    assert serial.serial_port.writes == 0
    assert guard.loads == guard.applications == 0


@pytest.mark.parametrize('mutation', ['output', 'wrapper-return', 'caller-return', 'unaligned', 'duplicate'])
def test_getter_requires_original_stack_output_and_one_active_call(serial, mutation):
    begin_serial(serial)
    guard = serial.factory_fallback.serial_baud
    cpu = serial.cpu
    stack = cpu.reg(13) - 8
    cpu.set_reg(13, stack)
    cpu.set_reg(14, 0x03C2187D)
    cpu.set_reg(2, stack)
    serial.w32(stack + 4, 0x03C1FEC1)
    if mutation == 'output':
        cpu.set_reg(2, stack + 8)
    elif mutation == 'wrapper-return':
        cpu.set_reg(14, 0x03C21847)
    elif mutation == 'caller-return':
        serial.w32(stack + 4, 0x03C1FEC3)
    elif mutation == 'unaligned':
        cpu.set_reg(13, stack + 1)
        cpu.set_reg(2, stack + 1)
    else:
        guard.field(length=False)
    with pytest.raises(Trap, match='exact native serial caller and output slot'):
        guard.field(length=False)
    assert serial.serial_port.writes == 0


@pytest.mark.parametrize('mutation', ['pointer', 'selector-argument', 'apply-register', 'returned-value'])
def test_original_consumers_are_checked_after_getter(serial, mutation):
    guard = serial.factory_fallback.serial_baud
    begin_serial(serial)
    cpu = serial.cpu
    stack = cpu.reg(13)
    guard._stack, guard._phase = stack, 'getter'
    cpu.set_reg(0, guard.pointer)
    cpu.branch(0x03C1FEC1)
    if mutation == 'pointer':
        cpu.set_reg(0, guard.pointer + 1)
        with pytest.raises(Trap, match='byte pointer'):
            guard.load(serial.uc, 0x03C1FEC0, 2, None)
    else:
        guard.load(serial.uc, 0x03C1FEC0, 2, None)
        for index, value in enumerate((1, 3, 0, 0)):
            cpu.set_reg(index, value)
        serial.w32(stack, 7)
        cpu.set_reg(14, RETURN_PC + 1)
        cpu.branch(0x03C41801)
        if mutation == 'selector-argument':
            serial.w32(stack, 6)
        elif mutation == 'apply-register':
            cpu.set_reg(1, 2)
        if mutation != 'returned-value':
            with pytest.raises(Trap, match='configuration arguments'):
                guard.apply(serial.uc, 0x03C41800, 2, None)
        else:
            guard.apply(serial.uc, 0x03C41800, 2, None)
            cpu.branch(RETURN_PC + 1)
            cpu.set_reg(0, 0xFFFFFFFA)
            with pytest.raises(Trap, match='did not complete'):
                guard.returned(serial.uc, RETURN_PC, 2, None)
    assert guard.applications == 0
    assert serial.serial_port.writes == 0


def test_serial_field_has_one_byte_length_but_direct_getter_is_rejected(abi):
    handle = open_tag(abi, 0x13)
    assert abi.call(0x03C21620, handle, 0x131E, 0x00100084) == 0
    assert abi.u32(0x00100084) == 1
    with pytest.raises(Trap, match='exact native serial caller'):
        abi.call(0x03C215BC, handle, 0x131E, 0x00100084)


def test_added_baud_byte_consumes_padding_without_moving_other_records(abi, monkeypatch):
    import ot715.factory_resources as resources
    fallback = abi.factory_fallback
    fields = {tag: dict(rows) for tag, rows in resources.ALLOWED_FIELDS.items()}
    del fields[0x13][0x1E]
    monkeypatch.setattr(resources, 'ALLOWED_FIELDS', fields)
    previous, previous_records = fallback._build_records()
    assert previous_records == fallback.records
    record = next(row for row in fallback.records if row['tag'] == 0x13)
    node, size = record['node'], record['size']
    start = node - resources.SYNTHETIC_BASE
    current = abi.read(resources.SYNTHETIC_BASE, len(previous))
    # The typed 1309/130A fields enlarge the current tag13 baseline to 116;
    # adding only 131E must still consume padding without moving any record.
    assert size == 116
    assert previous[:start] == current[:start]
    assert previous[start + size:] == current[start + size:]
    old_indices = struct.unpack_from('<33H', previous, record['index_table'] - resources.SYNTHETIC_BASE)
    new_indices = struct.unpack('<33H', abi.read(record['index_table'], 66))
    assert new_indices[:31] == old_indices[:31]
    assert new_indices[31:] == tuple(index + 1 for index in old_indices[31:])
    old_end, new_end = start + 4 + old_indices[-1], start + 4 + new_indices[-1]
    assert new_end == old_end + 1
    old_pad_len, new_pad_len = start + size - old_end, start + size - new_end
    assert new_pad_len >= 0 and old_pad_len == new_pad_len + 1
    assert previous[old_end:start + size] == bytes(old_pad_len)
    assert current[new_end:start + size] == bytes(new_pad_len)


def test_serial_observer_close_removes_only_owned_hooks(abi):
    guard = abi.factory_fallback.serial_baud
    guard.close()
    assert guard.hooks == []
    guard.close()
    assert open_tag(abi, 0x13) >= 0
