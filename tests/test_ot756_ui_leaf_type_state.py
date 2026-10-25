"""Stateless guessed leaf-type input: archives do not persist or read an MMIO blob.

Native prefixes use declared table/TCB/stack inputs; no complete UI traversal,
Contacts screen, full IRQ return or boot outcome is inferred from these tests.
"""
from contextlib import contextmanager
from hashlib import sha256

from ot756_sound_state_helpers import before_sound_variants

import pytest

from ot756 import state,ui_leaf_type
from phoneemu.memory import MemoryRegion
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_f804_state import configured
from test_ot756_mailbox_rx_state import capture,write_fixture
from test_ot756_mailbox_transport_state import protected
from test_ot756_sim_state import forbid_load_work
from test_ot756_ui_leaf_type import pre_read,finish_prefix,SITE,AFTER_READ,AFTER_EQUIVALENT
from ot756_uart_state_helpers import legacy_uart_projection

PAGE=0x033D0000
PREVIOUS_CURRENT={
    (False,False):'57cbcdc8a1fe0edd78a9a293cbcdebc7cb2977e54793356c8daf7804c87f64d1',
    (False,True):'fed9466fa6e3a881a2b2ad5925e33dc9730b33a7e8f4166831d0939de2ceb15b',
    (True,False):'001483c01a9b233d765a6ed678809a030459bbaaa6ee5c6f38081da0c69eb3df',
    (True,True):'bee83fee52b3139ff5c71d55090ddbe5eaac1a87c7451c1ea7d388c5068d8c0f'}
PREVIOUS_CATALOG={
    (False,False):'2004abfd8aec21b82e0494e47c899c5457feb6b674a337730886de8abff5f36a',
    (False,True):'57a411ef6cd54b61f40ea2663bbe6af1d5343e9aa6fd4cd867fcf45ef282c5be',
    (True,False):'013098ec3d00d31946e9dcbefca20d0be67c1ef4619d9bbe9ee8a17029b4f8b8',
    (True,True):'2ac3bbf46cc9429ac171f7c595e6fa2b7a266a6f61f4cfdbaa11665f2291bfe4'}


@pytest.mark.parametrize('available',(False,True))
@pytest.mark.parametrize('battery',(False,True))
def test_all27_or16_complete_identities_are_exact_before_single_stateless_append(available,battery):
    m=configured(available,battery);variants=before_sound_variants(m)
    assert variants[-1]==state._before_bank2_configuration(state.configuration(m))
    variants=variants[:-1]  # Preserve the exact pre-bank2 catalog checks below.
    assert len(variants)==(18 if available else 29)
    assert sha256(_json(variants[:-2])).hexdigest()==PREVIOUS_CATALOG[available,battery]
    assert sha256(_json(variants[-2])).hexdigest()==PREVIOUS_CURRENT[available,battery]
    assert all('ui_leaf_type_policy'not in c for c in variants[:-1])
    current=state._before_uart_configuration(state.configuration(m));assert current['ui_leaf_type_policy']==ui_leaf_type.POLICY
    assert state._before_ui_leaf_type_configuration(current)==variants[-2]
    assert dict(variants[-2],ui_leaf_type_policy=ui_leaf_type.POLICY)==current
    for previous in variants:
        assert _matches_identity(m,state,dict(_identity(m,state),configuration_sha256=sha256(_json(previous)).hexdigest()))


def old_identity(m,manifest):
    legacy_uart_projection(m,manifest)
    previous=state._before_ui_leaf_type_configuration(state.configuration(m))
    assert previous==before_sound_variants(m)[:-1][-2]
    manifest['identity']['configuration_sha256']=sha256(_json(previous)).hexdigest()


@contextmanager
def no_load_endpoint(monkeypatch,m):
    with monkeypatch.context() as p:
        guard=forbid_load_work(p,m)
        p.setattr(ui_leaf_type,'read',lambda *a:pytest.fail('load called guessed leaf-type input'))
        original=type(m.board).read
        def board_read(board,address,width):
            if PAGE<=address<PAGE+0x1000:pytest.fail('load read the sparse device page')
            return original(board,address,width)
        p.setattr(type(m.board),'read',board_read)
        try:yield
        finally:guard.__exit__(None,None,None)


def assert_device_only(m):
    assert not any(r.base<=PAGE<r.base+r.size for r in m.memory.descriptors)
    assert sum(base==PAGE and size==0x1000 for base,size,name in m.memory.regions)==1
    assert 'ui_leaf_type'not in vars(m) and 'ui_leaf_type'not in vars(m.board)


@pytest.mark.parametrize('old',(False,True),ids=('current','previous-complete'))
@pytest.mark.parametrize('boundary',(SITE,AFTER_READ,AFTER_EQUIVALENT))
def test_real_ldrh_boundary_replacement_resave_and_continuation_preserve_all_state(
        controlled_library,tmp_path,monkeypatch,old,boundary):
    m=pre_read(controlled_library,r10=0xDEADBEEF)
    if boundary==AFTER_READ:m.cpu.run(1)
    elif boundary==AFTER_EQUIVALENT:finish_prefix(m)
    assert m.cpu.reg(15)==boundary and m.pending is None
    assert_device_only(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    assert not any(r['base']==PAGE for r in manifest['memory'])
    assert 'memory/033d0000.bin'not in blobs
    if old:old_identity(m,manifest)
    path=tmp_path/'CONTROLLED-leaf-type-boundary.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    with no_load_endpoint(monkeypatch,m):
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==before==protected(m)
        assert_device_only(clone)
        saved=save_state(clone,tmp_path/'current-resave.ppst')
        assert saved['identity']==_identity(clone,state)
        assert protected(load_state(clone,tmp_path/'current-resave.ppst'))==before
    if boundary==SITE:finish_prefix(clone)
    elif boundary==AFTER_READ:clone.cpu.run(6)
    assert clone.cpu.reg(15)==AFTER_EQUIVALENT and clone.pending is None
    assert clone.cpu.reg(10)==0xDEADBEEF and protected(m)==before


@pytest.mark.parametrize('other',('keypad-pending','SIM-pending'))
def test_previous_complete_identity_preserves_other_current_owners(controlled_library,tmp_path,monkeypatch,other):
    m=controlled_library
    if other=='keypad-pending':
        from test_ot756_keypad_irq2 import wire
        wire(m);m.board.keypad.set_contact(0,0,True)
        assert m.board.keypad.irq_latch==2 and m.board.interrupts.causes&4
    else:
        from test_ot756_card_channel_transport import reset_pending
        reset_pending(m)
    manifest,blobs=capture(m,tmp_path/'current.ppst');old_identity(m,manifest)
    path=tmp_path/'CONTROLLED-other-owner.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    with no_load_endpoint(monkeypatch,m):
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==before==protected(m)
        assert_device_only(clone)
        save_state(clone,tmp_path/'current-resave.ppst')
        assert protected(load_state(clone,tmp_path/'current-resave.ppst'))==before


@pytest.mark.parametrize('bad',('foreign','explicit-none','mixed-old-keypad'))
def test_unsupported_policy_compositions_reject_before_construction(controlled_library,tmp_path,monkeypatch,bad):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst');config=state.configuration(m)
    if bad=='foreign':config['ui_leaf_type_policy']+='-foreign'
    elif bad=='explicit-none':config['ui_leaf_type_policy']=None
    else:config['keypad_policy']=state._KEYPAD_PREVIOUS_POLICY
    manifest['identity']['configuration_sha256']=sha256(_json(config)).hexdigest()
    path=tmp_path/'CONTROLLED-foreign-policy.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'construct',lambda *a:pytest.fail('unsupported policy constructed replacement'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


@pytest.mark.parametrize('old',(False,True),ids=('current','previous-complete'))
def test_device_page_cannot_be_restored_as_ram_or_written_as_an_archive_blob(
        controlled_library,tmp_path,monkeypatch,old):
    m=controlled_library;manifest,blobs=capture(m,tmp_path/'current.ppst')
    if old:old_identity(m,manifest)
    name='memory/033d0000.bin';data=bytes(0x1000)
    manifest['memory'].append(dict(MemoryRegion(PAGE,0x1000,'FORGED leaf RAM','rw',0).snapshot(),blob=name))
    manifest['blobs'][name]=dict(bytes=len(data),sha256=sha256(data).hexdigest());blobs[name]=data
    path=tmp_path/'CONTROLLED-forged-RAM.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    construct=state.construct
    def replacement(owner):
        clone=construct(owner)
        monkeypatch.setattr(clone.memory,'write_code',lambda *a:pytest.fail('forged page reached archive memory writes'))
        return clone
    monkeypatch.setattr(state,'construct',replacement)
    with pytest.raises(ValueError,match='Saved memory mappings'):load_state(m,path)
    assert protected(m)==before
