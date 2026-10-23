"""Read-only ownership of the OT756 native basic editor.

All offsets below come from this image's DF4012/DF43C4/E62B56 instructions.
Browser/custom editor mode ownership is separate from this basic group.
"""
from unicorn import UcError
from phoneemu.errors import Trap

ROOTS, CURRENT = 0x032A680C, 0x032A695B
ACTIVE_IDS, ACTIVE_COUNT = 0x032A69A4, 0x032A69B0
BOUND_ROOT, BOUND_VIEW, BOUND_CONTEXT, BOUND_HEADER = (
    0x032A695C, 0x032A6960, 0x032A6964, 0x032A6968)
DESCRIPTORS, GROUP_INDEX = 0x03E453A4, 0x03E4C03C
OFFSETS, TYPES = 0x03E41980, 0x03E41B8C
RANGES, VISIBILITY, STYLES = 0x03E41C92, 0x03E41CAC, 0x03E42E90
TYPE_TABLE, RECORD_SIZE = 0x03E418B0, 0xA0
INPUT_MODES, INPUT_MODE_COUNT = 0x03E4EA98, 33
NUMERIC_ALPHABET = frozenset(b'0123456789+P.*#')
WIDGET_COUNT = (TYPES - OFFSETS) // 2
RANGE_COUNT = (VISIBILITY - RANGES) // 2
VISIBLE_COUNT = (STYLES - VISIBILITY) // 2


def _ram(machine, address, size, alignment=1):
    """Only ordinary mapped writable RAM; never a Board/device-page read."""
    if (type(address) is not int or type(size) is not int or size <= 0
            or address % alignment or address + size > 1 << 32
            or not any(lo <= address < address + size <= hi for lo, hi in
                       ((0, 0x60000), (0x03000000, 0x033CEBB8)))):
        raise ValueError('Unbacked ordinary editor extent')
    if not any(r.base <= address and address + size <= r.base + r.size
               and 'r' in r.permissions and 'w' in r.permissions
               for r in machine.memory.descriptors):
        raise ValueError('Editor RAM permissions')


def _numeric_characters(integer, read, mode):
    """Derive ASCII numbers from this image's original 12-key mode table.

    E3DE44 copies 32-byte rows; E3DF8C emits one byte for count<=80h,
    or two-byte packets for a flagged count. It is not a widget style test.
    """
    if type(mode) is not int or not 0 <= mode < INPUT_MODE_COUNT:
        raise ValueError('Unknown native editor mode')
    pointer = integer(INPUT_MODES + 32 * mode, 4)
    if pointer == 0:
        return ''
    if pointer & 3 or not 0x03E4E438 <= pointer < pointer + 96 <= INPUT_MODES:
        raise ValueError('Unknown original character map')
    characters = set()
    for key in range(12):
        count = integer(pointer + 8 * key, 1)
        if count > 0x80:
            return ''
        if count:
            source = integer(pointer + 8 * key + 4, 4)
            if not 0x03800000 <= source < source + count <= 0x04000000:
                raise ValueError('Unknown original character bytes')
            characters.update(read(source, count))
    if not set(b'0123456789').issubset(characters) or not characters <= NUMERIC_ALPHABET:
        return ''
    return ''.join(map(chr, sorted(characters)))


def focused_text_target(machine):
    """Resolve one visible focused basic-editor field without guest writes.

    Group5 is the first supported mode owner: E518AA writes its view-state
    byte0 and E51CB0 copies the current input-engine mode there. Custom group
    mode ownership and browser focus are not inferred from visual style.
    """
    def read(address, size):
        value = machine.read(address, size)
        if len(value) != size:
            raise ValueError('Short native editor metadata')
        return value

    def integer(address, size):
        return int.from_bytes(read(address, size), 'little')

    try:
        count = integer(ACTIVE_COUNT, 1)
        if not 1 <= count <= 12:
            return None
        controller = integer(ACTIVE_IDS + count - 1, 1)
        if controller >= 12 or integer(CURRENT, 1) != controller:
            return None
        row = ROOTS + 24 * controller
        state, header, context, root, view_state = (
            integer(row + offset, 4) for offset in (4, 8, 12, 16, 20))
        for address, size in ((state, 8), (header, 4), (context, 4),
                              (root, 4), (view_state, 36)):
            _ram(machine, address, size, 4)
        if any(integer(address, 4) != expected for address, expected in
               ((BOUND_ROOT, root), (BOUND_HEADER, header),
                (BOUND_CONTEXT, context), (BOUND_VIEW, view_state))):
            return None
        view = integer(state, 2)
        if not 0 <= view < 0x0FFF or DESCRIPTORS + 4 * (view + 1) > 0x03E45C68:
            return None
        descriptor = read(DESCRIPTORS + 4 * view, 4)
        group, style_index = descriptor[2], descriptor[3]
        if group != 5:
            return None  # Other editor mode owners await original consumer proof.
        mode = integer(view_state, 1)
        numeric = _numeric_characters(integer, read, mode)
        index = integer(GROUP_INDEX + group, 1)
        if index >= RANGE_COUNT - 1:
            return None
        start, end = integer(RANGES + 2 * index, 2), integer(RANGES + 2 * index + 2, 2)
        visible = integer(STYLES + 2 * style_index, 2)
        if not 0 <= start < end <= WIDGET_COUNT or visible + end - start > VISIBLE_COUNT:
            return None
        targets = []
        for wid in range(start, end):
            if integer(TYPES + wid, 1) != 0 or integer(VISIBILITY + 2 * (visible + wid - start), 2) == 0xFFFF:
                continue
            widget = root + integer(OFFSETS + 2 * wid, 2)
            _ram(machine, widget, RECORD_SIZE, 4)
            if not integer(widget + 0x44, 1) & 2:
                continue
            buffer = integer(widget + 0x48, 4)
            length, capacity = integer(widget + 0x4C, 2), integer(widget + 0x4E, 2)
            cursor = integer(widget + 0x18, 2)
            _ram(machine, buffer, capacity)
            if length > capacity or cursor > length:
                return None
            read(buffer, capacity)
            identity = (controller, state, header, context, root, view_state,
                        view, wid, widget, mode, numeric, buffer, capacity)
            targets.append(dict(kind='native_editor', id=wid, widget=widget,
                controller=controller, state=state, header=header, context=context,
                root=root, view_state=view_state, view=view, mode=mode,
                encoding_is_numeric=bool(numeric), native_numeric_characters=numeric,
                buffer=buffer, count=length, capacity=capacity, cursor=cursor,
                identity=identity))
        return targets[0] if len(targets) == 1 else None
    except (UcError, Trap, ValueError, OverflowError, IndexError):
        return None
