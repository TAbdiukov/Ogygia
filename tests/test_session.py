"""Reset ownership and deletion are checked against isolated runtime state."""
import gc
import os
from pathlib import Path
from types import SimpleNamespace
import weakref
import pytest
from w5200.session import RuntimeSession, nvram_target
from w5200.config import load_config


def fake_machine(tmp_path, *, read_only=False, name='w5200.nv'):
    firmware = tmp_path/'external.bif'
    firmware.write_bytes(b'firmware')
    path = tmp_path/name
    return SimpleNamespace(flash=SimpleNamespace(path=path, size=16, read_only=read_only),
                           firmware=SimpleNamespace(path=firmware))


def test_delete_is_scoped_to_the_configured_nvram_file(tmp_path):
    machine=fake_machine(tmp_path)
    machine.flash.path.write_bytes(b'N'*16)
    adjacent=tmp_path/'other.nv';adjacent.write_bytes(b'U'*16)
    assert nvram_target(machine,delete=True)==machine.flash.path.resolve()
    assert adjacent.read_bytes()==b'U'*16


@pytest.mark.parametrize('invalid',['readonly','directory','firmware','hardlink','wrong_size'])
def test_nvram_deletion_refuses_unsafe_targets_without_changes(tmp_path,invalid):
    machine=fake_machine(tmp_path,read_only=invalid=='readonly')
    original=machine.firmware.path.read_bytes()
    if invalid=='directory':machine.flash.path.mkdir()
    elif invalid=='firmware':machine.flash.path=machine.firmware.path
    elif invalid=='hardlink':os.link(machine.firmware.path,machine.flash.path)
    elif invalid=='wrong_size':machine.flash.path.write_bytes(b'not NOR')
    else:machine.flash.path.write_bytes(b'N'*16)
    with pytest.raises(ValueError):nvram_target(machine,delete=True)
    assert machine.firmware.path.read_bytes()==original
    assert machine.flash.path.exists()


def test_readonly_reset_is_allowed_but_delete_is_not(tmp_path):
    machine=fake_machine(tmp_path,read_only=True)
    machine.flash.path.write_bytes(b'N'*16)
    assert nvram_target(machine)==machine.flash.path.resolve()
    with pytest.raises(ValueError,match='read-only'):nvram_target(machine,delete=True)


def test_refused_delete_keeps_machine_and_resumes_the_same_ui(tmp_path):
    machine=fake_machine(tmp_path,read_only=True)
    machine.flash.path.write_bytes(b'N'*16)
    session=RuntimeSession.__new__(RuntimeSession)
    session.machine=machine;session.trace=lambda *a,**kw:None
    notices=[]
    def notice(message, *, timeout=7.0):
        assert timeout is None  # Storage/restart failures remain visible.
        notices.append(message)
    ui=SimpleNamespace(restart_requested='delete_nvram', set_notice=notice)
    assert not session.restart('delete_nvram_requested',ui)
    assert session.machine is machine and ui.restart_requested is None
    assert 'read-only' in notices[-1]
    assert machine.flash.path.read_bytes()==b'N'*16


def test_at_shutdown_failure_still_closes_guest_audio_and_trace(monkeypatch):
    from w5200 import session as module
    events=[]
    runtime=RuntimeSession.__new__(RuntimeSession)
    runtime.closed=False
    runtime._stopped_summary=None
    runtime.machine=SimpleNamespace(audio=SimpleNamespace(close=lambda:events.append('audio')))
    runtime.trace=SimpleNamespace(close=lambda:events.append('trace'))
    runtime.boot=1
    runtime._capture=lambda *args:{'result':'test complete'}
    runtime._manifest=lambda:None
    monkeypatch.setattr(module,'save_nvram',lambda machine:None)

    def fail():
        events.append('interfaces')
        raise OSError('AT close failed')

    runtime.at_interfaces=SimpleNamespace(close=fail)
    with pytest.raises(OSError,match='AT close failed'):
        runtime.close('test complete')
    assert runtime.closed and events==['interfaces','audio','trace']



def test_original_firmware_reset_and_delete_keep_window_and_release_old_cpus(tmp_path,monkeypatch):
    """Three independent real bootstrap runs; only a temporary NVRAM is erased."""
    from phoneemu.at_interfaces import ATInterfaceManager
    from w5200.display import PygameUI
    firmware=os.environ.get('W5200_FIRMWARE')
    if not firmware:pytest.skip('Set W5200_FIRMWARE to the external original image')
    monkeypatch.setenv('SDL_VIDEODRIVER','dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER','dummy')
    config=load_config()
    config['nvram'].update(path=str(tmp_path/'isolated.nv'),fresh=True)
    config['audio']['playback']=False
    config['display']['scale']=2
    session=RuntimeSession(firmware,config,tmp_path/'runtime',categories='assertion,at,key')
    ui=PygameUI(session.machine.display,config['input'],emulation_config=config)
    ui.pg.event.clear()
    interfaces=ATInterfaceManager(session.machine)
    session.at_interfaces=interfaces
    ui.set_at_interfaces(interfaces)
    original_window=ui.screen
    try:
        session.machine.sim.set_inserted(True)
        session.machine.at.submit('AT')
        session.machine.run(400,ui=ui)
        assert session.machine.at.completed==1
        assert all(session.machine.milestones.get(name) for name in ('scatterload','vectors','gui_entry','first_frame'))
        saved=bytes(session.machine.flash.data)
        assert saved!=b'\xff'*len(saved)
        session.machine.set_option('input.allow_any',True)
        interfaces.enable_socket('native',port=0)
        session.machine.at.receive(b'AT+SHOULDNOTREPLAY\r')
        assert session.machine.at._host_rx
        retired=weakref.ref(session.machine);old_engine=weakref.ref(session.machine.uc)
        ui.host_commands.append(('reset',None))
        assert session.machine.run(1,ui=ui)=='reset_requested'
        assert session.restart('reset_requested',ui)
        assert retired() is None and old_engine() is None
        assert ui.screen is original_window and ui.display is session.machine.display
        assert session.machine.sim.card.inserted is True
        assert session.machine.config['display']['scale']==2
        assert session.machine.config['input']['allow_any'] is True
        assert interfaces.state('native')['endpoint']=='off'
        assert session.machine.at_interfaces is interfaces
        assert not session.machine.at._host_rx
        assert not session.machine.at.commands
        assert bytes(session.machine.flash.data)==saved
        assert Path(config['nvram']['path']).read_bytes()==saved
        assert session.machine.config['nvram']['fresh'] is False
        assert not session.machine.milestones
        session.machine.at.submit('ATI')
        session.machine.run(400,ui=ui)
        assert session.machine.at.completed==1
        assert all(session.machine.milestones.get(name) for name in ('scatterload','vectors','gui_entry','first_frame'))
        retired=weakref.ref(session.machine);old_engine=weakref.ref(session.machine.uc)
        ui.host_commands.append(('delete_nvram',None))
        assert session.machine.run(1,ui=ui)=='delete_nvram_requested'
        assert session.restart('delete_nvram_requested',ui)
        assert retired() is None and old_engine() is None
        assert ui.screen is original_window
        assert interfaces.state('native')['endpoint']=='off'
        assert not Path(config['nvram']['path']).exists()
        assert bytes(session.machine.flash.data)==b'\xff'*session.machine.flash.size
        assert session.machine.config['nvram']['fresh'] is True
        assert not session.machine.callbacks.active and not session.machine.callbacks.queue
        assert not session.machine.at.active and not session.machine.at.commands
        session.machine.run(400,ui=ui)
        assert all(session.machine.milestones.get(name) for name in ('scatterload','vectors','gui_entry','first_frame'))
        assert len(session.retired)==2
        assert all(machine() is None and cpu() is None for machine,cpu in session.retired)
    finally:
        session.close('lifecycle_test_complete');ui.close()
    assert Path(config['nvram']['path']).stat().st_size==config['nvram']['size']
    assert (tmp_path/'runtime'/'summary-boot-0001.json').exists()
    assert (tmp_path/'runtime'/'boot-0002'/'summary.json').exists()
    assert (tmp_path/'runtime'/'boot-0003'/'summary.json').exists()


def test_failed_replacement_constructor_does_not_delete_saved_nvram(tmp_path,monkeypatch):
    from w5200 import session as module
    machine=fake_machine(tmp_path)
    machine.flash.path.write_bytes(b'N'*16)
    machine.config=load_config()
    machine.at=SimpleNamespace(enabled=True)
    machine.sim=SimpleNamespace(card=SimpleNamespace(inserted=True))
    runtime=RuntimeSession.__new__(RuntimeSession)
    runtime.machine=machine;runtime.trace=lambda *a,**kw:None
    runtime.output=tmp_path/'captures';runtime.boot=1
    runtime.categories=None;runtime.firmware=str(machine.firmware.path);runtime.stop_at=None
    def fail(*args):raise ValueError('replacement initialization failed')
    monkeypatch.setattr(module,'Machine',fail)
    notices=[]
    def notice(message, *, timeout=7.0):
        assert timeout is None
        notices.append(message)
    ui=SimpleNamespace(restart_requested='delete_nvram', set_notice=notice)
    assert not runtime.restart('delete_nvram_requested',ui)
    assert runtime.machine is machine and machine.flash.path.read_bytes()==b'N'*16
    assert ui.restart_requested is None and 'initialization failed' in notices[-1]


@pytest.mark.parametrize('persistent',[False,True])
def test_reset_preserves_in_memory_or_readonly_nor_without_reloading_disk(tmp_path,persistent):
    import struct
    image=tmp_path/'independent.raw'
    data=bytearray(0x5000);struct.pack_into('<I',data,0,0x01000000)
    image.write_bytes(data)
    config=load_config();config['boot']['assertions']=False
    config['timer']['enabled']=False;config['audio']['playback']=False
    path=tmp_path/'readonly.nv'
    if persistent:path.write_bytes(b'D'*config['nvram']['size'])
    config['nvram'].update(path=str(path) if persistent else None,fresh=True,read_only=persistent)
    runtime=RuntimeSession(image,config,tmp_path/'runtime',categories='assertion')
    # Host-only memory sentinel models data already in this runtime's NOR array.
    # No guest command or firmware image is altered.
    runtime.machine.flash.data[:4]=b'KEEP'
    try:
        assert runtime.restart('reset_requested')
        assert runtime.machine.flash.data[:4]==b'KEEP'
        assert runtime.machine.config['nvram']['fresh'] is False
        if persistent:assert path.read_bytes()==b'D'*config['nvram']['size']
        else:assert not path.exists()
    finally:runtime.close('test_complete')


@pytest.mark.parametrize('action',['reset_requested','delete_nvram_requested'])
def test_phone_reset_and_delete_preserve_durable_sim_but_reset_transaction(tmp_path,action):
    import struct
    image=tmp_path/'independent.raw'
    data=bytearray(0x5000);struct.pack_into('<I',data,0,0x01000000)
    image.write_bytes(data)
    config=load_config();config['boot']['assertions']=False
    config['timer']['enabled']=False;config['audio']['playback']=False
    config['nvram'].update(path=str(tmp_path/'w5200.nv'),fresh=True)
    config['sim']['inserted']=True
    runtime=RuntimeSession(image,config,tmp_path/'runtime',categories='assertion')
    runtime.machine.flash.save()
    card=runtime.machine.sim.card
    card.files[0x6f3a]=b'Z'*len(card.files[0x6f3a])
    card.invalidated.add(0x6f7b)
    card.pin='4321';card.pin_required=True;card.pin_verified=True;card.retries=2
    card.selected=0x6f3a;card.header.extend(b'partial');card.rx.extend(b'old')
    del card
    try:
        assert runtime.restart(action)
        replacement=runtime.machine.sim.card
        assert replacement.files[0x6f3a]==b'Z'*140
        assert replacement.invalidated=={0x6f7b}
        assert replacement.pin=='4321' and replacement.pin_required and replacement.retries==2
        assert replacement.pin_verified is False
        assert replacement.selected==0x3f00 and not replacement.header and not replacement.rx
        assert replacement.inserted is True
    finally:runtime.close('test_complete')


def test_committed_delete_completes_even_if_old_snapshot_cannot_be_saved(tmp_path,monkeypatch):
    import struct
    image=tmp_path/'independent.raw'
    data=bytearray(0x5000);struct.pack_into('<I',data,0,0x01000000);image.write_bytes(data)
    config=load_config();config['boot']['assertions']=False
    config['timer']['enabled']=False;config['audio']['playback']=False
    path=tmp_path/'isolated.nv'
    config['nvram'].update(path=str(path),fresh=True)
    runtime=RuntimeSession(image,config,tmp_path/'runtime',categories='assertion')
    runtime.machine.flash.data[:4]=b'OLD!';runtime.machine.flash.save()
    retired=weakref.ref(runtime.machine)
    original_capture=runtime._capture
    def fail_capture(*args):raise OSError('simulated old snapshot write failure')
    monkeypatch.setattr(runtime,'_capture',fail_capture)
    try:
        assert runtime.restart('delete_nvram_requested')
        assert retired() is None
        assert not path.exists()
        assert runtime.machine.flash.data==b'\xff'*runtime.machine.flash.size
        assert runtime.history[-1]['capture_error']=='simulated old snapshot write failure'
    finally:
        monkeypatch.setattr(runtime,'_capture',original_capture)
        runtime.close('test_complete')
    assert path.read_bytes()==b'\xff'*config['nvram']['size']
