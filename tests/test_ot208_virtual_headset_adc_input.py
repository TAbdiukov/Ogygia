"""Request-only headset ADC: real timer owner, explicit synthetic native RAM."""
from copy import deepcopy
from types import SimpleNamespace
import struct

import pytest

from phoneemu.errors import Trap
from ot208.virtual_headset_adc_input import VirtualHeadsetADCInput, CON0, REQUEST_PC, SAMPLE
from tests.test_ot208_headset_route_analog_ff import image, transport_fixture, f, refresh, ff, write
from tests.test_ot208_virtual_auxadc import fixture as adc_fixture, request, complete


@pytest.fixture
def h(ff):
    write(ff)
    adc, now, tdma, events, irqs = adc_fixture()
    request(adc, 0x40); complete(adc, now, tdma)
    assert adc.read_override(0x80270028, 2) == 684
    now[0] += 100
    h = SimpleNamespace(ff=ff, adc=adc, now=now, tdma=tdma, events=events, irqs=irqs)
    h.regs = [4, CON0, 4, 2, 0x1040C, 1, 0xDA30000, 0x4A20, 0, 0,
              0x29CF0, 0x2A004, 0x40001E59, 0x29F7C, 0x40001E69, REQUEST_PC]
    ff.b.t.ram[0x1040C:0x10424] = struct.pack('<6I', 0x2E, 40, 0x01010402, 1, 0, 0x08108E65)
    ff.b.t.ram[0x102C6] = 12
    ff.b.t.ram[0x10684:0x10688] = b'\1\1\0\0'
    h.read = ff.read
    h.headset = ff.headset; h.bias = ff.bias; h.route = ff.owner.snapshot
    h.owner = VirtualHeadsetADCInput(ff.b.image, memory_read=lambda a,n:h.read(a,n),
        registers=lambda n:h.regs[n], headset_snapshot=lambda:h.headset(), bias_snapshot=lambda:h.bias(),
        route_ff_snapshot=lambda:h.route(), device_clock=lambda:now[0])
    adc.configure_headset_inputs(h.owner)
    return h


def select(h):
    return h.adc.write_override(CON0, 2, 4, pc=REQUEST_PC)


def test_strict_policy_records_known_cpu_request_without_input_or_old_epoch_reset(h):
    old=h.adc.snapshot()['virtual_adc'];old_events=deepcopy(h.events)
    assert h.owner.enabled is False and select(h)
    r=h.owner.snapshot()['captured_request']
    assert r['adc_epoch']==old['request_epoch']+1 and r['previous_adc_epoch']==old['request_epoch']
    assert r['adc_request']['selected_channels']==[2] and r['timing']['last_instruction']==h.now[0]
    assert r['descriptor_words']==(0x2E,40,0x01010402,1,0,0x08108E65)
    current=h.adc.snapshot()['virtual_adc']
    assert current['configured_raw_samples']==old['configured_raw_samples']
    assert current['input_config_sha256']==old['input_config_sha256']
    assert current['counts']['completed_epochs']==old['counts']['completed_epochs']
    assert current['available_channels']==[] and current['complete'] is False
    assert h.events==old_events and not h.irqs
    h.owner.validate_adc_owner(h.adc)


def test_actual_matching_timer_event_stops_before_any_sample_autoclear_or_completion(h):
    select(h);before=deepcopy(h.adc.virtual_counts)
    deadline=h.adc.pending_poll_deadline(CON0,2)
    assert deadline is not None and deadline>h.now[0]
    h.now[0]=deadline-1
    assert h.adc.read_override(CON0,2,pc=0x08108C3A)==4
    with pytest.raises(Trap,match='analog sample'):h.adc.read_override(SAMPLE,2,pc=0x08108C44)
    h.now[0]=deadline
    with pytest.raises(Trap,match='request-only slice'):h.tdma.advance()
    assert h.adc.backing[CON0]==4 and h.adc._samples=={} and h.adc._virtual_complete is False
    assert h.adc.virtual_counts==before and h.owner._publication is None and h.owner._sample_reads==[]
    assert h.owner._request['observed_matching_event']['instruction']==deadline
    assert not h.irqs
    with pytest.raises(ValueError,match='diagnostic event'):h.owner.validate_adc_owner(h.adc)


@pytest.mark.parametrize('bad',['r0','r1','r3','object','owner','period','physical','logical','average','callback',
    'count','aux','code','headset','bias','route','clock'])
def test_bad_source_cannot_mint_an_adc2_request_or_modify_the_completed_prior_epoch(h,bad):
    if bad.startswith('r')and bad[1:].isdigit():h.regs[int(bad[1:])]^=1
    elif bad=='object':h.regs[4]+=4
    elif bad=='owner':h.ff.b.t.ram[0x1040C]=0x26
    elif bad=='period':h.ff.b.t.ram[0x10410]=39
    elif bad=='physical':h.ff.b.t.ram[0x10414]=3
    elif bad=='logical':h.ff.b.t.ram[0x10415]=5
    elif bad=='average':h.ff.b.t.ram[0x10416]=2
    elif bad=='callback':h.ff.b.t.ram[0x10420]^=2
    elif bad=='count':h.ff.b.t.ram[0x102C6]=4
    elif bad=='aux':h.ff.b.t.ram[0x10684]=0
    elif bad=='code':h.read=lambda a,n:bytes(n)
    elif bad=='headset':h.headset=lambda:None
    elif bad=='bias':h.bias=lambda:None
    elif bad=='route':h.route=lambda:None
    else:h.now[0]=0
    before=h.owner.snapshot(),h.adc.snapshot(),dict(h.adc.backing)
    with pytest.raises(Trap):select(h)
    assert (h.owner.snapshot(),h.adc.snapshot(),h.adc.backing)==before


def test_no_helper_keeps_the_existing_strict_unknown_channel_behavior(h):
    h.adc.configure_headset_inputs(None)
    with pytest.raises(Trap,match='only for channels0 and6'):select(h)
    assert h.owner._request is None


def test_duplicate_selector_and_unvisited_mixed_mask_create_no_credit(h):
    select(h);before=h.owner.snapshot()
    with pytest.raises(Trap,match='already owned'):select(h)
    with pytest.raises(Trap,match='only for channels0 and6'):
        h.adc.write_override(CON0,2,0x44,pc=REQUEST_PC)
    assert h.owner.snapshot()==before and h.adc.backing[CON0]==4


def getter_context(h):
    h.regs[0:5]=[0x80270008,0,4,CON0,0x1040C]
    h.regs[15]=0x08108C44


def test_selected_publication_and_one_verified_getter_are_fresh(h):
    h.owner.enabled=True
    select(h);deadline=h.adc.pending_poll_deadline(CON0,2);h.now[0]=deadline-1
    assert h.owner._publication is None and h.adc.read_override(CON0,2,pc=0x08108C3A)==4
    h.now[0]=deadline;h.tdma.advance()
    assert h.adc.backing[CON0]==0 and h.adc._samples=={2:400}
    assert h.owner._publication['timing_event']['instruction']==deadline
    assert h.owner._publication['adc_epoch']==h.adc._epoch_id
    assert h.owner._sample_reads==[] and not h.irqs
    h.owner.validate_adc_owner(h.adc)
    before=h.adc.virtual_counts['sample_reads']
    getter_context(h)
    assert h.adc.read_override(SAMPLE,2,pc=0x08108C44)==400
    assert h.adc.virtual_counts['sample_reads']==before+1 and len(h.owner._sample_reads)==1
    assert h.owner._publication['getter_attempt'] is None
    h.owner.validate_adc_owner(h.adc)
    with pytest.raises(Trap,match='no fresh headset sample'):h.adc.read_override(SAMPLE,2,pc=0x08108C44)
    assert len(h.owner._sample_reads)==1


def test_failed_strict_event_cannot_be_redeemed_by_late_enable(h):
    select(h);h.now[0]=h.adc.pending_poll_deadline(CON0,2)
    with pytest.raises(Trap,match='request-only slice'):h.tdma.advance()
    event=deepcopy(h.owner._request['observed_matching_event']);h.owner.enabled=True
    with pytest.raises(Trap):h.owner.publish(event,request=h.adc._request,timing=h.adc._request_timing,epoch=h.adc._epoch_id)
    assert h.owner._publication is None and h.adc._samples=={}


def test_publication_does_not_outlive_a_changed_controlled_plug(h):
    h.owner.enabled=True;select(h)
    h.ff.b.t.owner.set_connected(False)
    h.now[0]=h.adc.pending_poll_deadline(CON0,2)
    with pytest.raises(Trap,match='controlled plug'):h.tdma.advance()
    assert h.owner._publication is None and h.adc.backing[CON0]==4


def test_new_conversion_cannot_discard_a_yet_unread_published_headset_result(h):
    h.owner.enabled=True;select(h);h.now[0]=h.adc.pending_poll_deadline(CON0,2);h.tdma.advance()
    with pytest.raises(Trap,match='unread headset result'):
        h.adc.write_override(CON0,2,0x40,pc=REQUEST_PC)
    assert h.adc._request['value']==4 and h.owner._sample_reads==[]


def test_later_battery_conversion_preserves_the_one_spent_headset_record(h):
    h.owner.enabled=True;select(h);h.now[0]=h.adc.pending_poll_deadline(CON0,2);h.tdma.advance()
    getter_context(h);assert h.adc.read_override(SAMPLE,2,pc=0x08108C44)==400
    before=h.owner.snapshot();h.now[0]+=100
    assert h.adc.write_override(CON0,2,0x40,pc=REQUEST_PC)
    h.owner.validate_adc_owner(h.adc)
    assert h.adc._epoch_id==before['captured_request']['adc_epoch']+1
    assert h.owner.snapshot()==before and h.adc._samples=={}


@pytest.mark.parametrize('bad',['missing-request','unsupported-mask','epoch-count','backing','boolean-channel'])
def test_retirement_requires_a_real_later_supported_native_selector(h,bad):
    h.owner.enabled=True;select(h);h.now[0]=h.adc.pending_poll_deadline(CON0,2);h.tdma.advance()
    getter_context(h);assert h.adc.read_override(SAMPLE,2,pc=0x08108C44)==400
    h.now[0]+=100;h.adc.write_override(CON0,2,0x40,pc=REQUEST_PC)
    if bad=='missing-request':h.adc._request=None
    elif bad=='unsupported-mask':h.adc._request['value']=0
    elif bad=='epoch-count':h.adc.virtual_counts['request_epochs']+=1
    elif bad=='backing':h.adc.backing[CON0]=1
    else:
        h.adc._request.update(value=1,initial_value=1,selected_channels=[False])
        h.adc.backing[CON0]=1
    with pytest.raises(ValueError):h.owner.validate_adc_owner(h.adc)


@pytest.mark.parametrize('bad',['pc','address-register','poll-result','mask','base','descriptor','code'])
def test_only_the_actual_source_bound_halfword_getter_can_consume(h,bad):
    h.owner.enabled=True;select(h);h.now[0]=h.adc.pending_poll_deadline(CON0,2);h.tdma.advance()
    getter_context(h);pc=0x08108C44
    if bad=='pc':pc+=2;h.regs[15]=pc
    elif bad=='address-register':h.regs[0]+=4
    elif bad=='poll-result':h.regs[1]=4
    elif bad=='mask':h.regs[2]=1
    elif bad=='base':h.regs[3]+=4
    elif bad=='descriptor':h.regs[4]+=24
    else:h.read=lambda a,n:bytes(n)
    before=h.adc.virtual_counts['sample_reads']
    with pytest.raises(Trap):h.adc.read_override(SAMPLE,2,pc=pc)
    assert not h.owner._sample_reads and h.adc.virtual_counts['sample_reads']==before


@pytest.mark.parametrize('bad',['sample','epoch','source','event','value','getter'])
def test_publication_and_owner_provenance_cannot_be_relaxed(h,bad):
    h.owner.enabled=True;select(h);h.now[0]=h.adc.pending_poll_deadline(CON0,2);h.tdma.advance()
    if bad=='sample':h.adc._samples[2]=401
    elif bad=='epoch':h.adc._epoch_id+=1
    elif bad=='source':h.owner._publication['request_sha256']='0'*64
    elif bad=='event':h.owner._publication['timing_event']['instruction']-=1
    elif bad=='value':h.owner._publication['value']=401
    else:h.owner._publication['getter_attempt']={}
    with pytest.raises(ValueError):h.owner.validate_adc_owner(h.adc)


@pytest.mark.parametrize('bad',['epoch','descriptor','source','timing','publication','read','binding','lost-request'])
def test_retained_request_and_actual_conversion_owner_must_agree(h,bad):
    select(h)
    if bad=='epoch':h.owner._request['adc_epoch']+=1
    elif bad=='descriptor':h.owner._request['descriptor_words']=()
    elif bad=='source':h.owner._request['predecessor_history_sha256']='0'*64
    elif bad=='timing':h.owner._request['timing']['last_instruction']-=1
    elif bad=='publication':h.owner._publication={}
    elif bad=='read':h.owner._sample_reads.append({})
    elif bad=='binding':h.adc.configure_headset_inputs(None)
    else:h.owner._request=None
    with pytest.raises(ValueError):h.owner.validate_adc_owner(h.adc)
