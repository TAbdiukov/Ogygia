"""Battery policy adoption reads archived inputs before any guest mapping.

Old wire journal examples are explicitly controlled retired scalar records.
They do not claim ADC execution, native calibration or a completed boot.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

from ot756_sound_state_helpers import before_sound_variants

import pytest

from test_ot756_mailbox_rx_state import project_legacy_window

from ot756 import state
from ot756.battery_factory import PATCHES
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.serial_adc import FIELDS
from phoneemu.savestates import _identity,_json,_matches_identity,load_state,save_state
from ot756_sim_state_helpers import legacy_projection
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library,architectural_state  # noqa:F401
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_queued_ack_state import EXPECTED_CATALOG
from test_ot756_gif_state import PRIOR_CURRENT
from test_ot756_source0_v8_state import PREVIOUS_GIF
from test_ot756_nor_property_state import PREVIOUS_NOR
from test_ot756_external_link import advance_epoch

ADC='ot756.serial_adc.SerialAdc'
SERIAL='ot756.serial_fifo.SerialFIFO'


def old_capture(m,path):
    assert m.profile.virtual_full_battery is False and not hasattr(m.board.serial,'adc')
    manifest,blobs=capture(m,path)
    legacy_projection(m,manifest)
    old=state._before_battery_configuration(state.configuration(m))
    assert old==before_sound_variants(m)[:-1][-12]
    manifest['identity']['configuration_sha256']=sha256(_json(old)).hexdigest()
    project_legacy_window(manifest['graph'])
    return manifest,blobs


def target(m,tmp_path):
    return OT756Machine(m.firmware.path,replace(m.profile,virtual_full_battery=True),
        output=tmp_path/'new-policy',fresh=True,read_only=True)


def guest(m):
    from ot756.flash_execute import EXEC_BASE
    return (architectural_state(m),m.quanta,m.instruction_entries,m.requested_instructions,m.irq_entries,
        m.board.interrupts.snapshot(),m.flash.snapshot(),
        tuple((r.snapshot(),sha256(m.read(r.base,r.size)).hexdigest())
              for r in m.memory.descriptors if r.base!=EXEC_BASE))


def controlled_retired_writes(m):
    """Complete retained old-format write history, with ordinary device clocks."""
    for _ in range(8):advance_epoch(m,32)
    serial=m.board.serial
    packets=([0x82,0x50,0x44],[0xC4,0x80],[0xCC,0xFF],[0xDE,0x15],[0xC0,0x0D],[0xC0,0x0D])
    for index,data in enumerate(packets):
        serial.history.append(dict(data=list(data),count=len(data),source=0x51000,sp=0x52000,
            started_epoch=index,started_ticks=index*32,completed_epoch=index+1,
            completed_ticks=(index+1)*32,cleanup_epoch=index+1,cleanup_ticks=(index+1)*32))
    serial.initialized=True;serial.phase='idle';serial.transfer_count=len(packets)
    serial.total_bytes=sum(map(len,packets));serial.validate_state()
    return m


@pytest.mark.parametrize('writes',(False,True),ids=('pristine','retired-stored-writes'))
def test_old_precalibration_adopts_only_new_host_component_and_immutable_factory_view(controlled_library,tmp_path,writes):
    m=controlled_retired_writes(controlled_library) if writes else controlled_library
    manifest,blobs=old_capture(m,tmp_path/'current-false.ppst')
    old=tmp_path/'CONTROLLED-pre-calibration.ppst';write_fixture(old,manifest,blobs)
    receiver=target(m,tmp_path);old_before=protected(m);receiver_before=protected(receiver)
    clone=load_state(receiver,old)
    assert clone is not receiver and guest(clone)==guest(m)
    assert protected(m)==old_before and protected(receiver)==receiver_before
    adc=clone.board.serial.adc
    assert adc.machine is clone and adc.transport is clone.board.serial
    assert set(vars(adc))==FIELDS and adc.phase=='idle' and adc.pending is adc.conversion is None
    assert adc.calls==adc.conversion_count==adc.completed_count==0 and not adc.history
    assert adc.last_ticks==clone.board.serial.elapsed_ticks and adc.last_epoch==clone.board.serial.epochs
    expected={0xC:0xFF,2:0x5044,4:0x80,0x1E:0x15,0:0x0D} if writes else {0xC:0xFF}
    assert adc.registers==expected and adc.interrupt_pending is False
    assert clone.flash._factory_overlay==PATCHES and clone.board.serial.history==m.board.serial.history
    assert not hasattr(clone,'_legacy_battery_restore')
    clone.flash_execute.validate_state()
    current=tmp_path/'current-true.ppst';saved=save_state(clone,current)
    assert saved['identity']==_identity(clone,state)
    assert '_factory_overlay' not in object_node(saved['graph'],'ot756.flash.NorFlash')['attrs']
    before=protected(clone);again=load_state(clone,current)
    assert protected(again)==before and protected(clone)==before


@pytest.mark.parametrize('address,size',((0x03167FE4,1),(0x03163D69,1),(0x03163D6A,1),
    (0x5808,2),(0x580A,2),(0x580C,2),(0x580D,1),(0x5868,4)))
def test_old_late_calibration_rejects_before_prepare_memory_or_memory_write(controlled_library,tmp_path,monkeypatch,address,size):
    m=controlled_library;m.write(address,b'\1'+bytes(size-1))
    manifest,blobs=old_capture(m,tmp_path/'current-false.ppst')
    path=tmp_path/'CONTROLLED-unsafe-late.ppst';write_fixture(path,manifest,blobs)
    receiver=target(m,tmp_path);before=protected(receiver);old_before=protected(m)
    def forbidden(*args,**kwargs):raise AssertionError('late calibration reached memory preparation')
    monkeypatch.setattr(state,'prepare_memory',forbidden)
    with pytest.raises(ValueError,match='untouched native calibration'):load_state(receiver,path)
    assert protected(receiver)==before and protected(m)==old_before


@pytest.mark.parametrize('changed',('owner','conversion-start','evicted-write','receive-error','flash-busy','bad-ARRAY','marker','saved-overlay'))
def test_legacy_unsafe_or_excluded_state_rejects_before_mapping(controlled_library,tmp_path,monkeypatch,changed):
    m=controlled_library
    if changed in ('conversion-start','evicted-write'):controlled_retired_writes(m)
    manifest,blobs=old_capture(m,tmp_path/'current.ppst');nodes=manifest['graph']['nodes']
    serial=object_node(manifest['graph'],SERIAL)['attrs']
    if changed=='owner':serial['owner']=1
    elif changed=='conversion-start':
        history=nodes[serial['history']['ref']];record=nodes[history['items'][-1]['ref']]
        data=next(v for k,v in record['items'] if k=='data');nodes[data['ref']]['items']=[0xCE,0x10]
    elif changed=='evicted-write':serial['transfer_count']=33
    elif changed=='receive-error':object_node(manifest['graph'],'ot756.serial_rx_error.ReceiveError')['attrs']['attempt_count']=1
    elif changed=='flash-busy':object_node(manifest['graph'],'ot756.flash.NorFlash')['attrs']['mode']='status'
    elif changed=='marker':object_node(manifest['graph'],'ot756.machine.OT756Machine')['attrs']['_legacy_battery_restore']=True
    elif changed=='saved-overlay':object_node(manifest['graph'],'ot756.flash.NorFlash')['attrs']['_factory_overlay']=None
    else:
        from ot756.flash_execute import EXEC_BASE
        region=next(r for r in manifest['memory'] if r['base']==EXEC_BASE)
        data=bytearray(blobs[region['blob']]);data[-1]^=1;blobs[region['blob']]=bytes(data)
    path=tmp_path/'CONTROLLED-invalid-precal.ppst';write_fixture(path,manifest,blobs)
    receiver=target(m,tmp_path);before=protected(receiver)
    monkeypatch.setattr(state,'prepare_memory',lambda *args:pytest.fail('invalid battery archive reached mapping'))
    with pytest.raises(ValueError):load_state(receiver,path)
    assert protected(receiver)==before


@pytest.mark.parametrize('changed',('missing-component','missing-field','machine-bool','transport-bool','hidden-node','history-alias','saved-overlay'))
def test_current_adc_schema_is_mandatory_dedicated_and_host_fields_cannot_restore(controlled_library,tmp_path,monkeypatch,changed):
    m=target(controlled_library,tmp_path);manifest,blobs=capture(m,tmp_path/'current.ppst')
    serial=object_node(manifest['graph'],SERIAL)['attrs'];a=object_node(manifest['graph'],ADC)['attrs']
    if changed=='missing-component':del serial['adc']
    elif changed=='missing-field':del a['interrupt_pending']
    elif changed=='machine-bool':a['machine']={'ref':False}
    elif changed=='transport-bool':a['transport']={'ref':False}
    elif changed=='hidden-node':manifest['graph']['nodes'].append(deepcopy(object_node(manifest['graph'],ADC)))
    elif changed=='history-alias':a['history']=serial['history']
    else:object_node(manifest['graph'],'ot756.flash.NorFlash')['attrs']['_factory_overlay']=None
    path=tmp_path/'CONTROLLED-invalid-current.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    monkeypatch.setattr(state,'prepare_memory',lambda *args:pytest.fail('invalid ADC schema reached mapping'))
    with pytest.raises(ValueError):load_state(m,path)
    assert protected(m)==before


def test_old_late_false_policy_still_loads_without_adc_or_factory_changes(controlled_library,tmp_path):
    m=controlled_library;m.write(0x03167FE4,b'\1');m.write(0x5868,b'\xAC\x03\0\0')
    manifest,blobs=old_capture(m,tmp_path/'current.ppst');path=tmp_path/'CONTROLLED-late-false.ppst'
    write_fixture(path,manifest,blobs);before=protected(m);clone=load_state(m,path)
    assert protected(clone)==before and protected(m)==before
    assert not hasattr(clone.board.serial,'adc') and clone.flash._factory_overlay==()


@pytest.mark.parametrize('available',(False,True))
def test_exact_old17_or6_catalog_prefix_and_single_prebattery_append(available):
    m=SimpleNamespace(profile=OT756Profile(virtual_external_port=available),firmware=SimpleNamespace(sha256='a'*64),
        cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    configs=before_sound_variants(m);key=str(available).lower()
    assert configs[-1]==state._before_bank2_configuration(state.configuration(m))
    configs=configs[:-1]  # Keep the exact pinned pre-bank2 catalog below.
    assert [sha256(_json(c)).hexdigest() for c in configs[:-12]]==[
        *EXPECTED_CATALOG[key],PRIOR_CURRENT[key],PREVIOUS_GIF[key],PREVIOUS_NOR[key]]
    assert len(configs)==(18 if available else 29)
    assert configs[-12]==state._before_battery_configuration(state.configuration(m))
    assert all('virtual_full_battery' not in c['profile'] and 'serial_adc_policy' not in c
               and 'battery_factory_policy' not in c for c in configs[:-11])


@pytest.mark.parametrize('enabled',(False,True))
def test_current_opposite_battery_policy_is_not_a_historical_alias(enabled):
    m=SimpleNamespace(profile=OT756Profile(virtual_full_battery=enabled),firmware=SimpleNamespace(sha256='a'*64),
        cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))
    config=state.configuration(m);config['profile']['virtual_full_battery']=not enabled
    assert not _matches_identity(m,state,dict(_identity(m,state),configuration_sha256=sha256(_json(config)).hexdigest()))


@pytest.mark.parametrize('value',(0,1,None,'true'))
def test_profile_requires_exact_boolean_battery_policy(value):
    with pytest.raises(ValueError,match='virtual_full_battery'):OT756Profile(virtual_full_battery=value)


def test_public_default_is_full_battery():
    assert OT756Profile().virtual_full_battery is True
