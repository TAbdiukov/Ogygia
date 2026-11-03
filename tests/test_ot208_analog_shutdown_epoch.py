"""Genuine fourth-stop nonzero boundary plus labelled synthetic low2 contexts."""
from copy import copy,deepcopy
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.analog_shutdown_cycle import AnalogShutdownCycle,_digest
from ot208.opaque_analog_audio_power_read import ADDRESS,READ_PC,FRAME_SP,PATH
from ot208.opaque_analog_audio_power_low2_clear import READ_PC as LOW2_PC,FRAME_SP as LOW2_SP,PATH as LOW2_PATH
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n)) for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_ANALOG_SHUTDOWN_EPOCH_STATE')
    if not fw or not path:pytest.skip('external unlocked image and genuine fourth-shutdown pre-read archive required')
    p=Path(path);d=json.loads(p.with_name('diagnostic.json').read_text())
    m=load_state(OT208Machine(fw,OT208Profile(**d['settings'])),p)
    assert m.cpu.reg(15)==READ_PC and m.instruction_clock()==200761881 and m.device_clock()==436269261
    return m


@pytest.fixture
def f(actual):
    m=actual
    c=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),regs=[m.cpu.reg(n) for n in range(16)],
        cpsr=m.cpu.cpsr,stop=deepcopy(m.virtual_wt_stop_cycle.snapshot()),off=deepcopy(m.opaque_audio_off_cycle.snapshot()),
        afe=deepcopy(m.afe_pending_audio_start.snapshot()),prior=deepcopy(m.analog_shutdown_output_cycle.snapshot()),
        queue=bytes(m.virtual_wt_stop_cycle._register_queue_before))
    c.analog=copy(m.analog_audio_power_request)
    for key,value in vars(c.analog).copy().items():
        if isinstance(value,(dict,list,tuple)):setattr(c.analog,key,deepcopy(value))
    c.backing=c.analog.backing
    def read(a,n):
        if 0x08000000<=a<a+n<=0x08400000:return c.image[a-0x08000000:a-0x08000000+n]
        data,off=(c.sram,a-0x40000000) if a>=0x40000000 else(c.low,a)
        return bytes(data[off:off+n])
    c.read=read
    c.kwargs=dict(cycle_serial=4,memory_read=read,registers=lambda n:c.regs[n],
        authored_power_word=lambda:c.backing[ADDRESS],analog_power_snapshot=c.analog.snapshot,
        stop_snapshot=lambda:c.stop,audio_off_snapshot=lambda:c.off,afe_start_snapshot=lambda:c.afe,
        prior_shutdown_snapshots=(lambda:c.prior,),stop_register_queue=lambda:c.queue,
        record_partial_clear=c.analog.record_shutdown_cycle_low2)
    c.owner=AnalogShutdownCycle(c.image,**c.kwargs)
    return c


def issue(f,**changes):
    return f.owner.read_override(**(dict(address=ADDRESS,width=2,pc=READ_PC,sp=FRAME_SP,r2=0)|changes))


def native(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.cpsr)
    for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    owner=AnalogShutdownCycle(f.image,**(f.kwargs|dict(memory_read=cpu.mem_read,
        registers=lambda n:cpu.reg_read(REGS[n]),enabled=True)))
    writes=[]
    def read(uc,offset,width,user):
        return owner.read_override(0x80500000+offset,width,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]),r2=uc.reg_read(REGS[2]))
    def write(uc,offset,width,value,user):
        assert owner.write_override(0x80500000+offset,width,value,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]))
    def global_write(uc,kind,a,n,v,user):
        writes.append((a,n,v));owner.observe_guest_write(a,n,v,pc=uc.reg_read(REGS[15]))
    def code(uc,pc,size,user):
        if owner.sequence_pending:owner.observe_instruction(pc,r0=uc.reg_read(REGS[0]),r1=uc.reg_read(REGS[1]),
            r2=uc.reg_read(REGS[2]),cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR),sp=uc.reg_read(REGS[13]))
        if pc in (PATH[-1],LOW2_PATH[-1]):uc.emu_stop()
    cpu.mmio_map(0x80500000,0x1000,read,None,write,None)
    cpu.hook_add(UC_HOOK_MEM_WRITE,global_write);cpu.hook_add(UC_HOOK_CODE,code)
    cpu.emu_start(READ_PC|1,0,count=32)
    return cpu,owner,writes


def test_default_off_and_unproved_phase_never_inspect_guest(f):
    f.owner._read=f.owner._regs=lambda *args:pytest.fail('inactive observer inspected guest')
    before=f.owner.snapshot()
    assert issue(f) is None and f.owner.snapshot()==before
    f.owner.enabled=True;f.stop['native_state2_observed']=False
    assert issue(f) is None and not f.owner.snapshot()['nonzero_read']['issued']


def test_actual_nonzero_branch_preserves_all_ram_and_histories(f):
    parents=deepcopy((f.analog.snapshot(),f.stop,f.off,f.afe,f.prior))
    cpu,owner,writes=native(f)
    assert owner.snapshot()['nonzero_read']['completed'] and not owner.sequence_pending and writes==[]
    assert owner.snapshot()['known_mask']==0x1F and owner.snapshot()['unknown_mask']==0xFFE0
    assert cpu.reg_read(REGS[0])==1 and cpu.reg_read(REGS[1])==0
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x60000033
    assert bytes(cpu.mem_read(0,len(f.low)))==bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000,len(f.sram)))==bytes(f.sram)
    assert (f.analog.snapshot(),f.stop,f.off,f.afe,f.prior)==parents


@pytest.mark.parametrize('bad',['width','pc','queue','baseline','cursor','state','flag','off','prior',
    'source','ledger','outputs','word','frame','code','event','event-time','control3','vbi'])
def test_only_this_fresh_native_request_and_unchanged_queue_can_admit(f,bad):
    f.owner.enabled=True;args={}
    if bad=='width':args['width']=4
    elif bad=='pc':args['pc']=READ_PC+2
    elif bad=='queue':f.low[0x45B80]^=1
    elif bad=='baseline':f.queue=bytes([f.queue[0]^1])+f.queue[1:]
    elif bad=='cursor':f.stop['native_shutdown_dequeue']['cursor']=7
    elif bad=='state':f.low[0x12748]=3
    elif bad=='flag':f.low[0x45B78]=0
    elif bad=='off':f.off['stop_request_sha256']='0'*64
    elif bad=='prior':f.prior['low2_clear']['completed']=False
    elif bad=='source':f.stop['request']['parents']['analog']='0'*64
    elif bad=='ledger':f.analog._shutdown_cycle_low2=()
    elif bad=='outputs':f.analog._keytone_cycle_outputs=None
    elif bad=='word':f.backing[ADDRESS]=0
    elif bad=='frame':f.sram[FRAME_SP-0x40000000+0x44]^=1
    elif bad=='event':f.stop['virtual_inputs'][-1]['control']=2
    elif bad=='event-time':f.stop['virtual_inputs'][1]['device_tick']=f.stop['virtual_inputs'][0]['device_tick']
    elif bad=='control3':f.stop['captured_native_control3']['value']=0
    elif bad=='vbi':f.stop['captured_pending_vbi839']['value']=0x838
    else:f.image=f.image[:0xD8EEA]+bytes([f.image[0xD8EEA]^1])+f.image[0xD8EEB:]
    before=f.owner.snapshot(),f.analog.snapshot()
    with pytest.raises(Trap):issue(f,**args)
    assert (f.owner.snapshot(),f.analog.snapshot())==before


def test_synthetic_next_l1audio_fragment_executes_native_low2_echo_with_unknown11(f):
    """Constructed caller frame tests code confinement, not a live later arrival."""
    cpu,owner,writes=native(f);source=deepcopy(f.analog.snapshot());prior=deepcopy((f.stop,f.off,f.prior))
    for offset,value in ((0x20,0x45B74),(0x34,0x080E9673),(0x54,0x081D79E1),(0x5C,0x08101AE3)):
        cpu.mem_write(LOW2_SP+offset,struct.pack('<I',value))
    values=[4,0x80500200,0,0,0x45BA4,0x45B24,0,0,19,1,0x400054B0,0x40007BD4,0,LOW2_SP,0x081AD6EB,LOW2_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR,0x60000033)
    for reg,value in zip(REGS,values):cpu.reg_write(reg,value)
    cpu.emu_start(LOW2_PC|1,0,count=32)
    assert owner.snapshot()['low2_clear']['completed'] and not owner.sequence_pending
    assert writes==[(ADDRESS,2,0x1C)]
    after=f.analog.snapshot()
    expected=deepcopy(source);expected.update(authored_configuration_word=0x1C,mcu_shutdown_cycle_low2_clears=2,
        captured_shutdown_cycle_low2=[*source['captured_shutdown_cycle_low2'],owner._publication()],
        partial_control_word=dict(representative=0x1C,known_mask=0x1F,unknown_mask=0xFFE0))
    assert after==expected and (f.stop,f.off,f.prior)==prior
    with pytest.raises(Trap):f.analog.record_shutdown_cycle_low2(cycle_serial=4)
    assert owner.read_override(ADDRESS,2,pc=LOW2_PC,sp=LOW2_SP) is None


@pytest.mark.parametrize('serial',[True,3,5])
def test_publication_cannot_replay_or_skip_an_actual_complete_output_epoch(f,serial):
    before=f.analog.snapshot()
    with pytest.raises(Trap):f.analog.record_shutdown_cycle_low2(cycle_serial=serial)
    assert f.analog.snapshot()==before


def synthetic_output(f,serial,kind,**changes):
    """Deliberately synthetic prospective request proof; not runtime evidence."""
    previous=f.analog._keytone_cycle_outputs
    proof=dict(cycle_serial=serial,keytone_request_sha256=f'{serial:064x}',
        keytone_sleep_call_sha256='2'*64,programming_history_sha256='3'*64,
        shutdown_history_sha256='4'*64,stop_history_sha256='5'*64,
        source_analog_history_sha256=_digest(f.analog.snapshot()),predecessor_history_sha256='6'*64,
        keytone_request_write_ordinal=60000+100*serial,keytone_observed_write_count=60000+100*serial,
        device_tick=100+serial,kernel_clock=10+serial,native_timer_entry=0x2F548)
    if kind=='ff':proof.update(zero_request_sha256=_digest(previous[-1]),known_gain_word=0x44)
    proof.update(changes)
    return dict(address=ADDRESS,width=2,value=0 if kind=='zero' else 0xFF,pc=0x080D8EAA,proof=proof)


def test_synthetic_later_outputs_append_separate_histories_without_resetting_actual_prefix(f):
    prefix=deepcopy(f.analog.snapshot())
    for serial in (4,5):
        f.analog.record_shutdown_cycle_low2(cycle_serial=serial)
        assert f.analog.snapshot()['partial_control_word']['representative']==0x1C
        zero=synthetic_output(f,serial,'zero')
        f.analog.record_keytone_cycle_output(cycle_serial=serial,kind='zero',request=zero)
        zero['proof']['native_timer_entry']=0
        assert f.analog.snapshot()['partial_control_word']['representative']==0
        ff=synthetic_output(f,serial,'ff')
        f.analog.record_keytone_cycle_output(cycle_serial=serial,kind='ff',request=ff)
        assert f.analog.snapshot()['partial_control_word']==dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)
        assert f.analog.snapshot()['captured_keytone_cycle_outputs'][:2]==prefix['captured_keytone_cycle_outputs']
        assert f.analog.snapshot()['captured_shutdown_cycle_low2'][0]==prefix['captured_shutdown_cycle_low2'][0]
    assert f.analog.snapshot()['mcu_keytone_cycle_outputs']==6
    assert f.analog.snapshot()['mcu_shutdown_cycle_low2_clears']==3


@pytest.mark.parametrize('bad',['old-ordinal','no-timer','bool-timer','unaligned-timer','mmio-timer',
    'source','serial','extra','ff-before-zero','ff-timer','ff-request','replay'])
def test_synthetic_later_output_requires_fresh_request_timer_and_exact_ledger(f,bad):
    f.analog.record_shutdown_cycle_low2(cycle_serial=4)
    request=synthetic_output(f,4,'zero');kind='zero';serial=4
    if bad=='old-ordinal':request['proof']['keytone_request_write_ordinal']=1
    elif bad=='no-timer':request['proof'].pop('native_timer_entry')
    elif bad=='bool-timer':request['proof']['native_timer_entry']=True
    elif bad=='unaligned-timer':request['proof']['native_timer_entry']=0x2F549
    elif bad=='mmio-timer':request['proof']['native_timer_entry']=0x80500208
    elif bad=='source':request['proof']['source_analog_history_sha256']='0'*64
    elif bad=='serial':serial=5
    elif bad=='extra':request['proof']['invented_status']=0
    elif bad=='ff-before-zero':kind='ff';request=synthetic_output(f,4,kind)
    elif bad in ('ff-timer','ff-request','replay'):
        f.analog.record_keytone_cycle_output(cycle_serial=4,kind='zero',request=request)
        if bad=='replay':request=synthetic_output(f,4,'zero')
        else:
            kind='ff';request=synthetic_output(f,4,kind)
            request['proof']['native_timer_entry' if bad=='ff-timer' else 'keytone_request_sha256']=0x2F54C if bad=='ff-timer' else 'a'*64
    before=deepcopy(f.analog.snapshot())
    with pytest.raises(Trap):f.analog.record_keytone_cycle_output(cycle_serial=serial,kind=kind,request=request)
    assert f.analog.snapshot()==before


def test_actual_fourth_cleanup_completes_before_fifth_fir_and_roundtrips_all_histories(actual,tmp_path):
    """Real integrated fourth low2 arrival; no constructed frame or history."""
    path=os.environ.get('OT208_AFTER_ANALOG_SHUTDOWN_EPOCH_STATE')
    if not path:pytest.skip('genuine post-fourth-cleanup pre-fifth-FIR archive required')
    p=Path(path);d=json.loads(p.with_name('diagnostic.json').read_text())
    manifest=json.loads(p.with_name('source-manifest.json').read_text())
    assert manifest['changes']==[] and manifest['guest_patches'] is False and manifest['history_reconstruction'] is False
    m=load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],OT208Profile(**d['settings'])),p)
    assert m.cpu.reg(15)==0x080D97C4 and m.instruction_clock()==200772672 and m.device_clock()==436280052
    state=m.analog_shutdown_epoch.snapshot()
    assert state['cycle_serial']==4 and not state['sequence_pending']
    assert state['nonzero_read']['issued'] and state['nonzero_read']['completed']
    assert state['low2_clear']==dict(issued=True,completed=True,read_pc=LOW2_PC,store_pc=0x081842BC,
        clobber_gate=LOW2_PATH[-1],board_store_validated=True,global_store_observed=True)
    assert (state['representative'],state['known_mask'],state['unknown_mask'])==(0x1C,0x1F,0xFFE0)
    assert state['source_analog_history_sha256']==_digest(actual.analog_audio_power_request.snapshot())
    assert state['stop_request_sha256']==_digest(m.virtual_wt_stop_cycle.snapshot()['request'])
    analog=m.analog_audio_power_request.snapshot();old=actual.analog_audio_power_request.snapshot()
    assert analog['captured_shutdown_cycle_low2']==[*old['captured_shutdown_cycle_low2'],m.analog_shutdown_epoch._publication()]
    assert analog['mcu_shutdown_cycle_low2_clears']==2 and analog['captured_keytone_cycle_outputs']==old['captured_keytone_cycle_outputs']
    assert analog['partial_control_word']==dict(representative=0x1C,known_mask=0x1F,unknown_mask=0xFFE0)
    assert m.analog_shutdown_output_cycle.snapshot()==actual.analog_shutdown_output_cycle.snapshot()
    for field in ('opaque_audio_off_control','opaque_second_audio_off_control','opaque_third_audio_off_control',
                  'virtual_wt_stop_service','virtual_second_wt_stop_service','virtual_third_wt_stop_service',
                  'virtual_initial_playback_ack','virtual_keytone_start','virtual_second_keytone_start'):
        after,before=getattr(m,field).snapshot(),getattr(actual,field).snapshot()
        if 'invalidating_stop_write' in after:
            # The next real native open retires prior stop owners; their input
            # and request history is retained, with that latest write recorded.
            assert after['invalidating_stop_write']==dict(address=0x12749,width=1,value=0,pc=0x080E8F50)
            before['invalidating_stop_write']=after['invalidating_stop_write']
        if 'observed_absolute_writes' in after:
            assert type(after['observed_absolute_writes']) is int
            assert before['observed_absolute_writes']<=after['observed_absolute_writes']==m.board.sherif.counts['writes']
            before['observed_absolute_writes']=after['observed_absolute_writes']
        assert after==before
    assert m.virtual_wt_stop_cycle.snapshot()['issued_notifications']==7
    assert m.virtual_wt_stop_cycle.snapshot()['native_state2_observed'] is True
    assert m.board.sherif.word_known_mask(0x5800037E)==3
    target=tmp_path/'real-fourth-cleanup.ppst';save_state(m,target)
    restored=load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],OT208Profile(**d['settings'])),target)
    result=compare(m,restored)
    assert result['equal'],result['differences']
