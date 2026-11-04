"""Accessory edges retain native transport and complete save-state ownership."""
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    directory = os.environ.get('OT208_HEADSET_SEED_RUN')
    if not firmware or not directory:
        pytest.skip('external unlocked firmware and genuine drained SIM state required')
    root = Path(directory)
    path = root / 'after-release-window.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '1f7f694eb9e36a01518ef9b26b894561fe92c27773665a467543cb3c17045f40'
    profile = OT208Profile(**json.loads((root / 'diagnostic.json').read_text())['settings'])
    return firmware, profile, path


def phone(evidence, path=None):
    return load_state(OT208Machine(evidence[0], evidence[1]), path or evidence[2])


def test_old_state_gains_only_an_inactive_pristine_endpoint(evidence, tmp_path):
    m = phone(evidence)
    owner = m.virtual_headset
    owner.validate_state()
    assert owner.enabled and owner._actions == owner._events == []
    assert owner._requested_connected is owner._published_line is None
    assert owner.read_override(0x80020100, 4) is None
    path = tmp_path / 'new-pristine.ppst'
    save_state(m, path)
    assert compare(m, phone(evidence, path))['equal']


def test_native_eint_transport_acknowledges_the_selected_accessory_edge(evidence, tmp_path):
    m = phone(evidence)
    before = m.virtual_sim_card.snapshot()
    m.set_headset_connected(True)
    seen = []
    def stop(uc, pc, size, user):
        seen.append(pc)
        m.pending = ('stop', 'headset_native_ack_boundary')
        uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080DD1BC, end=0x080DD1BC)
    try:
        assert m.run(40, quantum=256) == 'headset_native_ack_boundary', m.virtual_headset.snapshot()
    finally:
        m.uc.hook_del(hook)
    assert seen == [0x080DD1BC]
    owner = m.virtual_headset
    owner.validate_state()
    assert len(owner._actions) == len(owner._events) == 1
    event = owner._events[0]
    assert event['source']['callback'] == 0x081855E5
    assert event['source']['logical_source'] == 11 and event['source']['hardware_line'] == 10
    assert event['acknowledgement'] is not None
    assert event['acknowledgement']['pc'] == 0x080DD1BA
    assert event['acknowledgement']['device_tick'] == 346830798
    assert owner._pending_event == 0 and not owner._irq_asserted
    assert event['pending_status'] is False and event['native_completion'] is None
    assert len(event['acknowledgements']) == len(event['qualifications']) == 1
    assert m.virtual_sim_card.snapshot() == before
    assert not m.keypad.pressed
    path = tmp_path / 'native-headset-ack.ppst'
    save_state(m, path)
    assert compare(m, phone(evidence, path))['equal']


def test_current_state_cannot_drop_headset_history(evidence, tmp_path):
    m = phone(evidence)
    path = tmp_path / 'complete.ppst'
    save_state(m, path)
    def change(manifest):
        nodes = manifest['graph']['nodes']
        root = nodes[manifest['graph']['root']['ref']]['attrs']
        owner = nodes[root['virtual_headset']['ref']]['attrs']
        del owner['_actions']
    broken = tmp_path / 'missing-history.ppst'
    rewrite(path, broken, change)
    with pytest.raises(ValueError, match='Incomplete OT208 state fields'):
        phone(evidence, broken)


def test_legacy_archive_cannot_inject_future_accessory_owner(evidence, tmp_path):
    def change(manifest):
        nodes = manifest['graph']['nodes']
        nodes[manifest['graph']['root']['ref']]['attrs']['virtual_headset'] = None
    broken = tmp_path / 'legacy-future-owner.ppst'
    rewrite(evidence[2], broken, change)
    with pytest.raises(ValueError, match='future headset actions'):
        phone(evidence, broken)
