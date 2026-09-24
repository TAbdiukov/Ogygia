"""Isolated mailbox authorization; original copied code, no boot claim or stubs."""
import pytest

from ot715.dsp_guard import DspMailboxGuard
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401


SELF_TEST = 0x030808E6


@pytest.fixture
def guarded(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False))
    # Isolate the guard after the ordinary low-code copy. These bytes come
    # directly from the external image; no firmware instructions are replaced.
    start, end, delta = DspMailboxGuard.RANGES[0]
    machine.write(start, machine.firmware.data[start + delta:end + delta])
    guard = DspMailboxGuard(machine)
    yield machine, guard
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data
    for start, end, delta in DspMailboxGuard.RANGES:
        assert machine.read(start, end - start) == machine.firmware.data[start + delta:end + delta]
    machine.factory_fallback.close()
    machine.power_idle.close()


@pytest.mark.parametrize('packet', DspMailboxGuard.COMMANDS)
def test_exact_supported_packet_authorization_changes_no_guest_state(guarded, packet):
    machine, guard = guarded
    machine.write(SELF_TEST, b'\1')
    before_cpu = machine.cpu.snapshot()
    before_ram = machine.read(0x03080000, 0x1000)
    before_devices = machine.devices.snapshot()
    assert guard(packet) is True
    assert guard(list(packet)) is True
    assert machine.cpu.snapshot() == before_cpu
    assert machine.read(0x03080000, 0x1000) == before_ram
    assert machine.devices.snapshot() == before_devices


@pytest.mark.parametrize('flag', [0, 1, 2, 255])
def test_initial_single_word_command_does_not_require_memory_self_test_flag(guarded, flag):
    machine, guard = guarded
    machine.write(SELF_TEST, bytes((flag,)))
    assert guard((0x012B,)) is True
    assert machine.read(SELF_TEST, 1) == bytes((flag,))


@pytest.mark.parametrize('packet', DspMailboxGuard.COMMANDS[1:])
@pytest.mark.parametrize('flag', [0, 2, 255])
def test_memory_operations_require_exact_original_self_test_flag(guarded, packet, flag):
    machine, guard = guarded
    machine.write(SELF_TEST, bytes((flag,)))
    before = machine.cpu.snapshot()
    with pytest.raises(Trap, match='requires the original self-test context'):
        guard(packet)
    assert machine.cpu.snapshot() == before
    assert machine.read(SELF_TEST, 1) == bytes((flag,))


@pytest.mark.parametrize('packet', [(), (0,), (0x012B, 0), (0x012C,),
                                  (0x0437, 1, 0x3024), (0x0437, 1, 0x3024, 2),
                                  (0x0437, 1, 0x3025, 1), (0x0336, 1, 0x3024),
                                  (0x0336, 2, 0x3023), (0x0336, 1, 0x3023, 0)])
def test_unknown_or_changed_packet_stops_without_guest_side_effects(guarded, packet):
    machine, guard = guarded
    machine.write(SELF_TEST, b'\1')
    before = machine.cpu.snapshot()
    with pytest.raises(Trap, match='offline DSP command is not modeled'):
        guard(packet)
    assert machine.cpu.snapshot() == before
    assert machine.read(SELF_TEST, 1) == b'\1'


@pytest.mark.parametrize('address', [0x5808, 0x64A3, 0x03C1C200, 0x03C1C37B,
                                   0x03C25346, 0x03C254DF])
def test_live_instruction_or_literal_change_stops_otherwise_supported_packet(guarded, address):
    machine, guard = guarded
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    before = machine.cpu.snapshot()
    try:
        with pytest.raises(Trap, match='mailbox original code changed'):
            guard((0x012B,))
        assert machine.cpu.snapshot() == before
    finally:
        machine.write(address, original)
    assert guard((0x012B,)) is True


def test_uncopied_low_code_is_rejected_before_authorizing_a_response(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False))
    try:
        guard = DspMailboxGuard(machine)
        with pytest.raises(Trap, match='original code changed at 0x00005808'):
            guard((0x012B,))
    finally:
        machine.factory_fallback.close()
        machine.power_idle.close()


def test_strict_machine_cannot_install_mailbox_adapter(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False))
    assert machine.factory_fallback is None
    before = machine.cpu.snapshot()
    with pytest.raises(Trap, match='requires the exact-image factory guard'):
        DspMailboxGuard(machine)
    assert machine.cpu.snapshot() == before
