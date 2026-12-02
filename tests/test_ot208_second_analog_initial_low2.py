"""Actual second low2 clear after initial1C/zero/FF: detached guards and native output."""
from copy import copy,deepcopy
from hashlib import sha256
import json,os
from pathlib import Path
from types import SimpleNamespace
import pytest
from unicorn import UC_HOOK_CODE
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_second_analog_audio_power_low2_clear import OpaqueSecondAnalogAudioPowerLow2Clear,ADDRESS,READ_PC,PATH
from tests import test_ot208_second_analog_low2_clear as old
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_SECOND_ANALOG_INITIAL_LOW2_RUN')
    if not fw or not value:pytest.skip('external image and genuine initial-order second pre-low2 archive required')
    root=Path(value);path=root/'pre_low2.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='2414976fd8aa273121269981ffe5d246b122fca700e00e7f6c27f2ee9eeaba5c'
    proof=json.loads((root/'proof.json').read_text());assert proof['source_changes']==[] and proof['error']is None
    d=json.loads((root/'diagnostic.json').read_text());profile=OT208Profile(**d['settings'])
    m=load_state(OT208Machine(fw,profile),path)
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(208236862,347152539,READ_PC)
    return m,fw,profile,path,d


@pytest.fixture
def f(actual):
    m,_,_,_,d=actual;c=SimpleNamespace(image=m.firmware.data,diagnostic=d,
        low=bytearray(m.diagnostic_memory_read(0,0x100000)),sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),
        regs=[m.cpu.reg(i)for i in range(16)],backing={ADDRESS:255},
        first=deepcopy(m.opaque_second_analog_audio_power_read.snapshot()),
        old=deepcopy(m.opaque_analog_audio_power_low2_clear.snapshot()),afe=deepcopy(m.afe_pending_audio_start.snapshot()),
        wt=deepcopy(m.virtual_second_wt_stop_service.snapshot()),restart=deepcopy(m.analog_pending_ff_restart_request.snapshot()))
    def read(a,n):
        for base,data in((0,c.low),(0x40000000,c.sram),(0x08000000,c.image)):
            if base<=a<a+n<=base+len(data):return bytes(data[a-base:a-base+n])
        pytest.fail('guard attempted nonordinary read')
    c.read=read
    # Complete archive owns these private histories; detach its authority only
    # for isolated publication tests, without reconstructing receipts from RAM.
    c.analog=copy(m.analog_audio_power_request);c.analog.backing=c.backing
    c.kwargs=dict(memory_read=read,registers=lambda i:c.regs[i],analog_power_snapshot=c.analog.snapshot,
        authored_power_word=lambda:c.backing[ADDRESS],second_read_snapshot=lambda:c.first,first_low2_snapshot=lambda:c.old,
        afe_start_snapshot=lambda:c.afe,second_wt_stop_snapshot=lambda:c.wt,restart_snapshot=lambda:c.restart,
        record_partial_clear=c.analog.record_second_shutdown_low2_clear)
    c.owner=OpaqueSecondAnalogAudioPowerLow2Clear(c.image,**c.kwargs)
    return c


@pytest.mark.parametrize('global_first',[False,True])
def test_native13_steps_append_only_second_partial_preserving_all_initial_records(f,global_first):
    before=deepcopy(f.analog.snapshot());parents=deepcopy((f.first,f.old,f.afe,f.wt,f.restart))
    cpu,owner,reads,writes,path=old.run_native(f,global_first=global_first)
    assert path==[READ_PC,*PATH]and reads==[(ADDRESS,2,READ_PC)]and writes==[(ADDRESS,2,28,0x081842BC)]
    after=f.analog.snapshot();assert owner.snapshot()['completed']and owner.snapshot()['unknown_mask']==0xFFE0
    assert all(after[k]==v for k,v in before.items()if k not in('authored_configuration_word','partial_control_word'))
    assert after['captured_second_shutdown_low2_clear']==dict(address=ADDRESS,width=2,value=28,pc=0x081842BC,source_known_value=31,known_mask=31,unknown_mask=0xFFE0)
    assert after['partial_control_word']==dict(representative=28,known_mask=31,unknown_mask=0xFFE0)
    assert(f.first,f.old,f.afe,f.wt,f.restart)==parents and f.backing[ADDRESS]==28
    assert bytes(cpu.mem_read(0,len(f.low)))==f.low and bytes(cpu.mem_read(0x40000000,len(f.sram)))==f.sram
    with pytest.raises(Trap):f.analog.read_override(ADDRESS,2)
    with pytest.raises(Trap):f.analog.record_second_shutdown_low2_clear()


def test_all2048_unknown_upper_assignments_only_echo_same_word(f):
    old.test_all_2048_reserved_assignments_echo_to_only_the_same_word_and_converge(f)


@pytest.mark.parametrize('bad',['first-unissued','first-mask','old-unissued','old-mask','zero','third','mixed',
    'source','request-bool','clear-address','queue','object','repeat','width','pc','publisher'])
def test_wrong_history_caller_or_publisher_cannot_spend_output(f,bad):
    changes={}
    if bad=='first-unissued':f.first['completed']=False
    elif bad=='first-mask':f.first['unknown_mask']=0
    elif bad=='old-unissued':f.old['completed']=False
    elif bad=='old-mask':f.old['known_mask']=True
    elif bad=='zero':f.analog._second_queued_zero=dict(f.analog._second_queued_zero,value=255)
    elif bad=='third':f.analog._third_queued_ff=dict(f.analog._third_queued_ff,pc=0)
    elif bad=='mixed':f.analog._pending_ff_restart=deepcopy(f.analog._request)
    elif bad=='source':f.wt['request']['parents']['analog']='0'*64
    elif bad=='request-bool':f.wt['request']['address']=True
    elif bad=='clear-address':f.wt['captured_native_stop_clear']['address']-=4
    elif bad=='queue':f.low[0x45B7C]=2
    elif bad=='object':f.low[0x127D8]=3
    elif bad=='repeat':f.analog._second_shutdown_low2={}
    elif bad=='width':changes['width']=4
    elif bad=='pc':changes['pc']=READ_PC+2
    else:
        f.owner._record=lambda **kw:None
        # Missing publication must fail at the real global store, never by
        # replacing the authoritative callback with a successful fake result.
        f.kwargs['record_partial_clear']=f.owner._record
        before=deepcopy(f.analog.snapshot())
        with pytest.raises(Trap):old.run_native(f)
        assert f.analog.snapshot()==before;return
    f.owner.enabled=True;before=f.owner.snapshot(),deepcopy(f.analog.snapshot()),bytes(f.low),bytes(f.sram)
    if bad=='first-unissued':assert old.issue(f,**changes)is None
    else:
        with pytest.raises(Trap):old.issue(f,**changes)
    assert(f.owner.snapshot(),f.analog.snapshot(),bytes(f.low),bytes(f.sram))==before


@pytest.mark.parametrize('bad',['missing-partial','partial-bool','zero-bool','third-extra','mixed','wrong-value'])
def test_authority_union_is_typed_closed_and_atomic(f,bad):
    if bad=='missing-partial':del f.analog._partial_low2_clear
    elif bad=='partial-bool':f.analog._partial_low2_clear=dict(f.analog._partial_low2_clear,source_known_value=True)
    elif bad=='zero-bool':f.analog._second_queued_zero=dict(f.analog._second_queued_zero,value=False)
    elif bad=='third-extra':f.analog._third_queued_ff=dict(f.analog._third_queued_ff,extra=1)
    elif bad=='mixed':f.analog._pending_ff_restart=deepcopy(f.analog._request)
    before=deepcopy(f.analog.snapshot()),dict(f.backing)
    with pytest.raises(Trap):f.analog.record_second_shutdown_low2_clear(value=0 if bad=='wrong-value'else 28)
    assert(f.analog.snapshot(),f.backing)==before


@pytest.mark.parametrize('fresh_optional_record', [False, True])
def test_normal_machine_native13_steps_and_full_graph_roundtrip(actual,tmp_path,fresh_optional_record):
    _,fw,profile,path,_=actual;m=load_state(OT208Machine(fw,profile),path);owner=m.opaque_second_analog_audio_power_low2_clear
    if fresh_optional_record:
        # The archive loader scaffolds unissued records with None. A phone
        # that reached this ordering from reset leaves the restart absent.
        assert m.analog_audio_power_request._pending_ff_restart is None
        del m.analog_audio_power_request._pending_ff_restart
    original=deepcopy(m.analog_audio_power_request.snapshot());low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    def stop(u,pc,n,user):
        if m.pending is None and owner._completed:m.pending=('stop','second_initial_low2_clobbered');u.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=PATH[-1],end=PATH[-1])
    try:assert m.run(1,quantum=32)=='second_initial_low2_clobbered'
    finally:m.uc.hook_del(hook)
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    current=m.analog_audio_power_request.snapshot();assert all(current[k]==v for k,v in original.items()if k not in('authored_configuration_word','partial_control_word'))
    output=tmp_path/'second-initial-low2.ppst';save_state(m,output);r=load_state(OT208Machine(fw,profile),output)
    result=compare(m,r);assert result['equal'],result['differences']
    assert r.opaque_second_analog_audio_power_low2_clear._record.__self__ is r.analog_audio_power_request
    assert r.keypad.pressed==set()and r.virtual_sim_card.snapshot()['t0_commands']==139
