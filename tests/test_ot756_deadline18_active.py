"""Controlled deadline18/IRQ0 tests; no boot, callback or wake claim.

Installation, record creation and the initialized604C value are synthetic.
Original17658 and the original source0 wrapper/17540 collector execute. The
final ACK cases explicitly stage only the remaining protocol prerequisites;
they never substitute a return from the uninitialized native notification.
"""
from copy import deepcopy
import json

import pytest

from ot756 import deadline_timer as deadline_module
from ot756 import state as state_module
from ot756.time_grid import ticks_for_frame
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_frame_clock import seed, arm, advance, first_status, retire
from test_ot756_deadline_timer import enter_original as enter_updater
from test_ot756_queued_timer_active import slot, at_active, FRAME as QUEUED_FRAME
from test_ot756_source0_timer import at, setup_data, original_entry, FIRST, POLL, STATUS
from test_ot756_flash_execute import until


CONTROL, FLAGS, NODE = 0x03167E9C, 0x03167EAC, 0x03167CC0
CONFIG, LOW, HIGH = 0x0600604C, 0x06006014, 0x06006018
SOURCE1_SP, SOURCE0_SP, STACK = 0x3C2C8, 0x3C2B0, 0x38000
SHADOW, BUSY, SAVED30 = 0x03166B1C, 0x03166ADC, 0x03166AEA


def d(machine): return machine.board.deadline_timer
def irq0(machine): return machine.board.source0_timer
def architecture(machine): return export_context(machine.cpu.save(), machine.cpu)


def protected(machine):
    fields = lambda obj: deepcopy({k: v for k, v in vars(obj).items()
                                  if k not in ('machine', 'firmware')})
    return (architecture(machine), fields(d(machine)), fields(irq0(machine)),
            fields(machine.board.queued_timer), machine.board.interrupts.snapshot(),
            machine.read(NODE, 12), machine.read(CONTROL, 0x12),
            deepcopy(machine.board.configuration), machine.device_transaction)


def advance_all(machine, ticks, *, select=True):
    advance(machine, ticks)
    machine.board.queued_timer.observe_epoch()
    before = machine.board.interrupts.snapshot()
    d(machine).observe_epoch()
    assert machine.board.interrupts.snapshot() == before  # Producer never owns IRQ0.
    if select: irq0(machine).observe_epoch()


def enter_program(machine):
    """Honest frame-grid405; nativecache404 is an explicit controller input."""
    seed(machine); arm(machine)
    clock=machine.board.frame_clock
    advance_all(machine,ticks_for_frame(clock,405,clock.arm['ticks'])-machine.board.timers.elapsed_ticks)
    assert machine.board.frame_clock.frames == 405
    first_status(machine)
    machine.write(0x03166B1E, b'\1\0')
    machine.board.interrupts.mask |= 3  # Native in-service dispatcher prerequisite.
    enter_updater(machine)
    machine.write(CONTROL+4, b'\x08\x01')
    machine.write(CONTROL+8, b'\x02\0'); machine.w32(CONTROL+12, 404)
    machine.write(NODE, b'\x01\xFF\0\xA5')  # Byte3 is opaque.
    machine.w32(NODE+4, 407); machine.w32(NODE+8, 3)
    machine.board.configuration[CONFIG] = 0x270  # Prior native configuration input.
    return machine


def program(machine):
    enter_program(machine); until(machine, 0x16EE2, budget=100, quantum=8)
    assert d(machine).active['commit_frame'] == 405
    return machine


def queued_program_on_same_handler(machine, loaded):
    """Separate accepted counter protocol, without reseeding or forging time."""
    for index, value in enumerate(QUEUED_FRAME): machine.w32(0x3C2D0+index*4, value)
    machine.w32(0x3C2E0, 0x06002800); machine.w32(0x3C2E4, 0x16E57)
    slot(machine, loaded); at_active(machine, loaded)
    machine.board.write(0x0600601C, 2, loaded)
    at_active(machine, loaded, 0x1BD16); machine.board.write(0x06006020, 2, loaded >> 16)
    at_active(machine, loaded, 0x1BD18)  # Explicit synthetic retired STRH boundary.


def finish_source1(machine):
    retire(machine)
    machine.cpu.set_reg(0, 0x8000); machine.cpu.branch(0x16E5D)
    machine.board.queued_timer.observe_epoch(); d(machine).observe_epoch(); irq0(machine).observe_epoch()


def due(machine, *, queued=None, select=True):
    program(machine)
    if queued is not None: queued_program_on_same_handler(machine, queued)
    finish_source1(machine)
    target = d(machine).active['due_ticks']
    advance_all(machine, target-machine.board.timers.elapsed_ticks, select=select)
    # Complete the coincident source1 period before the separate source0 fixture.
    first_status(machine); retire(machine)
    machine.cpu.set_reg(0, 0x8000); machine.cpu.branch(0x16E5D)
    machine.board.queued_timer.observe_epoch(); d(machine).observe_epoch()
    if select: irq0(machine).observe_epoch()
    setup_data(machine)
    # 175CA computes a dead FF-record address before testing count0; initialized
    # ordinary backing is explicit, without treating it as a live record.
    machine.w32(0x03168854+8, 0)
    return machine


def collect_original(machine, boundary=0x16D0A):
    original_entry(machine)
    # One ordinary opportunity executes this short fragment; the explicit
    # later frame advance, rather than an artificially tiny CPU quantum,
    # controls the second counter's expiry in the coexistence test.
    until(machine, boundary, budget=20, quantum=1000)
    assert machine.read(NODE, 3) == b'\0\xFF\1'
    assert machine.read(NODE+4, 8) == bytes(8)
    assert machine.read(CONTROL+4, 2) == b'\xFF\0'
    assert d(machine).active is None and d(machine).due is not None
    assert d(machine).counter_event == irq0(machine).counter_program


def protocol_final_poll(machine):
    """Synthetic remaining-body completion; no native notify return is claimed."""
    assert irq0(machine).inputs['header'] == 3
    machine.write(BUSY, b'\0')
    h30 = irq0(machine).handler['frame_number']//1326
    machine.write(SAVED30, h30.to_bytes(2, 'little'))
    at(machine, 0x16DE2, SOURCE1_SP, 0x16DC9, ((0, 0x06006020),))
    assert machine.board.read(0x06006030, 2) == h30
    at(machine, POLL, 0x3C2E8, 0x16DC9, ((4, 0x06004000), (5, SHADOW)))


def test_original_frame405_programmer_preserves_absolute407_and_configuration(controlled_library):
    machine = program(controlled_library); p = d(machine).active
    assert (p['index'], p['kind'], p['native_frame'], p['loaded'], p['decrement']) == (8, 0, 404, 2, 1)
    assert (p['absolute_fn'], p['due_frame'], p['origin']) == (407, 407, 'source1')
    assert p['due_ticks'] == machine.board.frame_clock.arm['ticks']+407*1024
    assert machine.u32(NODE+8) == 2 and machine.read(FLAGS, 2) == b'\0\0'
    assert machine.read(NODE+3, 1) == b'\xA5' and machine.board.configuration[CONFIG] == 0x270
    assert machine.cpu.reg(13) == 0x3C2E0 and machine.board.interrupts.depth == 0
    assert d(machine).due is None and not machine.board.interrupts.causes & 1


@pytest.mark.parametrize('boundary', (0x176C0, 0x176C2))
def test_actual_program_store_boundaries_archive_and_resume(controlled_library, tmp_path, boundary):
    machine = enter_program(controlled_library); until(machine, boundary, budget=100, quantum=8)
    assert machine.cpu.reg(0) == 2 and machine.cpu.reg(1) == 0
    assert (d(machine).pending is not None) == (boundary == 0x176C0)
    before = architecture(machine), deepcopy(d(machine).summary())
    path = tmp_path/'deadline-active.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert (architecture(restored), d(restored).summary()) == before
    until(restored, 0x16EE2, budget=100, quantum=8)
    assert d(restored).active['loaded'] == 2 and restored.board.interrupts.depth == 0
    assert (architecture(machine), d(machine).summary()) == before


@pytest.mark.parametrize('changed', ('configuration', 'record-kind'))
def test_original_rmw_guard_rejects_before_device_mutation(controlled_library, changed):
    machine = enter_program(controlled_library); until(machine, 0x17698, budget=100, quantum=8)
    if changed == 'configuration': machine.board.configuration[CONFIG] = 0
    else: machine.write(NODE+2, b'\2')
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(CONFIG, 2)
    assert protected(machine) == before


def test_expiry_is_scalar_until_source0_selects_it_and_mask_does_not_lose_cause(controlled_library):
    machine = due(controlled_library, select=False)
    assert d(machine).due['due_frame'] == 407 and irq0(machine).phase == 'idle'
    assert not machine.board.interrupts.causes & 1
    machine.board.interrupts.mask |= 1
    irq0(machine).observe_epoch()
    assert irq0(machine).kind == 'deadline18' and irq0(machine).phase == 'due'
    assert machine.board.interrupts.causes & 1
    machine.board.interrupts.mask &= ~1
    assert machine.board.interrupts.causes & 1


def test_original_collector_disable_retains_event_until_positive_epoch_ack(controlled_library, monkeypatch):
    machine = due(controlled_library); old = deepcopy(d(machine).counter_event)
    collect_original(machine)
    assert d(machine).writes == 2 and d(machine).completed['gate'] == 0
    assert (d(machine).completed['low'], d(machine).completed['high']) == (0, 0x8000)
    assert d(machine).counter_event == old and irq0(machine).counter_program == old
    protocol_final_poll(machine)
    assert machine.board.read(STATUS, 2) in (4, 0x8000)
    # If native opportunities already completed delayed ACK, the first read
    # above retired it. Otherwise the later epoch is the only completion cause.
    if irq0(machine).phase != 'idle':
        advance_all(machine, 1); assert machine.board.read(STATUS, 2) == 0x8000
    assert d(machine).due is d(machine).counter_event is None
    assert irq0(machine).counter_serviced == 1 and irq0(machine).serviced == 0
    assert irq0(machine).history[-1]['status_first'] == 4
    # Retired scalar validation must not reopen the old record or collector.
    at(machine, 0x50000, 0x38E80, 0x50001)
    original = machine.read
    def bounded(address, size):
        assert not (address < NODE+12 and NODE < address+size)
        assert not (address < 0x3C2C8 and 0x3C2B0 < address+size)
        return original(address, size)
    monkeypatch.setattr(machine, 'read', bounded)
    d(machine).validate_state(); irq0(machine).validate_state(); json.dumps(irq0(machine).summary())


def test_simultaneous_due_selects_deadline_and_preserves_both_real_events(controlled_library):
    machine = due(controlled_library, queued=1, select=False)
    assert d(machine).due is not None and machine.board.queued_timer.due is not None
    before = deepcopy(d(machine).due), deepcopy(machine.board.queued_timer.due)
    # General availability serializes coincident known causes. The native
    # deadline branch precedes queued25; neither producer is acknowledged here.
    irq0(machine).observe_epoch()
    assert irq0(machine).kind == 'deadline18' and irq0(machine).phase == 'due'
    assert (d(machine).due, machine.board.queued_timer.due) == before
    assert d(machine).acknowledged_generation == machine.board.queued_timer.acknowledged_generation == 0
    assert machine.board.interrupts.causes & 1


def test_queued_expiry_during_deadline_service_survives_deadline_ack(controlled_library):
    machine = due(controlled_library, queued=9); collect_original(machine)
    assert machine.board.queued_timer.due is None
    protocol_final_poll(machine)
    target = machine.board.queued_timer.active['due_ticks']
    advance_all(machine, target-machine.board.timers.elapsed_ticks)
    other = deepcopy(machine.board.queued_timer.due)
    assert other is not None and machine.board.interrupts.causes & 1
    assert machine.board.read(STATUS, 2) == 0x8000
    assert machine.board.queued_timer.due == other and machine.board.interrupts.causes & 1
    assert d(machine).due is None and machine.board.queued_timer.acknowledged_generation == 0


def test_old_disabled_policy_is_rejected_before_construct(controlled_library, tmp_path, monkeypatch):
    machine = program(controlled_library); path = tmp_path/'old-deadline-policy.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(deadline_module, 'POLICY', 'ot756-source1-native-disabled-deadline18-pair-v1')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('old policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before
