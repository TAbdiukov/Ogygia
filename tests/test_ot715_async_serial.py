"""A800 idle initialization is separate from transactions and the C300 port."""
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot715.async_serial import AsyncSerialPort
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import firmware  # noqa: F401


def test_offline_flags_describe_empty_buffers_and_absent_external_pins():
    port = AsyncSerialPort(offline=True)
    assert port.read(port.FLAGS, 1) == 0x90
    assert port.read(port.CONTROL, 1) == 0
    for register in port.CONFIGURATION[:-1]:
        with pytest.raises(Trap, match='unknown initial configuration'):
            port.read(register, 1)
    assert port.flag_reads == 1
    assert not port.contains(0x0600A018)
    assert not port.contains(0x0600C300)


def test_strict_mode_does_not_supply_cold_values():
    port = AsyncSerialPort()
    with pytest.raises(Trap, match='unknown cold flags'):
        port.read(port.FLAGS, 1)
    with pytest.raises(Trap, match='unknown initial configuration'):
        port.read(port.CONTROL, 1)
    port.write(port.CONTROL, 1, 0x78)
    assert port.read(port.CONTROL, 1) == 0x78
    with pytest.raises(ValueError, match='boolean'):
        AsyncSerialPort(offline=1)


def test_native_initial_configuration_is_retained_without_claiming_interrupts():
    rows = []
    port = AsyncSerialPort(lambda category, event, **fields: rows.append((category, event, fields)),
                           lambda: dict(pc=0x77EA, cycles=7536), offline=True)
    for address, value in ((port.CONTROL, 0), (port.DIVISOR_LOW, 0x29),
                           (port.DIVISOR_HIGH, 0), (port.LINE_CONTROL, 0x70),
                           (port.CONTROL, 0x79)):
        port.write(address, 1, value)
        assert port.read(address, 1) == value
    assert port.snapshot()['interrupt_enables'] == 15
    assert 'IRQ generation/status' in port.snapshot()['limitation']
    assert rows[0][0:2] == ('async_serial', 'configuration_write')
    assert rows[0][2]['pc'] == 0x77EA and rows[0][2]['cycles'] == 7536
    assert port.read(port.FLAGS, 1) == 0x90


@pytest.mark.parametrize('register', [AsyncSerialPort.DATA, AsyncSerialPort.RECEIVE_STATUS,
                                    AsyncSerialPort.INTERRUPT_STATE])
def test_unmodeled_transactions_reject_without_guest_visible_progress(register):
    port = AsyncSerialPort(offline=True)
    port.write(port.CONTROL, 1, 0x79)
    before = dict(port.values)
    with pytest.raises(Trap, match='unmodeled'):
        port.read(register, 1)
    with pytest.raises(Trap, match='unmodeled'):
        port.write(register, 1, 0)
    assert port.values == before
    assert port.read(port.FLAGS, 1) == 0x90


@pytest.mark.parametrize('register,value', [(AsyncSerialPort.CONTROL, 2),
                                           (AsyncSerialPort.CONTROL, 4),
                                           (AsyncSerialPort.CONTROL, 0x80),
                                           (AsyncSerialPort.LINE_CONTROL, 1),
                                           (AsyncSerialPort.LINE_CONTROL, 0x80)])
def test_special_modes_do_not_silently_enable_missing_behavior(register, value):
    port = AsyncSerialPort(offline=True)
    before = dict(port.values)
    with pytest.raises(Trap, match='special-mode write'):
        port.write(register, 1, value)
    assert port.values == before


def test_wrong_width_unmapped_port_and_flag_writes_remain_strict():
    port = AsyncSerialPort(offline=True)
    for address, width in ((port.CONTROL, 2), (port.CONTROL, 4), (port.CONTROL + 1, 1),
                           (0x0600A014, 1), (port.BASE + 0x20, 1)):
        with pytest.raises(Trap, match='unsupported register/width'):
            port.read(address, width)
        with pytest.raises(Trap, match='unsupported register/width'):
            port.write(address, width, 0)
    with pytest.raises(Trap, match='unmodeled'):
        port.write(port.FLAGS, 1, 0)
    for value in (-1, 256, True):
        with pytest.raises(Trap, match='fit a byte'):
            port.write(port.CONTROL, 1, value)


def test_original_byte_busy_poll_and_control_disable_execute_unchanged():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT715 raw image')
    raw = Path(filename).read_bytes()
    core = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    core.memory.map(MemoryRegion(0x7000, 0x1000, 'original copied code', 'rwx', 0))
    core.write(0x7000, raw[0x50E188:0x50F188])
    port = AsyncSerialPort(offline=True)
    core.map_device(0x0600A000, 0x1000, port, 'isolated A800 port')
    core.cpu.set_reg(0, port.BASE)
    core.cpu.branch(0x7701)

    def stop(uc, address, size, data):
        core.pending = ('stop', 'native idle poll and disable finished')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, stop, begin=0x7710, end=0x7710)
    assert core.run(1, quantum=32) == 'native idle poll and disable finished'
    assert port.flag_reads == 1 and port.writes == 1
    assert port.read(port.CONTROL, 1) == 0
    assert core.read(0x7000, 0x1000) == raw[0x50E188:0x50F188]


@pytest.fixture(params=[True, False], ids=['default-offline', 'strict'])
def serial_machine(request, firmware, tmp_path):
    options = {} if request.param else {'profile': OT715Profile(factory_resource_fallback=False)}
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path, **options)
    try:
        yield machine
    finally:
        if machine.factory_fallback:
            machine.factory_fallback.close()
        if machine.power_idle:
            machine.power_idle.close()


def test_machine_routes_only_a800_and_keeps_strict_cold_flags_blocked(serial_machine):
    machine = serial_machine
    port = machine.async_serial
    for address in port.REGISTERS:
        assert machine.devices._device(address, 1) is port
    if machine.profile.factory_resource_fallback:
        assert machine.devices.read(port.FLAGS, 1) == 0x90
        assert machine.devices.read(port.CONTROL, 1) == 0
    else:
        with pytest.raises(Trap, match='unknown cold flags.*PC='):
            machine.devices.read(port.FLAGS, 1)
        with pytest.raises(Trap, match='unknown initial configuration.*PC='):
            machine.devices.read(port.CONTROL, 1)
    machine.devices.write(port.DIVISOR_LOW, 1, 0x29)
    assert machine.devices.read(port.DIVISOR_LOW, 1) == 0x29
    assert machine.snapshot()['async_serial']['offline'] == machine.profile.factory_resource_fallback
    for address in (0x0600A000, 0x0600A014, 0x0600A018, 0x0600A01C):
        assert machine.devices._device(address, 1) is None
        with pytest.raises(Trap, match='Unknown OT715 MMIO read'):
            machine.devices.read(address, 1)
    assert machine.devices._device(0x0600C300, 2) is machine.aux_serial


def test_machine_blocks_wide_cross_lane_and_neighbor_reads(serial_machine):
    machine, port = serial_machine, serial_machine.async_serial
    before = dict(port.values)
    for address, width in ((port.CONTROL, 2), (port.CONTROL, 4), (port.CONTROL - 1, 2),
                           (port.FLAGS - 1, 4)):
        with pytest.raises(Trap, match='crosses device boundary.*PC='):
            machine.devices.read(address, width)
        with pytest.raises(Trap, match='crosses device boundary.*PC='):
            machine.devices.write(address, width, 0)
    for address in (port.CONTROL + 1, port.FLAGS + 1, port.BASE + 0x20):
        with pytest.raises(Trap, match='Unknown OT715 MMIO read'):
            machine.devices.read(address, 1)
    assert port.values == before
