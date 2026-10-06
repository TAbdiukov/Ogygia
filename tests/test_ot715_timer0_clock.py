"""Timer0 clock domains keep native calibration and IRQs separate."""
from dataclasses import replace
import json
from types import SimpleNamespace
import zipfile

import pytest

from ot715 import state
from ot715.interrupts import InterruptController
from ot715.profile import OT715Profile
from ot715.timers import Timers
from phoneemu.savestates import export_context, load_state, save_state
from test_ot715_elapsed_work import make_board
from test_ot715_factory_resources import firmware  # noqa: F401


BASE = Timers.BASES[0]


@pytest.mark.parametrize('value', [0, 1, None, 'true', 1.5])
def test_timer0_domain_requires_boolean_profile_and_device_selection(value):
    with pytest.raises(ValueError, match='timer0 board clock selection must be boolean'):
        Timers(timer0_board_clock=value)
    with pytest.raises(ValueError, match='timer0 board clock selection must be boolean'):
        OT715Profile(timer0_board_clock=value)


@pytest.mark.parametrize('board_clock', [False, True])
@pytest.mark.parametrize('board_ticks,work_ticks', [(0, 3), (7, 0), (9, 2)])
def test_timer0_domain_is_separate_from_calibration_other_timers_and_free_counter(
        board_clock, board_ticks, work_ticks):
    timers = Timers(timer0_board_clock=board_clock, free_counter_ratio='3/2')
    for base in timers.BASES:
        timers.write(base, 2, 0x83)
    timers.advance(board_ticks, compare_ticks=work_ticks)
    timer0_ticks = board_ticks if board_clock else work_ticks
    assert [channel.counter for channel in timers.channels] == [
        -timer0_ticks % 65536, -work_ticks % 65536, -work_ticks % 65536]
    assert timers.counter == board_ticks * 3 // 2
    assert timers.free_counter_remainder == board_ticks * 3 % 2
    snapshot = timers.snapshot()
    assert snapshot['timer0_clock_ticks'] == timer0_ticks
    assert snapshot['timer0_clock_domain'] == ('board' if board_clock else 'cpu_work')
    assert snapshot['compare_ticks'] == work_ticks
    before = timers.snapshot()
    for base in timers.BASES:
        assert timers.read(base + 0xC, 2) == timers.read(base + 0xC, 2)
    assert timers.read(Timers.TIMEBASE, 2) == timers.read(Timers.TIMEBASE, 2)
    assert timers.snapshot() == before  # Reads do not move either clock.


def test_timer0_independent_wait_latches_masked_irq_and_native_disable_acknowledges():
    irq = InterruptController()
    timers = Timers(irq, timer0_board_clock=True)
    timers.write(BASE + 0x14, 2, 0xFFFD)
    timers.write(BASE, 2, 0x4083)
    assert timers.timer0_deadline() == 3
    timers.advance(2, compare_ticks=0)
    assert not irq.pending and timers.timer0_deadline() == 1
    timers.advance(1, compare_ticks=0)
    assert timers.channels[0].status == 4
    assert irq.pending == 1 << 21 and not irq.irq_asserted
    assert timers.timer0_deadline() is None  # Latched cause cannot freeze devices.
    assert timers.compare_ticks == 0
    assert timers.channels[1].counter == timers.channels[2].counter == 0
    irq.write(irq.BASE + 0x94, 2, 1 << 5)
    assert irq.irq_pending == 1 << 21
    assert timers.read(BASE + 4, 2) == timers.read(BASE + 4, 2) == 4
    irq.raise_irq(2)
    timers.write(BASE, 2, 0x83)
    assert timers.channels[0].status == 0 and irq.pending == 4


def test_timer0_deadline_wrap_invalid_target_disable_and_latched_other_comparator():
    timers = Timers(timer0_board_clock=True)
    timers.write(BASE + 8, 2, 9)
    timers.write(BASE + 0x10, 2, 0)  # Equal target: next wrap, not an immediate cause.
    timers.write(BASE + 0x14, 2, 7)
    timers.write(BASE, 2, 0x4883)
    assert timers.timer0_deadline() == 3
    timers.advance(3, compare_ticks=0)
    assert timers.channels[0].status == 4 and timers.timer0_deadline() == 7
    timers.advance(7, compare_ticks=0)
    assert timers.channels[0].status == 6 and timers.timer0_deadline() is None
    timers.write(BASE + 0x10, 2, 10)  # Target outside reload period never matches.
    assert timers.timer0_deadline() is None
    timers.write(BASE + 0x10, 2, 0)
    assert timers.timer0_deadline() == 10
    timers.write(BASE, 2, 0x4803)  # Counter disabled while comparator enables remain.
    assert timers.timer0_deadline() is None
    assert Timers().timer0_deadline() is None


@pytest.mark.parametrize('divisor', [1, 2, 4, 8])
def test_elapsed_catchup_clips_timer0_before_frame_independent_of_cpu_batch_size(divisor):
    machine, _ = make_board(experimental=False, divisor=divisor)
    machine.profile = replace(machine.profile, timer0_board_clock=True)
    machine.timers.timer0_board_clock = True
    machine.virtual_clock.phase_remainder = 0
    before_work = machine.timers.compare_ticks
    machine.timers.write(BASE + 0x14, 2, 0xFFFB)
    machine.timers.write(BASE, 2, 0x4083)
    budgets = []
    for _ in range(divisor):
        budgets.append(machine.virtual_clock.next_budget(1000, 0x10))
        machine._advance_devices(None)
        if len(budgets) == 1:
            assert machine.time == 5  # Native timer0 cause before independent frame8.
            assert machine.timers.channels[0].status == 4
            assert not machine.frame_timer.frame_pending
        elif len(budgets) == 2:
            assert machine.time == 8 and machine.frame_timer.frame_pending
        else:
            assert machine.time == 15 and machine.frame_timer.frame_pending
    assert sum(budgets) == 6000  # Intended work rate is held constant across slices.
    assert machine.timers.compare_ticks == before_work + 1
    assert machine.time in (5, 8, 15) and machine._board_tick_debt > 0
    # The latched timer0 cause does not freeze catch-up; the independent frame
    # retains its own acknowledgement boundary and therefore wins at phase8.
    if machine.time == 5:
        machine._advance_devices(None)
        assert machine.time == machine.frame_timer.ticks == 8
    # The first pending frame can allow progress up to (but not across) its
    # next edge at16. A retained timer0 cause must not freeze those phases.
    machine._advance_devices(None)
    assert machine.time == machine.frame_timer.ticks == 15
    assert machine.frame_timer.frame_pending
    assert machine.timers.channels[0].counter == 0xFFF1


def test_explicit_work_domain_does_not_clip_elapsed_board_catchup():
    machine, _ = make_board(experimental=False)
    machine.timers.write(BASE + 0x14, 2, 0xFFFB)
    machine.timers.write(BASE, 2, 0x4083)
    machine._advance_devices(None)
    assert machine.time == 8 and machine.timers.channels[0].counter == 0xFFFF
    assert machine.timers.channels[0].status == 0


@pytest.mark.parametrize('delay,counter', [(15, 0), (30, 0x0008)])
def test_external_original_timer0_arm_transaction_retains_width_mask_and_delay(firmware, delay, counter):
    from unicorn import UC_HOOK_CODE
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    core = CoreMachine(CPUModel(), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    raw = firmware.read_bytes()
    core.memory.map(MemoryRegion(0x8000, 0x1000, 'original copied timer0 code', 'rx'))
    core.write(0x8000, raw[0x507188 + 0x8000:0x507188 + 0x9000])
    timers = Timers(timer0_board_clock=True)
    core.map_device(BASE, 0x1000, timers, 'OT715 timer0')
    timers.channels[0].counter = counter
    timers.write(BASE + 0x10, 2, (counter - 3 * delay - 10) & 0xFFFF)
    timers.write(BASE, 2, 0x0883)
    # Execute original8AF4..8B16 between critical-section entry and unmask.
    # R5 is the caller's real15/30 argument; no instruction or branch is changed.
    core.cpu.set_reg(5, delay)
    core.cpu.branch(0x8AF5)
    def armed(uc, address, size, _):
        core.pending = ('stop', 'original timer0 arm complete')
        uc.emu_stop()
    core.uc.hook_add(UC_HOOK_CODE, armed, begin=0x8B18, end=0x8B18)
    assert core.run(1, quantum=64) == 'original timer0 arm complete'
    assert timers.read(BASE + 0x14, 2) == (counter - 3 * delay) & 0xFFFF
    assert timers.read(BASE, 2) == 0x7883
    assert timers.timer0_deadline() == 3 * delay
    assert timers.ticks == timers.compare_ticks == 0  # Transaction reads are stable.
    assert core.read(0x8000, 0x1000) == raw[0x50F188:0x510188]


def test_default_independent_timer0_state_identity_is_explicit_and_work_domain_is_distinct():
    def configuration(profile):
        return state.configuration(SimpleNamespace(profile=profile,
            elapsed_work_pacing=False, native_irq_gate=True, native_poll_cache_enabled=True))
    default = configuration(OT715Profile())
    assert OT715Profile().timer0_board_clock is True
    assert default['timer0_board_clock'] is True
    assert configuration(OT715Profile(timer0_board_clock=True)) == default
    assert configuration(OT715Profile(timer0_board_clock=False)) == {
        key: value for key, value in default.items() if key != 'timer0_board_clock'}
    assert state.VERSION == 3


def test_timer0_state_identity_rejects_nonboolean_instead_of_normalizing_truthiness():
    profile = OT715Profile()
    object.__setattr__(profile, 'timer0_board_clock', 0)
    with pytest.raises(ValueError, match='timer0 board clock selection must be boolean'):
        state.configuration(SimpleNamespace(profile=profile,
            elapsed_work_pacing=False, native_irq_gate=True, native_poll_cache_enabled=True))


@pytest.fixture
def timing_machine(firmware, tmp_path):
    from ot715.machine import OT715Machine
    machine = OT715Machine(firmware, output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False, timer0_board_clock=True,
                             cpu_work_scale='1/3', cpu_slice_divisor=4),
        nvram=tmp_path / 'phone.nv', fresh_nvram=True,
        audio_config={'playback': False, 'wav_dump': False})
    try:
        yield machine
    finally:
        state.dispose(machine)


def test_timer0_save_load_restores_domain_pending_irq_deadline_and_fractional_work(
        timing_machine, tmp_path):
    machine = timing_machine
    assert machine.timers.timer0_board_clock is True
    machine.virtual_clock.next_budget(1000, 0)
    machine.virtual_clock.advance_slice(1)
    machine.timers.write(BASE + 0x10, 2, 0xFFFC)
    machine.timers.write(BASE + 0x14, 2, 0xFFF7)
    machine.timers.write(BASE, 2, 0x4883)
    machine.timers.advance(4, compare_ticks=1)
    machine.time, machine._board_tick_debt = 4, 13
    assert machine.irq.pending & (1 << 21) and not machine.irq.irq_asserted
    assert machine.timers.timer0_deadline() == 5
    path = tmp_path / 'timer0-clock.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        assert clone.timers.snapshot() == machine.timers.snapshot()
        assert clone.timers.timer0_deadline() == 5
        assert clone.virtual_clock.snapshot() == machine.virtual_clock.snapshot()
        assert clone.time == 4 and clone._board_tick_debt == 13
        assert clone.irq.snapshot() == machine.irq.snapshot()
        clone.timers.advance(5, compare_ticks=0)
        assert clone.timers.channels[0].status == 6
        assert clone.timers.compare_ticks == 1
        assert clone.virtual_clock.next_budget(1000, 0x10) == machine.virtual_clock.next_budget(1000, 0x10)
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('value,error', [
    (1, 'Saved OT715 timer0 board clock selection must be boolean'),
    (False, 'Saved OT715 timer0 clock selection differs from its constructed profile'),
])
def test_invalid_archived_timer0_domain_rejects_without_mutating_live_machine(
        timing_machine, tmp_path, value, error):
    machine = timing_machine
    path = tmp_path / 'invalid-timer0-domain.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(entries['manifest.json'])
    timer_node = next(node for node in manifest['graph']['nodes']
                      if node.get('cls') == 'ot715.timers.Timers')
    timer_node['attrs']['timer0_board_clock'] = value
    entries['manifest.json'] = json.dumps(manifest).encode('utf8')
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    before = (export_context(machine.cpu.save(), machine.cpu), machine.time,
              machine.timers.snapshot(), machine.irq.snapshot())
    with pytest.raises(ValueError, match=error):
        load_state(machine, path)
    assert before == (export_context(machine.cpu.save(), machine.cpu), machine.time,
                      machine.timers.snapshot(), machine.irq.snapshot())


def test_previous_version2_default_archive_without_timer0_field_retains_work_domain(
        timing_machine, tmp_path):
    machine = timing_machine
    machine.profile = replace(machine.profile, timer0_board_clock=False)
    machine.timers.timer0_board_clock = False
    machine.timers.advance(17, compare_ticks=3)
    path = tmp_path / 'previous-default-clock.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(entries['manifest.json'])
    timer_node = next(node for node in manifest['graph']['nodes']
                      if node.get('cls') == 'ot715.timers.Timers')
    del timer_node['attrs']['timer0_board_clock']
    entries['manifest.json'] = json.dumps(manifest).encode('utf8')
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    clone = load_state(machine, path)
    try:
        assert clone.timers.timer0_board_clock is False
        assert clone.timers.snapshot()['timer0_clock_domain'] == 'cpu_work'
        assert clone.timers.snapshot()['timer0_clock_ticks'] == 3
        assert clone.timers.ticks == 17
        assert clone.timers.snapshot() == machine.timers.snapshot()
    finally:
        state.dispose(clone)
