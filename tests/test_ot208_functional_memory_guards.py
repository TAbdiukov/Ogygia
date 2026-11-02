"""Byte-oriented model reads cannot consume a callback's ABI-only zero."""
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from test_ot208_afe_guard_integration import native_machine


@pytest.fixture
def machine(tmp_path, monkeypatch):
    image = bytearray(0x1000)
    struct.pack_into('<I', image, 0x80, 0xEAFFFFFE)
    path = tmp_path / 'independent-functional-memory.bin'
    path.write_bytes(image)
    profile = OT208Profile(entry=0x80, remap=False, nor_identification=False,
        assert_bootstrap=False, startup_config=False, timers=False, interrupts=False,
        boot_power=False, boot_inputs=False, security_engine=False, capture_frames=False)
    model = OT208Machine(path, profile)
    def unexpected(*args):
        raise AssertionError('functional byte read entered a device callback')
    monkeypatch.setattr(model.board, 'read', unexpected)
    return model


@pytest.mark.parametrize('address', [0x80400040, 0x580004F8, 0x5800021E, 0x80400018,
                                    0x80100010, 0x80020040, 0x80200000])
@pytest.mark.parametrize('reader', ['read', 'diagnostic_memory_read'])
def test_functional_and_diagnostic_byte_reads_reject_mmio_before_callbacks(machine, address, reader):
    sentinel = ('trap', 'preexisting diagnostic')
    machine.pending = sentinel
    with pytest.raises(Trap, match='MMIO or unmapped'):
        getattr(machine, reader)(address, 2)
    assert machine.pending is sentinel and machine._active_opaque_control is None


@pytest.mark.parametrize('reader', ['read', 'diagnostic_memory_read'])
def test_ordinary_actual_region_bounds_are_preserved_without_crossing_into_mmio(machine, reader):
    method = getattr(machine, reader)
    machine.map_region(0x7FFFF000, 0x1000, 'independent RAM adjacent to MMIO')
    machine.map_region(0x45000000, 5, 'independent short RAM')
    machine.write(0x45000000, b'abcde')
    assert method(0x45000000, 5) == b'abcde'
    assert method(0x08000080, 4) == struct.pack('<I', 0xEAFFFFFE)
    assert method(0x45000005, 0) == b''
    for address, size in ((0x7FFFFFFF, 2), (0x45000004, 2), (0x45000005, 1)):
        with pytest.raises(Trap, match='MMIO or unmapped'):
            method(address, size)


@pytest.mark.parametrize('reader', ['read', 'diagnostic_memory_read'])
@pytest.mark.parametrize('address,size', [(-1, 2), (0, -1), (True, 2), (0, True),
    (0.0, 2), (0, 2.0), (0xFFFFFFFF, 2), (0x100000001, 0)])
def test_invalid_byte_spans_reject_without_device_callbacks(machine, reader, address, size):
    with pytest.raises(ValueError, match='bounded 32-bit'):
        getattr(machine, reader)(address, size)


def test_readclear_status_is_available_only_through_explicit_device_interface(tmp_path):
    path = tmp_path / 'independent-gpt-functional.bin'
    path.write_bytes(bytes(0x1000))
    machine = OT208Machine(path, OT208Profile(remap=False, nor_identification=False,
        assert_bootstrap=False, boot_power=False, interrupts=False))
    machine.timers.status = 3
    for method in (machine.read, machine.diagnostic_memory_read):
        with pytest.raises(Trap, match='MMIO or unmapped'):
            method(0x80100010, 2)
        assert machine.timers.status == 3
    assert machine.board.read(0x80100010, 2) == 3
    assert machine.timers.status == 0


def test_functional_read_at_exact_native_pc_cannot_issue_an_opaque_representative(native_machine):
    machine, _ = native_machine()
    machine.cpu.set_reg(15, 0x080DA5D6)
    machine.cpu.set_reg(0, 0)
    for method in (machine.read, machine.diagnostic_memory_read):
        with pytest.raises(Trap, match='MMIO or unmapped'):
            method(0x80400040, 2)
    assert machine.opaque_afe_coefficients.reads == 0
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
