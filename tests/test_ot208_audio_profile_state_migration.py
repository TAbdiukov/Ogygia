"""New CPU-output/confinement history starts pristine on exact older states."""
from hashlib import sha256
import json
import os
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def migrated(tmp_path_factory):
    image, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_HEADSET_PROFILE_STATE_RUN')
    if not image or not value:
        pytest.skip('external image and genuine V57 pre-profile-copy archive required')
    root = Path(value); old = root/'pre-profile-copy.ppst'
    proof = json.loads((root/'native-proof.json').read_text())
    assert proof['comparison']['equal'] and proof['guest_patches'] is False
    assert sha256(old.read_bytes()).hexdigest() == 'ca0423340d5c9c5e20ba932dc3415b0626d9d688f11beeb287313d9f2c108512'
    profile = OT208Profile(**json.loads((root/'state-settings.json').read_text()))
    machine = load_state(OT208Machine(image, profile), old)
    assert machine.opaque_voice_analog_nonzero_read._issued is False
    assert machine.board.dsp_runtime_audio_copy._profile_copy is None
    assert machine.headset_route_analog_ff_request._followup_request is not None
    assert machine.virtual_keytone_start.snapshot()['issued_test_inputs'] == 2
    current = tmp_path_factory.mktemp('audio-profile-state')/'current.ppst'
    save_state(machine, current)
    return image, profile, old, current, machine


def rewrite(source, destination, *, actor, add):
    with ZipFile(source) as old, ZipFile(destination, 'w', compression=ZIP_DEFLATED) as new:
        for info in old.infolist():
            data = old.read(info.filename)
            if info.filename == 'manifest.json':
                m = json.loads(data)
                target = ('ot208.machine.OT208Machine' if actor == 'read' else
                          'ot208.dsp_runtime_audio_copy.DSPRuntimeAudioCopy')
                nodes = [n for n in m['graph']['nodes'] if n.get('cls') == target]
                assert len(nodes) == 1
                attrs = nodes[0]['attrs']
                field = 'opaque_voice_analog_nonzero_read' if actor == 'read' else '_profile_copy'
                if add:
                    assert field not in attrs; attrs[field] = None
                else:
                    assert field in attrs; attrs.pop(field)
                data = json.dumps(m, separators=(',', ':')).encode()
            new.writestr(info.filename, data)


def test_v57_adds_only_unissued_owners_and_preserves_complete_current_graph(migrated):
    image, profile, old, current, original = migrated
    clone = load_state(OT208Machine(image, profile), current)
    assert compare(original, clone)['equal']
    assert clone.board.dsp_runtime_audio_copy.authored_words() == original.board.dsp_runtime_audio_copy.registers
    assert clone.opaque_voice_analog_nonzero_read.snapshot()['issued'] is False


@pytest.mark.parametrize('actor', ['read', 'copy'])
@pytest.mark.parametrize('legacy', [True, False])
def test_missing_current_and_injected_future_fields_reject(migrated, tmp_path, actor, legacy):
    image, profile, old, current, original = migrated
    path = tmp_path/'invalid.ppst'
    rewrite(old if legacy else current, path, actor=actor, add=legacy)
    with pytest.raises(ValueError): load_state(OT208Machine(image, profile), path)
