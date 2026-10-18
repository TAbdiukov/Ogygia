"""Controlled record-C constructor/writer fragments, not native FS allocation.

Selected-code and live queued pool prerequisites use the retained explicit
fixtures. Parent/FCB8/router/task ancestry is declared input. Original local
constructors, BL/PUSH, selected FT17 merges/commands/polls/return execute.
EB84's remote byte constructor is a separately labelled original MOV/STRB fragment;
its intervening directory bookkeeping is excluded. No FS/task result is supplied.
"""
from collections import deque
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import nor_byte_tail as lanes
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_nor_byte_tail import architecture, STACK_BASE
from test_ot756_nor_packed_write import protected as old_protected
from test_ot756_ft17_lanes import seed_ft17, unlock_original
from test_ot756_flash_execute import until


S,P=0x0314DCA8,0x0314DD10
UPPER,PREFIX,LOW=0x3C57A,0x3C54A,0x3C580
# Native return : (fragment entry, source relative to parent or None, count, byte).
# Header entries execute their preceding original marker as well.
CASES={
 0x03B6E32D:(0x03B6E312,0x7E,1,0x7F),
 0x03B6E37F:(0x03B6E312,0x78,8,None),
 0x03B6E39B:(0x03B6E312,0x7E,1,0xFE),
 0x03B6E53B:(0x03B6E51E,0x70,6,None),
 0x03B6E66D:(0x03B6E654,0x7E,1,0x7F),
 0x03B6E6A7:(0x03B6E654,0x78,8,None),
 0x03B6E6C3:(0x03B6E654,0x7E,1,0xFE),
 0x03B6E7D9:(0x03B6E7C8,None,8,None),
 0x03B6E815:(0x03B6E804,None,3,None),
 0x03B6E845:(0x03B6E828,None,3,None),
 0x03B6E883:(0x03B6E870,None,3,None),
 0x03B6E8A7:(0x03B6E886,0x7E,1,0x3F),
 0x03B6E8D3:(0x03B6E886,0x68,6,None),
 0x03B6E907:(0x03B6E8EE,0x7E,1,0x3F),
 0x03B6E98D:(0x03B6E972,0x7E,1,3),
 0x03B6E9FD:(0x03B6E9E4,0x7E,1,0x1F),
 0x03B6EA8D:(0x03B6EA74,0x7E,1,3),
 0x03B6EABB:(0x03B6EA8C,0x7E,1,0x1F),
 0x03B6EAE5:(0x03B6EACC,0x7E,1,3),
 0x03B6EB89:(0x03B6EB76,0x7E,1,3),
 0x03B6EC27:(0x03B6EC0E,0x7E,1,3),
}
EXTERNAL={0x03B6E7D9,0x03B6E815,0x03B6E845,0x03B6E883}


def seed(m,caller=0x03B6E32D,parity=0):
    unlock_original(m)
    f=seed_ft17(m,count=8,offset=2,data=b'\x14\x2B\x42\x59\x70\x87\x9E\xB5')
    # Explicit outer owners only; inner frames below P are rebuilt by BL/PUSH.
    m.write(S,b'\xA5'*0x278)
    for offset,value in ((0xFC,0x03B6FDC9),(0x1AC,0x03B7F3D7),
            (0x1CC,0x03B6F121),(0xDC,f['initial']),(0xE0,P+0x120),
            (0x100,2),(0x104,0x2B),(0x108,8),(0x10C,2),(0x110,0x2A0),
            (0x114,0),(0x118,0),(0x1D4,2),(0x1E8,f['queue']),(0x1EC,f['initial']),
            (0xD4,P+0x7E),(0xCC,P+0x90),
            (0x40,3),(0x20,4),(0x48,0x100),(0x3C,3),(0x38,2),
            (0x60,3),(0xC4,6),(0x30,6),(0x8C,0x100),(0xB4,0)):
        m.w32(P+offset,value)
    m.write(P+0x7C,b'\x9E\x0B')
    m.write(P+0x120,bytes((0x2B,0x2C))+bytes(48))
    m.write(S+0x1F2,b'\x0C')
    # An already-read six-byte record is a declared input to E51E. Its final
    # word is replaced by the original MVN/STRH; no successful NOR read claimed.
    m.write(P+0x70,b'\x2B\x04\x02\0\x02\0')
    target=0x02E202BE+parity;relative=target-0x02800000
    m.write(P+0x96,b'\xB0\x02');m.write(P+0x98,b'\xB0\x02')
    m.w32(P+0x80,relative-0x2B0-6);m.w32(P+0x84,relative-0x2B0-6)
    if caller in (0x03B6E37F,0x03B6E6A7):
        m.w32(P+(0x80 if caller==0x03B6E37F else 0x84),relative-0x2B0)
    elif caller in (0x03B6E53B,0x03B6E8D3):m.w32(P+0x80,relative-0x106)
    elif caller==0x03B6E98D:m.w32(P+0x5C,relative-2*8-6)
    elif caller==0x03B6EA8D:m.w32(P+0xE4,relative-0x2A0-6)
    elif caller in EXTERNAL:
        m.w32(P+0x54,relative-(2 if caller in (0x03B6E7D9,0x03B6E815) else 0))
        if caller==0x03B6E815:m.w32(P+0x3C,5)
    for reg,value in ((0,3),(1,0),(2,0),(3,0),(4,0x502C),(5,0),
            (6,1),(7,P+0x120),(10,STACK_BASE),(13,P),(14,0x03B6FDC9)):
        m.cpu.set_reg(reg,value)
    if caller==0x03B6E53B:m.cpu.set_reg(4,0)
    if caller==0x03B6EB89:
        # A separate original two-instruction MOV/STRB constructor. The directory
        # bookkeeping after EB22 and before EB76 is explicitly not executed.
        m.cpu.set_reg(0,3);m.cpu.set_reg(3,P+0x60)
        m.cpu.branch(0x03B6EB1F);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
        m.run(1,quantum=2)
        assert m.cpu.reg(15)==0x03B6EB22 and m.read(P+0x7E,1)==b'\3'
    m.cpu.branch(CASES[caller][0]|1);m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    until(m,(caller&~1)-4,budget=1000,quantum=20)
    source,count=m.cpu.reg(1),m.cpu.reg(2)
    offset=CASES[caller][1]
    assert (m.cpu.reg(0),count)==(relative,CASES[caller][2])
    expected_source=(f['initial']+(1 if caller in (0x03B6E845,0x03B6E883) else 0)
                     if offset is None else P+offset)
    assert source==expected_source
    data=m.read(source,count);fixed=CASES[caller][3]
    if fixed is not None:assert data==bytes((fixed,))
    if caller==0x03B6E37F:assert data==b'\x2B\0\2\0\xA0\x0B\x7F\x0C'
    if caller==0x03B6E6A7:assert data==b'\x2B\0\3\0\xA1\x0B\x7F\0'
    if caller==0x03B6E53B:assert data==b'\x2B\4\2\0\xFF\xFF'
    if caller==0x03B6E8D3:assert data==b'\x2C\5\3\0\x20\0'
    f.update(caller=caller,target=target,source=source,call_count=count,
             call_data=data,before=m.flash._array(target-1,count+2),
             calls=m.nor_byte_tail.calls,operations=m.flash.completed_operations)
    return f


def finish(m,f):
    until(m,f['caller']&~1,budget=2000,quantum=20)
    expected=bytearray(f['before'])
    for i,b in enumerate(f['call_data']):expected[i+1]&=b
    assert m.flash._array(f['target']-1,f['call_count']+2)==bytes(expected)
    assert m.cpu.reg(0)==0 and m.cpu.reg(13)==P and m.board.interrupts.depth==0
    assert m.flash.pending is None and m.flash.mode=='array'
    assert m.flash.completed_operations-f['operations']==(f['call_count']+(f['target']&1)+1)//2
    records=list(m.nor_byte_tail.history)[-(m.nor_byte_tail.calls-f['calls']):]
    assert records and {r['outer_return'] for r in records}=={f['caller']}
    for r in records:
        assert r['family'].startswith('record-c-')
        if f['caller'] in EXTERNAL:
            assert r['allocation']==f['allocation'] and r['initial_buffer']==f['initial']
        else:
            assert not {'queue','allocation','capacity','node','node_capacity','handle','operation'} & r.keys()
    m.nor_byte_tail.validate_state()


def protected(m,f):
    return old_protected(m,f),m.read(S,0x278),m.flash._array(f['target']-1,f['call_count']+2)


def entered_upper(m,f):
    assert not f['target']&1
    until(m,0x3C578,budget=1000,quantum=20)
    m.run(1,quantum=1)  # Retire original ADD, before the model-owned LDRH.
    assert m.cpu.reg(15)==UPPER and m.pending is None
    return m


@pytest.mark.parametrize('caller',tuple(CASES))
def test_all_record_c_original_constructor_calls_program_only_their_source_extent(controlled_library,caller):
    m=controlled_library;f=seed(m,caller);finish(m,f)


@pytest.mark.parametrize('caller',(0x03B6E32D,0x03B6E37F,0x03B6E8D3,0x03B6E845))
def test_record_c_odd_target_prefix_and_consumed_payload_lanes_are_native(controlled_library,caller):
    m=controlled_library;f=seed(m,caller,1);finish(m,f)


@pytest.mark.parametrize('stage',('pre-load','post-load','returned'))
def test_record_c_native_boundaries_restore_returned_replacement(controlled_library,tmp_path,stage):
    m=controlled_library;f=seed(m)
    if stage=='pre-load':entered_upper(m,f)
    elif stage=='post-load':until(m,0x3C57C,budget=1000,quantum=20)
    else:finish(m,f)
    old=m;before=protected(old,f);path=tmp_path/f'CONTROLLED-record-c-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m,f)==protected(old,f)==before
    if stage!='returned':finish(m,f)
    assert protected(old,f)==before


@pytest.mark.parametrize('changed',('parent','type','target','source','width'))
def test_record_c_live_guard_failure_preserves_all_effects(controlled_library,changed):
    m=controlled_library;f=seed(m);entered_upper(m,f)
    if changed=='parent':m.w32(S+0x164,0x03B6FDA1)
    elif changed=='type':m.write(S+0x1F2,b'\x08')
    elif changed=='target':m.w32(P+0x80,m.u32(P+0x80)+2)
    elif changed=='source':m.w32(S+0x38,P+0x7C)
    before=protected(m,f)
    with pytest.raises(Trap):m.nor_byte_tail.prepare(UPPER,4 if changed=='width' else 2)
    assert protected(m,f)==before


def test_record_c_local_does_not_read_queued_lease_unused_marker_or_other_records(controlled_library,monkeypatch):
    m=controlled_library;f=seed(m);entered_upper(m,f);before=protected(m,f);read=m.read
    def bounded(address,size):
        assert not any(address<end and begin<address+size for begin,end in (
            (P+0x68,P+0x7E),(P+0x7F,P+0x80),(P+0x84,P+0x96),
            (P+0x98,P+0xFC),(P+0x100,P+0x164),(P+0x1D0,P+0x1FC),
            (f['allocation']-4,f['allocation']+f['owners'][0]['capacity']+4)))
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded)
        packet=m.nor_byte_tail.prepare(UPPER,2)
        assert packet['result']==0 and packet['register']==0
        m.nor_byte_tail.apply(packet)
    assert m.cpu.reg(15)==UPPER+2 and m.read(P+0x7F,1)==b'\xA5'
    assert m.flash.snapshot()==before[0][-2]  # Assist alone cannot program NOR.


def test_record_c_external_slice_rejects_changed_live_allocation_and_stale_packet(controlled_library):
    m=controlled_library;f=seed(m,0x03B6E7D9);entered_upper(m,f)
    packet=m.nor_byte_tail.prepare(UPPER,2)
    m.write(f['allocation']+4,b'\x01\0');before=protected(m,f)
    with pytest.raises(Trap):m.nor_byte_tail.apply(packet)
    assert protected(m,f)==before


def test_record_c_retired_journal_never_reopens_local_or_request_ram(controlled_library,monkeypatch,tmp_path):
    m=controlled_library;f=seed(m,0x03B6E845);finish(m,f);before=deepcopy(m.nor_byte_tail.summary())
    def forbidden(*args):raise AssertionError('retired source RAM reopened')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',forbidden);m.nor_byte_tail.validate_state()
    path=tmp_path/'CONTROLLED-record-c-retired.ppst';save_state(m,path)
    assert load_state(m,path).nor_byte_tail.summary()==before
