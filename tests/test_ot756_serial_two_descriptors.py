"""Controlled two-slot native serial TX; no boot or peripheral-reply claim.

Original startup reset and16284 construct slot1 from explicit callback/config
inputs. Original B2BC18 then opens slot2 and publishes its handle. Original
16410 owns both single-byte and chunked transmit/cleanup/return instructions.
Synthetic outer SP/LR and data are declared inputs, not task/function results.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_CP_REG

from ot756.serial_fifo import BASE, DESCRIPTOR
from phoneemu.errors import Trap
from phoneemu.savestates import CP15, export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until


ENTRY_SP, SP, RETURN = 0x0314C130, 0x0314C100, 0x50100
SLOT2 = DESCRIPTOR+0x10


def architecture(m):
    state=export_context(m.cpu.save())
    state['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG, reg) for name,reg in CP15.items()}
    return state


def enter(m,pc,registers=()):
    m.uc.reg_write(UC_ARM_REG_CPSR,0x60000033)
    m.cpu.set_reg(13,ENTRY_SP);m.cpu.set_reg(14,RETURN|1)
    for register,value in registers:m.cpu.set_reg(register,value)
    m.cpu.branch(pc|1)


def seed(m,data=b'\x20'):
    # Real original startup controller reset clears both allocation flags and
    # publishes transport idle. No serial fields or descriptor words are seeded.
    enter(m,0x03B7561C)
    until(m,RETURN,budget=200,quantum=20)
    serial=m.board.serial
    assert serial.initialized and serial.phase=='idle'
    assert m.read(DESCRIPTOR+0xE,1)==m.read(SLOT2+0xE,1)==b'\0'
    # Controlled slot1 allocator input; actual16284 writes the record. This
    # establishes occupancy, not the complete channel1 platform initializer.
    enter(m,0x16284,((0,0x03B851E4),(1,0x03BBA965),(2,0x03BBA983)))
    until(m,RETURN,budget=200,quantum=20)
    assert m.cpu.reg(0)==1
    assert m.read(DESCRIPTOR+4,11)==bytes.fromhex('65a9bb0383a9bb03010007')
    # The unchanged native public initializer selects the second free slot.
    enter(m,0x03B2BC18)
    until(m,RETURN,budget=200,quantum=20)
    assert m.cpu.reg(0)==2 and m.u32(0x031639A0)==2
    assert m.read(SLOT2+4,11)==bytes.fromhex('11bcb20309bcb203010007')
    slot1=m.read(DESCRIPTOR,16)
    m.write(ENTRY_SP,data)
    enter(m,0x16410,((0,2),(1,ENTRY_SP),(2,len(data))))
    return dict(data=data,slot1=slot1,transfers=serial.transfer_count,
                bytes=serial.total_bytes,first=len(serial.history))


def finish(m,f):
    until(m,RETURN,budget=2000,quantum=20)
    serial=m.board.serial
    chunks=[r for r in list(serial.history)[f['first']:]]
    assert m.cpu.reg(0)==len(f['data']) and m.cpu.reg(13)==ENTRY_SP
    assert serial.phase=='idle' and serial.owner is serial.pending is None
    assert serial.tx_queue==serial.rx_tokens==[]
    assert serial.transfer_count-f['transfers']==(len(f['data'])+6)//7
    assert serial.total_bytes-f['bytes']==len(f['data'])
    assert bytes(b for r in chunks for b in r['data'])==f['data']
    assert all(r['completed_epoch']>r['started_epoch'] for r in chunks)
    assert chunks[-1]['cleanup_ticks'] is not None
    assert m.u32(SLOT2)==m.u32(DESCRIPTOR+0x20)==0
    assert m.read(DESCRIPTOR,16)==f['slot1']
    assert m.read(ENTRY_SP,len(f['data']))==f['data']
    assert serial.receive_error.attempt_count==0
    assert serial.material_reply.calls==serial.query_reply.calls==0
    assert m.board.interrupts.depth==0
    serial.validate_state()


def protected(m):
    return (architecture(m),m.read(SP,0x60),m.read(DESCRIPTOR,0x40),
            deepcopy(m.board.serial.summary()),m.board.interrupts.snapshot(),
            m.board.requested_clock_mask,deepcopy({k:v for k,v in vars(m.board.timers).items() if k not in ('trace','_machine')}),
            m.flash.snapshot(),m.device_transaction,m.pending)


@pytest.mark.parametrize('data',(b'\x20',bytes((0,0x7F,0x80,0xFF,0x20,1,2,3,4))))
def test_native_two_slot_open_and_transmit_return_only_discard_tokens(controlled_library,data):
    m=controlled_library;f=seed(m,data);finish(m,f)


@pytest.mark.parametrize('site',(0x16480,0x164B4,0x164D4,0x16504,0x16506))
def test_channel_two_native_active_and_cleanup_boundaries_restore_returned_replacement(
        controlled_library,tmp_path,site):
    m=controlled_library;f=seed(m)
    until(m,site,budget=1000,quantum=20)
    assert m.cpu.reg(13)==SP and m.u32(SP+0x10)==2
    if site==0x16504:assert m.u32(SLOT2)==0 and m.board.serial.owner is not None
    if site==0x16506:assert m.board.serial.owner is None
    path=tmp_path/f'CONTROLLED-slot2-{site:x}.ppst'
    old=m;before=protected(old);save_state(old,path);m=load_state(old,path)
    assert m is not old and protected(m)==protected(old)==before
    finish(m,f)
    assert protected(old)==before


@pytest.mark.parametrize('changed',('slot-swap','saved-channel','third-channel','callback',
                                   'allocator-code','callback-code','configuration','width'))
def test_channel_two_original_context_rejects_foreign_descriptor_before_effects(
        controlled_library,changed):
    m=controlled_library;seed(m);until(m,0x16480,budget=1000,quantum=20)
    if changed=='slot-swap':
        m.w32(DESCRIPTOR,SP);m.w32(DESCRIPTOR+0x20,DESCRIPTOR);m.cpu.set_reg(4,DESCRIPTOR)
    elif changed=='saved-channel':m.w32(SP+0x10,1)
    elif changed=='third-channel':m.w32(SP+0x10,3)
    elif changed=='callback':m.w32(SLOT2+4,0x03BBA965)
    elif changed=='allocator-code':m.memory.write_code(0x16284,b'\0\0')
    elif changed=='callback-code':m.memory.write_code(0x03B2BC10,b'\0\0')
    elif changed=='configuration':m.memory.write_code(0x03B851E4,b'\x08')
    before=protected(m)
    with pytest.raises(Trap):m.board.serial.write(BASE,4 if changed=='width' else 2,0)
    assert protected(m)==before


def test_active_channel_two_cannot_downgrade_arbitration_to_legacy_slot_on_restore(
        controlled_library,tmp_path):
    m=controlled_library;seed(m);until(m,0x164B4,budget=1000,quantum=20)
    assert m.board.serial.owner is not None
    # The old branch would accept these plausible slot1 fields while SP still
    # holds initialized channel2. The new validator must join both directions.
    m.w32(DESCRIPTOR,SP);m.w32(DESCRIPTOR+0x20,DESCRIPTOR)
    before=protected(m);path=tmp_path/'REJECTED-slot-swap.ppst'
    with pytest.raises(ValueError):m.board.serial.validate_state()
    # Existing savestate API can capture malformed serial state; ordinary
    # replacement validation rejects it on load. Saving is not this guard.
    save_state(m,path)
    assert path.exists() and protected(m)==before
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before and not m.flash.path.exists()


def test_retired_channel_two_does_not_reopen_its_expired_frame_or_descriptor(
        controlled_library,monkeypatch):
    m=controlled_library;f=seed(m);finish(m,f);before=deepcopy(m.board.serial.summary())
    read=m.read
    def bounded(address,size):
        assert not any(address<end and begin<address+size for begin,end in
                       ((SP,SP+0x60),(DESCRIPTOR,DESCRIPTOR+0x40)))
        return read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(m,'read',bounded);m.board.serial.validate_state()
    assert m.board.serial.summary()==before
