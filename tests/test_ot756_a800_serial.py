"""Controlled native UART fragments; no full-open allocator or boot claim.

The declared task/stack and input state are explicit prerequisites. Original
B719A0 reaches only A68 before ring allocation. Separate original clock3 and
B71AD2 configuration/control fragments execute the full B717DC/B713B0/native
FE60 copy path; B71B06 releases the actual saved gate. Original TX and close
prefixes run, stopping before close semaphore destruction. No callback, RX
peer message, IRQ entry or allocator return is manufactured.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import a800_serial as uart
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_card_channel_pulse import architecture
from test_ot756_flash_execute import until


BASE,STATE,STACK,SIZE,ENTRY=0x0600A800,0x031656C4,0x0314C524,0x3E8,0x03B476DD
S,TCB,RETURN=0x0314C804,0x1EFC,0x50100
TX_SP=S+0x80


def stop(m,pc):until(m,pc,budget=200,quantum=64)


def enter(m,pc,sp,registers=(),lr=None):
    m.uc.reg_write(UC_ARM_REG_CPSR,0x60000033)
    m.cpu.set_reg(13,sp)
    if lr is not None:m.cpu.set_reg(14,lr)
    for r,v in registers:m.cpu.set_reg(r,v)
    m.cpu.branch(pc|1)


def declare(m):
    # Controlled native-pool/task prerequisites, not RTOS creation or boot.
    for a,v in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,TCB),(0x2D34,1)):
        m.w32(a,v)
    m.write(TCB,bytes(0x40));m.w32(TCB+0x18,STACK);m.w32(TCB+0x1C,SIZE)
    m.write(STACK,bytes(SIZE));m.w32(STACK,ENTRY);m.w32(STACK+SIZE-0xC,0x03B80EF3)
    m.write(STATE,bytes(0x10DC));m.cpu.set_reg(10,STACK)
    assert m.board.interrupts.depth==0 and m.board.interrupts.causes==0


def open_prefix(m):
    declare(m)
    enter(m,0x03B719A0,S+0x40,((0,1),(1,0x80),(2,0x80)),0x03B77DC1)
    stop(m,0x03B71A18)
    assert (m.cpu.reg(13),m.cpu.reg(4),m.u32(S+0x20),m.u32(S+0x3C))==(S,STATE,1,0x03B77DC1)
    assert m.board.requested_clock_mask==0 and m.board.interrupts.depth==1
    return m


def configured(m):
    open_prefix(m);stop(m,0x03B71A68)  # Before either ring allocation.
    # Execute the real existing clock request; callback registration and the
    # two earlier allocation calls are outside this controlled fragment.
    enter(m,0x03B71AC4,S);stop(m,0x03B71ACA)
    assert m.board.requested_clock_mask==8
    enter(m,0x03B71AD2,S);stop(m,0x03B71B00)
    assert m.cpu.reg(14)==0x03B71431 and m.cpu.reg(13)==S
    assert {a:m.board.configuration[a] for a in uart.REGISTERS}=={
        BASE+8:0x70,BASE+0xC:0,BASE+0x10:0x29,BASE+0x14:0x79}
    # Original saved-token load/release; B48FB8 pin hook is not claimed here.
    enter(m,0x03B71B06,S);stop(m,0x03B71B0C)
    assert m.board.interrupts.depth==0
    return m


def tx(m,byte):
    enter(m,0x03B71904,TX_SP,((0,1),(1,byte)),RETURN|1)


def close_prefix(m):
    # Actual original call builds close saved LR77951 and all helper PUSHes.
    enter(m,0x03B7794A,TX_SP,((4,1),))


def at(m,phase,boundary):
    if phase=='open':open_prefix(m)
    else:
        configured(m)
        if phase=='tx':tx(m,0xA5)
        elif phase=='close':close_prefix(m)
    stop(m,boundary)
    return m


def protected(m):
    return (architecture(m),m.read(STACK,SIZE),m.read(STATE,0x10DC),
        deepcopy(m.board.configuration),deepcopy(m.board.interrupts.snapshot()),
        deepcopy(m.board.serial.summary()),deepcopy(m.board.uart.summary()),m.board.requested_clock_mask,
        m.board.timers.elapsed_ticks,m.board.timers.epochs,m.board.timers.counter,
        m.flash.snapshot(),m.pending,m.device_transaction)


def finish_boundary(m,phase):
    if phase=='open':
        stop(m,0x03B71A28)
        assert m.board.configuration[BASE+0x14]==0 and m.board.interrupts.depth==1
    elif phase=='tx':
        stop(m,RETURN)
        assert m.cpu.reg(13)==TX_SP and m.board.interrupts.depth==0
    else:
        stop(m,0x03B7177C)
        assert m.u32(STATE)==0 and m.read(STATE+0x18,1)==bytes(1)
        assert m.board.configuration[BASE+0x14]==0x78


@pytest.mark.parametrize('byte',(0,0xFF))
def test_native_open_config_tx_and_close_prefixes_keep_disconnected_peer(controlled_library,byte):
    m=controlled_library;configured(m)
    baseline=deepcopy(m.board.serial.summary());irq=deepcopy(m.board.interrupts.snapshot())
    ticks,epochs=m.board.timers.elapsed_ticks,m.board.timers.epochs
    tx(m,byte);stop(m,RETURN)
    after=deepcopy(m.board.serial.summary())
    dt,de=m.board.timers.elapsed_ticks-ticks,m.board.timers.epochs-epochs
    assert dt>0 and de>0
    # The unrelated9810 transport still receives every ordinary board epoch.
    # Join each timefield to that actual delta before comparing its full state.
    for old,new,tick_key,epoch_key in ((baseline,after,'elapsed_ticks','epochs'),
            (baseline['material_reply'],after['material_reply'],'last_ticks','last_epoch'),
            (baseline['query_reply'],after['query_reply'],'last_ticks','last_epoch')):
        assert new.pop(tick_key)-old.pop(tick_key)==dt
        assert new.pop(epoch_key)-old.pop(epoch_key)==de
    assert after==baseline and m.board.interrupts.snapshot()==irq
    assert BASE not in m.board.configuration
    stores=[r for r in m.board.transactions if r['operation']=='write' and r['address']==BASE]
    assert stores[-1]['width']==1 and stores[-1]['value']==byte
    close_prefix(m);stop(m,0x03B7177C)
    assert m.u32(STATE)==0 and m.board.configuration[BASE+0x14]==0x78
    # CONTROL78 retains the native transmit interrupt-enable bit; this empty
    # hardware FIFO keeps its owned TX level while the controller mask is set.
    assert m.board.interrupts.causes==1<<27 and m.board.requested_clock_mask==8
    assert m.board.uart.drain_tx(1,16)==bytes((byte,))
    assert not m.board.uart.ports[1]['rx']


@pytest.mark.parametrize('phase,boundary',(
    ('open',0x03B71A18),('open',0x03B71A1A),('open',0x03B71A26),('open',0x03B71A28),
    ('tx',0x03B71914),('tx',0x03B71922),('tx',0x03B71924),
    ('close',0x03B71740),('close',0x03B71770),('close',0x03B71778)))
def test_native_uart_boundaries_restore_returned_replacement(controlled_library,tmp_path,phase,boundary):
    m=at(controlled_library,phase,boundary);before=protected(m)
    p=tmp_path/f'CONTROLLED-a800-{boundary:x}.ppst';save_state(m,p);restored=load_state(m,p)
    assert restored is not m and protected(restored)==before
    finish_boundary(restored,phase)
    assert protected(m)==before


def test_configuration_native_copy_and_late_control_archive_preserve_actual_live_lr(controlled_library,tmp_path):
    m=controlled_library;open_prefix(m);stop(m,0x03B71A68)
    enter(m,0x03B71AC4,S);stop(m,0x03B71ACA)
    enter(m,0x03B71AD2,S);stop(m,0x03B71ADE)
    assert m.cpu.reg(14)==0x03B71431  # Both original POPs restore PC only.
    before=protected(m);p=tmp_path/'CONTROLLED-native-config.ppst'
    save_state(m,p);restored=load_state(m,p)
    assert restored is not m and protected(restored)==before
    stop(restored,0x03B71B00)
    assert restored.board.configuration[BASE+0x14]==0x79 and protected(m)==before


def test_native_busy_and_empty_status_paths_do_not_supply_rx_or_device_irq(controlled_library):
    m=configured(controlled_library);causes=m.board.interrupts.causes
    enter(m,0x03B77C3C,TX_SP,((0,1),),RETURN|1);stop(m,RETURN)
    assert m.cpu.reg(0)==0 and m.board.interrupts.causes==causes
    enter(m,0x03B42114,TX_SP,((0,1),))
    stop(m,0x03B716C4)  # Empty-bit branch, before native software-deferred bookkeeping.
    assert m.cpu.reg(1)==1 and m.board.interrupts.causes==causes
    before=protected(m)
    with pytest.raises(Trap):m.board.read(BASE,1)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('width','task','frame','code','lease','value'))
def test_original_uart_guards_reject_before_effects(controlled_library,changed):
    m=open_prefix(controlled_library);stop(m,0x03B71A26)
    if changed=='task':m.w32(TCB+0x1C,SIZE+4)
    elif changed=='frame':m.w32(S+0x20,0)
    elif changed=='code':m.memory.write_code(0x03B71A22,bytes(2))
    elif changed=='lease':m.device_transaction=(m.board,BASE+0x14,BASE+0x16)
    before=protected(m)
    with pytest.raises(Trap):m.board.write(BASE+0x14,2 if changed=='width' else 1,1 if changed=='value' else 0)
    assert protected(m)==before


def test_optional_byte_keys_remain_absent_before_first_native_store(controlled_library,tmp_path):
    m=open_prefix(controlled_library)
    assert not any(a in m.board.configuration for a in uart.REGISTERS)
    before=protected(m);p=tmp_path/'CONTROLLED-no-uart-byte-keys.ppst'
    save_state(m,p);restored=load_state(m,p)
    assert restored is not m and protected(restored)==before
    assert not any(a in restored.board.configuration for a in uart.REGISTERS)
    stop(restored,0x03B71A28)
    assert restored.board.configuration[BASE+0x14]==0
    assert protected(m)==before


@pytest.mark.parametrize('changed',('missing-control','bool-byte','large-byte',
                                   'enabled-incomplete','delete-enabled-format'))
def test_optional_uart_configuration_corruption_is_rejected_on_replacement_load(
        controlled_library,tmp_path,changed):
    from test_ot756_mailbox_rx_state import capture,write_fixture,object_node
    m=configured(controlled_library);bank=m.board.configuration
    manifest,blobs=capture(m,tmp_path/'valid-uart.ppst')
    if changed=='missing-control':del bank[BASE+0x14]
    elif changed=='bool-byte':bank[BASE+0x10]=True
    elif changed=='large-byte':bank[BASE+0x10]=0x100
    elif changed=='enabled-incomplete':
        for a in (BASE+8,BASE+0xC,BASE+0x10):del bank[a]
    else:del bank[BASE+8]
    before=protected(m);p=tmp_path/f'REJECTED-a800-{changed}.ppst'
    with pytest.raises(ValueError):m.board.validate_state()
    with pytest.raises(ValueError):save_state(m,tmp_path/'REJECTED-live-uart.ppst')
    # Malformed archive adoption is tested independently of the stronger save
    # preflight: mutate only the encoded Board configuration of a valid capture.
    configuration=object_node(manifest['graph'],'ot756.board.Board')['attrs']['configuration']
    manifest['graph']['nodes'][configuration['ref']]['items']=[[a,v] for a,v in bank.items()]
    write_fixture(p,manifest,blobs)
    assert p.exists() and protected(m)==before
    with pytest.raises(ValueError):load_state(m,p)
    assert protected(m)==before and not m.flash.path.exists()


@pytest.mark.parametrize('site,missing',((0x03B71436,BASE+0x14),
    (0x03B7143E,BASE+0x10),(0x03B7147A,BASE+0xC)))
def test_native_config_store_cannot_skip_an_earlier_initialized_byte(
        controlled_library,site,missing):
    m=open_prefix(controlled_library);stop(m,0x03B71A68)
    enter(m,0x03B71AC4,S);stop(m,0x03B71ACA)
    enter(m,0x03B71AD2,S);stop(m,site)
    # The remaining bank is still a legal earlier prefix. Reject before the
    # current native store could create an out-of-order invalid prefix.
    del m.board.configuration[missing]
    uart.validate_configuration(m)
    address={0x03B71436:BASE+0x10,0x03B7143E:BASE+0xC,0x03B7147A:BASE+8}[site]
    before=protected(m)
    with pytest.raises(Trap):m.board.write(address,1,m.cpu.reg(0)&255)
    assert protected(m)==before


def test_unrelated_owns_site_dispatch_does_not_observe_cpu_or_context():
    class UnrelatedMachine:
        def context(self):raise AssertionError('unrelated dispatch inspected context')
    m=UnrelatedMachine()
    for address in (None,True,0,BASE+4,BASE+0x1C,0x06009800):
        assert uart.owns_site(m,address) is False
