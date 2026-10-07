"""Saved radio proof caches cannot redefine the original tag22 contract."""
import pytest

from ot715.factory_resources import RADIO_METADATA_JOIN_PC, RADIO_ORIGINAL_RECORD
from phoneemu.savestates import load_state, save_state
from test_ot715_c_sound_state import accepted_cue, live_identity
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.mark.parametrize('address', [RADIO_METADATA_JOIN_PC, RADIO_ORIGINAL_RECORD + 8,
                                   0x03F0C17C])
def test_changed_original_radio_and_saved_expected_cache_preserve_live_audio(
        guarded, tmp_path, monkeypatch, address):
    from phoneemu.audio.host import HostAudio
    machine, guard = guarded
    outputs = []
    monkeypatch.setattr(HostAudio, 'firmware_pcm_clip',
                        lambda sink, *args, **kwargs: outputs.append(sink) or True)
    accepted_cue(machine, guard)
    fallback = machine.factory_fallback
    original = machine.read(address, 1)
    proofs = fallback._runtime_guards
    archive = tmp_path / 'changed-original-radio-and-proofs.ppst'
    machine.write(address, bytes((original[0] ^ 1,)))
    # Both bytes and serialized expected-proof arrays can be corrupted in
    # one archive. Only the fresh external firmware is authoritative.
    fallback._runtime_guards = [(start, machine.read(start, len(expected)))
                                for start, expected in proofs]
    try:
        save_state(machine, archive)
    finally:
        machine.write(address, original)
        fallback._runtime_guards = proofs
    before = live_identity(machine)
    with pytest.raises(ValueError, match='original radio22'):
        load_state(machine, archive)
    assert live_identity(machine) == before and outputs == [machine.host_audio]
