"""Checks the exact ringtone cleanup boundary against an external image."""
import os
import pytest
from unicorn import UC_MEM_WRITE
from w5200.config import load_config
from w5200.machine import Machine
from w5200.trace import Trace, Trap


@pytest.fixture
def ringtone_machine(tmp_path):
    firmware = os.environ.get("W5200_FIRMWARE")
    if not firmware:
        pytest.skip("Set W5200_FIRMWARE to an external runtime firmware image")
    config = load_config()
    config["nvram"].update(path=None, fresh=True)
    config["boot"]["assertions"] = False
    config["timer"]["enabled"] = False
    config["scheduler"]["quantum"] = 1
    trace = Trace(tmp_path / "trace")
    m = Machine(firmware, config, trace)
    sp, owner = 0x08002000, 0x08003000
    m.write(sp, bytes(64))
    m.write(owner-12, bytes(32))
    m.w32(owner-12, m.code_base+0x1D3C91)
    m.w32(sp+12, m.code_base+0x1D3D27)
    for reg, value in [(0,0x400),(1,0),(3,0x400),(4,owner),(13,sp),(14,m.code_base+0x1D3D27)]:
        m.cpu.set_reg(reg,value)
    m.cpu.branch((m.code_base+0x1D4170)|1)
    yield m
    m.audio.close()
    trace.close()


def test_exact_original_ringtone_flag_store_continues(ringtone_machine):
    m = ringtone_machine
    before = m.cpu.snapshot()
    assert m.run(1) == "budget_exhausted"
    assert m.cpu.reg(15) == before["registers"][15]+2
    assert m.cpu.snapshot()["registers"][:15] == before["registers"][:15]
    assert m.cpu.cpsr == before["cpsr"]
    rows = [r for r in m.trace.recent if r["event"]=="null_ringtone_store_tolerated"]
    assert len(rows)==1 and m.low_bus_writes==1
    assert (rows[0]["address"],rows[0]["width"],rows[0]["value"])==(0x40C,1,0)
    assert rows[0]["confidence"]=="TENTATIVE"


@pytest.mark.parametrize("change", ["disabled","pc","arm","r0","r1","r3","lr","saved_lr",
    "local","owner","handler","helper_opcode","caller_opcode","address","width","value",
    "sp_low","sp_high","owner_low","owner_high"])
def test_other_ringtone_contexts_still_stop(ringtone_machine, change):
    m = ringtone_machine
    pc,sp,owner = m.cpu.reg(15),m.cpu.reg(13),m.cpu.reg(4)
    address,width,value = 0x40C,1,0
    if change=="disabled": m.config["mmio"]["null_ringtone_store"]=False
    elif change=="pc": m.cpu.branch((pc+2)|1)
    elif change=="arm": m.cpu.branch(pc&~3)
    elif change in ("r0","r1","r3"): m.cpu.set_reg(int(change[1:]),1)
    elif change=="lr": m.cpu.set_reg(14,m.cpu.reg(14)+2)
    elif change=="saved_lr": m.w32(sp+12,m.cpu.reg(14)+2)
    elif change=="local": m.w32(sp+36,owner)
    elif change=="owner": m.w32(owner+4,owner+32)
    elif change=="handler": m.w32(owner-12,m.u32(owner-12)+2)
    elif change=="helper_opcode": m.write(pc,b"\x00\x73")
    elif change=="caller_opcode": m.write(m.code_base+0x1D3D18,b"\x00\x20")
    elif change=="address": address+=1
    elif change=="width": width=2
    elif change=="value": value=1
    elif change=="sp_low": m.cpu.set_reg(13,0)
    elif change=="sp_high": m.cpu.set_reg(13,0x0817A478)
    elif change=="owner_low": m.cpu.set_reg(4,0)
    elif change=="owner_high": m.cpu.set_reg(4,0x0817A478)
    m.low_bus_store(m.uc,UC_MEM_WRITE,address,width,value,None)
    assert m.pending[0]=="trap" and "Unsupported low-address store" in m.pending[1]
    assert m.low_bus_writes==0


def test_live_ringtone_state_uses_original_ram_store(ringtone_machine):
    m=ringtone_machine
    flag=0x0800440C
    m.write(flag,b"\x01")
    m.cpu.set_reg(0,flag-12)
    assert m.run(1)=="budget_exhausted"
    assert m.read(flag,1)==b"\x00"
    assert m.low_bus_writes==0


@pytest.mark.parametrize("operation",["read","fetch"])
def test_ringtone_exception_does_not_map_readable_or_executable_zero_page(ringtone_machine,operation):
    m=ringtone_machine
    m.run(1)
    if operation=="read":
        m.write(0x08001000,bytes.fromhex("0178")) # Thumb LDRB r1,[r0]
        m.cpu.set_reg(0,0x40C)
        m.cpu.branch(0x08001001)
    else:
        m.cpu.branch(0x40D)
    with pytest.raises(Trap,match="READ_PROT" if operation=="read" else "FETCH_PROT"):
        m.run(1)


def test_disabling_text_policy_with_ringtone_enabled_still_rejects_text_write(ringtone_machine):
    m=ringtone_machine
    m.config["mmio"]["null_text_store"]=False
    m.low_bus_store(m.uc,UC_MEM_WRITE,0x1A,2,0,None)
    assert m.pending[0]=="trap"
    assert m.low_bus_writes==0
