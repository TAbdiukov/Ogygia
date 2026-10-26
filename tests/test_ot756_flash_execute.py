"""Bounded original lower-NOR instructions; controlled fragments are not boot."""
import json
from types import SimpleNamespace
import zipfile

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UcError
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import flash_execute as execute_module
from ot756.flash import BASE, NorFlash
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


RAM, RETURN, STACK = 0x50000, 0x50100, 0x2A34
TARGET, LEAF, OBJECT = 0x02EF2F58, 0x02EF2F78, 0x033C11BC
PAGES = tuple(range(0x02EC0000, 0x03000000, 0x1000))
CODE_RANGES = ((0x02EEEB34, 0x02EEEB62), (0x02EEFAA8, 0x02EEFACC),
               (0x02EF111C, 0x02EF1170), (0x02EF2F58, 0x02EF2F6A),
               (0x02EF2F70, 0x02EF2F72), (0x02EF2F74, 0x02EF2F76),
               (0x02EF2F78, 0x02EF2F86), (0x02EF2F8C, 0x02EF2F8E))


def enter(machine, instructions, registers=()):
    """Explicit synthetic RAM instructions exercise the bus, not phone startup."""
    machine.memory.write_code(RAM, instructions)
    machine.memory.write_code(RETURN, b'\xA5\x24\xFE\xE7')  # MOVS r4,A5; B self.
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(14, RETURN | 1)
    for register, value in registers: machine.cpu.set_reg(register, value)
    machine.cpu.branch(RAM | 1)


def until(machine, address, *, budget=20, quantum=20):
    def boundary(uc, pc, width, data):
        machine.pending = ('stop', 'CONTROLLED_FLASH_EXECUTE_BOUNDARY')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, boundary, begin=address, end=address)
    try:
        assert machine.run(budget, quantum=quantum) == 'CONTROLLED_FLASH_EXECUTE_BOUNDARY'
    finally:
        machine.uc.hook_del(hook)


def raw_pages(machine):
    raw = bytes(machine.uc.mem_read(0x02EC0000, 0x140000))
    return tuple(raw[offset:offset+0x1000] for offset in range(0, len(raw), 0x1000))


def protected(machine):
    return (export_context(machine.cpu.save(), machine.cpu), machine.flash.snapshot(),
            raw_pages(machine), machine.device_transaction, machine.read(OBJECT, 12))


def stopped_before_instruction(machine):
    """Use the public CPU wrapper without advancing a pending NOR operation."""
    machine.pending = None
    try:
        machine.cpu.run(1)
    except (Trap, UcError):
        assert machine.pending and machine.pending[0] == 'trap'
    else:
        assert machine.pending and machine.pending[0] == 'trap'


def test_exact_pages_retain_the_eight_original_constructor_bodies(controlled_library):
    machine = controlled_library
    assert tuple(execute_module.PAGES) == PAGES
    assert all(any(start <= a and z <= end for start, end in execute_module.CODE_RANGES)
               for a, z in CODE_RANGES)
    for page, data in zip(PAGES, raw_pages(machine)):
        assert data == machine.flash.protected_backing_bytes(page,0x1000)
        assert any(r.base <= page and page+0x1000 <= r.base+r.size and r.executable
                   for r in machine.memory.descriptors)
    # Factory ARRAY projection changes no native instruction bytes.
    for start,end in CODE_RANGES:
        assert machine.read(start,end-start)==machine.firmware.data[start-BASE:end-BASE]
    # V5 deliberately admits original bytes throughout the protected bank.
    # This permission-unit check does not execute the neighboring original PUSH;
    # its actual native effect is covered in test_ot756_flash_bank_execute.py.
    machine.cpu.branch(0x02EC0035)
    before = protected(machine)
    machine.flash_execute._fetch(machine.uc, 0x02EC0034, 2, None)
    assert machine.pending is None
    assert protected(machine) == before
    assert machine.device_transaction is None
    machine.flash_execute.assert_clean()
    json.dumps(machine.summary())


@pytest.mark.parametrize('width,instruction', ((1, b'\x0A\x78'), (2, b'\x0A\x88'), (4, b'\x0A\x68')))
@pytest.mark.parametrize('address', (TARGET, 0x02EF2F6C, 0x02EF1520, 0x02EF0000))
def test_original_array_bus_widths_work_on_views_pools_and_former_gaps(controlled_library, width, instruction, address):
    machine = controlled_library
    enter(machine, instruction+b'\x70\x47', ((1, address), (2, 0xDEADBEEF)))
    until(machine, RETURN+2)
    expected = int.from_bytes(machine.firmware.data[address-BASE:address-BASE+width], 'little')
    assert machine.cpu.reg(2) == expected and machine.cpu.reg(4) == 0xA5
    assert machine.device_transaction is None


@pytest.mark.parametrize('changed', ('pool', 'padding', 'other-in-page', 'outside-pages',
    'ARM', 'user-mode', 'status', 'phase', 'pending', 'transaction', 'code',
    'wrong-image', 'replaced-raw', 'foreign-flash'))
def test_original_bank_permissions_and_strict_image_bus_guards_do_not_mutate_guest(controlled_library, changed):
    machine = controlled_library
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.branch(TARGET | 1)
    if changed in ('pool', 'padding', 'other-in-page', 'outside-pages'):
        machine.cpu.branch({'pool': 0x02EF2F6C, 'padding': 0x02EF2F6A,
            'other-in-page': 0x02EF2100, 'outside-pages': 0x02EC0034}[changed] | 1)
    elif changed == 'ARM': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'user-mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x30); machine.cpu.set_reg(13, STACK)
    elif changed == 'status': machine.flash.write(TARGET, 2, 0x70)
    elif changed == 'phase': machine.flash.write(TARGET, 2, 0x40)
    elif changed == 'pending':
        machine.flash.read_only = False  # Explicit writable pending-operation fixture.
        machine.flash.write(BASE, 2, 0x60); machine.flash.write(BASE, 2, 0xD0)
        address = BASE+0x1000
        value = machine.flash.read(address, 2) if machine.flash.mode == 'array' else int.from_bytes(machine.flash._array(address, 2), 'little')
        machine.flash.write(address, 2, 0x40); machine.flash.write(address, 2, value & 0xFFFE)
        machine.flash.write(address, 2, 0xFF)
        assert machine.flash.pending is not None and machine.flash.mode == 'array'
    elif changed == 'transaction': machine.device_transaction = (machine.flash, BASE, BASE+2)
    elif changed == 'code': machine.memory.write_code(TARGET, b'\0\0')
    elif changed == 'foreign-flash': machine.flash = NorFlash(machine.firmware.data)
    elif changed == 'replaced-raw':
        image = machine.firmware
        raw = image.file_data[:-1]+bytes([image.file_data[-1] ^ 1])
        object.__setattr__(image, 'data', raw); object.__setattr__(image, 'file_data', raw)
    else:
        image = machine.firmware
        raw = image.file_data[:-1]+bytes([image.file_data[-1] ^ 1])
        machine.firmware = SimpleNamespace(data=raw, file_data=raw, sha256=image.sha256)
    before = protected(machine)
    if changed in ('pool', 'padding', 'other-in-page', 'outside-pages', 'ARM', 'user-mode'):
        # Function/data/ISA/SVC-only restrictions were investigation policy,
        # replaced by ordinary bounded bank permissions. No guest code runs.
        machine.flash_execute._fetch(machine.uc, machine.cpu.reg(15),
                                     2 if machine.cpu.cpsr & 0x20 else 4, None)
        assert machine.pending is None
    else:
        stopped_before_instruction(machine)
    assert protected(machine) == before


def test_owned_status_data_read_preserves_canonical_execute_backing(controlled_library):
    machine = controlled_library
    enter(machine, b'\x0A\x88\x70\x47', ((1, TARGET), (2, 0xDEADBEEF)))
    machine.flash.write(TARGET, 2, 0x70)
    before = machine.flash.snapshot(), raw_pages(machine)
    machine.cpu.run(1)
    assert machine.cpu.reg(2) == 0x80
    assert (machine.flash.snapshot(), raw_pages(machine)) == before
    machine.flash_execute.assert_clean()


@pytest.mark.parametrize('changed',('address','width'))
def test_status_data_read_rejects_foreign_transaction_extent(controlled_library,changed):
    machine=controlled_library
    enter(machine,b'\x0A\x88\x70\x47',((1,TARGET+(2 if changed=='address' else 0)),(2,0xDEADBEEF)))
    if changed=='width':machine.memory.write_code(RAM,b'\x0A\x78\x70\x47')
    machine.flash.write(TARGET,2,0x70)
    before=machine.flash.snapshot(),raw_pages(machine)
    stopped_before_instruction(machine)
    assert machine.cpu.reg(2)==0xDEADBEEF
    assert (machine.flash.snapshot(),raw_pages(machine))==before


def test_command_store_is_restored_before_the_immediate_guest_array_load(controlled_library):
    machine = controlled_library
    # STRH r0,[r1]; LDRH r2,[r1]; BX LR, all actual guest instructions.
    enter(machine, b'\x08\x80\x0A\x88\x70\x47', ((0, 0xFF), (1, TARGET), (2, 0)))
    before = raw_pages(machine)
    until(machine, RETURN+2)
    assert machine.cpu.reg(2) == 0xB580 and machine.cpu.reg(4) == 0xA5
    assert raw_pages(machine) == before and machine.flash.mode == 'array'
    assert machine.device_transaction is None and machine.flash.completed_operations == 0
    machine.flash_execute.assert_clean()


@pytest.mark.parametrize('pretranslated', (False, True))
def test_command_touches_original_instruction_then_native_fetch_retries_canonical_code(controlled_library, pretranslated):
    machine = controlled_library
    if pretranslated:
        enter(machine, b'\x08\x47', ((1, LEAF | 1),))  # BX r1 to original body.
        until(machine, RETURN+2)
    machine.write(OBJECT, b'\xAA'*12)
    # STRH FF to original LDR instruction; ADD r1,1; BX r1. A stale translated
    # FF opcode would miss the native global load/zero stores or alter r7.
    enter(machine, b'\x08\x80\x01\x31\x08\x47',
          ((0, 0xFF), (1, LEAF), (7, 0x12345678)))
    before = raw_pages(machine)
    until(machine, RETURN+2)
    assert machine.read(OBJECT, 12) == bytes(10)+b'\xAA\xAA'
    assert machine.cpu.reg(7) == 0x12345678 and machine.cpu.reg(4) == 0xA5
    assert machine.cpu.reg(13) == STACK and raw_pages(machine) == before
    assert machine.device_transaction is None
    machine.flash_execute.assert_clean()


@pytest.mark.parametrize('finish', ('budget', 'stop', 'exception'))
def test_direct_cpu_run_finally_repairs_uncancellable_store_even_without_successor(controlled_library, finish):
    machine = controlled_library
    enter(machine, b'\x08\x80\x0A\x88', ((0, 0xFF), (1, TARGET), (2, 0xDEADBEEF)))
    before = raw_pages(machine)
    hook = None
    def interrupted_store(uc, access, address, width, value, data):
        if finish == 'exception': raise RuntimeError('controlled post-store observer failure')
        uc.emu_stop()
    if finish != 'budget':
        hook = machine.uc.hook_add(UC_HOOK_MEM_WRITE, interrupted_store, begin=TARGET, end=TARGET+1)
    try:
        if finish == 'exception':
            with pytest.raises(RuntimeError, match='controlled post-store'): machine.cpu.run(1)
        else: machine.cpu.run(1)
    finally:
        if hook is not None: machine.uc.hook_del(hook)
    assert raw_pages(machine) == before and machine.cpu.reg(2) == 0xDEADBEEF
    assert machine.device_transaction is None
    machine.flash_execute.assert_clean()


def test_invalid_command_error_does_not_patch_original_code(controlled_library):
    machine = controlled_library
    enter(machine, b'\x08\x80\x70\x47', ((0, 0x1234), (1, TARGET)))
    before = raw_pages(machine), machine.flash.snapshot()
    stopped_before_instruction(machine)
    assert (raw_pages(machine), machine.flash.snapshot()) == before
    assert machine.device_transaction is None
    machine.flash_execute.assert_clean()


def test_store_then_unmapped_fetch_fault_leaves_canonical_code_and_no_fragment_lease(controlled_library):
    machine = controlled_library
    enter(machine, b'\x08\x80\x18\x47', ((0, 0xFF), (1, TARGET), (3, 0x02001001)))
    before = raw_pages(machine)
    with pytest.raises(Trap, match='(?i)fetch|unmapped|protected'):
        machine.run(20, quantum=20)
    assert raw_pages(machine) == before and machine.device_transaction is None
    assert machine.flash.mode == 'array' and machine.flash.completed_operations == 0
    machine.flash_execute.assert_clean()


def test_protected_program_command_reports_native_error_without_persisting_instruction_bytes(controlled_library):
    machine = controlled_library
    # Two STRH transactions: command40 then program-data0. The protected NOR
    # owns the resulting error; no local byte or completed delta is committed.
    enter(machine, b'\x08\x80\x0A\x80\x70\x47', ((0, 0x40), (1, TARGET), (2, 0)))
    before = raw_pages(machine)
    until(machine, RETURN+2)
    assert machine.flash.mode == 'status' and machine.flash.read(TARGET, 2) == 0x92
    assert machine.flash.pending is None and machine.flash.completed_operations == 0
    assert raw_pages(machine) == before and not machine.flash.path.exists()
    assert machine.device_transaction is None
    machine.flash_execute.assert_clean()


def test_execute_write_does_not_leave_mmio_fragment_lease_for_the_next_real_device_store(controlled_library):
    machine = controlled_library
    # STRH FF to normal-backed view, then STRH FF to still-MMIO lower NOR.
    enter(machine, b'\x08\x80\x18\x80\x70\x47', ((0, 0xFF), (1, TARGET), (3, BASE)))
    until(machine, RETURN+2)
    assert machine.device_transaction is None and machine.flash.mode == 'array'
    machine.flash_execute.assert_clean()


@pytest.mark.parametrize('instruction', (b'\x08\x70', b'\x08\x60'))
def test_byte_and_word_commands_keep_original_width_and_restore_backed_bytes(controlled_library, instruction):
    machine = controlled_library
    enter(machine, instruction+b'\x70\x47', ((0, 0xFF), (1, TARGET)))
    before = raw_pages(machine), machine.flash.snapshot()
    stopped_before_instruction(machine)
    assert (raw_pages(machine), machine.flash.snapshot()) == before
    assert machine.device_transaction is None
    machine.flash_execute.assert_clean()


@pytest.mark.parametrize('lease', ('none', 'other-device', 'same-flash-same-extent'))
def test_unaligned_word_crossing_mmio_into_view_repairs_landed_bytes_and_only_its_aborted_lease(controlled_library, lease):
    machine = controlled_library
    address = PAGES[0]-2
    enter(machine, b'\x08\x60\x70\x47', ((0, 0xDEADBEEF), (1, address)))
    original_lease = (machine.board.timers, 0x0600D01C, 0x0600D01E) if lease == 'other-device' else (
        (machine.flash, address, address+4) if lease == 'same-flash-same-extent' else None)
    machine.device_transaction = original_lease
    before = raw_pages(machine), machine.flash.snapshot()
    stopped_before_instruction(machine)
    assert (raw_pages(machine), machine.flash.snapshot()) == before
    assert machine.device_transaction == original_lease
    assert machine.pending[0] == 'trap'
    assert any(word in machine.pending[1].lower() for word in ('cross', 'extent', 'unfinished'))
    machine.flash_execute.assert_clean()


def test_rejected_unaligned_word_inside_contiguous_view_cannot_dispatch_partial_command(controlled_library):
    machine = controlled_library
    address = 0x02EEF000+0x1000-2  # V5 backs both sides as one protected bank.
    # Original width4 remains invalid; its upper40 must never become a
    # partial halfword program command, even across a backend page boundary.
    enter(machine, b'\x08\x60\x70\x47', ((0, 0x004000FF), (1, address)))
    before = raw_pages(machine), machine.flash.snapshot()
    stopped_before_instruction(machine)
    assert (raw_pages(machine), machine.flash.snapshot()) == before
    assert machine.flash.phase is None and machine.device_transaction is None
    assert machine.pending[0] == 'trap'
    machine.flash_execute.assert_clean()


def test_original_relative_constructor_table_and_three_lower_bodies_execute_as_instructions(controlled_library):
    """Controlled iterator suffix; real table/BL/constructors, not native boot."""
    machine = controlled_library
    assert machine.u32(0x03C0156C) == 0x03C0141C and machine.u32(0x03C01570) == 0xAC
    assert [((machine.u32(entry)+entry) & 0xFFFFFFFF) for entry in range(0x03C014B4, 0x03C014C8, 4)] == [
        0x02EF2F59, 0x02EF2F71, 0x02EF2F75, 0x02EF2F79, 0x02EF2F8D]
    machine.write(OBJECT, b'\xAA'*12)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x20000033)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(4, 0x03C014B4)
    machine.cpu.set_reg(5, 5)
    machine.cpu.branch(0x03B5D55B)
    entered = []
    def entry(uc, pc, width, data):
        if pc in (TARGET, 0x02EEFAA8, 0x02EEEB34, 0x02EF111C,
                  0x02EF2F70, 0x02EF2F74, LEAF, 0x02EF2F8C):
            entered.append((pc, machine.cpu.reg(14)))
    hook = machine.uc.hook_add(UC_HOOK_CODE, entry)
    try: until(machine, 0x03B5D56E, budget=50, quantum=100)
    finally: machine.uc.hook_del(hook)
    assert [pc for pc, lr in entered] == [TARGET, 0x02EEFAA8, 0x02EEEB34,
        0x02EF111C, 0x02EEEB34, 0x02EF2F70, 0x02EF2F74, LEAF, 0x02EF2F8C]
    assert entered[0][1] == 0x03B5D563
    assert machine.cpu.reg(4) == 0x03C014C8 and machine.cpu.reg(5) == 0
    assert machine.cpu.reg(13) == STACK
    assert machine.u32(0x033C105C) == 0x02EF3354
    assert machine.u32(0x033C1074) == 0x02EF3368
    assert machine.read(0x033C12D4, 7) == b'\x80\0\xA0\0\x11\0\0'
    assert machine.read(OBJECT, 12) == bytes(10)+b'\xAA\xAA'
    assert machine.device_transaction is None and machine.flash.completed_operations == 0


@pytest.mark.parametrize('phase', ('array', 'command', 'pending'))
def test_state_rebuilds_host_execute_hooks_and_reset_cancels_only_unfinished_nor(controlled_library, tmp_path, phase):
    machine = controlled_library
    enter(machine, b'\x08\x80\x70\x47', ((0, 0xFF), (1, TARGET)))
    machine.cpu.run(1)
    if phase == 'command': machine.flash.write(TARGET, 2, 0x40)
    elif phase == 'pending':
        machine.flash.read_only = False  # Pending operation, never advanced by this setup.
        machine.flash.write(BASE, 2, 0x60); machine.flash.write(BASE, 2, 0xD0)
        address = BASE+0x1000
        value = int.from_bytes(machine.flash._array(address, 2), 'little') & 0xFFFE
        machine.flash.write(address, 2, 0x40); machine.flash.write(address, 2, value)
        assert machine.flash.pending is not None
    before = protected(machine)
    path = tmp_path/f'{phase}.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before and protected(machine) == before
    assert restored.flash_execute.machine is restored
    restored.flash_execute.assert_clean()
    reset = restored.reset()
    assert reset.flash.mode == 'array' and reset.flash.pending is reset.flash.phase is None
    assert raw_pages(reset) == raw_pages(machine)
    assert not reset.flash.path.exists()
    if phase == 'array':
        enter(restored, b'\x08\x80\x0A\x88\x70\x47', ((0, 0xFF), (1, TARGET), (2, 0)))
        until(restored, RETURN+2)
        assert restored.cpu.reg(2) == 0xB580 and restored.device_transaction is None


@pytest.mark.parametrize('corruption', ('policy', 'code-page', 'data-page'))
def test_incompatible_or_modified_execute_view_archive_cannot_change_live_machine(controlled_library, tmp_path, corruption):
    machine = controlled_library
    before = protected(machine)
    path = tmp_path/'valid.ppst'; save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    if corruption == 'policy': manifest['identity']['configuration_sha256'] = '0'*64
    else:
        address = TARGET if corruption == 'code-page' else 0x02EF2F6C
        region = next(region for region in manifest['memory']
                      if region['base'] <= address < region['base']+region['size'])
        blob = region['blob']
        content = bytearray(members[blob]); content[address-region['base']] ^= 1
        members[blob] = bytes(content)
        # Container blob integrity remains valid; model identity must reject it.
        import hashlib
        manifest['blobs'][blob]['sha256'] = hashlib.sha256(content).hexdigest()
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path/'invalid.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    with pytest.raises(ValueError): load_state(machine, bad)
    assert protected(machine) == before
