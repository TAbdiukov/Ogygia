"""Record-C-only first consumed byte at original odd LDRH 3C540.

The ARM7 odd halfword value remains UNPREDICTABLE. This compatibility input
supplies the one actual byte retained by native LSL24/LSR16; original prefix
merge/ORFF/program/status/return and all original architecture continue.
"""
from copy import deepcopy

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_nor_byte_tail import architecture
from test_ot756_nor_record_c import seed,finish,protected,S
from test_ot756_flash_execute import until


FIRST=0x3C540
KIND='odd-target-first-payload-byte'


def entered(m,caller=0x03B6E845):
    f=seed(m,caller,1)
    until(m,0x3C53E,budget=1000,quantum=20)
    m.run(1,quantum=1)  # Retire original LDR from the initialized saved source.
    assert m.cpu.reg(15)==FIRST and m.pending is None
    assert m.cpu.reg(0)==f['source'] and f['source']&1
    return f


def test_record_c_other_native_odd_slice_runs_first_byte_merge_program_and_return(controlled_library):
    m=controlled_library;f=seed(m,0x03B6E883,1);finish(m,f)
    first=[r for r in m.nor_byte_tail.history if r['kind']==KIND]
    assert len(first)==1 and first[0]['pc']==FIRST
    assert first[0]['result']==first[0]['payload']==f['call_data'][0]


def test_first_byte_changes_only_r0_and_pc_without_reading_adjacent_payload(controlled_library,monkeypatch):
    m=controlled_library;f=entered(m);before=protected(m,f);arch=architecture(m);read=m.read
    def bounded(address,size):
        if address<f['initial']+f['count'] and f['initial']<=address+size-1:
            assert address==f['source'] and size==1
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded)
        packet=m.nor_byte_tail.prepare(FIRST,2)
        assert packet['record']['kind']==KIND and packet['record']['register']==0
        assert packet['record']['result']==f['call_data'][0] and protected_without_reads(m)==before[0][-2]
        m.nor_byte_tail.apply(packet)
    expected=deepcopy(arch);expected['pc']=FIRST+2;expected['shared'][0]=f['call_data'][0]
    assert architecture(m)==expected
    assert m.flash.snapshot()==before[0][-2] and m.read(S,0x278)==before[1]
    finish(m,f)


def protected_without_reads(m):
    return m.flash.snapshot()


@pytest.mark.parametrize('stage',('pre','post'))
def test_first_byte_actual_archive_boundaries_use_returned_replacement(controlled_library,tmp_path,stage):
    m=controlled_library;f=entered(m)
    if stage=='post':until(m,FIRST+2,budget=1000,quantum=20)
    before=protected(m,f);old=m;path=tmp_path/f'CONTROLLED-record-c-first-{stage}.ppst'
    save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m,f)==protected(old,f)==before
    finish(m,f);assert protected(old,f)==before


@pytest.mark.parametrize('changed',('register','progress','old-family','width'))
def test_first_byte_checks_actual_operand_and_width_without_outer_family_permission(controlled_library,changed):
    m=controlled_library;f=entered(m)
    if changed=='register':m.cpu.set_reg(0,f['source']+2)
    elif changed=='progress':m.w32(S+0xC,0)
    elif changed=='old-family':m.w32(S+0x64,0x03B6DEC3)
    before=protected(m,f)
    if changed in ('old-family','progress'):
        assert m.nor_byte_tail.prepare(FIRST,2) is not None
    else:
        with pytest.raises(Trap):m.nor_byte_tail.prepare(FIRST,4 if changed=='width' else 2)
    assert protected(m,f)==before


def test_first_byte_prepare_revalidates_actual_consumed_byte(controlled_library):
    m=controlled_library;f=entered(m);packet=m.nor_byte_tail.prepare(FIRST,2)
    m.write(f['source'],bytes((f['call_data'][0]^0xFF,)));before=protected(m,f)
    with pytest.raises(Trap):m.nor_byte_tail.apply(packet)
    assert protected(m,f)==before
