"""Original auxiliary-domain commands retain native delays and shutdown polling."""
import pytest

from ot715.dsp import DspControl
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401


def test_auxiliary_domain_requests_change_only_status_bit1_after_elapsed_time():
    dsp = DspControl(offline=True, aux_power_ticks=3)
    assert dsp.read(dsp.POWER_STATUS, 2) == 0
    for command, previous, target in ((0x20, 0, 2), (0x10, 2, 0)):
        dsp.write(dsp.POWER_CONTROL, 2, command)
        before = dsp.snapshot()
        for _ in range(20):
            assert dsp.read(dsp.POWER_STATUS, 2) == previous
            assert dsp.read(dsp.POWER_CONTROL, 2) == command
        assert dsp.snapshot() == before  # Reads create neither time nor completion.
        dsp.advance(2)
        assert dsp.read(dsp.POWER_STATUS, 2) == previous
        dsp.advance(1)
        assert dsp.read(dsp.POWER_STATUS, 2) == target
    assert dsp.aux_power_transitions == 2
    assert dsp.power_transitions == dsp.frame_snapshots == 0


def test_request_to_stopped_domain_does_not_fabricate_a_busy_status_bit():
    dsp = DspControl(offline=True)
    dsp.write(dsp.POWER_CONTROL, 2, 0x10)
    for _ in range(2):
        assert dsp.read(dsp.POWER_STATUS, 2) == 0
        dsp.advance(1)
    assert dsp.read(dsp.POWER_STATUS, 2) == 0
    assert dsp.aux_power_transitions == 1 and dsp.aux_power_due is None


def test_dsp_auxiliary_and_snapshot_transactions_have_independent_deadlines():
    dsp = DspControl(offline=True, power_ticks=3, aux_power_ticks=2, snapshot_ticks=4)
    dsp.write(dsp.POWER_CONTROL, 2, 0x80)
    dsp.write(dsp.POWER_CONTROL, 2, 0x20)
    dsp.write(dsp.FRAME_REQUEST, 2, 1)
    assert (dsp.power_due, dsp.aux_power_due, dsp.frame_due) == (3, 2, 4)
    dsp.advance(2)
    assert dsp.read(dsp.POWER_STATUS, 2) == 2
    assert dsp.power_due == 3 and dsp.frame_due == 4
    dsp.advance(1)
    assert dsp.read(dsp.POWER_STATUS, 2) == 3
    dsp.write(dsp.POWER_CONTROL, 2, 0x10)
    dsp.advance(1)
    assert dsp.read(dsp.POWER_STATUS, 2) == 3 and dsp.frame_snapshots == 1
    dsp.advance(1)
    assert dsp.read(dsp.POWER_STATUS, 2) == 1
    dsp.write(dsp.POWER_CONTROL, 2, 0x20)
    dsp.advance(2)
    dsp.write(dsp.POWER_CONTROL, 2, 0x40)
    dsp.advance(3)
    assert dsp.read(dsp.POWER_STATUS, 2) == 2
    assert dsp.power_transitions == 2 and dsp.aux_power_transitions == 3


def test_auxiliary_commands_do_not_conflate_serial_strobes_or_pending_dsp_requests():
    dsp = DspControl(offline=True)
    dsp.write(dsp.POWER_CONTROL, 2, 0x20)
    dsp.write(dsp.POWER_CONTROL, 2, 0x80)
    for command in (0x200, 0x100):
        dsp.write(dsp.POWER_CONTROL, 2, command)
        assert dsp.auxiliary_command == command
        assert (dsp.power_due, dsp.aux_power_due) == (2, 2)
        assert dsp.read(dsp.POWER_STATUS, 2) == 0
    dsp.advance(2)
    assert dsp.read(dsp.POWER_STATUS, 2) == 3


def test_auxiliary_bulk_and_split_advancement_preserve_completion_deadlines():
    bulk, split = DspControl(offline=True), DspControl(offline=True)
    for dsp in (bulk, split):
        dsp.write(dsp.POWER_CONTROL, 2, 0x80)
        dsp.write(dsp.POWER_CONTROL, 2, 0x20)
        dsp.write(dsp.FRAME_REQUEST, 2, 1)
    bulk.advance(10)
    for _ in range(10):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()


@pytest.mark.parametrize('command', [0x10, 0x20])
def test_strict_mode_and_overlapping_auxiliary_requests_reject_without_mutation(command):
    strict, offline = DspControl(), DspControl(offline=True)
    before = strict.snapshot()
    with pytest.raises(Trap, match='explicit offline profile'):
        strict.write(strict.POWER_CONTROL, 2, command)
    assert strict.snapshot() == before
    offline.write(offline.POWER_CONTROL, 2, command)
    before = offline.snapshot()
    for repeated in (0x10, 0x20):
        with pytest.raises(Trap, match='auxiliary power command during a pending transition'):
            offline.write(offline.POWER_CONTROL, 2, repeated)
        assert offline.snapshot() == before


@pytest.mark.parametrize('command', [1, 8, 0x30, 0x60])
def test_terminal_and_unknown_combined_commands_remain_strict(command):
    dsp = DspControl(offline=True)
    before = dsp.snapshot()
    with pytest.raises(Trap, match='unsupported power command'):
        dsp.write(dsp.POWER_CONTROL, 2, command)
    assert dsp.snapshot() == before


@pytest.mark.parametrize('value', [0, -1, True, 1.5])
def test_auxiliary_transition_delay_requires_positive_integer_ticks(value):
    with pytest.raises(ValueError, match='aux_power_ticks'):
        DspControl(offline=True, aux_power_ticks=value)


@pytest.mark.parametrize('width', [1, 4])
def test_auxiliary_commands_accept_only_halfword_accesses(width):
    dsp = DspControl(offline=True)
    before = dsp.snapshot()
    for command in (0x10, 0x20):
        with pytest.raises(Trap, match='unsupported register/width'):
            dsp.write(dsp.POWER_CONTROL, width, command)
        assert dsp.snapshot() == before


def test_external_original_auxiliary_helpers_delay_update_cache_and_return(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from phoneemu.memory import MemoryRegion

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path)
    try:
        machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture return', 'rwx', 0))
        machine.cpu.set_reg(13, 0x03070F00)
        raw = firmware.read_bytes()
        mapped_nor = machine.read(0x03A00000, len(raw))
        assert machine.read(0x03C0B3F6, 0x4C) == raw[0x20B3F6:0x20B442]
        assert machine.read(0x03C0B4F4, 12) == raw[0x20B4F4:0x20B500]

        def returned(uc, address, size, data):
            machine.pending = ('stop', 'native_auxiliary_power_helper_returned')
            uc.emu_stop()

        machine._code_hook(returned, 0x00100000)
        # Keep the independent DSP bit active during both auxiliary helpers.
        machine.dsp.write(DspControl.POWER_CONTROL, 2, 0x80)
        machine.dsp.advance(machine.dsp.power_ticks)
        for entry, command, expected in ((0x03C0B422, 0x20, 1), (0x03C0B3F6, 0x10, 0)):
            start_counter = machine.timers.counter
            machine.cpu.set_reg(14, 0x00100001)
            machine.cpu.branch(entry | 1)
            assert machine.run(100, quantum=100) == 'native_auxiliary_power_helper_returned'
            assert machine.dsp.power_control == command
            assert machine.read(0x03080157, 1) == bytes((expected,))
            assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == 0x03070F00
            # Original64-unit delay becomes ceil(64/32)=2 free-counter counts,
            # and03CF1048 waits until the counter is strictly beyond that sum.
            # A phase now advances6144/325 counts, rather than one count.
            assert machine.irq.gate_depth == 0 and machine.timers.counter - start_counter > 2
            # The helper updates its native cache without polling status. Its
            # counter delay need not exhaust the independent HLE domain delay;
            # finish that genuine deadline before expecting the target bit.
            if machine.dsp.aux_power_due is not None:
                remaining = machine.dsp.aux_power_due - machine.dsp.ticks
                assert 0 < remaining <= machine.dsp.aux_power_ticks
                for _ in range(remaining):
                    machine._advance_devices(None)
            assert machine.dsp.read(DspControl.POWER_STATUS, 2) == 1 | (expected << 1)
            assert machine.dsp.power_transitions == 1
            assert machine.power_idle.requests == machine.power_idle.wakes == 0
        assert machine.dsp.aux_power_transitions == 2
        assert machine.read(0x03A00000, len(raw)) == mapped_nor
        assert bytes(machine.flash.data) == raw  # Read-only virtual factory view creates no NOR writes.
    finally:
        machine.factory_fallback.close()
        machine.power_idle.close()


def test_external_original_shutdown_polls_bit1_clear_then_reaches_strict_terminal_command(firmware, tmp_path):
    from ot715.machine import OT715Machine

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path)
    try:
        raw = firmware.read_bytes()
        mapped_nor = machine.read(0x03A00000, len(raw))
        machine.cpu.set_reg(13, 0x03070F00)
        machine.dsp.aux_power_ticks = 12  # Longer than the native fixed delay, proving the poll.
        machine.dsp.write(DspControl.POWER_CONTROL, 2, 0x20)
        machine.dsp.advance(12)
        reads = []
        original_read = machine.dsp.read

        def observed_read(address, width):
            value = original_read(address, width)
            if address == DspControl.POWER_STATUS:
                reads.append((machine.cpu.reg(15), value, machine.dsp.ticks))
            return value

        machine.dsp.read = observed_read
        machine.cpu.branch(0x03C0B275)
        with pytest.raises(Trap, match='native shutdown has no typed original producer/copy owner'):
            machine.run(100, quantum=100)
        assert reads and all(pc == 0x03C0B28A for pc, _, _ in reads)
        assert any(value & 2 for _, value, _ in reads)
        assert reads[-1][1] == 0 and reads[-1][2] >= 24
        assert machine.cpu.reg(15) == 0x03C0B292 and machine.cpu.reg(0) == 1
        assert machine.dsp.power_control == 0x10 and machine.dsp.aux_power_transitions == 2
        assert machine.irq.gate_depth == 0
        assert machine.power_idle.requests == machine.power_idle.wakes == 0
        assert machine.read(0x03A00000, len(raw)) == mapped_nor
        assert bytes(machine.flash.data) == raw
    finally:
        machine.factory_fallback.close()
        machine.power_idle.close()
