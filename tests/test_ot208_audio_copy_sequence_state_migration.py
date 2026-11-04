"""Later CPU coefficient requests require their own observed-store ledger."""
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
    image, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_CANCEL_PRE_PROFILE0_RUN')
    if not image or not value:
        pytest.skip('external image and exact V59 post-cancel pre-store archive required')
    root = Path(value); old = root/'pre-profile0-store.ppst'
    assert sha256(old.read_bytes()).hexdigest() == '8829e74fa255cd24fe36669d986a2b06b453036e20cf8d729adf2b3d5dc1452c'
    profile = OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(image, profile), old)
    owner = machine.board.dsp_runtime_audio_copy
    assert owner._profile_copies is None and len(owner._profile_copy['stores']) == 90
    assert machine.opaque_afe_vlb_set._profile_set is not None
    current = tmp_path_factory.mktemp('copy-sequence-migration')/'current.ppst'
    save_state(machine, current)
    return image, profile, old, current, machine


def test_v59_adds_only_pristine_followups_and_rebuilds_historical_vlb_binding(migrated):
    image, profile, old, current, original = migrated
    clone = load_state(OT208Machine(image, profile), current)
    assert compare(original, clone)['equal']
    owner = clone.board.dsp_runtime_audio_copy
    callback = clone.opaque_afe_vlb_set._copies
    assert callback.__self__ is owner
    assert callback.__func__ is type(owner).retained_profile_snapshot
    assert callback() == owner.retained_profile_snapshot()
    assert owner._profile_copies is None


def rewrite(source, destination, *, add):
    with ZipFile(source) as old, ZipFile(destination, 'w', compression=ZIP_DEFLATED) as new:
        for info in old.infolist():
            data = old.read(info.filename)
            if info.filename == 'manifest.json':
                m = json.loads(data)
                nodes = [n for n in m['graph']['nodes'] if n.get('cls') == 'ot208.dsp_runtime_audio_copy.DSPRuntimeAudioCopy']
                assert len(nodes) == 1
                attrs = nodes[0]['attrs']
                if add:
                    assert '_profile_copies' not in attrs; attrs['_profile_copies'] = None
                else:
                    assert '_profile_copies' in attrs; attrs.pop('_profile_copies')
                data = json.dumps(m, separators=(',', ':')).encode()
            new.writestr(info.filename, data)


@pytest.mark.parametrize('legacy', [True, False])
def test_old_future_field_or_missing_current_field_rejects(migrated, tmp_path, legacy):
    image, profile, old, current, original = migrated
    path = tmp_path/'invalid.ppst'
    rewrite(old if legacy else current, path, add=legacy)
    with pytest.raises(ValueError): load_state(OT208Machine(image, profile), path)


def test_public_projection_cannot_replace_the_historical_vlb_source(migrated, monkeypatch):
    from ot208.state import _validate_vlb_profile_set
    original = migrated[-1]
    with monkeypatch.context() as patch:
        patch.setattr(original.opaque_afe_vlb_set, '_copies', original.board.dsp_runtime_audio_copy.snapshot)
        with pytest.raises(ValueError, match='binding'): _validate_vlb_profile_set(original)
