"""Exact E0 unavailable transport; controlled boundaries are not native boot."""
from copy import deepcopy
import json
from types import SimpleNamespace
import zipfile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.serial_rx_error import BASE, DESCRIPTOR, CODE_SPANS
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401

STACK=0x29F4


def at(machine,pc,*,r5=None):
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)
    machine.cpu.set_reg(13,STACK)
    machine.cpu.set_reg(14,0x163E7 if pc==0x163EE else 0x16327)
    machine.cpu.set_reg(4,DESCRIPTOR)
    machine.cpu.set_reg(5,(STACK+0x41 if pc==0x16344 else 0 if pc==0x1635E
        else 1 if pc in (0x163BE,0x163DA,0x163EE) else DESCRIPTOR) if r5 is None else r5)
    machine.cpu.set_reg(6,BASE if pc in (0x163DA,0x163EE) else 1)
    machine.cpu.set_reg(7,1)
    machine.board.interrupts.depth=0 if pc in (0x16394,0x1639A) else 1
    machine.cpu.branch(pc|1)


@pytest.fixture
def e0(controlled_library):
    machine=controlled_library
    serial=machine.board.serial
    serial.initialized=True;serial.phase='idle'
    machine.board.requested_clock_mask=0x10
    machine.board.configuration.update({0x06002024:0x8A6A,0x060080AC:3})
    machine.write(STACK,bytes(0xA0))
    for offset,value in ((0xC,1),(0x10,1),(0x14,1),(0x18,STACK+0x40),(0x1C,1),(0x20,1),
            (0x34,0x03B4A5B3),(0x38,STACK+0x88),(0x3C,0x03B4A905),(0x4C,0x03B48D11)):
        machine.w32(STACK+offset,value)
    machine.write(STACK+0x40,b'\xE0\x22')
    machine.write(DESCRIPTOR,bytes(0x2C))
    for offset,value in ((0,STACK+4),(4,0x03BBA965),(8,0x03BBA983),(0xC,0x70001),
            (0x20,DESCRIPTOR),(0x24,0x8000)):
        machine.w32(DESCRIPTOR+offset,value)
    machine.w32(0x03168244,1)
    at(machine,0x1632A);machine.cpu.set_reg(0,0)
    return machine


def begin(machine):
    at(machine,0x1632A);machine.cpu.set_reg(0,0)
    machine.board.serial.write(BASE,2,0)


def queued(machine):
    begin(machine)
    machine.w32(STACK+0x18,STACK+0x41)
    at(machine,0x16344);machine.cpu.set_reg(3,0xE0)
    machine.board.serial.write(BASE+8,2,0xE0)
    at(machine,0x1635E)
    machine.board.serial.write(BASE+8,2,0)
    machine.w32(DESCRIPTOR+0x28,2)


def pending(machine):
    queued(machine)
    at(machine,0x16378);machine.cpu.set_reg(3,1)
    machine.board.serial.write(BASE,2,1)


def failed(machine):
    pending(machine);machine.board.serial.advance(1)
    at(machine,0x16394)
    assert machine.board.serial.read(BASE+4,2)==0x801


def drained(machine):
    failed(machine);at(machine,0x163BE)
    assert machine.board.serial.read(BASE+0x14,1)==0


def cleanup(machine):
    drained(machine)
    machine.board.configuration[0x060080AC]=0x8003
    machine.w32(DESCRIPTOR,0)
    at(machine,0x163EE);machine.cpu.set_reg(0,0x200)
    machine.board.serial.write(BASE,2,0x200)


def protected(machine):
    return (export_context(machine.cpu.save(),machine.cpu),machine.read(STACK,0xA0),
        machine.read(DESCRIPTOR,0x2C),deepcopy(machine.board.serial.summary()),machine.flash.snapshot())


def test_e0_event_breaks_native_wait_without_a_reply_or_result_write(e0):
    machine=e0;serial=machine.board.serial
    before=machine.read(STACK,0xA0),machine.read(DESCRIPTOR,0x2C)
    pending(machine)
    at(machine,0x16394)
    assert serial.read(BASE+4,2)==0 and serial.receive_error.phase=='busy'
    serial.advance(0)
    assert serial.read(BASE+4,2)==0
    serial.validate_state()
    serial.advance(1)
    assert serial.read(BASE+4,2)==0x801
    at(machine,0x163BE)
    assert serial.read(BASE+0x14,1)==0
    at(machine,0x163DA)
    assert serial.read(BASE+4,2)==0x800
    assert machine.read(STACK+0x40,2)==b'\xE0\x22' and machine.read(STACK+0x88,1)==b'\0'
    assert serial.transfer_count==serial.total_bytes==0 and serial.tx_queue==serial.rx_tokens==[]
    assert serial.receive_error.rx_tokens==[]
    serial.validate_state()
    # Only the fixture's two native metadata stores differ from the entry frame.
    assert machine.read(STACK,0x18)==before[0][:0x18]
    assert machine.read(DESCRIPTOR,0x28)==before[1][:0x28]


def test_original_cleanup_retires_error_without_publishing_rx_success(e0):
    cleanup(e0);serial=e0.board.serial;error=serial.receive_error
    assert error.phase=='idle' and error.owner is error.pending is None
    assert error.tx_bytes==error.rx_tokens==[]
    assert (error.attempt_count,error.error_count,error.cleanup_count)==(1,1,1)
    assert error.history[-1]['discarded'] and error.history[-1]['cleanup_ticks']==1
    assert serial.transfer_count==serial.total_bytes==0
    serial.validate_state()


@pytest.mark.parametrize('pc,address,width,write,value',(
    (0x1632A,BASE,1,True,0),(0x1632A,BASE,4,True,0),
    (0x16344,BASE+8,1,True,0xE0),(0x16332,BASE+4,1,False,0),
    (0x16330,BASE+0x14,2,False,0),(0x163D0,BASE+0x14,1,False,0),
    (0x16334,BASE+4,2,False,0),(0x03B75548,BASE+0x14,1,False,0)))
def test_unproved_widths_receive_payload_and_callers_remain_strict(e0,pc,address,width,write,value):
    begin(e0);at(e0,pc);before=protected(e0)
    with pytest.raises(Trap):
        if write:e0.board.serial.write(address,width,value)
        else:e0.board.serial.read(address,width)
    assert protected(e0)==before


@pytest.mark.parametrize('changed',('mode','state','lifetime','clock','callback','flags','control',
    'descriptor-owner','global-owner','handle','stack','saved-count','saved-return','parent-return',
    'platform-return','output-pointer','output-byte','request','pin','route','copied-code','literal','bridge','gate'))
def test_exact_platform_e0_ownership_guards_fail_before_start(e0,changed):
    machine=e0
    if changed=='mode':machine.uc.reg_write(UC_ARM_REG_CPSR,0x32)
    elif changed=='state':machine.uc.reg_write(UC_ARM_REG_CPSR,0x13)
    elif changed=='lifetime':machine.remapped=False
    elif changed=='clock':machine.board.requested_clock_mask=0
    elif changed=='callback':machine.w32(DESCRIPTOR+4,0x03BBA967)
    elif changed=='flags':machine.write(DESCRIPTOR+0xE,b'\x03')
    elif changed=='control':machine.write(DESCRIPTOR+0xC,b'\x02\0')
    elif changed=='descriptor-owner':machine.w32(DESCRIPTOR,STACK)
    elif changed=='global-owner':machine.w32(DESCRIPTOR+0x20,0)
    elif changed=='handle':machine.w32(0x03168244,2)
    elif changed=='stack':machine.cpu.set_reg(13,STACK+4)
    elif changed=='saved-count':machine.w32(STACK+0x20,0)
    elif changed=='saved-return':machine.w32(STACK+0x34,0x03B4A5B5)
    elif changed=='parent-return':machine.w32(STACK+0x3C,0x03B4A655)
    elif changed=='platform-return':machine.w32(STACK+0x4C,0x03B499F1)
    elif changed=='output-pointer':machine.w32(STACK+0x38,STACK+0x89)
    elif changed=='output-byte':machine.write(STACK+0x88,b'\x01')
    elif changed=='request':machine.write(STACK+0x40,b'\xF0')
    elif changed=='pin':machine.board.configuration[0x060080AC]=0x8003
    elif changed=='route':machine.board.configuration[0x06002024]=0
    elif changed=='gate':machine.board.interrupts.depth=0
    else:
        address={'copied-code':0x1632A,'literal':0x03B4A66C,'bridge':0x03B6B1BC}[changed]
        machine.memory.write_code(address,bytes([machine.read(address,1)[0]^1]))
    before=protected(machine)
    with pytest.raises(Trap,match='serial error'):machine.board.serial.write(BASE,2,0)
    assert protected(machine)==before


@pytest.mark.parametrize('pc',(0x163BE,0x163DA,0x163EE))
def test_native_remaining_rx_must_stay_one_even_after_error(e0,pc):
    if pc==0x163BE:failed(e0)
    else:drained(e0)
    if pc==0x163EE:
        e0.w32(DESCRIPTOR,0);e0.board.configuration[0x060080AC]=0x8003
    at(e0,pc,r5=0);e0.cpu.set_reg(0,0x200)
    before=protected(e0)
    with pytest.raises(Trap,match='count registers'):
        if pc==0x163EE:e0.board.serial.write(BASE,2,0x200)
        else:e0.board.serial.read(BASE+0x14 if pc==0x163BE else BASE+4,1 if pc==0x163BE else 2)
    assert protected(e0)==before


@pytest.mark.parametrize('pc',(0x16342,0x16344))
def test_snapshot_accepts_only_exact_native_pre_tx_pointer_advance(e0,tmp_path,pc):
    begin(e0);e0.w32(STACK+0x18,STACK+0x41)
    at(e0,pc,r5=STACK+0x41);e0.cpu.set_reg(3,STACK+0x40 if pc==0x16342 else 0xE0)
    e0.board.serial.validate_state()
    path=tmp_path/'pre-tx.ppst';save_state(e0,path)
    restored=load_state(e0,path)
    assert protected(restored)==protected(e0)
    restored.cpu.set_reg(3,0xE0);restored.cpu.branch(0x16345)
    restored.board.serial.write(BASE+8,2,0xE0)
    assert restored.board.serial.receive_error.tx_bytes==[0xE0]


@pytest.mark.parametrize('point',('queue','pending','error','drained','pin-retired','descriptor-retired','cleaned'))
def test_error_state_roundtrip_and_reset_preserve_no_response_contract(e0,tmp_path,point):
    machine=e0
    if point=='queue':queued(machine)
    elif point=='pending':pending(machine)
    elif point=='error':failed(machine)
    elif point in ('drained','pin-retired','descriptor-retired'):drained(machine)
    else:cleanup(machine)
    if point in ('pin-retired','descriptor-retired'):
        machine.board.configuration[0x060080AC]=0x8003
    if point=='descriptor-retired':machine.w32(DESCRIPTOR,0)
    path=tmp_path/f'{point}.ppst';save_state(machine,path)
    before=protected(machine);restored=load_state(machine,path)
    assert protected(restored)==before
    error=restored.board.serial.receive_error
    assert error.machine is restored and error.transport is restored.board.serial
    if point=='pending':
        restored.board.serial.advance(1)
        assert error.phase=='error' and error.rx_tokens==[None]
    reset=restored.reset()
    assert reset.board.serial.receive_error.phase=='idle'
    assert reset.board.serial.receive_error.attempt_count==0
    assert reset.board.serial.receive_error.pending is None
    assert protected(machine)==before and not reset.flash.path.exists()


@pytest.mark.parametrize('changed',('bool-byte','token','phase','count','pending-overdue','pending-epoch',
    'history-chronology','history-future','remaining','owner','reply','clock','queue'))
def test_impossible_pending_or_error_state_rejected(e0,changed):
    pending(e0);serial=e0.board.serial;error=serial.receive_error
    if changed.startswith('history'):
        serial.advance(1)
        error.history[-1]['started_ticks' if changed=='history-chronology' else 'error_epoch']=2
    elif changed=='bool-byte':error.tx_bytes=[0xE0,False]
    elif changed=='token':error.rx_tokens=[0x55]
    elif changed=='phase':error.phase='error'
    elif changed=='count':error.attempt_count=0
    elif changed=='pending-overdue':serial.elapsed_ticks+=1
    elif changed=='pending-epoch':serial.epochs=1;serial.elapsed_ticks=1
    elif changed=='remaining':error.pending['remaining_ticks']=0
    elif changed=='owner':error.owner['output']+=1
    elif changed=='reply':e0.write(STACK+0x41,b'\x23')
    elif changed=='clock':e0.board.requested_clock_mask=0
    else:error.tx_bytes=[0xE0]
    with pytest.raises(ValueError):serial.validate_state()


@pytest.mark.parametrize('changed',('clock','bytes','token','observed'))
def test_causal_event_rejects_unowned_pending_transfer(e0,changed):
    pending(e0);serial=e0.board.serial;error=serial.receive_error
    if changed=='clock':e0.board.requested_clock_mask=0
    elif changed=='bytes':error.tx_bytes=[0xF0,0]
    elif changed=='token':error.rx_tokens=[None]
    else:error.error_observed=True
    with pytest.raises(Trap):serial.advance(1)
    assert error.error_count==0 and error.pending is not None and not error.history


@pytest.mark.parametrize('replacement',('canonical-both','fake-lying-hash','mutable'))
def test_actual_raw_identity_not_claimed_digest_guards_rx_error(e0,replacement):
    begin(e0);original=e0.firmware
    if replacement=='canonical-both':
        raw=bytes(bytearray(original.file_data));object.__setattr__(original,'data',raw);object.__setattr__(original,'file_data',raw)
    else:
        raw=bytearray(original.file_data);raw[0]^=1
        e0.firmware=SimpleNamespace(data=raw if replacement=='mutable' else bytes(raw),
            file_data=raw if replacement=='mutable' else bytes(raw),sha256=original.sha256)
    at(e0,0x16332)
    with pytest.raises(Trap,match='image|backing'):e0.board.serial.read(BASE+4,2)


def test_foreign_error_policy_rejected_before_construct_or_live_effects(e0,tmp_path,monkeypatch):
    import ot756.serial_rx_error as module
    pending(e0);path=tmp_path/'policy.ppst';save_state(e0,path)
    monkeypatch.setattr(module,'POLICY',module.POLICY+'-foreign')
    before=protected(e0)
    def forbidden(*args,**kwargs):pytest.fail('incompatible policy constructed a replacement session')
    monkeypatch.setattr('ot756.state.construct',forbidden)
    with pytest.raises(ValueError,match='different device'):load_state(e0,path)
    assert protected(e0)==before


@pytest.mark.parametrize('corruption',('bool-byte','foreign-owner','unknown-token','overdue'))
def test_bad_error_archives_reject_before_live_changes(e0,tmp_path,corruption):
    pending(e0);path=tmp_path/'good.ppst';save_state(e0,path)
    with zipfile.ZipFile(path) as archive:members={name:archive.read(name) for name in archive.namelist()}
    manifest=json.loads(members['manifest.json']);nodes=manifest['graph']['nodes']
    error=next(node for node in nodes if node.get('cls')=='ot756.serial_rx_error.ReceiveError')
    if corruption=='bool-byte':nodes[error['attrs']['tx_bytes']['ref']]['items'][1]=False
    elif corruption=='unknown-token':nodes[error['attrs']['rx_tokens']['ref']]['items']=[0x55]
    elif corruption=='foreign-owner':error['attrs']['transport']=error['attrs']['machine']
    else:
        parent=next(node for node in nodes if node.get('cls')=='ot756.serial_fifo.SerialFIFO')
        parent['attrs']['elapsed_ticks']=1;parent['attrs']['epochs']=1
    members['manifest.json']=json.dumps(manifest).encode();bad=tmp_path/'bad.ppst'
    with zipfile.ZipFile(bad,'w') as archive:
        for name,data in members.items():archive.writestr(name,data)
    before=protected(e0)
    with pytest.raises(ValueError):load_state(e0,bad)
    assert protected(e0)==before


def test_original_e0_routine_uses_delayed_error_and_native_cleanup(firmware,tmp_path):
    """Original reset to LCD, followed by a manual E0 entry with native heap intact."""
    # This controlled fallback chain owns the legacy finite serial endpoints.
    machine=OT756Machine(firmware,OT756Profile(virtual_full_battery=False, startup_latch=16,hold_startup_contact=True,
        counter_ticks_per_opportunity=32),output=tmp_path/'native-e0',fresh=True,stop_at='LCD_STARTUP_FRAME')
    assert machine.run(10000)=='LCD_STARTUP_FRAME'
    serial=machine.board.serial
    assert serial.phase=='idle' and serial.initialized
    old=(serial.transfer_count,serial.total_bytes,deepcopy(serial.history),machine.flash.snapshot())
    platform_sp=0x3A000
    machine.write(platform_sp-0x50,bytes(0xA0))
    machine.write(platform_sp+0x38,b'\xFF')
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)
    machine.cpu.set_reg(0,platform_sp+0x38);machine.cpu.set_reg(3,0x44332211)
    machine.cpu.set_reg(13,platform_sp);machine.cpu.set_reg(14,0x03B48D11)
    machine.cpu.branch(0x03B4A8EF)
    events=[]
    def observe(uc,address,width,data):
        if address in (0x03B4A5B2,0x03B4A904,0x03B48D10):
            events.append((address,machine.cpu.reg(0)))
        if address==0x03B48D10:
            machine.pending=('stop','CONTROLLED_E0_RETURN');uc.emu_stop()
    hook=machine.uc.hook_add(UC_HOOK_CODE,observe)
    assert machine.run(1000,quantum=100)=='CONTROLLED_E0_RETURN'
    machine.uc.hook_del(hook)
    assert events==[(0x03B4A5B2,0),(0x03B4A904,0),(0x03B48D10,0)]
    assert machine.read(platform_sp+0x38,1)==b'\0'
    assert machine.read(platform_sp-0x10,2)==b'\xE0\x22'
    assert machine.u32(DESCRIPTOR)==machine.u32(DESCRIPTOR+0x20)==0
    assert machine.board.configuration[0x060080AC]==0x8003
    assert not machine.board.requested_clock_mask&0x10
    assert (serial.transfer_count,serial.total_bytes,serial.history)==old[:3]
    current_nor=machine.flash.snapshot()
    assert current_nor['elapsed_ticks']>old[3]['elapsed_ticks']
    assert {key:value for key,value in current_nor.items() if key!='elapsed_ticks'} == {
        key:value for key,value in old[3].items() if key!='elapsed_ticks'}
    assert serial.receive_error.phase=='idle' and serial.receive_error.cleanup_count==1
    assert serial.receive_error.history[-1]['discarded']
    serial.validate_state()
