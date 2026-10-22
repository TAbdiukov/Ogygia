"""Byte-lane fixtures in original NOR code; synthetic owners do not prove boot."""
from collections import deque
from copy import deepcopy
import json

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import nor_byte_tail as lanes
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library, seed_table_pool  # noqa: F401
from test_ot756_nor_byte_tail import (
    architecture, seed as seed_tail, S, TCB, STACK_BASE, HEADER, CODE_BASE,
    CODE_SIZE, SAVED_LR,
)
from test_ot756_flash_execute import until


PREFIX, PAYLOAD, TAIL = 0x3C54A, 0x3C580, 0x3C57A
ALLOCATION, HANDLE, NODE = 0x03006078, 0x0300A460, 0x03002558
ODD_TARGET, PREFIX_KIND, PAYLOAD_KIND = (
    0x02E30DC7, 'odd-target-prefix-discard', 'odd-buffer-payload-byte')


def seed_bulk(machine, *, pc=PREFIX, count=10, consumed=1, allocation=ALLOCATION,
              operation=2, lr=0x3C7E9, payload=None, request_offset=0,
              identifier=0x2B, flags=0):
    """Explicit queue/pool/frame metadata, without native allocation or receive."""
    seed_tail(machine)
    owners = [seed_table_pool(machine, pointer) for pointer in (allocation, HANDLE, NODE)]
    queue, initial = allocation + 8, allocation + 0x18
    machine.write(allocation, b'\xA5' * owners[0]['capacity'])
    machine.write(HANDLE, bytes(0x24)); machine.write(NODE, bytes(12))
    machine.w32(allocation, 0)
    machine.write(allocation + 4, (count + 0x10).to_bytes(2, 'little'))
    machine.w32(queue, 0); machine.w32(queue + 4, request_offset)
    machine.write(queue + 8, identifier.to_bytes(2, 'little') + bytes(2)
                  + bytes((operation, flags, 0xA3, 0xB4)))
    data = bytes((0x14 + i * 0x17) & 0xFF for i in range(count)) if payload is None else payload
    assert len(data) == count
    machine.write(initial, data)
    machine.w32(0x03161594, HANDLE)
    machine.w32(HANDLE, 1); machine.w32(HANDLE + 0x10, NODE)
    machine.write(HANDLE + 0x1C, b'\x01\x00')
    machine.write(HANDLE + 0x1E, (HANDLE & 0xFFFF).to_bytes(2, 'little'))
    machine.write(HANDLE + 0x20, ((~HANDLE) & 0xFFFF).to_bytes(2, 'little'))
    machine.w32(NODE + 4, allocation)
    machine.write(S, b'\xCC' * 0x224)
    remaining = count if pc == PREFIX else count - consumed
    current = initial if pc == PREFIX else initial + consumed
    # V4 also verifies the native DDCC table that produced the same
    # original target. These are synthetic consumed metadata, not a
    # factory header or new physical backing.
    item_bytes = max(count + request_offset, 10)
    table_offset = ODD_TARGET - 0x02800000 - 1 - item_bytes - request_offset
    words = {0: 0, 4: 1, 8: 1, 0xC: 0xFFFFFFFF if pc == PREFIX else consumed,
             0x10: 0, 0x14: 0, 0x18: 0, 0x1C: ODD_TARGET, 0x20: 0,
             0x24: current, 0x28: remaining, 0x2C: 0x3C501, 0x30: ODD_TARGET,
             0x34: 0x0316154C, 0x38: initial, 0x3C: SAVED_LR,
             0x40: 1, 0x44: 0x20000, 0x4C: request_offset, 0x50: 1, 0x54: 0x03B702B7,
             0x58: 0, 0x5C: 0, 0x60: 1, 0x64: 0x03B6DEFD,
             0xC8: 1, 0xCC: 0, 0x10C: request_offset, 0x11C: table_offset,
             0x114: initial, 0x120: request_offset, 0x128: flags,
             0x134: 0x03B6FD79, 0x138: identifier, 0x13C: count,
             0x148: flags, 0x1E0: operation, 0x1E4: 0x03B7F3D7,
             0x204: 0x03B6F121, 0x208: flags, 0x20C: operation,
             0x220: queue}
    for offset, value in words.items(): machine.w32(S + offset, value)
    machine.write(S + 0x21C, count.to_bytes(2, 'little'))
    machine.write(S + 0xD8, item_bytes.to_bytes(2, 'little') + b'\x02\0')
    for reg, value in ((0, data[0] << 8 if pc == PREFIX else (
                            data[consumed + 1] << 24 if remaining > 1 else 0xA5000000)),
                       (1, initial - 0x1F if pc == PREFIX else current),
                       (2, 0), (3, 1), (4, 0xFFFF),
                       (5, ODD_TARGET - 1 if pc == PREFIX else ODD_TARGET + consumed),
                       (6, 1), (7, 0), (10, STACK_BASE), (13, S),
                       (14, SAVED_LR if pc == PREFIX else lr)):
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch(pc | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x20000033)
    return dict(pc=pc, owners=owners, allocation=allocation, queue=queue,
                initial=initial, current=current, count=count, remaining=remaining, data=data)


def protected(machine, fixture):
    return (architecture(machine), machine.read(S, 0x224),
            tuple((machine.read(a['table'] - 4, a['capacity'] + 8),
                   machine.read(a['descriptor'], 0x14)) for a in fixture['owners']),
            machine.read(HANDLE, 0x24), machine.read(HEADER, 0x10),
            machine.read(CODE_BASE, CODE_SIZE),
            deepcopy(machine.nor_byte_tail.summary()),
            deepcopy(machine.rom_library.summary()), machine.flash.snapshot(),
            machine.device_transaction)


@pytest.mark.parametrize('pc,count,consumed,allocation,operation,lr', (
    (PREFIX, 2, 1, ALLOCATION, 2, 0x3C7E9),
    (PREFIX, 0x12, 1, 0x030072B0, 8, 0x3C7E9),
    (PAYLOAD, 10, 1, ALLOCATION, 2, 0x3C7E9),
    (PAYLOAD, 10, 3, ALLOCATION, 8, 0x3C89B),
    (PAYLOAD, 10, 9, ALLOCATION, 2, 0x3C7E9),
))
def test_owned_byte_lanes_change_only_temporary_and_pc_with_no_opaque_or_padding_reads(
        controlled_library, monkeypatch, pc, count, consumed, allocation, operation, lr):
    machine = controlled_library
    fixture = seed_bulk(machine, pc=pc, count=count, consumed=consumed,
                        allocation=allocation, operation=operation, lr=lr)
    before, reads = protected(machine, fixture), []
    read = machine.read
    allowed_payload = {fixture['initial']} if pc == PREFIX else {fixture['current']}
    if pc == PAYLOAD and fixture['remaining'] > 1: allowed_payload.add(fixture['current'] + 1)
    def bounded_read(address, size):
        # Q+E/F are opaque request padding; even the dead operand is not read.
        assert not (address < fixture['initial'] and fixture['initial'] - 2 < address + size)
        if address < fixture['initial'] + count + 2 and fixture['initial'] < address + size:
            assert size == 1 and address in allowed_payload, 'assist read unconsumed payload/padding'
        reads.append((address, size))
        return read(address, size)
    def forbidden(*args, **kwargs): pytest.fail('byte-lane assist performed guest/cache/NOR work')
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', bounded_read)
        patch.setattr(machine.cpu, 'memory_read', forbidden)
        patch.setattr(machine.memory, 'write', forbidden)
        patch.setattr(machine.memory, 'write_code', forbidden)
        patch.setattr(machine.uc, 'ctl_remove_cache', forbidden)
        patch.setattr(machine.flash, 'read', forbidden)
        patch.setattr(machine.flash, 'write', forbidden)
        prepared = machine.nor_byte_tail.prepare(pc, 2)
        assert architecture(machine) == before[0] and machine.nor_byte_tail.calls == 0
        machine.nor_byte_tail.apply(prepared)
    result = 0 if pc == PREFIX else fixture['data'][consumed]
    expected = deepcopy(before[0]); expected['shared'][1] = result; expected['pc'] = pc + 2
    assert architecture(machine) == expected
    assert protected(machine, fixture)[1:6] == before[1:6]
    assert machine.rom_library.summary() == before[7] and machine.flash.snapshot() == before[8]
    record = machine.nor_byte_tail.history[-1]
    assert record['kind'] == (PREFIX_KIND if pc == PREFIX else PAYLOAD_KIND)
    assert record['result'] == result and record['pc'] == pc and record['next_pc'] == pc + 2
    assert record['family'] == lanes.GENERAL_FAMILY
    assert record['buffer'] == fixture['current'] and record['remaining'] == fixture['remaining']
    assert machine.nor_byte_tail.calls == 1 and reads
    machine.nor_byte_tail.validate_state(); json.dumps(machine.nor_byte_tail.summary())


def test_coherent_nonzero_request_fields_preserve_owned_bulk_lane(controlled_library):
    machine = controlled_library
    fixture = seed_bulk(machine, request_offset=6, identifier=0x32, flags=3, operation=8)
    before = protected(machine, fixture)
    prepared = machine.nor_byte_tail.prepare(PREFIX, 2)
    machine.nor_byte_tail.apply(prepared)
    expected = deepcopy(before[0]); expected['shared'][1] = 0; expected['pc'] = PREFIX + 2
    assert architecture(machine) == expected
    assert protected(machine, fixture)[1:6] == before[1:6]
    assert machine.flash.snapshot() == before[8]
    assert machine.nor_byte_tail.history[-1]['family'] == lanes.GENERAL_FAMILY
    assert machine.nor_byte_tail.history[-1]['buffer'] == fixture['initial']
    assert machine.u32(fixture['queue'] + 4) == machine.u32(S + 0x120) == 6


@pytest.mark.parametrize('hypothetical', (0, 0xA5, 0xC7A5, 0xFFFFFFFF))
def test_original_prefix_merge_discards_all_hypothetical_load_bits(controlled_library, hypothetical):
    """Manual post-load boundary; original following shifts/stores execute."""
    machine = controlled_library
    fixture = seed_bulk(machine)
    machine.cpu.set_reg(1, hypothetical); machine.cpu.branch((PREFIX + 2) | 1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0xF0000033)
    before = machine.flash.snapshot()
    until(machine, 0x3C5AA, budget=25, quantum=25)
    assert machine.cpu.reg(0) == (fixture['data'][0] << 8) | 0xFF
    assert machine.u32(S + 0x24) == fixture['initial'] + 1 and machine.u32(S + 0x28) == 9
    # Native560/562 normalize remaining9 through <<16/>>16; the last
    # LSRS sets C=0 from bit15 of0x00090000, with N=Z=V=0.
    assert machine.cpu.cpsr == 0x33 and machine.nor_byte_tail.calls == 0
    assert {k: v for k, v in machine.flash.snapshot().items() if k != 'elapsed_ticks'} == {
        k: v for k, v in before.items() if k != 'elapsed_ticks'}


@pytest.mark.parametrize('high,low,consumed', ((0, 0x27, 1), (0xFF, 0x27, 1),
                                             (0xA5, 0x68, 1), (0xFF, 0xE3, 9)))
def test_original_payload_merge_consumes_low_byte_and_discards_high_byte(
        controlled_library, high, low, consumed):
    machine = controlled_library
    fixture = seed_bulk(machine, pc=PAYLOAD, consumed=consumed)
    machine.cpu.set_reg(1, high << 8 | low)
    machine.cpu.branch((PAYLOAD + 2) | 1); machine.uc.reg_write(UC_ARM_REG_CPSR, 0xF0000033)
    until(machine, 0x3C5AA, budget=25, quantum=25)
    expected = (fixture['data'][consumed + 1] << 8 | low) if consumed < 9 else 0xFF00 | low
    assert machine.cpu.reg(0) == expected
    assert machine.u32(S + 0x24) == fixture['current'] + 2
    assert machine.u32(S + 0x28) == max(0, fixture['remaining'] - 2)
    assert machine.cpu.cpsr == 0x33 and machine.nor_byte_tail.calls == 0


@pytest.mark.parametrize('pc,register,address', ((TAIL, 0, 0x50100),
    (PREFIX, 1, 0x50100 - 0x1E), (PAYLOAD, 1, 0x50100)))
def test_aligned_original_halfword_loads_bypass_hle_even_without_owned_context(
        controlled_library, pc, register, address):
    machine = seed_tail(controlled_library)
    machine.write(0x50100, b'\x34\x12')
    machine.cpu.set_reg(register, address); machine.cpu.branch(pc | 1)
    before = architecture(machine), machine.nor_byte_tail.summary(), machine.flash.snapshot()
    assert machine.nor_byte_tail.prepare(pc, 2) is None
    assert (architecture(machine), machine.nor_byte_tail.summary(), machine.flash.snapshot()) == before
    machine.cpu.run(1)
    assert machine.cpu.reg(register) == 0x1234 and machine.cpu.reg(15) == pc + 2
    assert machine.nor_byte_tail.calls == 0 and machine.pending is None


@pytest.mark.parametrize('changed', (
    'allocation-free', 'allocation-trailer', 'node-free', 'node-block', 'queue-head',
    'handle-self', 'handle-count', 'request-length', 'operation', 'queue-frame',
    'bulk-origin', 'original-count', 'outer-return', 'router-return', 'receive-return',
    'odd-target', 'source-outside-allocation', 'code', 'foreign-transaction',
    'queue-offset-frame', 'queue-identifier-frame', 'queue-flags-frame',
    'queue-operation-frame',
))
def test_unrelated_queue_metadata_does_not_gate_lanes_and_true_hazards_reject(controlled_library, changed):
    machine = controlled_library
    fixture = seed_bulk(machine)
    if changed == 'allocation-free': machine.write(ALLOCATION - 4, b'\xAE\x3B')
    elif changed == 'allocation-trailer': machine.write(ALLOCATION + fixture['owners'][0]['capacity'], bytes(4))
    elif changed == 'node-free': machine.write(NODE - 4, b'\xAA\x3B')
    elif changed == 'node-block': machine.w32(NODE + 4, ALLOCATION + 4)
    elif changed == 'queue-head': machine.w32(HANDLE + 0x10, 0)
    elif changed == 'handle-self': machine.write(HANDLE + 0x1E, b'\0\0')
    elif changed == 'handle-count': machine.write(HANDLE + 0x1C, b'\0\0')
    elif changed == 'request-length': machine.write(ALLOCATION + 4, b'\x19\0')
    elif changed == 'operation': machine.write(fixture['queue'] + 0xC, b'\x03')
    elif changed == 'queue-offset-frame': machine.w32(fixture['queue'] + 4, 1)
    elif changed == 'queue-identifier-frame': machine.write(fixture['queue'] + 8, b'\x2C\0')
    elif changed == 'queue-flags-frame': machine.write(fixture['queue'] + 0xD, b'\x01')
    elif changed == 'queue-operation-frame': machine.w32(S + 0x1E0, 8)
    elif changed == 'queue-frame': machine.w32(S + 0x220, fixture['queue'] + 4)
    elif changed == 'bulk-origin': machine.w32(S + 0x114, fixture['initial'] + 4)
    elif changed == 'original-count': machine.w32(S + 0x13C, 9)
    elif changed in ('outer-return', 'router-return', 'receive-return'):
        offset = {'outer-return': 0x134, 'router-return': 0x1E4, 'receive-return': 0x204}[changed]
        machine.w32(S + offset, machine.u32(S + offset) + 2)
    elif changed == 'odd-target': machine.w32(S + 0x1C, ODD_TARGET + 1)
    elif changed == 'source-outside-allocation':
        machine.w32(S + 0x28, 0x12); machine.w32(S + 0x13C, 0x12)
        machine.write(S + 0x21C, b'\x12\0'); machine.write(ALLOCATION + 4, b'\x22\0')
        # The readable source extends beyond this old pool slot. The generic
        # writer owns the explicit mapped extent, not the retired queue lease.
        machine.write(S + 0xD8, b'\x12\0')
        machine.w32(S + 0x11C, machine.u32(S + 0x11C) - 8)
    elif changed == 'code': machine.memory.write_code(0x03B6DEF8, bytes(4))
    else: machine.device_transaction = (machine.board, ODD_TARGET, ODD_TARGET + 2)
    before = protected(machine, fixture)
    if changed in {'odd-target', 'foreign-transaction'}:
        with pytest.raises(Trap): machine.nor_byte_tail.prepare(PREFIX, 2)
        assert protected(machine, fixture) == before
    else:
        machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(PREFIX, 2))
        expected = deepcopy(before[0]); expected['shared'][1] = 0; expected['pc'] = PREFIX+2
        after = protected(machine, fixture)
        assert after[0] == expected and after[1:6] == before[1:6] and after[7:] == before[7:]
        assert machine.nor_byte_tail.history[-1]['family'] == lanes.GENERAL_FAMILY
        assert machine.nor_byte_tail.history[-1]['payload'] is None


@pytest.mark.parametrize('changed', ('even-progress', 'remaining', 'current-buffer', 'lr', 'next-byte'))
def test_payload_keeps_real_operand_bounds_but_not_opaque_return_or_prior_byte_values(controlled_library, changed):
    machine = controlled_library
    fixture = seed_bulk(machine, pc=PAYLOAD)
    if changed == 'even-progress': machine.w32(S + 0x28, 8)
    elif changed == 'remaining': machine.w32(S + 0x28, 0)
    elif changed == 'current-buffer': machine.w32(S + 0x24, fixture['current'] + 2)
    elif changed == 'lr': machine.cpu.set_reg(14, SAVED_LR)
    else: machine.cpu.set_reg(0, machine.cpu.reg(0) ^ 0x1000000)
    before = protected(machine, fixture)
    if changed in {'remaining', 'current-buffer'}:
        with pytest.raises(Trap): machine.nor_byte_tail.prepare(PAYLOAD, 2)
        assert protected(machine, fixture) == before
    else:
        # The already-loaded upper byte is left in R0 for native merging;
        # this load owns only its actual current lower byte and successor.
        machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(PAYLOAD, 2))
        expected = deepcopy(before[0]); expected['shared'][1] = fixture['data'][1]; expected['pc'] = PAYLOAD+2
        after = protected(machine, fixture)
        assert after[0] == expected and after[1:6] == before[1:6] and after[7:] == before[7:]


@pytest.mark.parametrize('changed', ('payload', 'node', 'frame', 'allocation', 'typed-packet'))
def test_bulk_prepare_apply_rechecks_live_byte_and_request_without_partial_effects(controlled_library, changed):
    machine = controlled_library
    fixture = seed_bulk(machine, pc=PAYLOAD)
    prepared = machine.nor_byte_tail.prepare(PAYLOAD, 2)
    if changed == 'payload': machine.write(fixture['current'], b'\x98')
    elif changed == 'node': machine.w32(NODE + 4, ALLOCATION + 4)
    elif changed == 'frame': machine.w32(S + 0x134, 0)
    elif changed == 'allocation': machine.write(ALLOCATION - 4, b'\xAE\x3B')
    else: prepared['record']['remaining'] = float(prepared['record']['remaining'])
    before = protected(machine, fixture)
    if changed in {'node', 'frame', 'allocation'}:
        machine.nor_byte_tail.apply(prepared)
        expected = deepcopy(before[0]); expected['shared'][1] = fixture['data'][1]; expected['pc'] = PAYLOAD+2
        after = protected(machine, fixture)
        assert after[0] == expected and after[1:6] == before[1:6] and after[7:] == before[7:]
    else:
        with pytest.raises(Trap): machine.nor_byte_tail.apply(prepared)
        assert protected(machine, fixture) == before


def test_payload_byte_change_changes_result_while_opaque_request_padding_does_not(controlled_library):
    machine = controlled_library
    fixture = seed_bulk(machine, pc=PAYLOAD)
    machine.write(fixture['queue'] + 0xE, b'\x00\xFF')
    machine.write(fixture['current'], b'\x5A')
    prepared = machine.nor_byte_tail.prepare(PAYLOAD, 2)
    machine.nor_byte_tail.apply(prepared)
    assert machine.cpu.reg(1) == 0x5A and machine.nor_byte_tail.history[-1]['result'] == 0x5A


def test_original_unlock_and_complete_odd_request_program_only_its_payload_lanes(controlled_library):
    """Original unlock/writer instructions, with explicitly synthetic queue owners."""
    machine = seed_tail(controlled_library)
    machine.flash.read_only = False
    # Execute the selected original unlock routine; no host unlock-set mutation.
    machine.cpu.set_reg(0, 0x03B84E30); machine.cpu.set_reg(14, 0x50101)
    machine.cpu.branch(0x3C901)
    until(machine, 0x50100, budget=100, quantum=20)
    assert machine.flash.unlocked == set(range(54)) and machine.board.interrupts.depth == 0
    fixture = seed_bulk(machine)
    before = machine.flash._array(ODD_TARGET - 1, fixture['count'] + 2)
    machine.cpu.branch(0x3C53F)  # Original aligned first-load and prefix formation.
    until(machine, 0x03B70346, budget=1000, quantum=20)
    expected = bytearray(before)
    for index, byte in enumerate(fixture['data']): expected[index + 1] &= byte
    assert machine.flash._array(ODD_TARGET - 1, len(expected)) == bytes(expected)
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(13) == S + 0x40
    assert machine.flash.completed_operations == 6 and machine.flash.pending is None
    assert machine.flash.mode == 'array' and machine.board.interrupts.depth == 0
    records = list(machine.nor_byte_tail.history)
    assert [r['kind'] for r in records] == [PREFIX_KIND] + [PAYLOAD_KIND] * 5
    assert [r['remaining'] for r in records] == [10, 9, 7, 5, 3, 1]
    assert [r['buffer'] for r in records] == [fixture['initial'] + i for i in (0, 1, 3, 5, 7, 9)]
    assert machine.u32(HANDLE + 0x10) == NODE and machine.u32(NODE + 4) == ALLOCATION
    assert machine.read(HANDLE + 0x1C, 2) == b'\x01\0'  # Writer return is not Q retirement.


@pytest.mark.parametrize('field,value', (('remaining', True), ('program_mode', 2),
                                         ('operand', float(ALLOCATION+0x19))))
def test_retired_bulk_journal_requires_typed_writer_scalars(controlled_library, field, value):
    machine = controlled_library
    seed_bulk(machine, pc=PAYLOAD)
    machine.nor_byte_tail.apply(machine.nor_byte_tail.prepare(PAYLOAD, 2))
    record = dict(machine.nor_byte_tail.history[-1]); record[field] = value
    machine.nor_byte_tail.history = deque((record,), maxlen=32)
    before = deepcopy(machine.nor_byte_tail.summary())
    with pytest.raises(ValueError): machine.nor_byte_tail.validate_state()
    assert machine.nor_byte_tail.summary() == before


def test_public_run_preserves_pending_semantics_and_refuses_pending_archive(controlled_library, tmp_path):
    machine = controlled_library
    fixture = seed_bulk(machine)
    before = architecture(machine)
    machine.cpu.run(1)
    assert machine.pending and machine.pending[0] == 'nor_byte_tail'
    assert architecture(machine) == before and machine.nor_byte_tail.calls == 0
    with pytest.raises(ValueError): save_state(machine, tmp_path / 'pending-packed.ppst')
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert machine.cpu.reg(15) == PREFIX + 2 and machine.cpu.reg(1) == 0
    assert machine.nor_byte_tail.calls == 1 and machine.pending is None
    assert machine.u32(S + 0x24) == fixture['initial']


def test_prepared_host_cache_is_rebuilt_on_archive_and_retired_bulk_owners_are_not_reopened(
        controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    fixture = seed_bulk(machine, pc=PAYLOAD)
    machine.nor_byte_tail.prepare(PAYLOAD, 2)
    path = tmp_path / 'before-packed.ppst'; save_state(machine, path)
    clone = load_state(machine, path)
    assert clone.nor_byte_tail.firmware is None
    clone.nor_byte_tail.apply(clone.nor_byte_tail.prepare(PAYLOAD, 2))
    record = dict(clone.nor_byte_tail.history[-1])
    clone.nor_byte_tail.calls = 40
    clone.nor_byte_tail.history = deque((dict(record) for _ in range(32)), maxlen=32)
    clone.write(S, bytes(0x224)); clone.w32(0x2D30, 0)
    clone.write(ALLOCATION - 4, bytes(4)); clone.write(NODE - 4, bytes(4))
    def forbidden(*args): pytest.fail('retired byte-lane record reread expired ownership')
    with monkeypatch.context() as patch:
        patch.setattr(clone, 'read', forbidden)
        clone.nor_byte_tail.validate_state()
    retired = tmp_path / 'retired-packed.ppst'; save_state(clone, retired)
    restored = load_state(clone, retired)
    assert restored.nor_byte_tail.summary() == clone.nor_byte_tail.summary()


def test_v1_discard_only_policy_rejects_before_machine_adoption(controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    fixture = seed_bulk(machine)
    path = tmp_path / 'v1-packed.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(lanes, 'POLICY', 'ot756-count1-nor-tail-discarded-ldrh-zero-v1')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('old lane policy reached machine construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    before = protected(machine, fixture)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine, fixture) == before
