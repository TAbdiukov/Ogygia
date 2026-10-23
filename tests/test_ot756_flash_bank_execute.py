"""Protected-bank permissions and bus repair; controlled calls are not boot."""
from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace
import zipfile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import flash_execute as execute_module
from ot756 import state as state_module
from ot756.flash import BASE, BANK_SIZE, VOLUME_END
from ot756.battery_factory import ROW1_HIGH
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import architectural_state, controlled_library  # noqa: F401
from test_ot756_flash_execute import RETURN, STACK, enter, until


START, END, SIZE = 0x02EC0000, 0x03000000, 0x140000
ENTRY = 0x02EFA6FC
BRIDGES = ((0x02ED1B4C, 0x03B7BF28), (0x02ED1B5C, 0x03B7BF04))
MODES = (0x10, 0x11, 0x12, 0x13, 0x17, 0x1B, 0x1F)


def bank_bytes(machine):
    return bytes(machine.uc.mem_read(START, SIZE))


def protected(machine):
    return (architectural_state(machine), machine.flash.snapshot(), bank_bytes(machine),
            bytes(machine.uc.mem_read(END, 16)), machine.device_transaction)


def bus_bytes(machine):
    return (machine.flash.snapshot(), bank_bytes(machine),
            bytes(machine.uc.mem_read(END, 16)), machine.device_transaction)


def guard(machine, address, width, cpsr):
    """Permission-unit call only; canonical data is not claimed to be code."""
    machine.pending = None
    machine.cpu.set_reg(15, address & ~1)
    machine.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
    before = protected(machine)
    machine.flash_execute._fetch(machine.uc, address, width, None)
    assert protected(machine) == before


def archive_members(machine, tmp_path):
    path = tmp_path / 'bank-valid.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def write_archive(tmp_path, members):
    path = tmp_path / 'bank-invalid.ppst'
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def test_exact_contiguous_bank_uses_existing_protected_backing(controlled_library):
    machine = controlled_library
    assert (execute_module.EXEC_BASE, execute_module.EXEC_END, execute_module.EXEC_SIZE) == (START, END, SIZE)
    assert START == VOLUME_END and END == BASE + BANK_SIZE
    regions = [r for r in machine.memory.descriptors if r.base < END and START < r.base + r.size]
    assert len(regions) == 1
    assert (regions[0].base, regions[0].size, regions[0].permissions, regions[0].name) == (
        START, SIZE, 'rwx', execute_module.NAME)
    assert bank_bytes(machine) == machine.firmware.data[0x6C0000:0x800000]
    assert machine.flash_execute.handles(START) and machine.flash_execute.handles(END - 1)
    assert not machine.flash_execute.handles(START - 1) and not machine.flash_execute.handles(END)
    assert len(execute_module.PAGES) == 320  # Evidence catalog, not 320 separate mappings/hooks.
    assert state_module.configuration(machine)['flash_execute_policy'] == execute_module.POLICY
    json.dumps(machine.flash_execute.summary())


@pytest.mark.parametrize('mode', MODES)
def test_normal_arm7_modes_admit_canonical_bytes_without_function_isa_whitelist(controlled_library, mode):
    machine = controlled_library
    # Admission is a memory permission claim only. None of these unit calls
    # executes a literal or claims that ARM decoding of Thumb bytes is sensible.
    for address, width, thumb in ((ENTRY, 2, True), (ENTRY, 4, False),
                                  (0x02EF2F6C, 2, True), (0x02EF2F6C, 4, False),
                                  (START, 2, True), (END - 2, 2, True)):
        guard(machine, address, width, mode | (0x20 if thumb else 0))
        assert machine.pending is None


@pytest.mark.parametrize('address,width,cpsr', (
    (START - 2, 2, 0x33), (END, 2, 0x33), (END - 2, 4, 0x33),
    (ENTRY + 1, 2, 0x33), (ENTRY, 1, 0x33),
    (ENTRY + 2, 4, 0x13), (ENTRY, 2, 0x13),
))
def test_bank_bounds_alignment_and_architectural_width_remain_strict(controlled_library, address, width, cpsr):
    machine = controlled_library
    guard(machine, address, width, cpsr)
    assert machine.pending and machine.pending[0] == 'trap'


def test_previously_unlisted_original_push_executes_without_host_patch(controlled_library):
    machine = controlled_library
    address = 0x02EC0034
    opcode = int.from_bytes(machine.read(address, 2), 'little')
    assert opcode & 0xFE00 == 0xB400
    registers = [r for r in range(8) if opcode & (1 << r)] + ([14] if opcode & 0x100 else [])
    values = {r: 0x11110000 + r for r in range(8)}
    enter(machine, b'\x18\x47', tuple(values.items()) + ((3, address | 1),))
    # BX uses r3 itself, so the original PUSH must save that actual value too.
    values[3] = address | 1
    values[14] = RETURN | 1
    before = bank_bytes(machine), machine.flash.snapshot()
    until(machine, address + 2)
    count = len(registers) * 4
    assert machine.cpu.reg(13) == STACK - count
    assert machine.read(STACK - count, count) == b''.join(values[r].to_bytes(4, 'little') for r in registers)
    assert bank_bytes(machine) == before[0] and machine.flash.completed_operations == 0
    after = machine.flash.snapshot()
    assert after.pop('elapsed_ticks') > before[1].pop('elapsed_ticks')
    assert after == before[1] and machine.device_transaction is None


def test_original_8001_push_then_local_reservation_are_distinct_steps(controlled_library):
    """Manual prologue only, stopped before its first initializer BL."""
    machine = controlled_library
    enter(machine, b'\x18\x47', ((3, ENTRY | 1), (4, 0x44444444), (7, 0x77777777)))
    before = bank_bytes(machine)
    until(machine, ENTRY + 2)
    assert machine.cpu.reg(13) == STACK - 0xC
    assert machine.read(STACK - 0xC, 0xC) == b''.join(
        value.to_bytes(4, 'little') for value in (0x44444444, 0x77777777, RETURN | 1))
    until(machine, ENTRY + 4)
    assert machine.cpu.reg(13) == STACK - 0x20
    assert machine.cpu.reg(14) == RETURN | 1 and machine.rom_library.calls == 0
    assert bank_bytes(machine) == before and machine.device_transaction is None


@pytest.mark.parametrize('veneer,callee', BRIDGES)
def test_original_8001_bridges_reach_real_callee_before_its_body(controlled_library, veneer, callee):
    machine = controlled_library
    enter(machine, b'\x18\x47', ((0, 0x1234), (3, veneer | 1), (12, 0xCAFE)))
    before = architectural_state(machine), bank_bytes(machine), machine.flash.snapshot()
    seen = []
    def record(uc, pc, width, data):
        if pc in (veneer, veneer + 4, veneer + 8, callee) and machine.pending is None:
            seen.append((pc, width, machine.cpu.cpsr & 0x3F))
    hook = machine.uc.hook_add(UC_HOOK_CODE, record)
    try:
        until(machine, callee)
    finally:
        machine.uc.hook_del(hook)
    assert seen == [(veneer, 2, 0x33), (veneer + 4, 4, 0x13),
                    (veneer + 8, 4, 0x13), (callee, 2, 0x33)]
    expected = deepcopy(before[0])
    for mode, bank in expected['banks'].items():
        if int(mode) != 0x11:
            bank['registers'][4] = callee | 1
    expected['pc'] = callee
    assert architectural_state(machine) == expected
    assert machine.cpu.reg(13) == STACK and machine.cpu.reg(14) == RETURN | 1
    assert machine.rom_library.calls == 0 and bank_bytes(machine) == before[1]
    after = machine.flash.snapshot()
    assert after.pop('elapsed_ticks') > before[2].pop('elapsed_ticks')
    assert after == before[2] and machine.device_transaction is None


@pytest.mark.parametrize('finish', ('normal', 'stop', 'exception'))
def test_top_crossing_store_restores_main_ram_and_nor_in_public_cpu_finally(
        controlled_library, monkeypatch, finish):
    machine = controlled_library
    address = END - 2
    machine.write(END, b'RAM-unchanged!!!')
    enter(machine, b'\x08\x60\x70\x47', ((0, 0x004000FF), (1, address)))
    before = bus_bytes(machine)
    original = machine.flash_execute._write
    seen = []
    def post_store(*args):
        original(*args)
        seen.append(True)
        if finish == 'exception':
            raise RuntimeError('controlled cross-boundary observer failure')
        if finish == 'stop':
            machine.uc.emu_stop()
    monkeypatch.setattr(machine.flash_execute, '_write', post_store)
    if finish == 'exception':
        with pytest.raises(RuntimeError, match='controlled cross-boundary'):
            machine.cpu.run(1)
    else:
        machine.cpu.run(1)
    assert seen and machine.pending and machine.pending[0] == 'trap'
    assert bus_bytes(machine) == before
    machine.flash_execute.assert_clean()


def test_top_crossing_store_preserves_identical_shaped_foreign_lease(controlled_library):
    machine = controlled_library
    address = END - 2
    machine.write(END, b'RAM-unchanged!!!')
    enter(machine, b'\x08\x60', ((0, 0xDEADBEEF), (1, address)))
    foreign = (machine.flash, address, address + 4)
    machine.device_transaction = foreign
    before = bus_bytes(machine)
    machine.cpu.run(1)
    assert machine.pending and machine.pending[0] == 'trap'
    assert machine.device_transaction is foreign and bus_bytes(machine) == before
    machine.flash_execute.assert_clean()


def test_pending_top_boundary_rollback_cannot_be_saved(controlled_library, monkeypatch, tmp_path):
    machine = controlled_library
    enter(machine, b'\x08\x60', ((0, 0xDEADBEEF), (1, END - 2)))
    original = machine.flash_execute._write
    seen = []
    def post_store(*args):
        original(*args)
        with pytest.raises(ValueError):
            save_state(machine, tmp_path / 'dirty.ppst')
        seen.append(True)
    monkeypatch.setattr(machine.flash_execute, '_write', post_store)
    before = bus_bytes(machine)
    machine.cpu.run(1)
    assert seen and bus_bytes(machine) == before
    assert not (tmp_path / 'dirty.ppst').exists()
    machine.flash_execute.assert_clean()


def test_wholly_main_ram_store_does_not_become_a_nor_command(controlled_library):
    machine = controlled_library
    enter(machine, b'\x08\x60\x70\x47', ((0, 0x123400FF), (1, END)))
    before = bank_bytes(machine), machine.flash.snapshot()
    until(machine, RETURN + 2)
    assert machine.u32(END) == 0x123400FF and bank_bytes(machine) == before[0]
    after = machine.flash.snapshot()
    assert after.pop('elapsed_ticks') > before[1].pop('elapsed_ticks')
    assert after == before[1] and machine.device_transaction is None
    machine.flash_execute.assert_clean()


@pytest.mark.parametrize('target', (ENTRY, ROW1_HIGH), ids=('original-code', 'factory-overlay'))
def test_rejected_foreign_owner_store_repairs_from_pinned_original_image(controlled_library, target):
    machine = controlled_library
    enter(machine, b'\x08\x80', ((0, 0xFF), (1, target)))
    old_flash = machine.flash
    before = bank_bytes(machine), old_flash.snapshot()
    foreign = SimpleNamespace(_baseline=b'\xCC' * BANK_SIZE)
    machine.flash = foreign
    machine.cpu.run(1)
    assert machine.pending and machine.pending[0] == 'trap'
    assert machine.flash is foreign
    assert (bank_bytes(machine), old_flash.snapshot()) == before
    machine.flash_execute.assert_clean()


def test_current_previously_unlisted_opcode_tamper_stops_before_retirement(controlled_library):
    machine = controlled_library
    machine.memory.write_code(ENTRY, b'\0\0')
    machine.cpu.branch(ENTRY | 1)
    before = protected(machine)
    machine.cpu.run(1)
    assert machine.pending and machine.pending[0] == 'trap'
    assert protected(machine) == before


def test_v4_permission_policy_rejects_before_replacement_construction(controlled_library, tmp_path, monkeypatch):
    machine = controlled_library
    before = protected(machine)
    with monkeypatch.context() as patch:
        patch.setattr(execute_module, 'POLICY',
                      'ot756-protected-nor-worker4002-interworking-idle-array-retry-v4')
        path = tmp_path / 'v4.ppst'
        save_state(machine, path)
    def forbidden(*args):
        pytest.fail('old permission policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    with pytest.raises(ValueError):
        load_state(machine, path)
    assert protected(machine) == before


@pytest.mark.parametrize('address', (ENTRY, 0x02EFAF60, END - 1))
def test_forged_code_pool_and_far_tail_bytes_reject_before_adoption(controlled_library, tmp_path, address):
    machine = controlled_library
    before = protected(machine)
    members = archive_members(machine, tmp_path)
    manifest = json.loads(members['manifest.json'])
    region = next(r for r in manifest['memory'] if r['base'] <= address < r['base'] + r['size'])
    blob = region['blob']
    content = bytearray(members[blob])
    content[address - region['base']] ^= 1
    members[blob] = bytes(content)
    manifest['blobs'][blob]['sha256'] = hashlib.sha256(content).hexdigest()
    members['manifest.json'] = json.dumps(manifest).encode()
    with pytest.raises(ValueError):
        load_state(machine, write_archive(tmp_path, members))
    assert protected(machine) == before


@pytest.mark.parametrize('corruption', ('missing', 'size', 'permissions'))
def test_bank_mapping_forgeries_cannot_replace_live_machine(controlled_library, tmp_path, corruption):
    machine = controlled_library
    before = protected(machine)
    members = archive_members(machine, tmp_path)
    manifest = json.loads(members['manifest.json'])
    region = next(r for r in manifest['memory'] if r['base'] == START)
    if corruption == 'missing':
        manifest['memory'].remove(region)
    elif corruption == 'size':
        region['size'] -= 0x1000
    else:
        region['permissions'] = 'rx'
    members['manifest.json'] = json.dumps(manifest).encode()
    with pytest.raises(ValueError):
        load_state(machine, write_archive(tmp_path, members))
    assert protected(machine) == before


def test_arm_bridge_archive_rebinds_then_executes_original_interworking(controlled_library, tmp_path):
    machine = controlled_library
    veneer, callee = BRIDGES[0]
    enter(machine, b'\x18\x47', ((0, 0x1234), (3, veneer | 1)))
    until(machine, veneer + 4)
    assert machine.cpu.cpsr & 0x3F == 0x13
    path = tmp_path / 'bank-arm.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == protected(machine)
    assert restored.flash_execute.machine is restored
    until(restored, callee)
    assert restored.cpu.reg(0) == 0x1234 and restored.cpu.reg(13) == STACK
    assert restored.cpu.reg(12) == callee | 1 and restored.rom_library.calls == 0
    restored.flash_execute.assert_clean()
