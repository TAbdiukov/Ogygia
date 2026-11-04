"""Cycle3 initial-order nonzero/low2 proofs; constructed low2 is labelled."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
import pytest

from ot208.analog_audio_power_request import AnalogAudioPowerRequest
from ot208.analog_shutdown_output_cycle import AnalogShutdownOutputCycle
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from tests import test_ot208_analog_shutdown_output_cycle as old


@pytest.fixture(scope='module')
def evidence():
    firmware, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ANALOG_INITIAL_CYCLE_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine original-order cycle3 preanalog required')
    root = Path(value)
    assert sha256((root/'before_third_analog.ppst').read_bytes()).hexdigest() == '1f71492f264a3ce9dcb1d409dbffed3e4bead4bce8aecab7d3d321a6c16c0cca'
    d = json.loads((root/'diagnostic.json').read_text())
    p = json.loads((root/'proof.json').read_text())
    assert p['error'] is None and p['source_changes'] == []
    assert d['registers']['registers'][15] == old.READ_PC
    return SimpleNamespace(root=root, diagnostic=d, image=load_unlocked(firmware)[0].data,
        low=(root/'low-ram.bin').read_bytes(), sram=(root/'sram.bin').read_bytes())


@pytest.fixture
def f(evidence):
    d = evidence.diagnostic
    c = SimpleNamespace(image=evidence.image, diagnostic=d, low=bytearray(evidence.low), sram=bytearray(evidence.sram),
        regs=d['registers']['registers'][:], backing={old.ADDRESS:255},
        **{name:deepcopy(d[key]) for name,key in old.PARENTS.items()})
    def read(a,n):
        if 0x08000000 <= a < a+n <= 0x08400000:return c.image[a-0x08000000:a-0x08000000+n]
        source,offset = (c.sram,a-0x40000000) if a>=0x40000000 else (c.low,a)
        return bytes(source[offset:offset+n])
    c.read = read
    c.analog = AnalogAudioPowerRequest(c.image,c.backing,memory_read=read,registers=lambda n:c.regs[n],
        afe_start_snapshot=lambda:c.afe,vbi_snapshot=lambda:d['vbi_pending_audio_notification'],enabled=True)
    for private,public in (('_request','captured_request'),('_partial_low2_clear','captured_partial_low2_clear'),
        ('_second_queued_zero','captured_second_queued_zero'),('_third_queued_ff','captured_third_queued_ff'),
        ('_second_shutdown_low2','captured_second_shutdown_low2_clear'),
        ('_second_keytone_zero','captured_second_keytone_zero'),('_second_keytone_ff','captured_second_keytone_ff')):
        setattr(c.analog,private,deepcopy(d['analog_audio_power_request'][public]))
    assert c.analog.snapshot()==d['analog_audio_power_request']
    c.kwargs=dict(memory_read=read,registers=lambda n:c.regs[n],authored_power_word=lambda:c.backing[old.ADDRESS],
        analog_power_snapshot=c.analog.snapshot,stop_snapshot=lambda:c.stop,audio_off_snapshot=lambda:c.off,
        afe_start_snapshot=lambda:c.afe,prior_read_snapshot=lambda:c.prior_read,prior_low2_snapshot=lambda:c.prior_low2,
        zero_snapshot=lambda:c.zero,ff_snapshot=lambda:c.ff,record_partial_clear=c.analog.record_shutdown_cycle_low2)
    c.owner=AnalogShutdownOutputCycle(c.image,**c.kwargs)
    return c


def test_actual_known_low5_determines_only_nonzero_and_keeps_all_old_records(f):
    old.test_actual_cycle3_admits_known_low5_only_and_preserves_every_prior_record(f)


def test_original_native_nonzero_path_is_store_free_and_preserves_all_parents(f):
    old.test_actual_native_nine_instruction_branch_converges_without_ram_or_parent_changes(f)


def test_explicitly_constructed_low2_uses_native_13_steps_and_only_appends_one_partial(f):
    old.test_constructed_low2_fragment_runs_original_thirteen_instructions_and_publishes_only_masked_output(f)


def test_disabled_or_pre_state2_delegates_without_guest_inspection(f):
    old.test_intrinsic_off_and_unproved_stop_do_not_observe_guest_or_supply_data(f)


@pytest.mark.parametrize('bad',['first-partial','old-zero','old-ff','mixed-restart','mask','source-binding',
    'request-bool','clear-address','queue','object','width','prior-read','prior-clear','zero-hash','gain'])
def test_original_history_and_fresh_actual_third_request_are_required(f,bad):
    args={}
    if bad=='first-partial':f.analog._partial_low2_clear['unknown_mask']=0
    elif bad=='old-zero':f.analog._second_queued_zero['value']=255
    elif bad=='old-ff':f.analog._third_queued_ff['value']=0
    elif bad=='mixed-restart':f.analog._pending_ff_restart=deepcopy(f.analog._request)
    elif bad=='mask':f.analog._second_shutdown_low2['known_mask']=True
    elif bad=='source-binding':f.stop['request']['parents']['analog']='0'*64
    elif bad=='request-bool':f.stop['request']['address']=True
    elif bad=='clear-address':f.stop['captured_native_stop_clear']['address']=0x12749
    elif bad=='queue':f.low[0x45B7C]=4
    elif bad=='object':f.low[0x127D8]=5
    elif bad=='width':args['width']=4
    elif bad=='prior-read':f.prior_read['completed']=False
    elif bad=='prior-clear':f.prior_low2['unknown_mask']=0
    elif bad=='zero-hash':f.zero['captured_request']['proof']['source_analog_history_sha256']='0'*64
    else:f.ff['captured_request']['proof']['known_gain_word']=True
    before=f.analog.snapshot(),dict(f.backing)
    with pytest.raises(Trap):old.issue(f,**args)
    assert (f.analog.snapshot(),f.backing)==before
    assert not f.owner.snapshot()['nonzero_read']['issued']
