"""Controlled bootstrap scanner fragments, not native reset or FS discovery.

Selected FT17 allocation/protection and the bootstrap/table/parent frames are
explicit prerequisites. Original local03 constructor, BL/PUSH, selected merge,
NOR commands/polls and returns execute. No queued request or FS result is made.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_nor_byte_tail import seed as selected_code
from test_ot756_ft17_lanes import unlock_original
from test_ot756_flash_execute import until


S,P,BASE,SIZE,TCB=0x2894,0x28FC,0x26CC,0x400,0x1A3C
TABLE,TARGET,RELATIVE=0x51000,0x02AA03BE,0x002A03B8
CASES={0x03B7F2AF:0x03B7F29E,0x03B7F31F:0x03B7F30E}


def architecture(m):
    result=export_context(m.cpu.save())
    result['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,register) for name,register in CP15.items()}
    return result


def seed(m,caller=0x03B7F2AF):
    unlock_original(m)
    selected_code(m)
    m.write(BASE,b'\xA5'*SIZE)  # Reused bottom word is deliberately nonzero.
    m.write(TCB,bytes(0x40));m.w32(TCB+0x1C,SIZE)
    m.w32(0x2D30,TCB);m.write(0x0316157C,b'\x00\xFF')
    # Logical sector41 maps to physical21. Only the selected original8B table
    # entry is initialized, including the checksum consumed by native15904.
    m.w32(0x03161590,TABLE);m.write(TABLE,b'\xA5'*(53*8))
    entry=bytes((0x11,0x22,0x33,0x44,0x55,0x66,21));checksum=0
    for byte in entry:checksum^=byte
    m.write(TABLE+41*8,entry+bytes((checksum,)))
    for offset,value in ((0xC,0x002A0000),(0x18,P+0x16),(0x3C,0x03B70EBD)):
        m.w32(P+offset,value)
    for register,value in ((4,P+0x58),(5,41),(6,119),(7,RELATIVE),
                           (10,BASE),(13,P),(14,0x03B70EBD)):
        m.cpu.set_reg(register,value)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(CASES[caller]|1)
    before=m.flash._array(TARGET-1,3)
    until(m,(caller&~1)-4,budget=40,quantum=20)
    assert (m.cpu.reg(0),m.cpu.reg(1),m.cpu.reg(2))==(RELATIVE+6,P+0x16,1)
    assert m.read(P+0x16,1)==b'\3'  # Original STRB has actually retired.
    return dict(caller=caller,before=before,operations=m.flash.completed_operations)


def entered(m,f):
    until(m,0x3C578,budget=200,quantum=20)
    m.run(1,quantum=1)  # Retire native ADD before the model-owned odd LDRH.
    assert m.cpu.reg(15)==0x3C57A and m.cpu.reg(13)==S and m.pending is None
    return f


def finish(m,f):
    until(m,f['caller']&~1,budget=2000,quantum=20)
    assert m.cpu.reg(0)==0 and m.cpu.reg(13)==P
    assert m.flash._array(TARGET-1,3)==bytes((f['before'][0],f['before'][1]&3,f['before'][2]))
    assert m.flash.completed_operations==f['operations']+1
    assert m.flash.pending is None and m.flash.mode=='array'
    r=m.nor_byte_tail.history[-1]
    assert r['family']=='writer-abi' and r['sp']==S and r['original_target']==TARGET
    assert r['buffer']==S+0x7E and r['payload'] is None and r['result']==0
    assert not {'queue','allocation','capacity','handle','node'}&r.keys()
    m.nor_byte_tail.validate_state()


def protected(m):
    return (architecture(m),m.read(BASE,SIZE),m.read(TABLE,53*8),
            deepcopy(m.flash.snapshot()),deepcopy(m.nor_byte_tail.summary()),
            deepcopy(m.board.interrupts.snapshot()),
            deepcopy({key:value for key,value in vars(m.board.timers).items() if key not in ('trace','_machine')}),
            m.device_transaction,m.pending)


@pytest.mark.parametrize('caller',tuple(CASES))
def test_both_original_bootstrap_marker_constructors_program_native_one_byte(controlled_library,caller):
    m=controlled_library;f=seed(m,caller);finish(m,f)


@pytest.mark.parametrize('stage',('pre','post','returned'))
def test_bootstrap_actual_boundaries_restore_returned_replacement(controlled_library,tmp_path,stage):
    m=controlled_library;f=entered(m,seed(m))
    if stage=='post':until(m,0x3C57C,budget=100,quantum=20)
    elif stage=='returned':finish(m,f)
    before=protected(m);old=m;path=tmp_path/f'CONTROLLED-bootstrap-marker-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    if stage!='returned':finish(m,f)
    assert protected(old)==before


def test_bootstrap_assist_only_changes_r0_and_pc_never_reads_unused_marker_lane(controlled_library,monkeypatch):
    m=controlled_library;f=entered(m,seed(m));before=protected(m);read=m.read
    def bounded(address,size):
        assert not (address<S+0x80 and S+0x7F<address+size),'unused high marker byte'
        assert not (address<P+0x3C and P+0x1C<address+size),'opaque scanner inputs'
        assert not (address<0x03161598 and 0x03161594<address+size),'unrelated queue handle'
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded)
        packet=m.nor_byte_tail.prepare(0x3C57A,2)
        assert packet['record']['buffer']==S+0x7E and packet['record']['payload'] is None
        m.nor_byte_tail.apply(packet)
    expected=deepcopy(before[0]);expected['pc']=0x3C57C;expected['shared'][0]=0
    after=protected(m)
    assert after[0]==expected and after[1:4]==before[1:4] and after[5:]==before[5:]
    finish(m,f)


@pytest.mark.parametrize('changed',('width','task','r10','size','outer','parent',
                                    'target','source','table-checksum','table-mapping'))
def test_bootstrap_caller_metadata_is_not_a_lane_permission_but_width_stays_strict(controlled_library,changed):
    m=controlled_library;entered(m,seed(m))
    if changed=='task':m.w32(0x2D30,TCB+0x40)
    elif changed=='r10':m.cpu.set_reg(10,BASE+4)
    elif changed=='size':m.w32(TCB+0x1C,SIZE-4)
    elif changed=='outer':m.w32(S+0x64,0x03B6DEC3)
    elif changed=='parent':m.w32(S+0xA4,0x03B70EC1)
    elif changed=='target':m.w32(S+0x74,m.u32(S+0x74)+0x20000)
    elif changed=='source':m.write(S+0x7E,b'\x7F')
    elif changed=='table-checksum':m.write(TABLE+41*8+7,b'\xFF')
    elif changed=='table-mapping':
        entry=bytearray(m.read(TABLE+41*8,8));entry[6]^=1;entry[7]^=1
        m.write(TABLE+41*8,bytes(entry))
    before=protected(m)
    if changed=='width':
        with pytest.raises(Trap):m.nor_byte_tail.prepare(0x3C57A,4)
    else:
        assert m.nor_byte_tail.prepare(0x3C57A,2) is not None
    assert protected(m)==before


@pytest.mark.parametrize('changed',('source','table'))
def test_bootstrap_discarded_lane_does_not_reopen_payload_or_table(controlled_library,changed):
    m=controlled_library;entered(m,seed(m));packet=m.nor_byte_tail.prepare(0x3C57A,2)
    if changed=='source':m.write(S+0x7E,b'\x7F')
    else:
        entry=bytearray(m.read(TABLE+41*8,8));entry[0]^=1;entry[7]^=1
        m.write(TABLE+41*8,bytes(entry))  # Still valid checksum and same physical block.
    before=protected(m)
    assert m.nor_byte_tail.prepare(0x3C57A,2)==packet
    assert protected(m)==before


def test_bootstrap_retired_journal_never_reopens_old_stack_or_table(controlled_library,monkeypatch):
    m=controlled_library;f=seed(m);finish(m,f);before=deepcopy(m.nor_byte_tail.summary())
    def forbidden(*args):raise AssertionError('retired bootstrap RAM reopened')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',forbidden)
        m.nor_byte_tail.validate_state()
    assert m.nor_byte_tail.summary()==before
    m.nor_byte_tail.history[-1]['tcb']=TCB+0x40
    with pytest.raises(ValueError):m.nor_byte_tail.validate_state()
