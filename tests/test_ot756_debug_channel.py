"""Controlled original CP14 initializer, not native startup or debugger hardware.

Declared task/outer callers and dormant configuration lookup records are
synthetic prerequisites. FC9448, its original lookup/semaphore helpers, the
native CP14 status reads, four Thumb calls and ARM BXLRs remain original.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756 import debug_channel as debug
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_clock import seed, arm, PERIOD
from test_ot756_task_header_fields import progress
from test_ot756_flash_execute import until


S, STACK, SIZE, ENTRY, TCB = 0x03152430, 0x03150D38, 0x1770, 0x03CE1347, 0x227C
CALLS=((0x03FC94C0,0x4D),(0x03FC94EC,0x41),(0x03FC94FA,0x59),(0x03FC9508,0x4F))


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return result


def protected(m):
    return (architecture(m), m.read(STACK,SIZE), m.read(0x5640,0x24),
            deepcopy(m.board.interrupts.snapshot()), m.board.timers.elapsed_ticks,
            m.board.timers.epochs, deepcopy(m.pending), m.device_transaction)


def initializer(m):
    seed(m); arm(m); progress(m,408*PERIOD); m.board.interrupts.mask |= 2
    m.w32(0x2D30,TCB); m.w32(TCB+0x18,STACK); m.w32(TCB+0x1C,SIZE)
    m.write(STACK,b'\xA5'*SIZE); m.w32(STACK,ENTRY)
    for offset,value in ((0x1C,0x03CE1243),(0x34,0x03CE12A9),
                         (0x54,0x03CE13FF),(0x6C,0x03B80EF3)):
        m.w32(S+offset,value)
    # The original u16 lookup always initializes its output and consults
    # these native active bytes. Dormant records leave its result zero.
    assert m.u32(0x03B848B4)==0x03149CE8
    m.write(0x03149CE8,bytes(150*0x14))
    m.write(0x5640,b'\xA5'*0x24)
    for register,value in ((4,0x3005390),(5,0xDEADBEEF),(6,0xA5A5A5A5),
            (7,0x5A5A5A5A),(10,STACK),(13,S+0x10),(14,0x03FC9603)):
        m.cpu.set_reg(register,value)
    m.cpu.branch(0x03FC9449); m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return m


def pre_mcr(m,call=0x03FC94C0):
    until(m,call,quantum=1000)
    assert m.run(1,quantum=1)=='budget_exhausted'  # Original Thumb BL.
    assert m.cpu.reg(15)==0x03FC9678 and m.cpu.cpsr&0x3F==0x33
    assert m.run(1,quantum=1)=='budget_exhausted'  # Original BXPC.
    assert m.cpu.reg(15)==debug.SITE and m.cpu.cpsr&0x3F==0x13 and m.pending is None
    return m


def applied(m):
    before=architecture(m)
    assert m.run(1,quantum=1)=='budget_exhausted'
    expected=deepcopy(before); expected['pc']=debug.SITE+4
    assert architecture(m)==expected
    assert m.pending is None


def test_original_initializer_four_words_native_status_polls_and_return(controlled_library):
    m=initializer(controlled_library)
    for call,word in CALLS:
        pre_mcr(m,call)
        assert m.cpu.reg(0)==word and m.cpu.reg(14)==call+5
        assert m.u32(S+0xC)==0x03FC9603
        assert m.read(0x5640,1)==b'\1' and m.u32(0x5660)==1
        applied(m)
    until(m,0x03FC9602,quantum=1000)
    assert m.cpu.reg(13)==S+0x10 and m.cpu.cpsr&0x3F==0x33
    assert m.read(0x5642,0x10)==bytes(0x10)  # Eight original lookup output stores.
    assert m.read(0x5640,1)==b'\1' and m.u32(0x5660)==1
    assert any(r['address']==0x03FC9688 and r['width']==4 and r['state']=='ARM'
               for r in m.recent_instructions)


@pytest.mark.parametrize('call,post',((0x03FC94C0,False),(0x03FC94C0,True),
                                    (0x03FC9508,False),(0x03FC9508,True)))
def test_actual_pre_post_mcr_archives_resume_returned_replacement(controlled_library,tmp_path,call,post):
    m=pre_mcr(initializer(controlled_library),call)
    if post:applied(m)
    old=m; before=protected(old)
    path=tmp_path/f'CONTROLLED-CP14-{call:x}-{post}.ppst'
    save_state(old,path); m=load_state(old,path)
    assert m is not old and protected(m)==before
    until(m,0x03FC9602,quantum=1000)
    assert m.cpu.reg(13)==S+0x10 and m.cpu.cpsr&0x3F==0x33
    assert m.read(0x5640,1)==b'\1' and m.u32(0x5660)==1
    assert protected(old)==before


@pytest.mark.parametrize('changed',('width','mode','opcode','lease','pending'))
def test_hardware_write_boundary_rejects_without_mutation(controlled_library,changed):
    m=pre_mcr(initializer(controlled_library));width=4
    if changed=='width':width=2
    elif changed=='mode':m.uc.reg_write(UC_ARM_REG_CPSR,m.cpu.cpsr|0x20)
    elif changed=='opcode':m.write(debug.SITE,b'\0'*4)
    elif changed=='lease':m.device_transaction=(m.board,0x06004008,0x0600400A)
    else:m.pending=('stop','UNRELATED_PENDING')
    before=protected(m)
    with pytest.raises(Trap):debug.prepare(m,debug.SITE,width)
    assert protected(m)==before


def test_hardware_write_does_not_consume_task_frames_or_channel_configuration(controlled_library,monkeypatch):
    m=pre_mcr(initializer(controlled_library))
    # These previously rejected task/profile/ancestry/configuration inputs are
    # deliberately irrelevant to the output hardware, after the native BL.
    m.w32(S+0x54,0x03CE13FD);m.w32(TCB+0x1C,SIZE+4)
    m.w32(0x2D30,0);m.cpu.set_reg(10,0xDEADBEEF)
    m.write(0x5640,bytes(0x24));m.board.interrupts.depth=3
    before=protected(m);read=m.read
    def code_only(address,count):
        assert 0x03800000<=address<address+count<=0x04000000
        return read(address,count)
    def no_data_word(address):raise AssertionError('DCC hardware must not read task/packet data')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',code_only);patch.setattr(m,'u32',no_data_word)
        debug.apply(m,debug.prepare(m,debug.SITE,4))
    expected=deepcopy(before[0]);expected['pc']=debug.SITE+4
    assert protected(m)==(expected,*before[1:])


@pytest.mark.parametrize('word',(0,0x80000000,0xFFFFFFFF))
def test_hardware_write_accepts_opaque_words_on_bounded_low_ram_stack(controlled_library,word):
    m=pre_mcr(initializer(controlled_library));m.cpu.set_reg(13,0x36BC8);m.cpu.set_reg(0,word)
    before=protected(m);stack=m.read(0x36BC8,4)
    debug.apply(m,debug.prepare(m,debug.SITE,4))
    expected=deepcopy(before[0]);expected['pc']=debug.SITE+4
    assert protected(m)==(expected,*before[1:]) and m.read(0x36BC8,4)==stack


@pytest.mark.parametrize('changed',('packet-type','live-register'))
def test_typed_application_revalidates_the_unchanged_cpu(controlled_library,changed):
    m=pre_mcr(initializer(controlled_library)); packet=debug.prepare(m,debug.SITE,4)
    if changed=='packet-type':packet['registers']=list(packet['registers'])
    else:m.cpu.set_reg(7,m.cpu.reg(7)^1)
    before=protected(m)
    with pytest.raises(Trap):debug.apply(m,packet)
    assert protected(m)==before


def test_unfinished_host_assist_is_not_a_resumable_archive(controlled_library,tmp_path):
    m=pre_mcr(initializer(controlled_library)); packet=debug.prepare(m,debug.SITE,4)
    m.pending=('debug_channel',packet); before=protected(m)
    path=tmp_path/'UNFINISHED-CP14.ppst'
    with pytest.raises(ValueError):save_state(m,path)
    assert not path.exists()
    with pytest.raises(ValueError):state_module.after_load(m)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('return','stack','caller-code'))
def test_mcr_does_not_consume_the_caller_return_stack_or_bl_bytes(controlled_library,changed):
    m=pre_mcr(initializer(controlled_library))
    if changed=='return':m.cpu.set_reg(14,0xDEADBEEF)
    elif changed=='stack':m.cpu.set_reg(13,0x06004003)
    else:m.write(0x03FC94C0,b'\0'*4)
    before=protected(m);debug.apply(m,debug.prepare(m,debug.SITE,4))
    expected=deepcopy(before[0]);expected['pc']=debug.SITE+4
    assert protected(m)==(expected,*before[1:])


@pytest.mark.parametrize('mode',sorted(debug.ARM_MODES))
def test_exact_opcode_in_mapped_ram_accepts_valid_arm_modes_without_stack_data(controlled_library,mode):
    m=controlled_library;pc=0x50020
    m.memory.write_code(pc,debug.WORD.to_bytes(4,'little'))
    m.cpu.branch(pc);m.uc.reg_write(UC_ARM_REG_CPSR,0xA0000000|mode)
    m.cpu.set_reg(13,3);m.cpu.set_reg(14,0xDEADBEEF);m.cpu.set_reg(0,0xFFFFFFFF)
    before=architecture(m),m.read(0x50000,0x100)
    assert debug.recognizes(m,pc,4)
    debug.apply(m,debug.prepare(m,pc,4))
    expected=deepcopy(before[0]);expected['pc']=pc+4
    assert (architecture(m),m.read(0x50000,0x100))==(expected,before[1])


def test_normal_run_recognizes_a_ram_mcr_then_executes_the_native_bx(controlled_library,monkeypatch):
    m=controlled_library;pc=0x50020;words=[]
    m.memory.write_code(pc,debug.WORD.to_bytes(4,'little')+bytes.fromhex('1eff2fe1'))
    m.memory.write_code(0x50040,bytes.fromhex('c046'))
    m.cpu.branch(pc);m.uc.reg_write(UC_ARM_REG_CPSR,0x60000013)
    m.cpu.set_reg(13,3);m.cpu.set_reg(14,0x50041);m.cpu.set_reg(0,0xFEDCBA98)
    def trace(category,event,**fields):
        if category=='debug_channel':words.append(fields['word'])
    with monkeypatch.context() as patch:
        patch.setattr(m,'trace',trace)
        assert m.run(1,quantum=1)=='budget_exhausted' and m.cpu.reg(15)==pc+4
        assert m.run(1,quantum=1)=='budget_exhausted' and m.cpu.reg(15)==0x50040
    assert m.cpu.cpsr==0x60000033 and words==[0xFEDCBA98]


@pytest.mark.parametrize('changed',('other-cp14','non-executable','unaligned','unmapped','thumb','width'))
def test_recognition_never_claims_unknown_or_non_executable_instructions(controlled_library,changed):
    from dataclasses import replace
    m=controlled_library;pc=0x50020;width=4
    m.memory.write_code(pc,debug.WORD.to_bytes(4,'little'))
    m.cpu.branch(pc);m.uc.reg_write(UC_ARM_REG_CPSR,0x13)
    if changed=='other-cp14':m.write(pc,(debug.WORD^1).to_bytes(4,'little'))
    elif changed=='non-executable':
        m.memory.descriptors=[replace(r,permissions='rw') if r.base<=pc<r.base+r.size else r
                              for r in m.memory.descriptors]
    elif changed=='unaligned':pc+=2;m.cpu.set_reg(15,pc)
    elif changed=='unmapped':pc=0x06000000;m.cpu.set_reg(15,pc)
    elif changed=='thumb':m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    else:width=2
    before=architecture(m),m.read(0x50000,0x100)
    assert not debug.recognizes(m,pc,width)
    with pytest.raises(Trap):debug.prepare(m,pc,width)
    assert (architecture(m),m.read(0x50000,0x100))==before
