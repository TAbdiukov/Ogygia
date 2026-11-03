"""Actual delayed native shutdown zero; no fake keypad request or status input."""
from copy import copy,deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.analog_shutdown_queued_zero import AnalogShutdownQueuedZero,PORT,STORE_PC,FRAME_SP
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_ZERO_STATE')
    if not fw or not path:pytest.skip('external unlocked image and genuine shutdown zero pre-store state required')
    p=Path(path);d=json.loads(p.with_name('diagnostic.json').read_text());profile=OT208Profile(**d['settings'])
    m=load_state(OT208Machine(fw,profile),p)
    assert m.cpu.reg(15)==STORE_PC and m.instruction_clock()==206917873 and m.device_clock()==515149053
    return fw,p,profile,m


@pytest.fixture
def f(actual):
    m=actual[3];row=m.audio_runtime_epochs.active
    c=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],
        stop=deepcopy(row.stop.snapshot()),off=deepcopy(row.off.snapshot()),shutdown=deepcopy(row.shutdown.snapshot()),
        program=deepcopy(row.program.snapshot()),tone=deepcopy(row.tone.snapshot()),afe=deepcopy(m.afe_pending_audio_start.snapshot()),
        queue=bytes(row.stop._register_queue_before),clock=m.device_clock())
    c.analog=copy(m.analog_audio_power_request)
    for key,value in vars(c.analog).copy().items():
        if isinstance(value,(dict,list,tuple)):setattr(c.analog,key,deepcopy(value))
    def read(a,n):
        if 0x08000000<=a<a+n<=0x08400000:return c.image[a-0x08000000:a-0x08000000+n]
        data,off=(c.sram,a-0x40000000) if a>=0x40000000 else(c.low,a)
        return bytes(data[off:off+n])
    c.kwargs=dict(memory_read=read,registers=lambda n:c.regs[n],stop_snapshot=lambda:c.stop,off_snapshot=lambda:c.off,
        shutdown_snapshot=lambda:c.shutdown,program_snapshot=lambda:c.program,tone_snapshot=lambda:c.tone,
        analog_power_snapshot=c.analog.snapshot,afe_start_snapshot=lambda:c.afe,stop_register_queue=lambda:c.queue,
        authored_power_word=lambda:c.analog.backing[PORT],record_output=c.analog.record_shutdown_zero,device_clock=lambda:c.clock)
    c.owner=AnalogShutdownQueuedZero(c.image,**c.kwargs)
    return c


def issue(f,**changes):return f.owner.write_override(**(dict(address=PORT,width=2,value=0,pc=STORE_PC,sp=FRAME_SP)|changes))


def test_default_off_and_keytone_wait_context_do_not_capture_or_read_guest(f):
    f.owner._read=lambda *args:pytest.fail('disabled owner read guest')
    assert not issue(f) and f.analog._shutdown_zero is None
    f.owner.enabled=True;f.tone['native_sleep_call']={'explicit_synthetic':True}
    assert not issue(f) and f.analog._shutdown_zero is None


def test_actual_delayed_zero_keeps_old_keytone_and_shutdown_ledgers_and_unknown11(f):
    f.owner.enabled=True;before=deepcopy(f.analog.snapshot());parents=deepcopy((f.stop,f.off,f.shutdown,f.program,f.tone))
    assert issue(f)
    after=f.analog.snapshot();state=f.owner.snapshot();record=state['captured_request']
    assert record['proof']['cycle_serial']==12
    assert after['captured_keytone_cycle_outputs']==before['captured_keytone_cycle_outputs']
    assert after['captured_shutdown_cycle_low2']==before['captured_shutdown_cycle_low2']
    assert after['authored_configuration_word']==0 and after['partial_control_word']==dict(representative=0,known_mask=31,unknown_mask=0xFFE0)
    assert state['known_mask']==31 and state['unknown_mask']==0xFFE0
    assert (f.stop,f.off,f.shutdown,f.program,f.tone)==parents
    f.owner.validate_state()
    record['proof']['native_register_queue_before'][0]=0
    assert f.owner.snapshot()['captured_request']['proof']['native_register_queue_before'][0]==22
    assert not issue(f)
    with pytest.raises(Trap):f.analog.record_shutdown_zero(request=f.owner.snapshot()['captured_request'])


@pytest.mark.parametrize('bad',['width','pc','sp','register','flag','screen','object','queue','source-queue',
    'off','stop-frame','word','code','copy','clock'])
def test_unproved_delayed_zero_remains_diagnostic_without_authority_mutation(f,bad):
    f.owner.enabled=True;args={}
    if bad=='width':args['width']=4
    elif bad=='pc':args['pc']=STORE_PC+2
    elif bad=='sp':args['sp']=FRAME_SP+4
    elif bad=='register':f.regs[1]^=4
    elif bad in ('flag','screen','object','queue'):
        address={'flag':0x96A3D,'screen':0x712C6,'object':0x12748,'queue':0x45B80}[bad];f.low[address]^=1
    elif bad=='source-queue':f.queue=bytes([f.queue[0]^1])+f.queue[1:]
    elif bad=='off':f.off['stop_request_sha256']='0'*64
    elif bad=='stop-frame':f.stop['request']['frame_sp']=0x27FE4
    elif bad=='word':f.analog.backing[PORT]=0xFF
    elif bad=='code':f.image=f.image[:0xD8EAA]+bytes([f.image[0xD8EAA]^1])+f.image[0xD8EAB:]
    elif bad=='copy':f.sram[0x3200]^=1
    else:f.clock=0
    before=deepcopy(f.analog.snapshot())
    with pytest.raises(Trap):issue(f,**args)
    assert f.analog.snapshot()==before and f.owner.snapshot()['mcu_shutdown_zero_requests']==0


def test_real_board_executes_one_native_store_without_new_replies_or_guest_ram_changes(actual,tmp_path):
    fw,p,profile,_=actual;m=load_state(OT208Machine(fw,profile),p);row=m.audio_runtime_epochs.active
    old=deepcopy(m.analog_audio_power_request.snapshot());inputs=deepcopy(row.stop._inputs)
    memory=bytes(m.diagnostic_memory_read(0,0x100000));irq=m.interrupts.snapshot()
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert m.cpu.reg(15)==STORE_PC+2 and m.instruction_clock()==206917874
    assert m.analog_shutdown_queued_zero.snapshot()['mcu_shutdown_zero_requests']==1
    assert m.board.afe.backing[PORT]==0
    assert bytes(m.diagnostic_memory_read(0,0x100000))==memory and m.interrupts.snapshot()==irq
    assert row.stop._inputs==inputs and row.tone.snapshot()['issued_test_inputs']==0
    assert m.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs']==old['captured_keytone_cycle_outputs']
    with pytest.raises(Trap):m.board.read(PORT,2)
    target=tmp_path/'native-shutdown-zero.ppst';save_state(m,target)
    restored=load_state(OT208Machine(fw,profile),target);result=compare(m,restored)
    assert result['equal'],result['differences']
    assert restored.analog_shutdown_queued_zero.snapshot()['captured_request']==m.analog_shutdown_queued_zero.snapshot()['captured_request']
