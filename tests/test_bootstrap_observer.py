"""Observe helper calls without tracing every scatterload loop iteration."""
import struct
import pytest
from w5200.machine import Machine
from w5200.config import load_config
from w5200.trace import Trace

@pytest.mark.parametrize('helper',[0x4220,0x4234])
def test_original_arm_call_arguments_observed_once_and_guest_helper_runs(tmp_path,helper):
    image=bytearray(0x5000);base=0x01000000
    struct.pack_into('<I',image,0,base)
    entry=0x4050
    # BL helper; B .; helper: MOV R0,#99; BX LR. No firmware bytes used.
    struct.pack_into('<II',image,entry,0xeb000000|(((helper-entry-8)//4)&0xffffff),0xeafffffe)
    struct.pack_into('<II',image,helper,0xe3a00063,0xe12fff1e)
    path=tmp_path/'independent.raw';path.write_bytes(image)
    c=load_config();c['nvram']['path']=None;c['timer']['enabled']=False;c['scheduler']['quantum']=30
    t=Trace(tmp_path/'trace');m=Machine(path,c,t)
    try:
        m.cpu.branch(base+entry)
        for n,value in enumerate((0x08001000,0x08002000,0x08003000)):m.cpu.set_reg(n,value)
        m.run(1)
        assert m.cpu.reg(0)==99 and m.cpu.reg(15)==base+entry+4
        assert m.boot_ops_seen=={(helper,base+entry+4)}
        if helper==0x4220:assert m.copies==[[0x08001000,0x08002000,0x08003000]]
        else:assert m.clears==[[0x08001000,0x08002000]]
    finally:t.close()
