"""Native-call evidence reads ordinary memory only and supplies no output."""
import hashlib
import os
import struct
from types import SimpleNamespace

import pytest

from ot208 import security_operation as observer
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion


def fixture(monkeypatch, *, source=0x08000500, length=12, seed_pointer=0x40000020,
            sp=0x40000040, mode=15, destination=0x40000200, direction=7):
    image = bytearray((index * 13 + 7) & 255 for index in range(0x1000))
    immutable = bytes(image)
    ram = bytearray(0x1000)
    struct.pack_into('<I', ram, 0x20, 0x12345678)
    struct.pack_into('<2I', ram, 0x40, mode, destination)
    fingerprint = hashlib.sha256(image[0x100:0x100 + observer.WRAPPER_SIZE]).hexdigest()
    monkeypatch.setitem(observer.WRAPPERS, 'original', (0x100, fingerprint))
    regs = [direction, source, length, seed_pointer] + [0] * 9 + [sp, 0x08000101, 0x08000100]
    reads = []
    def read(address, count):
        reads.append((address, count))
        if 0x08000000 <= address <= address + count <= 0x08001000:
            return bytes(image[address - 0x08000000:address - 0x08000000 + count])
        if 0x40000000 <= address <= address + count <= 0x40001000:
            return bytes(ram[address - 0x40000000:address - 0x40000000 + count])
        raise AssertionError('observer attempted MMIO or an unmapped read')
    machine = SimpleNamespace(profile=OT208Profile(), cpu=SimpleNamespace(reg=lambda n: regs[n]),
                              security=SimpleNamespace(control=0xC00, seed_writes=0, source_writes=0, output_reads=0),
                              read=read, memory=SimpleNamespace(descriptors=[
                                  MemoryRegion(0x08000000, 0x1000, permissions='rx'),
                                  MemoryRegion(0x40000000, 0x1000)]),
                              firmware=SimpleNamespace(data=immutable))
    return machine, image, ram, reads


def test_captures_exact_raw_abi_effective_mode_digest_and_source_only_trailer(monkeypatch):
    machine, image, ram, reads = fixture(monkeypatch)
    before = bytes(image), bytes(ram)
    result = observer.capture_native_security_call(machine, 0x08000100)
    assert result['direction_selector'] == 7 and result['operation'] == 'decrypt'
    assert result['mode_word'] == 15 and result['mode'] == 14
    assert result['predicted_control'] == 0xC0E
    assert result['seed'] == 0x12345678
    assert result['destination'] == 0x40000200
    assert result['expected_output_words'] == 3 and result['trailing_source_only_zeros'] == 2
    assert result['source_file_offset'] == 0x500 and result['word_aligned']
    assert not result['source_destination_overlap']
    assert result['live_source_sha256'] == hashlib.sha256(image[0x500:0x50C]).hexdigest()
    assert result['status'] == 'attempted' and result['errors'] == []
    assert (bytes(image), bytes(ram)) == before
    assert all(not 0x80000000 <= address < 0xA0000000 for address, _ in reads)
    assert machine.security.output_reads == machine.security.source_writes == 0


def test_live_source_digest_is_distinct_from_immutable_input(monkeypatch):
    machine, image, _, _ = fixture(monkeypatch, direction=1, length=8)
    image[0x500] ^= 255
    result = observer.capture_native_security_call(machine, 0x08000100)
    assert result['operation'] == 'encrypt' and result['trailing_source_only_zeros'] == 0
    assert result['live_source_sha256'] != result['image_source_sha256']


@pytest.mark.parametrize('field', ['source', 'seed_pointer', 'sp', 'destination'])
def test_device_pointer_is_recorded_without_consuming_device_read(monkeypatch, field):
    machine, _, _, _ = fixture(monkeypatch, **{field: 0x801700D0})
    result = observer.capture_native_security_call(machine, 0x08000100)
    assert any('ordinary_memory' in error for error in result['errors'])
    if field == 'sp':
        assert result['word_aligned'] is None


@pytest.mark.parametrize('source,length,error', [(0xFFFFFFFC, 8, 'invalid_or_wrapping_extent'),
                                                (0x08000500, 0x400004, 'hash_bound_exceeded')])
def test_unreadable_extents_are_bounded_and_do_not_hash_devices(monkeypatch, source, length, error):
    machine, _, _, reads = fixture(monkeypatch, source=source, length=length)
    result = observer.capture_native_security_call(machine, 0x08000100)
    assert 'source:' + error in result['errors']
    assert 'live_source_sha256' not in result
    assert len(reads) == 3  # wrapper, stack and seed only


def test_unaligned_overlapping_source_is_labeled_as_memory_span_not_stream(monkeypatch):
    machine, _, _, _ = fixture(monkeypatch, source=0x40000201, destination=0x40000200)
    result = observer.capture_native_security_call(machine, 0x08000100)
    assert not result['word_aligned'] and result['source_destination_overlap']
    assert 'not observed BSRC stream' in result['source_digest_scope']


def test_wrong_wrapper_or_entry_diagnoses_variant_mismatch_before_abi_reads(monkeypatch):
    machine, image, _, reads = fixture(monkeypatch)
    with pytest.raises(Trap, match='entry disagrees'):
        observer.capture_native_security_call(machine, 0x08000102)
    assert reads == []
    image[0x100] ^= 255
    with pytest.raises(Trap, match='fingerprint'):
        observer.capture_native_security_call(machine, 0x08000100)
    assert len(reads) == 1


@pytest.mark.parametrize('variant,variable,pc,source,length,seed,mode,trailer', [
    ('original', 'OT208_FIRMWARE', 0x080D6A4C, 0x082825B0, 0x374, 0xDBF74290, 2, 2),
    ('alnl1-unlocked', 'OT208_UNLOCKED_FIRMWARE', 0x080D68DC, 0x083FA000, 0x808, 0xFEDCBA98, 14, 0),
])
def test_real_strict_call_inputs_are_captured_without_security_outputs(
        variant, variable, pc, source, length, seed, mode, trailer):
    value = os.environ.get(variable)
    if not value:
        pytest.skip(f'{variable} external input is not configured')
    machine = OT208Machine(value, OT208Profile(variant=variant, ram_size=0xA000))
    with pytest.raises(Trap, match='essential enabled cipher output'):
        machine.run(1000)
    assert machine.cpu.reg(15) == pc and machine.display.frame_count == 1
    assert machine.native_security_call_count == 1
    call = machine.diagnostic('diagnostic_stop')['native_security_calls'][0]
    assert (call['source'], call['length'], call['seed'], call['mode']) == (source, length, seed, mode)
    assert call['trailing_source_only_zeros'] == trailer
    assert call['live_source_sha256'] == call['image_source_sha256']
    assert call['word_aligned'] and not call['source_destination_overlap']
    assert call['engine_counts_at_entry'] == dict(seed_writes=0, source_writes=0, output_reads=0)
    assert call['errors'] == []
    assert machine.security.source_writes == 1 and machine.security.output_reads == 0
