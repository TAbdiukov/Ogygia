"""Timer inputs remain available during ordinary native application work.

Task/dispatcher, timer records and application bytes are controlled inputs.
Original PUSH/body LDRH and the real17540 collector execute. Count variations
exercise only the first timer input; they do not claim application parsing,
DSP publication/completion, deferred callback or complete IRQ return.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_source0_timer import seed_due,original_entry,BODY,H30,SHADOW
from test_ot756_deadline18_active import due,NODE,CONTROL
from test_ot756_mailbox_demand import architecture,fields
from test_ot756_flash_execute import until


ACTIVITY=(0x03167ACF,0x03166AEC,0x03167ACD)


def first_body(m,kind='deadline18'):
    (due if kind=='deadline18' else seed_due)(m)
    original_entry(m);until(m,0x16C48,budget=20,quantum=1000)
    assert m.board.source0_timer.kind==kind
    return m


def activity(m,values):
    for address,value in zip(ACTIVITY,values):m.write(address,bytes((value,)))


def protected(m):
    return (architecture(m),fields(m.board.source0_timer),fields(m.board.deadline_timer),
        fields(m.board.queued_timer),fields(m.board.dsp_mailbox),m.board.interrupts.snapshot(),
        m.read(BODY,0x20),m.read(SHADOW,2),tuple(m.read(a,1) for a in ACTIVITY),
        m.board.timers.elapsed_ticks,m.board.timers.epochs,m.device_transaction)


@pytest.mark.parametrize('kind,values',(
    ('queued25',(1,0,0)),('queued25',(255,0,0)),
    ('deadline18',(1,0,0)),('deadline18',(255,0,0)),
    ('queued25',(0,128,0)),('queued25',(0,0,255)),
    ('deadline18',(42,255,255)),('deadline18',(1,1,1))))
def test_original_first_timer_ldrh_does_not_require_quiet_application_bytes(controlled_library,kind,values):
    m=first_body(controlled_library,kind);activity(m,values);s=m.board.source0_timer
    peers=deepcopy((m.board.deadline_timer.due,m.board.queued_timer.due))
    before=(tuple(m.read(a,1) for a in ACTIVITY),m.board.interrupts.causes,
        m.board.timers.elapsed_ticks,m.board.timers.epochs)
    m.pending=None;m.cpu.run(1)
    assert m.cpu.reg(15)==0x16C4A and m.cpu.reg(0)==s.handler['frame_number']//1326
    assert s.inputs['first30'] and not s.inputs['body_done']
    assert (tuple(m.read(a,1) for a in ACTIVITY),m.board.interrupts.causes,
        m.board.timers.elapsed_ticks,m.board.timers.epochs)==before
    assert (m.board.deadline_timer.due,m.board.queued_timer.due)==peers
    assert m.board.dsp_mailbox.published==m.board.dsp_mailbox.ready_serviced==0


def test_native_deadline_collector_commits_with_the_observed_application_flag(controlled_library):
    m=due(controlled_library);activity(m,(1,0,0));original_entry(m)
    before=deepcopy(m.board.deadline_timer.due)
    until(m,0x16D0A,budget=20,quantum=1000)
    d=m.board.deadline_timer;s=m.board.source0_timer
    assert m.read(NODE,3)==b'\0\xff\1' and m.read(NODE+4,8)==bytes(8)
    assert m.read(CONTROL+4,2)==b'\xff\0' and d.active is None
    assert d.due==before and s.counter_acknowledged_generation==0
    assert (d.history[-1]['low'],d.history[-1]['high'])==(0,0x8000)
    assert s.inputs['header']==3 and s.inputs['body_done'] and not s.inputs['last30']
    assert tuple(m.read(a,1)[0] for a in ACTIVITY)==(1,0,0)


@pytest.mark.parametrize('boundary',(0x1762E,0x17630))
def test_active_application_flag_survives_native_collector_replacement_archives(controlled_library,tmp_path,boundary):
    m=due(controlled_library);activity(m,(1,0,0));original_entry(m)
    until(m,boundary,budget=20,quantum=1000)
    before=protected(m);path=tmp_path/'CONTROLLED-active-application-collector.ppst'
    save_state(m,path);r=load_state(m,path)
    assert r is not m and protected(r)==before
    until(r,0x16D0A,budget=20,quantum=1000)
    assert r.board.deadline_timer.active is None and r.board.deadline_timer.due is not None
    assert tuple(r.read(a,1)[0] for a in ACTIVITY)==(1,0,0)
    assert protected(m)==before


def test_timer_read_does_not_inspect_application_activity_or_optional_dsp_body_permission(controlled_library,monkeypatch):
    m=first_body(controlled_library);activity(m,(1,255,255));read=m.read
    def bounded(address,size):
        assert not any(address<=a<address+size for a in ACTIVITY)
        return read(address,size)
    def forbidden(*args):pytest.fail('software counts became a DSP permission for the timer input')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded)
        patch.setattr(type(m.board.dsp_mailbox),'owns_source0_body',forbidden)
        m.pending=None;m.cpu.run(1)
    assert m.cpu.reg(15)==0x16C4A


@pytest.mark.parametrize('changed',('local','saved-status-base','saved-shadow','return','selected-status'))
def test_real_initialized_body_and_status_guards_remain_pre_effect(controlled_library,changed):
    m=first_body(controlled_library);activity(m,(1,255,255))
    if changed=='local':m.w32(BODY+4,2)
    elif changed=='saved-status-base':m.w32(BODY+0xC,0x06004002)
    elif changed=='saved-shadow':m.w32(BODY+0x10,SHADOW+2)
    elif changed=='return':m.w32(BODY+0x1C,0x16BF1)
    else:m.write(SHADOW,b'\x08\0')
    before=protected(m)
    with pytest.raises(Trap):m.board.read(H30,2)
    assert protected(m)==before
