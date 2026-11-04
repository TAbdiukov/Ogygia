"""A completed coefficient request does not invent its later VLB request."""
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
    image, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_CANCEL_PRE_VLB0_RUN')
    if not image or not value:
        pytest.skip('external image and actual V60 post-copy/pre-OR8 state required')
    root = Path(value); old = root/'pre-profile0-vlb-read.ppst'
    assert sha256(old.read_bytes()).hexdigest() == 'd05472a9f0d3018c9c22a20ff22261da59eb0cf71a4a86c50780ca5ad6869d1c'
    diagnostic = json.loads((root/'pre-vlb-diagnostic.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    machine = load_state(OT208Machine(image, profile), old)
    assert machine.opaque_afe_vlb_set._profile_sets is None
    assert len(machine.board.dsp_runtime_audio_copy._profile_copies) == 1
    current = tmp_path_factory.mktemp('vlb-sequence-migration')/'current.ppst'
    save_state(machine, current)
    return image, profile, old, current, machine


def test_v60_migrates_pristine_request_ledger_with_both_actual_sources_bound(migrated):
    image, profile, old, current, original = migrated
    clone = load_state(OT208Machine(image, profile), current)
    assert compare(original, clone)['equal']
    owner = clone.opaque_afe_vlb_set
    assert owner._profile_sets is None
    assert owner._current_copies.__self__ is clone.board.dsp_runtime_audio_copy
    assert owner._record_followup.__self__ is clone.board.afe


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
                    assert '_profile_sets' not in attrs; attrs['_profile_sets'] = None
                else:
                    assert '_profile_sets' in attrs; attrs.pop('_profile_sets')
                data = json.dumps(m, separators=(',', ':')).encode()
            new.writestr(info.filename, data)


@pytest.mark.parametrize('legacy', [True, False])
def test_older_future_field_and_missing_current_ledger_reject(migrated, tmp_path, legacy):
    image, profile, old, current, original = migrated
    path = tmp_path/'invalid.ppst'
    rewrite(old if legacy else current, path, add=legacy)
    with pytest.raises(ValueError): load_state(OT208Machine(image, profile), path)


@pytest.mark.parametrize('field', ['_current_copies', '_record_followup'])
def test_followup_source_or_publisher_cannot_be_detached(migrated, monkeypatch, field):
    from ot208.state import _validate_vlb_profile_set
    original = migrated[-1]
    with monkeypatch.context() as patch:
        patch.setattr(original.opaque_afe_vlb_set, field, lambda **kwargs: None)
        with pytest.raises(ValueError, match='binding'): _validate_vlb_profile_set(original)
