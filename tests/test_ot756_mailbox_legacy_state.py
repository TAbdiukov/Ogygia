"""Declared old idle-mailbox schema compatibility; no guest checkpoint replay.

Pure schema negatives use a deliberately nonglobal minimal graph. The one
controlled loader case starts from genuine accepted queued/deadline retirements,
encodes their state in the old schema and proves normal replacement loading.
"""
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace
import json
import zipfile

from ot756_sound_state_helpers import before_sound_variants

import pytest
from unicorn.arm_const import UC_ARM_REG_CP_REG
from ot756_sim_state_helpers import legacy_projection

from test_ot756_mailbox_rx_state import project_legacy_window

from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import (_identity,_json,_matches_identity,CP15,export_context,load_state,save_state)
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import remove_pristine_rx,before_gif_configuration
from test_ot756_queued_timer_mixed_ack import mixed_retirements


def graph_fixture():
    def obj(cls,path,attrs):return dict(kind='object',cls=cls,path=path,attrs=attrs)
    dp=[['attr','board'],['attr','dsp_mailbox']];sp=[['attr','board'],['attr','source0_timer']]
    dsp=dict(machine={'ref':0},phase='idle',owner=None,staged={'ref':4},read_cursor=0,
             header=None,control=None,sequence=0,published=0,history={'ref':5},receipt=None)
    source={k:None for k in state._SOURCE0_OLD_FIELDS}
    source.update(machine={'ref':0},phase='idle',last_ticks=1,last_epoch=1,generation=0,serviced=0,
        counter_generation=0,counter_serviced=0,counter_acknowledged_generation=0,history={'ref':6})
    nodes=[obj('ot756.machine.OT756Machine',[],dict(board={'ref':1},pending=None,device_transaction=None)),
        obj('ot756.board.Board',[['attr','board']],dict(machine={'ref':0},dsp_mailbox={'ref':2},source0_timer={'ref':3})),
        obj('ot756.dsp_mailbox.DspMailbox',dp,dsp),obj('ot756.source0_timer.Source0TimerIRQ',sp,source),
        dict(kind='dict',path=dp+[['attr','staged']],items=[]),
        dict(kind='deque',path=dp+[['attr','history']],maxlen=32,items=[]),
        dict(kind='deque',path=sp+[['attr','history']],maxlen=32,items=[])]
    return dict(graph=dict(root={'ref':0},nodes=nodes),memory=[dict(base=0,name='OT756 remapped low RAM')])


@pytest.mark.parametrize('changed',('active','bool-zero','nonempty','aliased-history','new-old-mix','source-active','backref','current-missing'))
def test_malformed_mailbox_schema_rejects_before_remap_without_mutating_manifest(changed):
    manifest=graph_fixture();nodes=manifest['graph']['nodes'];legacy=True
    if changed=='active':nodes[2]['attrs']['phase']='published'
    elif changed=='bool-zero':nodes[2]['attrs']['published']=False
    elif changed=='nonempty':nodes[4]['items']=[[0,0x45D]]
    elif changed=='aliased-history':nodes[3]['attrs']['history']={'ref':5}
    elif changed=='new-old-mix':nodes[2]['attrs']['ready_generation']=0
    elif changed=='source-active':nodes[3]['attrs']['phase']='due'
    elif changed=='backref':nodes[2]['attrs']['machine']={'ref':1}
    else:legacy=False
    machine=SimpleNamespace(profile=OT756Profile());remaps=[];machine.remap=lambda:remaps.append(True)
    config=before_sound_variants(machine)[0] if legacy else state.configuration(machine)
    manifest['identity']=dict(configuration_sha256=sha256(_json(config)).hexdigest())
    before=deepcopy(manifest)
    with pytest.raises(ValueError):state.prepare_memory(machine,manifest)
    assert manifest==before and not remaps


def test_only_the_joint_old_policy_pair_is_an_identity_variant():
    m=SimpleNamespace(profile=OT756Profile(),firmware=SimpleNamespace(sha256='a'*64),
                      cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    current=state.configuration(m);legacy=before_sound_variants(m)
    assert legacy[-1]==state._before_bank2_configuration(current)
    legacy=legacy[:-1]  # Keep the exact pinned pre-bank2 catalog below.
    assert len(legacy)==29
    old_transport=before_gif_configuration(m);old_transport.update(state._QUEUED_ACK_OLD_POLICIES)
    old_rx=dict(old_transport);old_rx.update(state._MAILBOX_RX_POLICIES)
    previous=dict(old_rx);previous.update(state._PRE_GENERAL_POLICIES)
    assert legacy[-18]==previous and legacy[-17]==old_rx and legacy[-16]==old_transport and legacy[-15]==before_gif_configuration(m)
    assert all(c['profile']['virtual_external_port'] is False for c in legacy[:5])
    omitted=[]
    for c in (previous,*legacy[:5]):
        historical=deepcopy(c)
        assert historical['profile'].pop('virtual_external_port') is False
        omitted.append(historical)
    assert legacy[5:11]==tuple(omitted)
    preceding=dict(previous);preceding.update(state._MAILBOX_CURRENT_POLICIES)
    assert legacy[4]==preceding
    old_four=dict(preceding);old_four['card_channel_config_policy']='ot756-native-card-channel-stored-bank-v1'
    assert legacy[3]==old_four
    pre_card=dict(preceding);del pre_card['card_channel_config_policy']
    assert legacy[1]==pre_card
    old_pre_card=dict(pre_card);old_pre_card.update(state._MAILBOX_OLD_POLICIES)
    assert legacy[2]==old_pre_card
    assert {k:v for k,v in previous.items() if k not in state._MAILBOX_OLD_POLICIES}=={
        k:v for k,v in legacy[0].items() if k not in state._MAILBOX_OLD_POLICIES}
    expected=_identity(m,state)
    old=dict(expected,configuration_sha256=sha256(_json(legacy[0])).hexdigest())
    assert _matches_identity(m,state,old)
    for key in state._MAILBOX_OLD_POLICIES:
        mixed=deepcopy(current);mixed[key]=state._MAILBOX_OLD_POLICIES[key]
        assert not _matches_identity(m,state,dict(expected,configuration_sha256=sha256(_json(mixed)).hexdigest()))
    for key in ('machine','firmware_sha256','backend','backend_version','cpu','adapter_version'):
        wrong=deepcopy(old);wrong[key]='foreign'
        assert not _matches_identity(m,state,wrong)
    assert state.configuration(m)==current


def protected(m):
    fields=lambda obj:deepcopy({k:v for k,v in vars(obj).items() if k not in ('machine','firmware','trace')})
    context=export_context(m.cpu.save())
    context['cp15']={key:m.uc.reg_read(UC_ARM_REG_CP_REG,reg) for key,reg in CP15.items()}
    return (context,tuple((r.base,sha256(m.read(r.base,r.size)).hexdigest()) for r in m.memory.descriptors),
        tuple(fields(obj) for obj in (m.board.dsp_mailbox,m.board.source0_timer,m.board.queued_timer,m.board.deadline_timer,m.board.frame_clock)),
        m.board.interrupts.snapshot(),m.flash.snapshot(),m.board.timers.elapsed_ticks,m.board.timers.epochs,m.pending,m.device_transaction)


def test_old_idle_schema_load_preserves_real_mixed_timer_history_and_all_guest_state(controlled_library,tmp_path):
    m=mixed_retirements(controlled_library)
    assert [(r['kind'],r['generation']) for r in m.board.source0_timer.history]==[('queued25',2),('deadline18',1)]
    current=tmp_path/'CONTROLLED-current.ppst';save_state(m,current)
    with zipfile.ZipFile(current) as z:
        manifest=json.loads(z.read('manifest.json'));blobs={name:z.read(name) for name in z.namelist() if name!='manifest.json'}
    legacy_projection(m,manifest)
    remove_pristine_rx(manifest['graph'])
    nodes=manifest['graph']['nodes']
    dsp=next(n['attrs'] for n in nodes if n.get('cls')=='ot756.dsp_mailbox.DspMailbox')
    source=next(n['attrs'] for n in nodes if n.get('cls')=='ot756.source0_timer.Source0TimerIRQ')
    unused=dsp['ready_history']['ref']
    for key in state._DSP_ADDED_FIELDS:del dsp[key]
    for key in state._SOURCE0_ADDED_FIELDS:del source[key]
    nodes.pop(unused)
    def renumber(value):
        if type(value) is dict:
            if set(value)=={'ref'}:
                assert value['ref']!=unused
                if value['ref']>unused:value['ref']-=1
            else:
                for item in value.values():renumber(item)
        elif type(value) is list:
            for item in value:renumber(item)
    renumber(manifest['graph'])
    manifest['identity']['configuration_sha256']=sha256(_json(before_sound_variants(m)[0])).hexdigest()
    project_legacy_window(manifest['graph'])
    legacy=tmp_path/'CONTROLLED-synthetic-old-schema.ppst'
    with zipfile.ZipFile(legacy,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json',_json(manifest))
        for name,data in blobs.items():z.writestr(name,data)
    before=protected(m);restored=load_state(m,legacy)
    assert restored is not m and protected(restored)==before and protected(m)==before
    box=restored.board.dsp_mailbox;s0=restored.board.source0_timer
    assert box.history is not box.ready_history and not box.ready_history
    assert box.ready_generation==box.ready_serviced==s0.mailbox_generation==s0.mailbox_serviced==s0.mailbox_acknowledged_generation==0
    assert box.ready_trigger is box.ready_event is None
    saved=tmp_path/'CONTROLLED-normal-current-resave.ppst';manifest=save_state(restored,saved)
    assert manifest['identity']==_identity(restored,state)
    assert protected(load_state(restored,saved))==before
