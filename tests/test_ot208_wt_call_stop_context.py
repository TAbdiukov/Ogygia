"""Genuine pre90C4 sources; private native CPU fixtures are not live acceptance."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_wt_stop_service import STOP_PC,STOP_COMMIT_PC
from ot208 import wt_call_stop_context as context

REGS=tuple(getattr(arm,'UC_ARM_REG_R'+str(n))for n in range(13))+(arm.UC_ARM_REG_SP,arm.UC_ARM_REG_LR,arm.UC_ARM_REG_PC)


@pytest.fixture(scope='module')
def actual():
    fw,run=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_CALL_STOP_RUN')
    if not fw or not run:pytest.skip('external image and genuine call-origin pre90C4 archive required')
    run=Path(run);path=run/'pre-stop13.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='f63e456f174ad5da4a6fb07d51d32a84e9504c1a6199b07c350e744f614b1381'
    p=json.loads((run/'proof.json').read_text());assert p['error']is None and p['source_changes']==[]
    assert p['new_contacts']is False
    profile=OT208Profile(**json.loads((run/'pre-stop13-diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,profile),path)
    assert m.cpu.reg(15)==0x080E90C4 and m.native_key_event_count==22 and not m.keypad.pressed
    return m


@pytest.fixture
def f(actual):
    owner=actual.audio_runtime_epochs._construct_next().stop
    f=SimpleNamespace(owner=owner,image=actual.firmware.data,low=bytearray(actual.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(actual.diagnostic_memory_read(0x40000000,0xA000)),regs=[actual.cpu.reg(n)for n in range(16)],
        tick=actual.device_clock(),program=deepcopy(owner._programming()),analog=deepcopy(owner._analog()),
        stops=[deepcopy(fn())for fn in owner._previous_stops],starts=[deepcopy(fn())for fn in owner._previous_starts])
    def read(address,size):
        for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('stop provenance performed functional MMIO')
    f.read=read;owner._read=read;owner._regs=lambda n:f.regs[n];owner._clock=lambda:f.tick
    owner._programming=lambda:f.program;owner._analog=lambda:f.analog
    owner._previous_stops=tuple(lambda n=n:f.stops[n]for n in range(12))
    owner._previous_starts=tuple(lambda n=n:f.starts[n]for n in range(12))
    owner._irq=lambda:pytest.fail('passive native producer fixture issued an IRQ')
    return f


def native_stop(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,0x33)
    for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    f.owner._read=cpu.mem_read;f.owner._regs=lambda n:cpu.reg_read(REGS[n]);writes=[]
    def code(uc,pc,width,user):
        if pc in(STOP_PC,STOP_COMMIT_PC):
            assert f.owner.observe_native_instruction(pc)is True
            if pc==STOP_COMMIT_PC:uc.emu_stop()
    def store(uc,kind,address,width,value,user):
        writes.append((address,width,value,uc.reg_read(REGS[15])))
        f.owner.observe_native_store(address,width,value,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.hook_add(UC_HOOK_MEM_WRITE,store)
    cpu.emu_start(0x080E90C5,0,count=3)
    assert writes==[(0x12749,1,1,STOP_PC)]and cpu.reg_read(REGS[15])==STOP_COMMIT_PC
    return cpu


def test_private_original_dispatcher_routes_actual157c_packet_to_stop_string_handler(f):
    """Original code+packet in isolation; no new live transport receipt."""
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in((0,f.low),(0x08000000,f.image)):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,0x33);cpu.reg_write(REGS[0],0x28078);cpu.reg_write(REGS[13],0x80000)
    seen=[]
    def code(uc,pc,width,user):
        seen.append(pc)
        if pc==0x0810BE30:uc.emu_stop()
    cpu.hook_add(UC_HOOK_CODE,code);cpu.emu_start(0x081ED159,0,count=100)
    assert seen[-1]==0x0810BE30 and 0x081B5238 in seen


def test_private_native_addpc_strb_commit_seals_actual_packet_and_pending13_without_input(f):
    old=deepcopy((f.program,f.analog,f.stops,f.starts));cpu=native_stop(f);state=f.owner.snapshot()
    assert state['recorded_native_stop_requests']==1 and state['issued_notifications']==0
    assert state['completed_native_tick_events']==0 and not state['native_state2_observed']
    assert state['request']['frame_sp']==0x27FEC and state['request']['cycle_serial']==13
    assert state[context.FIELD]['local_parameter_hex']=='010006000001'
    assert state[context.FIELD]['register_queue_before_hex']==f.read(0x45B7C,40).hex()
    assert f.owner._register_queue_before[0:8]==bytes.fromhex('1800000017000000')
    assert f.owner._am_before[:16]==bytes.fromhex('12000000000000001a0000001a000000')
    assert (f.program,f.analog,f.stops,f.starts)==old
    f.owner.validate_state()
    assert bytes(cpu.mem_read(0x12748,2))==b'\x03\x01'


def test_actual_prior_tone_epoch_is_complete_without_a_fabricated_analog_shutdown(actual):
    row=actual.audio_runtime_epochs.active
    assert row.serial==12 and row.shutdown._low2_done is False and row.tone._reply is not None
    before=deepcopy((row.stop.snapshot(),row.off.snapshot(),row.shutdown.snapshot(),row.program.snapshot(),row.tone.snapshot()))
    assert context.ready_for_followup(row,validate=True)is True
    assert (row.stop.snapshot(),row.off.snapshot(),row.shutdown.snapshot(),row.program.snapshot(),row.tone.snapshot())==before


def test_ready_query_uses_only_owned_records_and_does_not_build_public_snapshots(actual,monkeypatch):
    row=actual.audio_runtime_epochs.active
    with monkeypatch.context()as patch:
        for name in('stop','off','shutdown','program','tone'):
            patch.setattr(getattr(row,name),'snapshot',lambda:pytest.fail('cheap readiness built a public snapshot'))
        assert context.ready_for_followup(row)is True


@pytest.mark.parametrize('kind',['packet-source','packet-dest','packet-msg','local-length','src-id','frame','code',
    'player','playing-source','am','flags','queue','word-mask','analog-record','old-budget','old-reply',
    'program-seal','program-complete','control'])
def test_synthetic_changed_native_producer_cannot_create_stop_request_or_input(f,kind):
    f.regs[15]=STOP_PC
    if kind=='packet-source':f.low[0x28078]=0
    elif kind=='packet-dest':f.low[0x28079]=0
    elif kind=='packet-msg':f.low[0x2807C]^=1
    elif kind=='local-length':f.low[0x109EE]=4
    elif kind=='src-id':f.low[0x109F0]=1
    elif kind=='frame':f.low[0x27FEC+0x64]^=1
    elif kind=='code':f.image=f.image[:0x10BE30]+bytes([f.image[0x10BE30]^1])+f.image[0x10BE31:]
    elif kind=='player':f.low[0x12748]=2
    elif kind=='playing-source':f.low[0x1C9EC]^=1
    elif kind=='am':f.low[0x45BAC]=0x10
    elif kind=='flags':f.low[0x45B77]=1
    elif kind=='queue':f.low[0x45B7C]=23
    elif kind=='word-mask':f.analog['partial_control_word']['known_mask']=0xFFFF
    elif kind=='analog-record':f.analog['captured_voice_dac_route_request']['proof']['tone_request_sha256']='0'*64
    elif kind=='old-budget':f.stops[0]['issued_notifications']=6
    elif kind=='old-reply':f.starts[-1]['issued_start_replies']=0
    elif kind=='program-seal':f.program['captured_native_request'][context.KEY]['completed_off_sha256']='0'*64
    elif kind=='program-complete':f.program['completed']=False
    else:f.owner._word=lambda address:(1,1)
    try:accepted=f.owner.observe_native_instruction(STOP_PC)
    except Trap:pass
    else:assert accepted is False
    assert f.owner._pre is None and f.owner._request is None and f.owner._event==0


@pytest.mark.parametrize('kind',['missing','frame','queue','packet','lineage','request'])
def test_synthetic_retained_receipt_cannot_be_dropped_or_rebased(f,kind):
    native_stop(f)
    if kind=='missing':f.owner._pre.pop(context.FIELD)
    elif kind=='request':f.owner._request['native_call_stop_sha256']='0'*64
    else:
        row=f.owner._pre[context.FIELD]
        if kind=='frame':row['native_frame_hex']='00'*0x90
        elif kind=='queue':row['register_queue_before_hex']='00'*40
        elif kind=='packet':row['local_parameter_hex']='010006000000'
        else:row['previous_start_request_sha256']='0'*64
    with pytest.raises(Trap):f.owner.validate_state()


def test_retained_receipt_validation_does_not_reread_freed_packet_or_med_frame(f):
    native_stop(f);before=deepcopy(f.owner.snapshot())
    f.owner._read=lambda *args:pytest.fail('retained stop receipt reread expired ordinary bytes')
    f.owner.validate_state();assert f.owner.snapshot()==before


def test_synthetic_later_analog_metadata_does_not_rebase_the_retained_original13_source(f):
    native_stop(f);before=deepcopy(f.owner.snapshot())
    f.analog.update(authored_configuration_word=0,diagnostic_extension={'future':True},
        partial_control_word=dict(representative=0,known_mask=0x1F,unknown_mask=0xFFE0))
    f.owner._read=lambda *args:pytest.fail('historical validation reread a freed MED packet')
    f.owner.validate_state();assert f.owner.snapshot()==before


@pytest.mark.parametrize('kind',['off','off-request','off-source','analog-shutdown','reply','native2','program'])
def test_synthetic_previous_epoch_cannot_claim_readiness_without_its_own_completion(actual,monkeypatch,kind):
    row=actual.audio_runtime_epochs.active
    if kind=='off':monkeypatch.setattr(row.off,'_completed',False)
    elif kind=='off-request':monkeypatch.setattr(row.off,'_request_hash','0'*64)
    elif kind=='off-source':
        request=deepcopy(row.program._request);request[context.KEY]['completed_off_sha256']='0'*64
        # Keep the explicitly same source pointer contents in both owning records.
        idle=deepcopy(row.tone._idle);idle[context.KEY]=deepcopy(request[context.KEY])
        monkeypatch.setattr(row.program,'_request',request);monkeypatch.setattr(row.tone,'_idle',idle)
    elif kind=='analog-shutdown':monkeypatch.setattr(row.shutdown,'_low2_done',True)
    elif kind=='reply':monkeypatch.setattr(row.tone,'_reply',None)
    elif kind=='native2':monkeypatch.setattr(row.stop,'_native_state2',False)
    else:monkeypatch.setattr(row.program,'_phase','fir')
    with pytest.raises(Trap):context.ready_for_followup(row,validate=True)
