from pathlib import Path
import pytest
from w5200.flash import NorFlash

BASE, NV = 0x1000000, 0x1700000

def flash(**kwargs):
    return NorFlash(BASE, bytes(range(256)) * 16, NV, 256, sector_size=64, **kwargs)

def unlock(f, command):
    f.write(BASE + 0xaaa, 2, 0xaa)
    f.write(BASE + 0x555, 2, 0x55)
    f.write(BASE + 0xaaa, 2, command)

def program(f, address, size, value):
    unlock(f, 0xa0)
    f.write(address, size, value)

def erase(f, address):
    unlock(f, 0x80)
    f.write(BASE + 0xaaa, 2, 0xaa)
    f.write(BASE + 0x555, 2, 0x55)
    f.write(address, 2, 0x30)

def test_program_status_and_halfword_access():
    f = flash()
    program(f, NV + 2, 2, 0x1234)
    busy = f.read(NV + 2, 2)
    assert busy & 0x80 == 0x80  # complement of programmed DQ7
    assert busy & 0x20 == 0
    assert f.read(NV + 2, 2) == 0x1234
    assert f.data[2:4] == b'\x34\x12'

def test_nor_zero_to_one_fails_without_restoring_bits():
    f = flash(busy_reads=0)
    program(f, NV, 1, 0)
    program(f, NV, 1, 0xff)
    assert f.data[0] == 0
    status = f.read(NV, 1)
    assert status & 0x20
    assert status & 0x80 == 0
    f.write(NV, 1, 0xf0)
    assert f.read(NV, 1) == 0

def test_sector_erase_is_bounded_and_completes():
    f = flash()
    f.data[:] = b'\x00' * len(f.data)
    erase(f, NV + 70)
    assert f.read(NV + 70, 1) & 0xa0 == 0
    assert f.read(NV + 70, 1) == 0xff
    assert f.data[:64] == bytes(64)
    assert f.data[64:128] == b'\xff' * 64
    assert f.data[128:] == bytes(128)

def test_command_cycles_never_mutate_executable_image():
    f = flash()
    original = f.image
    unlock(f, 0xa0)
    f.write(BASE + 20, 2, 0)
    assert f.image == original
    assert f.read(BASE + 20, 2) & 0x20
    f.write(BASE, 2, 0xf0)
    assert f.read(BASE + 20, 2) == int.from_bytes(original[20:22], 'little')

def test_malformed_sequence_and_plain_store_do_not_program():
    f = flash()
    f.write(NV, 1, 0)
    f.write(BASE + 0xaaa, 2, 0xaa)
    f.write(BASE + 0x555, 2, 0x54)
    f.write(BASE + 0xaaa, 2, 0xa0)
    f.write(NV, 1, 0)
    assert f.data == b'\xff' * 256

def test_f0_in_program_phase_is_data():
    f = flash(busy_reads=0)
    program(f, NV, 1, 0xf0)
    assert f.read(NV, 1) == 0xf0

def test_persistence_fresh_read_only_and_size_validation(tmp_path):
    path = tmp_path / 'phone.nv'
    f = flash(path=path, busy_reads=0)
    program(f, NV, 1, 0x12)
    assert f.save()
    assert path.read_bytes()[0] == 0x12
    assert not list(tmp_path.glob('*.tmp'))
    assert flash(path=path).data[0] == 0x12
    protected = flash(path=path, read_only=True)
    program(protected, NV, 1, 0)
    assert protected.data[0] == 0x12
    assert protected.read(NV, 1) & 0x20
    assert not protected.save()
    fresh = flash(path=path, fresh=True)
    assert fresh.data[0] == 0xff
    assert fresh.save()
    assert path.read_bytes() == b'\xff' * 256
    path.write_bytes(b'bad size')
    with pytest.raises(ValueError, match='expected 256'):
        flash(path=path)

def test_wrong_width_and_unmapped_access_are_errors():
    f = flash()
    with pytest.raises(ValueError, match='width'):
        f.read(NV, 3)
    with pytest.raises(ValueError, match='Unmapped'):
        f.read(NV + 256, 1)