"""Write-only request archives, with exact pre-endpoint catalog retention."""
from hashlib import sha256
from itertools import product
from types import SimpleNamespace

import pytest

from ot756 import state
from ot756.profile import OT756Profile
from phoneemu.savestates import _json,load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_external_link_state import capture,write_fixture,protected
from ot756_external_reset_state_helpers import before_external_reset_variants
from ot756_jpeg_state_helpers import legacy_jpeg_projection

ADDRESS=0x060028DC
# Complete catalogs and current cores read from immutable runtime019 before
# the request endpoint; these hashes are never regenerated from the new code.
EXPECTED={
    '0,0,0,0':(4,'858382912dc5a6825af565fe23f7aa4d80833c42b6bfa35b84da50865d3bee66','ee8466c84608b5fe992da5ef717e485067f06a926176c460c99a8eef663f1cfd'),
    '0,0,0,1':(4,'f3f0ab803262bdd51537c936e75efe4e0570b56fec6a527f9a8091a3d1599021','4bc5993d0cbb045c3e58801993e4e6031727f7fccc13fd8b16cf349ad7702ef2'),
    '0,0,1,0':(35,'e67380737c726b419fd864c2b63130641a44e4d474d50797e503c971cfae111d','5419472e4961061aedb76016ee6001cc7edf976fe121e2728efdc845af8f7bfc'),
    '0,0,1,1':(6,'faa7a42304d64210121ba68ec4f7b7390185f4f6552429118b4e278f586c4cca','ac3ae7acb4c82e3923f1f75b8a02b35500ac73107ec7f82ab88f560eb9368c39'),
    '0,1,0,0':(4,'686fa1171f5a7fd7887a9348f5737a2805d6640bb47328c807000084c7c86c30','44156895ce91c5fe6b2e49942a65069d7a309d541c29a6423a47cc4d12ae829a'),
    '0,1,0,1':(4,'3da742898aeca4e575bad9abb09f954614bc72e4b499363641deaf93479b9d9f','cadefcb01fca5cb20c8586cf09c44dec0767ec9b4b689ae74b189285df4abd03'),
    '0,1,1,0':(35,'9b7008d56fc383ebb338382b7bdc564f90f92b887b0160d2a195c2135261f857','3ad240e63f9ac5f41ef70824ec6355a239c4e1b2a99cd2894d6dba3fe98b0237'),
    '0,1,1,1':(6,'fa7b5b676cec4cb4c07cf780d6b3e0587e090cf0c91ea42a617d131c001a035d','177b01afc889b8da36298862889b12fa5d5b8afb07a178a6a544c1e084a86131'),
    '1,0,0,0':(5,'bd06536175198dcf1720a82959874f5f58917986c2cd6d8fa78f66ef4ae443cd','9184155bf97eb833385852798e3cdd60326f820830c0d0ab22642fd8e531b317'),
    '1,0,0,1':(5,'9d1a3893ae06430607e0f73ddf3be8a804ed536f0c7414bdc57e0f61914e3474','200f9ef94a14326eeaf22fa8d05ab19f2963968a3785bd2958b7f5d72ff5ab9e'),
    '1,0,1,0':(25,'1db38a60a494af5738823f70ead157772414700d28df7bd234705e16d66f7246','4f616616427518246baf53db8b78ae05d357867c106de1b36e91754c776be98b'),
    '1,0,1,1':(7,'84566c164a5f4036601b2893fb8fb6b4c9ff750d1690058b4f448c84f69d6128','b96232d40505a67cfdf940bb921a9f8b34afa2fcc4f98e7b9474044c7fd4d10c'),
    '1,1,0,0':(5,'1602aaf0ca6260f5d3e26aa5ba415f5f256cf48962a61ef726795c4cba1cae7a','c360810d245122effee0f9f7ab4cc5f6b0d35778098b23376fcdcf4ddf944586'),
    '1,1,0,1':(5,'97aaec50138eca0364bc058dc3c7dbe90fc31c48c1c166202bc44a16119e6610','537df4db4b4b44081039c148fba06b67776a80551341657709e6150751ca556d'),
    '1,1,1,0':(25,'aeed99a4b32d1ab89629787f60ee6bdb6177fb16980ad0744cfb2b32e50450d7','6e3b2258c6045d8b14ed2bf5c265104ed5d9732ab4d1250582e2c3a455ef73e9'),
    '1,1,1,1':(7,'680ef3f71bab48e67fa91e816a95fa4c907410e10aac3622b79baca9172bf30a','25fb51311f2f938287951b5e7dc723c8c1d7389ee64c9898fbd949972d7b4171'),
}


@pytest.mark.parametrize('flags',list(product((False,True),repeat=4)))
def test_all_pre_request_catalogs_and_complete_v9_core_stay_exact(flags):
    external,battery,sound,corrected=flags
    m=SimpleNamespace(profile=OT756Profile(virtual_external_port=external,
        virtual_full_battery=battery,virtual_sound=sound,
        virtual_frame_timebase='counter32768'if corrected else'legacy1024'))
    variants=before_external_reset_variants(m)
    hashes=[sha256(_json(v)).hexdigest()for v in variants]
    count,digest,current=EXPECTED[','.join(str(int(v))for v in flags)]
    assert len(variants)==count+1 and len(set(hashes))==len(hashes)
    assert sha256(_json(hashes[:-1])).hexdigest()==digest
    assert hashes[-1]==current
    assert variants[-1]==state._before_board_request_configuration(state.configuration(m))
    assert all(v['board_policy']!=state._REQUEST_BOARD_CURRENT_POLICY for v in variants)
    assert variants[-1]['board_policy']==state._REQUEST_BOARD_PREVIOUS_POLICY
    assert state.configuration(m)['board_policy']==state._REQUEST_BOARD_CURRENT_POLICY


@pytest.mark.parametrize('address,value',((ADDRESS,0),(ADDRESS,3),(0x06003000,0),(0x06003000,1)))
def test_request_latch_retains_full_cpu_graph_blobs_and_replacement(controlled_library,tmp_path,address,value):
    m=controlled_library
    before_irq=m.board.interrupts.snapshot()
    m.board.write(address,2,value)
    before=protected(m)
    path=tmp_path/'request.ppst'
    save_state(m,path)
    clone=load_state(m,path)
    try:
        assert protected(clone)==before==protected(m)
        assert clone.board.configuration[address]==value
        assert clone.board.interrupts.snapshot()==before_irq
        m.board.write(address,2,0)
        clone.board.write(address,2,0)
        assert protected(clone)==protected(m)
        save_state(clone,tmp_path/'request-again.ppst')
    finally:
        state.dispose(clone)


def old_identity(m,manifest):
    legacy_jpeg_projection(m,manifest)
    manifest['identity']['configuration_sha256']=sha256(_json(
        state._before_board_request_configuration(state.configuration(m)))).hexdigest()


def configuration_items(manifest):
    nodes=manifest['graph']['nodes']
    board=next(n['attrs']for n in nodes if n.get('cls')=='ot756.board.Board')
    return nodes[board['configuration']['ref']]['items']


def test_exact_previous_core_loads_without_new_storage_or_guest_work(controlled_library,tmp_path):
    m=controlled_library
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    old_identity(m,manifest)
    path=tmp_path/'previous.ppst'
    write_fixture(path,manifest,blobs)
    before=protected(m)
    clone=load_state(m,path)
    try:
        assert protected(clone)==before==protected(m)
        assert ADDRESS not in clone.board.configuration
        saved=save_state(clone,tmp_path/'adopted.ppst')
        assert saved['identity']['configuration_sha256']==sha256(_json(state.configuration(m))).hexdigest()
    finally:
        state.dispose(clone)


@pytest.mark.parametrize('address',(ADDRESS,0x06003000))
@pytest.mark.parametrize('change',('old-zero','old-nonzero','old-receipt','old-orphan-key',
    'old-orphan-receipt','old-orphan-path','current-bool','current-none','current-negative',
    'current-unlisted','current-overflow','current-read-receipt','current-width-receipt'))
def test_new_request_provenance_rejects_before_memory(controlled_library,tmp_path,monkeypatch,address,change):
    m=controlled_library
    nonzero=3 if address==ADDRESS else 1
    if change in ('old-receipt','current-read-receipt','current-width-receipt'):
        m.board.write(address,2,nonzero)
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    nodes=manifest['graph']['nodes']
    items=configuration_items(manifest)
    if change.startswith('old-'):
        old_identity(m,manifest)
        nodes=manifest['graph']['nodes']
    if change in ('old-zero','old-nonzero'):
        items.append([address,0 if change=='old-zero'else nonzero])
    elif change=='old-receipt':
        items[:]=[pair for pair in items if pair[0]!=address]
    elif change=='old-orphan-key':
        nodes.append(dict(kind='dict',path=[['attr','board'],['attr','extra']],items=[[address,0]]))
    elif change=='old-orphan-receipt':
        nodes.append(dict(kind='dict',path=[['attr','board'],['attr','extra']],
            items=[['operation','write'],['address',address],['width',2],['value',nonzero]]))
    elif change=='old-orphan-path':
        nodes.append(dict(kind='dict',path=[['attr','board'],['attr','extra'],['key',address]],items=[]))
    elif change.startswith('current-')and change.endswith('-receipt'):
        row=next(n['items']for n in nodes if n.get('kind')=='dict'
                 and dict(n['items']).get('address')==address)
        field,value=('operation','read')if change=='current-read-receipt'else('width',1)
        next(pair for pair in row if pair[0]==field)[1]=value
    else:
        value={'current-bool':True,'current-none':None,'current-negative':-1,
               'current-unlisted':1 if address==ADDRESS else 2,'current-overflow':65536}[change]
        items.append([address,value])
    path=tmp_path/(change+'.ppst')
    write_fixture(path,manifest,blobs)
    before=protected(m)
    def forbidden(*args,**kwargs):
        pytest.fail('Invalid write-only request reached memory preparation')
    with monkeypatch.context()as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError,match='request'):
            load_state(m,path)
    assert protected(m)==before
