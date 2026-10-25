"""Finite EA failure routes; synthetic frames and manual native entries are not boot."""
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
from test_ot756_serial_rx_error import e0  # noqa: F401
from test_ot756_serial_f0_error import f0, cleanup as cleanup_f0  # noqa: F401


def platform(machine):
    return machine.board.serial.receive_error.history[0]['sp']+0x50


def at(machine,pc):
    sp=machine.cpu.reg(13)
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)
    for register,value in ((14,0x163E7 if pc==0x163EE else 0x16327),(4,DESCRIPTOR),
            (5,sp+0x41 if pc==0x16344 else 0 if pc==0x1635E
             else 1 if pc in (0x163BE,0x163DA,0x163EE) else DESCRIPTOR),
            (6,BASE if pc in (0x163DA,0x163EE) else 1),(7,1)):
        machine.cpu.set_reg(register,value)
    machine.board.interrupts.depth=0 if pc in (0x16394,0x1639A) else 1
    machine.cpu.branch(pc|1)


def transmit(machine,*,later=False,complete=True):
    """Arrange a TX fixture and execute endpoint queue/completion/cleanup, not guest code."""
    serial=machine.board.serial;sp=platform(machine)-0x58
    source=0x0315F57B if later else 0x0315F577
    data=b'\xCE\xE0' if later else b'\xC6\x1C'
    machine.write(sp,bytes(0x30));machine.write(source,data)
    machine.w32(sp,source);machine.w32(sp+8,2)
    machine.w32(DESCRIPTOR,sp);machine.w32(DESCRIPTOR+0x20,DESCRIPTOR)
    machine.board.requested_clock_mask|=0x10
    machine.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)
    for register,value in ((4,DESCRIPTOR),(6,DESCRIPTOR),(7,0x060028C0),(13,sp)):
        machine.cpu.set_reg(register,value)
    machine.cpu.branch(0x16481);serial.write(BASE,2,0)
    for index,value in enumerate(data):
        machine.w32(sp+0x14,source+index+1)
        machine.cpu.branch(0x1649F);serial.write(BASE+8,2,value)
    machine.cpu.branch(0x164B5);serial.write(BASE,2,1)
    if not complete:return
    serial.advance(1)
    machine.w32(DESCRIPTOR,0)
    machine.cpu.branch(0x16505);serial.write(BASE,2,0x200)


def arrange(machine,ordinal):
    p=platform(machine);loop=ordinal<10;sp=p-(0x78 if loop else 0x68)
    machine.write(sp,bytes(0xC8 if loop else 0xB8))
    values=((0xC,1),(0x10,1),(0x14,1),(0x18,sp+0x40),(0x1C,1),(0x20,1),
            (0x24,1),(0x34,0x03B4A5B3),(0x38,sp+(0x54 if loop else 0x50)),
            (0x3C,0x03B4ABA5),(0x44,10-ordinal if loop else 1),
            (0x4C,0x03B39583 if loop else 0x03B47D25 if ordinal==10 else 0x03B47D2B))
    for offset,value in values:machine.w32(sp+offset,value)
    for offset,value in (((0x54,0x0315F460),(0x5C,0x03B47D19),(0x60,0x12),(0x74,0x03B48D33))
                         if loop else ((0x50,0x12),(0x64,0x03B48D33))):
        machine.w32(sp+offset,value)
    machine.write(sp+0x40,b'\xEA\xF4')
    machine.w32(DESCRIPTOR,sp+4);machine.w32(DESCRIPTOR+0x20,DESCRIPTOR)
    machine.w32(DESCRIPTOR+0x24,0x8000);machine.w32(DESCRIPTOR+0x28,0)
    machine.board.configuration[0x060080AC]=3
    machine.cpu.set_reg(13,sp);at(machine,0x1632A);machine.cpu.set_reg(0,0)


@pytest.fixture
def ea(f0):
    cleanup_f0(f0);transmit(f0);arrange(f0,0)
    return f0


def begin(machine):
    at(machine,0x1632A);machine.cpu.set_reg(0,0);machine.board.serial.write(BASE,2,0)


def pending(machine):
    begin(machine);sp=machine.cpu.reg(13);machine.w32(sp+0x18,sp+0x41)
    at(machine,0x16344);machine.cpu.set_reg(3,0xEA);machine.board.serial.write(BASE+8,2,0xEA)
    at(machine,0x1635E);machine.board.serial.write(BASE+8,2,0)
    machine.w32(DESCRIPTOR+0x28,2)
    at(machine,0x16378);machine.cpu.set_reg(3,1);machine.board.serial.write(BASE,2,1)


def failed(machine):
    pending(machine);machine.board.serial.advance(1);at(machine,0x16394)
    assert machine.board.serial.read(BASE+4,2)==0x801


def drained(machine):
    failed(machine);at(machine,0x163BE);assert machine.board.serial.read(BASE+0x14,1)==0


def cleanup(machine):
    drained(machine);machine.w32(DESCRIPTOR,0);machine.board.configuration[0x060080AC]=0x8003
    at(machine,0x163EE);machine.cpu.set_reg(0,0x200);machine.board.serial.write(BASE,2,0x200)


def reach(machine,ordinal):
    for index in range(ordinal):
        if index==10:transmit(machine,later=True)
        arrange(machine,index);cleanup(machine)
    if ordinal==10:transmit(machine,later=True)
    arrange(machine,ordinal)


def protected(machine):
    return (export_context(machine.cpu.save(),machine.cpu),machine.read(platform(machine)-0x78,0xC8),
        machine.read(DESCRIPTOR,0x2C),deepcopy(machine.board.serial.summary()),machine.flash.snapshot())


def test_twelve_exact_ea_errors_preserve_native_outputs_and_are_finite(ea):
    serial=ea.board.serial;error=serial.receive_error
    for ordinal in range(12):
        if ordinal==10:transmit(ea,later=True)
        arrange(ea,ordinal);sp=ea.cpu.reg(13)
        output=sp+(0x54 if ordinal<10 else 0x50)
        before=ea.read(output,4),ea.read(sp+0x40,2)
        cleanup(ea)
        assert (ea.read(output,4),ea.read(sp+0x40,2))==before
        h=error.history[-1]
        assert h['ordinal']==ordinal and h['platform_sp']==platform(ea)
        assert h['route']==('ea-loop' if ordinal<10 else 'ea-later-first' if ordinal==10 else 'ea-later-second')
        assert h['predecessor'] is None and h['tx_proof']['record']['cleanup_ticks'] is not None
        serial.validate_state()
    assert error.cleanup_count==14 and serial.transfer_count==2 and serial.total_bytes==4
    arrange(ea,11);before=protected(ea)
    with pytest.raises(Trap,match='finite'):begin(ea)
    assert protected(ea)==before


@pytest.mark.parametrize('changed',('loop-count','skip-ordinal','caller','consumer','platform',
    'saved-offset','output-pointer','output-word','e0-output','request','count','missing-prefix',
    'prefix-stack','uncleaned-tx','tx-byte','tx-source','tx-sp','tx-time','tx-float','extra-tx',
    'code','copied-tx','clock-literal','normal-wrapper','normal-bridge',
    'first-gate-literal','first-buffer-literal','later-gate-literal','later-buffer-literal',
    'buffer-command-initializer','buffer-default-initializer'))
def test_ea_admission_rejects_wrong_provenance_before_guest_changes(ea,changed):
    sp=ea.cpu.reg(13);serial=ea.board.serial;error=serial.receive_error
    offsets={'loop-count':(0x44,11),'skip-ordinal':(0x44,9),'caller':(0x3C,0x03B4A905),
        'consumer':(0x4C,0x03B395AF),'platform':(0x74,0x03B48D25),'saved-offset':(0x60,0),
        'output-pointer':(0x38,sp+0x55),'output-word':(0x54,0),'count':(0x20,2)}
    if changed in offsets:offset,value=offsets[changed];ea.w32(sp+offset,value)
    elif changed=='e0-output':ea.write(sp+0xB0,b'\x01')
    elif changed=='request':ea.write(sp+0x40,b'\xE0')
    elif changed=='missing-prefix':error.history.pop();error.attempt_count=error.error_count=error.cleanup_count=1
    elif changed=='prefix-stack':error.history[1]['sp']+=4
    elif changed.startswith('tx-') or changed=='uncleaned-tx':
        r=serial.history[-1]
        if changed=='uncleaned-tx':r['cleanup_ticks']=r['cleanup_epoch']=None
        elif changed=='tx-byte':r['data'][1]^=1
        elif changed=='tx-source':r['source']+=2
        elif changed=='tx-sp':r['sp']+=4
        elif changed=='tx-time':r['started_ticks']=0
        else:r['count']=2.0
    elif changed=='extra-tx':transmit(ea);arrange(ea,0)
    else:
        address={'code':0x03B4AB92,'copied-tx':0x16410,'clock-literal':0x03BB90B8,
            'normal-wrapper':0x03B4A57C,'normal-bridge':0x03B6B03C,
            'first-gate-literal':0x03B4AA34,'first-buffer-literal':0x03B4AA44,
            'later-gate-literal':0x03B4AC40,'later-buffer-literal':0x03B4AC4C,
            'buffer-command-initializer':0x03B4A55E,'buffer-default-initializer':0x03BB9378}[changed]
        ea.memory.write_code(address,bytes([ea.read(address,1)[0]^1]))
    before=protected(ea)
    with pytest.raises(Trap):begin(ea)
    assert protected(ea)==before


@pytest.mark.parametrize('ordinal',(0,10,11))
@pytest.mark.parametrize('point',('queue','pre-tx','pending','error','drained','descriptor-retired','cleaned'))
def test_ea_family_roundtrips_keep_finite_lineage_and_pending_event(ea,tmp_path,ordinal,point):
    reach(ea,ordinal)
    if point in ('queue','pre-tx'):begin(ea)
    elif point=='pending':pending(ea)
    elif point=='error':failed(ea)
    elif point in ('drained','descriptor-retired'):drained(ea)
    else:cleanup(ea)
    if point=='pre-tx':
        ea.w32(ea.cpu.reg(13)+0x18,ea.cpu.reg(13)+0x41);at(ea,0x16344);ea.cpu.set_reg(3,0xEA)
    if point=='descriptor-retired':ea.w32(DESCRIPTOR,0);ea.board.configuration[0x060080AC]=0x8003
    before=protected(ea);path=tmp_path/'ea.ppst';save_state(ea,path)
    restored=load_state(ea,path)
    assert protected(restored)==before and restored.board.serial.receive_error.cleanup_count==2+ordinal+(point=='cleaned')
    if point=='pending':
        restored.board.serial.advance(1)
        assert restored.board.serial.receive_error.phase=='error'
    assert protected(ea)==before
    reset=restored.reset();assert not reset.board.serial.receive_error.history
    assert not reset.flash.path.exists()


@pytest.mark.parametrize('changed',('ordinal','route','platform','proof-count','proof-byte','proof-time',
    'history-ordinal','history-route','history-prefix','reply','request','float-platform'))
def test_ea_malformed_owned_state_is_rejected(ea,changed):
    failed(ea);error=ea.board.serial.receive_error
    if changed=='ordinal':error.owner['ordinal']=1
    elif changed=='route':error.owner['route']='ea-later-first'
    elif changed=='platform':error.owner['platform_sp']+=4
    elif changed=='float-platform':error.owner['platform_sp']=float(error.owner['platform_sp'])
    elif changed=='proof-count':error.owner['tx_proof']['transfer_count']+=1
    elif changed=='proof-byte':error.owner['tx_proof']['record']['data'][0]^=1
    elif changed=='proof-time':error.owner['tx_proof']['record']['cleanup_ticks']+=1
    elif changed=='history-ordinal':error.history[-1]['ordinal']=True
    elif changed=='history-route':error.history[-1]['route']='ea-later-second'
    elif changed=='history-prefix':error.history[0]['sp']+=4
    elif changed=='reply':ea.write(error.owner['buffer']+1,b'\xFF')
    else:error.owner['request']=0xE0
    with pytest.raises(ValueError):ea.board.serial.validate_state()


@pytest.mark.parametrize('corruption',('ordinal','proof','history','policy'))
def test_ea_archive_rejects_foreign_lineage_before_live_changes(ea,tmp_path,corruption):
    pending(ea);path=tmp_path/'valid.ppst';save_state(ea,path)
    with zipfile.ZipFile(path) as archive:members={n:archive.read(n) for n in archive.namelist()}
    manifest=json.loads(members['manifest.json']);nodes=manifest['graph']['nodes']
    node=next(n for n in nodes if n.get('cls')=='ot756.serial_rx_error.ReceiveError')
    owner=nodes[node['attrs']['owner']['ref']]
    def item(d,k,v):next(p for p in d['items'] if p[0]==k)[1]=v
    if corruption=='policy':manifest['identity']['configuration_sha256']='0'*64
    elif corruption=='ordinal':item(owner,'ordinal',10)
    elif corruption=='proof':
        ref=next(v for k,v in owner['items'] if k=='tx_proof');item(nodes[ref['ref']],'transfer_count',99)
    else:
        h=nodes[node['attrs']['history']['ref']];record=nodes[h['items'][0]['ref']];item(record,'sp',0x2A00)
    members['manifest.json']=json.dumps(manifest).encode();bad=tmp_path/'bad.ppst'
    with zipfile.ZipFile(bad,'w') as archive:
        for name,data in members.items():archive.writestr(name,data)
    before=protected(ea)
    with pytest.raises(ValueError):load_state(ea,bad)
    assert protected(ea)==before


def age_completed_prefix(machine):
    for ordinal in range(12):
        if ordinal==10:transmit(machine,later=True)
        arrange(machine,ordinal);cleanup(machine)
    for unused in range(33):transmit(machine,later=True)


def test_completed_startup_proofs_survive_fifo_history_eviction_without_reopening_ea(ea,tmp_path):
    age_completed_prefix(ea);serial=ea.board.serial;error=serial.receive_error
    captured=deepcopy(list(error.history))
    assert serial.transfer_count==35 and len(serial.history)==32
    assert captured[2]['tx_proof']['transfer_count']==1
    before=protected(ea);path=tmp_path/'aged.ppst';save_state(ea,path)
    restored=load_state(ea,path)
    assert protected(restored)==before and list(restored.board.serial.receive_error.history)==captured
    arrange(restored,11);before=protected(restored)
    with pytest.raises(Trap,match='finite'):begin(restored)
    assert protected(restored)==before and restored.board.serial.receive_error.cleanup_count==14


def test_later_pending_ordinary_tx_restores_after_startup_proof_eviction(ea,tmp_path):
    age_completed_prefix(ea);transmit(ea,later=True,complete=False)
    path=tmp_path/'aged-pending-tx.ppst';save_state(ea,path)
    restored=load_state(ea,path);serial=restored.board.serial
    assert serial.phase=='busy' and serial.transfer_count==35
    serial.advance(1)
    assert serial.phase=='complete' and serial.transfer_count==36
    assert serial.receive_error.cleanup_count==14 and serial.receive_error.owner is None
    serial.validate_state()


@pytest.mark.parametrize('changed',('packet','source','sp','float-count','inside-retained-window','event-time'))
def test_aged_proof_still_requires_typed_original_packet_lineage_and_chronology(ea,changed):
    age_completed_prefix(ea);serial=ea.board.serial;error=serial.receive_error
    for h in list(error.history)[2:12]:
        p=h['tx_proof'];r=p['record']
        if changed=='packet':r['data'][0]^=1
        elif changed=='source':r['source']+=2
        elif changed=='sp':r['sp']+=4
        elif changed=='float-count':p['transfer_count']=1.0
        elif changed=='inside-retained-window':p['transfer_count']=4
        else:h['cleanup_ticks']=serial.history[0]['started_ticks']+1
    with pytest.raises(ValueError):serial.validate_state()


def test_expired_proof_cannot_admit_a_new_ea_even_when_previous_event_retired(ea):
    cleanup(ea)
    for unused in range(33):transmit(ea,later=True)
    ea.board.serial.validate_state()  # Retired copied proof is historical only.
    arrange(ea,1);before=protected(ea)
    with pytest.raises(Trap,match='absent from retained'):begin(ea)
    assert protected(ea)==before and ea.board.serial.receive_error.cleanup_count==3


def test_original_multi_query_startup_keeps_native_fallbacks_and_cleanup(firmware,tmp_path):
    """Original-reset LCD seed, followed by explicit manual E0/CF0 entry: not boot."""
    # This controlled fallback chain owns the legacy finite serial endpoints.
    machine=OT756Machine(firmware,OT756Profile(virtual_full_battery=False, startup_latch=16,hold_startup_contact=True,
        counter_ticks_per_opportunity=32),output=tmp_path/'native-ea',fresh=True,stop_at='LCD_STARTUP_FRAME')
    assert machine.run(10000)=='LCD_STARTUP_FRAME'
    serial=machine.board.serial;before_tx=serial.transfer_count,serial.total_bytes
    before_nor=machine.flash.snapshot();p=0x3A000
    machine.write(p-0x78,bytes(0xC8));machine.uc.reg_write(UC_ARM_REG_CPSR,0x40000033)
    for r,v in ((0,p+0x38),(3,0x44332211),(13,p),(14,0x03B48D11)):machine.cpu.set_reg(r,v)
    machine.cpu.branch(0x03B4A8EF)
    entries=[];returns=[];consumer=[];target=[0x03B48D10]
    def observe(uc,address,width,data):
        if address==0x1632A:
            s=machine.cpu.reg(13)
            if machine.u32(s+0x3C)==0x03B4ABA5:entries.append((s,machine.read(s+0x41,1)))
        if address in (0x03B4A5B2,0x03B4ABA4,0x03B39582,0x03B47D24,0x03B47D2A):
            returns.append((address,machine.cpu.reg(0)))
            if address==0x03B4A5B2:
                assert machine.u32(DESCRIPTOR)==machine.u32(DESCRIPTOR+0x20)==0
                assert machine.board.configuration[0x060080AC]==0x8003
                assert not machine.board.requested_clock_mask&0x10
                s=machine.cpu.reg(13)-0x38
                if machine.u32(s+0x3C)==0x03B4ABA5:
                    assert machine.read(s+0x41,1)==entries[-1][1]
                    output=machine.u32(s+0x38)
                    assert machine.read(output,1)==(b'\x60' if s==p-0x78 else b'\x12')
        if address in (0x03B47D18,0x03B47D42):
            consumer.append((address,machine.cpu.reg(4),machine.read(p-0x24 if address==0x03B47D18 else p-0x18,1)))
        if address==target[0]:machine.pending=('stop','CONTROLLED_QUERY_BOUNDARY');uc.emu_stop()
    hook=machine.uc.hook_add(UC_HOOK_CODE,observe)
    assert machine.run(1000,quantum=100)=='CONTROLLED_QUERY_BOUNDARY'
    for r,v in ((0,0),(1,0x12),(13,p),(14,0x03B48D33)):machine.cpu.set_reg(r,v)
    target[0]=0x03B47D42;machine.cpu.branch(0x03B47CF1)
    assert machine.run(10000,quantum=100)=='CONTROLLED_QUERY_BOUNDARY'
    machine.uc.hook_del(hook)
    assert len(entries)==12 and all(value==0 for _,value in returns)
    assert sum(pc==0x03B39582 for pc,_ in returns)==10
    assert sum(pc==0x03B4ABA4 for pc,_ in returns)==12
    assert consumer==[(0x03B47D18,1,b'\x60'),(0x03B47D42,1,b'\x12')]
    assert serial.receive_error.cleanup_count==14 and len(serial.receive_error.history)==14
    assert (serial.transfer_count,serial.total_bytes)==(before_tx[0]+2,before_tx[1]+4)
    assert [h['data'] for h in list(serial.history)[-2:]]==[[0xC6,0x1C],[0xCE,0xE0]]
    assert all(h['cleanup_ticks'] is not None for h in serial.history)
    assert machine.read(p+0x38,1)==b'\0'
    after_nor=machine.flash.snapshot();assert after_nor['elapsed_ticks']>before_nor['elapsed_ticks']
    assert {k:v for k,v in after_nor.items() if k!='elapsed_ticks'}=={k:v for k,v in before_nor.items() if k!='elapsed_ticks'}
    serial.validate_state()
