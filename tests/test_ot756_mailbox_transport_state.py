"""Bounded old mailbox restoration; no live guest or archive is repaired.

Normal replacement checks project only six pristine fields from controlled
saves. The scalar bank-replay fixture is explicitly nonglobal historical data,
not native execution, a queue, a pending event, or an asserted DSP completion.
"""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants

import pytest
from ot756_sim_state_helpers import legacy_projection

from test_ot756_mailbox_rx_state import project_legacy_window
from unicorn.arm_const import UC_ARM_REG_CP_REG

from ot756 import state
from phoneemu.savestates import CP15,CPU_FIELDS,StateGraph,_identity,_json,_matches_identity,export_context,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node,remove_pristine_transport,before_gif_configuration,DSP,SOURCE0
from test_ot756_queued_timer_mixed_ack import mixed_retirements


def protected(m):
    encoder=StateGraph(state);graph=encoder.capture(m)
    cpu=export_context(m.cpu.save())
    cpu['cp15']={name:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for name,reg in CP15.items()}
    return (cpu,deepcopy({k:getattr(m.cpu,k) for k in CPU_FIELDS}),graph,
        {name:sha256(blob).hexdigest() for name,blob in encoder.blobs.items()},
        tuple((r.snapshot(),sha256(m.read(r.base,r.size)).hexdigest()) for r in m.memory.descriptors))


def old_pair(m,manifest):
    legacy_projection(m,manifest)
    remove_pristine_transport(manifest['graph'])
    config=before_gif_configuration(m);config.update(state._QUEUED_ACK_OLD_POLICIES);config.update(state._MAILBOX_RX_POLICIES)
    manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()
    project_legacy_window(manifest['graph'])


@pytest.mark.parametrize('mixed',(False,True))
def test_closed_old_pair_replacement_and_current_resave_preserve_all_guest_state(controlled_library,tmp_path,mixed):
    m=mixed_retirements(controlled_library) if mixed else controlled_library
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    old_pair(m,manifest)
    old=tmp_path/'CONTROLLED-v3-v5.ppst';write_fixture(old,manifest,blobs)
    before=protected(m);clone=load_state(m,old)
    assert clone is not m and protected(clone)==before and protected(m)==before
    assert not hasattr(clone,'_legacy_dsp_restore')
    box=clone.board.dsp_mailbox
    assert box.bank==(0,)*127 and box.demand_word is box.demand_pending is None
    assert box.legacy_published==box.legacy_ready==0 and box.rx_requests==()
    path=tmp_path/'current-resave.ppst';saved=save_state(clone,path)
    assert saved['identity']==_identity(clone,state)
    assert protected(load_state(clone,path))==before


def old_scalar_values():
    # Deliberately nonglobal closed publication examples matching v3 grammar.
    packets=((0x045D,4,0x03BE,0xB000),(0x012B,0x027C,0xFF06),(0x027C,0xFF06),
             (0x035E,0x0300,0),(0x035E,0x0300,0xD0),(0x035E,0x0300,0xD0),(0x0243,0xE100))
    history=deque(maxlen=32);ready=deque(maxlen=32)
    for publication,packet in enumerate(packets,1):
        before=0 if publication==1 else 1 if publication==2 else 3 if publication==3 else publication+1
        history.append(dict(kind='deadline18' if publication==1 else 'mailbox-tx',generation=2 if publication==1 else publication-1,
            tcb=0x1F7C,frame_number=0,frame_count=0,packet=packet,header=len(packet)<<8|before,
            control=0x102 if publication==2 else 0x101,sequence=before+1,
            first_ticks=10*publication,first_epoch=publication,published_ticks=10*publication,published_epoch=publication))
        if publication>1:
            record=dict(generation=publication-1,trigger_ticks=10*(publication-1)+1,
                trigger_epoch=publication-1,retired_ticks=10*publication,retired_epoch=publication,publication_sequence=before+1)
            if publication>=5:record['packet']=packet
            ready.append(record)
    dsp=dict(phase='published',owner=None,published=7,sequence=9,header=0x208,control=0x101,
        staged={1:0xE100,0:0x0243},read_cursor=2,history=history,ready_generation=6,ready_serviced=6,
        ready_trigger=None,ready_event=None,ready_history=ready,rx_generation=0,rx_serviced=0,
        rx_phase='idle',rx_cursor=0,rx_owner=None,rx_trigger=None,rx_event=None,rx_receipt=None,rx_history=deque(maxlen=32))
    source=dict(phase='idle',kind=None,event=None,handler=None,inputs=None,ack=None,counter_program=None,
        mailbox_generation=6,mailbox_serviced=6,mailbox_acknowledged_generation=6,
        rx_generation=0,rx_serviced=0,rx_acknowledged_generation=0)
    return dsp,source


def test_legacy_bank_replay_retains_unarchived_tail_and_only_two_known_request_proofs():
    dsp,source=old_scalar_values();before=deepcopy((dsp,source))
    values=state._legacy_mailbox_values(dsp,source)
    assert values['bank'][:4]==(0x0243,0xE100,0xD0,0xB000)
    assert values['bank'][4:]==(0,)*123
    assert values['demand_word'] is values['demand_pending'] is None
    assert (values['legacy_published'],values['legacy_ready'])==(7,6)
    assert [r['publication'] for r in values['rx_requests']]==[2,3]
    assert [r['command_index'] for r in values['rx_requests']]==[1,0]
    assert all(r['format']=='legacy-v3' for r in values['rx_requests'])
    assert (dsp,source)==before


@pytest.mark.parametrize('field',sorted(state._DSP_TRANSPORT_FIELDS))
def test_current_identity_never_masks_missing_transport_fields_with_defaults(controlled_library,tmp_path,field):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst')
    del object_node(manifest['graph'],DSP)['attrs'][field]
    path=tmp_path/'CONTROLLED-current-missing.ppst';write_fixture(path,manifest,blobs)
    before=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('tx-owner','ready','rx','source0','new-field','hidden-bank','host-marker','bus'))
def test_old_identity_accepts_only_closed_old_schema_without_hidden_work(controlled_library,tmp_path,changed):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst');graph=manifest['graph']
    bank_node=deepcopy(graph['nodes'][object_node(graph,DSP)['attrs']['bank']['ref']])
    old_pair(m,manifest)
    dsp=object_node(graph,DSP)['attrs'];source=object_node(graph,SOURCE0)['attrs']
    machine=object_node(graph,'ot756.machine.OT756Machine')['attrs']
    if changed=='tx-owner':dsp['phase']='staging';dsp['owner']=deepcopy(machine['board'])
    elif changed=='ready':dsp['ready_generation']=1
    elif changed=='rx':dsp['rx_phase']='available'
    elif changed=='source0':source['phase']='due'
    elif changed=='new-field':dsp['demand_word']=None
    elif changed=='hidden-bank':graph['nodes'].append(bank_node)
    elif changed=='host-marker':machine['_legacy_dsp_restore']=True
    else:machine['device_transaction']=True
    path=tmp_path/'CONTROLLED-old-invalid.ppst';write_fixture(path,manifest,blobs)
    before=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_current_mutable_history_alias_rejects_without_adopting_replacement(controlled_library,tmp_path):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst')
    attrs=object_node(manifest['graph'],DSP)['attrs'];attrs['history']=deepcopy(attrs['ready_history'])
    path=tmp_path/'CONTROLLED-current-alias.ppst';write_fixture(path,manifest,blobs)
    before=protected(m)
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_pending_replacement_marker_is_unsaveable_and_never_serialized(controlled_library,tmp_path):
    m=controlled_library;m._legacy_dsp_restore=True;before=protected(m)
    path=tmp_path/'UNFINISHED-MIGRATION.ppst'
    with pytest.raises(ValueError,match='schema migration'):save_state(m,path)
    assert not path.exists() and m._legacy_dsp_restore is True and protected(m)==before
    del m._legacy_dsp_restore


@pytest.mark.parametrize('available',(False,True))
def test_only_joint_old_pair_is_appended_without_new_policy_cross_products(controlled_library,available):
    from dataclasses import replace
    m=controlled_library;m.profile=replace(m.profile,virtual_external_port=available)
    current=state.configuration(m);variants=before_sound_variants(m)
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    old=before_gif_configuration(m);old.update(state._QUEUED_ACK_OLD_POLICIES);old.update(state._MAILBOX_RX_POLICIES)
    assert len(variants)==(18 if available else 29) and variants[-17]==old
    identity=_identity(m,state)
    assert _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(old)).hexdigest()))
    for key,value in state._MAILBOX_RX_POLICIES.items():
        mixed=deepcopy(current);mixed[key]=value
        assert not _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(mixed)).hexdigest()))
    unsupported=deepcopy(current);unsupported.update(state._PRE_GENERAL_POLICIES)
    assert not _matches_identity(m,state,dict(identity,configuration_sha256=sha256(_json(unsupported)).hexdigest()))
