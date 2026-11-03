"""Actual native BBPU store, installed virtual cut and external durable data."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.persistence import OT208PersistentStorage
from ot208.shutdown_lifecycle import digest
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state,export_context
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite
from tests.test_ot208_shutdown_sim_off_probe_machine import retained


@pytest.fixture(scope='module')
def source():
    firmware,state=(os.environ.get(k)for k in('OT208_UNLOCKED_FIRMWARE','OT208_RTC_POWER_OFF_PRE_STORE_STATE'))
    if not firmware or not state:pytest.skip('external image and genuine native pre-BBPU archive required')
    state=Path(state)
    assert sha256(state.read_bytes()).hexdigest()=='bc3cb8aec263a9a3c9f243aa1e70502ad3f65bdd4322de62949f0611057b8ded'
    profile=OT208Profile(**json.loads(state.with_name('diagnostic.json').read_text())['settings'])
    return firmware,state,profile


def phone(source,trace=None):
    return load_state(OT208Machine(source[0],source[2],trace=trace),source[1])


@pytest.fixture(scope='module')
def cut(source,tmp_path_factory):
    events=[]
    def trace(category,event,**fields):events.append((category,event,fields))
    m=phone(source,trace)
    before=dict(histories=retained(m),rtc=deepcopy(m.rtc.snapshot()),irq=deepcopy(m.interrupts.snapshot()),
        low=m.diagnostic_memory_read(0,0x100000),sram=m.diagnostic_memory_read(0x40000000,0xA000),
        contacts=deepcopy(m.keypad.snapshot()),keys=m.native_key_event_count,
        clock=(m.instruction_clock(),m.device_clock()),milestones=dict(m.milestones))
    events.clear()
    assert m.run(1,quantum=100)=='POWER_OFF'
    target=tmp_path_factory.mktemp('native-rtc-power-off')/'powered-off.ppst'
    save_state(m,target)
    return m,target,before,events


def test_prior_archive_adds_only_unissued_virtual_cut_with_complete_native_command_history(source):
    m=phone(source)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(227402970,551763802,0x080DC686)
    assert not m.powered_off and m.virtual_rtc_power_off._receipt is None
    assert m.virtual_rtc_power_off._lifecycle.__self__ is m.native_shutdown_lifecycle
    assert len(m.native_shutdown_lifecycle.snapshot()['calls'])==7
    assert len(m.native_shutdown_lifecycle.snapshot()['accepted_rtc_commands'])==1
    assert m.rtc.registers[0x80210000]==0x430E


def test_one_original_halfword_store_cuts_virtual_board_without_extra_input_or_completion(cut):
    m,_,before,events=cut
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(227402971,551763803,0x080DC688)
    assert m.powered_off and m.milestones.get('POWER_OFF')is True
    owner=m.virtual_rtc_power_off
    assert owner.snapshot()['power_off_events']==1
    assert owner.snapshot()['hardware_replies_guest_writes_irqs_and_storage_flushes']==0
    assert m.keypad.snapshot()==before['contacts'] and m.keypad.pressed==set()
    assert m.native_key_event_count==before['keys']
    assert m.interrupts.snapshot()==before['irq']
    assert m.diagnostic_memory_read(0,0x100000)==before['low']
    assert m.diagnostic_memory_read(0x40000000,0xA000)==before['sram']
    expected=deepcopy(before['rtc']);expected['registers'][0x80210000]=0x4308
    assert m.rtc.snapshot()==expected
    after=retained(m);old=deepcopy(before['histories'])
    old_lifecycle=old.pop('native_shutdown_lifecycle');new_lifecycle=after.pop('native_shutdown_lifecycle')
    assert after==old
    assert new_lifecycle['calls']==old_lifecycle['calls']
    assert new_lifecycle['accepted_rtc_commands'][:1]==old_lifecycle['accepted_rtc_commands']
    assert len(new_lifecycle['accepted_rtc_commands'])==2
    last=new_lifecycle['accepted_rtc_commands'][-1]
    assert(last['address'],last['width'],last['value'],last['pc'])==(0x80210000,2,0x4308,0x080DC686)
    assert last['after_rtc_sha256']==digest(m.rtc.snapshot())
    assert sum(category=='boot'and event=='virtual_rtc_power_off'for category,event,_ in events)==1
    owner.validate_state()


def test_off_archive_restores_full_graph_and_repeated_runs_freeze_guest_and_events(source,cut):
    m,path,_,_=cut
    events=[]
    clone=load_state(OT208Machine(source[0],m.profile,trace=lambda *a,**kw:events.append((a,kw))),path)
    proof=compare(m,clone);assert proof['equal'],proof['differences']
    context=lambda:export_context(clone.cpu.save(),clone.cpu)
    before=deepcopy((context(),clone.diagnostic('powered-off'),clone.virtual_rtc_power_off.snapshot()))
    events.clear()
    for _ in range(3):assert clone.run(10,quantum=100000)=='POWER_OFF'
    assert before==(context(),clone.diagnostic('powered-off'),clone.virtual_rtc_power_off.snapshot())
    assert events==[]
    assert clone.virtual_rtc_power_off._clock.__self__ is clone
    assert clone.virtual_rtc_power_off._rtc.__self__ is clone.rtc


def test_off_contacts_are_refused_without_keypad_irq_or_history_changes(source,cut):
    m=load_state(OT208Machine(source[0],source[2]),cut[1])
    before=deepcopy((m.keypad.snapshot(),m.interrupts.snapshot(),m.virtual_rtc_power_off.snapshot(),retained(m)))
    for pressed in(True,False):
        with pytest.raises(Trap,match='board is off'):m.set_contact(7,pressed)
    assert before==(m.keypad.snapshot(),m.interrupts.snapshot(),m.virtual_rtc_power_off.snapshot(),retained(m))


def test_post_native_nor_and_virtual_records_flush_atomically_then_restore_at_real_cold_reset(source,cut,tmp_path):
    m=cut[0];target=tmp_path/'native-off-storage.json'
    seed_hash=sha256(source[1].read_bytes()).hexdigest()
    store=OT208PersistentStorage(m.firmware.data,target,protected_inputs=(source[1],),firmware_root=source[0])
    assert store.flush(m) and store.commits==1 and not store.last_flush_deferred
    assert not store.flush(m) and store.commits==1
    old_registry=deepcopy(m.security.nvram_codec._registry)
    old_paths=deepcopy(m.security.nvram_codec._paths)
    assert old_registry and old_paths
    cold=OT208Machine(source[0],source[2])
    attached=OT208PersistentStorage(cold.firmware.data,target,protected_inputs=(source[1],),firmware_root=source[0])
    assert attached.restore(cold)
    assert cold.instruction_clock()==cold.device_clock()==0 and not cold.powered_off
    assert bytes(cold.flash_bus.baseline)==bytes(m.flash_bus.baseline)
    assert cold.read(cold.flash_bus.base+0x3A0000,0x58000)==bytes(m.flash_bus.baseline[0x3A0000:0x3F8000])
    codec=cold.security.nvram_codec
    assert codec._registry==old_registry and codec._paths==old_paths
    assert codec.completed_encryptions==codec.completed_decryptions==codec._sequence==0
    assert cold.firmware.data==m.firmware.data
    assert sha256(source[1].read_bytes()).hexdigest()==seed_hash
    m.virtual_rtc_power_off.validate_state()
    # This proves durable bytes and ownership at reset, not a second boot/UI.


@pytest.mark.parametrize('bad',['root','receipt','milestone','authority'])
def test_current_power_off_archive_cannot_omit_any_closed_state_or_authority(source,cut,tmp_path,bad):
    m,path,_,_=cut
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad=='root':del root['virtual_rtc_power_off']
        elif bad=='receipt':del nodes[root['virtual_rtc_power_off']['ref']]['attrs']['_receipt']
        elif bad=='authority':del nodes[root['rtc']['ref']]['attrs']['registers']
        else:del root['milestones']
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],m.profile),target)
