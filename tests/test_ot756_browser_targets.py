"""Declared OT756 browser ownership records; no native arrival/boot claim."""
from types import SimpleNamespace
import pytest
from ot756 import text_targets as t

@pytest.fixture
def browser():
    data={};reads=[]
    def put(a,v,n=4):
        raw=v if isinstance(v,bytes) else v.to_bytes(n,'little')
        data.update((a+i,x) for i,x in enumerate(raw))
    def read(a,n):
        reads.append((a,n));assert not 0x06000000<=a<0x07000000
        return bytes(data.get(a+i,0)for i in range(n))
    m=SimpleNamespace(read=read,memory=SimpleNamespace(descriptors=[
        SimpleNamespace(base=0x03000000,size=0x3CEBB8,permissions='rw')]))
    heap,size=0x03300000,0x30000;cursor=heap+0x7800;cells=[]
    def allocate(capacity):
        nonlocal cursor
        cell=heap+4*len(cells);cells.append(cell);address=cursor+12
        put(cell,address);put(cursor,0x10001);put(cursor+4,cell);put(cursor+8,capacity)
        cursor+=(capacity+15)&~3
        return cell,address
    table,table_data=allocate(4);tag,tag_data=allocate(28)
    payload,payload_data=allocate(74);field,widget=allocate(160);buffer_handle,buffer=allocate(32)
    put(t.BROWSER_HEAP,heap);put(t.BROWSER_HEAP_SIZE,size)
    for a,v in [(0x032E63BC,5),(0x032FC0FA,2),(0x032FBF10,1)]:put(a,v,1)
    put(0x03398878,1);put(t.ACTIVE_COUNT,1,1);put(t.ACTIVE_IDS,2,1);put(t.CURRENT,2,1)
    state,context,root,view=0x03001000,0x03001800,0x03002000,0x03003000
    for o,v in [(4,state),(8,state),(12,context),(16,root),(20,view)]:put(t.ROOTS+48+o,v)
    for a,v in [(t.BOUND_ROOT,root),(t.BOUND_VIEW,view),(t.BOUND_CONTEXT,context),(t.BOUND_HEADER,state)]:put(a,v)
    put(state,1,2);put(t.BROWSER_VIEW_INDEX,1,2)
    document=t.BROWSER_VIEWS+612;put(document-0x6C,1,1)
    put(document,table);put(document+4,1,2);put(document+6,0,2)
    put(table_data,tag);put(tag_data,27,1);put(tag_data+24,payload)
    put(payload_data+4,field);put(payload_data+36,1,1)
    for a,v in [(widget,buffer_handle),(widget+12,1),(widget+24,1),(widget+88,1),
                (widget+60,32),(widget+64,128),(widget+80,t.BROWSER_TEXT_CLASS)]:put(a,v)
    put(widget+84,3,2);put(t.BROWSER_MODES[3][0]+24,t.BROWSER_MODES[3][1])
    put(buffer,b'http://'+bytes(25));put(widget+4,7,2);put(widget+6,7,2)
    return SimpleNamespace(m=m,data=data,reads=reads,put=put,heap=heap,size=size,
        table=table,table_data=table_data,tag=tag,tag_data=tag_data,payload=payload,
        payload_data=payload_data,field=field,widget=widget,buffer_handle=buffer_handle,
        buffer=buffer,document=document,state=state,root=root,view=view,allocate=allocate)


def test_original_browser_focus_uses_own_32bit_handle_cells_and_utf8(browser):
    b=browser;before=dict(b.data);target=t.focused_text_target(b.m)
    assert (target['kind'],target['id'],target['widget'],target['cursor'],target['characters'])==(
        'native_browser',b.field,b.widget,7,7)
    assert target['content']==b'http://' and target['identity'][0]=='native_browser'
    assert b.data==before and target['owned_extents'] and target['insert_mode']


def test_browser_focus_uses_the_view_halfword_without_adjacent_state(browser):
    browser.put(t.BROWSER_VIEW_INDEX + 2, 1, 2)
    target = t.focused_text_target(browser.m)
    assert target is not None and target['content'] == b'http://'
    assert (t.BROWSER_VIEW_INDEX, 2) in browser.reads
    assert (t.BROWSER_VIEW_INDEX, 4) not in browser.reads


@pytest.mark.parametrize('change',('other-app','background','platform-off','worker-off','not-initialized',
    'overlay','wrapper','binding','active-top','view-index','view-type','selection','tag-type',
    'disabled-tag','short-payload','disabled-payload','disabled-field','foreign-handle','freed','owner','refs','header-extent',
    'class','input-mode','mode-callback','capacity','maximum','count','cursor','utf8','termination','readonly-ram'))
def test_incompatible_browser_focus_is_refused_without_writes(browser,change):
    b=browser
    if change=='other-app':b.put(0x032E63A8,5,1)
    elif change=='background':b.put(0x032E63BC,9,1)
    elif change=='platform-off':b.put(0x032FC0FA,1,1)
    elif change=='worker-off':b.put(0x032FBF10,0,1)
    elif change=='not-initialized':b.put(0x03398878,0)
    elif change=='overlay':b.put(0x03392C64,1)
    elif change=='wrapper':b.put(b.state,556,2)
    elif change=='binding':b.put(t.BOUND_ROOT,b.root+4)
    elif change=='active-top':b.put(t.CURRENT,1,1)
    elif change=='view-index':b.put(t.BROWSER_VIEW_INDEX,17,2)
    elif change=='view-type':b.put(b.document-0x6C,6,1)
    elif change=='selection':b.put(b.document+6,1,2)
    elif change=='tag-type':b.put(b.tag_data,26,1)
    elif change=='disabled-tag':b.put(b.tag_data+12,4,2)
    elif change=='short-payload':b.put(b.payload_data-4,73)
    elif change=='disabled-payload':b.put(b.payload_data+36,0,1)
    elif change=='disabled-field':b.put(b.widget+12,0)
    elif change=='foreign-handle':b.put(b.payload_data+4,0x06004014)
    elif change=='freed':b.put(b.widget-12,0x10000)
    elif change=='owner':b.put(b.widget-8,b.field+4)
    elif change=='refs':b.put(b.widget-12,1)
    elif change=='header-extent':b.put(b.widget-4,b.size)
    elif change=='class':b.put(b.widget+80,t.BROWSER_TEXT_CLASS+4)
    elif change=='input-mode':b.put(b.widget+84,0xFFFF,2)
    elif change=='mode-callback':b.put(t.BROWSER_MODES[3][0]+24,0x03000001)
    elif change=='capacity':b.put(b.widget+60,33)
    elif change=='maximum':b.put(b.widget+64,1025)
    elif change=='count':b.put(b.widget+6,8,2)
    elif change=='cursor':b.put(b.widget+4,8,2)
    elif change=='utf8':b.put(b.buffer,b'\xff\0')
    elif change=='termination':b.put(b.buffer,b'A'*32)
    elif change=='readonly-ram':b.m.memory.descriptors[0].permissions='r'
    before=dict(b.data);assert t.focused_text_target(b.m)is None;assert b.data==before


def test_logical_field_identity_survives_native_allocation_relocation(browser):
    b=browser;old=t.focused_text_target(b.m);new=b.heap+0x20000
    for old_data,new_data,cell,capacity in [(b.widget,new,b.field,160),(b.buffer,new+0x200,b.buffer_handle,32)]:
        body=b.m.read(old_data,capacity);b.put(new_data-12,0x10001);b.put(new_data-8,cell)
        b.put(new_data-4,capacity);b.put(new_data,body);b.put(cell,new_data)
    after=t.focused_text_target(b.m)
    assert after['identity']==old['identity'] and after['widget']!=old['widget'] and after['buffer']!=old['buffer']


def test_readonly_is_native_mutable_eligibility_not_a_foreign_identity(browser):
    b=browser;old=t.focused_text_target(b.m);b.put(b.widget+32,1)
    after=t.focused_text_target(b.m);assert after['read_only'] and after['identity']==old['identity']


@pytest.mark.parametrize('mode',range(5))
def test_actual_mode_callback_identity_is_part_of_current_field_ownership(browser,mode):
    b=browser;b.put(b.widget+84,mode,2)
    record,callback=t.BROWSER_MODES[mode];b.put(record+24,callback)
    target=t.focused_text_target(b.m)
    assert target['native_mode_index']==mode and target['native_character_callback']==callback
    assert target['identity'][-1]==mode
