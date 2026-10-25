"""Live backing/code proofs; controlled memory operations are not boot evidence."""
import gc
from types import SimpleNamespace
from weakref import ref

import pytest
from unicorn import UcError
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.machine import OT756Machine, COPY_RANGES, ROM_BASE, LOW_RAM_END, MAIN_RAM_END
from ot756.profile import OT756Profile
from ot756.frame_clock import Source1PeriodicClock, CODE_SPANS, BOOTSTRAP_SPANS, SWITCH_SPANS
from ot756.firmware import IMAGE_SHA256
from phoneemu.errors import Trap
from phoneemu.memory import AddressSpace, MemoryRegion
from phoneemu.savestates import load_state, save_state, export_context
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


RAM_NAMES = {'OT756 low runtime RAM', 'OT756 observed scatter RAM extent', 'OT756 remapped low RAM'}


def test_shared_ram_has_independent_exact_regions_and_no_new_alias(controlled_library):
    m = controlled_library
    regions = {r.base:r for r in m.memory.descriptors}
    for address, size in ((0, 0x1000), (0x1000, LOW_RAM_END-0x1000),
                          (0x03000000, MAIN_RAM_END-0x03000000)):
        assert regions[address].size == size and regions[address].permissions == 'rwx'
        assert m.memory._shared[address][4] is None
    assert len({id(m.memory._shared[a][1]) for a in (0, 0x1000, 0x03000000, ROM_BASE)}) == 4


@pytest.mark.parametrize('target', (0x52000, 0x03005200))
def test_original_guest_store_is_immediately_visible_through_shared_host_read(controlled_library, monkeypatch, target):
    m = controlled_library
    m.memory.write_code(0x50000, bytes.fromhex('0170'))  # STRB r1,[r0].
    m.cpu.set_reg(0, target); m.cpu.set_reg(1, 0xA7)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3); m.cpu.branch(0x50001)
    m.cpu.run(1)
    actual = bytes(m.uc.mem_read(target, 1))
    monkeypatch.setattr(m.uc, 'mem_read', lambda *args: pytest.fail('Shared inspection allocated a Unicorn read'))
    assert actual == m.read(target, 1) == b'\xA7'


def test_remap_retires_reset_pointer_proofs_and_owns_fresh_low_ram(firmware, tmp_path):
    m = OT756Machine(firmware, OT756Profile(virtual_full_battery=False), output=tmp_path, fresh=True)
    vector = m.read(0, 4); proofs = ((0, vector),)
    assert m.memory.first_mismatch(proofs) is None
    original = m.memory._shared[0][1]
    assert original is m.memory._shared[ROM_BASE][1]
    m.remap()
    assert not m.memory._byte_proofs
    assert m.memory._shared[0][1] is not original
    assert m.memory.first_mismatch(proofs) == 0
    m.write(0, b'RAM!')
    assert m.read(0, 4) == b'RAM!' and m.read(0x03C00000, 4) == vector


def test_old_storage_archive_keeps_exact_schema_cpu_blobs_and_replacement(firmware, tmp_path, monkeypatch):
    original = AddressSpace.map_shared
    def old_storage(memory, region):
        return memory.map(region) if region.name in RAM_NAMES else original(memory, region)
    with monkeypatch.context() as patch:
        patch.setattr(AddressSpace, 'map_shared', old_storage)
        old = OT756Machine(firmware, OT756Profile(virtual_full_battery=False),
                           output=tmp_path/'old', fresh=True, read_only=True)
        old.remap()
        for address, offset, size in COPY_RANGES:
            old.memory.write_code(address, old.firmware.data[offset:offset+size])
        old.write(0x03005200, b'kept ordinary RAM')
        archive = tmp_path/'old-storage.ppst'
        before = save_state(old, archive)
    cpu = export_context(old.cpu.save(), old.cpu)
    clone = load_state(old, archive)
    assert clone is not old and export_context(clone.cpu.save(), clone.cpu) == cpu
    assert clone.read(0x03005200, 17) == old.read(0x03005200, 17) == b'kept ordinary RAM'
    assert all(a in clone.memory._shared and a not in old.memory._shared for a in (0, 0x1000, 0x03000000))
    after = save_state(clone, tmp_path/'shared-storage.ppst')
    assert {k:v for k,v in before.items() if k != 'created_utc'} == {
        k:v for k,v in after.items() if k != 'created_utc'}


@pytest.mark.parametrize('span', CODE_SPANS)
def test_every_warmed_original_code_span_is_compared_live(controlled_library, span):
    m = controlled_library; clock = m.board.frame_clock
    fields = set(vars(clock)); clock._code(); assert len(clock.firmware) == 4
    address = span[0]; original = m.read(address, 1)
    m.uc.mem_write(address, bytes((original[0] ^ 1,)))
    with pytest.raises(Trap, match=f'identity at {address:#x}'):
        clock._code()
    assert set(vars(clock)) == fields and len(clock.firmware) == 4


@pytest.mark.parametrize('kind,span', [('bootstrap', s) for s in BOOTSTRAP_SPANS] +
                         [('switch', s) for s in SWITCH_SPANS])
def test_optional_bootstrap_and_switch_code_still_reads_live_bytes(controlled_library, kind, span):
    m = controlled_library; clock = m.board.frame_clock; flags = {kind:True}
    clock._code(**flags)
    address = span[0]; original = m.read(address, 1)
    m.uc.mem_write(address, bytes((original[0] ^ 1,)))
    with pytest.raises(Trap, match=f'identity at {address:#x}'):
        clock._code(**flags)


def test_warmed_proof_observes_an_actual_guest_write_to_copied_code(controlled_library):
    m = controlled_library; clock = m.board.frame_clock
    clock._code(); original = m.read(0x16E3A, 1)[0]
    m.memory.write_code(0x50000, bytes.fromhex('0170'))
    m.cpu.set_reg(0, 0x16E3A); m.cpu.set_reg(1, original ^ 1)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3); m.cpu.branch(0x50001); m.cpu.run(1)
    with pytest.raises(Trap, match='identity at 0x16e34'):
        clock._code()


def test_native_comparison_checks_all_spans_each_time_without_backend_read_buffers(controlled_library, monkeypatch):
    m = controlled_library; native = m.memory._compare_bytes
    if native is None: pytest.skip('Optional native byte comparison unavailable')
    calls = []
    def compare(proofs, count):
        calls.append(count); return native(proofs, count)
    monkeypatch.setattr(m.memory, '_compare_bytes', compare)
    monkeypatch.setattr(m.uc, 'mem_read', lambda *args: pytest.fail('Code proof allocated a Unicorn read'))
    m.board.frame_clock._code(); m.board.frame_clock._code()
    assert calls == [len(CODE_SPANS), len(CODE_SPANS)]


@pytest.mark.parametrize('reader', ('machine', 'memory', 'synthetic'))
def test_custom_readers_retain_original_read_order_and_failure(controlled_library, monkeypatch, reader):
    m = controlled_library; original = m.read; memory = m.memory; calls = []
    def custom(address, size):
        calls.append((address, size))
        value = original(address, size) if reader == 'machine' else AddressSpace.read(memory, address, size)
        return bytes((value[0] ^ 1,)) + value[1:] if address == 0 else value
    if reader == 'machine': monkeypatch.setattr(m, 'read', custom)
    elif reader == 'memory': monkeypatch.setattr(memory, 'read', custom)
    else: monkeypatch.setattr(m, 'memory', SimpleNamespace(read=custom))
    monkeypatch.setattr(memory, '_compare_bytes', lambda *args: pytest.fail('Custom reader bypassed'))
    with pytest.raises(Trap, match='identity at 0x0'):
        m.board.frame_clock._code()
    assert calls == [(0, 0x4F4)]


def test_mutable_image_keeps_rehash_and_original_reader_fallback(controlled_library, monkeypatch):
    m = controlled_library; raw = bytearray(m.firmware.data)
    m.firmware = SimpleNamespace(data=raw, file_data=raw, sha256=IMAGE_SHA256)
    original = m.read; calls = []
    monkeypatch.setattr(m, 'read', lambda a,n: calls.append((a,n)) or original(a,n))
    monkeypatch.setattr(m.memory, '_compare_bytes', lambda *args: pytest.fail('Mutable image entered native memo'))
    m.board.frame_clock._code()
    assert calls == [(a,n) for a,_,n in CODE_SPANS]
    raw[0] ^= 1; calls.clear()
    with pytest.raises(Trap, match='unsupported actual image identity'):
        m.board.frame_clock._code()
    assert calls == []


def test_unmap_invalidates_warmed_native_code_pointers(controlled_library):
    m = controlled_library; m.board.frame_clock._code()
    m.memory.unmap(0)
    assert not m.memory._byte_proofs
    with pytest.raises(UcError): m.board.frame_clock._code()


def test_incomplete_main_ram_span_keeps_backend_fallback(controlled_library, monkeypatch):
    m = controlled_library; address = MAIN_RAM_END-1
    expected = bytes(m.uc.mem_read(address, 2)); calls = []; original = m.uc.mem_read
    def read(a, n):
        calls.append((a, n)); return original(a, n)
    monkeypatch.setattr(m.uc, 'mem_read', read)
    monkeypatch.setattr(m.memory, '_compare_bytes', lambda *args: pytest.fail('Partial extent entered native pointers'))
    assert m.memory.first_mismatch(((address, expected),)) is None
    assert calls == [(address, 2)]


def test_original_guest_access_to_rounded_main_ram_tail_still_traps(controlled_library):
    m = controlled_library
    m.memory.write_code(0x50000, bytes.fromhex('0178'))  # LDRB r1,[r0].
    m.cpu.set_reg(0, MAIN_RAM_END)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xB3); m.cpu.branch(0x50001)
    with pytest.raises(Trap, match='page padding'):
        m.run(1, quantum=1)


def test_expected_byte_memo_does_not_keep_clock_owner_alive(controlled_library):
    clock = Source1PeriodicClock(controlled_library)
    clock._code(); weak = ref(clock)
    del clock; gc.collect()
    assert weak() is None
