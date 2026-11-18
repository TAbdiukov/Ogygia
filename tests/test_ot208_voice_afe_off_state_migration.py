"""A supplied idle input does not reconstruct the following native AFE clear."""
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
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_VOICE_AFE_OFF_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine V64 pre-AFE archive required')
    root = Path(value)
    old = root / 'pre-native-afe-operation-read.ppst'
    assert sha256(old.read_bytes()).hexdigest() == '9bed0eeeff46fbdbbe6fddbbc5288709ca3887f0dcaec0f9251e2cb7544e008b'
    proof = json.loads((root / 'proof.json').read_text(encoding='utf-8'))
    profile = OT208Profile(**proof['selected_profile'])
    machine = load_state(OT208Machine(firmware, profile), old)
    assert machine.virtual_voice_audio_off_zero._request is not None
    assert machine.opaque_voice_afe_off_clear._issued is False
    assert machine.board.afe._voice_audio_off_clear is None
    current = tmp_path_factory.mktemp('voice-afe-off-migration') / 'current.ppst'
    save_state(machine, current)
    return firmware, profile, old, current, machine


def test_v64_retains_actual_input_and_gains_only_unissued_clear(migrated):
    firmware, profile, old, current, machine = migrated
    clone = load_state(OT208Machine(firmware, profile), current)
    assert compare(machine, clone)['equal']
    assert clone.board.config[0x80400020] == 1
    assert clone.virtual_voice_audio_off_zero._request == machine.virtual_voice_audio_off_zero._request
    assert clone.opaque_voice_afe_off_clear._parents is None
    assert clone.board.afe._voice_audio_off_clear is None


@pytest.mark.parametrize('legacy', [True, False])
@pytest.mark.parametrize('authority', [True, False])
def test_legacy_future_and_missing_current_fields_reject(migrated, tmp_path, legacy, authority):
    firmware, profile, old, current, _ = migrated
    target = tmp_path / 'invalid.ppst'
    cls = 'ot208.afe_config.AFEConfiguration' if authority else 'ot208.machine.OT208Machine'
    field = '_voice_audio_off_clear' if authority else 'opaque_voice_afe_off_clear'
    with ZipFile(old if legacy else current) as source, ZipFile(target, 'w', compression=ZIP_DEFLATED) as out:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename == 'manifest.json':
                manifest = json.loads(data)
                nodes = [n for n in manifest['graph']['nodes'] if n.get('cls') == cls]
                assert len(nodes) == 1
                attrs = nodes[0]['attrs']
                if legacy:
                    assert field not in attrs
                    attrs[field] = None
                else:
                    assert field in attrs
                    attrs.pop(field)
                data = json.dumps(manifest, separators=(',', ':')).encode()
            out.writestr(info.filename, data)
    with pytest.raises(ValueError):
        load_state(OT208Machine(firmware, profile), target)


@pytest.mark.parametrize('field', ['_read', '_regs', '_cpsr', '_source', '_word', '_record', '_clock'])
def test_native_clear_callbacks_remain_bound_to_the_same_phone(migrated, monkeypatch, field):
    from ot208.state import _validate_voice_afe_off_clear
    machine = migrated[-1]
    with monkeypatch.context() as patch:
        patch.setattr(machine.opaque_voice_afe_off_clear, field, lambda *args, **kwargs: None)
        with pytest.raises(ValueError, match='binding'):
            _validate_voice_afe_off_clear(machine)
