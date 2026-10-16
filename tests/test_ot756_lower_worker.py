"""Protected C000 code permissions and controlled interworking, never a boot fixture."""
import hashlib
import json
import zipfile

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import flash_execute as execute_module
from ot756 import state as state_module
from ot756.flash import BASE
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_flash_execute import (
    CODE_RANGES as ORIGINAL_CONSTRUCTOR_BODIES, RAM, RETURN, STACK,
    enter, protected, raw_pages, until,
)


PAGES = tuple(range(0x02EC0000, 0x03000000, 0x1000))
# These original veneers enter ARM only for LDR ip / BX ip. Their following
# target words are data, even though the backend must back the complete page.
STUB_VENEERS = ((0x02EF303C, 0x03B7BEEC), (0x02EF304C, 0x03B7CF74),
                (0x02ED1AF4, 0x03B7DC94))
ARM_ENTRY = 0x02EF3040
VENEERS = (0x02ED1A34, 0x02ED1A64, 0x02ED1A84, 0x02ED1A94, 0x02ED1AA4,
           0x02ED1AD4, 0x02ED1AE4, 0x02ED1AF4, 0x02ED1BAC, 0x02ED1CB4,
           0x02ED1D5C, 0x02EF2FFC, 0x02EF300C, 0x02EF302C, 0x02EF303C,
           0x02EF304C, 0x02EF305C, 0x02EF306C, 0x02EF307C, 0x02EF308C, 0x02EF309C)
WORKER_BODIES = (
    (0x02EEE994, 0x02EEE9B2), (0x02EEE9B2, 0x02EEEA28),
    (0x02EEEA28, 0x02EEEA4C), (0x02EEEA4C, 0x02EEEA88),
    (0x02EEEA88, 0x02EEEAF2), (0x02EEEB62, 0x02EEEB88),
    (0x02EEEB88, 0x02EEEBE6), (0x02EEF306, 0x02EEF310),
    (0x02EEF310, 0x02EEF350), (0x02EEF350, 0x02EEF378),
    (0x02EEF39A, 0x02EEF3BC), (0x02EEF3C2, 0x02EEF3EE),
    (0x02EEF484, 0x02EEF4A2), (0x02EEF4A2, 0x02EEF534),
    (0x02EEF534, 0x02EEF57E), (0x02EEF5B4, 0x02EEF5E8),
    (0x02EEF61A, 0x02EEF65A), (0x02EEF65A, 0x02EEF698),
    (0x02EEF76A, 0x02EEF79E), (0x02EEFADC, 0x02EEFAE8),
    (0x02EEFB3C, 0x02EEFB56), (0x02EEFB56, 0x02EEFB6C),
    (0x02EEFB6C, 0x02EEFB86), (0x02EEFDEC, 0x02EEFE00),
    (0x02EEFE24, 0x02EEFE46), (0x02EF33EC, 0x02EF33F0),
    (0x02EF33F0, 0x02EF33F2), (0x02EF33F4, 0x02EF33F6),
)
# Independently decoded sequential startup additions do not expand C000's ABI.
STARTUP_BODIES = (
    (0x02ED4B1C, 0x02ED4B4A), (0x02ED6D28, 0x02ED6D56),
    (0x02ED88F8, 0x02ED8920), (0x02EDC8D0, 0x02EDC8FE),
    (0x02EDD17E, 0x02EDD1A2), (0x02EE4856, 0x02EE48B4),
    (0x02EE49C8, 0x02EE49D4), (0x02EE5226, 0x02EE522C),
    (0x02EE5230, 0x02EE5240), (0x02EE6234, 0x02EE6266),
)
STARTUP_VENEERS = (0x02EEB744, 0x02EEB754, 0x02EEB764, 0x02EEB894)
# Actual task4002's initial services and receive/wait loop, independently
# bounded from its later callback/message payload implementations.
WORKER4002_BODIES = (
    (0x02EC06EC, 0x02EC06F4), (0x02EC09D0, 0x02EC0AA2),
    (0x02EC0AA2, 0x02EC0AFC), (0x02EC0AFC, 0x02EC0B5A),
    (0x02EC0B70, 0x02EC0BA2), (0x02ED2198, 0x02ED21D4),
    (0x02ED3190, 0x02ED31BC), (0x02ED320C, 0x02ED3232),
    (0x02EE67DE, 0x02EE680E), (0x02EE69D4, 0x02EE6A02),
)
WORKER4002_VENEERS = (0x02ED1A44, 0x02ED1A54, 0x02ED1A74, 0x02ED1AB4,
                      0x02ED1AC4, 0x02ED1C4C, 0x02EEBCA4, 0x02EEBCB4)


def arm_enter(machine, *, command=False):
    """Synthetic caller only; the eventual veneer, callee and return are native."""
    instructions = bytes.fromhex('b000c1e1002091e513ff2fe1') if command else bytes.fromhex('13ff2fe1')
    machine.memory.write_code(RAM, instructions)  # STRH; LDR; BX r3, or BX r3.
    machine.memory.write_code(RETURN, b'\xA5\x24\xFE\xE7')
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000013)
    for register, value in ((0, 0xFF), (1, ARM_ENTRY), (2, 0xDEADBEEF),
                            (3, ARM_ENTRY), (7, 0x12345678), (13, STACK), (14, RETURN | 1)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(RAM)


def guard(machine, address, width, cpsr):
    """Guard-unit call: no guest instruction or permission change occurs here."""
    machine.pending = None
    machine.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(15, address & ~1)
    # Unicorn's PC write applies interworking state; this guard unit needs the
    # explicitly requested CPSR, including deliberately mismatched states.
    machine.uc.reg_write(UC_ARM_REG_CPSR, cpsr)
    before = protected(machine)
    machine.flash_execute._fetch(machine.uc, address, width, None)
    assert protected(machine) == before


def test_binary_task_record_and_profile_match_the_bounded_worker_mapping(controlled_library):
    machine = controlled_library
    assert tuple(execute_module.PAGES) == PAGES
    assert [machine.u32(0x03B83CE4 + n * 4) for n in range(3)] == [0x02EEF535, 0xC000, 0xC]
    assert machine.u32(0x03B84B80) == 0x03B848CC
    assert machine.read(0x03B84B7D, 1) == b'\x2A'
    assert [machine.u32(0x03B84A6C + n * 4) for n in range(4)] == [
        0xC000, 0xFA0, 0x031553B8, 0x21]
    assert 0x031553B8 + 0xFA0 == 0x03156358
    for page, data in zip(PAGES, raw_pages(machine)):
        assert data == machine.firmware.data[page - BASE:page - BASE + 0x1000]
    assert state_module.configuration(machine)['flash_execute_policy'] == execute_module.POLICY
    json.dumps(machine.flash_execute.summary())


def test_binary_interval_catalog_preserves_veneer_bytes_without_limiting_bank_permissions(controlled_library):
    machine = controlled_library
    veneers = tuple(sorted(VENEERS + STARTUP_VENEERS + WORKER4002_VENEERS))
    assert tuple(execute_module.CODE_RANGES) == tuple(sorted(
        ORIGINAL_CONSTRUCTOR_BODIES + WORKER_BODIES + STARTUP_BODIES + WORKER4002_BODIES
        + tuple((v, v + 4) for v in veneers)))
    assert tuple(execute_module.ARM_CODE_RANGES) == tuple((v + 4, v + 12) for v in veneers)
    for start, end in execute_module.CODE_RANGES:
        for address in (start, end - 2):
            guard(machine, address, 2, 0x33)
            assert machine.pending is None
    for veneer in veneers:
        assert machine.read(veneer, 12) == bytes.fromhex('7847c04600c09fe51cff2fe1')
        for address in (veneer + 4, veneer + 8):
            guard(machine, address, 4, 0x13)
            assert machine.pending is None
        for width, cpsr in ((2, 0x33), (4, 0x13)):
            guard(machine, veneer + 12, width, cpsr)
            # Pointer data remains evidence data; v5 has no physical per-byte
            # execute distinction. This unit call executes no pointer bytes.
            assert machine.pending is None
    machine.flash_execute.assert_clean()


@pytest.mark.parametrize('name,address,width,cpsr,allowed', (
    ('Thumb-at-ARM', ARM_ENTRY, 2, 0x33, True),
    ('ARM-at-Thumb', 0x02EF303C, 4, 0x13, True),
    ('ARM-halfword-width', ARM_ENTRY, 2, 0x13, False),
    ('ARM-misaligned', ARM_ENTRY + 2, 4, 0x13, False),
    ('Thumb-odd', 0x02EF303D, 2, 0x33, False),
    ('Thumb-user-mode', 0x02EF303C, 2, 0x30, True),
    ('ARM-user-mode', ARM_ENTRY, 4, 0x10, True),
    ('literal-as-Thumb', 0x02EF3048, 2, 0x33, True),
    ('literal-as-ARM', 0x02EF3048, 4, 0x13, True),
    ('entry-padding', 0x02EEF57E, 2, 0x33, True),
    ('object-pointer-table', 0x02EF3408, 2, 0x33, True),
    ('unadmitted-object-branch', 0x02EEEC50, 2, 0x33, True),
    ('unreached-initializer-A998', 0x02ECA998, 2, 0x33, True),
    ('unreached-initializer-05F6', 0x02EE05F6, 2, 0x33, True),
))
def test_worker_bank_permission_policy_preserves_width_alignment_and_original_bytes(
        controlled_library, name, address, width, cpsr, allowed):
    machine = controlled_library
    guard(machine, address, width, cpsr)
    if allowed:
        assert machine.pending is None, name
    else:
        assert machine.pending and machine.pending[0] == 'trap', name
        assert 'invalid original code/state/width' in machine.pending[1]


@pytest.mark.parametrize('veneer,callee', STUB_VENEERS)
def test_original_thumb_arm_veneer_executes_native_zero_stub_and_returns(controlled_library, veneer, callee):
    """Controlled call of original instructions; no function result is injected."""
    machine = controlled_library
    enter(machine, b'\x18\x47', ((0, 0xDEADBEEF), (3, veneer | 1), (7, 0x12345678)))
    seen = []
    addresses = {veneer, veneer + 4, veneer + 8, callee, callee + 2}
    def record(uc, pc, width, data):
        if pc in addresses and machine.pending is None:
            seen.append((pc, width, machine.cpu.cpsr & 0x3F))
    before = raw_pages(machine), machine.flash.snapshot()
    hook = machine.uc.hook_add(UC_HOOK_CODE, record)
    try:
        until(machine, RETURN + 2)
    finally:
        machine.uc.hook_del(hook)
    assert seen == [(veneer, 2, 0x33), (veneer + 4, 4, 0x13), (veneer + 8, 4, 0x13),
                    (callee, 2, 0x33), (callee + 2, 2, 0x33)]
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(7) == 0x12345678
    assert machine.cpu.reg(12) == callee | 1 and machine.cpu.reg(14) == RETURN | 1
    assert machine.cpu.reg(13) == STACK and machine.cpu.reg(4) == 0xA5
    after_nor = machine.flash.snapshot()
    assert after_nor.pop('elapsed_ticks') > before[1].pop('elapsed_ticks')
    assert raw_pages(machine) == before[0] and after_nor == before[1]
    assert machine.device_transaction is None
    machine.flash_execute.assert_clean()


@pytest.mark.parametrize('table,offset,target,result', (
    (0x02EF3354, 4, 0x02EF33EC, 1),
    (0x02EF3368, 4, 0x02EF33EC, 1),
    (0x02EF3354, 8, 0x02EF33F4, 0x12345678),
    (0x02EF3368, 8, 0x02EF33F4, 0x12345678),
    (0x02EF3368, 12, 0x02EF33F0, 0x12345678),
))
def test_original_relative_vtable_leaf_through_native_indirect_bridge(
        controlled_library, table, offset, target, result):
    machine = controlled_library
    pointer = (table + machine.u32(table + offset)) & 0xFFFFFFFF
    assert pointer == target | 1
    # Original lower bridge -> ARM -> original upper BX r1 -> original leaf.
    enter(machine, b'\x18\x47', ((0, 0x12345678), (1, pointer), (3, 0x02ED1CB5)))
    seen = []
    def record(uc, pc, width, data):
        if pc in (0x02ED1CB4, 0x02ED1CB8, 0x02ED1CBC, 0x03B6AD82, target):
            seen.append((pc, width, machine.cpu.cpsr & 0x3F))
    before = raw_pages(machine), machine.flash.snapshot()
    hook = machine.uc.hook_add(UC_HOOK_CODE, record)
    try:
        until(machine, RETURN + 2)
    finally:
        machine.uc.hook_del(hook)
    assert seen == [(0x02ED1CB4, 2, 0x33), (0x02ED1CB8, 4, 0x13),
                    (0x02ED1CBC, 4, 0x13), (0x03B6AD82, 2, 0x33), (target, 2, 0x33)]
    assert machine.cpu.reg(0) == result and machine.cpu.reg(13) == STACK
    assert machine.cpu.reg(14) == RETURN | 1 and machine.cpu.reg(4) == 0xA5
    after_nor = machine.flash.snapshot()
    assert after_nor.pop('elapsed_ticks') > before[1].pop('elapsed_ticks')
    assert raw_pages(machine) == before[0] and after_nor == before[1]
    assert machine.device_transaction is None


@pytest.mark.parametrize('pretranslated', (False, True))
def test_original_arm_veneer_survives_command_store_and_retries_arm_successor(
        controlled_library, pretranslated):
    machine = controlled_library
    if pretranslated:
        arm_enter(machine)
        until(machine, RETURN + 2)
    arm_enter(machine, command=True)
    before = raw_pages(machine)
    # The original ARM LDR ip word is temporarily touched by an actual STRH.
    # Stop/retry must happen before the following ARM LDR can consume bytes.
    machine.cpu.run(2)
    assert machine.pending == ('nor_execute_retry', None)
    assert machine.cpu.reg(15) == RAM + 4 and machine.cpu.cpsr == 0x60000013
    assert machine.cpu.reg(0) == 0xFF and machine.cpu.reg(2) == 0xDEADBEEF
    assert raw_pages(machine) == before and machine.device_transaction is None
    until(machine, RETURN + 2)
    assert machine.cpu.reg(2) == 0xE59FC000
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(7) == 0x12345678
    assert machine.cpu.reg(13) == STACK and machine.cpu.reg(4) == 0xA5
    assert raw_pages(machine) == before and machine.flash.completed_operations == 0
    machine.flash_execute.assert_clean()


@pytest.mark.parametrize('finish', ('budget', 'stop', 'exception'))
def test_public_arm_cpu_run_repairs_command_bytes_on_all_exit_paths(controlled_library, finish):
    machine = controlled_library
    arm_enter(machine, command=True)
    before = raw_pages(machine), machine.flash.snapshot()
    hook = None
    def interrupt(uc, access, address, width, value, data):
        if finish == 'exception':
            raise RuntimeError('controlled ARM post-store observer failure')
        uc.emu_stop()
    if finish != 'budget':
        hook = machine.uc.hook_add(UC_HOOK_MEM_WRITE, interrupt, begin=ARM_ENTRY, end=ARM_ENTRY + 1)
    try:
        if finish == 'exception':
            with pytest.raises(RuntimeError, match='controlled ARM post-store'):
                machine.cpu.run(1)
        else:
            machine.cpu.run(1)
    finally:
        if hook is not None:
            machine.uc.hook_del(hook)
    assert (raw_pages(machine), machine.flash.snapshot()) == before
    assert machine.cpu.reg(2) == 0xDEADBEEF and machine.device_transaction is None
    machine.flash_execute.assert_clean()


def test_saved_arm_veneer_resumes_through_reconstructed_execute_hooks(controlled_library, tmp_path):
    machine = controlled_library
    enter(machine, b'\x18\x47', ((0, 0x12345678), (3, 0x02EF303D)))
    until(machine, ARM_ENTRY)
    assert machine.cpu.reg(15) == ARM_ENTRY and machine.cpu.cpsr & 0x3F == 0x13
    path = tmp_path / 'worker-arm.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == protected(machine)
    assert restored.flash_execute is not machine.flash_execute
    assert restored.flash_execute.machine is restored
    until(restored, RETURN + 2)
    assert restored.cpu.reg(0) == 0 and restored.cpu.reg(4) == 0xA5
    assert restored.cpu.reg(13) == STACK and restored.device_transaction is None
    restored.flash_execute.assert_clean()


def test_previous_thumb_only_policy_is_rejected_before_state_construction(
        controlled_library, tmp_path, monkeypatch):
    machine = controlled_library
    before = protected(machine)
    path = tmp_path / 'declared-old-policy.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(execute_module, 'POLICY', 'ot756-protected-nor-thumb-idle-array-retry-v1')
        save_state(machine, path)
    def forbidden_construct(*args):
        pytest.fail('incompatible policy reached replacement-machine construction')
    monkeypatch.setattr(state_module, 'construct', forbidden_construct)
    with pytest.raises(ValueError):
        load_state(machine, path)
    assert protected(machine) == before


@pytest.mark.parametrize('address', (ARM_ENTRY, 0x02EF3048, 0x02ED1B00))
def test_modified_new_arm_code_literal_or_padding_archive_is_rejected(
        controlled_library, tmp_path, address):
    machine = controlled_library
    before = protected(machine)
    path = tmp_path / 'valid-worker.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    region = next(region for region in manifest['memory']
                  if region['base'] <= address < region['base']+region['size'])
    blob = region['blob']
    data = bytearray(members[blob])
    data[address - region['base']] ^= 1
    members[blob] = bytes(data)
    manifest['blobs'][blob]['sha256'] = hashlib.sha256(data).hexdigest()
    members['manifest.json'] = json.dumps(manifest).encode()
    forged = tmp_path / 'forged-worker.ppst'
    with zipfile.ZipFile(forged, 'w') as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    with pytest.raises(ValueError):
        load_state(machine, forged)
    assert protected(machine) == before
