"""Read-only ownership of OT756 native basic and browser editor fields.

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


def _basic_text_target(machine):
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


# Original Openwave6.2 document, queue and heap ownership. These are OT756
# addresses recovered from EB7E20/F291F8/EB779C/ECBAD0, not OT715 layouts.
BROWSER_HEAP, BROWSER_HEAP_SIZE = 0x03398628, 0x0339862C
BROWSER_VIEW_INDEX, BROWSER_VIEWS = 0x033952E0, 0x03392AAC
BROWSER_PRIORITY_QUEUE, BROWSER_DISPATCH_BUSY = 0x03397400, 0x03396DAC
BROWSER_TEXT_CLASS = 0x03FBF238
# F7D0B8's five original mode records live in the copied data allocation.
# F02674 consumes each record's character callback at+24 for event2.
BROWSER_MODES = ((0x033CBD08,0x03E876D1),(0x033CBD78,0x03E89A87),
                 (0x033CBDE8,0x03F27215),(0x033CBDB0,0x03F27215),
                 (0x033CBD40,0x03F27215))


def _browser_document_target(machine):
    """Resolve the native foreground browser's currently selected HTML input.

    EB7E20 requires tag27 and payload+24, flag1 at payload+36, then uses its
    text handle at+4. F2A3F4 rejects tag flag4; its native layout path reads
    payload through u16+72. Heap handles are 32-bit cell addresses; each allocation's
    twelve-byte header names the same cell. Physical pointers may relocate.
    """
    extents=[]
    def read(address, size):
        _ram(machine, address, size)
        extents.append((address,size))
        value = machine.read(address, size)
        if len(value) != size:
            raise ValueError('Short browser metadata')
        return value
    def u(address, size=4):
        return int.from_bytes(read(address, size), 'little')
    try:
        # DFD7C8's first foreground application must be browser1/state5.
        states = [u(0x032E63A8 + 20*i, 1) for i in range(5)]
        foreground = next((i for i, state in enumerate(states) if state in (5, 9)), None)
        if (foreground != 1 or states[1] != 5 or u(0x03398878) != 1
                or u(0x032FC0FA, 1) in (0, 1) or u(0x032FBF10, 1) != 1
                or u(0x03392C64) != 0):
            return None
        count = u(ACTIVE_COUNT, 1)
        if not 1 <= count <= 12:
            return None
        controller = u(ACTIVE_IDS + count-1, 1)
        if controller >= 12 or u(CURRENT, 1) != controller:
            return None
        row = ROOTS + 24*controller
        state, header, context, root, view_state = [u(row+offset) for offset in (4,8,12,16,20)]
        for address, size in ((state,8),(header,4),(context,4),(root,4),(view_state,36)):
            _ram(machine, address, size, 4)
        if (u(state,2) != 1 or any(u(address) != expected for address,expected in
                ((BOUND_ROOT,root),(BOUND_HEADER,header),(BOUND_CONTEXT,context),(BOUND_VIEW,view_state)))):
            return None  # The original application wrapper1 must be the bound active top.
        heap, heap_size = u(BROWSER_HEAP), u(BROWSER_HEAP_SIZE)
        if heap_size < 0x7810 or heap_size & 3:
            return None
        _ram(machine, heap, heap_size, 4)
        def allocation(handle, minimum):
            if handle & 3 or not heap <= handle < handle+4 <= heap+0x7800:
                raise ValueError('Foreign browser handle cell')
            data = u(handle)
            if data & 3 or not heap+0x780C <= data < heap+heap_size-4:
                raise ValueError('Foreign browser allocation')
            flags, owner, capacity = (u(data+offset) for offset in (-12,-8,-4))
            total = (capacity+15) & ~3
            if (flags & 3 != 1 or flags >> 16 == 0 or owner != handle
                    or capacity < minimum or data-12+total > heap+heap_size-4):
                raise ValueError('Invalid browser allocation header')
            _ram(machine,data,capacity,4)
            read(data,minimum)
            return data,capacity,(flags>>8)&255
        # Openwave loads this halfword separately from the adjacent state.
        index = u(BROWSER_VIEW_INDEX, 2)
        if not 1 <= index <= 16:
            return None
        document = BROWSER_VIEWS + 612*index
        if u(document-0x6C,1) != 1:
            return None
        length, selected = u(document+4,2), u(document+6,2)
        if not 1 <= length <= 0x7FFF or selected >= length:
            return None
        table_handle = u(document)
        table,_,_ = allocation(table_handle,4*length)
        tag_handle = u(table+4*selected)
        tag,_,_ = allocation(tag_handle,28)
        if u(tag,1) != 27 or u(tag+12,2)&4:
            return None
        payload_handle = u(tag+24)
        payload,_,_ = allocation(payload_handle,74)
        if not u(payload+36,1)&1:
            return None
        handle = u(payload+4)
        widget,allocated,pins = allocation(handle,160)
        if allocated != 160 or u(widget+0x50) != BROWSER_TEXT_CLASS or u(widget+12) != 1:
            return None
        mode = u(widget+84,2)
        if mode >= len(BROWSER_MODES):
            return None
        mode_record,character_callback = BROWSER_MODES[mode]
        if u(mode_record+24) != character_callback:
            return None
        buffer_handle = u(widget)
        buffer,allocated,_ = allocation(buffer_handle,1)
        capacity,maximum = u(widget+0x3C),u(widget+0x40)
        cursor,characters = u(widget+4,2),u(widget+6,2)
        if (capacity not in (allocated,allocated-1) or not 1 <= maximum <= 1024
                or not 1 <= capacity <= 0x7FFF or characters > maximum
                or u(widget+24) not in (0,1) or u(widget+88) not in (0,1)
                or u(widget+32) not in (0,1)):
            return None
        raw = read(buffer,allocated)
        end = raw.index(0)
        text = raw[:end].decode('utf-8')
        if end > capacity or characters != len(text) or cursor > end:
            return None
        raw[:cursor].decode('utf-8')
        identity = ('native_browser',controller,state,header,context,root,view_state,
                    heap,heap_size,index,table_handle,selected,tag_handle,payload_handle,
                    handle,buffer_handle,BROWSER_TEXT_CLASS,maximum,mode)
        return dict(kind='native_browser',id=handle,widget=widget,buffer=buffer,
            buffer_handle=buffer_handle,allocated_bytes=allocated,
            owned_extents=((heap,heap_size),(BROWSER_PRIORITY_QUEUE,1604),*extents),count=end,characters=characters,capacity=capacity,
            cursor=cursor,max_characters=maximum,lock_depth=pins,
            native_mode_index=mode,native_character_callback=character_callback,
            read_only=bool(u(widget+32)),insert_mode=bool(u(widget+24) and u(widget+88)),
            content=raw[:end],controller=controller,state=state,header=header,context=context,
            root=root,view_state=view_state,view=1,mode=None,encoding_is_numeric=False,
            native_numeric_characters='',identity=identity)
    except (UcError,Trap,ValueError,OverflowError,IndexError,UnicodeError,StopIteration):
        return None


def focused_text_target(machine):
    """Discover a basic editor or the distinct native browser document field."""
    return _basic_text_target(machine) or _browser_document_target(machine)
