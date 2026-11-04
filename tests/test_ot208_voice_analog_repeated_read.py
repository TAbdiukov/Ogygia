"""Private CPU proof from the actual second read; no new input acceptance."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_voice_analog_nonzero_read import OpaqueVoiceAnalogNonzeroRead, ADDRESS, READ_PC, FRAME_SP, PATH
from phoneemu.errors import Trap
from phoneemu.savestates import load_state

REGS = tuple(getattr(arm, 'UC_ARM_REG_R'+str(n)) for n in range(13)) + (arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
HOST = {'_image','_read','_regs','_source','_word','_clock'}


@pytest.fixture(scope='module')
def actual():
    firmware, run = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_VOICE_ANALOG_REPEAT_RUN')
    if not firmware or not run:
        pytest.skip('external firmware and genuine second native13 pre-read archive required')
    run = Path(run); seed = run/'pre-second-native13-read.ppst'
    assert sha256(seed.read_bytes()).hexdigest() == '23e737b85237a3625273ea1a46d151024696044c87b21c6bef62f5074c0ec271'
    proof = json.loads((run/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == [] and proof['new_contacts'] is False
    profile = OT208Profile(**json.loads((run/'pre-second-native13-read-diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, profile), seed)
    machine.opaque_voice_analog_nonzero_read.validate_state()  # Original V58 first-only record.
    return machine


@pytest.fixture(scope='module')
def actual_third():
    firmware, run = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_VOICE_ANALOG_THIRD_RUN')
    if not firmware or not run:
        pytest.skip('external firmware and genuine third native13 pre-read archive required')
    run=Path(run);seed=run/'pre-third-native13-read.ppst'
    assert sha256(seed.read_bytes()).hexdigest()=='91060ae7f8740e8d9a65a2df7c6537b4e63f4ac0ac57ed450264f0dc8e9fbe4b'
    proof=json.loads((run/'proof.json').read_text());assert proof['error'] is None and proof['source_changes']==[]
    profile=OT208Profile(**json.loads((run/'pre-third-native13-read-diagnostic.json').read_text())['settings'])
    return load_state(OT208Machine(firmware,profile),seed)


@pytest.fixture
def f(actual):
    return fixture_for(actual)


def fixture_for(actual):
    return SimpleNamespace(image=actual.firmware.data, low=bytearray(actual.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(actual.diagnostic_memory_read(0x40000000,0xA000)), regs=[actual.cpu.reg(n) for n in range(16)],
        flags=actual.cpu.cpsr, tick=actual.device_clock()+1, word=(0x13,0x1F),
        source=deepcopy(actual.voice_analog_nonzero_source_snapshot()),
        state={k:deepcopy(v) for k,v in vars(actual.opaque_voice_analog_nonzero_read).items() if k not in HOST})


def fields(owner):
    return deepcopy((owner._entry,owner._frame,owner._parents,owner._last_pc,
        {k:v for k,v in owner._receipt.items() if k!='repeated_reads'}))


def execute(f, *, previous=None, finish=True):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
    for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
    owner=OpaqueVoiceAnalogNonzeroRead(f.image,memory_read=cpu.mem_read,registers=lambda n:cpu.reg_read(REGS[n]),
        source_snapshot=lambda:deepcopy(f.source),authored_word=lambda:f.word,device_clock=lambda:f.tick,enabled=True)
    state=f.state if previous is None else {k:v for k,v in vars(previous).items() if k not in HOST}
    for key,value in state.items():setattr(owner,key,deepcopy(value))
    initial=fields(owner);old_reads=deepcopy(owner._receipt.get('repeated_reads'))
    writes=[];reads=[]
    def read(uc,kind,address,width,value,user):
        assert owner.read_override(address,width,pc=uc.reg_read(REGS[15]),sp=uc.reg_read(REGS[13]),r2=uc.reg_read(REGS[2]))==0x13
        assert owner.sequence_pending and type(owner._step) is dict and owner._completed is True
        assert fields(owner)==initial and owner._receipt.get('repeated_reads')==old_reads
        with pytest.raises(ValueError):owner.validate_state()
        uc.mem_write(address,b'\x13\0')
    def code(uc,pc,width,user):
        if owner.sequence_pending:
            owner.observe_instruction(pc,r0=uc.reg_read(REGS[0]),r1=uc.reg_read(REGS[1]),r2=uc.reg_read(REGS[2]),
                cpsr=uc.reg_read(arm.UC_ARM_REG_CPSR),sp=uc.reg_read(REGS[13]))
        if pc==PATH[-1]:uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ,read,begin=ADDRESS,end=ADDRESS+1)
    cpu.hook_add(UC_HOOK_MEM_READ,lambda uc,k,a,w,v,u:reads.append((a,w)))
    cpu.hook_add(UC_HOOK_MEM_WRITE,lambda uc,k,a,w,v,u:writes.append((a,w,v)))
    cpu.hook_add(UC_HOOK_CODE,code);cpu.emu_start(READ_PC|1,0,count=20 if finish else 1)
    assert not writes and fields(owner)==initial
    assert cpu.mem_read(0,len(f.low))==f.low and cpu.mem_read(0x40000000,len(f.sram))==f.sram
    f.private_reads=reads
    return owner,cpu


def test_actual_second_context_converges_and_retains_every_first_read_field(f):
    owner,cpu=execute(f)
    assert not owner.sequence_pending and owner._completed is True
    row=owner._receipt['repeated_reads'][0]
    assert row['register_queue'][:2]==[25,25] and row['entry_registers'][2:4]==[0,FRAME_SP]
    assert row['frame_hex']==owner._frame.hex() and row['completed'] is True
    assert cpu.reg_read(REGS[1])==2 and cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
    owner.validate_state()


def test_actual_third_skips_scratch_and_loads_only_the_retained_saved_words(actual_third):
    f=fixture_for(actual_third);owner,cpu=execute(f)
    assert f.sram[0x5C24:0x5C2C].hex()=='e4b50b0075350040'
    assert set(f.private_reads)=={(ADDRESS,2),(FRAME_SP+0x18,4),(FRAME_SP+0x1C,4),
        (FRAME_SP+0x20,4),(FRAME_SP+0x24,4),(0x45BAC,2)}
    assert len(owner._receipt['repeated_reads'])==2
    assert owner._receipt['repeated_reads'][-1]['frame_hex']==f.sram[0x5C14:0x5C5C].hex()
    assert cpu.reg_read(REGS[1])==2 and cpu.reg_read(arm.UC_ARM_REG_CPSR)==0x20000033
    owner.validate_state()


@pytest.mark.parametrize('offset',[0x10,0x14])
def test_synthetic_skipped_scratch_changes_converge_without_altering_the_first_frame(f,offset):
    f.sram[0x5C14+offset:0x5C18+offset]=(0xDEADBEEF).to_bytes(4,'little')
    owner,_=execute(f)
    assert owner._receipt['repeated_reads'][-1]['frame_hex']!=owner._frame.hex()
    owner.validate_state()


@pytest.mark.parametrize('offset',[0x18,0x1C,0x20,0x24,0x44])
def test_synthetic_used_saved_word_or_return_change_still_rejects(f,offset):
    f.sram[0x5C14+offset]^=1
    with pytest.raises(Trap):execute(f)


def test_all2048_upper_patterns_preserve_the_actual_second_known_registers(f):
    cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
    for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image),(0x80500000,bytes(0x1000))):
        cpu.mem_map(base,len(data));cpu.mem_write(base,bytes(data))
    final=None;writes=[]
    cpu.hook_add(UC_HOOK_MEM_WRITE,lambda uc,k,a,w,v,u:writes.append((a,w,v)))
    for upper in range(2048):
        word=0x13|(upper<<5);cpu.mem_write(ADDRESS,word.to_bytes(2,'little'))
        cpu.reg_write(arm.UC_ARM_REG_CPSR,f.flags)
        for reg,value in zip(REGS,f.regs):cpu.reg_write(reg,value)
        cpu.emu_start(READ_PC|1,PATH[-1],count=20)
        result=tuple(cpu.reg_read(reg) for reg in REGS),cpu.reg_read(arm.UC_ARM_REG_CPSR)
        if final is None:final=result
        assert result==final and cpu.mem_read(ADDRESS,2)==word.to_bytes(2,'little')
    assert not writes and final[0][1]==2 and final[1]==0x20000033


def test_synthetic_further_read_appends_without_fixed_nth_token_or_aliasing(f):
    first,_=execute(f);original=deepcopy(first._receipt['repeated_reads'][0]);f.tick+=20
    second,_=execute(f,previous=first)
    assert first._receipt['repeated_reads']==[original]
    assert second._receipt['repeated_reads'][0]==original and len(second._receipt['repeated_reads'])==2
    assert second._receipt['repeated_reads'][0] is not second._receipt['repeated_reads'][1]
    second.validate_state()


def test_pending_repeat_does_not_publish_a_receipt_and_rejects_writes(f):
    owner,_=execute(f,finish=False)
    assert 'repeated_reads' not in owner._receipt and owner._completed is True and owner.sequence_pending
    with pytest.raises(ValueError):owner.validate_state()
    with pytest.raises(Trap):owner.observe_guest_write(0x1000,4,0,pc=READ_PC+2)
    with pytest.raises(Trap):owner.write_override(0x80400024,2,0x93C,pc=READ_PC+2)


@pytest.mark.parametrize('kind',['future-slot','cursor','consumed','port','value','AM','frame','flags','source','word'])
def test_synthetic_changed_repeat_context_does_not_issue_or_change_first_history(f,kind):
    if kind=='future-slot':f.low[0x45B7C+4*5:0x45B7C+4*6]=(0x13).to_bytes(4,'little')
    elif kind=='cursor':f.low[0x45B7C:0x45B80]=(23).to_bytes(4,'little');f.low[0x45B80:0x45B84]=(23).to_bytes(4,'little')
    elif kind=='consumed':f.low[0x45B80:0x45B84]=(24).to_bytes(4,'little')
    elif kind=='port':f.low[0x45B84]^=4
    elif kind=='value':f.low[0x45B88]=0
    elif kind=='AM':f.low[0x45BAC]=0
    elif kind=='frame':f.sram[0x5C58]^=2
    elif kind=='flags':f.low[0x45B78]=0
    elif kind=='source':f.source['off']['stop_request_sha256']='0'*64
    else:f.word=(0x10,0x1F)
    if kind=='word':
        owner=OpaqueVoiceAnalogNonzeroRead(f.image,memory_read=lambda *a:pytest.fail('delegation read RAM'),
            registers=lambda *a:pytest.fail('delegation read regs'),source_snapshot=lambda:pytest.fail('delegation read source'),
            authored_word=lambda:f.word,device_clock=lambda:f.tick,enabled=True)
        for key,value in f.state.items():setattr(owner,key,deepcopy(value))
        assert owner.read_override(ADDRESS,2,pc=READ_PC,sp=FRAME_SP,r2=0) is None
    else:
        with pytest.raises((Trap,ValueError)):execute(f)


@pytest.mark.parametrize('kind',['empty','partial','entry','frame','source','future-slot','clock','order','cpsr','completed','lastpc'])
def test_synthetic_retained_repeat_corruption_rejects(f,kind):
    owner,_=execute(f);row=owner._receipt['repeated_reads'][0]
    if kind=='empty':owner._receipt['repeated_reads']=[]
    elif kind=='partial':row.pop('entry_registers')
    elif kind=='entry':row['entry_registers'][0]=0
    elif kind=='frame':row['frame_hex']='00'*0x48
    elif kind=='source':row['source_history_sha256']=True
    elif kind=='future-slot':row['register_queue'][5]=0x13
    elif kind=='clock':row['device_tick']=f.tick+1
    elif kind=='order':row['device_tick']=owner._receipt['device_tick']
    elif kind=='cpsr':row['entry_cpsr']=True
    elif kind=='completed':row['completed']=1
    else:row['last_pc']-=2
    with pytest.raises(ValueError):owner.validate_state()


def test_exact_ring_final_state_is_bounded_and_rejects_premature_slots():
    baseline=[24,23,ADDRESS,0,ADDRESS,255,ADDRESS,0x13,ADDRESS,0x13]
    valid=[25,25,ADDRESS,0x13,ADDRESS,255,ADDRESS,0x13,ADDRESS,0x13]
    assert OpaqueVoiceAnalogNonzeroRead._observed_queue(valid,baseline)
    premature=valid.copy();premature[5]=0x13
    assert not OpaqueVoiceAnalogNonzeroRead._observed_queue(premature,baseline)
    full=[0xFFFFFFFF,0xFFFFFFFF,*([ADDRESS,0x13]*4)]
    assert OpaqueVoiceAnalogNonzeroRead._observed_queue(full,baseline)


def test_closed_repeats_allow_later_authority_metadata_without_expired_frame_reads(f):
    owner,_=execute(f);before=deepcopy(owner.snapshot())
    f.source['analog'].update(authored_configuration_word=0x10,diagnostic_extension={'later':True},
        partial_control_word=dict(representative=0x10,known_mask=0x1F,unknown_mask=0xFFE0))
    f.word=(0x10,0x1F);owner._read=lambda *a:pytest.fail('closed read inspected expired frame')
    owner.validate_state();assert owner.snapshot()==before
