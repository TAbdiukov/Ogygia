"""Declared pre-RX mailbox schema; no runtime checkpoint or guest is repaired.

The positive cases project only pristine RX defaults from real current saves.
Full existing state, CPU, RAM and blobs remain unchanged under normal loading.
The new RX policy may arm later only through its separate native/epoch proof.
"""
from copy import deepcopy
from hashlib import sha256
import json
import zipfile

from ot756_sound_state_helpers import before_sound_variants

import pytest
from unicorn.arm_const import UC_ARM_REG_CP_REG
from ot756_sim_state_helpers import legacy_projection

from ot756 import state
from phoneemu.savestates import (_identity, _json, CPU_FIELDS, StateGraph, CP15,
                                export_context, load_state, save_state)
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_queued_timer_mixed_ack import mixed_retirements

DSP='ot756.dsp_mailbox.DspMailbox'
SOURCE0='ot756.source0_timer.Source0TimerIRQ'


def object_node(graph,cls):
    found=[n for n in graph['nodes'] if n.get('cls')==cls]
    assert len(found)==1
    return found[0]



def project_legacy_window(graph):
    """Declare only the pristine former constructor bookkeeping in old fixtures."""
    attrs=object_node(graph,'ot756.window_config.WindowConfig')['attrs']
    if 'phase' in attrs:
        assert set(attrs)==state._WINDOW_OLD_FIELDS
        return
    assert set(attrs)=={'machine','configuration'}
    bank=graph['nodes'][attrs['configuration']['ref']]
    assert bank['kind']=='dict' and bank['items']==[[0x06004844,0]]
    attrs.update(phase='control',step=0,pending=None,owner=None,control_token=None,
                 retired_control_sp=None,retired_range_sp=None)


def before_gif_configuration(machine):
    """Exact preceding complete configuration, without the new component key."""
    result=state._before_battery_configuration(state.configuration(machine));del result['gif_library_policy']
    result.update(state._QUEUED_ACK_CURRENT_POLICIES)
    result['nor_property_policy']=state._NOR_PROPERTY_PREVIOUS_POLICY
    return result


def remove_pristine_gif(graph):
    """Project only the unused new component from a controlled old fixture."""
    root=object_node(graph,'ot756.machine.OT756Machine')['attrs']
    if 'gif_library' not in root:return
    nodes=graph['nodes'];index=root['gif_library']['ref'];node=nodes[index]
    assert node['cls']=='ot756.rom_gif.GifLibrary' and node['path']==[['attr','gif_library']]
    attrs=node['attrs']
    assert set(attrs)=={'machine','calls','bytes_read','sessions','active','history'}
    assert attrs['calls']==attrs['bytes_read']==0 and attrs['active'] is None
    removed={index,attrs['sessions']['ref'],attrs['history']['ref']}
    assert nodes[attrs['sessions']['ref']]==dict(kind='dict',path=[['attr','gif_library'],['attr','sessions']],items=[])
    assert nodes[attrs['history']['ref']]==dict(kind='deque',path=[['attr','gif_library'],['attr','history']],maxlen=32,items=[])
    del root['gif_library']
    mapping={old:new for new,old in enumerate(i for i in range(len(nodes)) if i not in removed)}
    graph['nodes']=[n for i,n in enumerate(nodes) if i not in removed]
    def renumber(value):
        if type(value) is dict:
            if set(value)=={'ref'}:value['ref']=mapping[value['ref']]
            else:
                for item in value.values():renumber(item)
        elif type(value) is list:
            for item in value:renumber(item)
    renumber(graph)


def remove_legacy_queued_ack(graph):
    """Remove only the redundant ACK scalar from a genuinely closed fixture."""
    remove_pristine_gif(graph)
    source=object_node(graph,SOURCE0)['attrs']
    queued=object_node(graph,'ot756.queued_timer.QueuedTimerCounter')['attrs']
    assert source[state._SOURCE0_QUEUED_ACK_FIELD]==state._legacy_queued_ack_value(source,queued)
    del source[state._SOURCE0_QUEUED_ACK_FIELD]


def remove_pristine_transport(graph):
    """Controlled projection of only six pristine post-v3 constructor fields."""
    remove_legacy_queued_ack(graph)
    nodes=graph['nodes'];attrs=object_node(graph,DSP)['attrs']
    values={k:state._transport_graph_value(nodes,attrs[k]) for k in state._DSP_TRANSPORT_FIELDS}
    assert values==dict(bank=(0,)*127,demand_word=None,demand_pending=None,
                        legacy_published=0,legacy_ready=0,rx_requests=())
    used=set()
    def visit(value):
        if type(value) is dict:
            if set(value)=={'ref'}:
                index=value['ref']
                if index not in used:
                    used.add(index)
                    for item in nodes[index].values():visit(item)
            else:
                for item in value.values():visit(item)
        elif type(value) is list:
            for item in value:visit(item)
    visit(graph['root']);before=set(used)
    for key in state._DSP_TRANSPORT_FIELDS:del attrs[key]
    used.clear();visit(graph['root'])
    # Preserve deliberately orphaned old nodes used by malformed-archive tests.
    # Only this projection's newly unreachable constructor containers are removed.
    removed=before-used
    retained=set(range(len(nodes)))-removed
    prefix=[['attr','board'],['attr','dsp_mailbox']]
    assert all(nodes[i]['path'][:2]==prefix and len(nodes[i]['path'])>2
               and nodes[i]['path'][2] in [['attr',k] for k in state._DSP_TRANSPORT_FIELDS]
               for i in removed)
    mapping={old:new for new,old in enumerate(sorted(retained))}
    graph['nodes']=[nodes[i] for i in sorted(retained)]
    def renumber(value):
        if type(value) is dict:
            if set(value)=={'ref'}:value['ref']=mapping[value['ref']]
            else:
                for item in value.values():renumber(item)
        elif type(value) is list:
            for item in value:renumber(item)
    renumber(graph)

def remove_pristine_rx(graph):
    """Controlled old-schema fixture projection, never a production migration."""
    remove_pristine_transport(graph)
    nodes=graph['nodes'];dsp=object_node(graph,DSP)['attrs'];source=object_node(graph,SOURCE0)['attrs']
    assert all(type(dsp[k]) is int and dsp[k]==0 for k in ('rx_generation','rx_serviced','rx_cursor'))
    assert dsp['rx_phase']=='idle'
    assert all(dsp[k] is None for k in ('rx_trigger','rx_event','rx_owner','rx_receipt'))
    assert all(type(source[k]) is int and source[k]==0 for k in state._SOURCE0_RX_FIELDS)
    removed=dsp['rx_history']['ref'];node=nodes[removed]
    assert node==dict(kind='deque',path=[['attr','board'],['attr','dsp_mailbox'],['attr','rx_history']],maxlen=32,items=[])
    for key in state._DSP_RX_FIELDS:del dsp[key]
    for key in state._SOURCE0_RX_FIELDS:del source[key]
    nodes.pop(removed)
    def renumber(value):
        if type(value)is dict:
            if set(value)=={'ref'}:
                assert value['ref']!=removed
                if value['ref']>removed:value['ref']-=1
            else:
                for item in value.values():renumber(item)
        elif type(value)is list:
            for item in value:renumber(item)
    renumber(graph)


def capture(machine,path):
    save_state(machine,path)
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read('manifest.json')),{n:z.read(n) for n in z.namelist() if n!='manifest.json'}


def write_fixture(path,manifest,blobs):
    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json',_json(manifest))
        for name,data in blobs.items():z.writestr(name,data)


def protected(machine):
    encoder=StateGraph(state);graph=encoder.capture(machine)
    context=export_context(machine.cpu.save())
    context['cp15']={key:machine.uc.reg_read(UC_ARM_REG_CP_REG,reg) for key,reg in CP15.items()}
    return (context,
        deepcopy({key:getattr(machine.cpu,key) for key in CPU_FIELDS}),graph,
        {name:sha256(blob).hexdigest() for name,blob in encoder.blobs.items()},
        tuple((r.snapshot(),sha256(machine.read(r.base,r.size)).hexdigest()) for r in machine.memory.descriptors))


@pytest.mark.parametrize('mixed',(False,True),ids=('pristine','real-queued-and-deadline-retirements'))
def test_pre_rx_pair_loads_as_replacement_with_zero_rx_and_all_state_preserved(controlled_library,tmp_path,mixed):
    machine=mixed_retirements(controlled_library) if mixed else controlled_library
    manifest,blobs=capture(machine,tmp_path/'current.ppst')
    legacy_projection(machine,manifest)
    remove_pristine_rx(manifest['graph'])
    old=before_sound_variants(machine)[4]
    assert all(old[k]==v for k,v in state._MAILBOX_CURRENT_POLICIES.items())
    manifest['identity']['configuration_sha256']=sha256(_json(old)).hexdigest()
    project_legacy_window(manifest['graph'])
    path=tmp_path/'CONTROLLED-pre-rx.ppst';write_fixture(path,manifest,blobs)
    before=protected(machine);replacement=load_state(machine,path)
    assert replacement is not machine and protected(replacement)==before and protected(machine)==before
    box=replacement.board.dsp_mailbox;source=replacement.board.source0_timer
    assert box.rx_phase=='idle' and box.rx_history.maxlen==32 and not box.rx_history
    assert all(type(getattr(box,k)) is int and getattr(box,k)==0 for k in ('rx_generation','rx_serviced','rx_cursor'))
    assert all(getattr(box,k) is None for k in ('rx_trigger','rx_event','rx_owner','rx_receipt'))
    assert all(getattr(source,k)==0 for k in state._SOURCE0_RX_FIELDS)
    assert box.rx_history is not box.history and box.rx_history is not box.ready_history
    current=tmp_path/'normal-current-resave.ppst';saved=save_state(replacement,current)
    assert saved['identity']==_identity(replacement,state)
    assert protected(load_state(replacement,current))==before


@pytest.mark.parametrize('changed',('current-missing','old-has-rx','foreign-pair','old-hidden-container',
    'current-history-alias','old-machine-backref','unfinished-host-work'))
def test_rx_defaults_do_not_mask_foreign_or_corrupt_archive_schemas(controlled_library,tmp_path,monkeypatch,changed):
    machine=controlled_library;manifest,blobs=capture(machine,tmp_path/'current.ppst')
    graph=manifest['graph'];dsp=object_node(graph,DSP)['attrs'];source=object_node(graph,SOURCE0)['attrs']
    old=before_sound_variants(machine)[4]
    if changed=='current-missing':
        remove_pristine_rx(graph)
    elif changed=='current-history-alias':
        dsp['ready_history']=deepcopy(dsp['rx_history'])
    else:
        legacy_projection(machine,manifest)
        if changed=='old-has-rx':
            # A pre-RX identity cannot carry even a well-typed RX attribute.
            remove_pristine_rx(graph);object_node(graph,DSP)['attrs']['rx_cursor']=0
        elif changed=='old-hidden-container':
            # An orphan/default-looking RX container is also not old schema.
            orphan=deepcopy(graph['nodes'][dsp['rx_history']['ref']])
            remove_pristine_rx(graph);graph['nodes'].append(orphan)
        else:
            remove_pristine_rx(graph)
        if changed=='foreign-pair':
            old=dict(old);old['source0_timer_policy']=state.configuration(machine)['source0_timer_policy']
            monkeypatch.setattr(state,'construct',lambda *args:pytest.fail('foreign policy constructed'))
        elif changed=='old-machine-backref':
            object_node(graph,DSP)['attrs']['machine']=deepcopy(object_node(graph,'ot756.machine.OT756Machine')['attrs']['board'])
        elif changed=='unfinished-host-work':
            object_node(graph,'ot756.machine.OT756Machine')['attrs']['device_transaction']=True
        manifest['identity']['configuration_sha256']=sha256(_json(old)).hexdigest()
        project_legacy_window(manifest['graph'])
    path=tmp_path/'CONTROLLED-invalid-rx-schema.ppst';write_fixture(path,manifest,blobs)
    before=protected(machine)
    with pytest.raises(ValueError):load_state(machine,path)
    assert protected(machine)==before


def test_legacy_variant_catalog_preserves_compositions_and_omitted_false(controlled_library):
    machine=controlled_library;current=state.configuration(machine);configs=before_sound_variants(machine)
    assert configs[-1]==state._before_bank2_configuration(current)
    configs=configs[:-1]  # Keep the exact pinned pre-bank2 catalog below.
    assert current['profile']['virtual_external_port'] is False
    assert len(configs)==29 and len({_json(c) for c in configs})==29
    old_transport=before_gif_configuration(machine);old_transport.update(state._QUEUED_ACK_OLD_POLICIES)
    old_rx=dict(old_transport);old_rx.update(state._MAILBOX_RX_POLICIES)
    previous=dict(old_rx);previous.update(state._PRE_GENERAL_POLICIES)
    assert configs[-18]==previous and configs[-17]==old_rx and configs[-16]==old_transport
    preceding=dict(previous);preceding.update(state._MAILBOX_CURRENT_POLICIES)
    old=dict(preceding);old.update(state._MAILBOX_OLD_POLICIES)
    precard=dict(preceding);del precard['card_channel_config_policy']
    old_precard=dict(precard);old_precard.update(state._MAILBOX_OLD_POLICIES)
    four=dict(preceding);four['card_channel_config_policy']='ot756-native-card-channel-stored-bank-v1'
    declared=(old,precard,old_precard,four,preceding)
    # The available-link addition keeps these five exact compositions and
    # separately admits each historical profile that omitted the False option.
    # It does not combine policies or enable an available device on restore.
    omitted=[]
    for composition in (previous,*declared):
        candidate=deepcopy(composition)
        assert candidate['profile'].pop('virtual_external_port') is False
        assert 'external_link_policy' not in candidate
        omitted.append(candidate)
    assert configs[:-14]==(*declared,*omitted,previous,old_rx,old_transport,before_gif_configuration(machine))
    assert current==state.configuration(machine)
