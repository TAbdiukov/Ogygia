"""Installed final SIM mask: original code, complete external state and no input."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def source():
    firmware=os.environ.get('OT208_UNLOCKED_FIRMWARE')
    path=os.environ.get('OT208_SHUTDOWN_SIM_OFF_STATE')
    if not path and os.environ.get('OT208_SHUTDOWN_SIM_OFF_CAPTURE'):
        path=str(Path(os.environ['OT208_SHUTDOWN_SIM_OFF_CAPTURE'])/'pre-boundary.ppst')
    if not firmware or not path:
        pytest.skip('external image and genuine final-shutdown SIM pre-read archive required')
    path=Path(path)
    profile=OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    return firmware,path,profile


def phone(source):
    return load_state(OT208Machine(source[0],source[2]),source[1])


def retained(m):
    names=('virtual_sim_no_atr','virtual_sim_deactivation','virtual_sim_initial_retries',
        'opaque_sim_diagnostics','opaque_sim_retry_status',
        'virtual_initial_playback_ack','virtual_keytone_start','virtual_second_keytone_start',
        'audio_runtime_epochs','analog_audio_power_request','shutdown_audio_programming',
        'virtual_shutdown_audio_start','virtual_shutdown_wt_stop','opaque_shutdown_audio_off_cycle',
        'opaque_shutdown_analog_power','opaque_shutdown_analog_low2','analog_shutdown_final_zero',
        'virtual_shutdown_final_off','opaque_afe_final_shutdown_clear','native_shutdown_lifecycle')
    result={name:getattr(m,name).snapshot()for name in names}
    result['sim_retry_configuration']=m.board.sim_startup.retry_configuration_snapshot()
    return deepcopy(result)


@pytest.fixture(scope='module')
def finished(source,tmp_path_factory):
    m=phone(source)
    before=dict(histories=retained(m),sim=deepcopy(m.board.sim_startup.snapshot()),
        irq=deepcopy(m.interrupts.snapshot()),low=m.diagnostic_memory_read(0,0x100000),
        sram=m.diagnostic_memory_read(0x40000000,0xA000),contacts=deepcopy(m.keypad.snapshot()),
        admissions=m.instruction_clock(),device=m.device_clock(),keys=m.native_key_event_count)
    def stop(cpu,pc,size,user):
        if m.pending is None:
            m.pending=('stop','native_shutdown_sim_fast_return');cpu.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080F6DD8,end=0x080F6DD8)
    try:assert m.run(1,quantum=100)=='native_shutdown_sim_fast_return'
    finally:m.uc.hook_del(hook)
    path=tmp_path_factory.mktemp('shutdown-sim-fast-return')/'complete.ppst'
    save_state(m,path)
    return m,path,before


def test_exact_older_archive_adds_only_fresh_observer_and_bound_current_owners(source):
    m=phone(source)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(221963901,546324733,0x0817EE8A)
    actor=m.opaque_shutdown_sim_off_probe
    assert actor.enabled and not actor.snapshot()['issued']
    assert actor._retry.__self__ is m.virtual_sim_initial_retries
    assert actor._cleanup.__self__ is m.opaque_afe_final_shutdown_clear
    assert actor._zero.__self__ is m.analog_shutdown_final_zero
    assert actor._sim.__self__ is m.board.sim_startup
    assert actor._read.__self__ is m
    assert actor.snapshot()['guest_writes_card_data_irqs_and_new_virtual_inputs']==0


def test_real_native_mask_fast_return_preserves_every_prior_budget_and_authority(finished):
    m,_,before=finished
    assert m.cpu.reg(15)==0x080F6DD8 and m.cpu.reg(0)==0
    assert m.instruction_clock()-before['admissions']==5
    assert m.device_clock()-before['device']==m.instruction_clock()-before['admissions']
    actor=m.opaque_shutdown_sim_off_probe
    assert actor.snapshot()['issued'] and actor.snapshot()['completed']
    assert not actor.sequence_pending and m._active_opaque_control is None
    assert actor.snapshot()['physical_full_control_known_mask']==0
    assert m.board.sim_startup.snapshot()==before['sim']
    assert m.board.sim_startup.snapshot()['control_knowledge']['accepted_writes']==12
    assert m.interrupts.snapshot()==before['irq']
    assert retained(m)==before['histories']
    assert m.diagnostic_memory_read(0,0x100000)==before['low']
    assert m.diagnostic_memory_read(0x40000000,0xA000)==before['sram']
    assert m.keypad.snapshot()==before['contacts'] and m.keypad.pressed==set()
    assert m.native_key_event_count==before['keys']
    assert m.native_shutdown_lifecycle.snapshot()['calls']==[]


def test_complete_normal_archive_restores_identical_graph_and_fresh_observer_callbacks(source,finished):
    m,path,_=finished
    clone=load_state(OT208Machine(source[0],m.profile),path)
    proof=compare(m,clone)
    assert proof['equal'],proof['differences']
    actor=clone.opaque_shutdown_sim_off_probe
    actor.validate_state()
    assert actor._retry.__self__ is clone.virtual_sim_initial_retries
    assert actor._cleanup.__self__ is clone.opaque_afe_final_shutdown_clear
    assert actor._sim.__self__ is clone.board.sim_startup
    assert actor._diagnostic_read.__self__ is clone


def test_unrelated_and_later_full_reads_remain_diagnostic_without_more_credit(source,finished):
    _,path,_=finished
    m=load_state(OT208Machine(source[0],source[2]),path)
    before=deepcopy((m.opaque_shutdown_sim_off_probe.snapshot(),m.virtual_sim_initial_retries.snapshot(),
        m.board.sim_startup.snapshot(),m.interrupts.snapshot()))
    with pytest.raises(Trap):m.board.read(0x80140000,2)
    assert before==(m.opaque_shutdown_sim_off_probe.snapshot(),m.virtual_sim_initial_retries.snapshot(),
        m.board.sim_startup.snapshot(),m.interrupts.snapshot())


@pytest.mark.parametrize('actor',['actual-shutdown-mask','isolated-completed-dma-fence'])
def test_pending_store_free_owner_rejects_before_an_earlier_output_actor_can_mutate(source,actor,monkeypatch):
    """Synthetic eligible-output sentinel tests ordering, not hardware behavior."""
    m=phone(source)
    if actor=='actual-shutdown-mask':
        assert m.board.read(0x80140000,2)==0
        assert m._active_opaque_control is m.opaque_shutdown_sim_off_probe
        message='shutdown retained SIMOFF probe'
    else:
        def forbid(*args,**kwargs):raise Trap('isolated completed DMA fence rejects a foreign store')
        # Dispatch-only double: no native receipt/eligibility is fabricated.
        pending=SimpleNamespace(sequence_pending=True,write_override=forbid)
        monkeypatch.setattr(m,'opaque_completed_sim_dma_fence',pending)
        monkeypatch.setattr(m,'_active_opaque_control',pending)
        message='isolated completed DMA fence'
    calls=[]
    def earlier(*args,**kwargs):
        calls.append(args)
        pytest.fail('an earlier output actor ran before the pending store-free guard')
    monkeypatch.setattr(m.analog_shutdown_final_zero,'write_override',earlier)
    before=deepcopy((m.board.config,m.interrupts.snapshot(),m.board.sim_startup.snapshot(),retained(m)))
    with pytest.raises(Trap,match=message):m.board.write(0x80000318,2,0x1000)
    assert calls==[]
    assert before==(m.board.config,m.interrupts.snapshot(),m.board.sim_startup.snapshot(),retained(m))


@pytest.mark.parametrize('bad',['root','entry','frame','proof'])
def test_current_archive_cannot_drop_any_new_scalar_or_original_source(source,finished,tmp_path,bad):
    m,path,_=finished
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='root':del root['opaque_shutdown_sim_off_probe']
        else:del nodes[root['opaque_shutdown_sim_off_probe']['ref']]['attrs']['_'+bad]
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],m.profile),target)
