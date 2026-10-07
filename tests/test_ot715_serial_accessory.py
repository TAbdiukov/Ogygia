"""Original ADC callback/classifier for the optional virtual wired accessory."""
import struct

import pytest

from ot715.factory_resources import FactoryResourceFallback
from ot715.async_serial import AsyncSerialPort
from ot715.profile import OT715Profile
from ot715.serial import SerialFIFO
from ot715.serial_accessory import (
    CABLE_SAMPLE, FIELD_ORDER, REQUEST, SAMPLE,
    SerialAccessoryPins,
)
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import ResourceAbiMachine, abi, firmware, open_tag  # noqa: F401


def test_virtual_cable_requires_an_explicit_boolean_compatible_profile():
    assert OT715Profile().serial_cable is False
    assert OT715Profile(serial_cable=True).serial_cable is True
    for value in (1, None, 'true'):
        with pytest.raises(ValueError, match='boolean'):
            OT715Profile(serial_cable=value)
    with pytest.raises(ValueError, match='factory-resource HLE'):
        OT715Profile(serial_cable=True, factory_resource_fallback=False)


@pytest.fixture
def cable_baud(cable):
    raw = cable.firmware.data
    cable.memory.map(MemoryRegion(0, 0x40000, 'original relocated serial driver', 'rwx', 0))
    cable.write(0, raw[0x507188:0x547188])
    cable.write(0, raw[0x200000:0x201000])
    port = 0x03081F50
    cable.w32(port, 0x0600A000)
    cable.write(port + 0x1A, bytes.fromhex('01 00 01 00 29 00 00 00 03 00 00 00'))
    cable.serial_port = AsyncSerialPort(offline=True, base=0x0600A000)
    cable.map_device(0x0600A000, 0x1000, cable.serial_port, 'virtual wired UART')

    def returned(uc, address, size, data):
        cable.pending = ('stop', 'original virtual cable baud configured')
        uc.emu_stop()

    cable._code_hook(returned, 0x03C05E58)
    yield cable


def begin_cable_baud(machine):
    machine.cpu.set_reg(13, 0x03070000)
    machine.cpu.set_reg(14, 0x03E25FE9)
    machine.cpu.set_reg(0, 0)
    machine.cpu.branch(0x03C05C55)


def test_virtual_cable_fixed_baud_executes_original_selector_and_uart_config(cable_baud):
    machine = cable_baud
    begin_cable_baud(machine)
    assert machine.run(1, quantum=10000) == 'original virtual cable baud configured'
    guard = machine.factory_fallback.serial_cable_baud
    assert guard.loads == guard.applications == 1
    assert guard._phase is None
    port = machine.serial_port
    assert port.values == {port.DIVISOR_LOW: 0x29, port.DIVISOR_HIGH: 0,
                           port.LINE_CONTROL: 0x70, port.CONTROL: 0x79}
    assert port.writes == 5
    assert machine.factory_fallback.read_ids['0x130b'] == 1
    for address, expected in guard.code + guard.low_code:
        assert machine.read(address, len(expected)) == expected


@pytest.mark.parametrize('padding', [0x6000, 0xA5A5, 0xFFFF])
def test_virtual_cable_fixed_baud_preserves_unconsumed_native_divisor_padding(cable_baud, padding):
    machine = cable_baud
    guard = machine.factory_fallback.serial_cable_baud
    # C05DEC writes only port+1E's divisor halfword. Its adjacent two bytes
    # survive the original twelve-byte copy/LDM, but75F8/7524 use LDRH.
    machine.write(guard.PORT + 0x20, struct.pack('<H', padding))
    begin_cable_baud(machine)
    assert machine.run(1, quantum=10000) == 'original virtual cable baud configured'
    assert guard.loads == guard.applications == 1 and guard._phase is None
    assert machine.read(guard.PORT + 0x20, 2) == struct.pack('<H', padding)
    port = machine.serial_port
    assert port.values == {port.DIVISOR_LOW: 0x29, port.DIVISOR_HIGH: 0,
                           port.LINE_CONTROL: 0x70, port.CONTROL: 0x79}
    assert port.writes == 5
    for address, expected in guard.code + guard.low_code:
        assert machine.read(address, len(expected)) == expected


@pytest.mark.parametrize('padding', [(3, 0, 0), (0xA5, 0, 0), (0xFF, 0, 0),
                                     (0, 0, 3), (0, 0, 0xFF), (3, 0x6000, 0xA5)])
def test_virtual_cable_fixed_baud_uses_fields_not_copied_structure_padding(cable_baud, padding):
    machine = cable_baud
    guard = machine.factory_fallback.serial_cable_baud
    first, second, third = padding
    configuration = struct.pack('<3I', 0x00010001 | first << 24,
                                 0x29 | second << 16, 3 | third << 24)
    machine.write(guard.PORT + 0x1A, configuration)
    observed = []

    def original_call(uc, address, size, data):
        observed.append(tuple(machine.cpu.reg(i) for i in range(4)))

    hook = machine._code_hook(original_call, 0x03C05E2E)
    try:
        begin_cable_baud(machine)
        assert machine.run(1, quantum=10000) == 'original virtual cable baud configured'
    finally:
        machine.uc.hook_del(hook)
    assert observed == [(0, 0x00010001 | first << 24, 0x29 | second << 16, 3 | third << 24)]
    assert machine.read(guard.PORT + 0x1A, 12) == configuration
    assert guard.loads == guard.applications == 1 and guard._phase is None
    port = machine.serial_port
    assert port.values == {port.DIVISOR_LOW: 0x29, port.DIVISOR_HIGH: 0,
                           port.LINE_CONTROL: 0x70, port.CONTROL: 0x79}
    assert port.writes == 5
    for address, expected in guard.code + guard.low_code:
        assert machine.read(address, len(expected)) == expected


@pytest.mark.parametrize('mutation', ['port-argument', 'format-argument', 'divisor',
                                     'padding-copy', 'flag-padding-copy', 'line-padding-copy',
                                     'line-argument', 'stack-copy', 'port-copy'])
def test_virtual_cable_fixed_baud_rejects_unbound_or_changed_configuration(cable_baud, mutation):
    machine, guard = cable_baud, cable_baud.factory_fallback.serial_cable_baud
    machine.write(guard.PORT + 0x20, b'\0\x60')
    begin_cable_baud(machine)

    def at_call(uc, address, size, data):
        machine.pending = ('stop', 'original fixed-baud arguments loaded')
        uc.emu_stop()

    hook = machine._code_hook(at_call, 0x03C05E2E)
    try:
        assert machine.run(1, quantum=10000) == 'original fixed-baud arguments loaded'
    finally:
        machine.uc.hook_del(hook)
    assert guard._phase == 'loaded'
    assert tuple(machine.cpu.reg(i) for i in range(4)) == (0, 0x00010001, 0x60000029, 3)
    writes = machine.serial_port.writes
    if mutation in ('port-argument', 'format-argument', 'divisor', 'padding-copy',
                    'flag-padding-copy', 'line-padding-copy', 'line-argument'):
        register, value = {'port-argument': (0, 1), 'format-argument': (1, 0x00010000),
                           'divisor': (2, 0x60000028), 'padding-copy': (2, 0xA5A50029),
                           'flag-padding-copy': (1, 0x03010001),
                           'line-padding-copy': (3, 0x03000003),
                           'line-argument': (3, 2)}[mutation]
        machine.cpu.set_reg(register, value)
    elif mutation == 'stack-copy':
        machine.write(guard._stack + 10, b'\xa5')
    else:
        machine.write(guard.PORT + 0x20, b'\xa5')
    with pytest.raises(Trap, match='fixed-baud arguments changed'):
        machine.run(1, quantum=10000)
    assert guard.applications == 0 and guard._phase == 'loaded'
    assert machine.serial_port.writes == writes


@pytest.mark.parametrize('offset', [0, 1, 2, 4, 5, 8, 9, 10])
def test_virtual_cable_fixed_baud_rejects_changed_fields_even_when_copies_match(cable_baud, offset):
    machine, guard = cable_baud, cable_baud.factory_fallback.serial_cable_baud
    machine.write(guard.PORT + 0x1A, struct.pack('<3I', 0x03010001, 0x60000029, 0xA5000003))
    begin_cable_baud(machine)

    def at_call(uc, address, size, data):
        machine.pending = ('stop', 'original fixed-baud arguments loaded')
        uc.emu_stop()

    hook = machine._code_hook(at_call, 0x03C05E2E)
    try:
        assert machine.run(1, quantum=10000) == 'original fixed-baud arguments loaded'
    finally:
        machine.uc.hook_del(hook)
    assert guard._phase == 'loaded'
    configuration = bytearray(machine.read(guard.PORT + 0x1A, 12))
    configuration[offset] ^= 1
    machine.write(guard.PORT + 0x1A, bytes(configuration))
    machine.write(guard._stack + 4, bytes(configuration))
    for register, word in enumerate(struct.unpack('<3I', configuration), 1):
        machine.cpu.set_reg(register, word)
    writes = machine.serial_port.writes
    with pytest.raises(Trap, match='fixed-baud arguments changed'):
        machine.run(1, quantum=10000)
    assert guard.applications == 0 and guard._phase == 'loaded'
    assert machine.serial_port.writes == writes


@pytest.mark.parametrize('mutation', ['caller', 'port', 'mode', 'byte', 'code', 'copied-code'])
def test_virtual_cable_fixed_baud_rejects_changed_native_source(cable_baud, mutation):
    from unicorn.arm_const import UC_ARM_REG_CPSR
    machine, guard = cable_baud, cable_baud.factory_fallback.serial_cable_baud
    begin_cable_baud(machine)
    if mutation == 'caller':
        machine.cpu.set_reg(14, 0x03E25FEB)
    elif mutation == 'port':
        machine.w32(guard.PORT, 0x0600A800)
    elif mutation == 'mode':
        machine.uc.reg_write(UC_ARM_REG_CPSR, (machine.cpu.cpsr & ~31) | 31)
        machine.cpu.set_reg(13, 0x03070000)
        machine.cpu.set_reg(14, 0x03E25FE9)
    else:
        address = dict(byte=guard.pointer, code=guard.LOAD_PC, **{'copied-code': 0x7498})[mutation]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='virtual cable130B'):
        machine.run(1, quantum=10000)
    assert machine.serial_port.writes == guard.applications == 0


def test_virtual_cable_fixed_baud_does_not_change_default_resource_layout(cable_baud, abi):
    cable = cable_baud
    fallback = cable.factory_fallback
    assert fallback.records == abi.factory_fallback.records
    tag = open_tag(abi, 0x13)
    with pytest.raises(Trap, match='no typed value'):
        abi.call(0x03C215BC, tag, 0x130B, 0x00100084)
    tag = open_tag(cable, 0x13)
    with pytest.raises(Trap, match='exact original wired caller'):
        cable.call(0x03C215BC, tag, 0x130B, 0x00100084)


def test_cable_gpio_retains_native_modes_and_rejects_unknown_consumers():
    position = {'pc': 0x03C20FE0}
    pins = SerialAccessoryPins(context=lambda: position, enabled=True)
    with pytest.raises(Trap, match='not been initialized'):
        pins.read(0x06008084, 2)
    pins.write(0x06008084, 2, 0)
    assert pins.read(0x06008084, 2) == 0
    pins.write(0x06008084, 2, 0x8003)
    assert pins.read(0x06008084, 2) == 3
    position['pc'] = 0x03C209E0
    pins.write(0x06008090, 2, 0x8002)
    assert pins.read(0x06008090, 2) == 2
    assert pins.read(0x06008090, 2) & 0x8000 == 0
    position['pc'] = 0x03C209E2
    with pytest.raises(Trap, match='exact native detector'):
        pins.read(0x06008090, 2)
    for address, width, value in [(0x06008084, 1, 0), (0x06008088, 2, 0),
                                  (0x06008084, 2, 16), (0x06008090, 2, 8)]:
        with pytest.raises(Trap):
            pins.write(address, width, value)
    with pytest.raises(Trap):
        SerialAccessoryPins().read(0x06008084, 2)
    position['pc'] = 0x03CF06EC
    pins = SerialAccessoryPins(context=lambda: position, enabled=True)
    assert pins.read(0x06008084, 2) == 0
    pins.write(0x06008084, 2, 7)
    assert pins.read(0x06008084, 2) == 7
    pins.validate_state()


@pytest.fixture(params=['python', 'native'])
def cable(request, firmware):
    machine = ResourceAbiMachine(CPUModel('TI925T'),
        reset_state=ResetState(cpsr=0xD3), native_hooks=request.param)
    machine.profile = OT715Profile(serial_cable=True)
    machine.serial = SerialFIFO(adc_samples={0: 800, 2: 128, 6: 1023, 7: CABLE_SAMPLE},
                                board_status0=0x40)
    machine.load_image(firmware, format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'cable fixture RAM', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'cable fixture stack', 'rwx', 0))
    machine.write(0x0308431C, b'\1')
    machine.factory_fallback = FactoryResourceFallback(machine)

    def mutex(uc, address, size, data): machine.cpu.return_call(0)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'cable fixture returned')
        uc.emu_stop()

    # Isolated fixture has no initialized RTOS locks or queue. No ADC callback,
    # resource getter, byte/halfword conversion or classifier is substituted.
    for pc in (0x03C41620, 0x03C41630, 0x03C00940, 0x03C00948):
        machine._code_hook(mutex, pc)
    machine._code_hook(returned, 0x00100000)

    def call(entry, *args):
        machine.cpu.set_reg(13, 0x00100FF0)
        machine.cpu.set_reg(14, 0x00100001)
        for register, value in enumerate(args): machine.cpu.set_reg(register, value)
        machine.cpu.branch(entry | 1)
        assert machine.run(1, quantum=10000) == 'cable fixture returned'
        return machine.cpu.reg(0)

    machine.call = call
    handle = open_tag(machine, 0x11)
    machine.write(0x0308464E, handle.to_bytes(2, 'little'))
    yield machine
    machine.factory_fallback.close()


def acquire(machine, *, message=0x0300B168):
    endpoint = machine.serial.endpoint
    endpoint.exchange(b'\xce\x37')
    assert endpoint.exchange(b'\xea\0') == b'\0\0'
    with pytest.raises(Trap, match='before a completed conversion'):
        endpoint.exchange(b'\xa8\0\0')
    endpoint.advance(2)
    assert endpoint.exchange(b'\xa8\0\0') == b'\0\3\xff'
    machine.write(REQUEST, bytes(28))
    machine.w32(REQUEST + 4, 0xA0)
    machine.w32(REQUEST + 16, message)
    machine.write(REQUEST + 20, b'\x09')
    machine.write(message, b'\xa5' * 24)
    machine.w32(message + 12, 0x1988)
    machine.write(message + 20, b'\1\0')
    machine.write(0x0307FEF4, bytes(12))
    machine.w32(0x0307FEF8, REQUEST)
    machine.write(0x0307FEFE, b'\x09')
    machine.write(0x030842BF, b'\1\0')
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.set_reg(0, CABLE_SAMPLE)
    machine.cpu.set_reg(1, 7)
    machine.cpu.branch(0x03C08BCF)

    def callback_stored(uc, address, size, data):
        machine.pending = ('stop', 'original ADC9 sample stored')
        uc.emu_stop()

    hook = machine._code_hook(callback_stored, 0x03C08C70)
    try:
        assert machine.run(1, quantum=3000) == 'original ADC9 sample stored'
    finally:
        machine.uc.hook_del(hook)
    assert machine.read(message + 16, 3) == struct.pack('<HB', CABLE_SAMPLE, 9)
    assert machine.factory_fallback.serial_accessory._acquired is not None
    return message


def consume(machine, message):
    stack = 0x00100FC0
    machine.write(stack, b'\xa5' * 24)
    machine.w32(stack + 4, message)
    for register, value in {0: message, 4: SAMPLE, 5: 0x03084188, 13: stack}.items():
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x03C20465)

    def classified(uc, address, size, data):
        machine.pending = ('stop', 'original cable classified')
        uc.emu_stop()

    hook = machine._code_hook(classified, 0x03C20476)
    try:
        assert machine.run(1, quantum=3000) == 'original cable classified'
    finally:
        machine.uc.hook_del(hook)
    return machine.read(stack, 1)[0]


def test_original_adc9_producer_and_selector2_classifier_repeat(cable):
    guard = cable.factory_fallback.serial_accessory
    for count in (1, 2):
        message = acquire(cable)
        assert consume(cable, message) == 14
        assert cable.read(SAMPLE, 2) == struct.pack('<H', CABLE_SAMPLE)
        assert guard.classifications == count
        assert guard.reads == {index: count for index in FIELD_ORDER}
        assert guard._call is None and guard._acquired is None
    assert_virtual_nor_views(cable)


def test_completed_adc9_result_can_wait_while_another_conversion_runs(cable):
    message = acquire(cable)
    endpoint = cable.serial.endpoint
    endpoint.exchange(b'\xce\x30')
    assert endpoint.adc_channel == 0 and not endpoint.adc_ready
    assert consume(cable, message) == 14
    assert endpoint.adc_due == endpoint.ticks + 2


@pytest.mark.parametrize('mutation', ['generation', 'selector', 'packet', 'sample', 'cancelled'])
def test_native_cable_result_rejects_changed_provenance(cable, mutation):
    message = acquire(cable)
    address, payload = {
        'generation': (message + 20, b'\2'),
        'selector': (message + 18, b'\x08'),
        'packet': (REQUEST + 16, struct.pack('<I', message + 4)),
        'sample': (message + 16, struct.pack('<H', 1022)),
        'cancelled': (0x030842C0, b'\1'),
    }[mutation]
    cable.write(address, payload)
    with pytest.raises((Trap, AssertionError), match='virtual cable'):
        consume(cable, message)
    assert cable.factory_fallback.serial_accessory.classifications == 0


def test_factory_bounds_stay_unknown_without_the_cable_profile(abi):
    handle = open_tag(abi, 0x11)
    assert abi.factory_fallback.serial_accessory is None
    for identifier in (0x116A, 0x116B):
        with pytest.raises(Trap, match='no typed value'):
            abi.call(0x03C215BC, handle, identifier, 0x00100090)


def test_direct_classifier_call_cannot_borrow_the_cable_bounds(cable):
    with pytest.raises(Trap, match='completed ADC9 producer'):
        cable.call(0x03C209FE, CABLE_SAMPLE, 0x00100080, 2)
    assert cable.factory_fallback.serial_accessory.classifications == 0
