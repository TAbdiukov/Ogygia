"""Disabled-by-default OTP candidate uses one native FlashBus byte transport.

Explicit selections here are isolated review fixtures, not approval or an
enabled phone run. Native AA/55/88/read/exit instructions come from the external
copied driver; no physical factory byte is inferred.
"""
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_otp_marker import READ_PC
from ot208.variant import unlocked_virtual_identity
from phoneemu.errors import Trap
from test_ot208_virtual_otp_marker import SP, CONFIG, build_context


@pytest.fixture
def marker_machine():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    def create(*, selected=True):
        events = []
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
            secro_policy='provided-clear', nvram_policy='virtual',
            otp_marker_policy='virtual-unprovisioned' if selected else 'strict',
            entry=0x2A68, reset_cpsr=0x33, remap=False, nor_identification=True,
            assert_bootstrap=False, timers=False, interrupts=False, boot_power=False,
            boot_inputs=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent native OTP copied reader and caller frame')
        context = build_context(machine.firmware.data, unlocked_virtual_identity(machine.firmware.data))
        machine.write(0, bytes(context['low']))
        for index, value in context['regs'].items():
            machine.cpu.set_reg(index, value)
        machine.flash_bus.enabled = True
        assert machine.flash.state == 'ARRAY' and machine.flash.secsi_entries == 0
        assert (machine.virtual_otp_marker is not None) is selected
        return machine, events
    return create


def run_to(machine, start, end):
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_otp_transport_complete')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=end, end=end)
    machine.cpu.branch(start | 1)
    try:
        assert machine.run(1, quantum=80) == 'native_otp_transport_complete'
    finally:
        machine.uc.hook_del(hook)


def assert_image_unchanged(machine):
    assert machine.read(machine.profile.image_base, len(machine.firmware.data)) == machine.firmware.data
    assert bytes(machine.flash_bus.baseline) == machine.firmware.data
    assert machine.flash_bus.pending == []
    assert machine.flash.secsi_regions == ((0x100, 0x10A, unlocked_virtual_identity(machine.firmware.data)),)


def test_explicit_fixture_executes_native_enter_one_byte_copy_and_exit_without_region_mutation(marker_machine):
    machine, events = marker_machine()
    run_to(machine, 0x2A6A, 0x2AA4)
    assert machine.read(SP + 0x90, 1) == b'\xFF'  # Actual native STRB, not a model RAM write.
    state = machine.virtual_otp_marker.snapshot()
    assert state['issued_test_inputs'] == 1 and not state['region_mutation']
    assert state['physical_otp'] == state['physical_flag_meaning'] == 'UNKNOWN'
    assert not state['recovered_factory_data'] and not state['sequence_pending']
    assert machine.flash.state == 'ARRAY' and machine.flash.secsi_entries == 1
    commands = machine.flash.snapshot()['recent_commands']
    assert [(row['offset'], row['width'], row['value']) for row in commands] == [
        (0xAAA, 2, 0xAA), (0x554, 2, 0x55), (0xAAA, 2, 0x88),
        (0xAAA, 2, 0xAA), (0x554, 2, 0x55), (0xAAA, 2, 0x90), (0, 2, 0)]
    reads = [data for category, event, data in events if category == 'flash' and event == 'secsi_read']
    assert [(data['address'], data['width'], data['value'], data['pc']) for data in reads] == [
        (0x0800010A, 1, 0xFF, READ_PC)]
    assert_image_unchanged(machine)
    assert machine.device_transaction is None and machine._active_opaque_control is None
    assert machine.diagnostic('review')['virtual_otp_marker']['issued_test_inputs'] == 1


def test_default_strict_constructor_cannot_supply_the_new_byte(marker_machine):
    machine, _ = marker_machine(selected=False)
    with pytest.raises(Trap, match='Unknown essential OT208 SecSi byte'):
        run_to(machine, 0x2A6A, 0x2AA4)
    assert machine.virtual_otp_marker is None
    assert machine.read(SP + 0x90, 1) == b'\0'
    assert_image_unchanged(machine)


@pytest.mark.parametrize('failure', ['other_byte', 'wrong_pc', 'halfword', 'word'])
def test_transport_does_not_expand_byte_state_width_or_caller_contract(marker_machine, failure):
    machine, _ = marker_machine()
    start, end = 0x2A6A, 0x2AA4
    if failure == 'other_byte':
        machine.write(SP + 0x10, struct.pack('<I', 0x0800010B))
    elif failure in ('halfword', 'word'):
        machine.write(READ_PC, struct.pack('<H', 0x5A52 if failure == 'halfword' else 0x5852))
    elif failure == 'wrong_pc':
        run_to(machine, 0x2A6A, 0x2A86)
        # Reuse the actual copied LDRB at another PC: it must remain unsupported.
        machine.write(0x3000, machine.read(READ_PC, 2))
        machine.cpu.set_reg(2, 0x0800010A)
        start, end = 0x3000, 0x3002
    with pytest.raises(Trap):
        run_to(machine, start, end)
    assert machine.virtual_otp_marker.snapshot()['issued_test_inputs'] == 0
    assert machine.read(SP + 0x90, 1) == b'\0'
    assert_image_unchanged(machine)


def test_ordinary_array_load_returns_only_the_external_image_byte_without_marker_input(marker_machine):
    machine, _ = marker_machine()
    run_to(machine, READ_PC, READ_PC + 2)
    assert machine.flash.state == 'ARRAY'
    assert machine.cpu.reg(2) == machine.firmware.data[0x10A]
    assert machine.virtual_otp_marker.snapshot()['issued_test_inputs'] == 0
    assert machine.read(SP + 0x90, 1) == b'\0'
    assert_image_unchanged(machine)


def test_candidate_uses_functional_memory_validation_instead_of_diagnostic_bypass(marker_machine, monkeypatch):
    original = OT208Machine.read
    def guarded_read(machine, address, size):
        if address == CONFIG and size == 8:
            raise Trap('fixture: native configuration contains unresolved functional input')
        return original(machine, address, size)
    monkeypatch.setattr(OT208Machine, 'read', guarded_read)
    machine, _ = marker_machine()
    with pytest.raises(Trap, match='unresolved functional input'):
        run_to(machine, 0x2A6A, 0x2AA4)
    assert machine.virtual_otp_marker.snapshot()['issued_test_inputs'] == 0
    assert machine.read(SP + 0x90, 1) == b'\0'
    assert_image_unchanged(machine)
