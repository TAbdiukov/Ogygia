"""Bounded late RAM and original copy/transform fixtures, separate from boot."""
from collections import Counter
from dataclasses import replace
import hashlib
import json
from types import SimpleNamespace
import zipfile

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UcError
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import runtime_overlay as overlay
from ot756 import state as state_module
from ot756.firmware import load_ot756
from ot756.machine import MAIN_RAM_END
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_table_native import original_heap_table_fixture  # noqa: F401


BASE, END, SIZE, SOURCE = 0x033FE000, 0x033FF608, 0x1608, 0x02FF8000
COPY, COPY_STORE, COPY_NEXT = 0x03FCBC5A, 0x03FCBC62, 0x03FCBC64
RAM, RETURN, STACK = 0x50000, 0x50100, 0x2A34
TRANSFORMS = ((0xCDBF07, BASE, SOURCE, 0x502),
              (0xCDBF4F, 0x033FE502, 0x02FF8502, 0x734),
              (0xCDBF97, 0x033FF128, 0x02FF9128, 0x44),
              (0xCDBFDF, 0x033FF170, 0x02FF9170, 0x490))


def until(machine, address, *, budget=100, quantum=1000):
    def boundary(uc, pc, width, data):
        machine.pending = ('stop', 'CONTROLLED_RUNTIME_OVERLAY_BOUNDARY')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, boundary, begin=address, end=address)
    try:
        assert machine.run(budget, quantum=quantum) == 'CONTROLLED_RUNTIME_OVERLAY_BOUNDARY'
    finally:
        machine.uc.hook_del(hook)


def enter(machine, code, registers=()):
    """Explicit synthetic instructions test the mapping, not phone startup."""
    machine.memory.write_code(RAM, code)
    machine.memory.write_code(RETURN, b'\xA5\x24\xFE\xE7')
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(14, RETURN | 1)
    for register, value in registers:
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(RAM | 1)


def protected(machine):
    return (export_context(machine.cpu.save(), machine.cpu), machine.flash.snapshot(),
            machine.read(BASE, SIZE), source_bytes(machine),
            tuple(machine.memory.descriptors), machine.device_transaction)


def source_bytes(machine):
    """Passive NOR inspection preserves its supported aligned access widths."""
    return b''.join(machine.flash.read(address, 4).to_bytes(4, 'little')
                    for address in range(SOURCE, SOURCE+SIZE, 4))


def test_exact_independent_ram_extent_has_virtual_zero_and_keeps_both_gaps(controlled_library):
    machine = controlled_library
    assert (overlay.BASE, overlay.END, overlay.SIZE, overlay.SOURCE) == (BASE, END, SIZE, SOURCE)
    assert overlay.TRANSFORMS == TRANSFORMS
    region, = [r for r in machine.memory.descriptors if r.base == BASE]
    assert (region.size, region.permissions, region.fill, region.name) == (
        SIZE, 'rwx', 0, 'OT756 native transformed-code RAM')
    assert machine.read(BASE, SIZE) == bytes(SIZE)
    assert BASE not in machine.memory._shared, 'late RAM must not alias its NOR source'
    assert not any(r.base <= MAIN_RAM_END < r.base+r.size for r in machine.memory.descriptors)
    assert not any(r.base <= END < r.base+r.size for r in machine.memory.descriptors)
    assert state_module.configuration(machine)['runtime_overlay_policy'] == overlay.POLICY
    overlay.validate_state(machine)
    json.dumps(machine.summary())


@pytest.mark.parametrize('changed', ('sha', 'split-backing', 'mutable', 'format', 'offset', 'fake'))
def test_mapping_contract_rejects_foreign_raw_identity_and_container(changed, firmware):
    image = load_ot756(firmware)
    if changed == 'sha':
        data = image.data[:-1]+bytes([image.data[-1] ^ 1])
        image = replace(image, data=data, file_data=data)
    elif changed == 'split-backing': image = replace(image, data=bytes(bytearray(image.data)))
    elif changed == 'mutable':
        data = bytearray(image.data); image = replace(image, data=data, file_data=data)
    elif changed == 'format': image = replace(image, format='raw')
    elif changed == 'offset': image = replace(image, payload_offset=8)
    else: image = SimpleNamespace(**vars(image), sha256=image.sha256)
    with pytest.raises(ValueError): overlay.validate_image_contract(image)


@pytest.mark.parametrize('offset', (0xCDBD47, 0xCDBD4B, 0xCDBD53, 0xCDBD7B,
    0xCDBD83, 0xCDBD8B, 0xCDBF07, 0xCDBF0B, 0xCDBF13, 0xCDBF1B,
    0xCDBF21, 0xCDBF39))
def test_metadata_parser_independently_rejects_changed_tags_extents_sources_and_input_lengths(
        firmware, monkeypatch, offset):
    image = load_ot756(firmware)
    data = bytearray(image.data); data[offset] ^= 1; data = bytes(data)
    image = replace(image, data=data, file_data=data)
    # Isolate the second validation layer; actual image-SHA rejection is above.
    monkeypatch.setattr(overlay, 'validate_image', lambda data: None)
    with pytest.raises(ValueError, match='runtime-overlay'):
        overlay.validate_image_contract(image)


@pytest.mark.parametrize('kind,address', (('read', BASE-1), ('write', BASE-1),
    ('read', END), ('write', END),
    ('write-word-cross', END-2), ('fetch', END)))
def test_guest_access_cannot_use_unbacked_gap_or_rounded_page_tail(controlled_library, kind, address):
    machine = controlled_library
    if kind == 'fetch':
        enter(machine, b'\x70\x47')
        machine.cpu.branch(address | 1)
    else:
        code = {'read': b'\x0A\x78', 'write': b'\x08\x70',
                'write-word-cross': b'\x08\x60'}[kind]
        enter(machine, code+b'\x70\x47', ((0, 0x12345678), (1, address)))
    source = source_bytes(machine)
    machine.pending = None
    try: machine.cpu.run(1)
    except (Trap, UcError): pass
    assert machine.pending and machine.pending[0] == 'trap'
    assert source_bytes(machine) == source
    assert machine.device_transaction is None
    # A backend store hook cannot cancel a STR, so the stopped crossing-store
    # fixture does not claim pre-stop rollback of its in-range destination bytes.


def test_armv4_unaligned_word_load_uses_last_in_range_word_and_rotates(controlled_library):
    machine = controlled_library
    machine.write(END-4, b'\x11\x22\x33\x44')
    enter(machine, b'\x0A\x68\x70\x47', ((0, 0x12345678), (1, END-2), (2, 0xCAFEBABE)))
    before = export_context(machine.cpu.save(), machine.cpu)
    source, ram, nor = source_bytes(machine), machine.read(BASE, SIZE), machine.flash.snapshot()
    loads = machine.cpu.unaligned_loads
    machine.pending = None
    machine.cpu.run(1)
    expected = dict(before, pc=RAM+2, shared=list(before['shared']))
    expected['shared'][2] = 0x22114433  # ROR16 of little-endian aligned44332211.
    assert export_context(machine.cpu.save(), machine.cpu) == expected
    assert machine.pending is None and machine.cpu.unaligned_loads == loads+1
    assert machine.cpu.last_compatibility_event['aligned_address'] == END-4
    assert source_bytes(machine) == source and machine.read(BASE, SIZE) == ram
    assert machine.flash.snapshot() == nor and machine.device_transaction is None


def test_original_forward_bytecopy_restores_midcopy_and_never_aliases_or_persists_nor(
        controlled_library, tmp_path):
    machine = controlled_library
    original = machine.firmware.data[0x7F8000:0x7F9608]
    assert hashlib.sha256(original).hexdigest() == '1e2d17f1ca4dc181af7d2470176d6634d3ffa263b6b415567b053c88b257db51'
    assert machine.read(COPY, 0x16) == machine.firmware.data[0xFCBC5A:0xFCBC70]
    enter(machine, b'\x70\x47', ((0, BASE), (1, SOURCE), (2, SIZE), (4, 0xCAFEBABE)))
    machine.cpu.branch(COPY | 1)
    until(machine, COPY_NEXT, quantum=20)
    assert machine.read(BASE, SIZE) == original[:1]+bytes(SIZE-1)
    assert machine.cpu.reg(3) == 0 and machine.cpu.reg(13) == STACK-8
    before = protected(machine)
    state = tmp_path/'copy-mid-strb.ppst'; save_state(machine, state)
    restored = load_state(machine, state)
    assert protected(machine) == protected(restored) == before
    calls = restored.rom_library.calls
    until(restored, RETURN)
    assert restored.read(BASE, SIZE) == original == source_bytes(restored)
    assert restored.cpu.reg(0) == BASE and restored.cpu.reg(3) == SIZE
    assert restored.cpu.reg(4) == 0xCAFEBABE and restored.cpu.reg(13) == STACK
    assert restored.rom_library.calls == calls, 'the copy must execute original STRB instructions'
    restored.write(BASE, b'X')
    assert restored.read(SOURCE, 1) == original[:1]
    assert not restored.flash.sectors and restored.flash.completed_operations == 0
    assert not restored.flash.path.exists()
    reset = restored.reset()
    assert reset.read(BASE, SIZE) == bytes(SIZE)
    assert source_bytes(reset) == original and not reset.remapped
    assert not reset.flash.path.exists()


def test_synthetic_guest_self_modification_executes_new_instruction_and_survives_state(
        controlled_library, tmp_path):
    """Backend RAM fixture only; these four setup bytes are not phone code."""
    machine = controlled_library
    source = source_bytes(machine)
    machine.memory.write_code(BASE, b'\x11\x24\x70\x47')  # MOVS r4,11; BX LR.
    enter(machine, b'\x10\x47', ((2, BASE | 1),))  # BX r2 pretranslates the leaf.
    until(machine, RETURN)
    assert machine.cpu.reg(4) == 0x11
    # No host write to BASE occurs after the old instruction was translated.
    # Original architectural STRH then BX execute in one uninterrupted run.
    enter(machine, b'\x08\x80\x10\x47', ((0, 0x2422), (1, BASE), (2, BASE | 1)))
    machine.memory.write_code(RETURN, b'\x00\x24\x10\x47')  # MOVS r4,0; BX r2.
    until(machine, RETURN)
    assert machine.cpu.reg(4) == 0x22
    assert machine.read(BASE, 4) == b'\x22\x24\x70\x47'
    path = tmp_path/'guest-modified-code.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    for candidate in (machine, restored):
        returns = []
        def returned(uc, pc, width, data):
            returns.append(candidate.cpu.reg(4))
            if len(returns) == 2:
                candidate.pending = ('stop', 'CONTROLLED_SELF_MODIFIED_RETURN')
                uc.emu_stop()
        hook = candidate.uc.hook_add(UC_HOOK_CODE, returned, begin=RETURN, end=RETURN)
        try: assert candidate.run(10, quantum=20) == 'CONTROLLED_SELF_MODIFIED_RETURN'
        finally: candidate.uc.hook_del(hook)
        # Restore resumes at the saved RETURN, clears r4 in guest code, and
        # executes the saved modified leaf before its second actual return.
        assert returns == [0x22, 0x22] and candidate.cpu.reg(4) == 0x22
        assert candidate.read(BASE, 4) == b'\x22\x24\x70\x47'
        assert source_bytes(candidate) == source and not candidate.flash.sectors


@pytest.mark.parametrize('corruption', ('policy', 'size', 'permissions', 'missing'))
def test_foreign_policy_or_overlay_mapping_archive_rejects_before_live_mutation(
        controlled_library, tmp_path, monkeypatch, corruption):
    machine = controlled_library
    machine.write(BASE, b'active mutable code bytes')
    before = protected(machine)
    path = tmp_path/'valid.ppst'; save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    region = next(r for r in manifest['memory'] if r['base'] == BASE)
    if corruption == 'policy':
        manifest['identity']['configuration_sha256'] = '0'*64
        monkeypatch.setattr(state_module, 'construct', lambda machine: pytest.fail('foreign policy reached construction'))
    elif corruption == 'size': region['size'] += 1
    elif corruption == 'permissions': region['permissions'] = 'rw'
    else: manifest['memory'].remove(region)
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path/'foreign.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    with pytest.raises(ValueError): load_state(machine, bad)
    assert protected(machine) == before


def test_original_metadata_alloc_copy_transform_and_free_remain_native(original_heap_table_fixture):
    """Real reset/heap seed, then a manual original BL fragment; this is not boot."""
    machine, unused_table_call = original_heap_table_fixture
    assert machine.u32(0x031615B0) == 0x03B83F1C
    assert machine.read(BASE, SIZE) == bytes(SIZE)
    original = source_bytes(machine)
    nor = machine.flash.snapshot()
    writes, transformed, metadata, copy_return = Counter(), [], [], []
    stack = 0x3A000
    machine.cpu.set_reg(13, stack)
    preserved = [machine.cpu.reg(index) for index in range(4, 12)]
    machine.cpu.branch(0x03B4862F)  # Original BL supplies native return B48633.

    def observed_store(uc, access, address, width, value, data):
        pc = machine.cpu.reg(15)
        writes[pc] += 1
        assert width == 1 and BASE <= address < END
        if pc == 0x03CD7682: transformed.append(address)

    def observed_instruction(uc, pc, width, data):
        if pc == 0x03CD75BA:
            sp = machine.cpu.reg(13)
            metadata.extend((machine.u32(0x033BAC94), machine.u32(sp+0x14), machine.u32(sp+0x18)))
        elif pc == 0x03CD75CC:
            copy_return.append(machine.read(BASE, SIZE))

    store_hook = machine.uc.hook_add(UC_HOOK_MEM_WRITE, observed_store, begin=BASE, end=END-1)
    code_hook = machine.uc.hook_add(UC_HOOK_CODE, observed_instruction)
    # Four original 3729-byte material hashes plus 4362 native transform stores
    # and early HLE yields need more than the initial unmeasured 2000 quanta.
    try: until(machine, 0x03B48632, budget=5000)
    finally:
        machine.uc.hook_del(store_hook); machine.uc.hook_del(code_hook)
    assert copy_return == [original]
    assert writes == {COPY_STORE: SIZE, 0x03CD7682: sum(row[3] for row in TRANSFORMS)}
    assert transformed == [address for _, start, source, size in TRANSFORMS for address in range(start, start+size)]
    assert len(metadata) == 3 and len(set(metadata)) == 3
    assert all(not int.from_bytes(machine.read(pointer-4, 2), 'little') & 1 for pointer in metadata)
    assert source_bytes(machine) == original
    assert machine.read(BASE, SIZE) != original
    untouched = set(range(BASE, END))-set(transformed)
    result = machine.read(BASE, SIZE)
    assert all(result[address-BASE] == original[address-BASE] for address in untouched)
    assert machine.cpu.reg(13) == stack
    assert [machine.cpu.reg(index) for index in range(4, 12)] == preserved
    after_nor = machine.flash.snapshot()
    assert after_nor.pop('elapsed_ticks') > nor.pop('elapsed_ticks')
    assert after_nor == nor and machine.device_transaction is None
    assert not machine.flash.path.exists()
    # Native transformation and metadata retirement are proved here. A later
    # natural task branch into the resulting RAM is a separate execution claim.
