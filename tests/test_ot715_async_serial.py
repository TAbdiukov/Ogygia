"""OT UART register/FIFO/IRQ timing and original byte-driver execution."""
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
    for register in set(port.CONFIGURATION) - {port.CONTROL}:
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


def test_native_initial_configuration_retains_byte_values_and_models_empty_tx_irq():
    rows = []
    port = AsyncSerialPort(lambda category, event, **fields: rows.append((category, event, fields)),
                           lambda: dict(pc=0x77EA, cycles=7536), offline=True)
    for address, value in ((port.CONTROL, 0), (port.DIVISOR_LOW, 0x29),
                           (port.DIVISOR_HIGH, 0), (port.LINE_CONTROL, 0x70),
                           (port.CONTROL, 0x79)):
        port.write(address, 1, value)
        assert port.read(address, 1) == value
    assert port.snapshot()['interrupt_enables'] == 15
    assert port.read(port.INTERRUPT_STATE, 1) == port.TX_IRQ
    assert port.snapshot()['irq_asserted']
    assert rows[0][0:2] == ('async_serial', 'configuration_write')
    assert rows[0][2]['pc'] == 0x77EA and rows[0][2]['cycles'] == 7536
    assert port.read(port.FLAGS, 1) == 0x90


def test_empty_receive_and_unconfigured_transmit_reject_without_guest_progress():
    port = AsyncSerialPort(offline=True)
    port.write(port.CONTROL, 1, 0x79)
    before = dict(port.values)
    with pytest.raises(Trap, match='unmodeled'):
        port.read(port.DATA, 1)
    with pytest.raises(Trap, match='complete divisor/line configuration'):
        port.write(port.DATA, 1, 0)
    assert port.values == before
    assert port.read(port.FLAGS, 1) == 0x90


@pytest.mark.parametrize('register,value', [(AsyncSerialPort.CONTROL, 4),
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
                           (0x0600A014, 1), (port.BASE + 0x24, 1)):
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
    for address in machine.wired_serial.REGISTERS:
        assert machine.devices._device(address, 1) is machine.wired_serial
    assert machine.wired_serial.BASE == 0x0600A000
    assert machine.wired_serial is not port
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
    for address in (port.CONTROL + 1, port.FLAGS + 1, port.BASE + 0x24):
        with pytest.raises(Trap, match='Unknown OT715 MMIO read'):
            machine.devices.read(address, 1)
    assert port.values == before


def configured(*, base=AsyncSerialPort.BASE, fifo=True, control=0x79, **kwargs):
    port = AsyncSerialPort(offline=True, base=base, **kwargs)
    port.write(port.CONTROL, 1, 0)
    port.write(port.DIVISOR_LOW, 1, 0x29)
    port.write(port.DIVISOR_HIGH, 1, 0)
    port.write(port.LINE_CONTROL, 1, 0x60 | (0x10 if fifo else 0))
    port.write(port.CONTROL, 1, control)
    return port


@pytest.mark.parametrize('base', [0x0600A000, 0x0600A800])
def test_same_byte_bank_model_keeps_ports_and_queues_independent(base):
    port = configured(base=base)
    assert port.DATA == base and port.LOW_POWER_DIVISOR == base + 0x20
    assert port.MMIO_RANGES == tuple((address, address + 1) for address in port.REGISTERS)
    assert port.contains(base) and not port.contains(base ^ 0x800)
    port.validate_state()
    for bad in (0, 0x0600A100, True):
        with pytest.raises(ValueError, match='base'):
            AsyncSerialPort(base=bad)


def test_native_siren_enable_low_power_divisor_and_repeated_disable_preserve_fifos():
    port = configured(control=0)
    for _ in range(3):
        port.write(port.LOW_POWER_DIVISOR, 1, 6)
        port.write(port.CONTROL, 1, (port.read(port.CONTROL, 1) & 0xF9) | 2)
        assert port.infrared and not port.enabled
        port.write(port.CONTROL, 1, 0x7B)
        assert port.enabled and port.infrared
        assert port.receive(b'A') == 1
        assert not port.rx
        port.advance(1)
        assert port.read(port.DATA, 1) == ord('A')
        port.write(port.DATA, 1, ord('B'))
        assert port.drain_tx() == b''
        port.advance(1)
        assert port.drain_tx() == b'B'
        port.write(port.CONTROL, 1, 0)
        assert port.read(port.LOW_POWER_DIVISOR, 1) == 6
        port.validate_state()


def test_original_infrared_mode_stores_execute_without_firmware_patch():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT715 raw image')
    raw = Path(filename).read_bytes()
    core = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    core.memory.map(MemoryRegion(0x03C1F000, 0x1000, 'original infrared code', 'rwx', 0))
    original = raw[0x21F000:0x220000]
    core.write(0x03C1F000, original)
    port = configured()
    core.map_device(0x0600A000, 0x1000, port, 'isolated original infrared UART')
    core.cpu.branch(0x03C1F24D)

    def stop(uc, address, size, data):
        core.pending = ('stop', 'native infrared mode configured')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, stop, begin=0x03C1F266, end=0x03C1F266)
    assert core.run(1, quantum=32) == 'native infrared mode configured'
    assert port.read(port.CONTROL, 1) == 0x7B
    assert port.read(port.LOW_POWER_DIVISOR, 1) == 6
    assert core.read(0x03C1F000, 0x1000) == original
    port.validate_state()


@pytest.mark.parametrize('received', [b'', b'ABC'])
def test_original_infrared_fifo_flush_discards_only_verified_empty_read(received):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to an external original OT715 raw image')
    raw = Path(filename).read_bytes()
    core = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    core.memory.map(MemoryRegion(0x03C1F000, 0x1000, 'original infrared code', 'rwx', 0))
    core.write(0x03C1F000, raw[0x21F000:0x220000])
    # Original C41440 veneers into copied6728, resetting native ring indices.
    core.memory.map(MemoryRegion(0x03C41000, 0x1000, 'original ring clear', 'rwx', 0))
    core.write(0x03C41000, raw[0x241000:0x242000])
    core.memory.map(MemoryRegion(0x6000, 0x1000, 'original copied ring reset', 'rwx', 0))
    core.write(0x6000, raw[0x50D188:0x50E188])
    core.memory.map(MemoryRegion(0x03081000, 0x3000, 'native port records', 'rwx', 0))
    core.memory.map(MemoryRegion(0x00100000, 0x1000, 'native stack', 'rwx', 0))
    core.cpu.set_reg(13, 0x00100FF0)
    core.cpu.set_reg(14, 0x03C1F401)
    core.cpu.set_reg(0, 1)
    core.write(0x0308302C, (0x0600A800).to_bytes(4, 'little'))
    port = configured(context=lambda: dict(pc=core.cpu.reg(15), state='Thumb'), code_reader=core.read)
    core.map_device(0x0600A000, 0x1000, port, 'isolated original infrared UART')
    port.receive(received)
    port.advance(4)
    core.cpu.branch(0x03C1F2F1)

    def stop(uc, address, size, data):
        core.pending = ('stop', 'native infrared RX FIFO and ring flushed')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, stop, begin=0x03C1F400, end=0x03C1F400)
    assert core.run(4, quantum=1000) == 'native infrared RX FIFO and ring flushed'
    assert core.cpu.reg(0) == 0 and not port.rx
    assert port.rx_consumed == len(received)
    assert port.empty_flush_reads == int(not received)
    assert port.rx_latch == (received[-1] if received else 0)
    assert core.read(0x03C1F000, 0x1000) == raw[0x21F000:0x220000]
    core.cpu.branch(0x03C1F305)
    core.write(port.EMPTY_FLUSH_START, b'\0')
    with pytest.raises(Trap, match='empty RX data read'):
        port.read(port.DATA, 1)
    port.validate_state()


def test_empty_rx_latch_is_not_a_generic_success_or_received_byte():
    port = configured(context=lambda: dict(pc=0x03C1F304, state='ARM'),
                      code_reader=lambda address, count: AsyncSerialPort.EMPTY_FLUSH_CODE)
    with pytest.raises(Trap, match='empty RX data read'):
        port.read(port.DATA, 1)
    port.context = lambda: dict(pc=0x03C1F306, state='Thumb')
    with pytest.raises(Trap, match='empty RX data read'):
        port.read(port.DATA, 1)
    assert port.rx_consumed == port.rx_received == port.empty_flush_reads == 0


@pytest.mark.parametrize('mask', [1, 2, 4, 3, 7])
def test_virtual_modem_inputs_retain_active_low_pin_status_and_latched_irq(mask):
    lines = []
    port = configured(control=1, irq_rx=lines.append)
    assert port.read(port.FLAGS, 1) == 0x90
    assert port.set_modem_inputs(mask)
    assert port.read(port.FLAGS, 1) == 0x90 | mask
    assert port.modem_pending and not port.read(port.INTERRUPT_STATE, 1)
    assert lines == []
    port.write(port.CONTROL, 1, 9)  # MSIE enables the already-latched edge.
    assert port.read(port.INTERRUPT_STATE, 1) == port.MODEM_IRQ and lines == [True]
    assert not port.set_modem_inputs(mask) and port.modem_transitions == 1
    port.write(port.INTERRUPT_STATE, 1, 0)
    assert not port.modem_pending and lines == [True, False]
    assert port.read(port.FLAGS, 1) == 0x90 | mask
    assert port.set_modem_inputs(0)
    assert port.read(port.INTERRUPT_STATE, 1) == port.MODEM_IRQ
    assert port.read(port.FLAGS, 1) == 0x90
    port.write(port.INTERRUPT_STATE, 1, 0xFF)
    assert not port.modem_pending and port.modem_transitions == 2
    port.validate_state()


def test_irda_modem_edges_are_ignored_and_modem_api_is_strict():
    port = configured(control=0x0B)
    assert port.infrared and not port.modem_pending
    port.set_modem_inputs(7)
    assert port.read(port.FLAGS, 1) == 0x97
    assert not port.modem_pending and not port.read(port.INTERRUPT_STATE, 1)
    for value in (-1, 8, True, 1.5):
        with pytest.raises(ValueError, match='modem inputs'):
            port.set_modem_inputs(value)
    port.modem_inputs = 8
    with pytest.raises(ValueError, match='saved OT715 serial modem inputs'):
        port.validate_state()


def test_divisor_writes_are_staged_until_line_control_commit():
    port = configured(control=0)
    original = port._character_phase()
    port.write(port.DIVISOR_LOW, 1, 0x53)
    assert port.active_divisor == 0x29 and port._character_phase() == original
    port.write(port.LINE_CONTROL, 1, 0x70)
    assert port.active_divisor == 0x53 and port._character_phase() == 2 * original
    port.write(port.CONTROL, 1, 1)
    # Original131E updates baud after the opener has enabled an idle UART.
    port.write(port.DIVISOR_LOW, 1, 7)
    assert port.active_divisor == 0x53
    port.write(port.LINE_CONTROL, 1, 0x70)
    assert port.active_divisor == 7
    port.write(port.DATA, 1, ord('A'))
    due = port.tx_phase
    port.write(port.DIVISOR_LOW, 1, 0x29)
    assert port.tx_phase == due and port.active_divisor == 7
    with pytest.raises(Trap, match='with buffered data'):
        port.write(port.LINE_CONTROL, 1, 0x70)


@pytest.mark.parametrize('traffic', ['rx-in-flight', 'rx-completed', 'tx-in-flight', 'both'])
def test_identical_line_strobe_preserves_early_bytes_and_latched_deadlines(traffic):
    port = configured(control=0x79)
    if traffic in ('rx-in-flight', 'rx-completed', 'both'):
        assert port.receive(b'AT\r') == 3
    if traffic == 'rx-completed':
        port.advance(3)
        assert port.rx
    if traffic in ('tx-in-flight', 'both'):
        port.write(port.DATA, 1, ord('O'))
        port.write(port.DATA, 1, ord('K'))
    queues = tuple(tuple(queue) for queue in (port.rx, port.tx, port.rx_wire, port.tx_output))
    phases = (port.tx_phase, port.rx_phase, port.rx_timeout_phase, port.tx_shift, port.ticks)
    irqs = (port.irq_asserted, port.irq_rx_asserted, port.irq_tx_asserted, port.irq_assertions)
    port.write(port.DIVISOR_HIGH, 1, 0)
    port.write(port.DIVISOR_LOW, 1, 0x29)
    port.write(port.LINE_CONTROL, 1, 0x70)
    assert queues == tuple(tuple(queue) for queue in (port.rx, port.tx, port.rx_wire, port.tx_output))
    assert phases == (port.tx_phase, port.rx_phase, port.rx_timeout_phase, port.tx_shift, port.ticks)
    assert irqs == (port.irq_asserted, port.irq_rx_asserted, port.irq_tx_asserted, port.irq_assertions)
    port.validate_state()
    # A staged divisor change is still a real change, even with identical LCR_H.
    port.write(port.DIVISOR_LOW, 1, 0x53)
    with pytest.raises(Trap, match='with buffered data'):
        port.write(port.LINE_CONTROL, 1, 0x70)
    assert port.active_divisor == 0x29


def test_uart_irqs_are_level_masked_split_and_icr_only_clears_modem():
    rx, tx, combined = [], [], []
    port = configured(control=0x78, irq_rx=rx.append, irq_tx=tx.append, irq=combined.append)
    assert not port.enabled and port.read(port.INTERRUPT_STATE, 1) == 4
    assert tx == [True] and rx == [] and combined == [True]
    port.write(port.CONTROL, 1, 0x59)  # enable RX/timeout/modem, mask TX
    assert tx == [True, False] and combined[-1] is False
    assert port.receive(b'ABCDEFGH') == 8
    port.advance(8)
    assert port.read(port.INTERRUPT_STATE, 1) == port.RX_IRQ
    assert rx == [True]
    port.modem_pending = True
    port._update_irq()
    assert port.read(port.INTERRUPT_STATE, 1) == 3
    port.write(port.INTERRUPT_STATE, 1, 0xFF)
    assert port.read(port.INTERRUPT_STATE, 1) == 2
    assert port.read(port.DATA, 1) == ord('A')
    assert rx == [True, False] and port.read(port.INTERRUPT_STATE, 1) == 0
    port.advance(4)
    assert port.read(port.INTERRUPT_STATE, 1) == 8 and rx[-1] is True
    for byte in b'BCDEFGH':
        assert port.read(port.DATA, 1) == byte
    assert not port.irq_asserted and not port.rx_timed_out
    port.validate_state()


def test_tx_fifo_busy_shifter_and_half_empty_irq_use_guest_elapsed_time():
    port = configured()
    for value in range(17):
        port.write(port.DATA, 1, value)
    assert len(port.tx) == 16 and port.tx_shift == 0
    assert port.read(port.FLAGS, 1) == port.TX_FULL | port.RX_EMPTY | port.BUSY
    assert port.read(port.INTERRUPT_STATE, 1) == 0
    with pytest.raises(Trap, match='TX FIFO full'):
        port.write(port.DATA, 1, 99)
    for _ in range(100):
        assert port.read(port.FLAGS, 1) & port.BUSY
    assert port.ticks == 0 and port.tx_completed == 0
    port.advance(8)
    assert port.read(port.INTERRUPT_STATE, 1) == 4
    port.advance(8)
    assert port.read(port.FLAGS, 1) == 0x90
    assert port.drain_tx(4) == bytes(range(4))
    assert port.drain_tx() == bytes(range(4, 17))
    port.validate_state()


def test_rx_overrun_retains_first_fifo_bytes_and_requires_error_clear():
    port = configured()
    assert port.receive(bytes(range(20))) == 20
    port.advance(19)
    assert len(port.rx) == 16 and port.rx_overruns == 4
    assert port.read(port.FLAGS, 1) & port.RX_FULL
    assert port.read(port.RECEIVE_STATUS, 1) == 8
    assert bytes(port.read(port.DATA, 1) for _ in range(16)) == bytes(range(16))
    assert port.read(port.RECEIVE_STATUS, 1) == 8
    port.write(port.RECEIVE_STATUS, 1, 0xA5)
    assert port.read(port.RECEIVE_STATUS, 1) == 0
    port.validate_state()


def test_one_byte_fifo_interrupts_and_partial_host_backpressure():
    port = configured(fifo=False)
    assert port.capacity == 1
    assert port.receive(b'Z' * (port.WIRE_CAPACITY + 7)) == port.WIRE_CAPACITY
    assert port.receive(b'X') == 0
    port.advance(1)
    assert port.receive(b'X') == 1
    assert port.read(port.INTERRUPT_STATE, 1) & port.RX_IRQ
    assert port.read(port.DATA, 1) == ord('Z')
    port.write(port.DATA, 1, 65)
    assert port.read(port.FLAGS, 1) & port.TX_EMPTY  # separate shift register
    port.write(port.DATA, 1, 66)
    assert port.read(port.FLAGS, 1) & port.TX_FULL
    assert not port.read(port.INTERRUPT_STATE, 1) & port.TX_IRQ
    port.advance(2)
    assert port.drain_tx(0) == b'' and port.drain_tx(1) == b'A' and port.drain_tx() == b'B'
    port.validate_state()


def test_character_fractional_accounting_is_identical_for_bulk_and_split_advance():
    bulk, split = configured(), configured()
    for port in (bulk, split):
        port.receive(bytes(range(32)))
        for byte in range(17):
            port.write(port.DATA, 1, byte)
    bulk.advance(40)
    for _ in range(40):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    assert bulk.tx_phase == split.tx_phase and bulk.rx_phase == split.rx_phase
    assert bulk.drain_tx() == split.drain_tx() == bytes(range(17))
    assert bulk.rx_received == 32 and bulk.rx_overruns == 16


def test_disable_finishes_started_tx_but_does_not_start_queued_bytes():
    port = configured()
    port.write(port.DATA, 1, 65)
    port.write(port.DATA, 1, 66)
    port.write(port.CONTROL, 1, 0)
    assert port.receive(b'C') == 0
    port.advance(4)
    assert port.drain_tx() == b'A' and list(port.tx) == [66]
    assert port.tx_due is None and port.read(port.FLAGS, 1) & port.BUSY
    port.write(port.CONTROL, 1, 1)
    port.advance(1)
    assert port.drain_tx() == b'B'
    port.validate_state()


@pytest.mark.parametrize('mutation', ['fifo', 'phase', 'irq', 'mode', 'line', 'wire',
                                     'mapping', 'written', 'counter', 'transfer', 'truncating-deque'])
def test_restored_uart_rejects_invalid_fifo_deadline_and_irq_state(mutation):
    from collections import deque
    port = configured()
    if mutation == 'fifo': port.rx = deque(range(17))
    elif mutation == 'phase': port.tx_phase = 123
    elif mutation == 'irq': port.irq_asserted = False
    elif mutation == 'mode': port.values[port.CONTROL] = 0x80
    elif mutation == 'line': port.active_line = -1
    elif mutation == 'wire': port.rx_wire.append(True)
    elif mutation == 'mapping': port.DATA = port.BASE + 1
    elif mutation == 'written': del port.values[port.CONTROL]
    elif mutation == 'counter': port.tx_completed = True
    elif mutation == 'transfer':
        port.rx.append(65)
        port.active_divisor = 0
    elif mutation == 'truncating-deque': port.rx = deque(b'AB', maxlen=2)
    with pytest.raises(ValueError, match='saved OT715 serial'):
        port.validate_state()


def test_input_validation_unknown_divisor_and_callback_rebind_do_not_fabricate_data():
    port = configured()
    for ticks in (-1, True, 1.5):
        with pytest.raises(ValueError): port.advance(ticks)
    for count in (-1, True, 1.5):
        with pytest.raises(ValueError): port.drain_tx(count)
    with pytest.raises(ValueError): port.receive('AT')
    rx, tx, combined = [], [], []
    port.rebind_irq(combined.append, irq_rx=rx.append, irq_tx=tx.append)
    assert combined == [True] and rx == [False] and tx == [True]
    port.write(port.CONTROL, 1, 0)
    port.write(port.DIVISOR_LOW, 1, 0)
    port.write(port.LINE_CONTROL, 1, 0x70)
    port.write(port.CONTROL, 1, 1)
    with pytest.raises(Trap, match='zero baud divisor'):
        port.write(port.DATA, 1, 65)
    with pytest.raises(Trap, match='zero baud divisor'):
        port.receive(b'A')
    assert not port.tx and not port.rx_wire and port.tx_completed == 0
