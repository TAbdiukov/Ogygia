"""Only the initial F0 following completed E0; no peer byte is supplied."""
from copy import deepcopy
import json
import zipfile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.serial_rx_error import BASE, DESCRIPTOR
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_serial_rx_error import e0, cleanup as cleanup_e0  # noqa: F401

STACK=0x29D4


def at(machine,pc):
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)
    for register,value in ((13,STACK),(14,0x163E7 if pc==0x163EE else 0x16327),
            (4,DESCRIPTOR),(5,STACK+0x39 if pc==0x16344 else 0 if pc==0x1635E
                else 1 if pc in (0x163BE,0x163DA,0x163EE) else DESCRIPTOR),
            (6,BASE if pc in (0x163DA,0x163EE) else 1),(7,1)):
        machine.cpu.set_reg(register,value)
    machine.board.interrupts.depth=0 if pc in (0x16394,0x1639A) else 1
    machine.cpu.branch(pc|1)


@pytest.fixture
def f0(e0):
    """Synthetic live frame after a real endpoint E0 completion, not boot."""
    machine=e0;cleanup_e0(machine)
    machine.write(STACK,bytes(0xC0))
    for offset,value in ((0xC,1),(0x10,1),(0x14,1),(0x18,STACK+0x38),(0x1C,1),
            (0x20,1),(0x24,STACK+0x50),(0x34,0x03B4A5EB),(0x44,0x03B4A661),
            (0x4C,0x03B395D3),(0x54,0x03B47CFB),(0x58,0x12),(0x6C,0x03B48D33)):
        machine.w32(STACK+offset,value)
    machine.write(STACK+0x38,b'\xF0\x22')
    machine.w32(DESCRIPTOR,STACK+4);machine.w32(DESCRIPTOR+0x28,0)
    machine.board.configuration[0x060080AC]=3
    at(machine,0x1632A);machine.cpu.set_reg(0,0)
    return machine


def begin(machine):
    at(machine,0x1632A);machine.cpu.set_reg(0,0)
    machine.board.serial.write(BASE,2,0)


def pending(machine):
    begin(machine);machine.w32(STACK+0x18,STACK+0x39)
    at(machine,0x16344);machine.cpu.set_reg(3,0xF0)
    machine.board.serial.write(BASE+8,2,0xF0)
    at(machine,0x1635E);machine.board.serial.write(BASE+8,2,0)
    machine.w32(DESCRIPTOR+0x28,2)
    at(machine,0x16378);machine.cpu.set_reg(3,1)
    machine.board.serial.write(BASE,2,1)


def failed(machine):
    pending(machine);machine.board.serial.advance(1);at(machine,0x16394)
    assert machine.board.serial.read(BASE+4,2)==0x801


def drained(machine):
    failed(machine);at(machine,0x163BE)
    assert machine.board.serial.read(BASE+0x14,1)==0


def cleanup(machine):
    drained(machine);machine.w32(DESCRIPTOR,0)
    machine.board.configuration[0x060080AC]=0x8003
    at(machine,0x163EE);machine.cpu.set_reg(0,0x200)
    machine.board.serial.write(BASE,2,0x200)


def protected(machine):
    return (export_context(machine.cpu.save(),machine.cpu),machine.read(STACK,0xC0),
        machine.read(DESCRIPTOR,0x2C),deepcopy(machine.board.serial.summary()),
        machine.read(0x031629D5,1),machine.flash.snapshot())


def test_initial_f0_error_is_causal_and_does_not_write_output_or_native_global(f0):
    serial=f0.board.serial;error=serial.receive_error
    before=f0.read(STACK+0x38,2),f0.read(STACK+0x50,4),f0.read(0x031629D5,1)
    pending(f0);at(f0,0x16394)
    assert serial.read(BASE+4,2)==0
    serial.advance(0);assert serial.read(BASE+4,2)==0
    serial.advance(1);assert serial.read(BASE+4,2)==0x801
    assert error.owner['request']==0xF0 and error.owner['predecessor']==error.history[0]
    assert error.owner['predecessor']['sp']==STACK+0x20
    at(f0,0x163BE);assert serial.read(BASE+0x14,1)==0
    at(f0,0x163DA);assert serial.read(BASE+4,2)==0x800
    assert (f0.read(STACK+0x38,2),f0.read(STACK+0x50,4),f0.read(0x031629D5,1))==before
    assert error.history[-1]['request']==0xF0 and error.rx_tokens==[]
    serial.validate_state()


@pytest.mark.parametrize('changed',('no-predecessor','unfinished','wrong-predecessor-stack',
    'old-token','saved-output','caller','consumer','platform','outer-byte','output-word','e0-output',
    'request-ea','count','frame','code','literal','platform-literal'))
def test_f0_exact_route_and_predecessor_required_before_guest_changes(f0,changed):
    error=f0.board.serial.receive_error
    if changed=='no-predecessor':
        error.attempt_count=error.error_count=error.cleanup_count=0;error.history.clear()
    elif changed=='unfinished':error.history[0]['cleanup_ticks']=None
    elif changed=='wrong-predecessor-stack':error.history[0]['sp']+=4
    elif changed=='old-token':f0.board.serial.rx_tokens=[None]
    elif changed=='saved-output':f0.w32(STACK+0x24,STACK+0x54)
    elif changed=='caller':f0.w32(STACK+0x44,0x03B4A663)
    elif changed=='consumer':f0.w32(STACK+0x54,0x03B47CFD)
    elif changed=='platform':f0.w32(STACK+0x6C,0x03B48D25)
    elif changed=='outer-byte':f0.w32(STACK+0x58,0)
    elif changed=='output-word':f0.w32(STACK+0x50,0x100)
    elif changed=='e0-output':f0.write(STACK+0xA8,b'\x01')
    elif changed=='request-ea':f0.write(STACK+0x38,b'\xEA')
    elif changed=='count':f0.w32(STACK+0x20,2)
    elif changed=='frame':f0.cpu.set_reg(13,0x5FF60)
    else:
        address={'code':0x03B4A652,'literal':0x03B39670,'platform-literal':0x03B48E6C}[changed]
        f0.memory.write_code(address,bytes([f0.read(address,1)[0]^1]))
    before=protected(f0)
    with pytest.raises(Trap):f0.board.serial.write(BASE,2,0)
    assert protected(f0)==before


@pytest.mark.parametrize('point',('queue','pre-tx','pending','error','drained','descriptor-retired','cleaned'))
def test_f0_state_retains_predecessor_without_revalidating_overwritten_e0_frame(f0,tmp_path,monkeypatch,point):
    if point in ('queue','pre-tx'):begin(f0)
    elif point=='pending':pending(f0)
    elif point=='error':failed(f0)
    elif point in ('drained','descriptor-retired'):drained(f0)
    else:cleanup(f0)
    if point=='pre-tx':
        f0.w32(STACK+0x18,STACK+0x39);at(f0,0x16344);f0.cpu.set_reg(3,0xF0)
    if point=='descriptor-retired':
        f0.w32(DESCRIPTOR,0);f0.board.configuration[0x060080AC]=0x8003
    # F0 has overwritten the previous transport's saved return with its own.
    assert f0.u32(STACK+0x20+0x34)==0x03B47CFB
    original_read=f0.read
    def checked_read(address,size):
        assert (address,size)!=(STACK+0x20,0xA0), 'retired E0 frame must not be revalidated'
        return original_read(address,size)
    with monkeypatch.context() as patch:
        patch.setattr(f0,'read',checked_read);f0.board.serial.validate_state()
    path=tmp_path/f'{point}.ppst';save_state(f0,path)
    before=protected(f0);restored=load_state(f0,path)
    assert protected(restored)==before
    error=restored.board.serial.receive_error
    if point!='cleaned':assert error.owner['predecessor']==error.history[0]
    if point=='pending':
        restored.board.serial.advance(1)
        assert error.phase=='error' and error.rx_tokens==[None]
    reset=restored.reset()
    assert reset.board.serial.receive_error.attempt_count==0
    assert reset.board.serial.receive_error.pending is None
    assert protected(f0)==before and not reset.flash.path.exists()


@pytest.mark.parametrize('changed',('predecessor-owner','predecessor-history','request-tag',
    'predecessor-output','predecessor-time','missing-proof','wrong-stack','float-request','float-queued','float-history-queued','float-buffer'))
def test_f0_malformed_active_state_rejected(f0,changed):
    pending(f0);error=f0.board.serial.receive_error
    if changed=='predecessor-owner':error.owner['predecessor']['sp']+=4
    elif changed=='predecessor-history':error.history[0]['discarded']=False
    elif changed=='request-tag':error.owner['request']=0xE0
    elif changed=='predecessor-output':error.owner['predecessor']['request']=0xF0
    elif changed=='predecessor-time':error.owner['predecessor']['cleanup_ticks']+=1
    elif changed=='missing-proof':error.owner['predecessor']=None
    elif changed=='float-request':error.owner['predecessor']['request']=224.0
    elif changed=='float-queued':error.owner['predecessor']['queued']=2.0
    elif changed=='float-history-queued':error.history[0]['queued']=2.0
    elif changed=='float-buffer':error.owner['buffer']=float(error.owner['buffer'])
    else:error.owner['sp']+=4
    with pytest.raises(ValueError):f0.board.serial.validate_state()


@pytest.mark.parametrize('corruption',('predecessor','request','history','policy','float-proof'))
def test_f0_archive_rejects_foreign_lineage_before_live_changes(f0,tmp_path,corruption):
    pending(f0);path=tmp_path/'valid.ppst';save_state(f0,path)
    with zipfile.ZipFile(path) as archive:members={name:archive.read(name) for name in archive.namelist()}
    manifest=json.loads(members['manifest.json']);nodes=manifest['graph']['nodes']
    error=next(node for node in nodes if node.get('cls')=='ot756.serial_rx_error.ReceiveError')
    owner=nodes[error['attrs']['owner']['ref']]
    def item(node,key,value):next(pair for pair in node['items'] if pair[0]==key)[1]=value
    if corruption=='policy':manifest['identity']['configuration_sha256']='0'*64
    elif corruption=='request':item(owner,'request',0xE0)
    elif corruption in ('predecessor','float-proof'):
        ref=next(value for key,value in owner['items'] if key=='predecessor')
        item(nodes[ref['ref']],'sp' if corruption=='predecessor' else 'request',STACK+0x24 if corruption=='predecessor' else 224.0)
    else:
        history=nodes[error['attrs']['history']['ref']]
        record=nodes[history['items'][0]['ref']];item(record,'cleanup_epoch',0)
    members['manifest.json']=json.dumps(manifest).encode();bad=tmp_path/'bad.ppst'
    with zipfile.ZipFile(bad,'w') as archive:
        for name,data in members.items():archive.writestr(name,data)
    before=protected(f0)
    with pytest.raises(ValueError):load_state(f0,bad)
    assert protected(f0)==before


def test_f0_cannot_repeat_or_turn_into_unbounded_ea_policy(f0):
    cleanup(f0);error=f0.board.serial.receive_error
    f0.w32(DESCRIPTOR,STACK+4);f0.board.configuration[0x060080AC]=3
    f0.w32(STACK+0x18,STACK+0x38);at(f0,0x1632A);f0.cpu.set_reg(0,0)
    before=protected(f0)
    with pytest.raises(Trap,match='only initial F0'):f0.board.serial.write(BASE,2,0)
    assert protected(f0)==before and error.cleanup_count==2


def test_original_f0_consumer_sets_native_flag_after_exact_error_and_cleanup(firmware,tmp_path):
    """Real reset prefix, then explicitly manual E0 and F0 caller entries."""
    # This controlled fallback chain owns the legacy finite serial endpoints.
    machine=OT756Machine(firmware,OT756Profile(virtual_full_battery=False, startup_latch=16,hold_startup_contact=True,
        counter_ticks_per_opportunity=32),output=tmp_path/'native-f0',fresh=True,stop_at='LCD_STARTUP_FRAME')
    assert machine.run(10000)=='LCD_STARTUP_FRAME'
    serial=machine.board.serial
    before_tx=serial.transfer_count,serial.total_bytes,deepcopy(serial.history)
    before_nor=machine.flash.snapshot()
    platform_sp=0x3A000
    machine.write(platform_sp-0x70,bytes(0xC0))
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)
    for register,value in ((0,platform_sp+0x38),(3,0x44332211),(13,platform_sp),(14,0x03B48D11)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(0x03B4A8EF)
    events=[]
    def observe(uc,address,width,data):
        if address in (0x03B4A5EA,0x03B4A660,0x03B395D2,0x03B395EE,0x03B395F0,0x03B47CFA):
            events.append(dict(pc=address,r0=machine.cpu.reg(0),r1=machine.cpu.reg(1),
                r2=machine.cpu.reg(2),native_flag=machine.read(0x031629D5,1)[0]))
        if address in (0x03B48D10,0x03B47CFA):
            machine.pending=('stop','CONTROLLED_QUERY_RETURN');uc.emu_stop()
    hook=machine.uc.hook_add(UC_HOOK_CODE,observe)
    assert machine.run(1000,quantum=100)=='CONTROLLED_QUERY_RETURN'
    assert serial.receive_error.cleanup_count==1 and serial.receive_error.history[0]['request']==0xE0
    # The native E0 output remains in the shared platform caller frame.
    assert machine.read(platform_sp+0x38,1)==b'\0'
    for register,value in ((0,0),(1,0x12),(13,platform_sp),(14,0x03B48D33)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(0x03B47CF1)
    assert machine.run(1000,quantum=100)=='CONTROLLED_QUERY_RETURN'
    machine.uc.hook_del(hook)
    assert [e['pc'] for e in events]==[0x03B4A5EA,0x03B4A660,0x03B395D2,0x03B395EE,0x03B395F0,0x03B47CFA]
    assert all(e['r0']==0 for e in events)
    assert events[3]['r1']==0x031629D5 and events[3]['r2']==1 and events[4]['native_flag']==1
    assert machine.read(platform_sp-0x20,4)==bytes(4)
    assert machine.read(platform_sp-0x38,2)==b'\xF0\x22'
    assert machine.u32(DESCRIPTOR)==machine.u32(DESCRIPTOR+0x20)==0
    assert machine.board.configuration[0x060080AC]==0x8003 and not machine.board.requested_clock_mask&0x10
    assert (serial.transfer_count,serial.total_bytes,serial.history)==before_tx
    current_nor=machine.flash.snapshot()
    assert current_nor['elapsed_ticks']>before_nor['elapsed_ticks']
    assert {k:v for k,v in current_nor.items() if k!='elapsed_ticks'}=={k:v for k,v in before_nor.items() if k!='elapsed_ticks'}
    assert serial.receive_error.cleanup_count==2 and serial.receive_error.history[-1]['request']==0xF0
    assert serial.receive_error.history[-1]['predecessor']==serial.receive_error.history[0]
    serial.validate_state()
