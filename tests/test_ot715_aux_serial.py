"""Bounded C300 configuration and original external serial-port instructions."""
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot715.aux_serial import AuxSerialPort
from ot715.timers import Timers
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


def test_strict_configuration_requires_a_preceding_write_and_offline_reset_is_local():
    strict = AuxSerialPort()
    offline = AuxSerialPort(offline=True)
    for address in AuxSerialPort.CONFIGURATION:
        with pytest.raises(Trap, match='unknown initial configuration'):
            strict.read(address, 2)
        assert offline.read(address, 2) == 0
        strict.write(address, 2, 0xA135)
        assert strict.read(address, 2) == 0xA135
    assert strict.snapshot()['offline'] is False
    assert strict.snapshot()['writes'] == 4
    with pytest.raises(ValueError, match='boolean'):
        AuxSerialPort(offline=1)


@pytest.mark.parametrize('address', [AuxSerialPort.TX_DATA, AuxSerialPort.RX_DATA,
                                   AuxSerialPort.STATUS, AuxSerialPort.INTERRUPT_STATE])
def test_data_status_and_irq_accesses_never_invent_readiness(address):
    port = AuxSerialPort(offline=True)
    # Even active-looking configuration does not cause ready/complete bits.
    port.write(port.CONTROL, 2, 0xA5E4)
    port.write(port.EVENT_CONTROL, 2, 0x317)
    before = dict(port.values)
    with pytest.raises(Trap, match='no established FIFO/status behavior'):
        port.read(address, 2)
    with pytest.raises(Trap, match='no established FIFO/status behavior'):
        port.write(address, 2, 0x5A)
    assert port.values == before and port.blocked_accesses == 2


def test_exact_halfword_extents_and_trace_context():
    rows = []
    port = AuxSerialPort(lambda category, event, **fields: rows.append((category, event, fields)),
                         lambda: dict(pc=0x03CF0880, cycles=80), offline=True)
    port.write(port.CONTROL, 2, 0xA150)
    assert port.read(port.CONTROL, 2) == 0xA150
    assert rows[0][0:2] == ('aux_serial', 'configuration_write')
    assert rows[0][2]['pc'] == 0x03CF0880 and rows[0][2]['cycles'] == 80
    for address, width in ((port.CONTROL, 1), (port.CONTROL, 4), (port.CONTROL + 1, 2),
                           (port.BASE + 4, 2), (port.BASE + 0x24, 2)):
        with pytest.raises(Trap, match='unsupported register/width'):
            port.read(address, width)
        with pytest.raises(Trap, match='unsupported register/width'):
            port.write(address, width, 0)
    for value in (-1, 0x10000, True):
        with pytest.raises(Trap, match='fit a halfword'):
            port.write(port.CONTROL, 2, value)


def test_empty_event_latch_requires_offline_and_complete_guest_configuration():
    for offline in (False, True):
        port = AuxSerialPort(offline=offline)
        for register in port.CONFIGURATION[:-1]:
            port.write(register, 2, 0)
        with pytest.raises(Trap, match='no established FIFO/status behavior'):
            port.read(port.INTERRUPT_STATE, 2)
        port.write(port.CONFIGURATION[-1], 2, 0x300)
        if not offline:
            with pytest.raises(Trap, match='no established FIFO/status behavior'):
                port.read(port.INTERRUPT_STATE, 2)
            continue
        assert port.read(port.INTERRUPT_STATE, 2) == 0
        assert port.read(port.INTERRUPT_STATE, 2) == 0
        assert port.event_reads == 2 and port.pending_events == 0
        with pytest.raises(Trap, match='no established FIFO/status behavior'):
            port.read(port.STATUS, 2)
        with pytest.raises(Trap, match='no established FIFO/status behavior'):
            port.write(port.INTERRUPT_STATE, 2, 0xFFFF)
        port.pending_events = 1
        with pytest.raises(Trap, match='nonempty event read'):
            port.read(port.INTERRUPT_STATE, 2)


@pytest.fixture
def original_serial():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT715 raw image')
    core = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    core.load_image(Path(filename), format='raw', base=0x03A00000)
    core.map_image(permissions='rx')
    core.memory.map(MemoryRegion(0x03000000, 0x100000, 'fixture globals', 'rw', 0))
    core.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack/data/return', 'rwx', 0))
    trace = []
    port = AuxSerialPort(lambda category, event, **fields: trace.append((event, fields)),
                         context=core.context, offline=True)
    timers = Timers()

    class FixtureSurroundingControls:
        # These ordinary caller-owned fixture inputs isolate C300. Their
        # values do not establish production system/clock/DSP reset semantics.
        values = {0x06000008: 0x1234, 0x06000800: 0, 0x0600081C: 0,
                  0x060028C0: 0, 0x060028C8: 0}

        def read(self, address, width):
            if width != 2 or address not in self.values:
                raise Trap(f'Unexpected fixture read {address:#x}/{width}')
            return self.values[address]

        def write(self, address, width, value):
            if width != 2 or address not in (0x06000008, 0x06000800, 0x0600081C):
                raise Trap(f'Unexpected fixture write {address:#x}/{width}')
            self.values[address] = value

    surrounding = FixtureSurroundingControls()
    core.map_device(0x06000000, 0x1000, surrounding, 'fixture system controls')
    core.map_device(0x06002000, 0x1000, surrounding, 'fixture access controls')
    core.map_device(0x0600C000, 0x1000, port, 'C300 port')
    core.map_device(Timers.TIMEBASE, 0x1000, timers, 'native delay timer')

    def returned(uc, address, size, data):
        core.pending = ('stop', 'returned')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)

    def call(entry, *args):
        core.cpu.set_reg(13, 0x00100FF0)
        core.cpu.set_reg(14, 0x00100001)
        for register, value in enumerate(args):
            core.cpu.set_reg(register, value)
        core.cpu.branch(entry | 1)
        for _ in range(200):
            result = core.run(1, quantum=100)
            if result != 'budget_exhausted':
                assert result == 'returned'
                assert core.cpu.reg(13) == 0x00100FF0
                return core.cpu.reg(0)
            timers.advance(4)
        pytest.fail(f'Original C300 routine exceeded budget at {core.cpu.reg(15):#x}')

    core.call = call
    yield core, port, timers, trace
    assert core.read(0x03A00000, len(core.firmware.data)) == core.firmware.data


def test_external_original_initializer_sets_config_and_caches_native_readback(original_serial):
    core, port, timers, trace = original_serial
    core.write(0x0307DFCA, b'\x01')
    assert core.call(0x03CF081C) == 0x100
    assert timers.ticks > 0
    assert port.values == {port.CONTROL: 0xA150, port.CONFIG: 0xA000,
                           port.FORMAT: 0x100, port.EVENT_CONTROL: 0x300}
    assert {address for event, row in trace if event == 'configuration_write'
            for address in [row['address']]} == set(port.CONFIGURATION)
    assert int.from_bytes(core.read(0x03000668, 2), 'little') == 0xA150
    assert int.from_bytes(core.read(0x0300066A, 2), 'little') == 0xA000
    assert int.from_bytes(core.read(0x03000666, 2), 'little') == 0x100
    assert int.from_bytes(core.read(0x03000664, 2), 'little') == 0x300
    assert port.blocked_accesses == 0


def test_external_parent_initializer_registers_callbacks_and_reads_empty_events(original_serial):
    core, port, timers, trace = original_serial
    core.write(0x030932EC, b'\x01')
    assert core.call(0x03C22CB2) == 0
    assert port.event_reads == 1 and port.pending_events == 0
    assert port.blocked_accesses == 0 and timers.ticks > 0
    assert core.read(0x03084D58, 16) == core.read(0x03C22D2C, 16)
    assert port.values == {port.CONTROL: 0xA150, port.CONFIG: 0xA000,
                           port.FORMAT: 0x100, port.EVENT_CONTROL: 0x300}


def test_external_original_initializer_remains_strict_without_offline_reset(original_serial):
    core, port, timers, trace = original_serial
    port.offline = False
    port.values.clear()
    core.write(0x0307DFCA, b'\x01')
    with pytest.raises(Trap, match='unknown initial configuration 0x0600c300'):
        core.call(0x03CF081C)
    assert port.writes == 0 and port.event_reads == 0


@pytest.mark.parametrize('entry,args,address', [
    (0x03CF0B8C, (0, 0x00100200, 1), AuxSerialPort.TX_DATA),
    (0x03CF0BC0, (0, 0x00100200, 0), AuxSerialPort.STATUS),
    (0x03C22D48, (), AuxSerialPort.INTERRUPT_STATE),
])
def test_external_transaction_helpers_stop_at_unmodeled_data_or_status(original_serial, entry, args, address):
    core, port, timers, trace = original_serial
    core.write(0x00100200, b'\x5A')
    with pytest.raises(Trap, match=f'{address:#010x}.*no established FIFO/status behavior'):
        core.call(entry, *args)
    assert port.blocked_accesses == 1
    assert core.read(0x00100200, 1) == b'\x5A'
    assert port.values == {register: 0 for register in port.CONFIGURATION}
