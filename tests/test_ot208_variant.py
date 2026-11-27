"""Explicit external scatter intake must not replace the original image silently."""
import hashlib
import json
import os
from pathlib import Path
from collections import deque
from types import SimpleNamespace

import pytest

from ot208 import firmware, variant
from ot208.machine import OT208Machine, OT208Board
from ot208.profile import OT208Profile, load_profile
from ot208.tdma_clock import TDMAClock
from phoneemu.errors import Trap


def synthetic_package(tmp_path, monkeypatch):
    sections = []
    mapping = [('ROM', 0x08000000, b'independent reset sample'),
               ('CUSTPACK_ROM', 0x08283800, b'asset sample'),
               ('STUDYPARA_ROM', 0x083F8000, b'study sample'),
               ('JUMP_TABLE', 0x083F9000, b'jump sample'),
               ('SECURE_RO', 0x083FA000, b'secure sample')]
    scatter = '\n'.join(f'{"__HIDDEN_SECURE_RO" if name == "SECURE_RO" else name} {address:#010x} 0x1000'
                        for name, address, _ in mapping).encode()
    (tmp_path / 'scat.sca').write_bytes(scatter)
    monkeypatch.setattr(variant, 'SCATTER_SHA256', hashlib.sha256(scatter).hexdigest())
    monkeypatch.setattr(variant, 'SCATTER_SIZE', len(scatter))
    composed = bytearray(b'\xff' * 0x400000)
    for name, address, data in mapping:
        (tmp_path / name).write_bytes(data)
        sections.append((name, address, len(data), hashlib.sha256(data).hexdigest()))
        offset = address - 0x08000000
        composed[offset:offset + len(data)] = data
    monkeypatch.setattr(variant, 'SECTIONS', tuple(sections))
    monkeypatch.setattr(variant, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(composed).hexdigest())
    return mapping


def test_scatter_sections_keep_every_byte_and_only_unprovided_gaps_are_erased(tmp_path, monkeypatch):
    mapping = synthetic_package(tmp_path, monkeypatch)
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    image, metadata = variant.load_unlocked(tmp_path)
    assert len(image.data) == 0x400000 and image.base == 0x08000000
    assert image.format == 'ot208-unlocked-scatter'
    assert metadata['variant'] == 'alnl1-unlocked'
    for name, address, data in mapping:
        offset = address - image.base
        assert image.data[offset:offset + len(data)] == data
        assert image.data[offset + len(data)] == 0xFF
    assert metadata['composed_sha256'] == hashlib.sha256(image.data).hexdigest()
    assert metadata['original_cipher_plaintext'] == 'NOT ESTABLISHED'
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before
    assert variant.load_unlocked(tmp_path / 'ROM')[0].data == image.data


def test_archive_and_folder_use_hashes_and_share_the_same_image(tmp_path, monkeypatch):
    from py7zr import SevenZipFile

    directory = tmp_path / 'renamed-folder'
    directory.mkdir()
    synthetic_package(directory, monkeypatch)
    archive = tmp_path / 'renamed-container.data'
    with SevenZipFile(archive, 'w') as writer:
        for member in directory.iterdir():
            writer.write(member, member.name)
    original = archive.read_bytes()
    monkeypatch.setattr(variant, 'ARCHIVE_SIZE', len(original))
    monkeypatch.setattr(variant, 'ARCHIVE_SHA256', hashlib.sha256(original).hexdigest())

    assert firmware.is_ot208(directory) and firmware.is_ot208(archive)
    folder_image, folder_metadata = variant.load_unlocked(directory)
    archive_image, archive_metadata = variant.load_unlocked(archive)
    assert folder_image.data == archive_image.data
    assert archive_metadata['composed_sha256'] == folder_metadata['composed_sha256']
    assert archive_metadata['archive_sha256'] == variant.ARCHIVE_SHA256
    assert archive_image.path == archive and archive_metadata['scatter_path'] == str(archive)
    assert all(record['path'] == str(archive) for record in archive_metadata['inputs'])
    assert archive.read_bytes() == original

    archive.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    assert not firmware.is_ot208(archive)
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        variant.load_unlocked(archive)


@pytest.mark.parametrize('name', ['ROM', 'CUSTPACK_ROM', 'STUDYPARA_ROM', 'JUMP_TABLE', 'SECURE_RO'])
def test_each_external_section_is_hash_guarded(tmp_path, monkeypatch, name):
    synthetic_package(tmp_path, monkeypatch)
    path = tmp_path / name
    data = bytearray(path.read_bytes())
    data[0] ^= 1
    path.write_bytes(data)
    assert not firmware.is_ot208(tmp_path)
    with pytest.raises(ValueError, match=f'{name} identity mismatch'):
        variant.load_unlocked(tmp_path)


def test_scatter_path_mapping_and_hash_are_both_checked(tmp_path, monkeypatch):
    synthetic_package(tmp_path, monkeypatch)
    scatter = tmp_path / 'scat.sca'
    scatter.write_bytes(scatter.read_bytes().replace(b'0x083fa000', b'0x083fa004'))
    with pytest.raises(ValueError, match='scatter identity mismatch'):
        variant.load_unlocked(tmp_path)
    monkeypatch.setattr(variant, 'SCATTER_SHA256', hashlib.sha256(scatter.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match='evidenced SECURE_RO mapping'):
        variant.load_unlocked(tmp_path)
    with pytest.raises(ValueError, match='external directory, ROM, or original 7z'):
        variant.load_unlocked(tmp_path / 'SECURE_RO')


def test_overlapping_or_out_of_flash_sections_are_rejected(tmp_path):
    (tmp_path / 'a').write_bytes(b'abcd')
    digest = hashlib.sha256(b'abcd').hexdigest()
    for sections, message in [
        ((('a', 0x08000000, 4, digest), ('a', 0x08000002, 4, digest)), 'overlaps'),
        ((('a', 0x07FFFFFF, 4, digest),), 'outside'),
        ((('a', 0x083FFFFE, 4, digest),), 'outside'),
    ]:
        with pytest.raises(ValueError, match=message):
            variant._assemble(tmp_path, sections)


def test_variant_selection_is_explicit_and_requires_evidenced_sram_capacity():
    assert OT208Profile().variant == 'original'
    with pytest.raises(ValueError, match='explicit ram_size'):
        OT208Profile(variant='alnl1-unlocked')
    with pytest.raises(ValueError, match='variant must'):
        OT208Profile(variant='guess')
    with pytest.raises(ValueError, match='unsigned 32-bit'):
        OT208Profile(variant='alnl1-unlocked', ram_size='bad')
    selected = load_profile(overrides=['variant=alnl1-unlocked', 'ram_size=0xa000'])
    assert selected.variant == 'alnl1-unlocked' and selected.ram_size == 0xA000


def test_virtual_identity_uses_only_guarded_external_native_default(monkeypatch):
    image = bytearray(b'\xFF' * 0x400000)
    payload = bytes(range(variant.IDENTITY_DEFAULT_SIZE))
    offset = variant.IDENTITY_DEFAULT_OFFSET
    image[offset:offset + len(payload)] = payload
    monkeypatch.setattr(variant, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    monkeypatch.setattr(variant, 'IDENTITY_DEFAULT_SHA256', hashlib.sha256(payload).hexdigest())
    result = variant.unlocked_identity_default(memoryview(image))
    assert result == payload and isinstance(result, bytes)
    image[offset] ^= 255
    assert result == payload
    with pytest.raises(ValueError, match='unlocked image identity'):
        variant.unlocked_identity_default(image)
    monkeypatch.setattr(variant, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    with pytest.raises(ValueError, match='native default identity'):
        variant.unlocked_identity_default(image)
    for value in (None, 'path', b'short image'):
        with pytest.raises(ValueError):
            variant.unlocked_identity_default(value)


def test_real_unlocked_identity_slot_is_initialized_from_native_external_default():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    machine = OT208Machine(value, load_profile('profiles/ot208-unlocked.toml'))
    start = variant.IDENTITY_DEFAULT_OFFSET
    original = machine.firmware.data[start:start + variant.IDENTITY_DEFAULT_SIZE]
    expected = variant.unlocked_virtual_identity(machine.firmware.data)
    assert expected[:7] == original[:7] and expected[8:] == original[8:]
    assert expected[7] == variant.native_imei_check_digit(original[:7])
    assert machine.flash.secsi_regions == ((0x100, 0x10A, expected),)
    assert 'virtual test identity' in machine.flash.secsi_policy
    assert hashlib.sha256(original).hexdigest() == variant.IDENTITY_DEFAULT_SHA256
    assert machine.flash.snapshot()['secsi']['factory_identity'] == 'UNKNOWN'


@pytest.mark.parametrize('prefix,expected', [(bytes(7), 0), (bytes([0x12]) * 7, 2),
                                            (bytes([0x99]) * 7, 4)])
def test_native_virtual_identity_check_digit(prefix, expected):
    assert variant.native_imei_check_digit(prefix) == expected


@pytest.mark.parametrize('prefix', [b'short', bytes(8), bytes([0xFA]) * 7, None])
def test_virtual_identity_rejects_non_decimal_or_wrong_length_prefix(prefix):
    with pytest.raises(ValueError):
        variant.native_imei_check_digit(prefix)


def test_real_unlocked_native_bootstrap_and_first_frame():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    machine = OT208Machine(value, OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                                              boot_power=True), stop_at='first_native_frame')
    assert machine.run(1000) == 'first_native_frame'
    assert machine.milestones['native_scatterload_complete']
    assert machine.variant_metadata['variant'] == 'alnl1-unlocked'
    assert machine.security.output_reads == 0
    assert machine.u32(0x42DD8) == 0x0823C1E8
    # The old assertion callback PC is ordinary code in this variant; the new
    # callback is installed at 0x081D3EAC without replacing guest instructions.
    assert machine.read(0x081D4108, 2) == machine.firmware.data[0x1D4108:0x1D410A]
    assert machine.cpu.reg(15) == 0x081A2AD4
    assert machine.first_frame is not None
    assert machine.display.frame_count == 1
    assert machine.first_frame.metadata['native_sha256'] == '00685ba3d45332ca9a5d6c459a643ab70e38b2f2618361d21a4b56812c837885'
    assert machine.variant_metadata['original_cipher_plaintext'] == 'NOT ESTABLISHED'
    assert machine.flash.writable_regions == ((0x3A0000, 0x3F8000),)


def test_real_unlocked_native_user_storage_initialization_then_strict_mode14():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    input_files = {name: hashlib.sha256((Path(value) / name).read_bytes()).hexdigest()
                   for name, _, _, _ in variant.SECTIONS}
    machine = OT208Machine(value, OT208Profile(variant='alnl1-unlocked', ram_size=0xA000))
    with pytest.raises(Trap, match='essential enabled cipher output; algorithm UNKNOWN'):
        machine.run(1000)
    assert machine.cpu.reg(15) == 0x080D68DC
    assert machine.flash.programmed_halfwords == 801
    assert machine.security.control == 0xC0E
    assert machine.security.source_writes == 1 and machine.security.output_reads == 0
    assert machine.display.frame_count == 1 and machine.native_key_event_count == 0
    assert {name: hashlib.sha256((Path(value) / name).read_bytes()).hexdigest()
            for name in input_files} == input_files


def test_copied_flash_route_requires_live_code_and_preserves_the_retained_word():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('external unlocked firmware required for copied MMIO code proofs')
    profile = load_profile(Path('profiles/ot208-unlocked.toml'))
    machine = OT208Machine(value, profile, stop_at='first_native_frame')
    assert machine.run(1000) == 'first_native_frame'
    machine.pending = None  # Clear the host's first-frame stop before probing.
    board = machine.board
    emi = 0x80010050
    assert board._copied_flash_emi_access(0x3C4, write=True)
    assert not board._copied_flash_emi_access(0x3C4, write=False)
    machine.cpu.set_reg(15, 0x3C4)
    board.write(emi, 4, 0x03000107)
    machine.cpu.set_reg(15, 0x3BA)
    assert board.read(emi, 4) == 0x03000107
    assert board.poll_count == 1
    with pytest.raises(Trap, match='Unknown essential MMIO read'):
        board.read(emi, 2)

    original = machine.diagnostic_memory_read(0x3C8, 1)
    try:
        machine.write(0x3C8, bytes((original[0] ^ 1,)))
        assert not board._copied_flash_emi_access(0x3BA, write=False)
        assert board.read(emi, 4) == 0x03000107  # The ordinary route still applies.
    finally:
        machine.write(0x3C8, original)
    machine._active_opaque_control = object()
    assert not board._copied_flash_emi_access(0x3BA, write=False)
    assert not board._copied_flash_emi_access(0x3C4, write=True)


def test_original_machine_keeps_identification_only_flash(tmp_path):
    image = tmp_path / 'synthetic.img'
    image.write_bytes(b'\xFE\xFF\xFF\xEA')  # Independent ARM self-branch.
    machine = OT208Machine(image)
    assert machine.profile.variant == 'original'
    assert machine.flash.writable_regions == ()


def test_unlocked_config_extensions_are_exact_width_and_do_not_relax_original_board():
    def board(variant_name):
        machine = SimpleNamespace(profile=OT208Profile(variant=variant_name, ram_size=0xA000,
                                                        downloads=False),
                                  cpu=SimpleNamespace(reg=lambda n: 0),
                                  tdma_clock=TDMAClock(lambda: 0),
                                  trace=lambda *a, **kw: None)
        return OT208Board(machine)
    unlocked = board('alnl1-unlocked')
    original = board('original')
    for address in variant.UNLOCKED_TIMING_LATCHES:
        assert unlocked.read(address, 2) == 0
        unlocked.write(address, 2, 0)
        assert unlocked.read(address, 2) == 0
        with pytest.raises(Trap, match='TDMA event enable is unsupported|Unsupported TDMA EVTENA1 enable'):
            unlocked.write(address, 2, 0x1234)
        for width in (1, 4):
            with pytest.raises(Trap):
                unlocked.read(address, width)
            with pytest.raises(Trap):
                unlocked.write(address, width, 0)
        with pytest.raises(Trap):
            original.read(address, 2)
    unlocked.write(0x80000318, 2, 0x76C)
    unlocked.write(0x80000328, 2, 0x11)
    unlocked.write(0x80000318, 2, 0x440)
    unlocked.write(0x80000328, 2, 0x33D)
    with pytest.raises(Trap):
        original.write(0x80000318, 2, 0x76C)
    # All documented bank2 fields are valid, rather than an enumerated caller list.
    unlocked.write(0x80000318, 2, 0x777)
    with pytest.raises(Trap, match='width'):
        unlocked.write(0x80000318, 4, 0x777)
    with pytest.raises(Trap, match='fields'):
        unlocked.write(0x80000310, 2, 2)


def test_real_approved_virtual_profile_reaches_native_l1_dispatch():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    machine = None

    def observe(category, event, **fields):
        if (event == 'native_task_boundary' and fields.get('kind') == 'native_task_dispatch'
                and not fields['errors'] and fields['tcb']['name'] == 'L1'):
            machine.pending = ('stop', 'validated_l1_dispatch')
            machine.uc.emu_stop()

    machine = OT208Machine(value, OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
        mode='ui-first', secro_policy='provided-clear', nvram_policy='virtual'), trace=observe)
    assert machine.run(2000) == 'validated_l1_dispatch'
    counts = machine.task_evidence.snapshot()['counts']
    assert counts['confirmed_creations'] == 24
    assert counts['confirmed_dispatches'] >= 1
    assert machine.milestones['native_task_dispatch']
    assert machine.display.frame_count == 1
    assert machine.native_key_event_count == 0
    assert machine.flash.programmed_halfwords >= 124000
    assert machine.flash.erased_sectors > 0
    assert machine.queue_evidence.snapshot()['two_task_message_exchange_confirmed'] is False


def test_real_virtual_dsp_peer_accepts_native_release_before_any_ready_output():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    from unicorn import UC_HOOK_CODE
    machine = OT208Machine(value, OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
        mode='ui-first', secro_policy='provided-clear', nvram_policy='virtual', dsp_policy='boot-peer'))

    def after_release(uc, address, size, user):
        machine.pending = ('stop', 'validated_dsp_release')
        uc.emu_stop()

    machine.uc.hook_add(UC_HOOK_CODE, after_release, begin=0x080EA944, end=0x080EA944)
    assert machine.run(2000) == 'validated_dsp_release'
    peer = machine.board.dsp_peer.snapshot()
    assert peer['phase'] == 'initial_ready'
    assert peer['initial_ready_reads'] == peer['final_ready_reads'] == 0
    assert peer['consumed_patch_records'] == 0
    # The fresh native path also clears the DMA power-down bit before release.
    assert machine.board.power_gates.read_override(0x80000300, 2) == 0xC
    assert machine.native_key_event_count == 0


def test_real_active_profile_completes_native_dsp_boot_control():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    from unicorn import UC_HOOK_CODE
    machine = OT208Machine(value, load_profile('profiles/ot208-unlocked.toml'))

    def after_peer(uc, address, size, user):
        machine.pending = ('stop', 'native_peer_control_complete')
        uc.emu_stop()

    machine.uc.hook_add(UC_HOOK_CODE, after_peer, begin=0x0819787E, end=0x0819787E)
    assert machine.run(4000) == 'native_peer_control_complete'
    peer = machine.board.dsp_peer.snapshot()
    assert peer['completed_control_exchange'] and peer['post_ready_table_complete']
    assert peer['initial_ready_reads'] == peer['final_ready_reads'] == 1
    assert peer['chunk_ack_reads'] == 3 and peer['consumed_patch_records'] == 44
    assert peer['native_trailer_halfwords'] == 8
    assert peer['post_ready_table_applied'] == 129
    assert machine.bsi.transmission_count == 10
    assert machine.opaque_dsp_word.snapshot()['issued'] is False
    assert machine.display.frame_count == 1 and machine.native_key_event_count == 0


def test_unlocked_canonical_power_gates_preserve_seed_trigger_and_native_dsp_rmw():
    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, downloads=False),
                              cpu=SimpleNamespace(reg=lambda n: 0), trace=lambda *a, **kw: None)
    board = OT208Board(machine)
    assert board.read(0x80000300, 2) == 0xB04D
    assert board.read(0x80000304, 2) == 0x4DF7
    board.write(0x80000320, 2, 0xB800)
    assert board.read(0x80000300, 2) == 0x4D
    board.write(0x80000300, 2, board.read(0x80000300, 2) & ~0x40)
    assert board.read(0x80000300, 2) == 0xD
    board.write(0x80000328, 2, 1)
    assert board.seed_state == 'enabled'
    assert board.read(0x80000308, 2) == 0xFFFE
    board.write(0x80200220, 2, 0)
    board.write(0x80200218, 2, 1)
    assert board.seed_state == 'ready' and board.conversions == 1
    with pytest.raises(Trap, match='no modeled read'):
        board.read(0x80000328, 2)


def test_native_uart_zero_powerdown_set_is_noop_and_keeps_exact_width():
    machine = SimpleNamespace(profile=OT208Profile(downloads=False), cpu=SimpleNamespace(reg=lambda n: 0),
                              trace=lambda *args, **kwargs: None)
    board = OT208Board(machine)
    board.write(0x80000314, 2, 0x80)
    board.write(0x80000314, 2, 0)
    assert board.config[0x80000314] == 0x80
    for width in (1, 4):
        with pytest.raises(Trap):
            board.write(0x80000314, width, 0)


def test_unlocked_pll_config_read_requires_native_write_and_halfword_width():
    machine = SimpleNamespace(profile=OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                                                  downloads=False),
                              cpu=SimpleNamespace(reg=lambda n: 0), trace=lambda *a, **kw: None)
    board = OT208Board(machine)
    with pytest.raises(Trap, match='Unknown essential MMIO read'):
        board.read(0x80000100, 2)
    board.write(0x80000100, 2, 0xC030)
    board.write(0x80000100, 2, board.read(0x80000100, 2) | 0x20)
    assert board.read(0x80000100, 2) == 0xC030
    for width in (1, 4):
        with pytest.raises(Trap):
            board.read(0x80000100, width)
    machine.profile = OT208Profile(downloads=False)
    with pytest.raises(Trap):
        board.read(0x80000100, 2)


def test_emi50_readback_requires_native_write_remap_and_exact_word_access():
    machine = SimpleNamespace(profile=OT208Profile(downloads=False),
                              cpu=SimpleNamespace(reg=lambda n: 0),
                              trace=lambda *a, **kw: None)
    board = OT208Board(machine)
    with pytest.raises(Trap):
        board.read(0x80010050, 4)
    board.remap_state = 3
    with pytest.raises(Trap):
        board.read(0x80010050, 4)
    board.write(0x80010050, 4, 0x03030107)
    assert board.read(0x80010050, 4) == 0x03030107
    for width in (1, 2):
        with pytest.raises(Trap):
            board.read(0x80010050, width)
    for address in (0x80010044, 0x80010054):
        board.config[address] = 0x1234
        with pytest.raises(Trap):
            board.read(address, 4)
    machine.profile = OT208Profile(memory_controller=False, downloads=False)
    with pytest.raises(Trap):
        board.read(0x80010050, 4)


@pytest.mark.parametrize('address', [0x0801F0AA, 0x0801F1B6])
@pytest.mark.parametrize('kind,selected,fallback,actual', [
    (1, 0x08001235, 0, 0x08001235),
    (3, 0x08004567, 0x08001235, 0x08004567),
    (3, 0, 0x08001235, 0x08001235),
])
def test_native_key_observer_follows_guest_kind3_null_fallback(address, kind, selected, fallback, actual):
    code = 4
    values = {0x7132C + 16 * code + 4 * kind: selected,
              0x7132C + 16 * code: fallback}
    memory = {0x712BE: code.to_bytes(2, 'little'), 0x712C0: kind.to_bytes(2, 'little'),
              address: b'\xA0\x47'}
    fake = SimpleNamespace(read=lambda a, n: memory[a], u32=lambda a: values[a],
                           cpu=SimpleNamespace(reg=lambda n: actual),
                           native_key_event_count=0, native_key_events=deque(),
                           instruction_clock=lambda: 100, trace=lambda *a, **k: None)
    def assertion(name, condition, **fields):
        if not condition:
            raise Trap(name)
    fake.assertion = assertion
    OT208Machine.observe_native_key(fake, None, address, 2, None)
    assert fake.native_key_event_count == 1
    assert fake.native_key_events[0]['kind'] == kind
    assert fake.native_key_events[0]['handler'] == actual
