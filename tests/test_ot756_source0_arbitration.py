"""Known simultaneous causes, with real original timer bodies and acknowledgments.

Task/IRQ/record prerequisites come from retained controlled fixtures. Original
deferred-buffer installation and notification enqueues execute; IRQ19 is masked,
so these tests do not claim delivery of the queued kernel notifications.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401
from test_ot756_deadline18_active import (
    due, advance_all, NODE, CONTROL, STATUS,
)
from test_ot756_source0_timer import at, original_entry, FIRST, POLL, S
from test_ot756_flash_execute import until


SOURCE19 = 1 << 19
CONTROLLER, ACTIVE_QUEUE, BUFFER = 0x03169D40, 0x03166AD0, 0x031667C8


def fields(component):
    return deepcopy({k: v for k, v in vars(component).items()
                     if k not in ('machine', 'firmware')})


def protected(m):
    return (architectural_state(m), *(fields(c) for c in (
        m.board.source0_timer, m.board.queued_timer, m.board.deadline_timer,
        m.board.dsp_mailbox)), m.board.interrupts.snapshot(),
        m.read(CONTROLLER, 0x40), m.read(NODE, 12),
        m.read(0x3C2A0, 0x58), m.flash.snapshot(), m.device_transaction)


def pair(m, *, loaded=1, select=True):
    # One raw tick per opportunity is an explicit host-fixture time policy,
    # keeping each short original body within the current frame.
    m.profile = replace(m.profile, counter_ticks_per_opportunity=1)
    due(m, queued=loaded, select=False)
    q, d, irq = m.board.queued_timer, m.board.deadline_timer, m.board.source0_timer
    assert q.due is not None and d.due is not None and irq.phase == 'idle'
    assert q.due['due_frame'] == 406 + loaded and d.due['due_frame'] == 407
    if select:
        irq.observe_epoch()
        assert irq.kind == ('deadline18' if loaded == 1 else 'queued25')
    return m


def initialize_deferred(m):
    # An original constructor, not a host callback slot/count write.
    # The separate controlled fragment holds the pending source0 cause, just
    # as the declared in-service dispatcher does for the following bodies.
    m.board.interrupts.mask |= 1 | SOURCE19
    # The deadline path invokes original callback slot2 at16D28. Install its
    # genuine default with the original setter, rather than planting a return.
    at(m, 0x03B46746, 0x38E00, 0x50001, ((0, 2),))
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    until(m, 0x50000, budget=20, quantum=1000)
    assert m.u32(0x031667B0 + 0x14) == 0x03B46805
    at(m, 0x03B76B54, 0x38E00, 0x50001)
    # Native BB9314 uses its RAM mask mirror, outside this fixture's declared
    # controller installation. Inhibit CPU IRQ entry through this constructor.
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3)
    until(m, 0x50000, budget=20, quantum=1000)
    assert m.u32(ACTIVE_QUEUE) == BUFFER and m.read(BUFFER, 1) == b'\0'
    m.board.interrupts.mask |= 1 | SOURCE19


def native_service(m, kind, *, already_in_body=False):
    irq = m.board.source0_timer
    assert irq.kind == kind
    if not already_in_body:
        original_entry(m)
    until(m, POLL, budget=30, quantum=1000)
    assert irq.inputs['header'] == 3 and irq.inputs['last30']
    assert m.read(0x03166ADC, 1) == b'\0'  # Original16DEE, never host staged.
    if irq.phase == 'ack-pending':
        advance_all(m, 1)
    assert irq.phase == 'ack-ready'
    # Execute the original final LDRH, then its LSL/BPL/POP return. No fake
    # callback result, ACK, generation, timer program or deferred record.
    m.pending = None
    m.cpu.run(1)
    assert m.cpu.reg(15) == POLL + 2 and m.cpu.reg(0) == 0x8000
    assert irq.phase == 'idle'
    m.cpu.run(3)
    assert m.cpu.reg(15) == 0x214 and m.cpu.reg(13) == S + 16


def finish_pair(m, *, first_done=False, already_in_body=False):
    q, d, irq = m.board.queued_timer, m.board.deadline_timer, m.board.source0_timer
    if not first_done:
        other = deepcopy(q.due)
        native_service(m, 'deadline18', already_in_body=already_in_body)
        assert d.due is None and q.due == other and q.acknowledged_generation == 0
        assert irq.counter_serviced == 1 and irq.serviced == 0
        assert m.board.interrupts.causes & 1
        assert m.read(CONTROLLER, 2) == b'\0\1'
        assert m.u32(CONTROLLER + 0x14) == 1
    advance_all(m, 1)
    assert irq.kind == 'queued25' and m.board.interrupts.causes & 1
    native_service(m, 'queued25')
    assert q.due is None and d.due is None
    assert irq.serviced == irq.counter_serviced == 1
    assert not m.board.interrupts.causes & 1
    assert [r['kind'] for r in irq.history] == ['deadline18', 'queued25']
    assert [r['status_first'] for r in irq.history] == [4, 8]
    assert m.read(CONTROLLER, 2) == b'\1\1' and m.u32(CONTROLLER + 0x14) == 0
    assert m.read(BUFFER, 1) == b'\2'
    for offset in (0, 12):
        assert m.read(BUFFER + 4 + offset, 1) == b'\2'
        assert m.u32(BUFFER + 8 + offset) == CONTROLLER + 0x30
        assert m.u32(BUFFER + 12 + offset) == 1
    assert m.board.interrupts.causes & SOURCE19
    irq.validate_state(); q.validate_state(); d.validate_state()


def test_simultaneous_timers_run_both_original_bodies_and_independent_final_polls(controlled_library):
    m = pair(controlled_library)
    initialize_deferred(m)
    finish_pair(m)


def test_earlier_due_tick_wins_before_native_body_tie_priority(controlled_library):
    m = pair(controlled_library, loaded=0)
    initialize_deferred(m)
    other = deepcopy(m.board.deadline_timer.due)
    native_service(m, 'queued25')
    assert m.board.deadline_timer.due == other and m.board.interrupts.causes & 1
    assert m.read(NODE, 1) == b'\1'
    advance_all(m, 1)
    assert m.board.source0_timer.kind == 'deadline18'
    native_service(m, 'deadline18')
    assert [r['kind'] for r in m.board.source0_timer.history] == ['queued25', 'deadline18']
    assert not m.board.interrupts.causes & 1


@pytest.mark.parametrize('boundary', ('selected', 'collected', 'next-selected'))
def test_returned_archive_preserves_unselected_due_and_native_continuation(controlled_library, tmp_path, boundary):
    m = pair(controlled_library)
    initialize_deferred(m)
    if boundary == 'collected':
        original_entry(m); until(m, 0x16D0A, budget=30, quantum=1000)
        assert m.read(NODE, 3) == b'\0\xff\1'
    elif boundary == 'next-selected':
        native_service(m, 'deadline18')
        # Checkpoints are taken after an ordinary observed epoch, not between
        # the CPU-only final LDRH and Source0's next event observation.
        advance_all(m, 1)
        assert m.board.source0_timer.kind == 'queued25'
    before = protected(m)
    path = tmp_path / 'simultaneous-source0.ppst'
    save_state(m, path); replacement = load_state(m, path)
    assert replacement is not m and protected(replacement) == before
    finish_pair(replacement, first_done=boundary == 'next-selected',
                already_in_body=boundary == 'collected')
    assert protected(m) == before


def test_same_epoch_observation_keeps_selected_event_and_every_unselected_owner(controlled_library):
    m = pair(controlled_library)
    before = protected(m)
    m.board.source0_timer.observe_epoch()
    assert protected(m) == before


@pytest.mark.parametrize('bad_peer', ('queued25', 'deadline18'))
def test_malformed_contender_rejects_before_any_selection_or_irq_effect(controlled_library, bad_peer):
    m = pair(controlled_library, select=False)
    peer = m.board.queued_timer if bad_peer == 'queued25' else m.board.deadline_timer
    peer.due['due_ticks'] += 1
    before = protected(m)
    with pytest.raises(Trap): m.board.source0_timer.observe_epoch()
    assert protected(m) == before


def test_invalid_later_mailbox_contender_is_checked_before_older_timer_selection(controlled_library):
    m = pair(controlled_library, select=False)
    m.profile = replace(m.profile, virtual_dsp_mailbox=True)
    m.board.write(0x06004008, 2, 0)  # Real generic demand; no staged TX packet.
    advance_all(m, 1, select=False)
    m.board.dsp_mailbox.observe_epoch()
    assert m.board.dsp_mailbox.ready_event is not None
    m.board.dsp_mailbox.ready_event['due_ticks'] += 1
    before = protected(m)
    with pytest.raises(Trap): m.board.source0_timer.observe_epoch()
    assert protected(m) == before


def test_foreign_status_width_cannot_acknowledge_either_simultaneous_timer(controlled_library):
    m = pair(controlled_library)
    original_entry(m); until(m, FIRST, budget=20, quantum=1000)
    before = protected(m)
    with pytest.raises(Trap): m.board.source0_timer.read(STATUS, 4)
    assert protected(m) == before
