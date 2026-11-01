"""Virtual boot responses require native release and consumed MCU patch input."""
import hashlib
import os
import struct

import pytest

from ot208 import dsp_boot_peer as boot
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    flags = [1] * 4 + [index & 1 for index in range(44)]
    pages = [0x100 + index for index in range(48)]
    addresses = [0x200 + 3 * index for index in range(48)]
    instructions = [0x00100000 + 1237 * index for index in range(48)]
    for address, values, code in zip(boot.TABLES, (flags, pages, addresses, instructions), ('H', 'H', 'H', 'I')):
        struct.pack_into('<48' + code, image, address - 0x08000000, *values)
    struct.pack_into('<8H', image, 0x236DC0, 4, 18, 32, 46, 18, 32, 46, 48)
    post_records = ((0x8030000C, 0), (0x5000008C, 0), (0x58000056, 0x9999))
    for index, record in enumerate((*post_records, (0, 0))):
        struct.pack_into('<IHH', image, boot.POST_TABLE - 0x08000000 + 8 * index, *record, 0)
    monkeypatch.setattr(boot, 'UNLOCKED_SHA256', digest(image))
    low, sram = bytearray(0x100000), bytearray(0xA000)
    struct.pack_into('<4I', low, 0xF82C, *boot.TABLES)
    trailer_sp = 0x40001000
    trailer = bytes.fromhex('0123456789abcdef1020304050607080')
    sram[0x1024:0x1034] = trailer
    struct.pack_into('<I', sram, 0x1044, 0x081979D9)
    reads = []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x40000000, sram), (0x08000000, image)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('boot peer attempted a device/unknown memory read')
    patch = {0x80310100: 0x303}
    for index in range(16):
        for lane, value in enumerate((pages[index], addresses[index], instructions[index] & 0xFFFF,
                                      instructions[index] >> 16)):
            patch[0x80310000 + 16 * index + 4 * lane] = value
    peer = boot.VirtualDSPBootPeer(image, memory_read=read, patch_backing=patch)
    records = [((0xA500 if flags[index] else 0x5A00) | (instructions[index] >> 16),
                instructions[index] & 0xFFFF, addresses[index], pages[index]) for index in range(48)]
    chunks = [records[4:18], records[18:32], records[32:46], records[46:48]]
    return dict(peer=peer, image=image, low=low, sram=sram, patch=patch, read=read, reads=reads,
                chunks=chunks, trailer=trailer, trailer_sp=trailer_sp)


def release(peer):
    peer.write_override(boot.SHARE1, 2, 0xC, pc=0x080EA91E)
    peer.write_override(boot.STATUS, 2, 0, pc=0x080EA93E)
    peer.write_override(boot.SHARE1, 2, 0xD, pc=0x080EA942)


def start(peer):
    release(peer)
    assert peer.read_override(boot.STATUS, 2, pc=0x08197558) == 0x5555
    peer.write_override(boot.STATUS, 2, 0, pc=0x08197560)


def stage(fixture, index):
    peer = fixture['peer']
    for record_index, record in enumerate(fixture['chunks'][index]):
        for lane, word in enumerate(record):
            peer.write_override(boot.BUFFER + 8 * record_index + 2 * lane, 2, word,
                                pc=boot.PATCH_STORE_PCS[lane])


def consume(fixture, index):
    peer = fixture['peer']
    if index == 0:
        peer.write_override(boot.CORE0_COMMAND, 2, 0x6666, pc=0x081979AE)
    peer.write_override(boot.PATCH_COMMAND, 2, 0x1111,
                        pc=0x081979B6 if index == 0 else 0x081979CA)
    assert peer.read_override(boot.PATCH_COMMAND, 2,
                              pc=0x081979B8 if index == 0 else 0x081979CC) == 0


def first_three(fixture):
    start(fixture['peer'])
    for index in range(3):
        stage(fixture, index)
        consume(fixture, index)


def trailer(fixture):
    for index in range(8):
        fixture['peer'].write_override(boot.BUFFER + 16 + 2 * index, 2,
            int.from_bytes(fixture['trailer'][2 * index:2 * index + 2], 'little'),
            pc=boot.TRAILER_PC, sp=fixture['trailer_sp'])


def complete(fixture):
    peer = fixture['peer']
    first_three(fixture)
    stage(fixture, 3)
    trailer(fixture)
    peer.write_override(boot.PATCH_COMMAND, 2, 0x2222, pc=0x081979DE)
    peer.write_override(boot.CORE0_COMMAND, 2, 0x6666, pc=0x0819756A)
    peer.write_override(boot.CORE1_COMMAND, 2, 0x6666, pc=0x08197570)
    assert peer.read_override(boot.STATUS, 2, pc=0x08197572) == 0x5555


def test_initial_ready_is_causal_not_a_constant_or_early_boot_reset_side_effect(fixture):
    peer = fixture['peer']
    with pytest.raises(Trap, match='validated release'):
        peer.read_override(boot.STATUS, 2, pc=0x08197558)
    for value, pc in ((0xC, 0x081D3208), (0xD, 0x081D320C), (0xE, 0x081D3216), (0xF, 0x081D321A)):
        assert not peer.write_override(boot.SHARE1, 2, value, pc=pc)
    assert peer.phase == 'inactive'
    with pytest.raises(Trap):
        peer.write_override(boot.SHARE1, 2, 0xD, pc=0x080EA942)
    release(peer)
    assert peer.read_override(boot.STATUS, 2, pc=0x08197558) == 0x5555
    assert peer.patch_records == ()
    with pytest.raises(Trap, match='mailbox/algorithm'):
        peer.read_override(boot.STATUS, 2, pc=0x08197559)


def test_complete_exchange_stores_validated_patch_records_and_actual_native_trailer(fixture):
    peer = fixture['peer']
    first_three(fixture)
    assert len(peer.patch_records) == 42
    stage(fixture, 3)
    with pytest.raises(Trap, match='lacks the validated MCU trailer'):
        peer.write_override(boot.PATCH_COMMAND, 2, 0x2222, pc=0x081979DE)
    trailer(fixture)
    peer.write_override(boot.PATCH_COMMAND, 2, 0x2222, pc=0x081979DE)
    with pytest.raises(Trap, match='precedes validated'):
        peer.read_override(boot.STATUS, 2, pc=0x08197572)
    peer.write_override(boot.CORE0_COMMAND, 2, 0x6666, pc=0x0819756A)
    with pytest.raises(Trap):
        peer.read_override(boot.STATUS, 2, pc=0x08197572)
    peer.write_override(boot.CORE1_COMMAND, 2, 0x6666, pc=0x08197570)
    assert peer.read_override(boot.STATUS, 2, pc=0x08197572) == 0x5555
    assert peer.patch_records == tuple(record for chunk in fixture['chunks'] for record in chunk)
    state = peer.snapshot()
    assert state['completed_control_exchange'] and state['consumed_patch_records'] == 44
    assert state['chunk_ack_reads'] == 3 and state['native_trailer_halfwords'] == 8
    assert state['native_trailer_sha256'] == digest(fixture['trailer'])
    assert state['dsp_isa_execution'] == 'not implemented'
    assert all(not 0x50000000 <= address < 0x70000000 for address, _ in fixture['reads'])


@pytest.mark.parametrize('target', ['image', 'patch', 'pointers'])
def test_changed_native_code_patch_configuration_or_getter_blocks_any_response(fixture, target):
    peer = fixture['peer']
    if target == 'image':
        fixture['image'][0xEA908] ^= 1
    elif target == 'patch':
        fixture['patch'][0x80310000] ^= 1
    else:
        fixture['low'][0xF82C] ^= 4
    with pytest.raises(Trap):
        release(peer)
    assert peer.phase == 'inactive' and peer.initial_ready_reads == 0


def test_no_chunk_acknowledgement_before_complete_exact_source_order_and_loader_command(fixture):
    peer = fixture['peer']
    start(peer)
    with pytest.raises(Trap, match='no consumed request'):
        peer.read_override(boot.PATCH_COMMAND, 2, pc=0x081979B8)
    with pytest.raises(Trap, match='complete declared chunk'):
        peer.write_override(boot.PATCH_COMMAND, 2, 0x1111, pc=0x081979B6)
    first = fixture['chunks'][0][0][0]
    for address, value, pc in ((boot.BUFFER, first ^ 1, boot.PATCH_STORE_PCS[0]),
                               (boot.BUFFER + 2, first, boot.PATCH_STORE_PCS[0]),
                               (boot.BUFFER, first, boot.PATCH_STORE_PCS[1])):
        with pytest.raises(Trap, match='record mismatch'):
            peer.write_override(address, 2, value, pc=pc)
    assert peer.snapshot()['staged_record_halfwords'] == 0
    stage(fixture, 0)
    with pytest.raises(Trap):
        peer.write_override(boot.PATCH_COMMAND, 2, 0x1111, pc=0x081979B6)
    assert peer.patch_records == ()
    consume(fixture, 0)
    assert len(peer.patch_records) == 14


@pytest.mark.parametrize('failure', ['missing_sp', 'wrong_sp', 'caller', 'source_change', 'wrong_word'])
def test_final_trailer_requires_bounded_actual_native_stack_and_every_authored_word(fixture, failure):
    peer = fixture['peer']
    first_three(fixture)
    stage(fixture, 3)
    sp = fixture['trailer_sp']
    value = int.from_bytes(fixture['trailer'][:2], 'little')
    if failure == 'missing_sp':
        sp = None
    elif failure == 'wrong_sp':
        sp = 0x50000000
    elif failure == 'caller':
        fixture['sram'][0x1044] ^= 1
    elif failure == 'source_change':
        peer.write_override(boot.BUFFER + 16, 2, value, pc=boot.TRAILER_PC, sp=sp)
        fixture['sram'][0x1024] ^= 1
        value = int.from_bytes(fixture['trailer'][2:4], 'little')
    else:
        value ^= 1
    with pytest.raises(Trap):
        peer.write_override(boot.BUFFER + (18 if failure == 'source_change' else 16), 2, value,
                            pc=boot.TRAILER_PC, sp=sp)
    assert len(peer.patch_records) == 42 and peer.phase == 'patches'


@pytest.mark.parametrize('width', [1, 4, True])
def test_control_and_buffer_access_widths_remain_halfword_exact(fixture, width):
    peer = fixture['peer']
    with pytest.raises(Trap, match='aligned halfword'):
        peer.write_override(boot.SHARE1, width, 0xC, pc=0x080EA91E)
    with pytest.raises(Trap, match='aligned halfword'):
        peer.read_override(boot.STATUS, width, pc=0x08197558)


def test_only_mcu_authored_buffer_data_is_readable_and_unknown_algorithms_stay_unowned(fixture):
    peer = fixture['peer']
    start(peer)
    with pytest.raises(Trap, match='unwritten'):
        peer.read_override(boot.BUFFER, 2, pc=0)
    word = fixture['chunks'][0][0][0]
    peer.write_override(boot.BUFFER, 2, word, pc=boot.PATCH_STORE_PCS[0])
    assert peer.read_override(boot.BUFFER, 2, pc=0) == word
    for address in (0x58000000, 0x50000004, 0x50000080, 0x50000100, 0x58000100, 0x80320000):
        assert peer.read_override(address, 2, pc=0) is None
        assert not peer.write_override(address, 2, 0, pc=0)


def test_factory_requires_verified_image_and_complete_native_patch_source_layout(fixture, monkeypatch):
    image = fixture['image']
    with pytest.raises(ValueError, match='identity mismatch'):
        boot.VirtualDSPBootPeer(image[:-1], memory_read=fixture['read'], patch_backing=fixture['patch'])
    image[0x236DC0] = 5
    monkeypatch.setattr(boot, 'UNLOCKED_SHA256', digest(image))
    with pytest.raises(ValueError, match='layout mismatch'):
        boot.VirtualDSPBootPeer(image, memory_read=fixture['read'], patch_backing=fixture['patch'])


def test_post_ready_table_retains_only_the_ordered_native_external_configuration(fixture):
    peer = fixture['peer']
    complete(fixture)
    with pytest.raises(Trap, match='no MCU-authored value'):
        peer.read_override(0x58000056, 2, pc=0)
    original = peer.read_override(boot.BUFFER, 2, pc=0)
    assert original == fixture['chunks'][3][0][0]
    for address, value in ((0x8030000C, 0), (boot.BUFFER, 0), (0x58000056, 0x9999)):
        assert peer.write_override(address, 2, value, pc=boot.POST_STORE_PC)
        assert peer.read_override(address, 2, pc=0) == value
    state = peer.snapshot()
    assert state['post_ready_table_applied'] == state['post_ready_table_records'] == 3
    assert state['post_ready_table_complete']
    assert state['completed_control_exchange'] and len(peer.patch_records) == 44
    assert peer.read_override(0x60100000, 2, pc=0x081976A6) is None
    with pytest.raises(Trap):
        peer.write_override(0x8030000C, 2, 0, pc=boot.POST_STORE_PC)


@pytest.mark.parametrize('failure', ['before_boot', 'order', 'value', 'pc', 'width', 'code', 'table', 'later_change'])
def test_post_ready_table_has_no_early_fallback_or_unknown_configuration_acceptance(fixture, failure):
    peer = fixture['peer']
    if failure != 'before_boot':
        complete(fixture)
    address, value, width, pc = 0x8030000C, 0, 2, boot.POST_STORE_PC
    if failure == 'order':
        address = boot.BUFFER
    elif failure == 'value':
        value = 1
    elif failure == 'pc':
        pc += 2
    elif failure == 'width':
        width = 4
    elif failure == 'code':
        fixture['image'][0x197578] ^= 1
    elif failure == 'table':
        fixture['image'][0x26DEB8] ^= 2
    elif failure == 'later_change':
        peer.write_override(address, width, value, pc=pc)
        address = boot.BUFFER
        fixture['image'][0x26DEC0] ^= 2
    with pytest.raises(Trap):
        peer.write_override(address, width, value, pc=pc)
    assert peer.post_table_index == (1 if failure == 'later_change' else 0)


def test_real_external_patch_serialization_matches_independent_raw_evidence_hashes():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    image, _ = load_unlocked(path)
    peer = boot.VirtualDSPBootPeer(image.data, memory_read=lambda *args: b'', patch_backing={})
    assert [digest(chunk) for chunk in peer._chunk_bytes] == [
        '874f24ec6f091d2a2fdd0c6b8cb6a97fae0e818874a29fb04161101197285680',
        '234e91dc5f9c3601eda39125d87b853aed212864cf41518a8505ecf303136a2d',
        'e079b316fe030b2ea862393966626ab3f0fd90c7d6db6efecb2fc26bd687086d',
        '605dd30caf8e1cc7438756294d135e4ce0e63050fa9d8986a12637f2719b2231']
    assert len(peer._post_records) == 129
    assert digest(peer._post_table_bytes) == '7810c89d3ff5419ad8917112208d14886f4ad4298f0fedc5b8d3fe42ddbdde94'
