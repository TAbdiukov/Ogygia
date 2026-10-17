"""Queued25 disabled-pair fixtures; no initial/active timer semantics.

The source1 service and task records are explicitly synthetic prerequisites.
Original1BCDC constructs its PUSH frame, clears flags, publishes the disabled
cache, performs the ordered stores or known readback, then POPs normally.
"""
from copy import deepcopy
import json

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import queued_timer as queued_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_deadline_timer import seed_source
from test_ot756_frame_clock import retire
from test_ot756_flash_execute import until


LOW, HIGH, WRITE_LOW, WRITE_HIGH = 0x0600601C, 0x06006020, 0x1BD1E, 0x1BD20
READ_LOW, READ_HIGH, RETURN = 0x1BD24, 0x1BD26, 0x16EE6
S, LR, CONTROL, SHADOW = 0x3C2D0, 0x16EE7, 0x03169D40, 0x03166B1E
TCB, STACK = 0x1B7C, 0x38000
FRAME = (0x06004000, SHADOW, 0xA1B2C3D4, LR)


def component(machine):
    return machine.board.queued_timer


def architecture(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def at(machine, pc=WRITE_LOW, *, read=False):
    """Synthetic protocol boundary; original archive fixtures do not use this."""
    values = (0, CONTROL, HIGH, 0x06006000, 0x06004000, SHADOW) if read else (
              0x1FFFFFF, CONTROL, HIGH, 0x06006000, 0, 0x8000)
    for register, value in enumerate(values): machine.cpu.set_reg(register, value)
    for register, value in ((8, 0x3C2FC), (10, STACK), (13, S), (14, LR)):
        machine.cpu.set_reg(register, value)
    machine.board.interrupts.depth = 0
    machine.cpu.branch(pc | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)


def seed_queued(machine):
    seed_source(machine)
    for index, value in enumerate(FRAME): machine.w32(S+4*index, value)
    machine.w32(S+0x10, 0x06002800); machine.w32(S+0x14, 0x16E57)
    machine.write(CONTROL, bytes(0x18)); machine.w32(CONTROL+0x14, 0x1FFFFFF)
    at(machine)
    return machine


@pytest.fixture
def queued(controlled_library):
    return seed_queued(controlled_library)


def protected(machine):
    fields = lambda obj: deepcopy({k: v for k, v in vars(obj).items()
                                 if k not in ('machine', 'firmware')})
    return (architecture(machine), fields(component(machine)), fields(machine.board.frame_clock),
            machine.board.interrupts.snapshot(), machine.read(S, 0x18),
            machine.read(CONTROL, 0x18), machine.flash.snapshot(),
            machine.board.timers.elapsed_ticks, machine.board.timers.epochs,
            machine.device_transaction)


def staged_write(machine):
    """Direct callbacks with labelled synthetic instruction-retirement staging."""
    at(machine); machine.board.write(LOW, 2, 0)
    at(machine, WRITE_HIGH); machine.board.write(HIGH, 2, 0x8000)
    at(machine, WRITE_HIGH+2)


def enter_original(machine, *, dirty=True):
    machine.write(S, b'\xA5'*0x10)
    machine.w32(S+0x10, 0x06002800); machine.w32(S+0x14, 0x16E57)
    machine.write(CONTROL+2, bytes((int(dirty), 0xA5)))
    machine.w32(CONTROL+4, 0)
    machine.w32(CONTROL+0x14, 0xC0DEC0DE)
    for register, value in ((4, 0x06004000), (5, SHADOW), (6, FRAME[2]),
            (7, 0x06002800), (8, 0x3C2FC), (10, STACK), (13, S+0x10), (14, LR)):
        machine.cpu.set_reg(register, value)
    machine.board.interrupts.depth = 0
    machine.cpu.branch(0x1BCDD)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)


def test_initial_read_value_is_unknown_even_with_a_native_shaped_getter(queued):
    machine = queued; at(machine, READ_LOW, read=True); before = protected(machine)
    with pytest.raises(Trap): machine.board.read(LOW, 2)
    assert protected(machine) == before
    assert component(machine).summary()['backing'] is None


def test_ordered_known_pair_readback_has_no_cpu_ram_time_or_nor_side_effect(queued):
    machine = queued; staged_write(machine); c = component(machine)
    at(machine, READ_LOW, read=True)
    before = architecture(machine), machine.read(CONTROL, 0x18), machine.flash.snapshot()
    assert machine.board.read(LOW, 2) == 0
    assert (architecture(machine), machine.read(CONTROL, 0x18), machine.flash.snapshot()) == before
    at(machine, READ_HIGH, read=True)
    before = architecture(machine), machine.read(CONTROL, 0x18), machine.flash.snapshot()
    assert machine.board.read(HIGH, 2) == 0x8000
    assert (architecture(machine), machine.read(CONTROL, 0x18), machine.flash.snapshot()) == before
    assert c.writes == c.reads == 1 and c.pending is None
    assert [r['operation'] for r in c.history] == ['write', 'read']
    assert c.completed == c.history[0]
    # Host callbacks return data; they do not write either destination register.
    assert machine.cpu.reg(2) == HIGH
    json.dumps(c.summary())


@pytest.mark.parametrize('changed', ('head', 'dirty', 'cancel', 'cache', 'caller', 'gate',
                                    'frame', 'copied-code', 'source-owner'))
def test_only_exact_native_clean_empty_disabled_store_context_is_owned(queued, changed):
    machine = queued
    if changed == 'head': machine.w32(CONTROL+4, 0x31658E8)
    elif changed == 'dirty': machine.write(CONTROL+2, b'\1')
    elif changed == 'cancel': machine.write(CONTROL+3, b'\1')
    elif changed == 'cache': machine.w32(CONTROL+0x14, 0)
    elif changed == 'caller': machine.cpu.set_reg(14, 0x16EE3)
    elif changed == 'gate': machine.board.interrupts.depth = 1
    elif changed == 'frame': machine.w32(S+0xC, 0x16EE9)
    elif changed == 'copied-code': machine.memory.write_code(0x1BCDC, b'\0\0')
    else: machine.board.interrupts.owners[1] = 'foreign'
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(LOW, 2, 0)
    assert protected(machine) == before


@pytest.mark.parametrize('address,width,value', ((LOW, 4, 0), (LOW, 2, 1), (HIGH, 2, 0x8000)))
def test_active_width_value_or_unpaired_high_store_is_strict(queued, address, width, value):
    if address == HIGH: at(queued, WRITE_HIGH)
    before = protected(queued)
    with pytest.raises(Trap): component(queued).write(address, width, value)
    assert protected(queued) == before


@pytest.mark.parametrize('lease_kind', ('other-device', 'wide', 'matching-read'))
def test_foreign_write_and_all_read_bus_leases_remain_untouched(queued, lease_kind):
    machine = queued
    if lease_kind == 'matching-read':
        staged_write(machine); at(machine, READ_LOW, read=True)
        lease = (machine.board, LOW, LOW+2)
    else:
        lease = (machine.board.timers, LOW, LOW+2) if lease_kind == 'other-device' else (machine.board, LOW, LOW+4)
    machine.device_transaction = lease; before = protected(machine)
    with pytest.raises(Trap):
        if lease_kind == 'matching-read': component(machine).read(LOW, 2)
        else: component(machine).write(LOW, 2, 0)
    assert machine.device_transaction is lease and protected(machine) == before


@pytest.mark.parametrize('changed', ('frame', 'head'))
def test_second_half_revalidates_its_pending_owner(queued, changed):
    machine = queued; machine.board.write(LOW, 2, 0); at(machine, WRITE_HIGH)
    if changed == 'frame': machine.w32(S+8, 0x55667788)
    else: machine.w32(CONTROL+4, 0x31658E8)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(HIGH, 2, 0x8000)
    assert protected(machine) == before


def test_original_empty_programmer_and_clean_getter_publish_their_own_cache(queued):
    machine = queued; enter_original(machine); seen = []
    def observe(uc, pc, width, data):
        if pc in (WRITE_LOW, WRITE_HIGH, READ_LOW, READ_HIGH):
            seen.append((pc, width))
            assert machine.read(S, 0x10) == b''.join(v.to_bytes(4, 'little') for v in FRAME)
            assert machine.board.interrupts.depth == 0
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    before = machine.flash.snapshot()
    try:
        until(machine, RETURN, budget=80, quantum=8)
        assert machine.read(CONTROL+2, 2) == b'\0\0'
        assert machine.u32(CONTROL+0x14) == 0x1FFFFFF
        assert component(machine).writes == 1 and component(machine).reads == 0
        enter_original(machine, dirty=False)
        until(machine, RETURN, budget=80, quantum=8)
    finally: machine.uc.hook_del(hook)
    assert seen == [(WRITE_LOW, 2), (WRITE_HIGH, 2), (READ_LOW, 2), (READ_HIGH, 2)]
    assert machine.u32(CONTROL+0x14) == 0  # Native mask/shift/store, not a host cache write.
    assert machine.cpu.reg(13) == S+0x10 and machine.cpu.reg(4) == 0x06004000
    assert machine.cpu.reg(5) == SHADOW and machine.cpu.reg(6) == FRAME[2]
    assert component(machine).writes == component(machine).reads == 1
    after = machine.flash.snapshot()
    assert {k: v for k, v in after.items() if k != 'elapsed_ticks'} == {
        k: v for k, v in before.items() if k != 'elapsed_ticks'}


@pytest.mark.parametrize('boundary', (WRITE_HIGH, WRITE_HIGH+2, READ_HIGH, READ_HIGH+2))
def test_original_adjacent_pair_boundaries_save_and_resume_without_cpu_repairs(queued, tmp_path, boundary):
    machine = queued
    if boundary >= READ_HIGH:
        enter_original(machine); until(machine, RETURN, budget=80, quantum=8)
    enter_original(machine, dirty=boundary < READ_HIGH)
    until(machine, boundary, budget=80, quantum=8)
    if boundary == WRITE_HIGH: assert component(machine).pending['operation'] == 'write'
    elif boundary == READ_HIGH: assert component(machine).pending['operation'] == 'read'
    else: assert component(machine).pending is None
    assert machine.cpu.reg(0) == (0 if boundary >= READ_HIGH else 0x1FFFFFF)
    assert machine.cpu.reg(2) == (0x8000 if boundary == READ_HIGH+2 else HIGH)
    before = architecture(machine), deepcopy(component(machine).summary())
    path = tmp_path / f'native-{boundary:X}.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert (architecture(restored), component(restored).summary()) == before
    until(restored, RETURN, budget=80, quantum=8)
    assert component(restored).writes == 1 and component(restored).pending is None
    assert component(restored).reads == int(boundary >= READ_HIGH)
    assert restored.u32(CONTROL+0x14) == (0 if boundary >= READ_HIGH else 0x1FFFFFF)
    component(restored).validate_state()


@pytest.mark.parametrize('operation', ('write', 'read'))
@pytest.mark.parametrize('half', ('low', 'high'))
def test_unretired_host_halves_cannot_be_adopted(queued, tmp_path, operation, half):
    machine = queued
    if operation == 'read':
        staged_write(machine); at(machine, READ_LOW, read=True); machine.board.read(LOW, 2)
        if half == 'high': at(machine, READ_HIGH, read=True); machine.board.read(HIGH, 2)
    else:
        machine.board.write(LOW, 2, 0)
        if half == 'high': at(machine, WRITE_HIGH); machine.board.write(HIGH, 2, 0x8000)
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    path = tmp_path / f'{operation}-{half}.ppst'; save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_retired_pair_is_scalar_only_and_does_not_reopen_old_frame_or_list(queued, monkeypatch):
    machine = queued; staged_write(machine); retire(machine)
    machine.write(S, b'R'*0x18); machine.write(CONTROL, b'R'*0x18)
    machine.write(TCB, b'R'*0x40); machine.w32(0x2D30, 0)
    original = machine.read
    def bounded(address, size):
        assert not any(address < end and start < address+size for start, end in
                       ((S, S+0x18), (CONTROL, CONTROL+0x18), (TCB, TCB+0x40)))
        return original(address, size)
    monkeypatch.setattr(machine, 'read', bounded)
    component(machine).validate_state(); json.dumps(component(machine).summary())


def test_typed_retired_history_and_completed_backing_cannot_diverge(queued):
    staged_write(queued); c = component(queued)
    c.completed['sequence'] = 1.0
    before = protected(queued)
    with pytest.raises(ValueError): c.validate_state()
    assert protected(queued) == before


def test_retired_generation_cannot_precede_its_first_virtual_frame(queued):
    staged_write(queued); arm = queued.board.frame_clock.arm
    for record in (component(queued).history[-1], component(queued).completed):
        record['first_ticks'] = arm['ticks']; record['first_epoch'] = arm['epoch']
    before = protected(queued)
    with pytest.raises(ValueError): component(queued).validate_state()
    assert protected(queued) == before


def test_old_policy_is_rejected_before_replacement_construction(queued, tmp_path, monkeypatch):
    staged_write(queued); path = tmp_path / 'old-queued.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(queued_module, 'POLICY', 'ot756-obsolete-disabled25')
        save_state(queued, path)
    def forbidden(*args): pytest.fail('old queued policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(queued)
    with pytest.raises(ValueError): load_state(queued, path)
    assert protected(queued) == before


def test_reset_discards_partial_and_completed_backing(queued):
    queued.board.write(LOW, 2, 0)
    reset = queued.reset()
    assert component(reset).pending is component(reset).completed is None
    assert component(reset).writes == component(reset).reads == 0 and not component(reset).history
