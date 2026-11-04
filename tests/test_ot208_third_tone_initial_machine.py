"""Normal current-state restoration of the actual third A programming chain."""
from hashlib import sha256
import json,os
from pathlib import Path
import pytest
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def evidence():
    fw=os.environ.get('OT208_UNLOCKED_FIRMWARE');value=os.environ.get('OT208_THIRD_TONE_VBI_RUN')
    if not fw or not value:pytest.skip('external image and genuine third A pre-second-tone state required')
    root=Path(value);path=root/'pre_second_tone.ppst'
    assert sha256(path.read_bytes()).hexdigest()=='176a992067b379e9c1eed52eebd2bc29c0e9e4fe49f83c4740d3cf3088625dab'
    d=json.loads((root/'diagnostic.json').read_text());p=json.loads((root/'proof.json').read_text())
    assert p['source_changes']==[]and p['error']is None
    return fw,OT208Profile(**d['settings']),path


def phone(evidence,path=None):return load_state(OT208Machine(evidence[0],evidence[1]),path or evidence[2])


@pytest.fixture(scope='module')
def current(evidence,tmp_path_factory):
    m=phone(evidence);path=tmp_path_factory.mktemp('third-a-current')/'complete.ppst';save_state(m,path)
    return m,path


def test_actual_complete_chain_restores_all_cpu_graph_memory_and_bindings(evidence,current):
    m,path=current;r=phone(evidence,path)
    result=compare(m,r);assert result['equal'],result['differences']
    assert(m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(208249157,347311099,0x081880E6)
    p=m.dsp_third_upsample_fir_copy._initial_followup_request
    assert p['handle_address']==0x127D8 and p['med_request_address']==0x12820
    assert all(getattr(m,name).snapshot()['initial_followup_request']==p for name in
        ('afe_third_med_configuration_cycle','opaque_third_afe_audio_operation_reassert','vbi_third_audio_notification'))
    assert m.virtual_second_keytone_start.snapshot()['issued_test_inputs']==0
    assert m.virtual_initial_playback_ack.snapshot()['issued_test_inputs']==1
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications']==m.virtual_second_wt_stop_service.snapshot()['issued_notifications']==7
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs']==2
    assert m.virtual_sim_card.snapshot()['t0_commands']==m.sim_dma.snapshot()['accepted_starts']==139
    assert m.keypad.pressed==set()and m.keypad.snapshot()['edge_count']==6
    assert m.diagnostic_memory_read(0x42E38,2)==bytes.fromhex('0304')
    assert r.afe_third_med_configuration_cycle._third.__self__ is r.dsp_third_upsample_fir_copy
    assert r.opaque_third_afe_audio_operation_reassert._second.__self__ is r.dsp_third_upsample_fir_copy


@pytest.mark.parametrize('bad',['missing-field','lost-descriptor','prefix-truncated','vbi-copy-missing','vbi-copy-bool'])
def test_current_or_late_a_history_cannot_drop_its_owned_source(evidence,current,tmp_path,bad):
    def change(manifest):
        ns=manifest['graph']['nodes'];root=ns[manifest['graph']['root']['ref']]['attrs']
        fir=ns[root['dsp_third_upsample_fir_copy']['ref']]['attrs']
        def item(ref,key):return next(v for k,v in ns[ref['ref']]['items']if k==key)
        if bad=='missing-field':del fir['_initial_followup_request']
        elif bad=='lost-descriptor':fir['_initial_followup_request']=None
        elif bad=='prefix-truncated':
            copy=ns[fir['_copy']['ref']]['attrs'];ns[copy['_writes']['ref']]['items'].pop()
        else:
            vbi=ns[root['vbi_third_audio_notification']['ref']]['attrs'];proof=item(vbi['_request'],'proof')
            pairs=ns[proof['ref']]['items'];i=next(n for n,pair in enumerate(pairs)if pair[0]=='initial_followup_request')
            if bad=='vbi-copy-missing':pairs.pop(i)
            else:
                descriptor=pairs[i][1];native_open=item(descriptor,'native_open_write')
                fields=ns[native_open['ref']]['items']
                next(pair for pair in fields if pair[0]=='value')[1]=False
    path=tmp_path/(bad+'.ppst');rewrite(current[1],path,change)
    with pytest.raises(ValueError):phone(evidence,path)
