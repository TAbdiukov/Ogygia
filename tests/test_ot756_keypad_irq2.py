"""Controlled virtual source2 endpoints and original keypad instruction paths.

The current supported-image controlled fixture declares original copy bytes.
Source2 vector/configuration are explicit prerequisites here. The three real
handler instructions below execute only through its status LDRH. A separate
original installer tail executes mask/slot/unmask; its earlier provider/queue
setup is excluded. A separate full handler and enqueue path execute under
declared queue/IRQ prerequisites. Deferred worker delivery, exception return, key messages and GUI
are not claimed. Actual Home/input evidence requires the separate equal-work plan.
"""
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot756.keypad import SOURCE,OWNER,SLOT,HANDLER,STATUS,SENSE,DRIVE
from ot756.state import dispose
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library,architectural_state  # noqa:F401
from test_ot756_mailbox_demand import fields
from test_ot756_flash_execute import until


def wire(m):
    """Declared installed-slot/controller inputs; not an installer execution."""
    q=m.board.interrupts
    assert SOURCE not in q.owners and not q.causes&(1<<SOURCE)
    q.initialization_control=0;q.configuration[SOURCE]=0x0D
    m.w32(SLOT,HANDLER)
    return m


def install_wiring_original_tail(m):
    """Original mask/slot/unmask tail; earlier queue initialization is excluded."""
    q=m.board.interrupts
    q.initialization_control=0;q.configuration[SOURCE]=0x0D
    m.uc.reg_write(UC_ARM_REG_CPSR,0xB3)
    m.cpu.set_reg(13,0x50000);m.cpu.set_reg(14,0x50001)
    m.cpu.branch(0x03B47E87)
    def boundary(uc,pc,width,data):uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,boundary,begin=0x03B47E98,end=0x03B47E98)
    try:
        m.cpu.run(100)
        assert m.cpu.reg(15)==0x03B47E98 and m.pending is None
    finally:m.uc.hook_del(hook)
    assert m.u32(SLOT)==HANDLER and not q.mask&(1<<SOURCE)
    return m


@pytest.fixture
def wired(controlled_library):return wire(controlled_library)


def protected(m):
    return (architectural_state(m),fields(m.board.keypad),m.board.interrupts.snapshot(),
        m.read(SLOT,4),m.read(0,0x4F4),m.flash.snapshot(),m.pending,m.device_transaction,
        m.quanta,m.requested_instructions,m.instruction_entries,
        m.board.timers.elapsed_ticks,m.board.timers.epochs)


def latch(m,bits):
    k=m.board.keypad
    if bits==1:k.set_contact(0,0,True);assert k.read(STATUS,2)==2
    k.set_contact(0,0,bits!=1)
    if bits==3:k.set_contact(0,0,False)
    assert k.irq_latch==bits


def native_status(m):
    """Declared handler entry through its first real status LDRH only."""
    k=m.board.keypad;q=m.board.interrupts;armed=k.irq_armed
    q.mask|=1<<SOURCE
    for r,v in ((4,0x12345678),(5,0x22334455),(7,0x66778899),
                (10,0xDEADBEEF),(13,0x50000),(14,0x50001)):
        m.cpu.set_reg(r,v)
    saved=tuple(m.cpu.reg(r) for r in (4,5,7,14))
    m.cpu.branch(HANDLER);m.uc.reg_write(UC_ARM_REG_CPSR,0xB3)
    old_time=(m.board.timers.elapsed_ticks,m.board.timers.epochs)
    m.cpu.run(3)  # Original LDR literal, PUSH, and status LDRH.
    assert m.cpu.reg(15)==0x03B47E20
    assert m.cpu.reg(13)==0x4FFF0 and m.cpu.reg(10)==0xDEADBEEF
    assert m.read(0x4FFF0,16)==b''.join(v.to_bytes(4,'little') for v in saved)
    assert k.irq_armed is armed and k.irq_latch==0 and not q.causes&(1<<SOURCE)
    assert old_time==(m.board.timers.elapsed_ticks,m.board.timers.epochs)
    return m.cpu.reg(4)


@pytest.mark.parametrize('bits',(1,2,3))
def test_original_handler_ldrh_captures_and_consumes_one_virtual_snapshot(wired,bits):
    m=wired;latch(m,bits)
    assert native_status(m)==bits
    assert m.board.keypad.read(STATUS,2)==0x8000


@pytest.mark.parametrize('bits',(1,2,3))
def test_complete_original_handler_enqueues_only_the_native_scan_release_callbacks(wired,bits):
    m=wired;q=m.board.interrupts;k=m.board.keypad
    # Run the original double-buffer constructor as a separate declared entry.
    # Native IRQ19 delivery is inhibited; no queued worker or exception return
    # is substituted. The normal board clock permits the original delay loop.
    q.mask|=(1<<SOURCE)|(1<<19)
    m.uc.reg_write(UC_ARM_REG_CPSR,0xB3)
    m.cpu.set_reg(13,0x50000);m.cpu.set_reg(14,0x50001)
    m.cpu.branch(0x03B76B55);until(m,0x50000,budget=20,quantum=1000)
    buffer=m.u32(0x03166AD0)
    assert buffer==0x031667C8 and m.read(buffer,1)==b'\0'
    q.mask|=(1<<SOURCE)|(1<<19)
    latch(m,bits)
    before_ticks=m.board.timers.elapsed_ticks
    for r,v in ((4,0x12345678),(5,0x22334455),(7,0x66778899),
                (10,0xDEADBEEF),(13,0x50000),(14,0x50001)):
        m.cpu.set_reg(r,v)
    saved=tuple(m.cpu.reg(r) for r in (4,5,7,10,13,14))
    m.uc.reg_write(UC_ARM_REG_CPSR,0xB3);m.cpu.branch(HANDLER)
    until(m,0x50000,budget=30,quantum=1000)
    assert tuple(m.cpu.reg(r) for r in (4,5,7,10,13))==saved[:-1]
    # Original POP restores PC from saved LR; LR itself remains the last
    # BL return (E50 -> E55), not the incoming caller's saved value.
    assert (m.cpu.reg(15),m.cpu.reg(14))==(0x50000,0x03B47E55)
    expected=([0x03B47DD3] if bits&2 else [])+([0x03B47D7D] if bits&1 else [])
    assert m.read(buffer,1)==bytes((len(expected),))
    for i,callback in enumerate(expected):
        assert m.read(buffer+4+12*i,1)==b'\0'
        assert (m.u32(buffer+8+12*i),m.u32(buffer+12+12*i))==(callback,0)
    assert k.irq_latch==0 and not q.causes&(1<<SOURCE)
    assert q.causes&(1<<19) and q.mask&(1<<19)
    assert m.board.timers.elapsed_ticks>before_ticks


@pytest.mark.parametrize('cpsr',(0x33,0x1F),ids=('Thumb-SVC','ARM-System'))
def test_known_status_is_generic_bus_input_without_task_or_caller_admission(wired,cpsr):
    m=wired;k=m.board.keypad;k.set_contact(0,0,True)
    m.uc.reg_write(UC_ARM_REG_CPSR,cpsr)
    m.cpu.set_reg(10,0);m.cpu.set_reg(13,0x51000);m.cpu.set_reg(14,0x12345678)
    before=architectural_state(m)
    assert k.read(STATUS,2)==2 and architectural_state(m)==before
    assert k.read(STATUS,2)==0x8000 and architectural_state(m)==before


def test_masks_gates_and_controller_pending_reads_do_not_ack_the_latch(wired):
    m=wired;k=m.board.keypad;q=m.board.interrupts
    q.register_source(27,'declared-peer');q.set_source(27,True,owner='declared-peer')
    q.depth=3;k.set_contact(0,0,True)
    assert q.mask&(1<<SOURCE) and q.causes&(1<<SOURCE)
    assert q.read(0x060028A8,2)==0
    q.write(0x06002890,2,1<<SOURCE)
    assert q.read(0x060028A8,2)==1<<SOURCE and not q.eligible_irq(0x33)
    assert k.irq_latch==2 and k.read(STATUS,2)==2
    assert q.depth==3 and q.causes==1<<27


def test_install_unmask_and_idle_read_do_not_replay_preinstalled_contacts(controlled_library):
    m=controlled_library;k=m.board.keypad;q=m.board.interrupts
    k.set_contact(0,0,True)
    assert not k.irq_armed and k.irq_latch==0 and SOURCE not in q.owners
    install_wiring_original_tail(m)
    assert k.read(STATUS,2)==0x8000 and not k.irq_armed and not q.causes&(1<<SOURCE)
    k.set_contact(0,0,False)  # A new release edge, not a replayed press.
    assert k.irq_armed and k.read(STATUS,2)==1


@pytest.mark.parametrize('manual_first',(False,True))
def test_host_and_script_owners_only_emit_effective_last_contact_edges(wired,manual_first):
    k=wired.board.keypad
    if manual_first:k.set_contact(4,2,True)
    k.set_host_contact(4,2,True)
    assert k.read(STATUS,2)==2
    if manual_first:
        k.set_contact(4,2,False)  # Startup/script release while host remains held.
        assert k.contacts==[22] and k.read(STATUS,2)==0x8000
        k.release_host_contacts()
    else:
        k.set_contact(4,2,True)
        k.release_host_contacts()
        assert k.contacts==[22] and k.read(STATUS,2)==0x8000
        k.set_contact(4,2,False)
    assert k.contacts==[] and k.read(STATUS,2)==1


def test_multicontact_matrix_changes_are_owned_by_native_repeated_scanning(wired):
    k=wired.board.keypad
    k.set_contact(0,0,True);assert k.read(STATUS,2)==2
    k.set_contact(1,4,True);k.set_contact(0,0,False)
    assert k.contacts==[9] and k.read(STATUS,2)==0x8000
    k.write(DRIVE,2,0x0F);assert k.read(SENSE,2)==0x7D
    k.set_contact(1,4,False);assert k.read(STATUS,2)==1


def test_drive_reads_writes_and_repeated_contact_events_do_not_create_edges(wired):
    k=wired.board.keypad;k.set_contact(0,0,True);assert k.read(STATUS,2)==2
    for value in (0,0x1F,0xA51E):
        k.write(DRIVE,2,value);assert k.read(DRIVE,2)==value;k.read(SENSE,2)
    k.set_contact(0,0,True);k.set_host_contact(0,0,True);k.set_host_contact(0,0,True)
    assert k.irq_latch==0 and k.read(STATUS,2)==0x8000


@pytest.mark.parametrize('address,width',((STATUS,1),(STATUS,4),(float(STATUS),2),
    (STATUS,True),(STATUS,2.0)))
def test_invalid_status_width_or_alias_preserves_pending_edge(wired,address,width):
    m=wired;k=m.board.keypad;k.set_contact(0,0,True);before=protected(m)
    with pytest.raises(Trap):k.read(address,width)
    assert protected(m)==before


@pytest.mark.parametrize('address,width,value',((STATUS,2,3),(DRIVE,2,True),
    (float(DRIVE),2,0)))
def test_unknown_status_ack_and_invalid_drive_operands_preserve_the_pending_edge(
        wired,address,width,value):
    m=wired;k=m.board.keypad;k.set_contact(0,0,True);before=protected(m)
    with pytest.raises(Trap):k.write(address,width,value)
    assert protected(m)==before and k.irq_latch==2


@pytest.mark.parametrize('changed',('owner','cause','slot','handler-code','image','lease'))
def test_status_and_input_ownership_failures_never_clear_pending_cause(wired,changed):
    m=wired;k=m.board.keypad;q=m.board.interrupts;k.set_contact(0,0,True)
    if changed=='owner':q.owners[SOURCE]='foreign'
    elif changed=='cause':q.set_source(SOURCE,False,owner=OWNER)
    elif changed=='slot':m.w32(SLOT,HANDLER+2)
    elif changed=='handler-code':m.memory.write_code(HANDLER&~1,b'\0\0')
    elif changed=='image':
        image=m.firmware;raw=image.file_data[:-1]+bytes((image.file_data[-1]^1,))
        object.__setattr__(image,'data',raw);object.__setattr__(image,'file_data',raw)
    else:m.device_transaction=(m.board,STATUS,STATUS+2)
    before=protected(m)
    with pytest.raises(Trap):k.read(STATUS,2)
    assert protected(m)==before and k.irq_latch==2


@pytest.mark.parametrize('field,value',(('irq_armed',1),('irq_latch',True),
    ('irq_latch',4),('irq_armed',False)))
def test_typed_current_irq_state_cannot_be_reinterpreted_or_repaired(wired,field,value):
    m=wired;k=m.board.keypad;k.set_contact(0,0,True);setattr(k,field,value)
    before=protected(m)
    with pytest.raises(ValueError):k.validate_state()
    assert protected(m)==before


@pytest.mark.parametrize('boundary',('press','consumed','release'))
def test_pending_and_consumed_input_archives_restore_without_replay(wired,tmp_path,boundary):
    m=wired;k=m.board.keypad;k.set_contact(0,0,True)
    if boundary!='press':assert k.read(STATUS,2)==2
    if boundary=='release':k.set_contact(0,0,False)
    before=protected(m);path=tmp_path/(boundary+'.ppst');save_state(m,path)
    r=load_state(m,path)
    try:
        assert r is not m and protected(r)==before
        assert r.board.keypad is not k and r.board.keypad.contacts is not k.contacts
        expected={'press':2,'consumed':0x8000,'release':1}[boundary]
        assert r.board.keypad.read(STATUS,2)==expected
        assert r.board.keypad.read(STATUS,2)==0x8000
        assert protected(m)==before
    finally:dispose(r)
