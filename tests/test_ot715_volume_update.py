"""Native volume configuration keeps queue failure and key history separate."""
from types import SimpleNamespace

import pytest

from ot715.key_sound_cleanup import KeySoundCleanupGuard
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware  # noqa: F401
from test_ot715_sound_resources import native_volume_update, sound  # noqa: F401


@pytest.mark.parametrize('flag', [0, 0x8A])
@pytest.mark.parametrize('full', [False, True])
def test_native_volume_parameter_queue_result_never_retires_historical_key_tone(sound, flag, full):
    # The handset can retain old key-tone history while a separately owned
    # original190F property updates the file-stream mode. No lifecycle token
    # may be acquired or completed against that unrelated historical request.
    calls = []

    def forbidden_generation(*args):
        calls.append(args)
        raise AssertionError('Native190F borrowed unrelated key-tone generation')

    old_key = SimpleNamespace(machine=sound, starts=12, prestart_cancel=None, prestart_released=None,
                              inflight=None, update_generation=forbidden_generation,
                              update_failed=forbidden_generation,
                              update_completed=forbidden_generation)
    old_key.cleanup = KeySoundCleanupGuard(old_key)
    sound.dsp_mailbox = SimpleNamespace(guard=SimpleNamespace(key_sound_stream=old_key))
    native_volume_update(sound, flag=flag)
    guard = sound.factory_fallback.sound_resources
    assert guard.update_candidate['generation'] is None
    sound.memory.map(MemoryRegion(0x06002000, 0x1000, 'fixture IRQ gate', 'rw', 0))
    slot = 0x0307EC98
    sound.w32(0x0307EF98, slot)
    sound.w32(0x0307EF94, slot + (10 if full else 32))
    sound.w32(0x0307EF90, 0)

    def returned(uc, address, size, data):
        sound.pending = ('stop', 'native190F parameter queue result returned')
        uc.emu_stop()

    hook = sound._code_hook(returned, 0x03C04DF6)
    try:
        assert sound.run(1, quantum=2000) == 'native190F parameter queue result returned'
    finally:
        sound.uc.hook_del(hook)

    assert guard.update_reads == 2 and guard.updates == 1
    assert guard.update_candidate is guard.signed_candidate is None
    assert guard.signed_requests == 1
    assert guard.signed_enqueued == (0 if full else 1)
    assert guard.signed_queue == ([] if full else [slot + 6])
    if full:
        assert not guard.update_tokens and guard.update_completions == 0
        # A failed original copy authorizes no later delayed transport.
        guard.parameter_completed(slot + 6)
        assert not guard.update_tokens and guard.update_completions == 0
    else:
        assert sound.read(slot + 6, 4) == bytes.fromhex('430200e1')
        assert guard.update_tokens[slot + 6]['generation'] is None
        guard.parameter_completed(slot + 6)
        assert not guard.update_tokens and guard.update_completions == 1
    assert old_key.starts == 12 and calls == []
