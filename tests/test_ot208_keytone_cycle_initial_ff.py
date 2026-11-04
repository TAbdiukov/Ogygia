"""Actual FF joins the captured original-order zero and first native wait."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.keytone_power_output_cycle import _digest
from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from tests import test_ot208_keytone_power_output_cycle as old


@pytest.fixture(scope='module')
def actual():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_KEYTONE_INITIAL_FF_RUN')
    if not firmware or not value:
        pytest.skip('external unlocked image and genuine original-order cycle3 pre-FF required')
    root=Path(value);p=root/'before_queued_ff.ppst'
    assert sha256(p.read_bytes()).hexdigest()=='d3cb045d1435eaf85b536f041f56199a4c4b75c2f0c4883e7ee7bc5870d7e5d9'
    d=json.loads((root/'diagnostic.json').read_text())
    assert json.loads((root/'proof.json').read_text())['source_changes']==[]
    m=load_state(OT208Machine(firmware,OT208Profile(**d['settings'])),p)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(210809085,388589061,old.STORE_PC)
    return m


@pytest.fixture
def f(actual):
    return old.ff_fixture.__wrapped__(actual)


def test_actual_ff_preserves_zero_and_source_history_with_unknown_upper11(f):
    before=deepcopy((f.owner.zero_snapshot(),f.keytone,f.programming,f.shutdown,f.stop,f.afe))
    assert old.issue_ff(f)
    s=f.owner.ff_snapshot();p=s['captured_request']['proof']
    assert p['keytone_request_write_ordinal']==58763 and p['keytone_observed_write_count']==58790
    assert p['kernel_clock']==2035 and p['known_gain_word']==68
    assert p['zero_request_sha256']==_digest(before[0]['captured_request'])
    assert f.authority.snapshot()['captured_keytone_cycle_outputs']==[
        before[0]['captured_request'],s['captured_request']]
    assert f.authority.snapshot()['partial_control_word']==dict(representative=31,known_mask=31,unknown_mask=65504)
    assert (f.owner.zero_snapshot(),f.keytone,f.programming,f.shutdown,f.stop,f.afe)==before
    with pytest.raises(Trap):old.issue_ff(f)


def test_original_native_ff_strh_keeps_all_ram_and_input_history(f):
    old.test_original_native_ff_strh_executes_without_ram_or_input_history_changes(f)


@pytest.mark.parametrize('changes',[dict(width=4),dict(width=True),dict(value=0),dict(pc=old.STORE_PC+2),
    dict(address=old.PORT+2),dict(sp=old.FRAME_SP+4)])
def test_exact_second_native_store_width_value_and_caller_required(f,changes):
    old.test_ff_requires_exact_second_native_h16_store(f,changes)


@pytest.mark.parametrize('bad',['missing-zero','zero-request-hash','zero-sleep-hash','zero-source-hash',
    'zero-program-hash','zero-cursor','zero-predecessors','saved-request','saved-sleep','saved-ordinal',
    'saved-analog','saved-program','shutdown','stop','afe','gain','gain-bool','native-code','gain-code',
    'wait-code','queue','am','flags','frame','timer','timer-entry','same-kernel','later-kernel','zero-clock',
    'zero-kernel','current-clock','sleep-return','request-pre','current-cursor','authority-zero-proof',
    'authority-old-ledger'])
def test_exact_same_zero_request_wait_and_current_native_sources_required(f,bad):
    old.test_ff_rejects_missing_changed_or_stale_zero_wait_and_native_source(f,bad)
