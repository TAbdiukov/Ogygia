"""Read-only discovery of the original OT-715 view's focused text widget."""

from unicorn import UcError

from phoneemu.errors import Trap


RAM_START, RAM_END = 0x03000000, 0x03200000
CONTROLLERS = 0x03098888
CURRENT_CONTROLLER = 0x030989A1
BOUND_ROOT = 0x030989A4
VIEW_STACK, VIEW_DEPTH = 0x030989E4, 0x030989EE
VIEW_DESCRIPTORS = 0x03DF8F60
GROUP_INDEX = 0x03DFDC8A
WIDGET_RANGES = 0x03DF64E8
WIDGET_OFFSETS, WIDGET_TYPES = 0x03DF623C, 0x03DF6404
VISIBILITY, STYLE_OFFSETS = 0x03DF6504, 0x03DF7180
INPUT_MODES, INPUT_MODE_COUNT = 0x03DFF9A4, 29
NUMERIC_ALPHABET = frozenset(b'0123456789+P.*#')

# CONFIRMED in the supplied firmware's original 03DC1E16/03DC21F4 and
# 03E0EBCC instructions, rather than Hex-Rays' lost base-pointer additions.
# The adjacent ROM tables bound 228 widget offsets/types, fourteen range
# endpoints, and 1,598 per-style visibility entries. Type zero is the native
# text widget (render/init/deinit callbacks 03E0D665/03E0D1EB/03E0D2F5).
WIDGET_COUNT = (WIDGET_TYPES - WIDGET_OFFSETS) // 2
RANGE_ENDPOINTS = (VISIBILITY - WIDGET_RANGES) // 2
VISIBILITY_COUNT = (STYLE_OFFSETS - VISIBILITY) // 2
TEXT_RECORD_SIZE = 0x84


def _ram(address, size, alignment=1):
    return (isinstance(address, int) and address % alignment == 0 and
            size > 0 and RAM_START <= address < address + size <= RAM_END)


def _numeric_characters(integer, read, input_mode):
    """Recognise the original single-byte numeric keypad repertoire.

    CONFIRMED: 03DF10CE copies a 32-byte mode row into 030AB0BC. Its
    first word points to twelve 8-byte {count, bytes_pointer} records.
    Original 03DF1232 emits a one-byte semantic packet for count <=0x80,
    and a two-byte packet for the flagged count >0x80. This establishes
    encoding independently of a field's visual style or its validator.
    """
    if not 0 <= input_mode < INPUT_MODE_COUNT:
        raise ValueError('unsupported native input mode')
    pointer = integer(INPUT_MODES + input_mode * 32, 4)
    if not pointer:
        return ''
    if pointer & 3 or not 0x03DF0000 <= pointer < pointer + 96 <= 0x03E00000:
        raise ValueError('invalid native keypad character table')
    characters = set()
    for key in range(12):
        record = pointer + key * 8
        count = integer(record, 1)
        if count > 0x80:
            return ''  # Original producer uses a two-byte character packet.
        if not count:
            continue
        source = integer(record + 4, 4)
        if not 0x03DF0000 <= source < source + count <= 0x03E00000:
            raise ValueError('invalid native keypad character payload')
        characters.update(read(source, count))
    if (not set(b'0123456789').issubset(characters) or
            not characters.issubset(NUMERIC_ALPHABET)):
        return ''
    return ''.join(chr(character) for character in sorted(characters))


def focused_text_target(machine):
    """Return a bound, visible, uniquely focused native text target, or None.

    This never writes guest memory or reads MMIO. The caller must separately
    guard the supported firmware and the CPU context for a native function
    call. The identity excludes mutable text/cursor contents, while retaining
    every pointer and allocation identity used by the call.
    """
    def read(address, size):
        value = machine.read(address, size)
        if len(value) != size:
            raise ValueError('short native text metadata read')
        return value

    def integer(address, size):
        return int.from_bytes(read(address, size), 'little')

    try:
        depth = integer(VIEW_DEPTH, 1)
        if not 1 <= depth <= 10:
            return None
        controller = integer(VIEW_STACK + depth - 1, 1)
        if controller >= 10 or integer(CURRENT_CONTROLLER, 1) != controller:
            return None
        record = CONTROLLERS + controller * 24
        state = integer(record + 4, 4)
        view_state = integer(record + 8, 4)
        context = integer(record + 12, 4)
        root = integer(record + 16, 4)
        header = integer(record + 20, 4)
        if (not _ram(state, 12, 4) or not _ram(view_state, 12, 4) or
                not _ram(context, 4, 4) or not _ram(root, 4, 4) or
                not _ram(header, 12, 4)):
            return None
        if (integer(BOUND_ROOT, 4) != root or
                integer(BOUND_ROOT + 4, 4) != header or
                integer(BOUND_ROOT + 8, 4) != context or
                integer(BOUND_ROOT + 12, 4) != view_state):
            return None

        view = integer(state, 2)
        # 0x0FFF is the native unbound-view sentinel at 03DC1DC4. Accept
        # established IDs below that sentinel, without wrapping bad IDs.
        if view >= 0x0FFF:
            return None
        descriptor = read(VIEW_DESCRIPTORS + view * 4, 4)
        group, style_index = descriptor[2], descriptor[3]
        # CONFIRMED: original 03E00B5C writes the input-engine mode to
        # header+0 in the basic group5 editor; 03E00B4A distinguishes mode5.
        # Custom view headers have different layouts. In particular Chinese
        # SMS group9/view180/widget204 has header[0]=0, but native EDD0
        # inserts Unicode text there. Interpreting that byte as mode0's
        # numeric keypad table would reject legitimate committed host text.
        # Widget+34 is also visual/editing style, not an input alphabet.
        input_mode = integer(header, 1) if group == 5 else None
        numeric_characters = (_numeric_characters(integer, read, input_mode)
                              if input_mode is not None else '')
        encoding_is_numeric = bool(numeric_characters)
        range_index = integer(GROUP_INDEX + group, 1)
        if range_index >= RANGE_ENDPOINTS - 1:
            return None
        start = integer(WIDGET_RANGES + range_index * 2, 2)
        end = integer(WIDGET_RANGES + (range_index + 1) * 2, 2)
        if not 0 <= start < end <= WIDGET_COUNT:
            return None
        visible_start = integer(STYLE_OFFSETS + style_index * 2, 2)
        if visible_start + end - start > VISIBILITY_COUNT:
            return None

        targets = []
        for widget_id in range(start, end):
            if integer(WIDGET_TYPES + widget_id, 1) != 0:
                continue
            if integer(VISIBILITY + (visible_start + widget_id - start) * 2, 2) == 0xFFFF:
                continue
            offset = integer(WIDGET_OFFSETS + widget_id * 2, 2)
            widget = root + offset
            if offset == 0xFFFF or not _ram(widget, TEXT_RECORD_SIZE, 4):
                return None
            # Original 03E0EBCC tests bit 1 at record+44. Bit 0 is not an
            # enable guard: the real SMS editor has flags 0x56 here.
            if not integer(widget + 0x44, 1) & 2:
                continue
            buffer = integer(widget + 0x48, 4)
            count = integer(widget + 0x4C, 2)
            capacity = integer(widget + 0x4E, 2)
            style = integer(widget + 0x34, 1)
            cursor = integer(widget + 0x18, 2)
            if not _ram(buffer, capacity) or count > capacity or cursor > count:
                return None
            # Establish that the allocation is actually readable without
            # interpreting or changing the firmware's explicit-length text.
            read(buffer, capacity)
            # CONFIRMED in the native Chinese SMS lifecycle: cancelling
            # composition changes +34 from 6 to 2 after the key is consumed,
            # while owner, field, allocation and committed text stay intact.
            # This mutable display/editing state must not cancel queued host
            # characters. Keep the actual ownership/input/allocation guards.
            identity = (controller, state, view_state, view, root, header,
                        context, widget, widget_id, input_mode,
                        numeric_characters, buffer, capacity)
            targets.append(dict(controller=controller, root=root, header=header,
                                context=context, widget=widget, id=widget_id,
                                style=style, buffer=buffer, count=count,
                                capacity=capacity, cursor=cursor, view=view,
                                style_index=style_index, state=state,
                                view_state=view_state, input_mode=input_mode,
                                encoding_is_numeric=encoding_is_numeric,
                                native_numeric_characters=numeric_characters,
                                identity=identity))
        # Ambiguous focus is not permission to type into an arbitrary buffer.
        return targets[0] if len(targets) == 1 else None
    except (UcError, Trap, ValueError, OverflowError, IndexError):
        return None
