"""Native1918 before CONTROL configures a live tone; it does not retire it."""
import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot715.state import dispose
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import start_request, publish, action, exhausted
from test_ot715_prestart_sound_update import original_refresh_queue


def started_refresh(machine, guard, request=2):
    machine._remap_low_ram()
    model = guard.key_sound_stream
    packet = start_request(machine, guard, request)
    publish(machine, guard, packet, model.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert model.phase == 'started'
    machine.factory_fallback.key_sound_resources.packed += 1
    machine.write(0x0307EBA7, bytes(((request + 1) & 255,)))
    machine.write(0x03098738, b'\0')
    machine.dsp_mailbox.audio_setup = (0x8300, 0)
    return model


def stream_identity(model):
    return (model.phase, model.starts, model.controls, model.data_frames, model.replies,
            model.acknowledgements, model.stops, model.releases, model.superseded,
            model.cleanup.completions, model.row_generation)


@pytest.mark.parametrize('request_id', [0, 2, 255])
def test_original1918_copy_and_delayed_parameter_leave_started_request_live(guarded, request_id):
    machine, guard = guarded
    model = started_refresh(machine, guard, request_id)
    before = stream_identity(model)
    slot = original_refresh_queue(machine)
    sound = machine.factory_fallback.sound_resources
    token = ('started_configuration', 1, request_id)
    assert sound.update_tokens[slot]['generation'] == model.started_update == token
    assert sound.update_tokens[slot]['returned']
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(1)
    assert stream_identity(model) == before and model.started_update_completions == 0
    machine.dsp_mailbox.advance(1)
    assert stream_identity(model) == before
    assert model.started_update is None and model.started_update_completions == 1
    assert sound.update_completions == 1 and not sound.update_tokens
    assert machine.dsp_mailbox.reply is None
    # Only genuine CONTROL/DATA can create the subsequent reply.
    action(machine, 3, 7, 4)
    machine.write(0x03098738, b'\1')
    publish(machine, guard, model.CONTROL, model.CONTROL_SOURCES)
    machine.dsp_mailbox.advance(2)
    exhausted(machine, model)
    publish(machine, guard, model.DATA, model.DATA_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert machine.dsp_mailbox.reply == (0x02B7, request_id)
    assert model.replies == 1 and model.superseded == model.stops == model.releases == 0


def test_original_full_queue_withdraws_live_configuration_without_retirement(guarded):
    machine, guard = guarded
    model = started_refresh(machine, guard)
    before = stream_identity(model)
    original_refresh_queue(machine, full=True)
    assert model.started_update is None and model.started_update_completions == 0
    assert stream_identity(model) == before
    assert not machine.factory_fallback.sound_resources.update_tokens


@pytest.mark.parametrize('mutation', ['phase', 'request', 'row', 'counter', 'native_state',
    'native_started', 'allocation', 'ring', 'source', 'offset', 'inflight', 'pending', 'stop'])
def test_started_configuration_rejects_missing_or_changed_native_origin(guarded, mutation):
    machine, guard = guarded
    model = started_refresh(machine, guard)
    _, ring, _ = model._allocation()[0]
    if mutation == 'phase': model.phase = 'controlled'
    elif mutation == 'request': model.request_id = 3
    elif mutation == 'row': machine.factory_fallback.key_sound_resources.packed += 1
    elif mutation == 'counter': machine.write(0x0307EBA7, b'\4')
    elif mutation == 'native_state': machine.write(0x03098715, b'\3')
    elif mutation == 'native_started': machine.write(0x03098738, b'\1')
    elif mutation == 'allocation': model.allocation = tuple(value + 4 for value in model.allocation)
    elif mutation == 'ring': machine.write(ring + 2, b'\1\0')
    elif mutation == 'source': machine.write(model.SOURCE, b'\xff')
    elif mutation == 'offset': machine.write(0x0307EBB2, b'\1\0')
    elif mutation == 'inflight': model.inflight = model.CONTROL
    elif mutation == 'pending': model.reply_pending = True
    elif mutation == 'stop': model.stops = 1
    with pytest.raises(Trap, match='START-before-CONTROL configuration|superseded native1918 generation|last native row packing'):
        model.update_generation()
    assert model.started_update is None


@pytest.mark.parametrize('damage', ['token', 'request', 'generation', 'replay'])
def test_started_parameter_completion_requires_its_one_use_live_token(guarded, damage):
    machine, guard = guarded
    model = started_refresh(machine, guard)
    token = model.update_generation()
    if damage == 'token': token = ('started_configuration', 2, 2)
    elif damage == 'request': model.request_id = 3
    elif damage == 'generation': model.starts = 2
    else: model.update_completed(token)
    with pytest.raises(Trap, match='retained started configuration token'):
        model.update_completed(token)
    assert model.superseded == model.cleanup.completions == 0


def test_pending_started_configuration_roundtrip_retains_exact_completion(guarded, tmp_path):
    machine, guard = guarded
    model = started_refresh(machine, guard)
    slot = original_refresh_queue(machine)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(1)
    path = tmp_path / 'started-configuration.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        before = stream_identity(restored)
        assert tuple(restored.started_update) == ('started_configuration', 1, 2)
        clone.dsp_mailbox.advance(1)
        assert stream_identity(restored) == before
        assert restored.started_update is None and restored.started_update_completions == 1
        assert clone.dsp_mailbox.reply is None
    finally:
        dispose(clone)
