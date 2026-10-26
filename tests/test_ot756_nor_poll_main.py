"""Controlled second finite FT17 owner; these are not native boot evidence."""
from copy import deepcopy
import pytest
from ot756 import nor_poll_yield as poll
from phoneemu.savestates import load_state,save_state
from test_ot756_nor_poll_yield import busy,normalized
from test_ot756_frame_poll_yield import guest_state
from test_ot756_machine import firmware
from test_ot756_rom_library import controlled_library
from test_ot756_external_link import link_machine,launched

MAIN_TCB,MAIN_BASE,MAIN_SIZE,MAIN_ENTRY=0x1FFC,0x0314E948,0xC80,0x03CD66DB

def main_busy(m,mode=2,data=0x83D1):
    busy(m,mode=mode,data=data,factory=False)
    assert (poll.MAIN_TCB,poll.MAIN_STACK_BASE,poll.MAIN_STACK_SIZE,poll.MAIN_ENTRY)==(MAIN_TCB,MAIN_BASE,MAIN_SIZE,MAIN_ENTRY)
    sp=MAIN_BASE+0x168
    m.w32(0x2D30,MAIN_TCB);m.w32(MAIN_TCB+0x18,MAIN_BASE);m.w32(MAIN_TCB+0x1C,MAIN_SIZE)
    m.w32(MAIN_BASE,MAIN_ENTRY);m.write(sp,bytes(0x40));m.w32(sp+0x40,mode)
    m.cpu.set_reg(10,MAIN_BASE);m.cpu.set_reg(13,sp)
    return m

@pytest.mark.parametrize('mode,data,length',[(0,0x83D1,34),(1,0x83D1,36),(2,0x83D1,33),
                                          (0,0,29),(1,0,29),(2,0,29)])
def test_main_retires_real_current_cycle_before_whole_cycle_yield(controlled_library,tmp_path,monkeypatch,mode,data,length):
    m=main_busy(controlled_library,mode,data);path=tmp_path/'main.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path);start=b.instruction_entries;q=4*length
    a._frame_poll_run=(q,a.instruction_entries);b._frame_poll_run=(q,start)
    try:
        with monkeypatch.context()as patch:
            patch.setattr(poll.BusyPollWitness,'observe',lambda *args:False);a.cpu.run(q)
        b.cpu.run(q)
    finally:a._frame_poll_run=b._frame_poll_run=None
    assert normalized(a)==normalized(b)
    omitted=a.instruction_entries-b.instruction_entries
    assert b.instruction_entries-start>=length and omitted>0 and omitted%length==0
    assert a.board.timers.service_writes-b.board.timers.service_writes==omitted//length
    assert b.cpu.reg(15)==poll.FIRST
    assert not b.flash_execute._poll_witness.active and not b.flash_execute._poll_witness.samples

def decline_after_real_orbit(m,monkeypatch,change):
    original=poll.BusyPollWitness.observe;start=m.instruction_entries;checked=[];calls=[]
    def foreign(*args):calls.append(args);raise AssertionError('foreign CPU reader called')
    def observed(self,view,address,width):
        if address==poll.FIRST and m.instruction_entries-start==33:
            assert self.samples[address][0]==start
            with monkeypatch.context()as patch:
                sp=m.cpu.reg(13)
                if change=='tcb':m.w32(0x2D30,0x1DFC)
                elif change=='stack-base':m.w32(MAIN_TCB+0x18,MAIN_BASE+4)
                elif change=='stack-size':m.w32(MAIN_TCB+0x1C,MAIN_SIZE+4)
                elif change=='bottom-entry':m.w32(MAIN_BASE,MAIN_ENTRY+2)
                elif change=='r10':m.cpu.set_reg(10,MAIN_BASE+4)
                elif change=='sp-below':m.cpu.set_reg(13,MAIN_BASE-4)
                elif change=='sp-end':m.cpu.set_reg(13,MAIN_BASE+MAIN_SIZE-0x40)
                elif change=='sp-align':m.cpu.set_reg(13,sp+2)
                elif change=='mode2-argument':m.w32(sp+0x40,1)
                elif change=='irq':m.board.interrupts.causes|=2;m.board.interrupts.mask&=~2
                elif change=='foreign-reader':patch.setattr(m.cpu,'_read_register',foreign)
                elif change=='active-sim':m.board.card_channel_transport.tx_started=True
                elif change=='code':m.memory.write_code(poll.COPY_BASE,b'\0\0')
                elif change=='genuine-external':assert m.board.external_link.pending
                else:raise AssertionError(change)
                before=(m.cpu.snapshot(),m.flash.snapshot(),deepcopy({k:v for k,v in vars(m.board.timers).items()if k not in('_machine','trace')}))
                checked.append(original(self,view,address,width))
                assert (m.cpu.snapshot(),m.flash.snapshot(),{k:v for k,v in vars(m.board.timers).items()if k not in('_machine','trace')})==before
            m.uc.emu_stop();return False
        return original(self,view,address,width)
    monkeypatch.setattr(poll.BusyPollWitness,'observe',observed)
    m._frame_poll_run=(132,start)
    try:m.cpu.run(132)
    finally:m._frame_poll_run=None
    assert checked==[False]and calls==[]

@pytest.mark.parametrize('change',['tcb','stack-base','stack-size','bottom-entry','r10','sp-below','sp-end',
    'sp-align','mode2-argument','irq','foreign-reader','active-sim','code'])
def test_main_wrong_constructor_or_active_peer_keeps_native_path(controlled_library,monkeypatch,change):
    decline_after_real_orbit(main_busy(controlled_library),monkeypatch,change)

def test_main_genuine_pending_external_event_keeps_native_path(link_machine,monkeypatch):
    m=launched(link_machine);pending=deepcopy(m.board.external_link.pending)
    main_busy(m);decline_after_real_orbit(m,monkeypatch,'genuine-external')
    assert m.board.external_link.pending==pending

@pytest.mark.parametrize('quantum',[1,32,33])
def test_main_cannot_yield_without_one_full_current_run_cycle(controlled_library,tmp_path,monkeypatch,quantum):
    m=main_busy(controlled_library);path=tmp_path/'main.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    with monkeypatch.context()as patch:
        patch.setattr(poll.BusyPollWitness,'observe',lambda *args:False);a.run(1,quantum=quantum,device_ticks=1)
    b.run(1,quantum=quantum,device_ticks=1)
    assert guest_state(a)==guest_state(b)and a.instruction_entries==b.instruction_entries

def test_main_normal_archive_replacement_and_resume(controlled_library,tmp_path):
    m=main_busy(controlled_library);m.run(1,quantum=1000,device_ticks=1)
    path=tmp_path/'main-busy.ppst';save_state(m,path);n=load_state(m,path)
    assert guest_state(m)==guest_state(n)
    assert m.flash_execute._poll_witness is not n.flash_execute._poll_witness
    assert not n.flash_execute._poll_witness.samples and not n.flash_execute._poll_witness.active
    m.run(1,quantum=1000,device_ticks=1);n.run(1,quantum=1000,device_ticks=1)
    assert guest_state(m)==guest_state(n)and m.instruction_entries==n.instruction_entries
