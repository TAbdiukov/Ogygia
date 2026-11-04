"""Native NVRAM provenance uses ordinary reads, never guest patches/SE output."""
import hashlib
import struct
from types import SimpleNamespace

import pytest

from ot208 import nvram_context as context
from ot208.security_operation import WRAPPERS, WRAPPER_SIZE
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion


def fixture(monkeypatch, action='create', *, size=6, count=1):
    flash = bytearray(b'\xA5' * 0x200000)
    ram, sram = bytearray(0x20000), bytearray(0x1000)
    reads = []
    regions = ((0, ram), (0x40000000, sram), (0x08000000, flash))

    def memory(address, length):
        for base, data in regions:
            if base <= address <= address + length <= base + len(data):
                return data, address - base
        raise AssertionError('attempted unmapped/device access')

    def read(address, length):
        reads.append((address, length))
        data, offset = memory(address, length)
        return bytes(data[offset:offset + length])

    def write(address, data):
        memory_data, offset = memory(address, len(data))
        memory_data[offset:offset + len(data)] = data

    def word(address, value):
        write(address, struct.pack('<I', value))

    for name, (address, length, _) in context.CODE_SPANS.items():
        monkeypatch.setitem(context.CODE_SPANS, name, (
            address, length, hashlib.sha256(read(address, length)).hexdigest()))
    entry = 0x080D685C
    monkeypatch.setitem(WRAPPERS, 'alnl1-unlocked', (
        0xD685C, hashlib.sha256(read(entry, WRAPPER_SIZE)).hexdigest()))
    stack, source, seed_pointer = 0x40000100, 0x10000, 0x2020
    frame = stack + 0x18
    stride = size + 2 + ((size + 2) & 3)
    data = bytes((index * 73 + 251) & 255 for index in range(size))
    checksum = bytes((sum(data[::2]) & 255, sum(data[1::2]) & 255))
    payload = data + checksum + bytes(stride - size - 2)
    if action == 'read':
        payload *= count
    write(source, payload)
    write(0x11000, data)
    word(0x6704, 0x2000)
    word(0x2014, seed_pointer)
    word(seed_pointer, 0x12345678)
    word(stack, 14)
    word(stack + 4, source)
    caller = {'create': 0x081F6229, 'update': 0x081F6387, 'read': 0x081F5FBF}[action]
    word(stack + 0x14, caller)
    path = context.PATH_PREFIX + 'ST33A000'
    path_pointer = 0x3000 if action == 'read' else frame + 0x24
    write(path_pointer, path.encode('utf-16-le') + b'\0\0')
    if action == 'read':
        for offset, value in ((0x2C, path_pointer), (0x30, 1), (0x34, count),
                              (0x38, size), (0x58, 0x40), (0x4C, 0x081F5E51),
                              (0x24, stride), (0x10, (size + 2) & 3),
                              (0x1C, len(payload))):
            word(frame + offset, value)
    else:
        write(0x3100, b'ST33A000\0')
        for offset, value in ((0x7C, 0x11000), (0x80, 0x3100), (0x84, count),
                              (0x88, size), (0xA0, 0x40),
                              (0xA4, 1 if action == 'create' else 0),
                              (0x9C, 0x081489CF), (0x1C, (size + 2) & 3)):
            word(frame + offset, value)
        if action == 'create':
            word(frame + 0x6C, source)
            word(frame + 0x74, stride)
        else:
            word(stack + 0x10, source)
            word(stack + 0x0C, len(payload))
    direction = 0 if action == 'read' else 1
    registers = [direction, source, len(payload), seed_pointer] + [0] * 9 + [stack, 0x080D691F, entry]
    fields = dict(pc=entry, lr=registers[14], sp=stack, arguments=registers[:4],
                  mode_word=14, mode=14, direction_selector=direction,
                  operation='decrypt' if action == 'read' else 'encrypt',
                  source=source, length=len(payload), seed_pointer=seed_pointer,
                  destination=source, seed=0x12345678, errors=[],
                  live_source_sha256=hashlib.sha256(payload).hexdigest())
    machine = SimpleNamespace(
        profile=SimpleNamespace(variant='alnl1-unlocked', image_base=0x08000000),
        cpu=SimpleNamespace(reg=lambda index: registers[index]), read=read,
        memory=SimpleNamespace(descriptors=[MemoryRegion(0, len(ram)),
            MemoryRegion(0x40000000, len(sram)),
            MemoryRegion(0x08000000, len(flash), permissions='rx')]))
    reads.clear()
    return SimpleNamespace(machine=machine, fields=fields, word=word, write=write,
                           registers=registers, reads=reads, flash=flash, ram=ram,
                           sram=sram, source=source, stack=stack, frame=frame,
                           payload=payload, path_pointer=path_pointer)


@pytest.mark.parametrize('action', ['create', 'update', 'read'])
def test_valid_native_record_context_is_read_only(monkeypatch, action):
    item = fixture(monkeypatch, action)
    before = bytes(item.flash), bytes(item.ram), bytes(item.sram)
    payload, result = context.capture_native_nvram_context(item.machine, item.fields)
    assert payload == item.payload
    assert result['kind'] == 'native-nvram' and result['validated'] is True
    assert result['path'] == context.PATH_PREFIX + 'ST33A000'
    assert result['basename'] == 'ST33A000' and result['action'] == action
    assert result['frame_sp'] == item.stack + 0x18
    assert result['record_size'] == 6 and result['packed_record_size'] == 8
    assert result['record_index_or_count'] == 1 and result['encrypted'] is True
    assert result.get('created_in_runtime', False) is (action == 'create')
    assert (bytes(item.flash), bytes(item.ram), bytes(item.sram)) == before
    assert all(not 0x80000000 <= address < 0xA0000000 for address, _ in item.reads)


def test_native_create_call_encodes_one_record_even_with_larger_file_count(monkeypatch):
    item = fixture(monkeypatch, count=4)
    payload, result = context.capture_native_nvram_context(item.machine, item.fields)
    assert len(payload) == result['packed_record_size'] == 8
    assert result['record_index_or_count'] == 4


def test_native_padding_follows_checksum_and_read_can_describe_batch(monkeypatch):
    item = fixture(monkeypatch, size=4)
    payload, result = context.capture_native_nvram_context(item.machine, item.fields)
    assert len(payload) == 8 and payload[6:] == b'\0\0'
    assert result['record_size'] == 4
    item = fixture(monkeypatch, 'read', count=2)
    payload, result = context.capture_native_nvram_context(item.machine, item.fields)
    assert len(payload) == 16 and result['record_index_or_count'] == 2
    # A context identifies native read I/O. The codec registry still must
    # reject ciphertext not previously issued by this runtime.
    assert 'created_in_runtime' not in result


@pytest.mark.parametrize('name', ['mode_wrapper', 'write', 'read', 'SE'])
def test_changed_native_code_rejects_before_any_data_can_be_authorized(monkeypatch, name):
    item = fixture(monkeypatch, 'read' if name == 'read' else 'create')
    address = 0x080D685C if name == 'SE' else context.CODE_SPANS[name][0]
    item.flash[address - 0x08000000] ^= 1
    with pytest.raises(Trap, match='fingerprint'):
        context.capture_native_nvram_context(item.machine, item.fields)


@pytest.mark.parametrize('field,value', [
    ('pc', 0x080D685E), ('lr', 0x080D6921), ('sp', 0x40000104),
    ('arguments', [1, 0x10004, 8, 0x2020]), ('mode', 2), ('mode_word', 15),
    ('direction_selector', 7), ('operation', 'decrypt'), ('source', 0x10004),
    ('length', 12), ('seed_pointer', 0x2024), ('destination', 0x10004),
    ('seed', 0), ('live_source_sha256', '0' * 64), ('errors', ['invalid'])])
def test_stale_or_incompatible_observer_fields_are_rejected(monkeypatch, field, value):
    item = fixture(monkeypatch)
    item.fields[field] = value
    with pytest.raises(Trap):
        context.capture_native_nvram_context(item.machine, item.fields)


@pytest.mark.parametrize('offset,value', [(0, 15), (4, 0x10004)])
def test_changed_mode_wrapper_stack_is_rejected(monkeypatch, offset, value):
    item = fixture(monkeypatch)
    item.word(item.stack + offset, value)
    with pytest.raises(Trap):
        context.capture_native_nvram_context(item.machine, item.fields)


@pytest.mark.parametrize('offset,value', [
    (0xA4, 0), (0xA4, 2), (0xA0, 0), (0x84, 0), (0x88, 0x10000),
    (0x6C, 0x10004), (0x74, 12), (0x1C, 2), (0x80, 0x801700D0)])
def test_wrong_native_write_arguments_and_prepared_extent_reject(monkeypatch, offset, value):
    item = fixture(monkeypatch)
    item.word(item.frame + offset, value)
    with pytest.raises(Trap):
        context.capture_native_nvram_context(item.machine, item.fields)


@pytest.mark.parametrize('offset,value', [
    (0x30, 0), (0x34, 2), (0x38, 4), (0x58, 0),
    (0x24, 12), (0x10, 2), (0x1C, 4), (0x2C, 0x801700D0)])
def test_wrong_native_read_layout_and_incomplete_files_reject(monkeypatch, offset, value):
    item = fixture(monkeypatch, 'read')
    item.word(item.frame + offset, value)
    with pytest.raises(Trap):
        context.capture_native_nvram_context(item.machine, item.fields)


@pytest.mark.parametrize('path', ['Z:\\NVRAM\\NVD_DATA\\..\\x',
                                'C:\\NVRAM\\NVD_DATA\\ST33A000',
                                'Z:\\NVRAM\\NVD_DATA\\st33a000'])
def test_paths_are_confined_to_native_directory_and_basenames(monkeypatch, path):
    item = fixture(monkeypatch)
    item.write(item.path_pointer, bytes(64))
    item.write(item.path_pointer, path.encode('utf-16-le') + b'\0\0')
    with pytest.raises(Trap, match='pathname'):
        context.capture_native_nvram_context(item.machine, item.fields)


def test_unterminated_path_and_disagreeing_ascii_name_reject(monkeypatch):
    item = fixture(monkeypatch)
    item.write(item.path_pointer, b'A\0' * 32)
    with pytest.raises(Trap, match='unterminated'):
        context.capture_native_nvram_context(item.machine, item.fields)
    item = fixture(monkeypatch)
    item.write(0x3100, b'ST33B000\0')
    with pytest.raises(Trap, match='basename'):
        context.capture_native_nvram_context(item.machine, item.fields)


@pytest.mark.parametrize('mutation', ['source', 'checksum', 'padding', 'original'])
def test_create_requires_live_native_payload_checksum_and_zero_padding(monkeypatch, mutation):
    item = fixture(monkeypatch, size=4)
    if mutation == 'original':
        item.ram[0x11000] ^= 1
    else:
        index = {'source': 0, 'checksum': 4, 'padding': 6}[mutation]
        item.ram[item.source + index] ^= 1
        # Keep observer digest current to exercise the record-specific check.
        item.fields['live_source_sha256'] = hashlib.sha256(
            item.ram[item.source:item.source + 8]).hexdigest()
    with pytest.raises(Trap, match='payload/checksum/padding'):
        context.capture_native_nvram_context(item.machine, item.fields)


def test_wrong_seed_object_or_device_pointer_never_reads_device(monkeypatch):
    item = fixture(monkeypatch)
    item.word(0x2014, 0x2024)
    with pytest.raises(Trap, match='seed pointer'):
        context.capture_native_nvram_context(item.machine, item.fields)
    item.word(0x6704, 0x801700C0)
    with pytest.raises(Trap, match='ordinary_memory'):
        context.capture_native_nvram_context(item.machine, item.fields)
    assert all(not 0x80000000 <= address < 0xA0000000 for address, _ in item.reads)


def test_read_only_source_and_wrong_variant_reject(monkeypatch):
    item = fixture(monkeypatch)
    item.machine.memory.descriptors[0] = MemoryRegion(0, len(item.ram), permissions='r')
    with pytest.raises(Trap, match='writable_ordinary_memory'):
        context.capture_native_nvram_context(item.machine, item.fields)
    item.machine.profile.variant = 'original'
    with pytest.raises(Trap, match='unlocked'):
        context.capture_native_nvram_context(item.machine, item.fields)


@pytest.mark.parametrize('action', ['create', 'update', 'read'])
@pytest.mark.parametrize('caller', [0, 0x08000001, 0x081F622B, 0xFFFFFFFF])
def test_unseen_callers_use_argument_decoding_without_registration(monkeypatch, action, caller):
    item = fixture(monkeypatch, action)
    item.registers[14] = item.fields['lr'] = caller
    item.word(item.stack + 0x14, caller)
    item.word(item.frame + (0x4C if action == 'read' else 0x9C), caller)
    before = bytes(item.ram), bytes(item.sram), bytes(item.flash)
    payload, result = context.capture_native_nvram_context(item.machine, item.fields)
    assert payload == item.payload and result['action'] == action
    assert result['caller_lr'] == result['outer_caller_lr'] == caller
    assert (bytes(item.ram), bytes(item.sram), bytes(item.flash)) == before


@pytest.mark.parametrize('action', ['create', 'update', 'read'])
def test_global_evidenced_blacklist_reaches_native_adapter_outer_caller(monkeypatch, action):
    from ot208 import hle_access
    item = fixture(monkeypatch, action)
    caller = 0x12345679
    item.word(item.frame + (0x4C if action == 'read' else 0x9C), caller)
    denial = hle_access.HLEAccessDenial('virtual-nvram.' + action, caller,
        'synthetic misuse fixture', 'test fixture, not an actual firmware finding')
    monkeypatch.setattr(hle_access, 'HLE_ACCESS', hle_access.HLEAccessPolicy((denial,)))
    before = bytes(item.ram), bytes(item.sram), bytes(item.flash)
    with pytest.raises(Trap, match='access denied.*synthetic misuse fixture'):
        context.capture_native_nvram_context(item.machine, item.fields)
    assert (bytes(item.ram), bytes(item.sram), bytes(item.flash)) == before
