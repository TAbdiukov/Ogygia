"""Scalar historical NOR receipts and current writer-ABI state separation.

Old count1 records below are explicit controlled archive metadata, not a
claim that the current general service emitted an old row or executed a boot.
The current row uses the real copied-instruction prepare/apply path from the
retained controlled writer fixture. No guest NOR write is synthesized here.
"""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants

import pytest

from ot756 import state
from ot756.nor_byte_tail import (NorByteTail, PC, CALLER, LEGACY_FAMILY, TAIL_KIND,
    GENERAL_FAMILY, GENERAL_HISTORY_KEYS)
from phoneemu.savestates import _identity, _json, _matches_identity, load_state, save_state
from ot756_sim_state_helpers import legacy_projection
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture, write_fixture, object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_f804_state import (configured, EXPECTED_CATALOG, PRIOR_CURRENT, PREVIOUS_GIF,
    PREVIOUS_NOR, PRE_BATTERY, PREVIOUS_FULL)
from test_ot756_nested_irq_state import PREVIOUS_WINDOW, PREVIOUS_COMPLETE
from test_ot756_deadline_latch_state import PREVIOUS_LATCH
from test_ot756_nor_byte_tail import seed, S, TCB, TARGET
from test_ot756_source0_nested import build_nested_source0
from test_ot756_mailbox_source0_generic import advance, finish, POLL


CLASS='ot756.nor_byte_tail.NorByteTail'
PREVIOUS_CORE={
    (False,False):'0874277b18d6ed5dc63dd4cc7fd7df4bfa2b5076e7ee80bc0ce5354995a004f6',
    (False,True):'f80cb9d5670df4bed69157f781ac4fe54216fe0c672d52ff2a199d272fcd7507',
    (True,False):'82634bcf4ffab0388ec55366660b7b94799b0830e687cdfce0ed47c7842a24c4',
    (True,True):'7bd858040db225c8f10fb10f872fc7b46ec987c30cbbe716abd1ce63c8861655',
}


def previous_identity(m,manifest):
    legacy_projection(m,manifest)
    previous=state._before_nor_lane_configuration(state.configuration(m))
    assert previous==before_sound_variants(m)[:-1][-7]
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()


def historical(m,*,aged=False):
    """Explicit valid v6 scalars, with no expired-frame or allocator lease."""
    row=dict(kind=TAIL_KIND,family=LEGACY_FAMILY,pc=PC,next_pc=PC+2,caller=CALLER,
        sp=S,tcb=TCB,target=TARGET,buffer=S+0xC4,payload=0x7F,result=0)
    m.nor_byte_tail.calls=116 if aged else 1
    m.nor_byte_tail.history=deque((dict(row) for _ in range(32 if aged else 1)),maxlen=32)
    m.nor_byte_tail._legacy_validate_state()
    return m


def current_writer(m,*,mixed=False,apply=True):
    seed(m)
    if mixed:historical(m)
    if apply:
        box=m.nor_byte_tail;prepared=box.prepare(PC,2)
        assert prepared is not None
        box.apply(prepared)
        assert box.history[-1]['family']==GENERAL_FAMILY
        assert set(box.history[-1])==GENERAL_HISTORY_KEYS
    return m


@pytest.mark.parametrize('available',(False,True))
@pytest.mark.parametrize('battery',(False,True))
def test_exact22_or11_complete_prefix_and_single_v6_append(available,battery):
    m=configured(available,battery);current=state._before_card_transport_configuration(state.configuration(m))
    variants=before_sound_variants(m);key=str(available).lower()
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    expected=[*EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key],PREVIOUS_NOR[key],
        PRE_BATTERY[key],PREVIOUS_FULL[available,battery],PREVIOUS_WINDOW[available,battery],
        PREVIOUS_COMPLETE[available,battery],PREVIOUS_LATCH[available,battery]]
    assert [sha256(_json(c)).hexdigest() for c in variants[:-7]]==expected
    assert len(variants)==(18 if available else 29)
    assert sha256(_json(variants[-7])).hexdigest()==PREVIOUS_CORE[available,battery]
    assert {k for k in current if current[k]!=variants[-7][k]}=={'nor_byte_tail_policy'}
    for previous in variants:
        assert _matches_identity(m,state,dict(_identity(m,state),
            configuration_sha256=sha256(_json(previous)).hexdigest()))


@pytest.mark.parametrize('changed',('old-deadline','old-source0','old-window','foreign-tail'))
def test_new_tail_does_not_offer_unlisted_policy_crossproducts(changed):
    m=configured();config=state.configuration(m)
    if changed=='old-deadline':config['deadline_timer_policy']=state._DEADLINE_LATCH_PREVIOUS_POLICY
    elif changed=='old-source0':config['source0_timer_policy']=state._NESTED_IRQ_PREVIOUS_POLICIES['source0_timer_policy']
    elif changed=='old-window':config['window_config_policy']=state._WINDOW_PREVIOUS_POLICY
    else:config['nor_byte_tail_policy']+='-unknown'
    assert not _matches_identity(m,state,dict(_identity(m,state),
        configuration_sha256=sha256(_json(config)).hexdigest()))


@pytest.mark.parametrize('stage',('pristine','legacy-one','legacy-aged','nested-selected','nested-retired'))
def test_old_v6_journal_and_selected_irq_restore_and_resave_without_mutation(controlled_library,tmp_path,stage):
    m=controlled_library
    if stage.startswith('legacy-'):historical(m,aged=stage=='legacy-aged')
    elif stage.startswith('nested-'):
        historical(m);build_nested_source0(m,POLL)
        if stage=='nested-selected':
            # This active owner predates the separate native power-byte sample.
            del m.board.source0_timer.handler['power_native_before']
        else:
            finish(m)
            # finish retires its last instruction through direct cpu.run.
            # Observe a positive device epoch before projecting the dormant
            # SIM out of this controlled legacy archive. Its new provider
            # then adopts the same actual CPU-entry clock origin on load.
            advance(m)
            # The legacy archive omits the dormant sound provider too.
            # Join its clock after this fixture's manual device advance.
            m.board.sound.observe_epoch()
    manifest,blobs=capture(m,tmp_path/'current.ppst');previous_identity(m,manifest)
    path=tmp_path/'CONTROLLED-previous-nor-v6.ppst';write_fixture(path,manifest,blobs)
    before=protected(m);replacement=load_state(m,path)
    assert replacement is not m and protected(replacement)==before==protected(m)
    assert replacement.nor_byte_tail.history==m.nor_byte_tail.history
    assert replacement.nor_byte_tail.calls==m.nor_byte_tail.calls
    current=tmp_path/'current-resave.ppst';saved=save_state(replacement,current)
    assert saved['identity']==_identity(replacement,state)
    resumed=load_state(replacement,current);assert protected(resumed)==before
    if stage=='nested-selected':finish(resumed)
    assert protected(m)==before


@pytest.mark.parametrize('stage',('before','after','mixed'))
def test_current_general_writer_and_mixed_history_roundtrip_exactly(controlled_library,tmp_path,stage):
    m=current_writer(controlled_library,mixed=stage=='mixed',apply=stage!='before')
    before=protected(m);path=tmp_path/'CONTROLLED-current-writer.ppst';save_state(m,path)
    replacement=load_state(m,path)
    assert replacement is not m and protected(replacement)==before==protected(m)
    if stage=='before':
        box=replacement.nor_byte_tail;box.apply(box.prepare(PC,2))
        assert box.history[-1]['family']==GENERAL_FAMILY
    else:
        resave=tmp_path/'current-resave.ppst';save_state(replacement,resave)
        assert protected(load_state(replacement,resave))==before
    assert protected(m)==before


@pytest.mark.parametrize('changed',('new-family','forged-old-name','invalid-old-result'))
def test_old_identity_requires_the_exact_legacy_row_grammar_before_mapping(
        controlled_library,tmp_path,monkeypatch,changed):
    m=historical(controlled_library) if changed=='invalid-old-result' else current_writer(controlled_library)
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    assert protected(load_state(m,tmp_path/'current.ppst'))==protected(m)
    previous_identity(m,manifest)
    a=object_node(manifest['graph'],CLASS)['attrs'];nodes=manifest['graph']['nodes']
    row=nodes[nodes[a['history']['ref']]['items'][0]['ref']]
    if changed=='forged-old-name':next(p for p in row['items'] if p[0]=='family')[1]=LEGACY_FAMILY
    elif changed=='invalid-old-result':next(p for p in row['items'] if p[0]=='result')[1]=1
    path=tmp_path/'CONTROLLED-invalid-old-row.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *args:pytest.fail('old NOR row reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('changed',('calls-bool','missing-history','extra-cache','machine-bool',
    'foreign-machine','history-alias','row-alias','hidden-data','result-bool','unknown-family'))
def test_current_scalar_graph_rejects_before_memory_and_preserves_original(
        controlled_library,tmp_path,monkeypatch,changed):
    m=current_writer(controlled_library,mixed=True);manifest,blobs=capture(m,tmp_path/'current.ppst')
    assert protected(load_state(m,tmp_path/'current.ppst'))==protected(m)
    graph=manifest['graph'];nodes=graph['nodes'];a=object_node(graph,CLASS)['attrs']
    history=nodes[a['history']['ref']];row=nodes[history['items'][-1]['ref']]
    if changed=='calls-bool':a['calls']=True
    elif changed=='missing-history':del a['history']
    elif changed=='extra-cache':a['firmware']=None
    elif changed=='machine-bool':a['machine']={'ref':False}
    elif changed=='foreign-machine':a['machine']=deepcopy(a['history'])
    elif changed=='history-alias':
        other=object_node(graph,'ot756.deadline_timer.DeadlineTimerCounter18')['attrs']
        a['history']=deepcopy(other['history']);a['calls']=0
    elif changed=='row-alias':history['items'][-1]=deepcopy(history['items'][0])
    elif changed=='hidden-data':
        nodes.append(dict(kind='dict',path=[['attr','nor_byte_tail'],['attr','hidden']],items=[]))
    elif changed=='result-bool':next(p for p in row['items'] if p[0]=='result')[1]=True
    else:next(p for p in row['items'] if p[0]=='family')[1]='unknown-family'
    path=tmp_path/'CONTROLLED-invalid-current-row.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *args:pytest.fail('NOR graph reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('old',(False,True))
def test_prememory_journal_validation_never_reads_retired_guest_backing(
        controlled_library,tmp_path,monkeypatch,old):
    m=historical(controlled_library) if old else current_writer(controlled_library,mixed=True)
    manifest,_=capture(m,tmp_path/'current.ppst');before=protected(m)
    replacement=state.construct(m)
    from_cache=replacement.nor_byte_tail.firmware
    def forbidden(*args):pytest.fail('scalar NOR journal validation read current guest memory')
    monkeypatch.setattr(replacement,'read',forbidden)
    state._nor_lane_saved_schema(replacement,manifest,old=old)
    assert replacement.nor_byte_tail.firmware is from_cache
    assert protected(m)==before
