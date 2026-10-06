"""Structural guards around the original OT-715 text-widget metadata."""

from types import SimpleNamespace

import pytest

from ot715 import text_targets as targets


class NativeViewMemory:
    def __init__(self):
        self.ram = bytearray(0x200000)
        self.rom = bytearray(0x10000)
        self.reads = []

    def read(self, address, size):
        self.reads.append((address, size))
        if 0x03000000 <= address < address + size <= 0x03200000:
            offset, data = address - 0x03000000, self.ram
        elif 0x03DF0000 <= address < address + size <= 0x03E00000:
            offset, data = address - 0x03DF0000, self.rom
        else:
            raise ValueError('fixture rejects unmapped/MMIO reads')
        return bytes(data[offset:offset + size])

    def put(self, address, value, size=4):
        if address >= 0x03DF0000:
            data, offset = self.rom, address - 0x03DF0000
        else:
            data, offset = self.ram, address - 0x03000000
        data[offset:offset + size] = value.to_bytes(size, 'little')


@pytest.fixture
def view():
    memory = NativeViewMemory()
    values = SimpleNamespace(controller=4, root=0x030A36D8, header=0x030A8568,
                             context=0x0309E484, state=0x0309DB50,
                             widget=0x030A381C, buffer=0x03011060, id=101)
    record = targets.CONTROLLERS + 24 * values.controller
    memory.put(targets.VIEW_DEPTH, 3, 1)
    memory.put(targets.VIEW_STACK + 2, values.controller, 1)
    memory.put(targets.CURRENT_CONTROLLER, values.controller, 1)
    for offset, value in ((4, values.state), (8, values.state),
                          (12, values.context), (16, values.root), (20, values.header)):
        memory.put(record + offset, value)
    for offset, value in ((0, values.root), (4, values.header),
                          (8, values.context), (12, values.state)):
        memory.put(targets.BOUND_ROOT + offset, value)
    memory.put(values.state, 0xAC, 2)
    memory.put(values.header, 5, 1)
    memory.put(targets.VIEW_DESCRIPTORS + 4 * 0xAC + 2, 5, 1)
    memory.put(targets.VIEW_DESCRIPTORS + 4 * 0xAC + 3, 0x32, 1)
    memory.put(targets.GROUP_INDEX + 5, 6, 1)
    memory.put(targets.WIDGET_RANGES + 12, 101, 2)
    memory.put(targets.WIDGET_RANGES + 14, 103, 2)
    memory.put(targets.STYLE_OFFSETS + 2 * 0x32, 10, 2)
    for widget_id, offset in ((101, 0x144), (102, 0x1C8)):
        memory.put(targets.WIDGET_TYPES + widget_id, 0, 1)
        memory.put(targets.WIDGET_OFFSETS + 2 * widget_id, offset, 2)
    memory.put(values.widget + 0x44, 0x56, 1)
    memory.put(values.widget + 0x34, 4, 1)
    memory.put(values.widget + 0x48, values.buffer)
    memory.put(values.widget + 0x4C, 11, 2)
    memory.put(values.widget + 0x4E, 161, 2)
    memory.put(values.widget + 0x18, 11, 2)
    return memory, values


def test_resolves_native_focused_widget_and_reads_only(view):
    memory, values = view
    before = bytes(memory.ram), bytes(memory.rom)
    found = targets.focused_text_target(memory)
    assert {key: found[key] for key in vars(values)} == vars(values)
    assert found['style'] == 4 and found['count'] == found['cursor'] == 11
    assert found['capacity'] == 161 and found['view'] == 0xAC
    assert found['input_mode'] == 5 and not found['encoding_is_numeric']
    assert before == (bytes(memory.ram), bytes(memory.rom))
    assert all(address < 0x04000000 for address, _ in memory.reads)


def test_identity_excludes_text_changes_but_not_allocation(view):
    memory, values = view
    first = targets.focused_text_target(memory)
    memory.put(values.widget + 0x4C, 12, 2)
    memory.put(values.widget + 0x18, 12, 2)
    assert targets.focused_text_target(memory)['identity'] == first['identity']
    memory.put(values.widget + 0x48, values.buffer + 4)
    assert targets.focused_text_target(memory)['identity'] != first['identity']


def test_native_composition_style_transition_keeps_same_logical_target(view):
    memory, values = view
    memory.put(values.widget + 0x34, 6, 1)
    composing = targets.focused_text_target(memory)
    memory.put(values.widget + 0x34, 2, 1)
    committed = targets.focused_text_target(memory)
    assert composing['style'] == 6 and committed['style'] == 2
    assert committed['identity'] == composing['identity']
    # A different native view can reuse the same widget and buffer. It is
    # still a true replacement, unlike the mutable composition style.
    for offset in range(4):
        memory.put(targets.VIEW_DESCRIPTORS + 4 * 0xAD + offset,
                   memory.read(targets.VIEW_DESCRIPTORS + 4 * 0xAC + offset, 1)[0], 1)
    memory.put(values.state, 0xAD, 2)
    replacement = targets.focused_text_target(memory)
    assert replacement['buffer'] == committed['buffer']
    assert replacement['identity'] != committed['identity']


def test_single_line_visual_style_does_not_establish_numeric_encoding(view):
    memory, values = view
    memory.put(values.widget + 0x34, 2, 1)
    assert not targets.focused_text_target(memory)['encoding_is_numeric']


@pytest.mark.parametrize('header_byte', [0, 7, 255])
def test_custom_text_view_header_is_not_a_basic_keyboard_mode(view, header_byte):
    memory, values = view
    memory.put(targets.VIEW_DESCRIPTORS + 4 * 0xAC + 2, 9, 1)
    memory.put(targets.GROUP_INDEX + 9, 6, 1)
    memory.put(values.header, header_byte, 1)
    _keypad_characters(memory, 0, '0+P.', '*', '#')
    found = targets.focused_text_target(memory)
    assert found is not None and found['input_mode'] is None
    assert not found['encoding_is_numeric'] and not found['native_numeric_characters']


def test_native_sms_center_mode_preserves_single_byte_numeric_boundary(view):
    memory, values = view
    descriptor = memory.read(targets.VIEW_DESCRIPTORS + 4 * 0xAC, 4)
    for offset, byte in enumerate(descriptor):
        memory.put(targets.VIEW_DESCRIPTORS + 4 * 0xA5 + offset, byte, 1)
    memory.put(values.state, 0xA5, 2)
    memory.put(values.header, 7, 1)
    _keypad_characters(memory, 7, '0+P.', '*', '#')
    assert targets.focused_text_target(memory)['encoding_is_numeric']
    before = targets.focused_text_target(memory)['identity']
    memory.put(values.header, 5, 1)
    changed = targets.focused_text_target(memory)
    assert not changed['encoding_is_numeric'] and changed['identity'] != before


def _keypad_characters(memory, mode, zero, star, hash_key):
    table, payload = 0x03DFF704, 0x03DFF270
    memory.put(targets.INPUT_MODES + 32 * mode, table)
    for key, choices in enumerate([zero, *'123456789', star, hash_key]):
        memory.put(table + key * 8, len(choices), 1)
        memory.put(table + key * 8 + 4, payload)
        for offset, character in enumerate(choices):
            memory.put(payload + offset, ord(character), 1)
        payload += len(choices)


@pytest.mark.parametrize('mode,zero,star,hash_key,expected', [
    (7, '0+P.', '*', '#', '#*+.0123456789P'),
    (8, '0.', '.', '', '.0123456789'),
    (9, '0+P.', '*', '#', '#*+.0123456789P'),
    (10, '0+P.', '*', '#', '#*+.0123456789P'),
    (11, '0+P.', '*', '#', '#*+.0123456789P'),
    (12, '0+P.', '*', '#', '#*+.0123456789P'),
    (18, '0', '', '', '0123456789'),
    (24, '0.', '', '', '.0123456789'),
])
def test_numeric_encoding_and_exact_repertoire_come_from_native_keypad_rows(
        view, mode, zero, star, hash_key, expected):
    memory, values = view
    memory.put(values.header, mode, 1)
    _keypad_characters(memory, mode, zero, star, hash_key)
    found = targets.focused_text_target(memory)
    assert found['encoding_is_numeric']
    assert found['native_numeric_characters'] == expected
    assert found['view'] == 0xAC  # Independent of the SMS-center view ID.


@pytest.mark.parametrize('fault', ['wide', 'alphabetic', 'missing_digit'])
def test_other_native_keypad_repertoires_do_not_become_numeric(view, fault):
    memory, values = view
    memory.put(values.header, 7, 1)
    _keypad_characters(memory, 7, '0', '', '')
    if fault == 'wide':
        memory.put(0x03DFF704, 0x81, 1)
    elif fault == 'alphabetic':
        memory.put(0x03DFF270, ord('A'), 1)
    else:
        memory.put(0x03DFF704 + 8 * 9, 0, 1)
    found = targets.focused_text_target(memory)
    assert not found['encoding_is_numeric'] and not found['native_numeric_characters']


@pytest.mark.parametrize('fault', ['mode', 'table', 'alignment', 'payload', 'payload_end'])
def test_bad_native_character_addresses_are_rejected_without_mmio_reads(view, fault):
    memory, values = view
    memory.put(values.header, 7, 1)
    _keypad_characters(memory, 7, '0', '', '')
    if fault == 'mode':
        memory.put(values.header, 29, 1)
    elif fault == 'table':
        memory.put(targets.INPUT_MODES + 32 * 7, 0x06000000)
    elif fault == 'alignment':
        memory.put(targets.INPUT_MODES + 32 * 7, 0x03DFF705)
    elif fault == 'payload':
        memory.put(0x03DFF704 + 4, 0x06000000)
    else:
        memory.put(0x03DFF704 + 4, 0x03DFFFFF)
        memory.put(0x03DFF704, 2, 1)
    assert targets.focused_text_target(memory) is None
    assert all(address < 0x04000000 for address, _ in memory.reads)


@pytest.mark.parametrize('fault', [
    'empty_stack', 'deep_stack', 'bad_controller', 'unbound_controller',
    'different_root', 'different_header', 'different_context', 'different_state',
    'bad_state_pointer', 'bad_root_pointer', 'bad_view', 'bad_range_index',
    'empty_range', 'range_overflow', 'visibility_overflow', 'hidden',
    'wrong_type', 'unfocused', 'bad_offset', 'bad_buffer', 'zero_capacity',
    'buffer_overflow', 'count_overflow', 'cursor_overflow', 'ambiguous',
    'malformed_other_focus',
])
def test_invalid_or_ambiguous_target_is_rejected(view, fault):
    memory, values = view
    record = targets.CONTROLLERS + 24 * values.controller
    faults = {
        'empty_stack': (targets.VIEW_DEPTH, 0, 1),
        'deep_stack': (targets.VIEW_DEPTH, 11, 1),
        'bad_controller': (targets.VIEW_STACK + 2, 10, 1),
        'unbound_controller': (targets.CURRENT_CONTROLLER, 3, 1),
        'different_root': (targets.BOUND_ROOT, values.root + 4, 4),
        'different_header': (targets.BOUND_ROOT + 4, values.header + 4, 4),
        'different_context': (targets.BOUND_ROOT + 8, values.context + 4, 4),
        'different_state': (targets.BOUND_ROOT + 12, values.state + 4, 4),
        'bad_state_pointer': (record + 4, 0x06000000, 4),
        'bad_root_pointer': (record + 16, 0x06000000, 4),
        'bad_view': (values.state, 0xFFF, 2),
        'bad_range_index': (targets.GROUP_INDEX + 5, 13, 1),
        'empty_range': (targets.WIDGET_RANGES + 14, 101, 2),
        'range_overflow': (targets.WIDGET_RANGES + 14, targets.WIDGET_COUNT + 1, 2),
        'visibility_overflow': (targets.STYLE_OFFSETS + 2 * 0x32, 1598, 2),
        'hidden': (targets.VISIBILITY + 20, 0xFFFF, 2),
        'wrong_type': (targets.WIDGET_TYPES + values.id, 2, 1),
        'unfocused': (values.widget + 0x44, 0x54, 1),
        'bad_offset': (targets.WIDGET_OFFSETS + 2 * values.id, 0xFFFF, 2),
        'bad_buffer': (values.widget + 0x48, 0x06000000, 4),
        'zero_capacity': (values.widget + 0x4E, 0, 2),
        'buffer_overflow': (values.widget + 0x48, 0x031FFF80, 4),
        'count_overflow': (values.widget + 0x4C, 162, 2),
        'cursor_overflow': (values.widget + 0x18, 12, 2),
    }
    if fault in {'ambiguous', 'malformed_other_focus'}:
        second = values.root + 0x1C8
        memory.put(second + 0x44, 2, 1)
        memory.put(second + 0x48, values.buffer + 0x100)
        memory.put(second + 0x4E, 0 if fault == 'malformed_other_focus' else 161, 2)
    else:
        memory.put(*faults[fault])
    assert targets.focused_text_target(memory) is None
    assert all(address < 0x04000000 for address, _ in memory.reads)


def test_unreadable_native_metadata_is_passive(view):
    memory, _ = view
    memory.read = lambda *args: (_ for _ in ()).throw(ValueError('unreadable'))
    assert targets.focused_text_target(memory) is None


@pytest.fixture
def wap_view():
    memory = NativeViewMemory()
    values = SimpleNamespace(state=0x03010000, root=0x03010100,
                             heap=0x030BF470, heap_size=0x12030,
                             id=0x100, buffer_handle=0x101)
    values.widget = values.heap + 0x800 + 8
    values.buffer = values.heap + 0x900 + 8
    memory.put(targets.CURRENT_CONTROLLER, 1, 1)
    memory.put(targets.CONTROLLERS + 24 + 4, values.state)
    memory.put(targets.CONTROLLERS + 24 + 16, values.root)
    memory.put(targets.BOUND_ROOT, values.root)
    memory.put(values.state, 1, 2)
    memory.put(targets.WAP_INITIALIZED, 1)
    memory.put(targets.WAP_VIEW + 0x24, 1)
    memory.put(targets.WAP_VIEW + 0x48, targets.WAP_TOOLKIT_MARKER)
    memory.put(targets.WAP_VIEW + 0xB8, 1, 2)
    memory.put(targets.WAP_VIEW + 0xBA, 0, 2)
    memory.put(targets.WAP_VIEW + 0xC4, values.id, 2)
    memory.put(targets.WAP_VIEW + 0xC6, 2, 2)
    memory.put(targets.WAP_HEAP, values.heap)
    memory.put(targets.WAP_HEAP_SIZE, values.heap_size)
    for handle, body, capacity in ((values.id, values.widget, 0x88),
                                   (values.buffer_handle, values.buffer, 32)):
        node = body - 8
        memory.put(values.heap + handle * 4, (node-values.heap) // 4, 2)
        memory.put(node, 2, 2)
        memory.put(node + 2, (capacity+11) & ~3, 2)
        memory.put(node + 4, handle, 2)
        memory.put(node + 6, capacity, 2)
    memory.put(values.widget, values.buffer_handle, 2)
    for offset, value, size in ((2, 7, 2), (4, 7, 2), (8, 1, 4),
                              (20, 1, 4), (52, 32, 2), (54, 100, 2),
                              (64, targets.WAP_TEXT_CLASS, 4), (72, 1, 4)):
        memory.put(values.widget + offset, value, size)
    memory.put(values.buffer, int.from_bytes(b'http://\0', 'little'), 8)
    return memory, values


def test_wap_toolkit_owner_resolves_utf8_without_changing_guest_memory(wap_view):
    memory, values = wap_view
    before = bytes(memory.ram)
    found = targets.focused_text_target(memory)
    assert found['kind'] == 'wap_address'
    assert (found['id'], found['widget'], found['buffer'], found['buffer_handle']) == (
        values.id, values.widget, values.buffer, values.buffer_handle)
    assert found['count'] == found['cursor'] == found['characters'] == 7
    assert found['capacity'] == 32 and found['max_characters'] == 100
    assert not found['encoding_is_numeric']
    assert bytes(memory.ram) == before
    assert all(address < 0x04000000 for address, _ in memory.reads)


def test_wap_identity_survives_native_heap_growth_and_utf8_cursor(wap_view):
    memory, values = wap_view
    before = targets.focused_text_target(memory)
    node = values.heap + 0xA00
    memory.put(values.heap + values.buffer_handle * 4, 0xA00 // 4, 2)
    for offset, value in ((0, 2), (2, 104), (4, values.buffer_handle), (6, 96)):
        memory.put(node + offset, value, 2)
    raw = 'http://é'.encode('utf-8') + b'\0'
    memory.put(node + 8, int.from_bytes(raw, 'little'), len(raw))
    memory.put(values.widget + 52, 95, 2)
    memory.put(values.widget + 2, 9, 2)
    memory.put(values.widget + 4, 8, 2)
    after = targets.focused_text_target(memory)
    assert after['identity'] == before['identity']
    assert after['buffer'] != before['buffer'] and after['capacity'] == 95
    assert after['count'] == after['cursor'] == 9 and after['characters'] == 8
    memory.put(targets.WAP_VIEW + 0xA0, 5, 2)
    assert targets.focused_text_target(memory)['identity'] != before['identity']


def test_wap_original_lock_bits_are_mutable_and_do_not_replace_the_owner(wap_view):
    memory, values = wap_view
    before = targets.focused_text_target(memory)
    for depth in (6, 7, 0):
        memory.put(values.widget - 8, (depth << 4) | 2, 1)
        found = targets.focused_text_target(memory)
        assert found['lock_depth'] == depth and found['identity'] == before['identity']


@pytest.mark.parametrize('fault', [
    'generic_overlay', 'background_view', 'background_root', 'not_initialized',
    'inactive', 'other_toolkit', 'empty', 'too_many', 'negative_focus', 'wrong_kind',
    'heap_mmio', 'heap_overflow', 'missing_handle', 'bad_offset', 'wrong_owner',
    'free_allocation', 'small_record', 'bad_total', 'disabled', 'read_only',
    'other_class', 'other_mode', 'bad_capacity', 'zero_maximum', 'wrong_char_count',
    'cursor_overflow', 'utf8_cursor', 'invalid_utf8', 'missing_terminator',
])
def test_wap_discovery_rejects_stale_owner_and_malformed_utf8_heap(wap_view, fault):
    memory, v = wap_view
    faults = {
        'generic_overlay': (targets.CURRENT_CONTROLLER, 4, 1),
        'background_view': (v.state, 2, 2),
        'background_root': (targets.BOUND_ROOT, v.root + 4, 4),
        'not_initialized': (targets.WAP_INITIALIZED, 0, 4),
        'inactive': (targets.WAP_VIEW + 0x24, 0, 4),
        'other_toolkit': (targets.WAP_VIEW + 0x48, targets.WAP_TOOLKIT_MARKER + 4, 4),
        'empty': (targets.WAP_VIEW + 0xB8, 0, 2),
        'too_many': (targets.WAP_VIEW + 0xB8, 11, 2),
        'negative_focus': (targets.WAP_VIEW + 0xBA, 0xFFFF, 2),
        'wrong_kind': (targets.WAP_VIEW + 0xC6, 1, 2),
        'heap_mmio': (targets.WAP_HEAP, 0x06000000, 4),
        'heap_overflow': (targets.WAP_HEAP_SIZE, 0x200000, 4),
        'missing_handle': (targets.WAP_VIEW + 0xC4, 0, 2),
        'bad_offset': (v.heap + v.id * 4, 0xFFFF, 2),
        'wrong_owner': (v.widget - 4, v.id + 1, 2),
        'free_allocation': (v.widget - 8, 1, 1),
        'small_record': (v.widget - 2, 0x80, 2),
        'bad_total': (v.widget - 6, 0x87, 2),
        'disabled': (v.widget + 8, 0, 4),
        'read_only': (v.widget + 28, 1, 4),
        'other_class': (v.widget + 64, targets.WAP_TEXT_CLASS + 4, 4),
        'other_mode': (v.widget + 68, 1, 2),
        'bad_capacity': (v.widget + 52, 33, 2),
        'zero_maximum': (v.widget + 54, 0, 2),
        'wrong_char_count': (v.widget + 4, 8, 2),
        'cursor_overflow': (v.widget + 2, 8, 2),
        'invalid_utf8': (v.buffer, 0xFF, 1),
    }
    if fault == 'utf8_cursor':
        raw = 'http://é'.encode('utf-8') + b'\0'
        memory.put(v.buffer, int.from_bytes(raw, 'little'), len(raw))
        memory.put(v.widget + 4, 8, 2)
        memory.put(v.widget + 2, 8, 2)  # Splits the two-byte character.
    elif fault == 'missing_terminator':
        memory.put(v.buffer, int.from_bytes(b'x'*32, 'little'), 32)
    else:
        memory.put(*faults[fault])
    assert targets.focused_text_target(memory) is None
    assert all(address < 0x04000000 for address, _ in memory.reads)
