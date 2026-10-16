"""Bounded virtual panel probe and raw wire capture; no boot/display claim."""
from collections import deque
from types import SimpleNamespace

import pytest

from ot756.firmware import IMAGE_SHA256
from ot756.lcd import (LCDController, SELECTOR_BASE, DATA_BASE, DATA_SIZE,
                       CODE_GUARDS, BUS_CONFIGURATION, HISTORY_LIMIT)
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage


@pytest.fixture(scope='module')
def original():
    data = bytearray(0x1000000)
    for _, _, raw, size, _ in CODE_GUARDS:
        data[raw:raw+size] = bytes((index*13+7) & 255 for index in range(size))
    return bytes(data)


class LCDMachine:
    def __init__(self, original):
        self.firmware = SimpleNamespace(sha256=IMAGE_SHA256, data=original)
        self.board = SimpleNamespace(configuration={BUS_CONFIGURATION: 3})
        self.pc, self.cpsr, self.lr = 0x03BBAF5E, 0x33, 0x03BBAFAD
        self.remapped = True
        self.overrides = {}

    def context(self):
        return dict(pc=self.pc, cpsr=self.cpsr, mode=self.cpsr & 31,
                    state='Thumb' if self.cpsr & 32 else 'ARM', lr=self.lr, sp=0x2A14)

    def read(self, address, size):
        for start, _, raw, count, _ in CODE_GUARDS:
            if start <= address and address+size <= start+count:
                return bytes(self.overrides.get(address+i, self.firmware.data[raw+address-start+i]) for i in range(size))
        raise AssertionError((address, size))


@pytest.fixture
def endpoint(original):
    return LCDController(LCDMachine(original))


def probe(endpoint):
    endpoint.write(SELECTOR_BASE, 2, 0)
    endpoint.machine.pc = 0x03BBAF64
    assert endpoint.read(DATA_BASE, 2) == 0x0773
    endpoint.machine.pc = 0x03BBB4B8


def register(endpoint, index, value):
    endpoint.write(SELECTOR_BASE, 2, index)
    endpoint.write(DATA_BASE, 2, value)


def mode(endpoint, paired=False):
    probe(endpoint)
    register(endpoint, 5, 0x9030 if paired else 0x1030)
    endpoint.machine.board.configuration[BUS_CONFIGURATION] = 0x8003 if paired else 3
    endpoint.write(SELECTOR_BASE, 2, 0x22)


def test_construction_and_empty_state_need_no_live_firmware_or_context():
    endpoint = LCDController(SimpleNamespace())
    endpoint.validate_state()
    assert endpoint.firmware is None
    assert endpoint.summary()['wire_samples'] == 0
    assert endpoint.projection()['available'] is False
    assert endpoint.projection()['rgb'] is None


def test_virtual_probe_and_configuration_never_manufacture_readback_or_pixels(endpoint):
    probe(endpoint)
    register(endpoint, 0x16, 0x7F00)
    register(endpoint, 0x17, 0x9F00)
    register(endpoint, 7, 0x27)
    assert endpoint.registers == {0x16: 0x7F00, 0x17: 0x9F00, 7: 0x27}
    assert endpoint.summary()['wire_samples'] == 0
    with pytest.raises(Trap, match='unsupported read'):
        endpoint.read(DATA_BASE, 2)
    assert endpoint.id_read_count == 1
    assert endpoint.control_write_count == 3
    endpoint.validate_state()


def test_original_display_on_callback_stores_profile_flags_without_output_synthesis(endpoint):
    probe(endpoint)
    endpoint.machine.pc, endpoint.machine.lr = 0x03BBAE82, 0x03B4B4E1
    endpoint.write(SELECTOR_BASE, 2, 7)
    endpoint.machine.pc = 0x03BBAE92
    endpoint.write(DATA_BASE, 2, 0x0004 | 0x33)
    assert endpoint.registers[7] == 0x37
    assert endpoint.summary()['wire_samples'] == 0
    assert not hasattr(endpoint, 'framebuffer')
    endpoint.validate_state()


@pytest.mark.parametrize('address', (0x03BBAE7C, 0x03BBAE98))
def test_display_on_original_body_and_profile_pointer_literal_are_guarded(endpoint, address):
    probe(endpoint)
    endpoint.machine.pc, endpoint.machine.lr = 0x03BBAE82, 0x03B4B4E1
    endpoint.machine.overrides[address] = endpoint.machine.read(address, 1)[0] ^ 1
    before = endpoint.summary()
    with pytest.raises(Trap, match='code or literal identity'):
        endpoint.write(SELECTOR_BASE, 2, 7)
    assert endpoint.summary() == before


@pytest.mark.parametrize('fault', ('image', 'code', 'literal', 'caller_code', 'lr',
                                  'unknown_pc', 'state', 'mode', 'bus'))
def test_initial_probe_requires_original_supported_context_before_any_write(endpoint, fault):
    if fault == 'image':
        endpoint.machine.firmware.sha256 = '0'*64
    elif fault in ('code', 'literal', 'caller_code'):
        address = {'code': 0x03BBAF58, 'literal': 0x03BBAFCC, 'caller_code': 0x03BBAF90}[fault]
        endpoint.machine.overrides[address] = endpoint.machine.read(address, 1)[0] ^ 1
    elif fault == 'lr':
        endpoint.machine.lr = 0
    elif fault == 'unknown_pc':
        endpoint.machine.pc = 0x03B48F5C
    elif fault == 'state':
        endpoint.machine.cpsr = 0x13
    elif fault == 'mode':
        endpoint.machine.cpsr = 0x32
    else:
        endpoint.machine.board.configuration[BUS_CONFIGURATION] = 0
    with pytest.raises(Trap):
        endpoint.write(SELECTOR_BASE, 2, 0)
    assert endpoint.selected is None
    assert not endpoint.transactions
    assert endpoint.selector_write_count == 0


@pytest.mark.parametrize('address,width', ((SELECTOR_BASE, 2), (DATA_BASE, 4),
                                         (DATA_BASE+2, 2), (DATA_BASE, 1)))
def test_only_exact_halfword_probe_read_is_available(endpoint, address, width):
    endpoint.write(SELECTOR_BASE, 2, 0)
    endpoint.machine.pc = 0x03BBAF64
    with pytest.raises(Trap):
        endpoint.read(address, width)
    assert endpoint.id_read_count == 0


def test_word_and_halfword_pixel_samples_remain_ordered_raw_wire_only(endpoint):
    mode(endpoint)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x10AA8, 0x13
    endpoint.write(DATA_BASE, 4, 0x07E0F800)
    endpoint.write(DATA_BASE+4, 4, 0xFFFF001F)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x13BEC, 0x33
    endpoint.write(DATA_BASE, 2, 0x1234)
    summary = endpoint.summary()
    assert summary['wire_samples'] == 5
    assert summary['wire_word_writes'] == 2
    assert summary['wire_halfword_writes'] == 1
    assert [r['value'] for r in summary['recent_transactions'][-3:]] == [0x07E0F800, 0xFFFF001F, 0x1234]
    assert not hasattr(endpoint, 'pixels')
    assert not hasattr(endpoint, 'framebuffer')
    endpoint.validate_state()


def test_upper_aligned_666_bulk_words_and_halfword_tail_are_captured_without_projection(endpoint):
    mode(endpoint, paired=True)
    c0, c1, c2 = 33, 42, 17
    a = ((c0 << 3) | (c1 >> 3)) << 7
    b = (((c1 & 7) << 6) | c2) << 7
    endpoint.machine.pc, endpoint.machine.cpsr = 0x10B88, 0x13
    endpoint.write(DATA_BASE+8, 4, a | b << 16)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x13C26, 0x33
    endpoint.write(DATA_BASE, 2, a)
    endpoint.write(DATA_BASE, 2, b)
    assert endpoint.summary()['wire_samples'] == 4
    assert [r['value'] for r in endpoint.transactions][-3:] == [a | b << 16, a, b]
    assert endpoint.pending_sample is None
    assert endpoint.projection()['available'] is False
    assert endpoint.projection()['rgb'] is None
    endpoint.validate_state()


def projected_window(endpoint, x, y, width, height):
    endpoint.machine.pc, endpoint.machine.cpsr = 0x03BBB4B8, 0x33
    register(endpoint, 0x16, (x+width-1) << 8 | x)
    register(endpoint, 0x17, (y+height-1) << 8 | y)
    register(endpoint, 0x21, y << 8 | x)
    register(endpoint, 5, 0x1230)
    endpoint.machine.board.configuration[BUS_CONFIGURATION] = 3
    endpoint.write(SELECTOR_BASE, 2, 0x22)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x10AA8, 0x13


def fill_known_frame(endpoint, value=0):
    projected_window(endpoint, 0, 0, 128, 160)
    for _ in range(128*160//2):
        endpoint.write(DATA_BASE, 4, value | value << 16)


def test_native_calibrated_word_and_halfword_samples_populate_logical_cells_without_unknown_export(endpoint):
    probe(endpoint)
    projected_window(endpoint, 1, 3, 2, 2)
    endpoint.write(DATA_BASE, 4, 0x07E0F800)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x13BEC, 0x33
    endpoint.write(DATA_BASE, 2, 0x001F)
    endpoint.write(DATA_BASE, 2, 0xFFFF)
    assert endpoint.gram_pixels[3*128+1:3*128+3] == [0xF800, 0x07E0]
    assert endpoint.gram_pixels[4*128+1:4*128+3] == [0x001F, 0xFFFF]
    assert endpoint.gram_cursor == (1, 3)
    assert endpoint.gram_written_count == endpoint.gram_pixel_writes == 4
    assert endpoint.projection()['available'] is False
    assert endpoint.projection()['rgb'] is None
    endpoint.validate_state()


def test_complete_native_written_frame_exports_component_plane_and_records_explicit_virtual_policy(endpoint):
    probe(endpoint)
    fill_known_frame(endpoint)
    for x, y, value in ((0, 0, 0xF800), (127, 0, 0x07E0),
                        (0, 159, 0x001F), (127, 159, 0xFFFF), (8, 8, 8 << 11)):
        projected_window(endpoint, x, y, 1, 1)
        endpoint.machine.pc, endpoint.machine.cpsr = 0x13BEC, 0x33
        endpoint.write(DATA_BASE, 2, value)
    projection = endpoint.projection()
    assert projection['available'] is True and projection['reason'] is None
    assert projection['native_written_pixels'] == 20480
    assert 'virtual policy' in projection['kind']
    assert projection['physical_panel_orientation_and_channel_wiring'] == 'UNKNOWN'
    for pixel, expected in ((0, b'\xff\0\0'), (127, b'\0\xff\0'),
                            (159*128, b'\0\0\xff'), (20479, b'\xff\xff\xff'),
                            (8*128+8, bytes((66, 0, 0)))):
        assert projection['rgb'][pixel*3:pixel*3+3] == expected
    assert endpoint.gram_pixel_writes == 20485
    endpoint.validate_state()


@pytest.mark.parametrize('fault', ('window', 'cursor'))
def test_unvalidated_projection_geometry_keeps_raw_capture_but_invalidates_once(endpoint, fault):
    probe(endpoint)
    fill_known_frame(endpoint, 0xFFFF)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x03BBB4B8, 0x33
    if fault == 'window':
        register(endpoint, 0x16, 0xFF00)
    else:
        register(endpoint, 0x21, 0xFFFF)
    endpoint.write(SELECTOR_BASE, 2, 0x22)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x10AA8, 0x13
    for _ in range(100):
        endpoint.write(DATA_BASE, 4, 0)
    assert endpoint.gram_written_count == 0
    assert endpoint.gram_pixels == [None] * 20480
    assert endpoint.gram_formats == [None] * 20480
    assert endpoint.projection_invalidations == 1
    assert endpoint.projection()['available'] is False and endpoint.projection()['rgb'] is None
    assert endpoint.wire_word_writes == 10340
    # Fresh complete known traffic restores a projection; stale cells do not.
    fill_known_frame(endpoint, 0x07E0)
    assert endpoint.projection()['available'] is True
    assert endpoint.projection()['rgb'][:3] == b'\0\xff\0'
    endpoint.validate_state()


def test_unprojectable_window_keeps_raw_wire_and_needs_new_native_cursor(endpoint):
    probe(endpoint)
    projected_window(endpoint, 0, 0, 128, 160)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x03BBB4B8, 0x33
    register(endpoint, 0x16, 0xFF00)
    endpoint.write(SELECTOR_BASE, 2, 0x22)
    endpoint.write(DATA_BASE, 4, 0)
    assert 'window' in endpoint.projection()['reason']
    assert endpoint.wire_word_writes == 1 and endpoint.gram_written_count == 0
    register(endpoint, 0x16, 0x7F00)
    endpoint.write(SELECTOR_BASE, 2, 0x22)
    endpoint.write(DATA_BASE, 4, 0)
    assert 'cursor' in endpoint.projection()['reason']
    endpoint.validate_state()


def test_paired_halfword_state_is_durable_and_selector_change_is_diagnostic(endpoint):
    mode(endpoint, paired=True)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x13C26, 0x33
    endpoint.write(DATA_BASE, 2, 0xAB80)
    assert endpoint.pending_sample == 0xAB80 >> 7
    assert endpoint.pending_entry == 0x9030
    endpoint.validate_state()
    before = endpoint.summary()
    with pytest.raises(Trap, match='incomplete packed wire sample'):
        endpoint.write(SELECTOR_BASE, 2, 7)
    assert endpoint.summary() == before
    endpoint.write(DATA_BASE, 2, 0xCD80)
    assert endpoint.pending_sample is endpoint.pending_entry is None
    assert endpoint.gram_pixel_writes == 0
    endpoint.validate_state()


def test_validated_565_and_666_format_switches_preserve_known_cells_without_quantization(endpoint):
    probe(endpoint)
    fill_known_frame(endpoint, 0xF800)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x03BBB4B8, 0x33
    register(endpoint, 0x16, 0x0100)
    register(endpoint, 0x17, 0)
    register(endpoint, 0x21, 0)
    register(endpoint, 5, 0x9230)
    endpoint.machine.board.configuration[BUS_CONFIGURATION] = 0x8003
    endpoint.write(SELECTOR_BASE, 2, 0x22)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x13C26, 0x33
    c0, c1, c2 = 33, 42, 17
    a, b = ((c0 << 3) | c1 >> 3) << 7, (((c1 & 7) << 6) | c2) << 7
    endpoint.write(DATA_BASE, 2, a)
    assert endpoint.projection()['available'] is False
    assert endpoint.projection()['rgb'] is None
    assert endpoint.projection()['reason'] == 'incomplete packed wire sample'
    assert endpoint.gram_pixels[0] == 0xF800
    endpoint.validate_state()
    endpoint.write(DATA_BASE, 2, b)
    assert endpoint.gram_pixels[:2] == [c0 << 12 | c1 << 6 | c2, 0xF800]
    assert endpoint.gram_formats[:2] == [18, 16]
    assert endpoint.gram_written_count == 20480
    assert endpoint.projection_invalidations == 0
    projection = endpoint.projection()
    assert projection['available'] is True
    assert projection['rgb'][:6] == bytes((134, 170, 69, 255, 0, 0))
    endpoint.validate_state()


def test_odd_width_rgb565_1030_mode_uses_same_raw_cells_and_order(endpoint):
    probe(endpoint)
    projected_window(endpoint, 4, 25, 3, 1)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x03BBB4B8, 0x33
    register(endpoint, 5, 0x1030)
    endpoint.write(SELECTOR_BASE, 2, 0x22)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x10AA8, 0x13
    endpoint.write(DATA_BASE, 4, 0x07E0F800)
    endpoint.machine.pc, endpoint.machine.cpsr = 0x13BEC, 0x33
    endpoint.write(DATA_BASE, 2, 0x001F)
    assert endpoint.gram_pixels[25*128+4:25*128+7] == [0xF800, 0x07E0, 0x001F]
    assert endpoint.gram_formats[25*128+4:25*128+7] == [16, 16, 16]
    assert endpoint.gram_cursor == (4, 25)
    endpoint.validate_state()


@pytest.mark.parametrize('fault', ('unknown_selector', 'other_variant', 'unknown_mode',
    'word_selector', 'byte_data', 'out_of_extent', 'misaligned_word', 'halfword_alias',
    'bus_mode', 'missing_entry', 'packed_low_bits', 'copied_code', 'copied_lifetime', 'changed_image'))
def test_unsupported_forms_and_contexts_fail_without_capturing_a_transaction(endpoint, fault):
    mode(endpoint, paired=fault == 'packed_low_bits')
    address, width, value = DATA_BASE, 2, 0
    if fault in ('unknown_selector', 'other_variant'):
        address, value = SELECTOR_BASE, 0x77 if fault == 'unknown_selector' else 0x23
    elif fault == 'unknown_mode':
        endpoint.selected, value = 5, 0x1031
    elif fault == 'word_selector':
        address, width = SELECTOR_BASE, 4
    elif fault == 'byte_data':
        width = 1
    elif fault == 'out_of_extent':
        address, width = DATA_BASE+DATA_SIZE//2, 4
    elif fault == 'misaligned_word':
        address, width = DATA_BASE+2, 4
    elif fault == 'halfword_alias':
        address = DATA_BASE+2
    elif fault == 'bus_mode':
        endpoint.machine.board.configuration[BUS_CONFIGURATION] = 0
    elif fault == 'missing_entry':
        del endpoint.registers[5]
    elif fault == 'packed_low_bits':
        width, value = 4, 1
    elif fault in ('copied_code', 'copied_lifetime'):
        endpoint.machine.pc, endpoint.machine.cpsr = 0x10AA8, 0x13
        if fault == 'copied_code':
            endpoint.machine.overrides[0x10AA0] = endpoint.machine.read(0x10AA0, 1)[0] ^ 1
        else:
            endpoint.machine.remapped = False
    else:
        endpoint.machine.firmware.sha256 = '0'*64
    before = endpoint.summary()
    with pytest.raises(Trap):
        endpoint.write(address, width, value)
    assert endpoint.summary() == before


def test_immutable_real_image_identity_hash_is_cached_once(endpoint, original, monkeypatch):
    calls = []
    def image_hash(image):
        calls.append(image)
        return IMAGE_SHA256
    monkeypatch.setattr(FirmwareImage, 'sha256', property(image_hash))
    endpoint.machine.firmware = FirmwareImage(original, original, 0, 0, 'raw')
    probe(endpoint)
    register(endpoint, 7, 0x27)
    assert len(calls) == 1
    assert endpoint.firmware is endpoint.machine.firmware


def test_image_object_replacement_rejects_even_equal_identity(endpoint):
    probe(endpoint)
    endpoint.machine.firmware = SimpleNamespace(sha256=IMAGE_SHA256, data=endpoint.machine.firmware.data)
    with pytest.raises(Trap, match='object/identity changed'):
        endpoint.write(SELECTOR_BASE, 2, 7)


def test_transaction_capture_is_bounded_and_preserves_total_counts(endpoint):
    probe(endpoint)
    for n in range(HISTORY_LIMIT+10):
        register(endpoint, 7, n)
    assert len(endpoint.transactions) == HISTORY_LIMIT
    assert endpoint.control_write_count == HISTORY_LIMIT+10
    assert endpoint.transactions[-1]['value'] == HISTORY_LIMIT+9
    endpoint.validate_state()


@pytest.mark.parametrize('fault', ('selector_bool', 'register', 'mode', 'counter',
    'unprobed_register', 'history_shape', 'history_record', 'history_context', 'history_port',
    'gram_shape', 'gram_value', 'gram_count', 'gram_writes', 'gram_cursor',
    'gram_issue', 'gram_available', 'gram_invalidations', 'gram_pending',
    'gram_format_shape', 'gram_format_unknown', 'gram_format_missing', 'gram_format_range'))
def test_saved_component_rejects_incompatible_fields(endpoint, fault):
    mode(endpoint)
    if fault == 'selector_bool':
        endpoint.selected = True
    elif fault == 'register':
        endpoint.registers[99] = 0
    elif fault == 'mode':
        endpoint.registers[5] = 0
    elif fault == 'counter':
        endpoint.wire_word_writes = -1
    elif fault == 'unprobed_register':
        endpoint.id_read_count = 0
    elif fault == 'history_shape':
        endpoint.transactions = deque(endpoint.transactions)
    elif fault == 'history_record':
        endpoint.transactions[-1]['extra'] = 0
    elif fault == 'history_context':
        endpoint.transactions[-1]['pc'] = 0
    elif fault == 'history_port':
        endpoint.transactions[-1]['width'] = 4
    elif fault == 'gram_shape':
        endpoint.gram_pixels.pop()
    elif fault == 'gram_value':
        endpoint.gram_pixels[0] = 0x10000
    elif fault == 'gram_count':
        endpoint.gram_written_count = 1
    elif fault == 'gram_writes':
        endpoint.gram_pixel_writes = 10
    elif fault == 'gram_cursor':
        endpoint.gram_cursor = (0, 160)
    elif fault == 'gram_issue':
        endpoint.projection_issue = []
    elif fault == 'gram_available':
        endpoint.projection_issue = None
    elif fault == 'gram_invalidations':
        endpoint.projection_invalidations = -1
    elif fault == 'gram_pending':
        endpoint.pending_sample, endpoint.pending_entry = 1, 0x9030
    elif fault == 'gram_format_shape':
        endpoint.gram_formats.pop()
    elif fault == 'gram_format_unknown':
        endpoint.gram_formats[0], endpoint.gram_pixels[0] = 17, 0
    elif fault == 'gram_format_missing':
        endpoint.gram_pixels[0] = 0
    else:
        endpoint.gram_formats[0], endpoint.gram_pixels[0] = 18, 1 << 18
    with pytest.raises(ValueError):
        endpoint.validate_state()
