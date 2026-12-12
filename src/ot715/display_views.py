"""Read the active native OT-715 view descriptor for console notices."""
from .display import GUI_IMAGE_SHA256
from .text_targets import BOUND_ROOT, CONTROLLERS, VIEW_DEPTH, VIEW_STACK, _ram


ACTIVE_VIEW = BOUND_ROOT + 12
VOICE_MEMO_VIEW = 0x0127
VIEW_NAMES = {
    0x0006: 'Startup animation',
    0x0008: 'Insert SIM / SOS',
    0x0019: 'Home',
    0x00C5: 'Main menu',
    0x010D: 'Languages',
    VOICE_MEMO_VIEW: 'Voice memo',
}


def _menu_name(machine):
    # The native Tools and Settings lists reuse view 0x00C7. Their
    # filtered entries distinguish them while the selection can change.
    header = machine.u32(BOUND_ROOT + 4)
    context = machine.u32(BOUND_ROOT + 8)
    if not _ram(header, 0x38, 4) or not _ram(context, 0x32, 4):
        return None
    if machine.u32(header + 0x1C) != 0x03D572F5:
        return None
    count = int.from_bytes(machine.read(header + 0x36, 2), 'little')
    if not 1 <= count <= 16:
        return None
    entries = set(machine.read(context + 0x22, count))
    if {0x13, 0x15, 0x17, 0x18} <= entries:
        return 'Tools'
    if {0x52, 0x53, 0x54} <= entries:
        return 'Settings'
    return 'Native menu 0x00C7'


def native_view_id(machine, *, visible=False):
    if machine.firmware.sha256 != GUI_IMAGE_SHA256:
        return None
    depth = machine.read(VIEW_DEPTH, 1)[0]
    if not 1 <= depth <= 10:
        return None
    if visible:
        # A message can temporarily bind a controller outside the visible view stack.
        controller = machine.read(VIEW_STACK + depth - 1, 1)[0]
        if controller >= 10:
            return None
        descriptor = machine.u32(CONTROLLERS + 24 * controller + 8)
    else:
        descriptor = machine.u32(ACTIVE_VIEW)
    if not _ram(descriptor, 4, 4):
        return None
    return int.from_bytes(machine.read(descriptor, 2), 'little')


def display_view(machine):
    view = native_view_id(machine)
    if view == 0x00C7:
        return _menu_name(machine)
    if view is not None and view < 0x0FFF:
        return VIEW_NAMES.get(view, f'Native view 0x{view:04X}')
