"""Original1918 can configure its reserved START before delayed reception."""
import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot715.state import dispose
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import start_request, publish
from test_ot715_key_sound_update import stopped_request, release
from test_ot715_sound_cleanup import prepare_cleanup, SLOT
from test_ot715_key_sound_cleanup import native_enqueue
from test_ot715_prestart_sound_update import original_refresh_queue
from test_ot715_started_sound_update import stream_identity


def pending_start_refresh(machine, guard, request=13, *, first=False):
    # Complete the previous original transport, acknowledgement, STOP,
    # successful copied cleanup and RELEASE before reserving its successor.
    model = guard.key_sound_stream
    if not first:
        model = stopped_request(machine, guard, (request - 1) & 255)
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    if not first:
        prepare_cleanup(machine, guard)
        native_enqueue(machine, model.request_id)
        machine.write(0x0307EBF8, bytes.fromhex('00830000'))
        publish(machine, guard, model.CLEANUP, tuple(SLOT + 2 * i for i in range(5)))
        machine.dsp_mailbox.advance(2)
        release(machine, guard, model)
    assert model.phase == 'idle' and model._terminal_count() == model.starts == int(not first)
    packet = start_request(machine, guard, request)
    publish(machine, guard, packet, model.START_SOURCES)
    machine.dsp_mailbox.advance(1)
    assert model.phase == 'idle' and model.inflight == packet and not model.delivered
    machine.factory_fallback.key_sound_resources.packed += 1
    machine.write(0x0307EBA7, bytes(((request + 1) & 255,)))
    machine.write(0x03098738, b'\0')
    machine.dsp_mailbox.audio_setup = (0x8300, 0)
    return model, packet


@pytest.mark.parametrize('request_id', [0, 13, 255])
@pytest.mark.parametrize('first', [False, True])
def test_original1918_copy_does_not_complete_its_pending_start_or_retire_previous_tone(
        guarded, request_id, first):
    machine, guard = guarded
    model, packet = pending_start_refresh(machine, guard, request_id, first=first)
    before = stream_identity(model)
    generation = model.starts + 1
    slot = original_refresh_queue(machine)
    token = ('started_configuration', generation, request_id)
    sound = machine.factory_fallback.sound_resources
    assert model.started_update == sound.update_tokens[slot]['generation'] == token
    assert sound.update_tokens[slot]['returned']
    assert stream_identity(model) == before and model.inflight == packet
    assert machine.dsp_mailbox.reply is None
    machine.dsp_mailbox.advance(1)
    assert model.starts == generation and model.phase == 'started' and model.inflight is None
    after_start = stream_identity(model)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(1)
    assert model.started_update_completions == 0
    machine.dsp_mailbox.advance(1)
    assert model.started_update_completions == 1 and model.started_update is None
    assert model.started_configured == token
    assert stream_identity(model) == after_start and machine.dsp_mailbox.reply is None


@pytest.mark.parametrize('first', [False, True])
def test_full_native_queue_withdraws_pending_configuration_without_finishing_start(guarded, first):
    machine, guard = guarded
    model, packet = pending_start_refresh(machine, guard, first=first)
    before = stream_identity(model)
    generation = model.starts + 1
    original_refresh_queue(machine, full=True)
    assert model.started_update is None and model.started_update_completions == 0
    assert stream_identity(model) == before and model.inflight == packet and not model.delivered
    assert not machine.factory_fallback.sound_resources.update_tokens
    machine.dsp_mailbox.advance(1)
    assert model.phase == 'started' and model.starts == generation


@pytest.mark.parametrize('mutation', ['delivered', 'active', 'packet', 'request', 'due',
    'reply', 'sound_reply', 'row', 'counter', 'native_state', 'allocation', 'source',
    'controls', 'terminal', 'pending', 'generation'])
def test_pending_configuration_retains_exact_transport_native_source_and_lifecycle_bounds(
        guarded, mutation):
    machine, guard = guarded
    model, packet = pending_start_refresh(machine, guard)
    mailbox = machine.dsp_mailbox
    if mutation == 'delivered': model.delivered = True
    elif mutation == 'active': mailbox.active = model.CONTROL
    elif mutation == 'packet': mailbox.packet = packet
    elif mutation == 'request': model.request_id = 14
    elif mutation == 'due': mailbox.due = mailbox.ticks
    elif mutation == 'reply': mailbox.reply = (0x02B7, 12)
    elif mutation == 'sound_reply': mailbox.sound_reply = (0x02B7, 0)
    elif mutation == 'row': machine.factory_fallback.key_sound_resources.packed += 1
    elif mutation == 'counter': machine.write(0x0307EBA7, b'\x0f')
    elif mutation == 'native_state': machine.write(0x03098715, b'\3')
    elif mutation == 'allocation': model.allocation = tuple(value + 4 for value in model.allocation)
    elif mutation == 'source': machine.write(model.SOURCE, b'\xff')
    elif mutation == 'controls': model.controls += 1
    elif mutation == 'terminal': model.cleanup.completions = 0
    elif mutation == 'pending': model.reply_pending = True
    else: model.starts = 0
    with pytest.raises(Trap, match='START-before-CONTROL configuration|last native row packing'):
        model.update_generation()
    assert model.started_update is None and model.started_update_completions == 0


def test_copied_parameter_cannot_manufacture_pending_start_completion(guarded):
    machine, guard = guarded
    model, packet = pending_start_refresh(machine, guard)
    token = model.update_generation()
    before = stream_identity(model)
    with pytest.raises(Trap, match='retained started configuration token'):
        model.update_completed(token)
    assert stream_identity(model) == before and model.inflight == packet
    assert model.started_update == token


@pytest.mark.parametrize('first', [False, True])
def test_pending_start_and_original_copied_configuration_restore_independent_deadlines(
        guarded, tmp_path, first):
    machine, guard = guarded
    model, packet = pending_start_refresh(machine, guard, first=first)
    generation = model.starts + 1
    slot = original_refresh_queue(machine)
    path = tmp_path / 'pending-start-configuration.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        assert restored.inflight == packet and not restored.delivered
        assert restored.started_update == ('started_configuration', generation, 13)
        assert clone.dsp_mailbox.due - clone.dsp_mailbox.ticks == 1
        clone.dsp_mailbox.advance(1)
        assert restored.phase == 'started' and restored.starts == generation
        before = stream_identity(restored)
        publish(clone, clone.dsp_mailbox.guard, clone.dsp_mailbox.guard.SOUND_PARAMETER,
                (slot, slot + 2))
        clone.dsp_mailbox.advance(2)
        assert restored.started_update_completions == 1
        assert stream_identity(restored) == before and clone.dsp_mailbox.reply is None
    finally:
        dispose(clone)
