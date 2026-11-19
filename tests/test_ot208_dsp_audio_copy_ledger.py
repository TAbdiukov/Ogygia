"""Fresh accepted MCU stores append; no prior coefficient receipt is reused."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from phoneemu.errors import Trap
from ot208 import dsp_audio_copy_ledger as ledger
from ot208 import dsp_audio_profile_copy as profile
from ot208 import dsp_runtime_audio_copy as audio
from tests.test_ot208_dsp_runtime_audio_copy import fixture, build_fixture
from tests.test_ot208_dsp_audio_profile_copy import retained, SP
from tests.test_ot208_dsp_audio_speaker_profile_copy import speaker, finish as first_finish


def test_wired_speaker_copy_and_iir_request_follow_the_original_native_frame(tmp_path):
    from unicorn import UC_HOOK_CODE
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state, save_state
    from tests.ot208_state_comparison import compare

    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_WIRED_SPEAKER_COPY_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked firmware and genuine wired speaker coefficient archive required')
    run = Path(directory)
    seed = run / 'pre-profile2.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == 'd27c39fb9dbb9c62ed6ed30f1cb898733b8fd22a65b5f37c19569b027c6b7c83'
    selected = OT208Profile(**json.loads((run / 'diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, selected), seed)
    copy = machine.board.dsp_runtime_audio_copy
    first = deepcopy(copy.retained_profile_snapshot())
    assert machine.cpu.reg(15) == 0x081854FC and copy._profile_copies is None

    def boundary(cpu, address, width, data):
        if machine.pending is None:
            machine.pending = ('stop', 'wired_iir_echo_closed')
            cpu.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, boundary, begin=0x08185532, end=0x08185532)
    try:
        assert machine.run(1, quantum=2000) == 'wired_iir_echo_closed'
    finally:
        machine.uc.hook_del(hook)

    new = copy.snapshot()['current_profile_copy']
    assert new['native_selection'] == 2 and new['writes'] == 90
    assert new['sources'] == list(profile._sources(2))
    assert copy.retained_profile_snapshot() == first
    iir, = machine.opaque_afe_vlb_set._profile_sets
    assert iir['step'] is None and iir['board_store'] and iir['global_store']
    assert iir['copy_receipt_sha256'] == new['receipt_sha256']
    assert machine.board.afe.snapshot()['iir_request']['known_mask'] == 0xFFF7
    assert machine.diagnostic_memory_read(0x9807A, 2) == b'\x02\x01'
    path = tmp_path / 'wired-post-coefficients.ppst'
    save_state(machine, path)
    assert compare(machine, load_state(OT208Machine(firmware, selected), path))['equal']


def test_wired_cancel_restores_profile_and_home_after_speakerphone():
    from ot208.machine import OT208Machine
    from ot208.profile import OT208Profile
    from phoneemu.savestates import load_state

    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_WIRED_SPEAKER_CANCEL_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked firmware and genuine wired cancellation archive required')
    run = Path(directory)
    seed = run / 'native-cancel.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '97e122670283b9e52f23a3417cd97ebf662b7ef30eb737484c7f3744d1f16e5d'
    selected = OT208Profile(**json.loads((run / 'diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, selected), seed)
    read = machine.diagnostic_memory_read
    assert read(0x9807A, 2) == b'\x02\x01'
    for _ in range(4200):
        if machine.display.frame_count >= 51 and read(0x712C6, 4) == bytes.fromhex('e536e536'):
            break
        assert machine.run(1, quantum=6000) == 'budget_exhausted'
    else:
        pytest.fail('wired Home did not render after native cancellation')

    assert sha256(machine.display.last_frame.raw).hexdigest() == '68e4367c78d4919b2f142f32391de543c7e1a123bfeffc2fe750cac30008daf0'
    assert read(0x9807A, 2) == b'\x01\x01' and read(0x96012, 1) == b'\0'
    assert read(0x42E38, 2) == b'\x0E\x0E' and not machine.keypad.pressed
    receipts = ledger.snapshots(machine.board.dsp_runtime_audio_copy)
    assert [(item['native_selection'], item['writes']) for item in receipts] == [(2, 90), (1, 90)]
    assert [item['copy_receipt_sha256'] for item in machine.opaque_afe_vlb_set._profile_sets] == [
        item['receipt_sha256'] for item in receipts]


def configure(f):
    speaker(f);first_finish(f)
    struct.pack_into('<3I',f['low'],SP,0,0,0)
    f['later_values']=[tuple(0x1800+stage*0x100+13*n for n in range(45))for stage in range(2)]
    for source,values in zip(audio.SOURCES,f['later_values']):struct.pack_into('<45H',f['low'],source,*values)
    return f


@pytest.fixture
def ready(fixture):
    return configure(fixture)


def store(f,stage=0,index=0,**changes):
    args=profile._row(stage,index,f['later_values'][stage][index],SP,0)
    args.pop('stage');args.pop('index');args.update(changes)
    return f['model'].write_override(**args)


def finish(f):
    for stage in range(2):
        for index in range(45):assert store(f,stage,index)


def test_new_profile0_owns_fresh_sources_and_current_map_without_touching_prior_pairs(ready):
    f=ready;m=f['model'];bootstrap=retained(f);first=deepcopy(m._profile_copy)
    initial=dict(m.registers);view=m.snapshot();assert m._profile_copies is None
    assert store(f)
    row=m._profile_copies[0]
    assert row['ordinal']==3 and row['predecessor_sha256']==ledger.receipt_sha256(first)
    assert row['initial_registers']==initial and row['source_addresses']==audio.SOURCES
    assert row['sources']!=m._sources and row['frame'][:12]==bytes(12)
    assert m.authored_word(audio.DESTINATIONS[0])==f['later_values'][0][0]
    assert m.authored_word(audio.DESTINATIONS[0]+2)==initial[audio.DESTINATIONS[0]+2]
    m.validate_profile_copy()
    for n in range(1,45):store(f,0,n)
    for n in range(45):store(f,1,n)
    m.validate_profile_copy()
    assert retained(f)==bootstrap and m._profile_copy==first
    assert m.retained_profile_snapshot()==view
    public=m.snapshot()
    assert public['profile_copy']==view['profile_copy'] and public['current_total_writes']==270
    assert public['current_profile_copy']['native_selection']==0
    assert public['subsequent_profile_copies'][0]['writes']==90
    assert m.total_writes==90 and m.completed_copies==1
    with pytest.raises(Trap,match='read outputs are UNKNOWN'):m.read_override(audio.DESTINATIONS[0],2)


def test_each_fresh_first_store_after_prior90_appends_instead_of_replacing(ready):
    f=ready;m=f['model'];finish(f);records=m._profile_copies;previous=records[0]
    sealed=deepcopy(previous);oldmap=dict(m.registers)
    f['later_values'][0]=tuple(v+1 for v in f['later_values'][0])
    struct.pack_into('<45H',f['low'],audio.SOURCES[0],*f['later_values'][0])
    assert store(f)
    assert m._profile_copies is records and records[0] is previous and previous==sealed
    assert records[1]['ordinal']==4 and records[1]['initial_registers']==oldmap
    assert records[1]['predecessor_sha256']==ledger.receipt_sha256(sealed)
    m.validate_profile_copy()
    for n in range(1,45):store(f,0,n)
    for n in range(45):store(f,1,n)
    m.validate_profile_copy();assert m.snapshot()['current_total_writes']==360


@pytest.mark.parametrize('bad',['width','pc','sp','value','source0','source1','order','caller',
    'selection1','selection2','mixed','task','code','source-data','bridge'])
def test_new_request_admission_is_atomic_for_changed_live_source(ready,bad):
    f=ready;m=f['model'];changes={}
    if bad=='width':changes['width']=4
    elif bad=='pc':changes['pc']=audio.STORE_PCS[0]+2
    elif bad=='sp':changes['sp']=SP+1
    elif bad=='value':changes['value']=0xFFFF
    elif bad=='source0':changes['r0']=profile.PROFILE_SOURCES[0]+2
    elif bad=='source1':changes['r1']=profile.PROFILE_SOURCES[1]
    elif bad=='order':changes['r2']=1
    elif bad=='caller':f['low'][SP+0x4C]^=1
    elif bad.startswith('selection'):struct.pack_into('<3I',f['low'],SP,*([int(bad[-1])]*3))
    elif bad=='mixed':struct.pack_into('<I',f['low'],SP+4,1)
    elif bad=='task':f['low'][f['tcb']+0xC]^=1
    elif bad=='code':f['image'][profile.PROFILE_WINDOWS[-1][0]-0x08000000]^=1
    elif bad=='source-data':f['low'][audio.SOURCES[0]]^=1
    else:f['bridge']['total_writes']=299
    before=retained(f),deepcopy(m._profile_copy),dict(m.registers)
    with pytest.raises(Trap):store(f,**changes)
    assert m._profile_copies is None and (retained(f),m._profile_copy,m.registers)==before


def test_duplicate_store_and_interleaved_request_cannot_create_credit(ready):
    f=ready;m=f['model'];assert store(f);before=deepcopy(m._profile_copies),dict(m.registers)
    with pytest.raises(Trap):store(f)
    assert (m._profile_copies,m.registers)==before
    with pytest.raises(Trap):store(f,1,0)
    assert (m._profile_copies,m.registers)==before


@pytest.mark.parametrize('bad',['empty','ordinal','bool-ordinal','predecessor','initial-map','source-address',
    'sources','frame','task','code','bridge','row','bool-row','truncated','missing-first','missing-ledger','stale-map','extra'])
def test_retained_chain_is_closed_and_cannot_lose_or_relabel_previous_output(ready,bad):
    f=ready;m=f['model'];finish(f);r=m._profile_copies[0]
    if bad=='empty':m._profile_copies=[]
    elif bad=='ordinal':r['ordinal']=4
    elif bad=='bool-ordinal':r['ordinal']=True
    elif bad=='predecessor':r['predecessor_sha256']='0'*64
    elif bad=='initial-map':r['initial_registers'][audio.DESTINATIONS[0]]=0
    elif bad=='source-address':r['source_addresses']=profile.PROFILE_SOURCES
    elif bad=='sources':r['sources']=(bytes(90),r['sources'][1])
    elif bad=='frame':r['frame']=bytes(0x50)
    elif bad=='task':r['native_task']['entry']=0
    elif bad=='code':r['native_code_sha256'][0]='0'*64
    elif bad=='bridge':r['bridge_proof']['runtime12_writes']=0
    elif bad=='row':r['stores'][0]['r0']+=2
    elif bad=='bool-row':r['stores'][0]['index']=False
    elif bad=='truncated':r['stores'].pop()
    elif bad=='missing-first':m._profile_copy=None
    elif bad=='missing-ledger':m._profile_copies=None
    elif bad=='stale-map':m.registers=dict(r['initial_registers'])
    else:r['unknown_DSP_result']=1
    with pytest.raises(ValueError):m.validate_profile_copy()


def test_historical_view_and_public_ledger_are_detached_after_native_stack_reuse(ready):
    f=ready;m=f['model'];finish(f);before=m.snapshot();historical=m.retained_profile_snapshot()
    m._read=lambda a,n:bytes(n);m.validate_profile_copy()
    view=m.snapshot();view['current_profile_copy']['accepted_stores'].clear()
    view['subsequent_profile_copies'][0]['accepted_stores'][0]['value']=0
    view['profile_copy']['accepted_stores'].clear()
    assert m.snapshot()==before and m.retained_profile_snapshot()==historical


def test_chain_requires_completed_predecessor_before_another_record(ready):
    f=ready;m=f['model'];assert store(f)
    second=deepcopy(m._profile_copies[0]);second['ordinal']=4
    second['predecessor_sha256']=ledger.receipt_sha256(m._profile_copies[0])
    m._profile_copies.append(second)
    with pytest.raises(ValueError):m.validate_profile_copy()


def test_original_native_profile0_loop_keeps_bootstrap_and_profile2_receipts():
    from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_MEM_WRITE,UC_HOOK_MEM_READ
    import unicorn.arm_const as arm
    from ot208.variant import load_unlocked
    path=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:pytest.skip('external unlocked image required for original profile0 helper')
    image=load_unlocked(path)[0].data;f=configure(build_fixture(image));m=f['model']
    old=retained(f),deepcopy(m._profile_copy)
    cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    for base,size in ((0,0x100000),(0x08000000,0x400000),(0x58000000,0x1000),(0x68107000,0x1000)):cpu.mem_map(base,size)
    cpu.mem_write(0,bytes(f['low']));cpu.mem_write(0x08000000,image)
    for name,value in dict(R0=audio.SOURCES[0],R1=audio.SOURCES[1],R4=0,R5=0,R6=0,R7=0x8330,SP=SP+16,LR=0x0819CD1F).items():cpu.reg_write(getattr(arm,'UC_ARM_REG_'+name),value)
    m._read=lambda a,n:f['tcb'].to_bytes(4,'little')if(a,n)==(0x40006594,4)else bytes(cpu.mem_read(a,n))
    reads=[];writes=[]
    def output(u,kind,address,width,value,user):
        writes.append((address,width,value))
        if audio.DSPRuntimeAudioCopy._stage(address)is not None:
            assert m.write_override(address,width,value,pc=u.reg_read(arm.UC_ARM_REG_PC),sp=u.reg_read(arm.UC_ARM_REG_SP),
                **{f'r{n}':u.reg_read(getattr(arm,f'UC_ARM_REG_R{n}'))for n in range(4)})
    cpu.hook_add(UC_HOOK_MEM_WRITE,output)
    cpu.hook_add(UC_HOOK_MEM_READ,lambda u,k,a,w,v,d:reads.append((a,w)),begin=0x68107000,end=0x68107FFF)
    cpu.emu_start(0x081854DC|1,0x0818551C,count=1000)
    assert getattr(cpu,'_hook_exception',None)is None and cpu.reg_read(arm.UC_ARM_REG_PC)==0x0818551C
    assert not reads and len(m._profile_copies[0]['stores'])==90 and (retained(f),m._profile_copy)==old
    assert [(a,w,v)for a,w,v in writes if a in(0x58000220,0x58000224)]==[(0x58000220,2,45),(0x58000224,2,45)]
    m.validate_profile_copy()
