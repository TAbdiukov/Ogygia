"""Host labels for identified native views; raw IDs retain their meaning."""
from types import MappingProxyType


VIEW_NAMES = MappingProxyType({
    27: 'Home (static)',
    28: 'Home (animated)',
    172: 'Contacts',
    264: 'Main menu (12 items)',
})


def view_name(view):
    return VIEW_NAMES.get(view)


def format_view(view):
    if view is None:
        return '—'
    identifier = f'0x{view:04X}'
    name = view_name(view)
    return f'{name} ({identifier})' if name else identifier
