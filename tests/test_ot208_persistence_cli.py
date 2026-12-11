"""Host lifecycle routing doubles; native storage data is tested separately."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208 import cli
from ot208.variant import UNLOCKED_IMAGE_SHA256
from tests.test_ot208_launch_policy import arguments, stub_machine
from tests.test_ot208_shared_cli import install_window


ROOT=Path(__file__).resolve().parents[1]


def setup(monkeypatch, tmp_path, *, actions=None, failure=None, deferred=()):
    machines=stub_machine(monkeypatch,UNLOCKED_IMAGE_SHA256)
    original=cli.OT208Machine
    class Machine(original):
        def __init__(self,*a,**kw):
            super().__init__(*a,**kw)
            self.firmware=SimpleNamespace(data=b'explicit host routing double, never parsed as an image')
    monkeypatch.setattr(cli,'OT208Machine',Machine)
    windows=install_window(monkeypatch,actions) if actions is not None else []
    records=[]
    class Storage:
        def __init__(self,image,path,**kwargs):
            self.path=Path(path).resolve();self.last_flush_deferred=False
            self.kwargs=kwargs;self.sequence=iter(deferred)
            self.loaded = False
            records.append(('construct',self))
            assert self.path not in [Path(p).resolve() for p in kwargs['protected_inputs'] if p is not None]
        def restore(self,machine):
            assert machine.executed==0
            records.append(('restore',machine))
            self.loaded = True
            return True
        def flush(self,machine):
            records.append(('flush',machine))
            self.last_flush_deferred=next(self.sequence,False)
            if failure:raise OSError(failure)
            return False
        def snapshot(self):return {'path':str(self.path),'deferred':self.last_flush_deferred}
    import ot208.persistence
    monkeypatch.setattr(ot208.persistence,'OT208PersistentStorage',Storage)
    args=arguments(tmp_path,variant='alnl1-unlocked',stop_at='first-frame',window=actions is not None)
    args += ['--config', str(ROOT / 'profiles/ot208-unlocked.toml'),
             '--startup-settings', 'no-action', '--storage', str(tmp_path / 'phone.nv')]
    return machines,windows,records,args


def test_parser_supports_explicit_storage_and_shared_nvram_alias():
    args=cli.build_parser().parse_args(['external','--nvram','external.nv','--read-only-nvram'])
    assert args.storage==Path('external.nv') and args.storage_read_only


def test_locked_profile_and_readonly_without_storage_refuse_before_machine(tmp_path,monkeypatch):
    machines=stub_machine(monkeypatch,cli.FIRMWARE_SHA256)
    assert cli.main(arguments(tmp_path)+['--storage',str(tmp_path/'phone.nv')])==1
    assert cli.main(arguments(tmp_path)+['--storage-read-only'])==1
    assert machines==[]


def test_cold_restore_precedes_run_and_final_flush_uses_completed_boundary(tmp_path,monkeypatch):
    machines,_,records,args=setup(monkeypatch,tmp_path)
    assert cli.main(args)==0
    assert [row[0] for row in records]==['construct','restore','flush']
    assert records[1][1] is records[2][1] is machines[0] and machines[0].executed==1
    import json
    result=json.loads((tmp_path/'diagnostic.json').read_text())
    assert result['persistent_storage']['path']==str((tmp_path/'phone.nv').resolve())


def test_shared_reset_flushes_old_phone_and_restores_storage_to_new_reset(tmp_path,monkeypatch):
    machines,windows,records,args=setup(monkeypatch,tmp_path,actions=[None,'reset_requested','close'])
    assert cli.main(args)==0
    assert len(machines)==2 and windows[0].rebindings==[machines[1]]
    assert [m for event,m in records if event=='restore']==machines
    flushes=[m for event,m in records if event=='flush']
    assert machines[0] in flushes and machines[1] in flushes
    assert windows[0].closed


def test_complete_startup_archive_supplies_storage_without_cold_restore(tmp_path,monkeypatch):
    machines,_,records,args=setup(monkeypatch,tmp_path)
    def load(machine,path):
        # Labelled lifecycle fixture: regular archive integration has real tests.
        replacement=cli.OT208Machine(path,machine.profile,trace=lambda *a,**k:None,stop_at='first_native_frame')
        return replacement
    monkeypatch.setattr(cli,'load_state',load)
    assert cli.main(args+['--load-state',str(tmp_path/'whole-phone.ppst')])==0
    assert not [r for r in records if r[0]=='restore']
    assert [m for event,m in records if event=='flush']==[machines[1]]


def test_storage_failure_keeps_native_result_and_reports_separate_error(tmp_path,monkeypatch):
    _,_,_,args=setup(monkeypatch,tmp_path,failure='explicit durable failure')
    assert cli.main(args)==1
    import json
    result=json.loads((tmp_path/'diagnostic.json').read_text())
    assert result['result']=='first_native_frame' and result['error'] is None
    assert result['storage_error']=='explicit durable failure'


def test_pending_work_does_not_silently_reset_or_claim_durable_success(tmp_path,monkeypatch):
    machines,windows,records,args=setup(monkeypatch,tmp_path,
        actions=[None,'reset_requested','close'],deferred=[False,True])
    assert cli.main(args)==0
    assert len(machines)==1 and not windows[0].rebindings
    assert any('unfinished native' in text for text,_ in windows[0].notices)


@pytest.mark.parametrize('alias',['trace.jsonl','state.ppst'])
def test_storage_capture_or_state_alias_refuses_before_machine(tmp_path,monkeypatch,alias):
    machines,_,_,args=setup(monkeypatch,tmp_path)
    args=args[:-1]+[str(tmp_path/alias)]
    if alias=='state.ppst':args+=['--save-state',str(tmp_path/alias)]
    assert cli.main(args)==1 and machines==[]
