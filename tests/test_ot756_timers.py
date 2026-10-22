"""OT-756 reload service boundaries; routine fixtures are not boot evidence."""
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot756.timers import Timers
from phoneemu.cpu import CPUModel
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion


def test_reload_service_records_keyed_payload_without_authorizing_other_registers():
    timer = Timers()
    timer.write(timer.SERVICE, 2, 0xA81E)
    assert (timer.service_word, timer.service_payload, timer.service_writes) == (0xA81E, 30, 1)
    assert timer.handles(timer.SERVICE)
    assert timer.handles(0x0600D000)
    assert not timer.handles(0x0600D018)
    with pytest.raises(Trap, match='read semantics unimplemented'):
        timer.read(timer.SERVICE, 2)


@pytest.mark.parametrize('address,width,value', [
    (0x0600D01C, 1, 0xA8), (0x0600D01C, 4, 0xA81E),
    (0x0600D01D, 2, 0xA81E), (0x0600D018, 2, 0),
    (0x0600D01C, 2, 0x281E), (0x0600D01C, 2, 0x1A81E),
])
def test_unsupported_reload_commands_leave_command_ownership_unchanged(address, width, value):
    timer = Timers()
    timer.write(timer.SERVICE, 2, 0xA814)
    before = (timer.service_word, timer.service_payload, timer.service_writes)
    with pytest.raises(Trap, match='unsupported timebase command'):
        timer.write(address, width, value)
    assert (timer.service_word, timer.service_payload, timer.service_writes) == before


def test_48bit_counter_is_coherent_and_read_only_with_explicit_epoch_progression():
    timer = Timers()
    timer.advance(0x123456789ABC)
    before = (timer.counter, timer.elapsed_ticks, timer.epochs)
    for _ in range(5):
        assert [timer.read(timer.COUNTER_BASE + offset, 2) for offset in (0, 4, 8, 0)] == [
            0x9ABC, 0x5678, 0x1234, 0x9ABC]
    assert (timer.counter, timer.elapsed_ticks, timer.epochs) == before
    timer.advance((1 << 48) - timer.counter + 7)
    assert timer.counter == 7
    assert timer.epochs == 2
    with pytest.raises(Trap):
        timer.write(timer.COUNTER_BASE, 2, 1)


@pytest.mark.parametrize('ticks', [-1, True, 1.0, None])
def test_invalid_counter_time_cannot_change_clock_state(ticks):
    timer = Timers()
    with pytest.raises(ValueError):
        timer.advance(ticks)
    assert (timer.counter, timer.elapsed_ticks, timer.epochs) == (0, 0, 0)


def test_saved_timer_data_retains_owned_commands_and_wrapped_counter_epochs():
    timer = Timers()
    timer.validate_state()
    timer.advance((1 << 48) + 17)
    timer.advance(3)
    timer.write(timer.SERVICE, 2, 0xA814)
    timer.write(0x06009100, 2, 8)
    timer.validate_state()
    assert timer.counter == 20


@pytest.mark.parametrize('changed', [
    {'counter': -1}, {'counter': 1 << 48}, {'counter': True},
    {'elapsed_ticks': -1}, {'elapsed_ticks': True},
    {'epochs': -1}, {'epochs': True}, {'epochs': 1},
    {'counter': 1, 'elapsed_ticks': 1},
    {'elapsed_ticks': 1, 'epochs': 1},
    {'service_writes': -1}, {'service_writes': True},
    {'service_word': 0xA814, 'service_payload': 20},
    {'service_writes': 1},
    {'service_writes': 1, 'service_word': 0x2814, 'service_payload': 20},
    {'service_writes': 1, 'service_word': 0xA814, 'service_payload': True},
    {'service_writes': 1, 'service_word': 0xA814, 'service_payload': 21},
    {'configuration': []}, {'configuration': {0x06009004: 2}},
    {'configuration': {0x06009000: -1}},
    {'configuration': {0x06009000: 0x10000}},
    {'configuration': {0x06009000: True}},
])
def test_malformed_saved_timer_data_is_rejected_without_mutation(changed):
    timer = Timers()
    vars(timer).update(changed)
    before = vars(timer).copy()
    with pytest.raises(ValueError, match='OT756 saved'):
        timer.validate_state()
    assert vars(timer) == before


@pytest.mark.parametrize('address,width', [(0x0600D000, 1), (0x0600D000, 4),
                                          (0x0600D002, 2), (0x0600D00C, 2),
                                          (0x0600D018, 2)])
def test_counter_access_contract_does_not_authorize_padding_or_unproved_alarm(address, width):
    with pytest.raises(Trap, match='read semantics unimplemented'):
        Timers().read(address, width)


def test_native_bank_configuration_has_readback_but_no_invented_status_or_running_counter():
    timer = Timers()
    initialized = {0x06009000: 0x83, 0x06009100: 8, 0x06009108: 0xFFFF,
                   0x06009110: 1, 0x06009114: 0, 0x06009200: 0x83,
                   0x06009208: 0xFFFF, 0x06009210: 0, 0x06009214: 0}
    for address, value in initialized.items():
        timer.write(address, 2, value)
    timer.advance(100000)
    assert {address: timer.read(address, 2) for address in initialized} == initialized
    # Standalone timer has no requested clock: virtual bank0 count/status are
    # stopped and clear. This does not establish a bank IRQ or active hardware.
    assert timer.read(0x06009004,2)==0 and timer.read(0x0600900C,2)==0
    for address in (0x06009008, 0x06009104, 0x0600910C):
        with pytest.raises(Trap, match='read semantics unimplemented'):
            timer.read(address, 2)
    for address in (0x06009004, 0x0600900C):
        with pytest.raises(Trap, match='unsupported timebase command'):
            timer.write(address, 2, 0)


@pytest.mark.parametrize('address,width', [(0x06009000, 1), (0x06009100, 4),
                                          (0x06009002, 2), (0x06009018, 2)])
def test_bank_config_rejects_unproved_widths_and_registers(address, width):
    timer = Timers()
    with pytest.raises(Trap):
        timer.write(address, width, 0x83)
    assert timer.configuration == {}


def supported_image():
    filename = os.environ.get('OT756_FIRMWARE')
    if filename is None:
        pytest.skip('Set OT756_FIRMWARE to the supported external OT-756 raw image')
    from ot756.firmware import load_ot756
    path = Path(filename)
    assert path.is_file(), 'OT756_FIRMWARE must name an existing image'
    return load_ot756(path)


@pytest.mark.parametrize('argument', [0, 1, 30, 0x7FF, 0xFFFFFFFF])
def test_original_reload_routine_uses_one_halfword_command_fixture(argument):
    image = supported_image()
    timer = Timers()
    core = CoreMachine(CPUModel('TI925T'), native_hooks='python')
    core.memory.map(MemoryRegion(0x03B47000, 0x1000, 'original reload routine fixture', 'rx'))
    core.memory.write_code(0x03B47000, image.data[0xB47000:0xB48000])
    core.memory.map(MemoryRegion(0x1000, 0x1000, 'fixture return sentinel', 'rx'))
    core.map_device(0x0600D000, 0x1000, timer)
    core.cpu.set_reg(0, argument)
    core.cpu.set_reg(14, 0x1001)
    core.cpu.branch(0x03B477A1)

    def returned(uc, address, width, data):
        core.pending = ('stop', 'routine_returned')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, returned, begin=0x1000, end=0x1000)
    assert core.run(1, quantum=30) == 'routine_returned'
    assert timer.service_word == (argument & 0x7FF) | 0xA800
    assert timer.service_writes == 1
    assert core.cpu.reg(0) == timer.service_word


def test_original_bank_initializer_configuration_fixture_stops_before_irq_installation():
    image = supported_image()
    timer = Timers()
    core = CoreMachine(CPUModel('TI925T'), native_hooks='python')
    core.memory.map(MemoryRegion(0x03B41000, 0x2000, 'original timer initializer fixture', 'rx'))
    core.memory.write_code(0x03B41000, image.data[0xB41000:0xB43000])
    core.memory.map(MemoryRegion(0x2000, 0x1000, 'fixture stack', 'rw'))
    core.map_device(0x06009000, 0x1000, timer)
    core.cpu.set_reg(13, 0x3000)
    core.cpu.branch(0x03B41D3D)

    def configured(uc, address, width, data):
        core.pending = ('stop', 'configuration_only')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, configured, begin=0x03B41D66, end=0x03B41D66)
    assert core.run(1, quantum=40) == 'configuration_only'
    assert timer.configuration == {
        0x06009000: 0x83, 0x06009100: 8, 0x06009108: 0xFFFF,
        0x06009110: 1, 0x06009114: 0, 0x06009200: 0x83,
        0x06009208: 0xFFFF, 0x06009210: 0, 0x06009214: 0}
    assert timer.epochs == 0


def counter_fixture(entry, argument=0):
    image = supported_image()
    timer = Timers()
    core = CoreMachine(CPUModel('TI925T'), native_hooks='python')
    core.memory.map(MemoryRegion(0x03B5E000, 0x1000, 'original counter routine fixture', 'rx'))
    core.memory.write_code(0x03B5E000, image.data[0xB5E000:0xB5F000])
    core.memory.map(MemoryRegion(0x1000, 0x1000, 'fixture return sentinel', 'rx'))
    core.memory.map(MemoryRegion(0x2000, 0x1000, 'fixture stack', 'rw'))
    core.map_device(0x0600D000, 0x1000, timer)
    core.cpu.set_reg(0, argument)
    core.cpu.set_reg(13, 0x3000)
    core.cpu.set_reg(14, 0x1001)
    core.cpu.branch(entry | 1)

    def returned(uc, address, width, data):
        core.pending = ('stop', 'routine_returned')
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, returned, begin=0x1000, end=0x1000)
    return core, timer


def test_original_stable_counter_read_fixture_terminates_without_read_clock_side_effects():
    core, timer = counter_fixture(0x03B5E5E8)
    timer.advance(0x123456789ABC)
    assert core.run(1, quantum=40) == 'routine_returned'
    assert core.cpu.reg(0) == 0x2468ACF1
    assert timer.counter == 0x123456789ABC
    assert timer.epochs == 1


@pytest.mark.parametrize('initial,duration', [(0, 3), (0xFFFD, 5)])
def test_original_delay_fixture_waits_for_explicit_time_and_handles_low_limb_wrap(initial, duration):
    core, timer = counter_fixture(0x03B5E6A8, duration)
    timer.advance(initial)
    assert core.run(1, quantum=40) == 'budget_exhausted'
    assert timer.counter == initial
    for _ in range(10):
        timer.advance(1)
        if core.run(1, quantum=40) == 'routine_returned':
            break
    else:
        pytest.fail('Original delay did not return after its explicit counter deadline')
    assert core.cpu.reg(0) == 0
