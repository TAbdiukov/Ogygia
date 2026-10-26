"""Native mode2 volume-program paths retain real33/29-instruction cycles."""
import pytest
from ot756 import nor_poll_yield as poll
from phoneemu.savestates import load_state,save_state
from test_ot756_nor_poll_yield import busy,normalized
from test_ot756_frame_poll_yield import guest_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


@pytest.mark.parametrize('data,length',[(0x83D1,33),(0,29)])
def test_every_actual_mode2_phase_has_same_full_guest_state(controlled_library,tmp_path,monkeypatch,data,length):
    m=busy(controlled_library,mode=2,data=data,factory=False)
    path=tmp_path/'mode2.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    cycle=poll._HEAD+(()if data==0 else poll._PROGRAM_MODE2)+poll._FEED+poll._PROGRAM_STATUS+poll._TAIL
    assert len(cycle)==length
    for phase in range(length):
        q=4*length+(phase-cycle.index(a.cpu.reg(15)))%length
        before=b.instruction_entries
        a._frame_poll_run=(q,a.instruction_entries);b._frame_poll_run=(q,b.instruction_entries)
        try:
            with monkeypatch.context()as patch:
                patch.setattr(poll.BusyPollWitness,'observe',lambda *args:False);a.cpu.run(q)
            b.cpu.run(q)
        finally:a._frame_poll_run=b._frame_poll_run=None
        assert normalized(a)==normalized(b)and b.cpu.reg(15)==cycle[phase]
        assert b.instruction_entries-before>=length
        omitted=a.instruction_entries-b.instruction_entries
        assert omitted>0 and omitted%length==0
        assert a.board.timers.service_writes-b.board.timers.service_writes==omitted//length
        assert not b.flash_execute._poll_witness.samples


@pytest.mark.parametrize('data',[0x83D1,0])
def test_normal_epoch_and_archive_mode2_join(controlled_library,tmp_path,monkeypatch,data):
    m=busy(controlled_library,mode=2,data=data,factory=False)
    path=tmp_path/'source.ppst';save_state(m,path)
    a,b=load_state(m,path),load_state(m,path)
    with monkeypatch.context()as patch:
        patch.setattr(poll.BusyPollWitness,'observe',lambda *args:False);a.run(1,quantum=16000,device_ticks=1)
    b.run(1,quantum=16000,device_ticks=1)
    assert normalized(a)==normalized(b)and a.instruction_entries>b.instruction_entries
    assert a.board.timers.elapsed_ticks==b.board.timers.elapsed_ticks==1
    assert a.board.card_channel_transport.last_entry==a.instruction_entries
    assert b.board.card_channel_transport.last_entry==b.instruction_entries
    after=tmp_path/'after.ppst';save_state(b,after);c=load_state(b,after)
    assert guest_state(b)==guest_state(c)


@pytest.mark.parametrize('change',['mode-argument','factory','pending-erase','pending-data'])
def test_unproved_mode2_context_does_not_yield(controlled_library,monkeypatch,change):
    m=busy(controlled_library,mode=2,data=0x83D1,factory=change=='factory')
    if change=='mode-argument':m.w32(m.cpu.reg(13)+0x40,1)
    elif change=='pending-erase':m.flash.pending['kind']='erase';m.flash.pending['value']=None
    elif change=='pending-data':m.flash.pending['value']=0
    original=poll.BusyPollWitness.observe;accepted=[]
    def observed(self,view,address,width):
        result=original(self,view,address,width);accepted.append(result);return result
    monkeypatch.setattr(poll.BusyPollWitness,'observe',observed)
    m._frame_poll_run=(132,m.instruction_entries)
    try:m.cpu.run(132)
    finally:m._frame_poll_run=None
    assert accepted and not any(accepted)
