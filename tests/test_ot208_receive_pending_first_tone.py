"""Actual pending Wood prefix; detached negative fixtures supply no RF word."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_deferred import _View
from ot208.receive_pending_first_tone import (source_snapshot, capture_pending_first_tone,
    validate_pending_first_tone)
from ot208.native_receive_job_cancellation import digest
from phoneemu import savestates
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def actual():
    root, firmware = os.environ.get('OT208_PENDING_FIRST_TONE_RUN'), os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not root or not firmware:
        pytest.skip('external image and genuine pending first Wood pre-read archive required')
    root = Path(root); path = root/'pre-pending-receive.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '7e7c3c37c4d1e2fed81664d3a4027fb680e1156d0c7e2a53605055f1e1a3ebb7'
    proof = json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    diagnostic = json.loads((root/'diagnostic.json').read_text())
    m = savestates.load_state(OT208Machine(firmware,OT208Profile(**diagnostic['settings'])),path)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15)) == (85658514,147308660,0x0818365E)
    assert len(m.dsp_runtime_request_epoch._requests) == 1132
    return m


@pytest.fixture
def f(actual):
    m=actual;e=m.dsp_runtime_request_epoch
    f=SimpleNamespace(image=m.firmware.data,low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),
        regs=[m.cpu.reg(n)for n in range(16)],tick=m.device_clock(),source=deepcopy(source_snapshot(m)),
        marker=deepcopy(e._input_marker()))
    f.current_source=deepcopy(f.source)
    def read(address,size):
        for begin,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if begin <= address < address+size <= begin+len(data):
                return bytes(data[address-begin:address-begin+size])
        pytest.fail('read-only proof inspected an MMIO or unbounded source')
    f.owner=SimpleNamespace(job_serial=2,_image=f.image,_read=read,_regs=lambda n:f.regs[n],
        _clock=lambda:f.tick,_input_words=e._input_words,_input_serial=e._input_serial,
        _input_stage=e._input_stage,_input_triplet=deepcopy(e._input_triplet),
        _input_latest=deepcopy(e._input_latest),_requests=list(e._requests),_commits=e._commits,
        _original_receive=e._original_receive,_input_marker=lambda:f.marker,
        _audio_program=lambda:f.current_source,_audio_stop=lambda:f.current_source['stop'])
    f.view=_View(f.owner);f.owner._ordinary=f.view._ordinary
    return f


def test_actual_factory_and_guard_are_pure_and_keep_real_stopped_ancestry(actual,f):
    before=actual.instruction_clock(),actual.device_clock(),actual.dsp_runtime_request_epoch._input_words
    proof=capture_pending_first_tone(f.view,f.source)
    validate_pending_first_tone(f.view,proof)
    assert proof['logical_serial']==proof['first_serial']==1128
    assert proof['captured_request_count']==1132
    assert proof['source']['fir']['cold_first_tone_request']['med_request_address']==0x12820
    assert proof['source']['med']['completed'] is True
    assert proof['source']['operation']['issued'] is False
    assert proof['source']['vbi']['mcu_notification_requests']==0
    assert proof['stopped_latest']['job_logical_serial']==1127
    assert proof['stopped_triplet']['stopped_audio_proof']['transition']['first_serial']==1124
    assert proof['first_marker_observation']==dict(marker_count=322,request_serial=737,
        owner_write_count=22827,accepted_barrier=22739,superseded=414)
    proof['source']['fir']['cold_first_tone_request']['med_request_address']=0
    assert f.source['fir']['cold_first_tone_request']['med_request_address']==0x12820
    assert before==(actual.instruction_clock(),actual.device_clock(),actual.dsp_runtime_request_epoch._input_words)


@pytest.mark.parametrize('kind',['job','serial','stage','words','request-count','sp','flags','am-state',
    'producer','consumer','new-start','marker-byte','off-flag','registry','player','asset','primitive',
    'ilm','copy-code','source-missing','first-stop','new-open','descriptor','fir-word','fir-count',
    'med-access','med-count','configuration','operation','vbi','factory-validation','fir-parent',
    'med-parent','stopped-origin','stopped-latest','marker'])
def test_unproved_live_phase_rejects_without_spending_or_mutating_state(f,kind):
    addresses={'flags':0xBB544,'am-state':0x45BAC,'producer':0x45BB4,'consumer':0x45BB8,
        'new-start':0x45BCC,'marker-byte':0xBB4C0,'off-flag':0x45B78,'registry':0x6B624,
        'player':0x12700,'asset':0x1C9EC,'primitive':0x12820,'ilm':0x28078}
    if kind in addresses:f.low[addresses[kind]]^=1
    elif kind=='job':f.owner.job_serial=3
    elif kind=='serial':f.owner._input_serial+=1
    elif kind=='stage':f.owner._input_stage=True
    elif kind=='words':f.owner._input_words-=1
    elif kind=='request-count':f.owner._requests.pop()
    elif kind=='sp':f.regs[13]-=4
    elif kind=='copy-code':f.sram[0x321A]^=1
    elif kind=='source-missing':f.source.pop('fir')
    elif kind=='first-stop':f.source['stop']['service']['issued_notifications']=6
    elif kind=='new-open':f.source['stop']['service']['invalidating_stop_write']=None
    elif kind=='descriptor':f.source['med']['cold_first_tone_request']['med_request_address']=0x127D8
    elif kind=='fir-word':f.source['fir']['captured_writes'][0]['value']^=1
    elif kind=='fir-count':f.source['fir']['captured_halfwords']=15
    elif kind=='med-access':f.source['med']['captured_accesses'][1]['value']=0x900
    elif kind=='med-count':f.source['med']['mcu_configuration_writes']=True
    elif kind=='configuration':f.source['med']['shared_configuration_word']=0x100
    elif kind=='operation':f.source['operation']['issued']=True
    elif kind=='vbi':f.source['vbi']['mcu_notification_requests']=1
    elif kind=='factory-validation':f.source['pending_parent_validation']=None
    elif kind in ('fir-parent','med-parent'):
        which,key=('fir','first_copy_and_predecessor_history_sha256')if kind=='fir-parent'else('med','predecessor_history_sha256')
        f.source[which][key]='0'*64
        f.source['pending_parent_validation'][which+'_parent_sha256']='0'*64
    elif kind=='stopped-origin':f.owner._input_triplet.pop('stopped_audio_proof')
    elif kind=='stopped-latest':f.owner._input_latest['job_logical_serial']-=1
    elif kind=='marker':f.marker['issued_test_inputs']+=1
    else:raise AssertionError(kind)
    before=bytes(f.low),bytes(f.sram),deepcopy(f.source),f.owner._input_words,f.tick
    with pytest.raises(Trap):capture_pending_first_tone(f.view,f.source)
    assert (bytes(f.low),bytes(f.sram),f.source,f.owner._input_words,f.tick)==before


@pytest.mark.parametrize('kind',['source','source-parent','prefix','code','clock','request-count',
    'serial','origin','old-latest','old-marker','marker-credit','marker-replacement','marker-barrier'])
def test_stored_receipt_cannot_replace_its_actual_programming_or_gap(f,kind):
    proof=capture_pending_first_tone(f.view,f.source)
    if kind=='source':proof['source']['fir']['captured_writes'][0]['value']^=1
    elif kind=='source-parent':
        proof['source']['fir']['first_copy_and_predecessor_history_sha256']='0'*64
        proof['source']['pending_parent_validation']['fir_parent_sha256']='0'*64
    elif kind=='prefix':proof['source_prefix_sha256']='0'*64
    elif kind=='code':proof['native_code_sha256'][0]='0'*64
    elif kind=='clock':proof['captured_device_tick']=f.tick+1
    elif kind=='request-count':proof['captured_request_count']=1128
    elif kind=='serial':proof['logical_serial']=1132
    elif kind=='origin':proof['stopped_triplet'].pop('stopped_audio_proof')
    elif kind=='old-latest':proof['stopped_latest']['job_logical_serial']-=1
    elif kind=='old-marker':proof['stopped_triplet']['stopped_audio_proof']['transition']['first_marker_observation']['marker_count']+=1
    else:
        key={'marker-credit':'marker_count','marker-replacement':'superseded','marker-barrier':'accepted_barrier'}[kind]
        proof['first_marker_observation'][key]+=1
    proof['source_sha256']=digest(proof['source'])
    with pytest.raises(Trap):validate_pending_first_tone(f.view,proof)


def test_historical_receipt_joins_immutable_records_after_later_backing_projection(f):
    proof=capture_pending_first_tone(f.view,f.source)
    # Explicit synthetic metadata evolution only; no CPU or peripheral response.
    f.current_source['pending_parent_validation']=None
    f.current_source['operation']['issued']=True
    f.current_source['med']['shared_configuration_word']=0x100
    f.current_source['med']['shared_pending_operation_word']=0
    validate_pending_first_tone(f.view,proof)
    assert proof['source']['med']['shared_configuration_word']==0x900
    assert proof['source']['med']['shared_pending_operation_word']==1
    assert f.owner._input_words==3381
