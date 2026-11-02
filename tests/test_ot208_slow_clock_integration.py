"""A native runtime measurement cannot read an older bootstrap completion."""
import os
import struct
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Board, OT208Machine
from ot208.profile import OT208Profile
from ot208 import slow_clock as sm
from phoneemu.errors import Trap
from unicorn import UC_HOOK_CODE


SP = 0x40005000


def initial_seed(board):
    board.write(0x80000328, 2, 1)
    board.write(sm.DURATION, 2, 0)
    board.write(sm.CONTROL, 2, 1)
    assert board.seed_state == 'ready' and board.conversions == 1
    assert board.read(sm.STATUS, 2) == 2
    assert board.read(sm.RESULT_LOW, 2) == board.machine.profile.seed_low
    assert board.read(sm.RESULT_HIGH, 2) == board.machine.profile.seed_high


def test_plain_board_lifecycle_keeps_existing_duration0_seed_without_external_guard_input():
    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                                                   downloads=False),
                              cpu=SimpleNamespace(reg=lambda n: 0), trace=lambda *args, **kwargs: None)
    board = OT208Board(machine)
    assert board.slow_clock is None
    initial_seed(board)
    assert board.config[sm.DURATION] == 0 and board.config[sm.CONTROL] == 1


@pytest.fixture
def machine():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    events = []
    profile = OT208Profile(variant='alnl1-unlocked', mode='ui-first', ram_size=0xA000,
        entry=0x0819C6C4, reset_cpsr=0xF3, remap=False, nor_identification=False,
        assert_bootstrap=False, timers=False, interrupts=False, boot_power=False,
        boot_inputs=False, security_engine=False, seed_completion=True, capture_frames=False)
    model = OT208Machine(path, profile, trace=lambda category, event, **fields:
                         events.append((category, event, fields)))
    model.memory.unmap(0)
    model.map_region(0, 0x100000, 'independently seeded slow-clock caller data')
    model.map_region(0x40000000, 0xA000, 'independently seeded slow-clock caller frame')
    model.write(0xFAD0, b'\1')
    model.write(SP + 4, struct.pack('<I', 0x0819C739))
    model.write(SP + 0x44, struct.pack('<I', 0x080EF05B))
    model.cpu.set_reg(13, SP)
    model.cpu.set_reg(4, 1)
    assert isinstance(model.board.slow_clock, sm.SlowClockFrequencyRequest)
    assert not model.board.slow_clock.outputs_invalidated
    initial_seed(model.board)
    assert model.board.slow_clock.phase == 'inactive'
    return model, events


def execute_native_request(machine):
    model, events = machine
    def stop(uc, pc, width, user):
        model.pending = ('stop', 'native_frequency_request_complete')
        uc.emu_stop()
    model.uc.hook_add(UC_HOOK_CODE, stop, begin=0x0819C738, end=0x0819C738)
    assert model.run(1, quantum=60) == 'native_frequency_request_complete'
    assert model.device_transaction is None
    assert model._active_opaque_control is None and getattr(model, '_opaque_debug_write_hook', None) is None
    return model, events


def test_actual_native_request_invalidates_old_outputs_before_any_legacy_fallback(machine):
    model, events = execute_native_request(machine)
    state = model.board.slow_clock.snapshot()
    assert state['phase'] == 'requested' and state['start_requests'] == 1
    assert state['old_bootstrap_seed_outputs_invalidated']
    assert model.board.seed_state == 'ready' and model.board.conversions == 1
    assert model.board.config[sm.DURATION] == 0  # Historical seed state remains diagnostic history.
    assert model.board.read(sm.DURATION, 2) == 0x1FFF  # The new owner is authoritative.
    for address in sm.OUTPUTS:
        for width in (1, 2, 4):
            with pytest.raises(Trap):
                model.board.read(address, width)
    for address in (sm.STATUS, sm.RESULT_HIGH, sm.RESULT_LOW):
        assert not [fields for category, event, fields in events
                    if category == 'mmio' and event == 'access' and fields['address'] == address
                    and fields['direction'] == 'read' and fields['pc'] == 0x0819C738
                    and fields.get('value') is not None]
    assert len([event for _, event, _ in events if event == 'synthetic_seed_completion']) == 1
    assert not [event for _, event, _ in events if event == 'nonessential_opaque_dsp_control']
    assert model.diagnostic('checked')['slow_clock']['phase'] == 'requested'


def test_real_guest_status_load_traps_instead_of_receiving_previous_ready_word(machine):
    model, _ = execute_native_request(machine)
    # Independently authored Thumb LDRH r0,[r1] and self branch; no reference
    # bytes are embedded. The preceding request executed unchanged native code.
    model.write(0x1000, struct.pack('<2H', 0x8808, 0xE7FE))
    model.cpu.set_reg(1, sm.STATUS)
    model.cpu.branch(0x1001)
    with pytest.raises(Trap, match='fresh status/result is UNKNOWN'):
        model.run(1, quantum=2)
    assert model.board.accesses[-1]['address'] == sm.STATUS
    assert model.board.accesses[-1]['value'] is None
    assert model.board.slow_clock.phase == 'requested' and model.board.conversions == 1


def test_functional_and_diagnostic_reads_cannot_bypass_new_device_owner(machine):
    model, _ = execute_native_request(machine)
    for reader in (model.read, model.diagnostic_memory_read):
        for address in sm.OWNED:
            with pytest.raises(Trap, match='MMIO or unmapped'):
                reader(address, 2)
    assert model.board.slow_clock.phase == 'requested'
