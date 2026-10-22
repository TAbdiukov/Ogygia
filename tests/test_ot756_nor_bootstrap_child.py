"""Controlled direct B70ED0/B7F400 fragments, not a reset or FS result.

A standard owned NOR program prepares the old record marker; table and parent
already-read record metadata are explicit inputs. Both child mask writes,
metadata-counter/checksum updates and selected native NOR operations execute.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_nor_bootstrap_marker import seed as prerequisites,architecture,BASE,SIZE,TCB,TABLE
from test_ot756_flash_execute import until


S,Q,TARGET,RELATIVE=0x28AC,0x293C,0x02AA03B6,0x002A03B0


def seed(m):
    prerequisites(m)  # Selected original code/unlock/bootstrap/table only.
    # Real accepted NOR operation prepares a controlled old marker. This is
    # device input, not a fabricated completed_operations/sector dictionary.
    m.flash.write(TARGET,2,0x40);m.flash.write(TARGET,2,0xFF7E);m.flash.advance(3)
    m.flash.write(TARGET,2,0xFF)
    assert m.flash._array(TARGET,1)==b'\x7E' and m.flash.pending is None
    m.write(BASE,b'\xA5'*SIZE)
    m.write(Q+0x78,b'\x7A\x02\x02\0\xE9\x0E\x7E\x0C')
    m.w32(Q+0x84,RELATIVE)
    for register,value in ((4,41),(5,328),(6,118),(7,944),(10,BASE),(13,Q),(14,0x03B811D7)):
        m.cpu.set_reg(register,value)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33);m.cpu.branch(0x03B70EC3)
    return dict(operations=m.flash.completed_operations,
                table_count=int.from_bytes(m.read(TABLE+41*8+2,2),'little'))


def entered(m,f,which='first'):
    if which=='second':
        until(m,0x03B7F458,budget=2000,quantum=20)
        assert m.flash._array(TARGET,1)==b'\x72' and len(m.nor_byte_tail.history)==1
    until(m,0x3C578,budget=2000,quantum=20)
    m.run(1,quantum=1)
    assert m.cpu.reg(15)==0x3C57A and m.cpu.reg(13)==S and m.pending is None
    assert m.u32(S+0x64)==(0x03B7F459 if which=='first' else 0x03B7F4C1)
    return f


def finish(m,f):
    until(m,0x03B70ED4,budget=3000,quantum=20)
    assert m.cpu.reg(0)==0 and m.cpu.reg(13)==Q
    assert m.flash._array(TARGET,1)==b'\x02' and m.flash.pending is None and m.flash.mode=='array'
    assert m.flash.completed_operations==f['operations']+2
    rows=list(m.nor_byte_tail.history)
    assert [r['family'] for r in rows]==['writer-abi','writer-abi']
    assert [r['buffer'] for r in rows]==[S+0x74,S+0x70]
    assert all(r['payload'] is None and r['result']==0 for r in rows)
    assert int.from_bytes(m.read(TABLE+41*8+2,2),'little')==(f['table_count']+18)&0xFFFF
    assert not any({'queue','allocation','capacity','handle','node'}&r.keys() for r in rows)
    m.nor_byte_tail.validate_state()


def protected(m):
    return (architecture(m),m.read(BASE,SIZE),m.read(TABLE,53*8),deepcopy(m.flash.snapshot()),
            deepcopy(m.nor_byte_tail.summary()),deepcopy(m.board.interrupts.snapshot()),
            deepcopy({k:v for k,v in vars(m.board.timers).items() if k not in ('trace','_machine')}),
            m.device_transaction,m.pending)


def test_original_direct_child_executes_both_masks_counters_and_native_programs(controlled_library):
    m=controlled_library;f=seed(m);finish(m,f)


@pytest.mark.parametrize('which,stage',(('first','pre'),('first','post'),('second','pre'),('second','post')))
def test_child_actual_odd_load_boundaries_restore_returned_replacement(controlled_library,tmp_path,which,stage):
    m=controlled_library;f=entered(m,seed(m),which)
    if stage=='post':until(m,0x3C57C,budget=100,quantum=20)
    before=protected(m);old=m;path=tmp_path/f'CONTROLLED-bootstrap-child-{which}-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    finish(m,f);assert protected(old)==before


@pytest.mark.parametrize('which',('first','second'))
def test_child_assist_only_changes_r0_pc_and_reads_only_consumed_metadata(controlled_library,monkeypatch,which):
    m=controlled_library;f=entered(m,seed(m),which);before=protected(m);read=m.read
    forbidden=((S+0x69,S+0x6C),(S+0x71,S+0x74),(S+0x75,S+0x78),
               (S+0x10C,S+0x10E),(S+0x10F,S+0x114))
    def bounded(address,size):
        assert not any(address<z and a<address+size for a,z in forbidden),'unused child/record bytes'
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded)
        packet=m.nor_byte_tail.prepare(0x3C57A,2);m.nor_byte_tail.apply(packet)
    expected=deepcopy(before[0]);expected['pc']=0x3C57C;expected['shared'][0]=0
    after=protected(m)
    assert after[0]==expected and after[1:4]==before[1:4] and after[5:]==before[5:]
    finish(m,f)


@pytest.mark.parametrize('changed',('width','parent','record','old-marker','masked','count','mapping','child-code'))
def test_child_caller_metadata_is_not_a_lane_permission_but_width_stays_strict(controlled_library,changed):
    m=controlled_library;entered(m,seed(m))
    if changed=='parent':m.w32(S+0x8C,0x03B7F299)
    elif changed=='record':m.w32(S+0x114,RELATIVE+8)
    elif changed=='old-marker':m.write(S+0x10E,b'\x7F')
    elif changed=='masked':m.write(S+0x74,b'\x73')
    elif changed=='count':m.write(S+0x10A,b'\x03\0')
    elif changed=='mapping':
        e=bytearray(m.read(TABLE+41*8,8));e[6]^=1;e[7]^=1;m.write(TABLE+41*8,bytes(e))
    elif changed=='child-code':m.memory.write_code(0x03B7F44E,b'\0\0')
    before=protected(m)
    if changed=='width':
        with pytest.raises(Trap):m.nor_byte_tail.prepare(0x3C57A,4)
    else:
        assert m.nor_byte_tail.prepare(0x3C57A,2) is not None
    assert protected(m)==before


@pytest.mark.parametrize('changed',('receipt','counter'))
def test_final03_does_not_reopen_caller_counter_but_malformed_history_rejects(controlled_library,changed):
    m=controlled_library;entered(m,seed(m),'second')
    if changed=='receipt':m.nor_byte_tail.history[-1]['completed_operations']=0
    else:
        e=bytearray(m.read(TABLE+41*8,8));e[2]^=1;e[7]^=1;m.write(TABLE+41*8,bytes(e))
    before=protected(m)
    if changed=='receipt':
        with pytest.raises(Trap):m.nor_byte_tail.prepare(0x3C57A,2)
    else:
        assert m.nor_byte_tail.prepare(0x3C57A,2) is not None
    assert protected(m)==before


def test_child_discarded_lane_does_not_reopen_old_record_byte(controlled_library):
    m=controlled_library;entered(m,seed(m));packet=m.nor_byte_tail.prepare(0x3C57A,2)
    m.write(S+0x10E,b'\x7F');before=protected(m)
    assert m.nor_byte_tail.prepare(0x3C57A,2)==packet
    assert protected(m)==before


def test_child_retired_scalar_history_never_reopens_record_or_frame(controlled_library,monkeypatch):
    m=controlled_library;f=seed(m);finish(m,f)
    def forbidden(*args):raise AssertionError('retired child reopened guest storage')
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',forbidden);patch.setattr(m.flash,'_array',forbidden)
        m.nor_byte_tail.validate_state()
    m.nor_byte_tail.history[-1]['completed_operations']=0
    with pytest.raises(ValueError):m.nor_byte_tail.validate_state()
