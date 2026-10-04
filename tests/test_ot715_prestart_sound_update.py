"""Original1918 configuration after pre-START cancellation is not supersession."""
import struct
import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot715.state import dispose
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import publish, start_request
from test_ot715_key_sound_update import stopped_request, release
from test_ot715_sound_cleanup import prepare_cleanup, SLOT
from test_ot715_key_sound_cleanup import native_enqueue
from test_ot715_key_sound_prestart import cancel_before_start, original_release
from test_ot715_sound_resources import native_update_parameters


def pending_refresh(machine, guard, *, request=6, release_first=False):
    """Execute the prior tone transport/cleanup, then original state1 cancel.

    Fixture setup isolates callers and queue storage; native1918 packing/copy
    and both mailbox completions below still execute their ordinary paths.
    """
    model = stopped_request(machine, guard, (request - 1) & 255)
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    prepare_cleanup(machine, guard)
    native_enqueue(machine, model.request_id)
    machine.write(0x0307EBF8, bytes.fromhex('00830000'))
    publish(machine, guard, model.CLEANUP, tuple(SLOT + 2 * i for i in range(5)))
    machine.dsp_mailbox.advance(2)
    release(machine, guard, model)
    assert model.phase == 'idle' and model._terminal_count() == model.starts == 1
    cancel_before_start(machine, guard, request_id=request)
    original_release(machine, guard)
    publish(machine, guard, model.RELEASE, model.RELEASE_SOURCES)
    machine.write(0x0307EBA7, bytes(((request + 1) & 255,)))
    # Native state8 frees its allocation after successful RELEASE reservation.
    # Retaining that immutable witness must not reread the freed control/ring.
    machine.write(model.prestart_cancel['allocation'][0], bytes(16))
    machine.write(0x03098714, bytes(2))
    if release_first:
        machine.dsp_mailbox.advance(2)
        assert model.prestart_cancel is model.prestart_setup is None
        assert model.prestart_released['request'] == request
    return model


def native_refresh_parameters(machine):
    # Isolate an already opened native handle. Its open/getter ABI is tested
    # independently; the original getter, signed loads and1918 caller execute.
    record = next(row for row in machine.factory_fallback.records if row['tag'] == 0x17)
    machine.write(0x0308431C, b'\1')
    machine.write(0x0308432C, struct.pack('<HHII4B', 0x17, 0, record['node'] + 4,
                                        record['index_table'], 1, 0, 0, 0))
    machine.write(0x03084656, bytes(2))

    def mutex(uc, address, size, data):
        machine.cpu.return_call(0)

    hooks = [machine._code_hook(mutex, pc) for pc in (0x03C41620, 0x03C41630)]
    try:
        native_update_parameters(machine, map_low=False)
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)


def original_refresh_queue(machine, *, full=False):
    native_refresh_parameters(machine)
    slot = 0x0307EC98
    machine.w32(0x0307EF98, slot)
    machine.w32(0x0307EF94, slot + (10 if full else 32))
    machine.w32(0x0307EF90, 0)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original prestart parameter return')
        uc.emu_stop()

    hook = machine._code_hook(returned, 0x03C045C6)
    try:
        assert machine.run(1, quantum=2000) == 'original prestart parameter return'
    finally:
        machine.uc.hook_del(hook)
    return slot + 6


@pytest.mark.parametrize('request_id', [6, 255])
@pytest.mark.parametrize('release_first', [False, True])
def test_original_configuration_copy_return_and_delayed_completion_do_not_retire_old_start(
        guarded, request_id, release_first):
    machine, guard = guarded
    model = pending_refresh(machine, guard, request=request_id, release_first=release_first)
    before = (model.starts, model.stops, model.releases, model.replies,
              model.acknowledgements, model.cleanup.completions, model.superseded)
    slot = original_refresh_queue(machine)
    sound = machine.factory_fallback.sound_resources
    assert slot in sound.update_tokens, (sound.snapshot(), sound.update_tokens,
                                        machine.read(slot - 6, 32).hex())
    assert sound.update_tokens[slot]['returned'] and not sound.update_tokens[slot]['completed']
    assert model.prestart_update is not None
    assert machine.read(slot, 4) == bytes.fromhex('430200e1')
    machine.dsp_mailbox.advance(2)
    publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    machine.dsp_mailbox.advance(1)
    assert model.prestart_update_completions == 0
    machine.dsp_mailbox.advance(1)
    assert model.prestart_update is model.prestart_released is None
    assert model.prestart_update_completions == 1
    assert before == (model.starts, model.stops, model.releases, model.replies,
                      model.acknowledgements, model.cleanup.completions, model.superseded)
    assert model.row_generation + 1 == machine.factory_fallback.key_sound_resources.packed
    assert model.prestart_cancellations == model.prestart_releases == 1
    assert sound.update_completions == 1 and not sound.update_tokens
    with pytest.raises(Trap, match='completed prestart release token'):
        model.update_completed(('prestart_configuration', model.row_generation, request_id))
    # The already packed replacement remains fresh for its genuine START.
    replacement = start_request(machine, guard, (request_id + 1) & 255)
    machine.factory_fallback.key_sound_resources.packed -= 1
    publish(machine, guard, replacement, model.START_SOURCES)
    machine.dsp_mailbox.advance(2)
    assert model.starts == 2 and model.phase == 'started'
    assert model.prestart_update_completions == 1 and model.superseded == 0


@pytest.mark.parametrize('mutation', ['missing', 'unarmed', 'unreturned', 'unreserved', 'released',
    'setup', 'generation', 'replacement', 'request', 'terminal', 'inflight', 'replay'])
def test_configuration_refresh_requires_exact_cancelled_setup_and_reserved_release(guarded, mutation):
    machine, guard = guarded
    model = pending_refresh(machine, guard)
    candidate = model.prestart_cancel
    if mutation == 'missing': model.prestart_cancel = None
    elif mutation == 'unarmed': candidate['armed'] = False
    elif mutation == 'unreturned': candidate['returned'] = False
    elif mutation == 'unreserved': candidate['reserved'] = False
    elif mutation == 'released': candidate['released'] = True
    elif mutation == 'setup': model.prestart_setup = None
    elif mutation == 'generation': model.row_generation += 1
    elif mutation == 'replacement': machine.factory_fallback.key_sound_resources.packed += 1
    elif mutation == 'request': machine.write(0x0307EBA7, b'\x08')
    elif mutation == 'terminal': model.cleanup.completions = 0
    elif mutation == 'inflight': model.inflight = None
    else: model.update_generation()
    with pytest.raises(Trap, match='sound update|native1918 generation'):
        native_refresh_parameters(machine)
    assert model.prestart_update_completions == model.superseded == 0
    assert machine.factory_fallback.sound_resources.update_candidate is None


def test_full_native_parameter_queue_grants_no_prestart_configuration_completion(guarded):
    machine, guard = guarded
    model = pending_refresh(machine, guard)
    slot = original_refresh_queue(machine, full=True)
    sound = machine.factory_fallback.sound_resources
    assert model.prestart_update is None and model.prestart_update_completions == 0
    assert not sound.update_tokens and not sound.signed_queue
    machine.dsp_mailbox.advance(2)
    with pytest.raises(Trap):
        publish(machine, guard, guard.SOUND_PARAMETER, (slot, slot + 2))
    assert model.superseded == 0


@pytest.mark.parametrize('release_first', [False, True])
def test_configuration_and_cancelled_release_survive_complete_state(guarded, tmp_path, release_first):
    machine, guard = guarded
    model = pending_refresh(machine, guard, release_first=release_first)
    slot = original_refresh_queue(machine)
    path = tmp_path / 'prestart-configuration.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.dsp_mailbox.guard.key_sound_stream
        assert restored.prestart_update == model.prestart_update
        assert restored.prestart_released == model.prestart_released
        clone.dsp_mailbox.advance(2)
        publish(clone, clone.dsp_mailbox.guard, guard.SOUND_PARAMETER, (slot, slot + 2))
        clone.dsp_mailbox.advance(2)
        assert restored.prestart_update_completions == 1
        assert restored.superseded == 0 and restored.cleanup.completions == 1
        assert restored.starts == restored.stops == restored.releases == 1
    finally:
        dispose(clone)


@pytest.mark.parametrize('mutation', ['missing', 'return', 'reservation', 'completion',
    'release_count', 'starts', 'generation', 'replacement', 'request', 'inflight'])
def test_post_release_refresh_requires_its_exact_retained_cancellation(guarded, mutation):
    machine, guard = guarded
    model = pending_refresh(machine, guard, release_first=True)
    released = model.prestart_released
    if mutation == 'missing': model.prestart_released = None
    elif mutation == 'return': released['returned'] = False
    elif mutation == 'reservation': released['reserved'] = False
    elif mutation == 'completion': released['released'] = False
    elif mutation == 'release_count': released['release_count'] -= 1
    elif mutation == 'starts': released['starts'] += 1
    elif mutation == 'generation': released['generation'] += 1
    elif mutation == 'replacement': machine.factory_fallback.key_sound_resources.packed += 1
    elif mutation == 'request': machine.write(0x0307EBA7, b'\x08')
    else: model.inflight = model.RELEASE
    with pytest.raises(Trap, match='sound update|native1918 generation'):
        native_refresh_parameters(machine)
    assert model.prestart_update is None and model.prestart_update_completions == 0
    assert model.superseded == 0


def test_a_genuine_later_start_withdraws_unused_release_configuration_ownership(guarded):
    machine, guard = guarded
    model = pending_refresh(machine, guard, release_first=True)
    replacement = start_request(machine, guard, 7)
    machine.factory_fallback.key_sound_resources.packed -= 1
    publish(machine, guard, replacement, model.START_SOURCES)
    assert model.prestart_released is None
    assert model.prestart_update_completions == model.superseded == 0
