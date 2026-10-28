"""Live UART code-proof equivalence on synthetic maps, not firmware execution.

The private byte guard is exercised after its caller's image guards. These
small synthetic images/layouts supply no phone task, frame, protocol or dump.
"""
from types import SimpleNamespace

import pytest

import ot756.machine as layout
import ot756.uart as uart_module
from ot756.machine import OT756Machine
from ot756.rom_library import RomLibrary
from ot756.uart import UartChannels
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.native_hooks import NativeHooks


SPANS = ((0x1000, 8), (0x8010, 16), (0x1080, 4))


@pytest.fixture(params=('python', 'native'))
def guard(request, monkeypatch):
    if (request.param == 'native' and not hasattr(NativeHooks('auto').library,
                                                'phoneemu_memory_first_mismatch')):
        pytest.skip('optional native byte-proof extension unavailable')
    # Canonical implementations over isolated synthetic bytes, without running
    # the OT constructor or supplied firmware and without guest ABI fixtures.
    m = object.__new__(OT756Machine)
    CoreMachine.__init__(m, native_hooks=request.param)
    m.flash = SimpleNamespace()
    data = bytes(range(256))*32
    m.firmware = FirmwareImage(data, data, 0x8000, 0, 'raw')
    m.rom_library = lib = RomLibrary(m)
    u = UartChannels(m)
    m.memory.map_shared(MemoryRegion(0x1000, 0x1000, 'synthetic copied code', 'rwx'))
    m.memory.map_shared(MemoryRegion(0x8000, 0x1000, 'synthetic upper code', 'rwx'))
    m.memory.map_shared(MemoryRegion(0x9000, 0x1000, 'synthetic store', 'rwx'))
    monkeypatch.setattr(layout, 'ROM_BASE', 0x8000)
    monkeypatch.setattr(layout, 'ROM_OFFSET', 0x100)
    monkeypatch.setattr(layout, 'ROM_SIZE', 0x1000)
    monkeypatch.setattr(layout, 'COPY_RANGES', ((0x1000, 0, 0x100),))
    monkeypatch.setattr(uart_module, 'CODE', SPANS)
    for address, size in SPANS:
        offset = address-0x8000+0x100 if address >= 0x8000 else address-0x1000
        m.write(address, data[offset:offset+size])
    return u, lib


def original(lib):
    for address, size in uart_module.CODE:
        lib._original(address, size)


def outcome(call):
    try:
        return ('return', call())
    except Exception as error:
        return (type(error).__name__, str(error))


def check(guard):
    u, lib = guard
    assert outcome(lambda: u._code(lib)) == outcome(lambda: original(lib))


def test_default_live_comparison_reuses_only_immutable_expected_bytes(guard):
    u, lib = guard
    check(guard)
    entry = uart_module._CODE_PROOFS[u]
    assert entry[5] == ((0x1000, bytes(range(8))),
                        (0x8010, bytes(range(16, 32))), (0x1080, bytes(range(128, 132))))
    check(guard)
    assert uart_module._CODE_PROOFS[u] is entry
    assert set(vars(u)) == uart_module.FIELDS


@pytest.mark.parametrize('address', (0x1000, 0x1007, 0x8010, 0x801F, 0x1080, 0x1083))
def test_every_call_checks_first_and_last_live_byte_in_each_span(guard, address):
    u, lib = guard
    check(guard)
    value = u.machine.read(address, 1)
    u.machine.write(address, bytes((value[0] ^ 0xFF,)))
    check(guard)
    assert outcome(lambda: u._code(lib))[0] == 'Trap'
    u.machine.write(address, value)
    check(guard)


def test_failure_order_is_span_order_after_a_successful_comparison(guard):
    u, lib = guard
    check(guard)
    u.machine.write(0x1080, b'!')
    u.machine.write(0x801F, b'!')
    actual = outcome(lambda: u._code(lib))
    assert actual == outcome(lambda: original(lib))
    assert 'original code identity at 0x8010' in actual[1]


def test_native_guest_store_is_detected_without_host_generation_change(guard):
    u, lib = guard
    m = u.machine
    check(guard)
    m.write(0x9000, bytes.fromhex('0010c0e5'))  # Synthetic ARM STRB r1,[r0].
    m.cpu.set_reg(0, 0x1007)
    m.cpu.set_reg(1, 0xFF)
    m.cpu.branch(0x9000)
    generation = m.memory.host_write_generation
    m.cpu.run(1)
    assert m.memory.host_write_generation == generation
    check(guard)
    assert 'original code identity at 0x1000' in outcome(lambda: u._code(lib))[1]


def test_alias_store_and_remapping_cannot_reuse_a_successful_result(guard):
    u, lib = guard
    m = u.machine
    check(guard)
    m.memory.map_alias(MemoryRegion(0xA000, 0x1000, 'synthetic alias', 'rwx'), 0x1000)
    m.write(0xA007, b'!')
    check(guard)
    assert 'original code identity at 0x1000' in outcome(lambda: u._code(lib))[1]
    m.memory.unmap(0x1000)
    m.memory.map_shared(MemoryRegion(0x1000, 0x1000, 'replacement copied code', 'rwx'))
    check(guard)
    assert outcome(lambda: u._code(lib))[0] == 'Trap'


@pytest.mark.parametrize('changed', ('copies', 'rom-offset', 'spans', 'image-owner'))
def test_expected_cache_binds_current_layout_spans_and_immutable_image(guard, monkeypatch, changed):
    u, lib = guard
    check(guard)
    entry = uart_module._CODE_PROOFS[u]
    if changed == 'copies':
        monkeypatch.setattr(layout, 'COPY_RANGES', ((0x1000, 1, 0x100),))
    elif changed == 'rom-offset':
        monkeypatch.setattr(layout, 'ROM_OFFSET', 0x101)
    elif changed == 'spans':
        monkeypatch.setattr(uart_module, 'CODE', (SPANS[2], SPANS[0], SPANS[1]))
        u.machine.write(0x1080, b'!')
    else:
        data = bytearray(u.machine.firmware.data)
        data[0] = 0xFF
        data = bytes(data)
        u.machine.firmware = FirmwareImage(data, data, 0x8000, 0, 'raw')
    check(guard)
    assert uart_module._CODE_PROOFS[u] is not entry
    assert outcome(lambda: u._code(lib))[0] == 'Trap'


@pytest.mark.parametrize('changed', ('unsupported', 'protected-nor', 'short-expected'))
def test_unbatchable_translation_preserves_original_failure_and_whole_loop(guard, monkeypatch, changed):
    u, lib = guard
    check(guard)
    if changed == 'unsupported':
        monkeypatch.setattr(uart_module, 'CODE', (*SPANS, (0x4000, 4)))
    elif changed == 'protected-nor':
        monkeypatch.setattr(uart_module, 'CODE', (*SPANS, (0x02EC0000, 4)))
    else:
        monkeypatch.setattr(layout, 'ROM_OFFSET', len(u.machine.firmware.data)-1)
    check(guard)
    assert u not in uart_module._CODE_PROOFS
    assert outcome(lambda: u._code(lib))[0] != 'return'


@pytest.mark.parametrize('changed', ('machine-reader', 'memory-reader', 'proof-reader',
    'library-original', 'library-image', 'mutable-image', 'foreign-image', 'mutable-spans', 'mutable-copies'))
def test_foreign_callbacks_and_mutable_owners_keep_original_path(guard, monkeypatch, changed):
    u, lib = guard
    m = u.machine
    check(guard)
    entry = uart_module._CODE_PROOFS[u]
    calls = []
    if changed == 'machine-reader':
        reader = m.read
        monkeypatch.setattr(m, 'read', lambda a, n: calls.append((a, n)) or reader(a, n))
    elif changed == 'memory-reader':
        reader = m.memory.read
        monkeypatch.setattr(m.memory, 'read', lambda a, n: calls.append((a, n)) or reader(a, n))
    elif changed == 'proof-reader':
        monkeypatch.setattr(m.memory, 'first_mismatch', lambda *_: pytest.fail('foreign batch callback'))
    elif changed == 'library-original':
        original_method = lib._original
        monkeypatch.setattr(lib, '_original', lambda a, n: calls.append((a, n)) or original_method(a, n))
    elif changed == 'library-image':
        monkeypatch.setattr(lib, '_image', lambda: pytest.fail('private code guard must not re-run image callback'))
    elif changed in ('mutable-image', 'foreign-image'):
        data = bytearray(m.firmware.data) if changed == 'mutable-image' else m.firmware.data
        m.firmware = SimpleNamespace(data=data, file_data=data)
    elif changed == 'mutable-spans':
        monkeypatch.setattr(uart_module, 'CODE', list(SPANS))
    else:
        monkeypatch.setattr(layout, 'COPY_RANGES', list(layout.COPY_RANGES))
    check(guard)
    if calls:
        assert calls == list(SPANS)*2
    # Ineligible ownership does not reuse or replace the canonical proof tuple.
    if changed not in ('mutable-spans', 'mutable-copies'):
        assert uart_module._CODE_PROOFS[u] is entry


def test_overridden_class_methods_cannot_become_canonical_by_monkeypatch(guard, monkeypatch):
    u, lib = guard
    check(guard)
    calls = []
    canonical = RomLibrary._original
    monkeypatch.setattr(RomLibrary, '_original',
        lambda owner, a, n: calls.append((a, n)) or canonical(owner, a, n))
    check(guard)
    assert calls == list(SPANS)*2
