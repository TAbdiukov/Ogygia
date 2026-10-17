"""Owned virtual frame snapshots, not full IRQ/boot evidence.

Task/handler/flag prerequisites are explicitly synthetic. The native helper
fixtures execute original PUSH/BL/interworking/LDRH/cache/flag-clear/POP paths.
"""
from copy import deepcopy
import json

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import frame_snapshot as snapshot_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_frame_clock import seed, due, advance, first_status, retire
from test_ot756_flash_execute import until


HIGH, LOW, BASE = 0x06006004, 0x06006000, 0x06006000
HIGH_PC, LOW_PC, LR, S = 0x03B72062, 0x03B72064, 0x03B7887B, 0x3C2D8
FLAG, CACHE, MODULUS = 0x03167EA4, 0x03167EA8, 0x297000
FRAME_WORDS = (0x06004000, 0x16ED3, 0x06002800, 0x16E57)
TCB, STACK, INTERRUPTED, HANDLER_SP = 0x1B7C, 0x38000, 0x38E80, 0x3C2E8


def component(machine):
    return machine.board.frame_snapshot


def architecture(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def at(machine, *, low=False, high=0):
    """Explicit synthetic leaf context, with post-high r1 when requested."""
    for register, value in ((0, BASE), (1, high if low else 0x12345678), (4, FLAG),
            (8, 0x3C2FC), (10, STACK), (13, S), (14, LR)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch((LOW_PC if low else HIGH_PC) | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)


def seed_snapshot(machine):
    seed(machine); due(machine); advance(machine, 16); first_status(machine)
    # These are declared native-store prerequisites, not endpoint outputs.
    machine.write(0x03166B1E, b'\1\0'); machine.write(FLAG, b'\2\0')
    machine.w32(CACHE, 0xA55AC33C)
    for offset, value in enumerate(FRAME_WORDS): machine.w32(S+offset*4, value)
    at(machine)
    return machine


@pytest.fixture
def snapshot(controlled_library):
    return seed_snapshot(controlled_library)


def protected(machine):
    return (architecture(machine), deepcopy({k: v for k, v in vars(component(machine)).items()
            if k not in ('machine', 'firmware')}),
            deepcopy({k: v for k, v in vars(machine.board.frame_clock).items()
            if k not in ('machine', 'firmware')}),
            machine.board.interrupts.snapshot(), machine.read(S, 16),
            machine.read(FLAG, 8), machine.read(HANDLER_SP, 16),
            machine.read(INTERRUPTED, 0x34), machine.flash.snapshot(),
            machine.board.timers.counter, machine.board.timers.elapsed_ticks,
            machine.board.timers.epochs, machine.device_transaction)


def high_read(machine):
    at(machine)
    return machine.board.read(HIGH, 2)


def staged_pair(machine):
    """Component reads with labelled synthetic instruction-retirement fields."""
    high = high_read(machine); at(machine, low=True, high=high)
    low = machine.board.read(LOW, 2)
    cpsr = machine.context()['cpsr']
    machine.cpu.set_reg(0, low); machine.cpu.branch((LOW_PC+2) | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
    return (high << 16) | low


def enter_original_helper(machine):
    # Synthetic entry is already inside source1. The original dispatcher masks
    # that source before its handler while leaving CPSR.I clear, as in native036.
    machine.board.interrupts.mask |= 1 << 1
    # Poison every inner saved word: the original two PUSHes must construct it.
    machine.write(S, b'\xA5'*16)
    for register, value in ((4, 0x06004000), (7, 0x06002800),
            (13, HANDLER_SP), (14, 0x16E57)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x16ECD)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)


def test_two_reads_are_virtual_frame_input_without_cpu_ram_clock_or_nor_writes(snapshot):
    machine = snapshot; c = component(machine)
    before = architecture(machine), machine.read(FLAG, 8), machine.flash.snapshot(), machine.board.timers.counter
    high = machine.board.read(HIGH, 2)
    assert high == 0 and c.pending['frame_number'] == 1 and c.calls == 0
    assert (architecture(machine), machine.read(FLAG, 8), machine.flash.snapshot(), machine.board.timers.counter) == before
    at(machine, low=True, high=high)
    before = architecture(machine), machine.read(FLAG, 8), machine.flash.snapshot(), machine.board.timers.counter
    assert machine.board.read(LOW, 2) == 1
    assert (architecture(machine), machine.read(FLAG, 8), machine.flash.snapshot(), machine.board.timers.counter) == before
    assert c.pending is None and c.calls == 1
    assert c.history[-1]['frame_number'] == 1 and c.history[-1]['low'] == 1
    json.dumps(c.summary())


def test_default_unarmed_disabled_context_supplies_no_partial_timestamp(controlled_library):
    machine = controlled_library
    assert machine.profile.virtual_periodic_clock is False
    assert machine.board.frame_clock.phase == 'unarmed'
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(HIGH, 2)
    assert protected(machine) == before
    assert component(machine).pending is None and component(machine).calls == 0


@pytest.mark.parametrize('frame_count', (0xFFFF, MODULUS-1))
def test_high_low_latch_survives_word_and_cycle_wrap_in_a_later_epoch(snapshot, frame_count):
    machine = snapshot; clock = machine.board.frame_clock
    advance(machine, (frame_count-clock.frames)*1024)
    high = high_read(machine)
    assert component(machine).pending['frame_count'] == frame_count
    at(machine, low=True, high=high)
    advance(machine, 1024)
    assert clock.frames == frame_count+1
    assert machine.board.read(LOW, 2) == (frame_count % MODULUS) & 0xFFFF
    record = component(machine).history[-1]
    assert record['frame_number'] == frame_count % MODULUS
    assert record['completed_ticks'] > record['sampled_ticks']


@pytest.mark.parametrize('changed', ('caller', 'stack', 'flag', 'shadow', 'frame',
    'current-tcb', 'copied-code', 'image', 'foreign-lease', 'clock-owner'))
def test_exact_source1_origin_and_current_ownership_are_required(snapshot, changed):
    machine = snapshot
    if changed == 'caller': machine.cpu.set_reg(14, 0x03B7885F)
    elif changed == 'stack': machine.cpu.set_reg(13, S+4)
    elif changed == 'flag': machine.write(FLAG, b'\0\0')
    elif changed == 'shadow': machine.write(0x03166B1E, b'\0\0')
    elif changed == 'frame': machine.w32(S+4, 0x16ED5)
    elif changed == 'current-tcb':
        alternate = TCB+0x40; machine.write(alternate, bytes(0x40))
        machine.w32(alternate+0x18, 0x39000); machine.w32(alternate+0x1C, 0x1000)
        machine.w32(0x2D30, alternate)
    elif changed == 'copied-code': machine.memory.write_code(0x120C0, b'\0\0')
    elif changed == 'image':
        image = machine.firmware; raw = image.file_data[:-1]+bytes([image.file_data[-1] ^ 1])
        object.__setattr__(image, 'data', raw); object.__setattr__(image, 'file_data', raw)
    elif changed == 'foreign-lease': machine.device_transaction = (machine.board, HIGH, HIGH+2)
    else: machine.board.interrupts.owners[1] = 'foreign'
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(HIGH, 2)
    assert protected(machine) == before


@pytest.mark.parametrize('address,width', ((HIGH, 1), (LOW, 4), (BASE+8, 2)))
def test_no_width_or_adjacent_counter_alias_is_supplied(snapshot, address, width):
    before = protected(snapshot)
    with pytest.raises(Trap): component(snapshot).read(address, width)
    assert protected(snapshot) == before


@pytest.mark.parametrize('changed', ('repeat-high', 'flag', 'frame', 'result', 'typed-packet'))
def test_pending_low_rechecks_original_caller_and_latched_packet(snapshot, changed):
    machine = snapshot; high = high_read(machine); at(machine, low=True, high=high)
    address = LOW
    if changed == 'repeat-high': at(machine); address = HIGH
    elif changed == 'flag': machine.write(FLAG, b'\0\0')
    elif changed == 'frame': machine.w32(S+12, 0x16E59)
    elif changed == 'result': machine.cpu.set_reg(1, high ^ 1)
    else: component(machine).pending['high'] = float(high)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(address, 2)
    assert protected(machine) == before


@pytest.mark.parametrize('changed', ('frame-count', 'before-handler-ticks', 'before-handler-epoch'))
def test_sampled_time_and_owned_frame_count_cannot_be_forged(snapshot, changed):
    machine = snapshot; high = high_read(machine); at(machine, low=True, high=high)
    packet = component(machine).pending
    if changed == 'frame-count':
        advance(machine, 1024)
        packet['frame_count'] += 1; packet['frame_number'] += 1
        packet['high'] = packet['frame_number'] >> 16
        machine.cpu.set_reg(1, packet['high'])
    elif changed == 'before-handler-ticks': packet['sampled_ticks'] -= 1
    else: packet['sampled_epoch'] -= 1
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    assert protected(machine) == before


@pytest.mark.parametrize('unretired', ('high', 'low'))
def test_unretired_host_reads_cannot_be_restored_to_repeat_consumed_operations(snapshot, tmp_path, unretired):
    machine = snapshot; high = high_read(machine)
    if unretired == 'low':
        at(machine, low=True, high=high); assert machine.board.read(LOW, 2) == 1
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    path = tmp_path / (unretired+'.ppst'); save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_retired_history_rejects_time_coherent_shape_with_the_wrong_sample_frame(snapshot):
    machine = snapshot; staged_pair(machine); advance(machine, 1024)
    record = component(machine).history[-1]
    record['frame_count'] += 1; record['frame_number'] += 1
    record['high'] = record['frame_number'] >> 16; record['low'] = record['frame_number'] & 0xFFFF
    before = protected(machine)
    with pytest.raises(ValueError): component(machine).validate_state()
    assert protected(machine) == before


def test_retired_scalar_history_does_not_reopen_native_frame_flag_or_task_memory(snapshot, monkeypatch):
    machine = snapshot; staged_pair(machine); retire(machine)
    machine.write(S, b'R'*16); machine.write(FLAG, b'R'*8)
    machine.write(HANDLER_SP, b'R'*16); machine.write(INTERRUPTED, b'R'*0x34)
    machine.write(TCB, b'R'*0x40); machine.w32(0x2D30, 0)
    read = machine.read
    def no_expired(address, count):
        assert not any(address < end and begin < address+count for begin, end in (
            (S, S+16), (FLAG, FLAG+8), (HANDLER_SP, HANDLER_SP+16),
            (INTERRUPTED, INTERRUPTED+0x34), (TCB, TCB+0x40)))
        return read(address, count)
    monkeypatch.setattr(machine, 'read', no_expired)
    component(machine).validate_state(); json.dumps(component(machine).summary())


def test_old_snapshot_policy_fails_before_replacement_construction(snapshot, tmp_path, monkeypatch):
    machine = snapshot; staged_pair(machine)
    path = tmp_path / 'obsolete-frame-snapshot.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(snapshot_module, 'POLICY', 'ot756-obsolete-frame-snapshot')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('old snapshot policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_reset_clears_pending_snapshot_and_scalar_history(snapshot):
    machine = snapshot; high_read(machine)
    reset = machine.reset()
    assert component(reset).pending is None and component(reset).calls == 0
    assert not component(reset).history and component(reset).machine is reset


def test_original_helper_constructs_frames_and_publishes_native_cache_and_flag(snapshot):
    machine = snapshot; enter_original_helper(machine)
    seen = []
    def observe(uc, pc, width, data):
        if pc in (HIGH_PC, LOW_PC):
            seen.append(pc)
            assert machine.read(S, 16) == b''.join(v.to_bytes(4, 'little') for v in FRAME_WORDS)
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    before = machine.flash.snapshot()
    try: until(machine, 0x16ED2, budget=80, quantum=8)
    finally: machine.uc.hook_del(hook)
    assert seen == [HIGH_PC, LOW_PC] and component(machine).calls == 1
    assert machine.u32(CACHE) == component(machine).history[-1]['frame_number'] == 1
    assert machine.read(FLAG, 2) == b'\0\0'
    assert machine.cpu.reg(13) == 0x3C2E0 and machine.cpu.reg(4) == 0x06004000
    assert machine.cpu.reg(0) == 0 and component(machine).pending is None
    after = machine.flash.snapshot()
    assert after['elapsed_ticks'] > before['elapsed_ticks']
    assert {k: v for k, v in after.items() if k != 'elapsed_ticks'} == {
        k: v for k, v in before.items() if k != 'elapsed_ticks'}


@pytest.mark.parametrize('boundary', (LOW_PC, LOW_PC+2))
def test_original_post_read_snapshot_resumes_after_save_without_cpu_repairs(snapshot, tmp_path, boundary):
    machine = snapshot; enter_original_helper(machine)
    until(machine, boundary, budget=80, quantum=8)
    if boundary == LOW_PC:
        assert machine.cpu.reg(0) == BASE and machine.cpu.reg(1) == component(machine).pending['high']
        assert component(machine).calls == 0
    else:
        record = component(machine).history[-1]
        assert component(machine).pending is None and component(machine).calls == 1
        assert machine.cpu.reg(0) == record['low'] and machine.cpu.reg(1) == record['high']
    before = architecture(machine), deepcopy(component(machine).summary())
    path = tmp_path / f'native-post-read-{boundary:X}.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert (architecture(restored), component(restored).summary()) == before
    until(restored, 0x16ED2, budget=80, quantum=8)
    assert component(restored).calls == 1 and component(restored).pending is None
    assert restored.u32(CACHE) == component(restored).history[-1]['frame_number'] == 1
    assert restored.read(FLAG, 2) == b'\0\0'
    component(restored).validate_state()
