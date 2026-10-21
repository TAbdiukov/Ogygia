"""Owned empty directory prefix; synthetic fixtures do not prove native boot."""
from collections import deque
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import directory_prefix
from ot756 import rom_library as library_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_rom_library import assert_success_preserves_call_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import (
    architectural_state, controlled_library, enter, seed_table_pool,
)  # noqa: F401


STACK, OWNER, RECORD, OUTER = 0x39E00, 0x0315FB50, 0x031609A0, 0x030072E8
CALLER, DEFAULT_DESTINATION, DEFAULT_SOURCE = 0x15D26, 0x0300E4B4, 0x0304F4A0


def seed_prefix(machine, destination=DEFAULT_DESTINATION, source=DEFAULT_SOURCE,
                sp=STACK, entries=3, outer=OUTER):
    """Seed explicit ownership metadata, without executing an allocator or scan."""
    site = enter(machine, 'copy8', destination=destination, source=source, count=0)
    machine.cpu.set_reg(13, sp)
    machine.cpu.set_reg(14, CALLER + 5)
    for reg, value in ((4, 0), (5, destination), (6, OWNER), (7, 0)):
        machine.cpu.set_reg(reg, value)
    allocations = (seed_table_pool(machine, destination), seed_table_pool(machine, source))
    for allocation, byte in zip(allocations, (b'D', b'S')):
        machine.write(allocation['table'], byte * allocation['capacity'])
    machine.write(sp, b'\xA5' * 0x90)
    machine.write(OWNER, b'\x5A' * 0x90)
    machine.write(RECORD, b'\x6B' * 0x5C)
    machine.write(outer, b'\x7C' * 0x30)
    machine.w32(OWNER + 8, 0x03B83F1C)
    machine.write(RECORD + 0x1A, entries.to_bytes(2, 'little'))
    for offset, value in ((0x50, destination), (0x54, source), (0x6C, OWNER + 0x70),
                          (0x74, outer + 0x14), (0x78, outer + 0x2C),
                          (0x88, outer), (0x8C, 0x03B2D8BD)):
        machine.w32(sp + offset, value)
    return dict(site=site, sp=sp, outer=outer, allocations=allocations)


def protected(machine, fixture):
    allocations = fixture['allocations']
    return (architectural_state(machine), machine.read(fixture['sp'], 0x90),
            machine.read(OWNER, 0x90), machine.read(RECORD, 0x5C),
            machine.read(fixture['outer'], 0x30),
            tuple((machine.read(a['table'] - 4, a['capacity'] + 8),
                   machine.read(a['descriptor'], 0x14)) for a in allocations),
            deepcopy(machine.rom_library.summary()), machine.flash.snapshot(),
            machine.device_transaction)


@pytest.mark.parametrize('destination,source,entries,sp', (
    (DEFAULT_DESTINATION, DEFAULT_SOURCE, 3, STACK),
    (0x0300D170, 0x030412D0, 2, 0x03158CE8),  # Other fitting native classes11/22.
    (0x0300F43C, 0x0305E4A8, 4, STACK),       # Other fitting native classes13/24.
))
def test_owned_zero_prefix_reads_metadata_only_and_preserves_all_payload_and_cpu_banks(
        controlled_library, monkeypatch, destination, source, entries, sp):
    machine = controlled_library
    fixture = seed_prefix(machine, destination, source, sp, entries)
    assert directory_prefix.CALLER == CALLER
    before = protected(machine, fixture)
    reads = []
    original_read = machine.read
    def metadata_only(address, size):
        assert size > 0, 'zero-length payload reads are not transactions'
        for allocation in fixture['allocations']:
            start, end = allocation['table'], allocation['table'] + allocation['capacity']
            assert not address < end or not start < address + size, 'zero prefix read allocation payload'
        reads.append((address, size))
        return original_read(address, size)
    def forbidden(*args, **kwargs):
        pytest.fail('zero prefix performed payload/cache/NOR work')
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', metadata_only)
        patch.setattr(machine.memory, 'write', forbidden)
        patch.setattr(machine.memory, 'write_code', forbidden)
        patch.setattr(machine.uc, 'ctl_remove_cache', forbidden)
        patch.setattr(machine.flash, 'read', forbidden)
        patch.setattr(machine.flash, 'write', forbidden)
        prepared = machine.rom_library.prepare(fixture['site'], 2)
        assert prepared['caller'] == CALLER and prepared['count'] == prepared['size'] == 0
        assert architectural_state(machine) == before[0]
        machine.rom_library.apply(prepared)
    after = protected(machine, fixture)
    expected = deepcopy(before[0]); expected['shared'][0] = 0; expected['pc'] = CALLER + 4
    assert after[0] == expected and after[1:6] == before[1:6]
    assert after[7:] == before[7:]
    assert machine.rom_library.calls == 1 and machine.rom_library.bytes_written == 0
    assert machine.rom_library.history[-1] == dict(operation='copy8', destination=destination,
        source=source, count=0, size=0, caller=CALLER, return_address=CALLER + 4, status=0)
    assert reads
    machine.rom_library.validate_state()


@pytest.mark.parametrize('changed', (
    'source-freed', 'destination-freed', 'class-owner', 'pool-end', 'header-tag',
    'source-trailer', 'used-zero', 'source-too-small', 'destination-too-small',
    'same-allocation', 'r7', 'destination-register', 'owner-register',
    'frame-source', 'output-pointer', 'caller-return', 'profile',
    'frame-in-payload', 'output-in-payload', 'wrong-mode', 'copied-body',
    'caller-body', 'caller-veneer', 'unknown-zero-caller',
))
def test_zero_prefix_needs_thumb_abi_but_no_directory_or_allocator_context(controlled_library, changed):
    machine = controlled_library
    if changed == 'same-allocation':
        fixture = seed_prefix(machine, destination=DEFAULT_SOURCE)
    elif changed == 'source-too-small':
        fixture = seed_prefix(machine, source=0x0303F2CC)  # Valid class21, only8192 bytes.
    elif changed == 'frame-in-payload':
        fixture = seed_prefix(machine, sp=DEFAULT_DESTINATION + 0x40)
    elif changed == 'output-in-payload':
        fixture = seed_prefix(machine, outer=DEFAULT_DESTINATION + 0x30)
    else:
        fixture = seed_prefix(machine)
    destination, source = fixture['allocations']
    if changed in ('source-freed', 'destination-freed'):
        allocation = source if changed == 'source-freed' else destination
        machine.write(allocation['table'] - 4, b'\0\0')
    elif changed == 'class-owner': machine.w32(0x03169DA0 + source['index'] * 4, source['descriptor'] + 20)
    elif changed == 'pool-end': machine.w32(0x03169D9C, 0x0312EEA4)
    elif changed == 'header-tag': machine.write(destination['table'] - 4, b'\x01\0')
    elif changed == 'source-trailer': machine.write(source['table'] + source['capacity'] + 2, b'\0\0')
    elif changed == 'used-zero': machine.write(destination['descriptor'] + 1, b'\0')
    elif changed == 'destination-too-small': machine.write(RECORD + 0x1A, (4).to_bytes(2, 'little'))
    elif changed == 'r7': machine.cpu.set_reg(7, 1)
    elif changed == 'destination-register': machine.cpu.set_reg(5, DEFAULT_DESTINATION + 4)
    elif changed == 'owner-register': machine.cpu.set_reg(6, OWNER + 4)
    elif changed == 'frame-source': machine.w32(fixture['sp'] + 0x54, DEFAULT_SOURCE + 4)
    elif changed == 'output-pointer': machine.w32(fixture['sp'] + 0x78, OUTER + 0x28)
    elif changed == 'caller-return': machine.w32(fixture['sp'] + 0x8C, 0x03B2D8B9)
    elif changed == 'profile': machine.w32(OWNER + 8, 0x03B83F20)
    elif changed == 'wrong-mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed in ('copied-body', 'caller-body', 'caller-veneer'):
        address = {'copied-body': 0x15BA0, 'caller-body': 0x03B2D6B0,
                   'caller-veneer': 0x03B6B0EC}[changed]
        machine.memory.write_code(address, b'\0\0')
    elif changed == 'unknown-zero-caller': machine.cpu.set_reg(14, CALLER + 7)
    before = protected(machine, fixture)
    if changed=='wrong-mode':
        with pytest.raises(Trap):machine.rom_library.prepare(fixture['site'],2)
        assert protected(machine,fixture)==before
    else:
        assert_success_preserves_call_state(machine,fixture['site'])
        after=protected(machine,fixture)
        assert after[1:6]==before[1:6] and after[7:]==before[7:]
        assert machine.rom_library.bytes_written==0


def test_foreign_mmio_lease_rejects_before_directory_metadata_reads(controlled_library, monkeypatch):
    machine = controlled_library
    fixture = seed_prefix(machine)
    machine.device_transaction = (machine.board.timers, 0x0600D01C, 0x0600D01E)
    before = protected(machine, fixture)
    original = machine.read
    def no_owned_data_read(address, size):
        assert not (OWNER <= address < OWNER + 0x90 or RECORD <= address < RECORD + 0x5C
                    or fixture['sp'] <= address < fixture['sp'] + 0x90)
        return original(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(machine, 'read', no_owned_data_read)
        with pytest.raises(Trap, match='transaction'):
            machine.rom_library.prepare(fixture['site'], 2)
    assert protected(machine, fixture) == before


@pytest.mark.parametrize('changed', ('source-freed', 'destination-freed', 'frame', 'cpu'))
def test_zero_completion_rechecks_cpu_but_not_unused_application_metadata(controlled_library, changed):
    machine = controlled_library
    fixture = seed_prefix(machine)
    prepared = machine.rom_library.prepare(fixture['site'], 2)
    if changed in ('source-freed', 'destination-freed'):
        allocation = fixture['allocations'][changed == 'source-freed']
        machine.write(allocation['table'] - 4, b'\0\0')
    elif changed == 'frame': machine.w32(fixture['sp'] + 0x50, DEFAULT_DESTINATION + 4)
    else: machine.cpu.set_reg(7, 1)
    before = protected(machine, fixture)
    if changed=='cpu':
        with pytest.raises(Trap):machine.rom_library.apply(prepared)
        assert protected(machine,fixture)==before
    else:
        machine.rom_library.apply(prepared)
        after=protected(machine,fixture)
        assert after[1:6]==before[1:6] and after[7:]==before[7:]
        assert machine.rom_library.bytes_written==0


def test_original_zero_prefix_bl_reaches_its_real_return_before_source_free(controlled_library):
    """Controlled copied fragment only; allocation/free and native boot unproved."""
    machine = controlled_library
    fixture = seed_prefix(machine)
    before = protected(machine, fixture)
    machine.cpu.branch(0x15D1B)  # Original MOVS/MULS/load/BL computes this zero prefix.
    def boundary(uc, pc, width, data):
        machine.pending = ('stop', 'CONTROLLED_DIRECTORY_PREFIX_RETURN')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, boundary, begin=CALLER + 4, end=CALLER + 4)
    try:
        assert machine.run(10, quantum=50) == 'CONTROLLED_DIRECTORY_PREFIX_RETURN'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(15) == CALLER + 4 and machine.cpu.reg(14) == CALLER + 5
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(4) == machine.cpu.reg(7) == 0
    assert machine.cpu.reg(5) == DEFAULT_DESTINATION and machine.cpu.reg(6) == OWNER
    assert machine.cpu.reg(13) == fixture['sp']
    after = protected(machine, fixture)
    assert after[1:6] == before[1:6]
    assert machine.rom_library.calls == 1 and machine.rom_library.bytes_written == 0
    assert machine.rom_library.history[-1]['caller'] == CALLER
    assert after[7].pop('elapsed_ticks') > before[7].pop('elapsed_ticks')
    assert after[7] == before[7] and machine.device_transaction is None


@pytest.mark.parametrize('field,value', (
    ('caller', CALLER + 4), ('destination', DEFAULT_DESTINATION + 1),
    ('source', 0x06000000), ('status', False), ('count', 0.0), ('return_address', CALLER + 8),
))
def test_retired_zero_prefix_validates_generic_scalars_without_pointer_or_context_reads(
        controlled_library, monkeypatch, field, value):
    machine = controlled_library
    fixture = seed_prefix(machine)
    machine.rom_library.apply(machine.rom_library.prepare(fixture['site'], 2))
    record = dict(machine.rom_library.history[-1]); record[field] = value
    machine.rom_library.history = deque((record,), maxlen=32)
    def forbidden(*args): pytest.fail('retired prefix history read live guest memory')
    monkeypatch.setattr(machine, 'read', forbidden)
    if field in ('destination','source'):
        machine.rom_library.validate_state()  # Zero extents never dereference either pointer.
    else:
        with pytest.raises(ValueError):machine.rom_library.validate_state()


def test_prefix_state_restores_live_boundary_then_allows_retired_memory_reuse(controlled_library, tmp_path):
    machine = controlled_library
    fixture = seed_prefix(machine)
    before = protected(machine, fixture)
    live = tmp_path / 'live-prefix.ppst'; save_state(machine, live)
    restored = load_state(machine, live)
    assert protected(restored, fixture) == before
    restored.rom_library.apply(restored.rom_library.prepare(fixture['site'], 2))
    # Only the no-op import's scalar record survives; all these leases retired.
    restored.write(fixture['sp'], b'\xCC' * 0x90)
    restored.write(OWNER, b'\xDD' * 0x90)
    restored.write(RECORD, b'\xEE' * 0x5C)
    for allocation in fixture['allocations']:
        restored.write(allocation['table'] - 4, b'\0\0')
    restored.rom_library.validate_state()
    retired = tmp_path / 'retired-prefix.ppst'; save_state(restored, retired)
    loaded = load_state(restored, retired)
    assert loaded.rom_library.summary() == restored.rom_library.summary()
    loaded.rom_library.validate_state()


def test_prior_memory_policy_is_rejected_before_replacement_construction(
        controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    fixture = seed_prefix(machine)
    before = protected(machine, fixture)
    path = tmp_path / 'declared-v7.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(library_module, 'POLICY', 'ot756-memory-imports-owned-copied-data-v7')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('incompatible prefix policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine, fixture) == before


def test_existing_positive_copy_does_not_require_the_new_zero_prefix_owner(controlled_library):
    machine = controlled_library
    fixture = seed_prefix(machine)
    machine.write(OWNER + 8, bytes(4))
    machine.cpu.set_reg(2, 3)
    prepared = machine.rom_library.prepare(fixture['site'], 2)
    assert prepared['size'] == prepared['count'] == 3
    machine.rom_library.apply(prepared)
    assert machine.read(DEFAULT_DESTINATION, 3) == b'S' * 3
    assert machine.rom_library.bytes_written == 3
