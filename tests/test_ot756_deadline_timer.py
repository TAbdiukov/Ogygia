"""Disabled18 contracts; synthetic IRQ prerequisites are not phone boot.

The native fragments execute the original empty updater, gate calls, pending
flag clears, two STRHs, release and POP. No active counter/read/cause is supplied.
"""
from copy import deepcopy
import json

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import deadline_timer as deadline_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_frame_clock import seed, due, advance, first_status, retire
from test_ot756_flash_execute import until


LOW, HIGH, LOW_PC, HIGH_PC = 0x06006014, 0x06006018, 0x176BE, 0x176C0
S, RETURN, LR = 0x3C2C8, 0x16EE2, 0x1765F
CONTROL, FLAGS, DEAD = 0x03167E9C, 0x03167EAC, 0x03168854
SHADOW, TCB, STACK = 0x03166B1E, 0x1B7C, 0x38000
FRAME = (0xA1B2C3D4, 0x06004000, SHADOW, 0x11223344,
         0x06002800, 0x16EE3, 0x06002800, 0x16E57)


def component(machine):
    return machine.board.deadline_timer


def architecture(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def seed_source(machine):
    """Synthetic installed source1 and already-retired first-status context."""
    seed(machine); due(machine); advance(machine, 16); first_status(machine)
    machine.write(SHADOW, b'\1\0')  # Native shadow-store prerequisite.
    # Native dispatcher masks the in-service source while CPSR.I stays clear.
    machine.board.interrupts.mask |= 2
    return machine


def at(machine, pc=LOW_PC):
    """Protocol-only native-shaped pre-STRH state; does not retire a STRH."""
    for register, value in enumerate((0, 0x8000, FLAGS, 1, DEAD, 1, 0, 0x06006000)):
        machine.cpu.set_reg(register, value)
    for register, value in ((8, 0x3C2FC), (10, STACK), (13, S), (14, LR)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(pc | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    machine.board.interrupts.depth = 1


def seed_deadline(machine):
    seed_source(machine)
    for index, value in enumerate(FRAME): machine.w32(S+4*index, value)
    machine.write(CONTROL+4, b'\xFF\0'); machine.write(FLAGS, b'\0\0')
    machine.write(CONTROL+8, b'\0\0'); machine.w32(CONTROL+12, 1)
    at(machine)
    return machine


@pytest.fixture
def deadline(controlled_library):
    return seed_deadline(controlled_library)


def protected(machine):
    fields = lambda obj: deepcopy({k: v for k, v in vars(obj).items()
                                 if k not in ('machine', 'firmware')})
    return (architecture(machine), fields(component(machine)), fields(machine.board.frame_clock),
            machine.board.interrupts.snapshot(), machine.read(S, 0x20),
            machine.read(CONTROL, 0x12), machine.flash.snapshot(),
            machine.board.timers.elapsed_ticks, machine.board.timers.epochs,
            machine.device_transaction)


def staged_pair(machine):
    """Direct callbacks with explicit synthetic instruction-retirement staging."""
    at(machine); machine.board.write(LOW, 2, 0)
    at(machine, HIGH_PC); machine.board.write(HIGH, 2, 0x8000)
    at(machine, HIGH_PC+2)


def enter_original(machine):
    """Only outer handler ownership is synthetic; original PUSH creates six words."""
    machine.write(S, b'\xA5'*0x18)
    machine.w32(S+0x18, 0x06002800); machine.w32(S+0x1C, 0x16E57)
    machine.write(CONTROL+4, b'\xFF\0'); machine.write(FLAGS, b'\1\0')
    for register, value in ((3, FRAME[0]), (4, 0x06004000), (5, SHADOW),
            (6, FRAME[3]), (7, 0x06002800), (8, 0x3C2FC), (10, STACK),
            (13, 0x3C2E0), (14, 0x16EE3)):
        machine.cpu.set_reg(register, value)
    machine.board.interrupts.depth = 0
    machine.cpu.branch(0x17659)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)


@pytest.mark.parametrize('address', (LOW, HIGH))
def test_uninitialized_read_rejects_and_completed_disable_reads_back(deadline, address):
    before = protected(deadline)
    with pytest.raises(Trap): deadline.board.read(address, 2)
    assert protected(deadline) == before
    staged_pair(deadline); before = protected(deadline)
    assert deadline.board.read(address, 2) == (0x8000 if address == HIGH else 0)
    assert protected(deadline) == before


def test_ordered_pair_records_storage_without_cpu_ram_time_or_nor_effect(deadline):
    machine = deadline; c = component(machine)
    before = architecture(machine), machine.read(S, 0x20), machine.read(CONTROL, 0x12), machine.flash.snapshot()
    machine.board.write(LOW, 2, 0)
    assert c.writes == 0 and c.pending['controller'] == dict(head=255, count=0, flag_ac=0, flag_ad=0)
    assert (architecture(machine), machine.read(S, 0x20), machine.read(CONTROL, 0x12), machine.flash.snapshot()) == before
    at(machine, HIGH_PC); before = architecture(machine), machine.read(S, 0x20), machine.flash.snapshot()
    machine.board.write(HIGH, 2, 0x8000)
    assert c.pending is None and c.writes == 1 and c.completed == c.history[-1]
    assert (architecture(machine), machine.read(S, 0x20), machine.flash.snapshot()) == before
    assert c.summary()['backing'] == {'low': 0, 'high': 0x8000}
    json.dumps(c.summary())


@pytest.mark.parametrize('address,width,value', ((LOW, 1, 0), (LOW, 2, 1), (HIGH, 2, 0x8000)))
def test_width_active_value_and_high_without_low_are_strict(deadline, address, width, value):
    if address == HIGH: at(deadline, HIGH_PC)
    before = protected(deadline)
    with pytest.raises(Trap): deadline.board.write(address, width, value)
    assert protected(deadline) == before


@pytest.mark.parametrize('changed', ('pc', 'caller', 'gate', 'head', 'count', 'flag-ac',
                                    'flag-ad', 'frame', 'copied-code', 'source-owner'))
def test_exact_native_empty_source1_ownership_precedes_mutation(deadline, changed):
    machine = deadline
    if changed == 'pc': machine.cpu.branch(0x17699)
    elif changed == 'caller': machine.cpu.set_reg(14, 0x16EE3)
    elif changed == 'gate': machine.board.interrupts.depth = 0
    elif changed == 'head': machine.write(CONTROL+4, b'\0')
    elif changed == 'count': machine.write(CONTROL+5, b'\1')
    elif changed == 'flag-ac': machine.write(FLAGS, b'\1')
    elif changed == 'flag-ad': machine.write(FLAGS+1, b'\1')
    elif changed == 'frame': machine.w32(S+0x14, 0x16EE5)
    elif changed == 'copied-code': machine.memory.write_code(0x17658, b'\0\0')
    else: machine.board.interrupts.owners[1] = 'foreign'
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(LOW, 2, 0)
    assert protected(machine) == before


@pytest.mark.parametrize('lease_kind', ('other-device', 'wide', 'float'))
def test_foreign_or_malformed_bus_lease_is_preserved(deadline, lease_kind):
    machine = deadline
    lease = {'other-device': (machine.board.timers, LOW, LOW+2),
             'wide': (machine.board, LOW, LOW+4),
             'float': (machine.board, float(LOW), LOW+2)}[lease_kind]
    machine.device_transaction = lease; before = protected(machine)
    with pytest.raises(Trap): component(machine).write(LOW, 2, 0)
    # The native bus transport projects a fresh tuple on each public read.
    # Preserve the exact owner, scalar types and bounds across rejection.
    actual = machine.device_transaction
    assert type(actual) is tuple and actual[0] is lease[0] and actual[1:] == lease[1:]
    assert tuple(type(value) for value in actual) == tuple(type(value) for value in lease)
    if any(type(bound) is not int for bound in lease[1:]):
        assert actual is lease
    assert protected(machine) == before


@pytest.mark.parametrize('changed', ('frame', 'flag'))
def test_second_store_rechecks_the_active_pair(deadline, changed):
    machine = deadline; machine.board.write(LOW, 2, 0); at(machine, HIGH_PC)
    if changed == 'frame': machine.w32(S+0xC, 0x55667788)
    else: machine.write(FLAGS, b'\1')
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(HIGH, 2, 0x8000)
    assert protected(machine) == before


def test_opaque_saved_words_mode_cache_and_dead_record_are_not_inputs(deadline, monkeypatch):
    machine = deadline
    machine.w32(S, 0xDEADBEEF); machine.w32(S+0xC, 0xCAFEBABE)
    machine.write(CONTROL+8, b'\xAB\xCD'); machine.w32(CONTROL+12, 0xF00DC0DE)
    original = machine.read
    def bounded(address, size):
        assert not (address < DEAD+12 and DEAD < address+size), 'headFF record must not be read'
        assert not (address < CONTROL+16 and CONTROL+8 < address+size), 'mode/cache are unconsumed'
        return original(address, size)
    monkeypatch.setattr(machine, 'read', bounded)
    staged_pair(machine)
    assert component(machine).writes == 1


@pytest.mark.parametrize('half', ('low', 'high'))
def test_host_callback_without_instruction_retirement_cannot_be_reloaded(deadline, tmp_path, half):
    machine = deadline; machine.board.write(LOW, 2, 0)
    if half == 'high': at(machine, HIGH_PC); machine.board.write(HIGH, 2, 0x8000)
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    path = tmp_path / (half+'.ppst'); save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_original_empty_updater_builds_frame_clears_flags_releases_gate_and_pops(deadline):
    machine = deadline; enter_original(machine); seen = []
    def observe(uc, pc, width, data):
        if pc in (LOW_PC, HIGH_PC):
            seen.append((pc, width))
            assert machine.read(S, 0x20) == b''.join(v.to_bytes(4, 'little') for v in FRAME)
            assert machine.read(FLAGS, 2) == b'\0\0'
            assert machine.board.interrupts.depth == 1
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    before = machine.flash.snapshot()
    try: until(machine, RETURN, budget=100, quantum=8)
    finally: machine.uc.hook_del(hook)
    assert seen == [(LOW_PC, 2), (HIGH_PC, 2)]
    assert component(machine).writes == 1 and component(machine).pending is None
    assert machine.cpu.reg(13) == 0x3C2E0 and machine.board.interrupts.depth == 0
    assert machine.cpu.reg(4) == 0x06004000 and machine.cpu.reg(5) == SHADOW
    assert machine.cpu.reg(6) == FRAME[3] and machine.cpu.reg(7) == 0x06002800
    assert machine.read(FLAGS, 2) == b'\0\0'
    after = machine.flash.snapshot()
    assert {k: v for k, v in after.items() if k != 'elapsed_ticks'} == {
        k: v for k, v in before.items() if k != 'elapsed_ticks'}


@pytest.mark.parametrize('boundary', (HIGH_PC, HIGH_PC+2))
def test_original_pair_archive_resumes_release_and_pop_without_cpu_repairs(deadline, tmp_path, boundary):
    machine = deadline; enter_original(machine)
    until(machine, boundary, budget=100, quantum=8)
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(1) == 0x8000
    assert machine.board.interrupts.depth == 1
    assert (component(machine).pending is not None) == (boundary == HIGH_PC)
    before = architecture(machine), deepcopy(component(machine).summary())
    path = tmp_path / f'native-{boundary:X}.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert (architecture(restored), component(restored).summary()) == before
    until(restored, RETURN, budget=100, quantum=8)
    assert component(restored).writes == 1 and component(restored).pending is None
    assert restored.cpu.reg(13) == 0x3C2E0 and restored.board.interrupts.depth == 0
    component(restored).validate_state()


def test_completed_history_does_not_reopen_retired_frames_or_controller(deadline, monkeypatch):
    machine = deadline; staged_pair(machine); retire(machine)
    machine.write(S, b'R'*0x20); machine.write(CONTROL, b'R'*0x12)
    machine.write(TCB, b'R'*0x40); machine.w32(0x2D30, 0)
    original = machine.read
    def bounded(address, size):
        assert not any(address < end and start < address+size for start, end in
                       ((S, S+0x30), (CONTROL, CONTROL+0x12), (TCB, TCB+0x40)))
        return original(address, size)
    monkeypatch.setattr(machine, 'read', bounded)
    component(machine).validate_state(); json.dumps(component(machine).summary())


@pytest.mark.parametrize('field,value', (('sequence', 1.0), ('high', True)))
def test_retired_scalars_are_strictly_typed(deadline, field, value):
    machine = deadline; staged_pair(machine)
    component(machine).history[-1][field] = value; component(machine).completed[field] = value
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    assert protected(machine) == before


def test_retired_generation_cannot_precede_its_first_virtual_frame(deadline):
    machine = deadline; staged_pair(machine)
    arm = machine.board.frame_clock.arm
    for record in (component(machine).history[-1], component(machine).completed):
        record['first_ticks'] = arm['ticks']; record['first_epoch'] = arm['epoch']
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    assert protected(machine) == before


def test_obsolete_policy_is_rejected_before_replacement_construction(deadline, tmp_path, monkeypatch):
    machine = deadline; staged_pair(machine); path = tmp_path / 'old-deadline.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(deadline_module, 'POLICY', 'ot756-obsolete-disabled18')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('old policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_reset_discards_pending_pair_and_history(deadline):
    deadline.board.write(LOW, 2, 0)
    reset = deadline.reset()
    assert component(reset).pending is component(reset).completed is None
    assert component(reset).writes == 0 and not component(reset).history
