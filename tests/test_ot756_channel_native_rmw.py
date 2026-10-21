"""Controlled native channel leafs after the retained nine-step initializer.

The actual072 C0 caller executes its original LDRB/BL/mask/store/return.
Other original BL sites receive declared scalar inputs at two owned stack
depths. These fragments establish stored readback, not a physical channel,
resource6144 lookup, DSP completion, waveform, GUI or boot result.
"""
from dataclasses import replace

import pytest

from ot756 import channel_parameters as p
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_channel_config import channel  # noqa:F401
from test_ot756_channel_parameters import enter,finish,old_record,protected
from test_ot756_external_link import start,until

END=p.STACK+p.SIZE
S,INPUT=0x0314C180,0x03150000
# Independent original caller/leaf/access/return and expected operation.
CASES={
    'low8':(0x03B27BC0,0x03B2BC78,0x03B2BC82,0x03B27BC6,p.C0),
    'set100':(0x03B2ADEA,0x03B2BDE4,0x03B2BDEE,0x03B2ADEE,p.C0),
    'clear100':(0x03B2AD8C,0x03B2BC38,0x03B2BC3E,0x03B2AD90,p.C0),
    'low2':(0x03B2BF52,0x03B2BC4C,0x03B2BC56,0x03B2BF56,p.C4),
    'low3':(0x03B2BCA8,0x03B2BC64,0x03B2BC70,0x03B2BCAC,p.D0),
}


def configured(m):
    enter(m);finish(m)
    return m


def leaf(m,kind='low8',arg=16,*,sp=S,boundary=None):
    call,read,store,ret,address=CASES[kind]
    if kind=='low8':m.write(INPUT,bytes((arg,)))
    start(m,call,((0,arg),(4,INPUT),(10,p.STACK)))
    m.cpu.set_reg(13,sp)
    until(m,read if boundary is None else boundary)
    assert m.cpu.reg(13)==sp
    return m


def complete(m,kind='low8'):
    until(m,CASES[kind][3])
    assert m.cpu.reg(0)==1
    m.board.validate_state();m.board.channel_config.validate_state()


@pytest.mark.parametrize('sp,arg',((S,16),(END-0x100,0xE7)))
def test_actual_C0_caller_executes_load_mask_store_and_retains_initializer(channel,sp,arg):
    m=configured(channel);retired=old_record(m)
    leaf(m,arg=arg,sp=sp)
    before=protected(m)
    assert m.board.read(p.C0,2)==0 and protected(m)==before
    assert not p.LATE_REGISTERS&set(m.board.configuration)
    complete(m)
    assert m.board.configuration[p.C0]==arg and old_record(m)==retired


@pytest.mark.parametrize('kind,arg,expected',(
    ('set100',0,0x100),('clear100',0,0),('low2',0,0),('low2',3,3),
    ('low3',2,0xA),('low3',7,0xF)))
def test_original_leaf_family_uses_current_stored_halfwords(channel,kind,arg,expected):
    m=configured(channel);retired=old_record(m)
    if kind=='clear100':leaf(m,'set100');complete(m,'set100')
    leaf(m,kind,arg,sp=END-0x100);complete(m,kind)
    assert m.board.configuration[CASES[kind][4]]==expected
    assert old_record(m)==retired
    if kind=='set100':
        leaf(m,'low8',0x42);complete(m)
        assert m.board.configuration[p.C0]==0x142


@pytest.mark.parametrize('boundary',(0x03B2BC78,0x03B2BC7A,0x03B2BC82,0x03B2BC84))
def test_actual_C0_load_store_boundaries_restore_returned_replacement(channel,tmp_path,boundary):
    m=configured(channel);retired=old_record(m)
    leaf(m,boundary=boundary)
    assert (p.C0 in m.board.configuration)==(boundary==0x03B2BC84)
    old=m;before=protected(old);path=tmp_path/f'CONTROLLED-LATE-C0-{boundary:x}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    complete(m)
    assert m.board.configuration[p.C0]==16 and old_record(m)==retired
    assert protected(old)==before


@pytest.mark.parametrize('changed',('width','caller','caller-code','helper-code','current-task',
    'entry','trampoline','clock','clock-type','protection','gate','lease','input','effective','mask','store-source'))
def test_general_native_leaf_storage_ignores_caller_operands_and_retains_real_safety_guards(channel,changed):
    m=configured(channel);write=changed in ('lease','mask','store-source')
    leaf(m,boundary=0x03B2BC82 if write else None)
    if changed=='caller':m.cpu.set_reg(14,0x03B2BCAD)  # Original BL, different leaf.
    elif changed=='caller-code':m.write(0x03B27BC2,b'\0\0')
    elif changed=='helper-code':m.write(0x03B2BC7C,b'\0\0')
    elif changed=='current-task':m.w32(0x2D30,p.TCB+0x40)
    elif changed=='entry':m.w32(p.STACK,p.ENTRY+2)
    elif changed=='trampoline':m.w32(END-12,0x03B80EEF)
    elif changed=='clock':m.board.requested_clock_mask&=~0x200
    elif changed=='clock-type':m.board.requested_clock_mask=None
    elif changed=='protection':
        m.memory.descriptors[:]=[replace(r,permissions='w') if r.base<=p.STACK<r.base+r.size else r
                                 for r in m.memory.descriptors]
    elif changed=='gate':m.board.interrupts.depth=1
    elif changed=='lease':m.device_transaction=(object(),p.C0,p.C0+2)
    elif changed=='input':m.cpu.set_reg(0,0x100)
    elif changed=='effective':m.cpu.set_reg(2,p.C4)
    elif changed=='mask':m.cpu.set_reg(3,0xFF01)
    before=protected(m)
    if changed in ('width','lease'):
        with pytest.raises(Trap):
            if write:m.board.write(p.C0,2,m.cpu.reg(0))
            else:m.board.read(p.C0,1)
        assert protected(m)==before
    elif changed=='clock-type':
        with pytest.raises(ValueError):m.board.validate_state()
        assert protected(m)==before
    elif write:
        value=m.cpu.reg(0)^(1 if changed=='store-source' else 0)
        m.board.write(p.C0,2,value)
        assert m.board.read(p.C0,2)==value and old_record(m)==before[2]
    else:
        assert m.board.read(p.C0,2)==0 and protected(m)==before


def test_generic_store_does_not_invent_an_atomic_read_modify_write_lease(channel):
    m=configured(channel);leaf(m,'set100');complete(m,'set100')
    leaf(m,boundary=0x03B2BC82)
    assert m.cpu.reg(1)==0x100 and m.cpu.reg(0)==0x110
    m.board.configuration[p.C0]=0  # Legal stored value, changed after native read.
    before=protected(m)
    m.board.write(p.C0,2,0x110)
    assert m.board.read(p.C0,2)==0x110 and old_record(m)==before[2]


@pytest.mark.parametrize('address,value',((p.C0,False),(p.C0,0x200),(p.C4,4),(p.D0,0)))
def test_saved_backing_accepts_any_uint16_and_rejects_noninteger(channel,tmp_path,address,value):
    m=configured(channel);m.board.configuration[address]=value
    before=protected(m)
    path=tmp_path/f'CONTROLLED-STORED-{address:x}-{value}.ppst'
    if type(value) is not int:
        with pytest.raises(ValueError):m.board.validate_state()
        save_state(m,path)
        with pytest.raises(ValueError):load_state(m,path)
    else:
        m.board.validate_state();save_state(m,path)
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==before
        assert clone.board.read(address,2)==value
    assert protected(m)==before


def test_native_leaf_guard_does_not_reopen_initializer_or_opaque_caller_data(channel,monkeypatch):
    m=configured(channel);leaf(m);before=protected(m);original=m.read
    def read(address,n):
        assert not (address<0x2A44 and 0x2A34<address+n)
        assert not (address<INPUT+1 and INPUT<address+n)
        if address<END and p.STACK<address+n:
            assert (address,n) in ((p.STACK,4),(END-12,4))
        return original(address,n)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',read)
        assert m.board.read(p.C0,2)==0
    assert protected(m)==before


def test_unrelated_address_ownership_is_host_only_and_cheap():
    assert p.owns_site(object(),0x060068C2) is False
