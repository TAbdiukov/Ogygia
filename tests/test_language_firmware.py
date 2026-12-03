"""Original GUI/settings/save/reboot regression with an external runtime image."""
import json
import os
from pathlib import Path
import subprocess
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]

def test_original_language_confirmation_and_saved_english_reboot(tmp_path):
    firmware=os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to an external runtime firmware image')
    wall_budget = 120  # The realtime menu sequence shares the host with other regression workers.
    def run(name,extra=()):
        output=tmp_path/name
        output.mkdir()
        args=[sys.executable,str(ROOT/'scripts/validate_language_ui.py'),firmware,
              '--output',str(output),'--seconds',str(wall_budget),*map(str,extra)]
        with (output/'process.txt').open('w',encoding='utf-8') as log:
            completed=subprocess.run(args,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=wall_budget+30)
        result=json.loads((output/'validation.json').read_text(encoding='utf-8'))
        assert completed.returncode==0,result
        assert result['error'] is None and result['language']==result['language_mirror']==1
        cleanup=result['audio_cleanup']
        assert cleanup['accepted']==cleanup['completed'] and cleanup['active'] is None
        assert not result['audio']['errors']
        assert (output/'final.png').is_file()
        expected_counts=[8,7,4,2,2,4,7,8][:len(result['steps'])]
        for step,count in zip(result['steps'],expected_counts):
            menu=step['menu_after']
            assert menu['activation']==3 and menu['count']==count
            assert menu['held_keys']==menu['deferred_key_resource']==0
            assert menu['render_serial']>step['render_before']
            assert menu['flushed_frame']>menu['render_frame']
            assert step['callbacks_after']==step['callbacks_before']+2
            assert step['digest_after']!=step['digest_before']
            if step['name']=='english_2':assert menu['selected']==1
        return output,result
    saved,changed=run('change')
    assert changed['callbacks']['completed_key_callbacks']==16
    assert changed['audio_cleanup']['accepted']>=2
    assert any(row['accepted']['score_tracks']==[1] for row in changed['audio_cleanup']['transactions'])
    before=(saved/'ram-before-confirm.bin').read_bytes()
    assert before[0x1325BA]==0
    original=(saved/'w5200.nv').read_bytes()
    restored,reboot=run('reboot',('--nvram',saved/'w5200.nv','--check-saved'))
    assert reboot['callbacks']['completed_key_callbacks']==4
    assert (saved/'w5200.nv').read_bytes()==original


@pytest.fixture
def menu_probe_fixture(monkeypatch):
    """Synthetic list/key-driver memory for the read-only validation observer."""
    from types import SimpleNamespace
    monkeypatch.syspath_prepend(str(ROOT/'scripts'))
    from validate_language_ui import NativeMenuProbe, native_menu_state
    memory={}
    def write(address,data):memory.update((address+i,value) for i,value in enumerate(data))
    def read(address,size):return bytes(memory.get(address+i,0) for i in range(size))
    def u32(address):return int.from_bytes(read(address,4),'little')
    def put(address,value,size=4):write(address,value.to_bytes(size,'little'))
    node=0x08001000;state=0x08002000;cursor=0x08003000
    put(0x08139958,node);put(node,0x011DE337);put(node+4,123)
    put(node+16,state);put(state+4,3,1);put(state+2308,2,2)
    put(state+424,cursor);put(state+2286,1,2)
    class FakeCPU:
        argument=state
        removed=[]
        def hook_add(self,kind,callback,**bounds):
            assert bounds==dict(begin=0x011DE168,end=0x011DE168)
            self.callback=callback
            return 47
        def reg_read(self,register):return self.argument
        def hook_del(self,handle):self.removed.append(handle)
    machine=SimpleNamespace(config={'memory':{'ram_base':0x08000000,'ram_size':0x200000}},
                            code_base=0x00FFFFF8,uc=FakeCPU(),read=read,u32=u32,
                            display=SimpleNamespace(counts={'main':5}))
    probe=NativeMenuProbe(machine)
    def render():machine.uc.callback(machine.uc,0x011DE168,2,None)
    yield SimpleNamespace(machine=machine,probe=probe,put=put,read=read,render=render,
                          state=state,node=node,cursor=cursor,snapshot=lambda:native_menu_state(machine))
    probe.close()
    assert machine.uc.removed==[47]


def test_language_menu_waits_for_original_render_and_later_flush(menu_probe_fixture):
    f=menu_probe_fixture
    assert f.snapshot()['activation']==3
    assert f.probe.ready_after(0,2) is None
    f.render()
    assert f.probe.ready_after(0,2) is None
    f.machine.display.counts['main']+=1
    ready=f.probe.ready_after(0,2)
    assert ready['render_frame']==5 and ready['flushed_frame']==6
    assert f.probe.ready_after(f.probe.serial,2) is None
    assert f.probe.ready_after(0,4) is None


@pytest.mark.parametrize('offset,value,size',[(4,0,1),(4,1,1),(4,2,1),(2308,7,2)])
def test_language_menu_does_not_accept_transition_state(menu_probe_fixture,offset,value,size):
    f=menu_probe_fixture
    f.render();f.machine.display.counts['main']+=1
    f.put(f.state+offset,value,size)
    assert f.probe.ready_after(0,2) is None


@pytest.mark.parametrize('address,value,size',[(0x08141962,1,1),(0x08141A40,1739,2)])
def test_language_menu_waits_for_released_key_and_committed_mapping(menu_probe_fixture,address,value,size):
    f=menu_probe_fixture
    f.render();f.machine.display.counts['main']+=1
    f.put(address,value,size)
    assert f.probe.ready_after(0,2) is None
    f.put(address,0,size)
    assert f.probe.ready_after(0,2) is not None


def test_language_english_confirmation_uses_live_rendered_selection(menu_probe_fixture):
    f=menu_probe_fixture
    f.render();f.machine.display.counts['main']+=1
    assert f.probe.ready_after(0,2,selected=1) is None
    f.put(f.cursor+1,1,1)
    # The cursor has changed, but its selection has not yet been rendered.
    assert f.probe.ready_after(0,2,selected=1) is None
    f.render();f.machine.display.counts['main']+=1
    assert f.probe.ready_after(0,2,selected=1)['selected']==1
    # sub_1DD620 wraps the page base plus visible cursor, not initial selection.
    f.put(f.state+2288,1,2)
    assert f.snapshot()['selected']==0


def test_language_menu_observer_rejects_foreign_handler_and_render_argument(menu_probe_fixture):
    f=menu_probe_fixture
    f.machine.uc.argument=f.state+4
    f.render()
    assert f.probe.serial==0
    f.machine.uc.argument=f.state
    f.put(f.node,0x011DD18D)
    assert f.snapshot() is None
    f.render()
    assert f.probe.serial==0
    f.put(f.node,0x011DE337)
    f.put(f.node+16,0x08300000)
    assert f.snapshot() is None
