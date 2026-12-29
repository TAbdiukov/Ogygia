"""Passive console classifiers and host lifetime; no new full boot claim."""
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import boot_progress as progress,state,cli,session
from phoneemu.savestates import save_state,load_state,export_context
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_host_media import host_case  # noqa:F401
from test_ot756_cli_defaults import window_fixture


def cpu(m):return export_context(m.cpu.save())


def test_real_bulk_run_reports_during_epoch_loop_without_instruction_or_state_fields(controlled_library,monkeypatch):
    m=controlled_library;messages=[];fields=set(vars(m));before=cpu(m)
    observer=progress.attach(m,messages.append);assert len(observer.hooks)==4
    # Declared host scheduling fixture: no CPU instructions execute in this test.
    monkeypatch.setattr(m.cpu,'run',lambda count:None)
    assert m.run(5001,quantum=1)=='budget_exhausted'
    assert messages==['[OT756] Boot progress: 5000/~70000 quanta']
    assert cpu(m)==before and set(vars(m))==fields and m.instruction_entries==0
    progress.detach(m)


def test_exact_steps_stop_at70k_and_messages_do_not_repeat(controlled_library):
    m=controlled_library;messages=[];o=progress.attach(m,messages.append)
    for q in range(5000,105001,5000):
        m.quanta=q;o.after_epoch();o.after_epoch()
    assert messages==[f'[OT756] Boot progress: {q}/~70000 quanta'for q in range(5000,70001,5000)]
    progress.detach(m)


def test_late_camera_stage_uses_one_sparse_marker_then_retires_hook(controlled_library,monkeypatch):
    m=controlled_library;messages=[];owner(m);o=progress.attach(m,messages.append)
    # Installation alone checks image/live code; stage execution never hashes.
    monkeypatch.setattr(progress,'sha256',lambda *a:pytest.fail('Repeated code hash'))
    m.quanta=130000;hook(o,m,progress.CAMERA);o.after_epoch()
    assert messages==['[OT756] Camera startup animation stage reached']
    assert progress.CAMERA not in o.hooks and len(o.hooks)==3
    hook(o,m,progress.CAMERA);o.after_epoch();assert len(messages)==1
    progress.detach(m)


@pytest.mark.parametrize('change',['mode','stack'])
def test_camera_stage_requires_native_mode_and_task_stack(controlled_library,change):
    m=controlled_library;messages=[];owner(m);o=progress.attach(m,messages.append)
    if change=='mode':m.uc.reg_write(UC_ARM_REG_CPSR,0x30)
    else:m.cpu.set_reg(13,0x50000)
    hook(o,m,progress.CAMERA);o.after_epoch();assert not messages and o.failed is None
    progress.detach(m)


def owner(m,entry=progress.HOME_28):
    tcb,base,size,sp=0x1BBC,0x35000,0x2000,0x36BC0
    m.w32(0x2D30,tcb);m.w32(tcb+0x18,base);m.w32(tcb+0x1C,size);m.w32(base,0x03E3D585)
    m.write(0x032A6959,b'\x0c\x01\x02');m.write(0x032A694D,b'\x02')
    m.write(0x032A69B0,b'\x01');m.write(0x032A69A4,b'\x02')
    pointers=[0x205,0x03010000,0x03010100,0x03010200,0x03010300,0x03010400]
    for i,value in enumerate(pointers):m.w32(0x032A680C+24*2+4*i,value)
    for address,value in zip((0x032A695C,0x032A6960,0x032A6964,0x032A6968),
                             (pointers[4],pointers[5],pointers[3],pointers[2])):m.w32(address,value)
    m.write(pointers[1],b'\xff\x0f\0\0\0\0\0\0')
    m.cpu.set_reg(10,base);m.cpu.set_reg(13,sp);m.cpu.set_reg(4,entry|1);m.cpu.set_reg(14,progress.RETURN+1)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x33)
    return pointers


def hook(o,m,pc,width=2):
    m.cpu.branch(pc|1);before=cpu(m);o._capture(m.uc,pc,width,None);assert cpu(m)==before


@pytest.mark.parametrize('home_quantum,initializer,header', [
    (50000, progress.HOME_28, b'\x1c\0\x0b\x1c'),
    (50001, progress.HOME_27, b'\x1b\0\x0b\x01'),
    (130500, progress.HOME_27, b'\x1b\0\x0b\x1c'),
])
def test_controlled_home_requires_actual_entry_return_and_committed_owner_without_lcd(
        controlled_library,monkeypatch,home_quantum,initializer,header):
    m=controlled_library;messages=[];o=progress.attach(m,messages.append);p=owner(m,initializer)
    get=type(m.board).__getattribute__
    monkeypatch.setattr(type(m.board),'__getattribute__',lambda self,name:
        pytest.fail('Progress must never read LCD')if name=='lcd'else get(self,name))
    monkeypatch.setattr(progress,'sha256',lambda *a:pytest.fail('Repeated code hash'))
    hook(o,m,initializer);assert o.entry is not None
    hook(o,m,progress.RETURN);assert o.returned is not None
    m.quanta=home_quantum-500;o.after_epoch();assert not messages
    m.write(p[1],header);m.quanta=home_quantum;o.after_epoch()
    assert messages==['[OT756] Native Home initialization stage reached']
    assert o.closed and not o.hooks and progress.reporter(m)is None
    m.quanta=(home_quantum//5000+1)*5000;o.after_epoch();assert len(messages)==1
    progress.detach(m)


@pytest.mark.parametrize('change',['entry-r4','entry-lr','return-sp','return-r4','return-tcb',
                                   'header','wrong-home-view','binding'])
def test_incomplete_home_proofs_never_announce_home(controlled_library,change):
    m=controlled_library;messages=[];o=progress.attach(m,messages.append);p=owner(m)
    if change=='entry-r4':m.cpu.set_reg(4,0)
    if change=='entry-lr':m.cpu.set_reg(14,0x50001)
    hook(o,m,progress.HOME_28)
    if change=='return-sp':m.cpu.set_reg(13,0x36BC4)
    if change=='return-r4':m.cpu.set_reg(4,0)
    if change=='return-tcb':m.w32(0x2D30,0x1BFC)
    hook(o,m,progress.RETURN)
    header={'header':b'\xff\x0f\0\0','wrong-home-view':b'\x1b\0\x0b\x1c'}
    m.write(p[1],header.get(change,b'\x1c\0\x0b\x1c'))
    if change=='binding':m.w32(0x032A6964,p[3]+4)
    m.quanta=130000;o.after_epoch();assert not any('Home'in s for s in messages)and o.failed is None
    progress.detach(m)


def test_save_load_has_no_progress_graph_and_explicit_rebind_retires_old_hooks(controlled_library,tmp_path):
    m=controlled_library;o=progress.attach(m,lambda message:None)
    path=tmp_path/'state.ppst';save_state(m,path)
    with zipfile.ZipFile(path)as z:assert 'boot_progress'not in z.read('manifest.json').decode()
    clone=load_state(m,path);assert progress.reporter(clone)is None
    progress.rebind(m,clone);assert o.closed and not o.hooks and progress.reporter(m)is None
    n=progress.reporter(clone);assert n is not None and not n.home and not n.camera
    state.dispose(clone);assert n.closed and progress.reporter(clone)is None


def test_console_failure_detaches_without_changing_guest(controlled_library):
    m=controlled_library;o=progress.attach(m,lambda message:(_ for _ in()).throw(OSError('console closed')))
    m.quanta=5000;before=cpu(m);o.after_epoch()
    assert cpu(m)==before and o.closed and not o.hooks
    progress.detach(m)


def test_custom_midi_never_attaches_boot_observation(host_case,monkeypatch):
    monkeypatch.setattr(progress,'attach',lambda *a,**k:pytest.fail('Host-only MIDI has no boot progress'))
    assert cli.main(host_case.args+['--mute'])==0


def test_window_routes_quanta_and_stages_through_status(controlled_library, monkeypatch, tmp_path, capsys):
    machine = controlled_library
    initialize = progress.HOME_28
    pointers = owner(machine, initialize)
    _, _, ui, _, settings = window_fixture(monkeypatch, tmp_path, [None] * 3)

    def run(_count):
        observer = progress.reporter(machine)
        assert observer is not None
        machine.quanta = 5000
        observer.after_epoch()
        hook(observer, machine, progress.CAMERA)
        machine.quanta = 5001
        observer.after_epoch()
        machine.quanta = 10000
        observer.after_epoch()
        hook(observer, machine, initialize)
        hook(observer, machine, progress.RETURN)
        machine.write(pointers[1], b'\x1c\0')
        observer.after_epoch()
        return 'budget_exhausted'

    monkeypatch.setattr(machine, 'run', run)
    _, result, status, _ = session.run_windowed(machine, settings, max_quanta=1)
    assert (result, status) == ('budget_exhausted', 2)
    assert ui.statuses[:5] == [
        'Starting original firmware',
        'Boot progress: 5000/~70000 quanta',
        'Camera startup animation stage reached',
        'Camera startup animation stage reached · 10000/~70000 quanta',
        'Native Home initialization stage reached',
    ]
    assert progress.reporter(machine) is None
    assert capsys.readouterr().out == ''


@pytest.mark.parametrize('action',['reset_requested','load_state_requested'])
def test_session_rebinds_only_successfully_adopted_replacement(monkeypatch,tmp_path,action):
    m,n,ui,calls,settings=window_fixture(monkeypatch,tmp_path,[action,None])
    rebound=[];monkeypatch.setattr(progress,'rebind',lambda old,new:rebound.append((old,new)))
    adopted,_,status,_=session.run_windowed(m,settings,max_quanta=0)
    assert adopted is n and status==0 and rebound==[(m,n)]


def test_rejected_load_keeps_current_progress_binding(monkeypatch,tmp_path):
    m,n,ui,calls,settings=window_fixture(monkeypatch,tmp_path,['load_state_requested',None])
    monkeypatch.setattr(session,'SlotStore',lambda *a,**k:type('Slots',(),{
        'slot':1,'load':lambda self:(_ for _ in()).throw(ValueError('bad state'))})())
    monkeypatch.setattr(progress,'rebind',lambda *a:pytest.fail('Rejected load must retain source observer'))
    adopted,_,_,_=session.run_windowed(m,settings,max_quanta=0);assert adopted is m
