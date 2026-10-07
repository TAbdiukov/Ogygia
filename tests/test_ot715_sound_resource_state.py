"""Restored native sound authorization must be safe before mixer installation."""
import pytest

from ot715.machine import OT715Machine
from ot715.state import dispose
from phoneemu.savestates import load_state, save_state
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import firmware  # noqa: F401


STACK, EVENT_PACKET, PARAMETER_SLOT = 0x03090000, 0x03001000, 0x0307EC9E


@pytest.fixture
def sound_state(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path/'current', fresh_nvram=True,
                          audio_config={'enabled': True, 'playback': False})
    try:
        yield machine, machine.factory_fallback.sound_resources
    finally:
        dispose(machine)


def candidate(*, volume=False, reads=(), signed=False, token=None, second=10):
    value = dict(stack=STACK, packet=EVENT_PACKET, reads=list(reads), signed=signed,
                 generation=None, token=token)
    if volume:
        value.update(kind='volume', index=7, second=second)
    return value


@pytest.mark.parametrize('volume,reads,second', [
    (False, (), 10), (False, (0,), 10), (False, (0, 10), 10),
    (True, (), 10), (True, (7,), 10), (True, (7, 10), 10),
    (True, (7, 8), 8),
])
def test_suspended_native_update_prefixes_accept_legacy_and_preview_layouts(
        sound_state, volume, reads, second):
    _, guard = sound_state
    guard.update_candidate = candidate(volume=volume, reads=reads, second=second)
    guard.update_reads = len(reads)
    guard.validate_state()


@pytest.mark.parametrize('generation', [None, (1, 255),
    ('started_configuration', 1, 255), ('prestart_configuration', 1, 255)])
def test_signed_native_parameter_state_retains_halfword_slots_and_known_generations(
        sound_state, generation):
    _, guard = sound_state
    guard.signed_queue = [PARAMETER_SLOT]
    guard.signed_requests = guard.signed_enqueued = 1
    guard.updates = 1
    guard.update_reads = 2
    guard.update_tokens = {PARAMETER_SLOT: dict(generation=generation,
                                               returned=True, completed=False)}
    guard.validate_state()


def test_signed_preview_candidate_can_be_suspended_beside_an_independent_producer(sound_state):
    _, guard = sound_state
    guard.update_candidate = candidate(volume=True, reads=(7, 10), signed=True,
                                       token=PARAMETER_SLOT)
    guard.update_reads = 2
    guard.signed_requests = 2
    guard.signed_enqueued = 1
    guard.signed_queue = [PARAMETER_SLOT]
    guard.update_tokens = {PARAMETER_SLOT: dict(generation=None, returned=False,
                                               completed=False)}
    # A different original task may be suspended inside the same enqueue API.
    # It does not own or consume this preview's copied parameter token.
    guard.signed_candidate = (STACK + 0x100, False)
    guard.validate_state()


@pytest.mark.parametrize('field,value', [
    ('active', {1}), ('active', [0]), ('loads', -1), ('mask_loads', True),
    ('row_loads', -1), ('signed_requests', True), ('signed_enqueued', -1),
    ('update_reads', -1), ('updates', True), ('update_completions', -1),
    ('signed_candidate', (STACK + 1, False)),
    ('signed_candidate', (STACK, 1)), ('signed_candidate', (0, False)),
    ('signed_candidate', (0x03000010, False)),
    ('signed_candidate', (STACK, False, 0)),
    ('signed_queue', (PARAMETER_SLOT,)), ('signed_queue', [PARAMETER_SLOT + 1]),
    ('signed_queue', [PARAMETER_SLOT, PARAMETER_SLOT]),
    ('signed_queue', [0x03C00000]),
    ('update_tokens', []),
    ('update_tokens', {PARAMETER_SLOT + 1: dict(generation=None, returned=False, completed=False)}),
    ('update_tokens', {PARAMETER_SLOT: dict(generation=None, returned=1, completed=False)}),
    ('update_tokens', {PARAMETER_SLOT: dict(generation=None, returned=False, completed=0)}),
    ('update_tokens', {PARAMETER_SLOT: dict(generation=None, returned=False)}),
    ('update_tokens', {PARAMETER_SLOT: dict(generation=None, returned=True, completed=True)}),
    ('update_tokens', {PARAMETER_SLOT: dict(generation=('unknown', 1, 0), returned=False, completed=False)}),
    ('update_tokens', {PARAMETER_SLOT: dict(generation=(1, 256), returned=False, completed=False)}),
])
def test_malformed_sound_authorization_data_is_rejected(sound_state, field, value):
    _, guard = sound_state
    setattr(guard, field, value)
    with pytest.raises(ValueError):
        guard.validate_state()


@pytest.mark.parametrize('mutation', [
    'shape', 'stack', 'packet', 'reads-container', 'read-order', 'signed-type',
    'signed-without-reads', 'token-without-signed', 'missing-token',
    'unknown-kind', 'column', 'second-column', 'volume-generation', 'generation-mismatch',
    'returned-token',
])
def test_malformed_preview_update_candidate_cannot_grant_factory_or_dsp_ownership(
        sound_state, mutation):
    _, guard = sound_state
    value = candidate(volume=True)
    guard.update_candidate = value
    if mutation == 'shape':
        value['extra'] = 0
    elif mutation == 'stack':
        value['stack'] = STACK + 2
    elif mutation == 'packet':
        value['packet'] = 0x03C00000
    elif mutation == 'reads-container':
        value['reads'] = (7,)
    elif mutation == 'read-order':
        value['reads'] = [10, 7]
    elif mutation == 'signed-type':
        value['signed'] = 1
    elif mutation == 'signed-without-reads':
        value['signed'] = True
    elif mutation == 'token-without-signed':
        value['token'] = PARAMETER_SLOT
    elif mutation == 'missing-token':
        value.update(reads=[7, 10], signed=True, token=PARAMETER_SLOT)
    elif mutation == 'unknown-kind':
        value['kind'] = 'stream'
    elif mutation == 'column':
        value['index'] = 6
    elif mutation == 'second-column':
        value['second'] = 9
    elif mutation == 'volume-generation':
        value['generation'] = (1, 0)
    else:
        value.update(reads=[7, 10], signed=True, token=PARAMETER_SLOT)
        guard.update_tokens[PARAMETER_SLOT] = dict(
            generation=(1, 0) if mutation == 'generation-mismatch' else None,
            returned=mutation == 'returned-token', completed=False)
    with pytest.raises(ValueError):
        guard.validate_state()


@pytest.mark.parametrize('damage', ['candidate', 'queue', 'token'])
def test_failed_sound_archive_keeps_current_phone_cpu_audio_and_protected_image(
        sound_state, tmp_path, damage):
    machine, guard = sound_state
    if damage == 'candidate':
        guard.update_candidate = candidate(volume=True, reads=(10, 7))
    elif damage == 'queue':
        guard.signed_queue = [PARAMETER_SLOT + 1]
    else:
        guard.update_tokens = {PARAMETER_SLOT: dict(generation=None, returned=1,
                                                   completed=False)}
    path = tmp_path/'malformed-sound.ppst'
    before, output = machine.cpu.snapshot(), machine.host_audio
    protected = machine.read(0x03A00000, len(machine.firmware.data))
    save_state(machine, path)
    with pytest.raises(ValueError, match='sound'):
        load_state(machine, path)
    assert machine.cpu.snapshot() == before
    assert machine.host_audio is output and not output.closed
    assert machine.read(0x03A00000, len(machine.firmware.data)) == protected


@pytest.mark.parametrize('volume,second', [(False, 10), (True, 10), (True, 8)])
def test_suspended_update_roundtrip_retains_exact_native_read_plan(sound_state, tmp_path,
                                                               volume, second):
    machine, guard = sound_state
    index = 7 if volume else 0
    guard.update_candidate = candidate(volume=volume, reads=(index,), second=second)
    guard.update_reads = 1
    path = tmp_path/'suspended-sound.ppst'
    save_state(machine, path)
    replacement = load_state(machine, path)
    try:
        saved = replacement.factory_fallback.sound_resources
        saved.validate_state()
        assert saved.update_candidate == guard.update_candidate
        assert saved.update_reads == 1 and saved.signed_queue == []
        assert saved.update_tokens == {} and saved.signed_candidate is None
        assert_virtual_nor_views(replacement)
    finally:
        dispose(replacement)
