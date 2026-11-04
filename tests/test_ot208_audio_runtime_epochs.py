"""Manager orchestration doubles are synthetic; external tests use real actors."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208 import audio_runtime_epochs as module
from phoneemu.errors import Trap
from ot208.virtual_wt_stop_service import STOP_PC,STOP_COMMIT_PC,STOP_BYTE,_digest


class SyntheticActor:
    hook_pcs=(STOP_PC,STOP_COMMIT_PC,0x08188136)
    def __init__(self,serial,*,complete=False):
        self.cycle_serial=serial;self.complete=complete;self.instructions=[];self.stores=[];self.accepted=[]
        self._request={'synthetic':serial} if complete else None
        self._pre=self._idle=self._reply=None
        self._issued=False;self._event=7 if complete else 0
        self._fir=SimpleNamespace(_writes=[])
        self.deadline=None
    def snapshot(self):
        return dict(cycle_serial=self.cycle_serial,recorded_native_stop_requests=int(self._request is not None),
            issued_start_replies=int(self.complete),issued_test_inputs=2 if self.complete else 0,
            recorded_native_requests=int(self.complete),start_reply={'synthetic':True} if self.complete else None,
            sequence_pending=False,request=deepcopy(self._request))
    def observe_native_instruction(self,pc):self.instructions.append(pc);return True
    def observe_native_store(self,*args,**kwargs):self.stores.append((args,kwargs));return False
    def observe_native_request(self,*args,**kwargs):self.accepted.append((args,kwargs));return False
    def next_deadline(self):return self.deadline
    def advance(self,now=None):self.advanced=now;return True


@pytest.fixture
def synthetic(monkeypatch):
    """Isolated orchestration model; no emulated CPU or native acceptance claim."""
    f=SimpleNamespace(valid=True,built=[],partial=[],followups=[])
    m=SimpleNamespace(firmware=SimpleNamespace(data=b'explicit synthetic firmware double'),
        cpu=SimpleNamespace(reg=lambda n:0),read=lambda *a:pytest.fail('orchestration read guest RAM'),
        device_clock=lambda:0,publish_wt_stop_cycle_irq=lambda:pytest.fail('construction issued IRQ'))
    for name,serial in (('virtual_wt_stop_service',1),('virtual_second_wt_stop_service',2),
        ('virtual_third_wt_stop_service',3),('virtual_keytone_start',1),('virtual_second_keytone_start',2),
        ('virtual_keytone_cycle',3),('opaque_audio_off_control',1),('opaque_second_audio_off_control',2),
        ('opaque_third_audio_off_control',3),('analog_shutdown_output_cycle',3),
        ('native_audio_programming_cycle',4),('virtual_initial_playback_ack',0),
        ('analog_audio_power_request',0),('afe_pending_audio_start',0),('vbi_pending_audio_notification',0)):
        setattr(m,name,SyntheticActor(serial,complete=True))
    m.board=SimpleNamespace(sherif=SimpleNamespace(snapshot=lambda:{},known_words={},word_known_mask=lambda a:0,
        record_audio_ctrl2_cycle_clear=lambda **kw:f.partial.append(kw)))
    seed={name:SyntheticActor(4+(name=='program'),complete=True) for name in module.ALIASES}
    for name,alias in module.ALIASES.items():setattr(m,alias,seed[name])
    class SyntheticStop(SyntheticActor):
        def __init__(self,image,**kwargs):
            super().__init__(len(kwargs['completed_stop_snapshots'])+1)
            self.kwargs=kwargs;f.built.append(self)
        def observe_native_instruction(self,pc):
            self.instructions.append(pc);self._pre={'synthetic':pc}
            if not f.valid:raise Trap('explicit synthetic native guard rejection')
            return True
    class SyntheticOff(SyntheticActor):
        def __init__(self,image,**kwargs):
            super().__init__(kwargs['cycle_serial']);self.kwargs=kwargs
    def followup(machine,**kwargs):
        assert machine is m;f.followups.append(kwargs)
        n=kwargs['serial']
        return tuple(SyntheticActor(n+(name=='program')) for name in ('shutdown','program','tone','power'))
    monkeypatch.setattr(module,'VirtualWTStopCycle',SyntheticStop)
    monkeypatch.setattr(module,'OpaqueDSPAudioOffCycle',SyntheticOff)
    monkeypatch.setattr(module,'followup_resources',followup)
    f.machine,f.seed=m,seed
    f.manager=module.AudioRuntimeEpochManager(m,**{'seed_'+k:v for k,v in seed.items()},enabled=True)
    return f


def test_synthetic_fresh_pre_store_allocates_separate_ordered_owners_without_input(synthetic):
    f=synthetic;old=deepcopy([actor.snapshot() for actor in f.seed.values()])
    assert f.manager.observe_native_instruction(STOP_PC)
    assert len(f.manager.epochs)==2 and f.manager.active.serial==5
    assert f.manager.active.stop.instructions==[STOP_PC]
    assert f.manager.active.stop._request is None and f.manager.active.stop._event==0
    assert f.manager.active.stop.kwargs['completed_stop_snapshots'][-1]()==f.seed['stop'].snapshot()
    assert len(f.manager.active.stop.kwargs['completed_stop_snapshots'])==4
    assert len(f.manager.active.off.kwargs['prior_clear_snapshots'])==4
    assert f.followups[-1]['previous_shutdowns'][-1] is f.seed['shutdown']
    assert f.followups[-1]['previous_programs'][-1] is f.seed['program']
    assert all(getattr(f.machine,alias) is getattr(f.manager.active,name) for name,alias in module.ALIASES.items())
    assert [actor.snapshot() for actor in f.seed.values()]==old and f.partial==[]


@pytest.mark.parametrize('bad',['disabled','no-reply','no-start-budget','no-stop','wrong-pc'])
def test_synthetic_no_new_epoch_before_real_preconditions(synthetic,bad):
    f=synthetic;pc=STOP_PC
    if bad=='disabled':f.manager.enabled=False
    elif bad=='no-reply':f.seed['tone'].complete=False
    elif bad=='no-start-budget':f.seed['tone'].complete=False
    elif bad=='no-stop':f.seed['stop']._request=None
    else:pc=STOP_COMMIT_PC
    f.manager.observe_native_instruction(pc)
    assert len(f.manager.epochs)==1 and f.built==[] and f.followups==[]


def test_synthetic_guard_failure_discards_tentative_owner_atomically(synthetic):
    f=synthetic;f.valid=False
    before=deepcopy([actor.snapshot() for actor in f.seed.values()])
    with pytest.raises(Trap,match='synthetic native guard'):f.manager.observe_native_instruction(STOP_PC)
    assert len(f.manager.epochs)==1 and f.partial==[]
    assert all(getattr(f.machine,alias) is f.seed[name] for name,alias in module.ALIASES.items())
    assert [actor.snapshot() for actor in f.seed.values()]==before


def test_synthetic_each_epoch_retains_local_partial_publisher_not_future_alias(synthetic):
    f=synthetic;f.manager.observe_native_instruction(STOP_PC);second=f.manager.active
    second.stop._request={'synthetic':5};second.stop.complete=second.tone.complete=True
    f.manager.observe_native_instruction(STOP_PC)
    assert f.manager.active.serial==6 and len(f.manager.epochs)==3
    second.off.kwargs['record_partial'](value=0,pc=0x080D985C)
    assert f.partial==[dict(cycle_serial=5,request_sha256=_digest({'synthetic':5}),value=0,pc=0x080D985C)]
    assert f.manager.active.stop._request is None


def test_synthetic_past_cursor_observers_and_stop_retirements_are_not_reset(synthetic):
    f=synthetic;f.manager.observe_native_instruction(STOP_PC);active=f.manager.active
    f.seed['stop']._request['address']=STOP_BYTE
    f.manager.observe_sherif_write(0x58000200,2,7,pc=0x080D0000,sp=0x27FE4)
    assert len(f.seed['program'].accepted)==len(f.seed['tone'].accepted)==1
    assert len(active.program.accepted)==len(active.tone.accepted)==1
    f.manager.observe_native_store(STOP_BYTE,1,1,pc=STOP_PC,sp=0x27FE4)
    assert len(f.seed['stop'].stores)==1 and len(active.stop.stores)==1 and len(active.program.stores)==1
    assert f.seed['program'].stores==[] and f.seed['tone'].stores==[]
    for actor in (f.seed['stop'],f.seed['program'],f.seed['tone']):actor.instructions.clear()
    f.manager.observe_native_instruction(STOP_COMMIT_PC)
    assert all(actor.instructions==[] for actor in (f.seed['stop'],f.seed['program'],f.seed['tone']))


@pytest.mark.parametrize('address,width',[(0x127D9,1),(0x127D8,2),(0x127D8,4)])
def test_synthetic_retired_registered_player_receives_exact_overlapping_stores(synthetic,address,width):
    f=synthetic;f.seed['stop']._request['address']=0x127D9
    f.manager.observe_native_instruction(STOP_PC);active=f.manager.active
    f.manager.observe_native_store(address,width,0,pc=0x080E9158,sp=0x27FE4)
    assert f.seed['stop'].stores==[((address,width,0),dict(pc=0x080E9158,sp=0x27FE4))]
    assert len(active.stop.stores)==len(active.program.stores)==1
    assert f.seed['program'].stores==[]


@pytest.mark.parametrize('address,width',[(STOP_BYTE,1),(0x127D8,1),(0x127DA,2)])
def test_synthetic_retired_registered_player_ignores_disjoint_stores(synthetic,address,width):
    f=synthetic;f.seed['stop']._request['address']=0x127D9
    f.manager.observe_native_instruction(STOP_PC)
    f.manager.observe_native_store(address,width,0,pc=0x080E9158,sp=0x27FE4)
    assert f.seed['stop'].stores==[]


@pytest.mark.parametrize('bad',[None,True,'127D9'])
def test_synthetic_retired_player_missing_typed_address_is_diagnostic(synthetic,bad):
    f=synthetic;f.seed['stop']._request['address']=bad
    f.manager.observe_native_instruction(STOP_PC)
    with pytest.raises(Trap,match='captured stop byte'):
        f.manager.observe_native_store(STOP_BYTE,1,0,pc=0x080E9158,sp=0x27FE4)
    assert f.seed['stop'].stores==[]


def test_synthetic_only_active_deadline_and_event_actor_are_advanced(synthetic):
    f=synthetic;f.seed['stop'].deadline=100;assert f.manager.next_deadline()==100
    f.manager.observe_native_instruction(STOP_PC);f.manager.active.stop.deadline=200
    assert f.manager.next_deadline()==200 and f.manager.advance(200)
    assert f.manager.active.stop.advanced==200 and not hasattr(f.seed['stop'],'advanced')
    f.manager.enabled=False
    assert f.manager.next_deadline() is None and not f.manager.advance(300)


def test_synthetic_fresh_restore_scaffolds_do_not_create_tokens_or_adopt_aliases(synthetic):
    f=synthetic
    for actor in f.seed.values():actor._request=None
    f.manager.scaffold_for_restore(3)
    assert [row.serial for row in f.manager.epochs]==[4,5,6]
    assert all(row.stop._request is None and row.stop._pre is None for row in f.manager.epochs)
    assert f.partial==[] and all(getattr(f.machine,alias) is f.seed[name] for name,alias in module.ALIASES.items())
    f.manager.adopt_aliases()
    assert f.machine.virtual_wt_stop_cycle is f.manager.active.stop
    with pytest.raises(Trap):f.manager.scaffold_for_restore(4)


@pytest.mark.parametrize('count',[True,0,-1,1.5])
def test_restore_count_requires_exact_positive_integer(synthetic,count):
    with pytest.raises(ValueError):synthetic.manager.scaffold_for_restore(count)
    assert len(synthetic.manager.epochs)==1


def test_restore_scaffolding_refuses_held_request(synthetic):
    with pytest.raises(Trap,match='pristine'):synthetic.manager.scaffold_for_restore(2)
    assert len(synthetic.manager.epochs)==1


def test_hooks_cover_exact_existing_native_actor_sites():
    from ot208.virtual_wt_stop_cycle import VirtualWTStopCycle
    from ot208.native_audio_programming_epoch import NativeAudioProgrammingEpoch
    from ot208.virtual_keytone_epoch import VirtualKeytoneEpoch
    assert set(module.AudioRuntimeEpochManager.hook_pcs)==set(VirtualWTStopCycle.hook_pcs)|set(
        NativeAudioProgrammingEpoch.hook_pcs)|set(VirtualKeytoneEpoch.hook_pcs)


def test_real_constructor_scaffolds_are_unissued_and_never_read_or_run_guest():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not fw:pytest.skip('external unlocked image required')
    from dataclasses import replace
    from ot208.machine import OT208Machine
    from ot208.profile import load_profile
    from phoneemu.savestates import export_context
    m=OT208Machine(fw,replace(load_profile('profiles/ot208-unlocked.toml'),audio_cycle_policy='virtual-request-cycles'))
    before=(export_context(m.cpu.save(),m.cpu),m.instruction_clock(),m.device_clock(),bytes(m.uc.mem_read(0,0x1000)))
    seed={name:getattr(m,alias) for name,alias in module.ALIASES.items()}
    manager=module.AudioRuntimeEpochManager(m,**{'seed_'+k:v for k,v in seed.items()},enabled=True)
    m.read=lambda *args:pytest.fail('fresh actor scaffolding read guest RAM')
    manager.scaffold_for_restore(3)
    assert [row.serial for row in manager.epochs]==[4,5,6]
    for row in manager.epochs:
        assert row.stop.snapshot()['recorded_native_stop_requests']==0
        assert row.stop.snapshot()['issued_notifications']==0
        assert row.tone.snapshot()['issued_test_inputs']==0
        assert row.off.snapshot()['issued'] is False
        assert row.program.snapshot()['phase']=='unissued'
    assert (export_context(m.cpu.save(),m.cpu),m.instruction_clock(),m.device_clock(),bytes(m.uc.mem_read(0,0x1000)))==before
    assert all(getattr(m,alias) is seed[name] for name,alias in module.ALIASES.items())
