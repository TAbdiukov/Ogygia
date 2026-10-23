"""Read-only host metadata guards; declared table layout, no firmware runs."""
from types import SimpleNamespace

import pytest

from ot756 import text_targets as t


@pytest.fixture
def editor():
    data, reads = {}, []
    def put(address, value, size=4):
        raw = value if isinstance(value, bytes) else value.to_bytes(size, 'little')
        data.update((address+i, byte) for i, byte in enumerate(raw))
    def read(address, size):
        reads.append((address, size))
        assert (0x03000000 <= address < address+size <= 0x033CEBB8
                or 0x03800000 <= address < address+size <= 0x04000000), 'Unexpected device read'
        return bytes(data.get(address+i, 0) for i in range(size))
    m = SimpleNamespace(read=read, memory=SimpleNamespace(descriptors=[
        SimpleNamespace(base=0x03000000, size=0x3CEBB8, permissions='rw')]))
    state, context, root, view, buffer = (0x03001000, 0x03001800, 0x03002000, 0x03003000, 0x03005000)
    put(t.ACTIVE_COUNT, 1, 1); put(t.ACTIVE_IDS, 0, 1); put(t.CURRENT, 0, 1)
    for offset, value in ((4,state),(8,state),(12,context),(16,root),(20,view)):
        put(t.ROOTS+offset, value)
    for address, value in ((t.BOUND_ROOT,root),(t.BOUND_VIEW,view),
                           (t.BOUND_CONTEXT,context),(t.BOUND_HEADER,state)):
        put(address, value)
    put(state, 93, 2); put(view, 9, 1)
    put(t.DESCRIPTORS+4*93, bytes((0,0,5,57)))
    put(t.GROUP_INDEX+5, 6, 1)
    put(t.RANGES+2*6, 101, 2); put(t.RANGES+2*7, 118, 2)
    put(t.TYPES, b'\xff'*t.WIDGET_COUNT)
    put(t.TYPES+109, 0, 1); put(t.OFFSETS+2*109, 0x40, 2)
    put(t.VISIBILITY, b'\xff\xff'*17); put(t.VISIBILITY+2*8, 0, 2)
    put(t.STYLES+2*57, 0, 2)
    widget=root+0x40
    put(widget+0x44, 2, 1); put(widget+0x48, buffer)
    put(widget+0x4C, 1, 2); put(widget+0x4E, 160, 2); put(widget+0x18, 1, 2)
    put(buffer, b'1'+bytes(159))
    put(t.INPUT_MODES+32*9, 0x03E4E438)
    for i, char in enumerate(b'0123456789*#'):
        put(0x03E4E438+8*i, 1, 1)
        put(0x03E4E438+8*i+4, 0x03801000+i)
        put(0x03801000+i, char, 1)
    return SimpleNamespace(machine=m, data=data, reads=reads, put=put, state=state,
        context=context, root=root, view=view, buffer=buffer, widget=widget)


def test_native_basic_number_owner_is_read_only_and_tracks_mutable_cursor_separately(editor):
    e=editor; before=dict(e.data)
    target=t.focused_text_target(e.machine)
    assert (target['id'],target['view'],target['mode'],target['count'],target['cursor']) == (109,93,9,1,1)
    assert target['encoding_is_numeric'] and set(target['native_numeric_characters']) == set('0123456789*#')
    assert e.data == before
    e.put(e.widget+0x18, 0, 2)
    next_target=t.focused_text_target(e.machine)
    assert next_target['cursor'] == 0 and next_target['identity'] == target['identity']


@pytest.mark.parametrize('changed', ('active-count','current','active-id','root-binding','view-binding',
    'context-binding','header-binding','group','mode','type','hidden','focus','count','cursor','device-buffer','readonly','double-focus'))
def test_foreign_or_malformed_field_cannot_be_a_typing_target(editor, changed):
    e=editor
    if changed=='active-count': e.put(t.ACTIVE_COUNT, 13, 1)
    elif changed=='current': e.put(t.CURRENT, 1, 1)
    elif changed=='active-id': e.put(t.ACTIVE_IDS, 12, 1)
    elif changed=='root-binding': e.put(t.BOUND_ROOT, e.root+4)
    elif changed=='view-binding': e.put(t.BOUND_VIEW, e.view+4)
    elif changed=='context-binding': e.put(t.BOUND_CONTEXT, e.context+4)
    elif changed=='header-binding': e.put(t.BOUND_HEADER, e.state+4)
    elif changed=='group': e.put(t.DESCRIPTORS+4*93+2, 6, 1)
    elif changed=='mode': e.put(e.view, 33, 1)
    elif changed=='type': e.put(t.TYPES+109, 1, 1)
    elif changed=='hidden': e.put(t.VISIBILITY+2*8, 0xFFFF, 2)
    elif changed=='focus': e.put(e.widget+0x44, 0, 1)
    elif changed=='count': e.put(e.widget+0x4C, 161, 2)
    elif changed=='cursor': e.put(e.widget+0x18, 2, 2)
    elif changed=='device-buffer': e.put(e.widget+0x48, 0x06004014)
    elif changed=='readonly': e.machine.memory.descriptors[0].permissions='r'
    elif changed=='double-focus':
        e.put(t.TYPES+110, 0, 1); e.put(t.OFFSETS+2*110, 0x40, 2)
        e.put(t.VISIBILITY+2*9, 0, 2)
    before=dict(e.data)
    assert t.focused_text_target(e.machine) is None
    assert e.data == before and not any(0x06000000 <= a < 0x07000000 for a,_ in e.reads)


def test_basic_unicode_mode_is_identified_without_assuming_number_contact_mapping(editor):
    e=editor
    e.put(t.INPUT_MODES+32*9, 0)
    target=t.focused_text_target(e.machine)
    assert target is not None and target['encoding_is_numeric'] is False
    assert target['native_numeric_characters'] == ''
