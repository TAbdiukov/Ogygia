import pytest

from ot715.dsp import DspControl
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401


def test_strict_profile_preserves_early_writes_but_does_not_invent_device_responses():
    dsp = DspControl()
    dsp.write(dsp.POWER_CONTROL, 2, 0x14)
    assert dsp.read(dsp.POWER_CONTROL, 2) == 0x14
    dsp.write(dsp.POWER_CONFIG, 2, 0x1234)
    assert dsp.read(dsp.POWER_CONFIG, 2) == 0x1234
    for address in (dsp.REVISION, dsp.POWER_STATUS, dsp.FRAME_STATUS):
        with pytest.raises(Trap, match='explicit offline profile'):
            dsp.read(address, 2)
    for address, value in ((dsp.POWER_CONTROL, 0x80), (dsp.FRAME_REQUEST, 1)):
        with pytest.raises(Trap, match='explicit offline profile'):
            dsp.write(address, 2, value)
    dsp.advance(100)
    assert dsp.power_transitions == dsp.frame_snapshots == 0


def test_supported_revision_and_power_acknowledgement_follow_timed_commands():
    dsp = DspControl(offline=True, power_ticks=3)
    assert dsp.read(dsp.REVISION, 2) == 0x1043
    dsp.write(dsp.POWER_CONTROL, 2, 0x14)
    dsp.advance(100)
    assert dsp.read(dsp.POWER_STATUS, 2) == 0
    dsp.write(dsp.POWER_CONTROL, 2, 0x80)
    for _ in range(20):
        assert dsp.read(dsp.POWER_STATUS, 2) == 0
    dsp.advance(2)
    assert dsp.read(dsp.POWER_STATUS, 2) == 0
    dsp.advance(1)
    assert dsp.read(dsp.POWER_STATUS, 2) == 1
    dsp.write(dsp.POWER_CONTROL, 2, 0x40)
    assert dsp.read(dsp.POWER_STATUS, 2) == 1
    dsp.advance(3)
    assert dsp.read(dsp.POWER_STATUS, 2) == 0
    assert dsp.power_transitions == 2


def test_snapshot_requires_request_time_and_release_and_remains_latched():
    dsp = DspControl(offline=True, snapshot_ticks=2)
    dsp.advance(3)
    assert dsp.read(dsp.FRAME_STATUS, 2) == 0
    dsp.write(dsp.FRAME_REQUEST, 2, 1)
    for _ in range(20):
        assert dsp.read(dsp.FRAME_STATUS, 2) == 0
    dsp.advance(1)
    assert dsp.read(dsp.FRAME_STATUS, 2) == 0
    dsp.advance(1)
    value = dsp.read(dsp.FRAME_STATUS, 2)
    assert value == 0xD000  # deadline5 => phase5, counter0, valid
    dsp.advance(100)
    assert dsp.read(dsp.FRAME_STATUS, 2) == value
    with pytest.raises(Trap, match='before prior release'):
        dsp.write(dsp.FRAME_REQUEST, 2, 1)
    dsp.write(dsp.FRAME_REQUEST, 2, 0)
    assert dsp.read(dsp.FRAME_STATUS, 2) == 0
    assert dsp.frame_snapshots == 1


def test_native_zero_and_seven_phase_retries_eventually_observe_a_middle_phase():
    dsp = DspControl(offline=True)
    dsp.advance(6)
    phases, counters = [], []
    while True:
        dsp.write(dsp.FRAME_REQUEST, 2, 1)
        dsp.advance(1)
        value = dsp.read(dsp.FRAME_STATUS, 2)
        assert value & 0x8000
        dsp.write(dsp.FRAME_REQUEST, 2, 0)
        phases.append((value >> 12) & 7)
        counters.append(value & 0xFFF)
        if phases[-1] not in (0, 7):
            break
        assert len(phases) < 4
    assert phases == [7, 0, 1] and counters == [0, 1, 1]


def test_power_config_preserves_original_rmw_and_other_registers_stay_strict():
    dsp = DspControl(offline=True)
    assert dsp.read(dsp.POWER_CONFIG, 2) == 0
    dsp.write(dsp.POWER_CONFIG, 2, 0x35)
    dsp.write(dsp.POWER_CONFIG, 2, dsp.read(dsp.POWER_CONFIG, 2) & 0xFFFA)
    assert dsp.read(dsp.POWER_CONFIG, 2) == 0x30
    for address, width in ((dsp.REVISION, 4), (dsp.FRAME_STATUS + 1, 1), (0x06005000, 2)):
        with pytest.raises(Trap, match='unsupported register/width'):
            dsp.read(address, width)
    for address, value in ((dsp.REVISION, 0x20C3), (dsp.POWER_CONTROL, 0x08), (dsp.FRAME_REQUEST, 2)):
        with pytest.raises(Trap):
            dsp.write(address, 2, value)


def test_bulk_and_split_ticks_capture_the_same_frame_deadline():
    bulk, split = DspControl(offline=True), DspControl(offline=True)
    for dsp in (bulk, split):
        dsp.write(dsp.POWER_CONTROL, 2, 0x80)
        dsp.write(dsp.FRAME_REQUEST, 2, 1)
    bulk.advance(10)
    for _ in range(10):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    assert bulk.read(bulk.FRAME_STATUS, 2) == 0x9000


def test_pending_power_requests_and_aborted_snapshots_are_not_unconditional_success():
    dsp = DspControl(offline=True)
    dsp.write(dsp.POWER_CONTROL, 2, 0x80)
    with pytest.raises(Trap, match='pending transition'):
        dsp.write(dsp.POWER_CONTROL, 2, 0x40)
    dsp.write(dsp.FRAME_REQUEST, 2, 1)
    dsp.write(dsp.FRAME_REQUEST, 2, 0)
    dsp.advance(10)
    assert dsp.read(dsp.FRAME_STATUS, 2) == 0 and dsp.frame_snapshots == 0
    with pytest.raises(ValueError):
        DspControl(offline=True, phase_ticks=0)
    with pytest.raises(ValueError):
        dsp.advance(-1)


def read_frame_counter(dsp):
    return (dsp.read(dsp.FRAME_COUNTER_HIGH, 2) << 16) | dsp.read(dsp.FRAME_COUNTER_LOW, 2)


@pytest.mark.parametrize('phase_ticks', [1, 3, 11])
def test_frame_counter_advances_only_with_complete_abstract_frames(phase_ticks):
    dsp = DspControl(offline=True, phase_ticks=phase_ticks)
    frame_ticks = 8 * phase_ticks
    assert read_frame_counter(dsp) == 0
    dsp.advance(frame_ticks - 1)
    before = dsp.snapshot()
    for _ in range(20):
        assert read_frame_counter(dsp) == 0
    assert dsp.snapshot() == before  # MMIO reads do not create elapsed time.
    dsp.advance(1)
    assert read_frame_counter(dsp) == dsp.snapshot()['frame_counter'] == 1
    observed = []
    for _ in range(10):
        dsp.advance(frame_ticks)
        observed.append(read_frame_counter(dsp))
    assert observed == list(range(2, 12))
    assert not dsp.power_running and not dsp.frame_requested
    assert dsp.power_transitions == dsp.frame_snapshots == 0


def test_frame_counter_carries_between_halfwords_and_wraps_at_32_bits():
    dsp = DspControl(offline=True, phase_ticks=3)
    frame_ticks = 24
    dsp.advance(0xFFFF * frame_ticks)
    assert dsp.read(dsp.FRAME_COUNTER_HIGH, 2) == 0
    assert dsp.read(dsp.FRAME_COUNTER_LOW, 2) == 0xFFFF
    dsp.advance(frame_ticks)
    assert dsp.read(dsp.FRAME_COUNTER_HIGH, 2) == 1
    assert dsp.read(dsp.FRAME_COUNTER_LOW, 2) == 0
    dsp.advance((0xFFFFFFFF - 0x10000) * frame_ticks)
    assert read_frame_counter(dsp) == 0xFFFFFFFF
    dsp.advance(frame_ticks - 1)
    assert read_frame_counter(dsp) == 0xFFFFFFFF
    dsp.advance(1)
    assert read_frame_counter(dsp) == dsp.snapshot()['frame_counter'] == 0
    dsp.advance(frame_ticks)
    assert read_frame_counter(dsp) == 1


def test_frame_counter_and_latched_snapshot_share_the_abstract_time_domain():
    dsp = DspControl(offline=True, phase_ticks=3, snapshot_ticks=2)
    dsp.advance(0x1234 * 24 + 19)
    dsp.write(dsp.FRAME_REQUEST, 2, 1)
    dsp.advance(2)
    value = dsp.read(dsp.FRAME_STATUS, 2)
    assert value & 0x8000
    assert (value >> 12) & 7 == 7
    assert value & 0xFFF == read_frame_counter(dsp) & 0xFFF == 0x234
    dsp.advance(24)
    assert read_frame_counter(dsp) == 0x1235
    assert dsp.read(dsp.FRAME_STATUS, 2) == value


def test_frame_counter_is_offline_only_read_only_and_exact_halfword_width():
    strict, offline = DspControl(), DspControl(offline=True)
    assert strict.snapshot()['frame_counter'] is None
    for address in (DspControl.FRAME_COUNTER_LOW, DspControl.FRAME_COUNTER_HIGH):
        with pytest.raises(Trap, match='explicit offline profile'):
            strict.read(address, 2)
        for dsp in (strict, offline):
            for width in (1, 4):
                with pytest.raises(Trap, match='unsupported register/width'):
                    dsp.read(address, width)
                with pytest.raises(Trap, match='unsupported register/width'):
                    dsp.write(address, width, 0)
            with pytest.raises(Trap, match='unsupported register/width'):
                dsp.read(address + 1, 2)
            with pytest.raises(Trap, match='unmodeled/read-only'):
                dsp.write(address, 2, 0)
    assert read_frame_counter(offline) == 0


def test_auxiliary_strobes_preserve_pending_dsp_handshake_and_do_not_create_status():
    dsp = DspControl(offline=True)
    dsp.write(dsp.POWER_CONTROL, 2, 0x80)
    due = dsp.power_due
    for command in (0x200, 0x100):
        dsp.write(dsp.POWER_CONTROL, 2, command)
        assert dsp.auxiliary_command == command
        assert dsp.read(dsp.POWER_CONTROL, 2) == command
        assert dsp.read(dsp.POWER_STATUS, 2) == 0
        assert dsp.power_due == due and dsp.power_target is True
        assert dsp.power_transitions == dsp.frame_snapshots == 0
    dsp.advance(2)
    assert dsp.read(dsp.POWER_STATUS, 2) == 1 and dsp.power_transitions == 1
    for command in (0x100, 0x200):
        with pytest.raises(Trap, match='explicit offline profile'):
            DspControl().write(dsp.POWER_CONTROL, 2, command)


@pytest.mark.parametrize('entry, command', [(0x03CF09A8, 0x200), (0x03CF09C2, 0x100)])
def test_external_original_auxiliary_command_and_delay_leave_dsp_state_unchanged(firmware, tmp_path, entry, command):
    from ot715.machine import OT715Machine
    from phoneemu.memory import MemoryRegion

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          stop_at='MILESTONE_THUMB_BOOTSTRAP')
    assert machine.run(500) == 'MILESTONE_THUMB_BOOTSTRAP'
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack/return', 'rwx', 0))

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'native_auxiliary_returned')
        uc.emu_stop()

    machine._code_hook(returned, 0x00100000)
    before = machine.dsp.snapshot()
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.branch(entry | 1)
    assert machine.run(100) == 'native_auxiliary_returned'
    assert machine.dsp.auxiliary_command == command
    assert machine.dsp.ticks > before['ticks']
    assert machine.dsp.power_running == before['power_running']
    assert machine.dsp.power_transitions == before['power_transitions']
    assert machine.dsp.frame_snapshots == before['frame_snapshots']
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


def test_external_native_revision_and_copied_snapshot_reader_complete(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile

    events, destinations = [], []

    def trace(category, event, **fields):
        if category == 'dsp':
            events.append((event, fields))

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          trace=trace, profile=OT715Profile(factory_resource_fallback=True))

    def snapshot_entry(uc, address, size, data):
        destinations.append(machine.cpu.reg(0))

    def checkpoint(uc, address, size, data):
        machine.pending = ('stop', 'native_revision_initializer_completed')
        uc.emu_stop()

    machine._code_hook(snapshot_entry, 0x00005438)
    machine._code_hook(checkpoint, 0x03C25A48)
    assert machine.run(3000, quantum=1000) == 'native_revision_initializer_completed'
    assert machine.read(0x03084DF9, 1) == b'\x01'
    names = [name for name, _ in events if name.startswith('frame_')]
    assert names == ['frame_request', 'frame_snapshot', 'frame_release']
    sample = next(fields for name, fields in events if name == 'frame_snapshot')
    assert sample['phase'] not in (0, 7)
    assert len(destinations) == 1
    assert machine.read(destinations[0], 1) == bytes((sample['phase'],))
    assert machine.read(destinations[0] + 2, 2) == sample['counter'].to_bytes(2, 'little')
    assert machine.dsp.frame_snapshots == 1 and not machine.dsp.frame_requested
    assert machine.dsp.power_control == 0x14 and machine.dsp.power_transitions == 0
    raw = firmware.read_bytes()
    assert machine.read(0x5438, 0x30) == raw[0x50C5C0:0x50C5F0]
    assert machine.read(0x03A00000, len(raw)) == bytes(machine.flash.data) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]


def test_external_original_copied_frame_getter_reads_high_then_low_halfwords(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from phoneemu.memory import MemoryRegion

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          stop_at='MILESTONE_OS_BOOTSTRAP')
    try:
        assert machine.run(1000, quantum=1000) == 'MILESTONE_OS_BOOTSTRAP'
        raw = firmware.read_bytes()
        # This is the real reset's copy, not a host replacement of the getter.
        assert machine.read(0x56D4, 14) == raw[0x50C85C:0x50C86A]
        assert machine.read(0x5718, 4) == raw[0x50C8A0:0x50C8A4]
        assert machine.u32(0x5718) == 0x06006040
        machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture return', 'rwx', 0))

        def returned(uc, address, size, data):
            machine.pending = ('stop', 'native frame getter returned')
            uc.emu_stop()

        machine._code_hook(returned, 0x00100000)
        observed = []
        original_read = machine.dsp.read
        def observe_read(address, width):
            observed.append((address, width, machine.cpu.reg(15)))
            return original_read(address, width)
        machine.dsp.read = observe_read
        frame_ticks = machine.dsp.phase_ticks * 8
        for total_frames in (0xFFFF, 0x10000, 0x12345678, 0xFFFFFFFF, 0x100000000):
            machine.dsp.advance(total_frames * frame_ticks - machine.dsp.ticks)
            before = machine.dsp.snapshot()
            observed.clear()
            machine.cpu.set_reg(14, 0x00100001)
            machine.cpu.branch(0x56D5)
            assert machine.run(1, quantum=100) == 'native frame getter returned'
            assert machine.cpu.reg(0) == total_frames & 0xFFFFFFFF
            assert observed == [(DspControl.FRAME_COUNTER_HIGH, 2, 0x56D8),
                                (DspControl.FRAME_COUNTER_LOW, 2, 0x56DA)]
            assert machine.dsp.snapshot() == before
        assert machine.read(0x03A00000, len(raw)) == bytes(machine.flash.data) == raw
    finally:
        machine.factory_fallback.close()
