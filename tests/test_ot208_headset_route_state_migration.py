"""A later route receipt cannot be reconstructed by loading an older state."""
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
    firmware, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_HEADSET_FOLLOWUP_RUN')
    if not firmware or not value:
        pytest.skip('external unlocked image and genuine pre-second-FF V56 archive required')
    root = Path(value); old = root/'pre-second-route-ff.ppst'
    assert sha256(old.read_bytes()).hexdigest() == 'b4415c605c444b09484aa4e16adbbe1142168ab7c6e5e0276daa435bc1a3dea6'
    profile = OT208Profile(**json.loads((root/'proof-diagnostic.json').read_text())['settings'])
    machine = load_state(OT208Machine(firmware, profile), old)
    assert machine.headset_route_analog_ff_request._request is not None
    assert machine.headset_route_analog_ff_request._followup_request is None
    current = tmp_path_factory.mktemp('headset-route-migration')/'current.ppst'
    save_state(machine, current)
    return firmware, profile, old, current, machine


def changed_field(source, destination, *, add):
    with ZipFile(source) as old, ZipFile(destination, 'w', compression=ZIP_DEFLATED) as new:
        for info in old.infolist():
            data = old.read(info.filename)
            if info.filename == 'manifest.json':
                manifest = json.loads(data)
                matches = [node for node in manifest['graph']['nodes']
                           if node.get('cls') == 'ot208.headset_route_analog_ff_request.HeadsetRouteAnalogFFRequest']
                assert len(matches) == 1
                attrs = matches[0]['attrs']
                if add:
                    assert '_followup_request' not in attrs
                    attrs['_followup_request'] = None
                else:
                    assert '_followup_request' in attrs
                    attrs.pop('_followup_request')
                data = json.dumps(manifest, separators=(',', ':')).encode()
            new.writestr(info.filename, data)


def test_actual_v56_adds_only_pristine_followup_and_current_roundtrip(migrated):
    firmware, profile, old, current, original = migrated
    clone = load_state(OT208Machine(firmware, profile), current)
    assert compare(original, clone)['equal']
    assert clone.headset_route_analog_ff_request._followup_request is None


@pytest.mark.parametrize('legacy', [True, False])
def test_receipt_field_cannot_be_laundered_across_policy_versions(migrated, tmp_path, legacy):
    firmware, profile, old, current, original = migrated
    tampered = tmp_path/'wrong-route-history.ppst'
    changed_field(old if legacy else current, tampered, add=legacy)
    with pytest.raises(ValueError):
        load_state(OT208Machine(firmware, profile), tampered)
