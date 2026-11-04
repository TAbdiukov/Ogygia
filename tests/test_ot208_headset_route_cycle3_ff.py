"""Explicit synthetic retained-cycle3 FF context; no new device inputs."""
from copy import deepcopy
import struct

import pytest

from phoneemu.errors import Trap
from ot208 import headset_route_ff_context as context
from tests.test_ot208_headset_route_analog_ff import (
    image, transport_fixture, f, refresh, refresh_write, ff, write, PORT, STORE_PC, FRAME_SP)


@pytest.fixture
def queued(ff):
    g=ff;a=g.authority
    output=dict(address=PORT,width=2,value=0xFF,pc=STORE_PC)
    clear=dict(address=PORT,width=2,value=0x1C,pc=0x081842BC,source_known_value=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)
    a._partial_low2_clear=a._second_queued_zero=a._third_queued_ff=None
    a._pending_ff_restart=dict(output);a._second_shutdown_low2=dict(clear)
    a._second_keytone_zero=dict(output,value=0);a._second_keytone_ff=dict(output)
    a._shutdown_cycle_low2=(dict(cycle_serial=3,**clear),)
    g.backing[PORT]=0x1C
    def proof(tick):
        return {**{k:'1'*64 for k in context.HASH_KEYS},'cycle_serial':3,
            'keytone_request_write_ordinal':1,'keytone_observed_write_count':1,
            'device_tick':tick,'kernel_clock':tick,
            'source_analog_history_sha256':context.digest(a.snapshot())}
    zero=dict(output,value=0,proof=proof(10));a.record_keytone_cycle_output(kind='zero',request=zero)
    power=dict(output,proof={**proof(20),'zero_request_sha256':context.digest(zero),'known_gain_word':0x44})
    a.record_keytone_cycle_output(kind='ff',request=power)
    g.analog=a.snapshot()
    g.b.t.ram[0x45B7C:0x45BA4]=struct.pack('<10I',*context.REG_QUEUE)
    g.b.t.ram[0x45BAC:0x45BFC]=struct.pack('<20I',*context.AM_QUEUE)
    return g


def claims(g,**changes):
    args=dict(address=PORT,width=2,value=0xFF,pc=STORE_PC,sp=FRAME_SP);args.update(changes)
    return g.owner.claims_pending_native_output(**args)


@pytest.fixture
def queued_followup(queued):
    g=queued;assert write(g)
    g.b.tick=g.tick+1;g.b.regs[5]=0;g.b.t.ram[0x45B2D]=0
    assert refresh_write(g.b,value=0)
    g.tick=g.b.tick+1
    g.b.t.ram[0x45B7C:0x45BA4]=struct.pack('<10I',*context.FOLLOWUP_QUEUE)
    g.b.t.ram[0x29490+0x0C:0x29490+0x18]=b'KSATMMI\0MMI '
    g.b.t.ram[context.ACCESSORY_STATE]=2
    old=g.read
    g.read=lambda a,n:(0x29490).to_bytes(4,'little')if(a,n)==(0x40006594,4)else old(a,n)
    g.regs[8:13]=[0x599BC,45,0x400054B0,0x2948C,0x080D9651]
    return g


def test_pending_probe_does_not_read_ram_capture_or_mutate_old_authority(queued):
    g=queued;before=deepcopy((g.analog,g.backing,g.owner.snapshot()));g.read=lambda a,n:pytest.fail('preflight read guest memory')
    assert claims(g) is True
    assert (g.analog,g.backing,g.owner.snapshot())==before


def test_unrelated_or_unready_output_keeps_normal_owner_path(ff):
    g=ff;g.owner._bias=lambda:pytest.fail('unrelated write queried bias')
    assert claims(g,address=0x8050010C,pc=0x08184634,value=0x20)is False
    g.owner._bias=lambda:dict(mcu_bias_requests=1);g.owner._headset=lambda:pytest.fail('unready request queried headset')
    assert claims(g)is False


@pytest.mark.parametrize('bad',['headset','events','event','completion','completion-source','bias-rows','bias-pc','bias-value'])
def test_malformed_pending_request_is_diagnostic_in_preflight(queued,bad):
    g=queued;b=deepcopy(g.bias());h=deepcopy(g.headset())
    if bad=='headset':h=None
    elif bad=='events':h['events']=None
    elif bad=='event':h['events']=[None]
    elif bad=='completion':h['events'][0]['native_completion']=None
    elif bad=='completion-source':h['events'][0]['native_completion']['source']=[]
    elif bad=='bias-rows':b['captured_requests']=[]
    elif bad=='bias-pc':b['captured_requests'][1]['pc']=0
    else:b['captured_requests'][0]['value']=True
    g.bias=lambda:b;g.headset=lambda:h
    with pytest.raises(Trap,match='pending Bias2'):claims(g)
    assert g.owner._request is None


def test_new_owned_queue_receipt_preserves_all_prefixes_and_unknown_upper_lanes(queued):
    g=queued;before=deepcopy((g.analog,g.backing,g.b.owner.snapshot(),g.b.t.owner.snapshot(),bytes(g.b.t.ram)))
    assert context.analog_source(g.analog)and not g.owner._analog_source(g.analog)
    assert claims(g)and write(g)
    assert (g.analog,g.backing,g.b.owner.snapshot(),g.b.t.owner.snapshot(),bytes(g.b.t.ram))==before
    p=g.owner._request['proof']
    assert context.queue_proof(p)and p['native_queue_protocol']==context.TAG
    assert p['known_mask']==0x1F and p['unknown_mask']==0xFFE0
    assert not claims(g);g.owner.validate_state()
    with pytest.raises(Trap,match='readback remains unknown'):g.owner.read_override(PORT,2)


def test_old_reg4_am3_receipt_schema_stays_unchanged(ff):
    g=ff;assert claims(g)and write(g)
    assert 'native_queue_protocol'not in g.owner._request['proof']
    g.owner.validate_state()


@pytest.mark.parametrize('bad',['reg-count','reg-slot','am-count','am-unused','authority-count',
    'extra-authority','partial-mask','zero-hash','ff-hash','pair-order','wait-identity','future-history','ordinal','extra-proof'])
def test_changed_new_source_cannot_handoff_or_capture_an_output(queued,bad):
    g=queued
    if bad=='reg-count':g.b.t.ram[0x45B7C]=8
    elif bad=='reg-slot':g.b.t.ram[0x45B88]=1
    elif bad=='am-count':g.b.t.ram[0x45BB4]=6
    elif bad=='am-unused':g.b.t.ram[0x45BF8]=1
    elif bad=='authority-count':g.analog['mcu_keytone_cycle_outputs']=1
    elif bad=='extra-authority':g.analog['invented_ready']=True
    elif bad=='partial-mask':g.analog['partial_control_word']['known_mask']=0xFFFF
    elif bad=='zero-hash':g.analog['captured_keytone_cycle_outputs'][0]['proof']['source_analog_history_sha256']='0'*64
    elif bad=='ff-hash':g.analog['captured_keytone_cycle_outputs'][1]['proof']['zero_request_sha256']='0'*64
    elif bad=='pair-order':g.analog['captured_keytone_cycle_outputs'].reverse()
    elif bad=='wait-identity':g.analog['captured_keytone_cycle_outputs'][1]['proof']['keytone_sleep_call_sha256']='2'*64
    elif bad=='future-history':g.analog['captured_keytone_cycle_outputs'][1]['proof']['device_tick']=1000000
    elif bad=='ordinal':g.analog['captured_keytone_cycle_outputs'][0]['proof']['keytone_request_write_ordinal']=True
    else:g.analog['captured_keytone_cycle_outputs'][1]['proof']['native_timer_entry']=0x30000
    before=deepcopy((g.analog,g.backing,g.owner.snapshot()))
    with pytest.raises(Trap):write(g)
    assert (g.analog,g.backing,g.owner.snapshot())==before


@pytest.mark.parametrize('bad',['tag','queue','am','prefix','context','remove-tag'])
def test_new_retained_record_cannot_relabel_or_lose_source(queued,bad):
    g=queued;assert write(g);p=g.owner._request['proof']
    if bad=='tag':p['native_queue_protocol']='unknown'
    elif bad=='queue':p['native_register_queue']=(4,4,*p['native_register_queue'][2:])
    elif bad=='am':p['native_am_queue']=p['native_am_queue'][:10]
    elif bad=='prefix':p['analog']['captured_keytone_cycle_outputs'][1]['proof']['source_analog_history_sha256']='0'*64
    elif bad=='context':p['native_context_sha256']='0'*64
    else:p.pop('native_queue_protocol')
    with pytest.raises(ValueError):g.owner.validate_state()


def test_retained_new_prefix_survives_expired_live_frame_and_detached_views(queued):
    g=queued;assert write(g);before=g.owner.snapshot();g.frame=bytes(0x48)
    g.analog['authored_configuration_word']=0;g.analog['partial_control_word']['representative']=0
    g.owner.validate_state();view=g.owner.snapshot();view['captured_request']['proof']['native_am_queue']=(0,)
    assert g.owner.snapshot()==before


def test_owned_followup8_keeps_first_receipt_and_all_other_owners(queued_followup):
    g=queued_followup;first=deepcopy(g.owner._request)
    before=deepcopy((g.analog,g.backing,g.b.owner.snapshot(),g.b.t.owner.snapshot(),bytes(g.b.t.ram)))
    assert claims(g)and write(g)
    assert g.owner._request==first
    assert (g.analog,g.backing,g.b.owner.snapshot(),g.b.t.owner.snapshot(),bytes(g.b.t.ram))==before
    p=g.owner._followup_request['proof']
    assert context.followup_queue_proof(p,g.b.image)
    assert p['native_register_queue']==context.FOLLOWUP_QUEUE
    assert p['native_accessory_id']==2
    assert not claims(g)
    g.owner.validate_state()
    with pytest.raises(Trap,match='already captured'):write(g)
    with pytest.raises(Trap,match='readback remains unknown'):g.owner.read_override(PORT,2)


@pytest.mark.parametrize('bad',['queue-count','queue-item','am-count','am-unused','flag','frame',
    'task','task-tag','id','code','bias-clear','bias-prefix','first','mask','authority','clock'])
def test_followup8_rejects_changed_source_before_capture(queued_followup,bad):
    g=queued_followup
    if bad=='queue-count':g.b.t.ram[0x45B7C]=9
    elif bad=='queue-item':g.b.t.ram[0x45B88]=1
    elif bad=='am-count':g.b.t.ram[0x45BB4]=3
    elif bad=='am-unused':g.b.t.ram[0x45BF8]=1
    elif bad=='flag':g.b.t.ram[0x45B74]=1
    elif bad=='frame':g.frame=bytes(0x48)
    elif bad=='task':g.b.t.ram[0x29490+0x13]=1
    elif bad=='task-tag':g.b.t.ram[0x29490+0x0C]^=1
    elif bad=='id':g.b.t.ram[context.ACCESSORY_STATE]=3
    elif bad=='code':
        old=g.read;g.read=lambda a,n:bytes(n)if(a,n)==context.ACCESSORY_WINDOW else old(a,n)
    elif bad=='bias-clear':g.b.owner._requests[2]['value']=0x20
    elif bad=='bias-prefix':g.b.owner._requests[0]['device_tick']+=1
    elif bad=='first':g.owner._request['proof']['native_queue_protocol']='other'
    elif bad=='mask':g.analog['partial_control_word']['known_mask']=0xFFFF
    elif bad=='authority':g.analog['mcu_keytone_cycle_outputs']=1
    else:g.tick=g.b.owner._requests[2]['device_tick']
    before=deepcopy((g.owner.snapshot(),g.analog,g.backing))
    with pytest.raises(Trap):write(g)
    assert (g.owner.snapshot(),g.analog,g.backing)==before


@pytest.mark.parametrize('bad',['tag','remove-tag','queue','am','id','id-bool','classifier',
    'parent','clear','source','context','extra'])
def test_retained_followup8_requires_its_closed_actual_source(queued_followup,bad):
    g=queued_followup;assert write(g);p=g.owner._followup_request['proof']
    if bad=='tag':p['native_queue_protocol']='other'
    elif bad=='remove-tag':p.pop('native_queue_protocol')
    elif bad=='queue':p['native_register_queue']=(5,5,*p['native_register_queue'][2:])
    elif bad=='am':p['native_am_queue']=p['native_am_queue'][:10]
    elif bad=='id':p['native_accessory_id']=3
    elif bad=='id-bool':p['native_accessory_id']=True
    elif bad=='classifier':p['native_accessory_code_sha256']='0'*64
    elif bad=='parent':p['parent_request_sha256']='0'*64
    elif bad=='clear':p['bias_clear_sha256']='0'*64
    elif bad=='source':p['analog']['captured_keytone_cycle_outputs'].reverse()
    elif bad=='context':p['native_context_sha256']='0'*64
    else:p['physical_ready']=True
    with pytest.raises(ValueError):g.owner.validate_state()


def test_followup8_retains_own_prefix_after_live_frame_and_id_expire(queued_followup):
    g=queued_followup;assert write(g);before=g.owner.snapshot()
    g.frame=bytes(0x48);g.b.t.ram[context.ACCESSORY_STATE]=0
    g.analog['authored_configuration_word']=0;g.analog['partial_control_word']['representative']=0
    g.b.t.owner.set_connected(False)
    g.read=lambda a,n:pytest.fail('retained validation reread an expired frame')
    g.owner.validate_state();view=g.owner.snapshot();view['captured_followup_request']['proof']['analog'].clear()
    assert g.owner.snapshot()==before


def test_original_sim_followup_does_not_acquire_new_preflight_ownership(ff):
    g=ff;assert write(g)
    g.owner._bias=lambda:pytest.fail('old SIM receipt queried new NoSIM pending source')
    assert not claims(g)
