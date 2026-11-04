"""A fresh VLB output cannot be supplied by an older coefficient archive."""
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
    image, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_HEADSET_PRE_VLB_RUN')
    popup = os.environ.get('OT208_HEADSET_NATIVE_POPUP_RUN')
    if not image or not value or not popup:
        pytest.skip('external image, native pre-VLB V58 archive and exact popup profile required')
    old = Path(value)/'pre-vlb-read.ppst'
    assert sha256(old.read_bytes()).hexdigest() == '0cc3746c3a4bb29171cf3f2393bf9bc61d0d695b15a52894433ffbde4341ff77'
    profile = OT208Profile(**json.loads((Path(popup)/'next-frontier-diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(image, profile), old)
    assert machine.opaque_afe_vlb_set._profile_set is None
    assert machine.board.afe.vlb_masked_sets == 1
    assert len(machine.board.dsp_runtime_audio_copy._profile_copy['stores']) == 90
    current = tmp_path_factory.mktemp('vlb-profile-migration')/'current.ppst'
    save_state(machine, current)
    return image, profile, old, current, machine


def test_v58_adds_only_pristine_profile_output_and_restores_existing_history(migrated):
    image, profile, old, current, original = migrated
    clone = load_state(OT208Machine(image, profile), current)
    assert compare(original, clone)['equal']
    owner = clone.opaque_afe_vlb_set
    assert owner._record_profile.__self__ is clone.board.afe
    assert owner._profile_set is None and owner._issued is True


def rewrite(source, destination, *, add):
    with ZipFile(source) as old, ZipFile(destination, 'w', compression=ZIP_DEFLATED) as new:
        for info in old.infolist():
            data = old.read(info.filename)
            if info.filename == 'manifest.json':
                m = json.loads(data)
                nodes = [n for n in m['graph']['nodes'] if n.get('cls') == 'ot208.opaque_vlb_set.OpaqueAFEVLBSet']
                assert len(nodes) == 1
                attrs = nodes[0]['attrs']
                if add:
                    assert '_profile_set' not in attrs; attrs['_profile_set'] = None
                else:
                    assert '_profile_set' in attrs; attrs.pop('_profile_set')
                data = json.dumps(m, separators=(',', ':')).encode()
            new.writestr(info.filename, data)


@pytest.mark.parametrize('legacy', [True, False])
def test_future_output_field_and_missing_current_field_reject(migrated, tmp_path, legacy):
    image, profile, old, current, original = migrated
    path = tmp_path/'invalid.ppst'
    rewrite(old if legacy else current, path, add=legacy)
    with pytest.raises(ValueError): load_state(OT208Machine(image, profile), path)


def test_new_masked_publication_requires_its_request_but_generic_count_is_not_a_receipt(migrated, monkeypatch):
    from ot208.state import _validate_vlb_profile_set
    original = migrated[-1]
    with monkeypatch.context() as patch:
        # Explicit corruption negatives; no CPU or hardware output is supplied.
        patch.setattr(original.board.afe, 'vlb_masked_sets', 2)
        with pytest.raises(ValueError): _validate_vlb_profile_set(original)
    with monkeypatch.context() as patch:
        patch.setattr(original.board.afe, 'iir_request_count', 3)
        _validate_vlb_profile_set(original)


def test_profile_publisher_binding_cannot_be_replaced(migrated, monkeypatch):
    from ot208.state import _validate_vlb_profile_set
    original = migrated[-1]
    with monkeypatch.context() as patch:
        patch.setattr(original.opaque_afe_vlb_set, '_record_profile', lambda **kwargs: None)
        with pytest.raises(ValueError, match='binding'): _validate_vlb_profile_set(original)
