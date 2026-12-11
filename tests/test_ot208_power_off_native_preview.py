"""Genuine powered-off archive in dummy SDL; no CPU, contact or OS input.

Synthetic SDL events exercise the normal shared host controls only. This does
not establish physical power-off, keyboard acceptance or a completed reboot.
"""
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path

from PIL import Image
import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.shared_window import OT208SharedWindow
from ot208 import native_audio_bridge
from phoneemu.savestates import SlotStore,load_state
from tests.ot208_state_comparison import compare,fingerprint


ROOT=Path(__file__).resolve().parents[1]
OFF_SHA='d5aafd11e68b0d9a77ae1f3fbfe9f2cad9282af77c6ab8488a6d7f68a31f4e78'
CONFIG=ROOT/'profiles/ot208-unlocked-shutdown.toml'
STATUS='Phone is off — choose Reboot phone'


@pytest.fixture(scope='module')
def evidence():
    firmware,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_POWER_OFF_RUN')
    if not firmware or not root:pytest.skip('external image and genuine OT208_POWER_OFF_RUN capture required')
    root=Path(root).resolve();archive=root/'powered-off.ppst'
    assert not root.is_relative_to(ROOT) and sha256(archive.read_bytes()).hexdigest()==OFF_SHA
    d=json.loads((root/'diagnostic.json').read_text());p=json.loads((root/'proof.json').read_text())
    profile=load_profile(CONFIG)
    assert asdict(profile)==d['settings']
    assert p['result']=='POWER_OFF' and p['powered_off'] is True
    assert p['guest_patches'] is p['history_reconstruction'] is p['desktop_automation'] is False
    return dict(root=root,archive=archive,firmware=Path(firmware),profile=profile,diagnostic=d)


def forbid_guest(monkeypatch):
    def forbidden(*args,**kwargs):pytest.fail('Powered-off preview must not run CPU, publish contacts, service audio or poll serial')
    monkeypatch.setattr(OT208Machine,'run',forbidden)
    monkeypatch.setattr(OT208Machine,'set_contact',forbidden)
    monkeypatch.setattr(native_audio_bridge,'configure_host',forbidden)
    monkeypatch.setattr(native_audio_bridge,'service_host',forbidden)
    from phoneemu.at_interfaces import ATInterfaceManager
    monkeypatch.setattr(ATInterfaceManager,'poll',forbidden)


@pytest.fixture
def preview(monkeypatch,evidence):
    monkeypatch.setenv('SDL_VIDEODRIVER','dummy');monkeypatch.setenv('SDL_AUDIODRIVER','dummy')
    forbid_guest(monkeypatch)
    monkeypatch.setattr(OT208Machine,'drain_frames',lambda *a,**k:pytest.fail('Shared preview must not drain native frame events'))
    stopped=[];old_stop=native_audio_bridge.stop_host
    def stop(m):stopped.append(m);return old_stop(m)
    monkeypatch.setattr(native_audio_bridge,'stop_host',stop)
    m=load_state(OT208Machine(evidence['firmware'],evidence['profile']),evidence['archive'])
    assert m.powered_off is True
    before=fingerprint(m)
    ui=OT208SharedWindow(m,scale=2,host_settings={'audio':{'enabled':True}})
    assert ui.pg.display.get_driver()=='dummy'
    ui.pg.event.clear()
    yield m,ui,before,stopped
    ui.close()


def assert_off(m):
    assert m.powered_off is True and m.virtual_rtc_power_off.snapshot()['power_off_events']==1
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(227402971,551763803,0x080DC688)
    assert m.virtual_rtc_power_off.snapshot()['hardware_replies_guest_writes_irqs_and_storage_flushes']==0


def assert_pixels(ui,frame):
    expected=Image.frombytes('RGB',(frame.width,frame.height),frame.rgb).resize(ui.lcd_rect.size,Image.Resampling.NEAREST)
    assert ui.pg.image.tobytes(ui.screen.subsurface(ui.lcd_rect),'RGB')==expected.tobytes()
    assert ui.display.frames['main'].raw is frame.raw


def test_actual_off_window_starts_frozen_silent_and_preserves_exact_native_pixels(preview,evidence):
    m,ui,before,stopped=preview
    assert_off(m)
    assert ui._input_enabled is False and ui.status==STATUS and stopped
    assert m.display.last_frame.rgb==Image.open(evidence['root']/'native-last-frame.png').convert('RGB').tobytes()
    native=m.display.last_frame;events=tuple(m.frame_events)
    ui.present();assert ui.pump();assert_pixels(ui,native)
    # Labelled local SDL events never reach the phone's matrix while off.
    for kind in(ui.pg.KEYDOWN,ui.pg.KEYUP):
        ui.pg.event.post(ui.pg.event.Event(kind,scancode=ui.pg.KSCAN_F7,key=ui.pg.K_F7))
    button=next(rect for rect,name,label in ui.buttons if name=='*')
    ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONDOWN,button=1,pos=button.center))
    ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONUP,button=1,pos=button.center))
    assert ui.pump() and not ui.has_held_host_contacts
    assert m.display.last_frame is native and tuple(m.frame_events)==events
    result=compare(before,fingerprint(m));assert result['equal'],result['differences']
    assert_off(m)


def test_normal_shared_host_slot_save_load_keeps_full_off_graph_clocks_and_gate(preview,evidence,tmp_path):
    m,ui,_,stopped=preview
    store=SlotStore(m,tmp_path/'slots',protected_inputs=(evidence['firmware'],evidence['archive']))
    ui.set_savestates(store)
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,scancode=ui.pg.KSCAN_F2,key=ui.pg.K_F2))
    assert ui.pump() and ui.take_action()=='save_state_requested'
    ui.release_state_inputs();store.save();saved=fingerprint(m)
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP,scancode=ui.pg.KSCAN_F2,key=ui.pg.K_F2))
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,scancode=ui.pg.KSCAN_F4,key=ui.pg.K_F4))
    assert ui.pump() and ui.take_action()=='load_state_requested'
    replacement=store.load();ui.rebind(replacement);ui.set_savestates(store)
    assert ui.machine is store.machine is replacement and replacement is not m
    assert replacement.profile==evidence['profile'] and ui._input_enabled is False and ui.status==STATUS
    assert replacement in stopped
    result=compare(saved,fingerprint(replacement));assert result['equal'],result['differences']
    assert_pixels(ui,replacement.display.last_frame);assert_off(replacement)
    assert sha256(evidence['archive'].read_bytes()).hexdigest()==OFF_SHA


def test_reset_remains_a_host_request_without_running_the_off_guest(preview):
    m,ui,before,_=preview
    ui._activate_host_action('reset')  # Normal shared host action, not a native key or actual reboot.
    assert ui.pump() and ui.take_action()=='reset_requested' and ui.take_action()is None
    assert not ui.has_held_host_contacts and ui._input_enabled is False
    result=compare(before,fingerprint(m));assert result['equal'],result['differences']
    assert_off(m)


def test_normal_loaded_off_cli_keeps_window_status_and_flushes_external_storage_without_running(monkeypatch,evidence,tmp_path):
    monkeypatch.setenv('SDL_VIDEODRIVER','dummy');monkeypatch.setenv('SDL_AUDIODRIVER','dummy')
    forbid_guest(monkeypatch)
    from ot208 import cli
    real_pump=OT208SharedWindow.pump;calls=[]
    def pump(ui):
        assert ui.pg.display.get_driver()=='dummy' and ui._input_enabled is False and ui.status==STATUS
        assert_off(ui.machine)
        iteration=len(calls)+1
        if iteration==2:
            assert_pixels(ui,ui.machine.display.last_frame)
            ui.pg.event.post(ui.pg.event.Event(ui.pg.QUIT))
        result=real_pump(ui)
        if iteration==1:
            # The first real pump performs the initial host paint. Its
            # pre-pump surface is not a rendered native-image claim.
            assert result is True;assert_pixels(ui,ui.machine.display.last_frame)
        calls.append((ui.machine.instruction_clock(),ui.machine.device_clock(),ui.status))
        return result
    monkeypatch.setattr(OT208SharedWindow,'pump',pump)
    host=tmp_path/'host.json';host.write_text('{}')
    storage=tmp_path/'phone-storage.json';out=tmp_path/'capture'
    code=cli.main([str(evidence['firmware']),'--config',str(CONFIG),'--load-state',str(evidence['archive']),
        '--window','--scale','2','--host-config',str(host),'--host-set','save_state_directory='+str(tmp_path/'states'),
        '--storage',str(storage),'--output',str(out)])
    assert code==0 and len(calls)==2 and storage.is_file()
    d=json.loads((out/'diagnostic.json').read_text())
    assert d['result']=='POWER_OFF' and d.get('storage_error')is None
    assert d['persistent_storage']['durable_commits']>=1
    assert d['persistent_storage']['flush_deferred_for_native_work']is False
    assert(d['instruction_admissions'],d['device_clock_ticks'])==(227402971,551763803)
    assert d['virtual_rtc_power_off']['power_off_events']==1
    assert sha256(evidence['archive'].read_bytes()).hexdigest()==OFF_SHA
