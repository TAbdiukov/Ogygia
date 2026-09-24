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
    ranges = (DspMailboxGuard.RANGES + DspMailboxGuard.SETUP_RANGES
              + DspMailboxGuard.SELECTOR_RANGES + DspMailboxGuard.AUDIO_RANGES)
    for start, end, delta in ranges:
        if start < 0x3000000:
            machine.write(start, machine.firmware.data[start + delta:end + delta])
    # Descriptor supplied by native C1E0AE in a real reset run. This fixture
    # isolates authorization, rather than claiming to initialize the DSP.
    machine.write(0x030815A0, bytes.fromhex('00a0fe03b88fff03'))
    machine.write(0x030806D8, bytes.fromhex('fbe0c103'))
    machine.write(0x030806E2, b'\x06\0')
    machine.write(0x0308159C, b'\1\0\1')
    machine.write(0x0307EBF8, b'\0\x80\0\0')
    guard = DspMailboxGuard(machine)
    yield machine, guard
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data
    for start, end, delta in ranges:
        assert machine.read(start, end - start) == machine.firmware.data[start + delta:end + delta]
    machine.factory_fallback.close()
    machine.power_idle.close()


@pytest.mark.parametrize('packet', DspMailboxGuard.COMMANDS)
def test_exact_supported_packet_authorization_changes_no_guest_state(guarded, packet):
    machine, guard = guarded
    machine.write(SELF_TEST, b'\1')
    if packet in guard.AUDIO_SETUPS:
        machine.write(0x0307EBF8, b''.join(word.to_bytes(2, 'little') for word in packet[1:]))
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


@pytest.mark.parametrize('packet', [(0x0437, 1, 0x3024, 1), (0x0336, 1, 0x3023)])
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


@pytest.mark.parametrize('address', [0x14ABC, 0xC6A4, 0x03CC7BDC, 0x03C1E0AE,
                                   0x030815A0, 0x030815A4])
def test_resource_setup_checks_its_live_original_consumers_and_native_descriptor(guarded, address):
    machine, guard = guarded
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    before = machine.cpu.snapshot()
    try:
        with pytest.raises(Trap, match='resource setup'):
            guard(DspMailboxGuard.RESOURCE_SETUP)
        assert machine.cpu.snapshot() == before
    finally:
        machine.write(address, original)
    assert guard(DspMailboxGuard.RESOURCE_SETUP) is True


def test_resource_setup_does_not_require_the_finished_memory_test_to_stay_active(guarded):
    machine, guard = guarded
    machine.write(SELF_TEST, b'\0')
    assert guard(DspMailboxGuard.RESOURCE_SETUP) is True


@pytest.mark.parametrize('address', [0x03C1A080, 0x31808, 0x03CD8C16,
                                   0x030806E2, 0x030806E3, 0x030806D8,
                                   0x0308159C, 0x0308159E])
def test_selector_rejects_changed_code_or_missing_original_pending_request(guarded, address):
    machine, guard = guarded
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    before = machine.cpu.snapshot()
    try:
        with pytest.raises(Trap, match='DSP selector'):
            guard(DspMailboxGuard.SELECTOR)
        assert machine.cpu.snapshot() == before
    finally:
        machine.write(address, original)
    assert guard(DspMailboxGuard.SELECTOR) is True


@pytest.mark.parametrize('address', [0x03C02A94, 0x03C02B6C, 0x03C02CE0,
                                   0x03C03086, 0x03C03408, 0x03C464D8,
                                   0x0307EBF8, 0x0307EBFA])
def test_audio_setup_checks_native_packet_producer_timer_and_configuration(guarded, address):
    machine, guard = guarded
    original = machine.read(address, 1)
    machine.write(address, bytes((original[0] ^ 1,)))
    before = machine.cpu.snapshot()
    try:
        with pytest.raises(Trap, match='DSP audio setup'):
            guard(DspMailboxGuard.AUDIO_SETUP)
        assert machine.cpu.snapshot() == before
    finally:
        machine.write(address, original)
    assert guard(DspMailboxGuard.AUDIO_SETUP) is True


def test_strict_machine_cannot_install_mailbox_adapter(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False))
    assert machine.factory_fallback is None
    before = machine.cpu.snapshot()
    with pytest.raises(Trap, match='requires the exact-image factory guard'):
        DspMailboxGuard(machine)
    assert machine.cpu.snapshot() == before
