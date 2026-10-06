"""OT-local packed factory identity policy and original QUERY continuation."""
from hashlib import sha256

import pytest

from ot715 import state
from ot715.flash_identity import POLICY, QUERY_WORDS, VIRTUAL_IDENTITY
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.native_hooks import NativeHooks
from phoneemu.savestates import export_context, load_state, save_state
from test_ot715_factory_resources import firmware  # noqa: F401


BASE = 0x03A00000
COPY_OFFSET, COPY_SIZE = 0x507188, 0x60000
OUTPUT, STACK, RETURN = 0x03073E00, 0x03073F00, 0x03074000
CLOCKS = ((0x06002018, 0x108), (0x0600201C, 0x109))


@pytest.fixture(params=['python', 'native'])
def query_phone(request, firmware, tmp_path):
    if request.param == 'native' and not NativeHooks('auto').available:
        pytest.skip('optional native hook DLL has not been built on this host')
    phone = OT715Machine(firmware, native_hooks=request.param, output_dir=tmp_path,
                         profile=OT715Profile(auto_power_on=False),
                         audio_config={'playback': False})
    phone._remap_low_ram()
    phone.write(0, phone.firmware.data[COPY_OFFSET:COPY_OFFSET + COPY_SIZE])
    # Use existing RAM so the normal production loader reconstructs the exact
    # memory topology; this fixture adds no test-only mapped return page.
    for address, value in CLOCKS:
        phone.devices.write(address, 2, value)
    yield phone
    state.dispose(phone)


def start_original_query(phone):
    phone.write(OUTPUT, b'\xa5' * 32)
    phone.cpu.set_reg(0, OUTPUT)
    phone.cpu.set_reg(13, STACK)
    phone.cpu.set_reg(14, RETURN | 1)
    phone.cpu.branch(0x03CF3F21)


def run_to(phone, address, reason, predicate=lambda _: True):
    def reached(uc, pc, size, data):
        if predicate(phone):
            phone.pending = ('stop', reason)
            uc.emu_stop()

    hook = phone._code_hook(reached, address)
    try:
        assert phone.run(2, quantum=1000) == reason
    finally:
        phone.uc.hook_del(hook)
        phone.flash_bus.restore()


def guest_identity(phone):
    return (export_context(phone.cpu.save(), phone.cpu), phone.time,
            sha256(phone.read(0, COPY_SIZE)).hexdigest(),
            sha256(phone.read(0x03000000, 0x200000)).hexdigest(),
            sha256(phone.flash.data).hexdigest(), phone.irq.gate_depth,
            phone.flash.state, dict(phone.flash.query_words), dict(phone.flash_identity))


@pytest.mark.parametrize('phase', ['manufacturer', 'otp-first', 'otp-partial'])
def test_original_inflight_query_restores_mask_mode_words_and_native_result(
        query_phone, tmp_path, phase):
    phone = query_phone
    start_original_query(phone)
    if phase == 'manufacturer':
        # Original 8036 selected QUERY; the original first LDRH is still pending.
        run_to(phone, 0x803C, 'original manufacturer query paused')
    else:
        consumed = 0 if phase == 'otp-first' else 3
        # Original 812C selected QUERY. Pause before an original loop iteration,
        # including after three actual halfword reads have reached guest stack.
        run_to(phone, 0x817E, 'original packed OTP query paused',
               lambda active: active.cpu.reg(0) == consumed)
        assert phone.cpu.reg(1) == BASE + 0x10A
        if consumed:
            expected = b''.join(QUERY_WORDS[0x10A + index * 2].to_bytes(2, 'little')
                                for index in range(consumed))
            assert phone.read(phone.cpu.reg(13) + 4, len(expected)) == expected
    assert phone.flash.state == 'QUERY'
    assert phone.flash.pending is None
    assert phone.irq.gate_depth == 1
    assert phone.read(OUTPUT, 32) == b'\xa5' * 32
    before = guest_identity(phone)
    path = tmp_path / (phase + '-packed-query.ppst')
    save_state(phone, path)
    clone = load_state(phone, path)
    try:
        assert guest_identity(clone) == before
        assert clone.flash.query_words is not phone.flash.query_words
        assert clone.flash_identity is not phone.flash_identity
        assert clone.flash_identity['policy'] == POLICY
        run_to(phone, RETURN, 'original identity returned')
        run_to(clone, RETURN, 'original identity returned')
        expected = b'\x08' + VIRTUAL_IDENTITY[:8] + b'\xa5' * 23
        assert phone.read(OUTPUT, 32) == clone.read(OUTPUT, 32) == expected
        assert guest_identity(clone) == guest_identity(phone)
        for active in (phone, clone):
            assert active.cpu.reg(0) == 1
            assert active.cpu.reg(13) == STACK
            assert active.flash.state == 'ARRAY' and active.flash.pending is None
            assert active.irq.gate_depth == 0
            assert active.flash.completed == active.flash.failed == 0
            assert bytes(active.flash.data) == active.firmware.data
            for address, value in CLOCKS:
                assert active.devices.read(address, 2) == value
    finally:
        state.dispose(clone)


def test_previous_ascii_cache_archive_rejects_before_construction_or_guest_mutation(
        query_phone, tmp_path, monkeypatch):
    phone = query_phone
    current = state.configuration
    previous_words = {0: 0x20, 2: 0xA0, **{
        0x10A + offset: int.from_bytes(b'OT715EMU00000001'[offset:offset + 2], 'big')
        for offset in range(0, 16, 2)}}
    phone.flash.query_words = previous_words
    phone.flash_identity = {'enabled': True, 'identity': 'OT715EMU00000001'}
    # Symbolic old native cache: prefix8, eight preceding query bytes, and
    # C8C3AA's original mask clearing the last high nibble. No RAM capture.
    phone.write(0x030B2F38, b'\x08OT715EM\x05')

    def previous(active):
        value = current(active)
        value.pop('virtual_flash_identity')
        return value

    path = tmp_path / 'previous-ascii-factory-cache.ppst'
    with monkeypatch.context() as old:
        old.setattr(state, 'configuration', previous)
        save_state(phone, path)
    before = guest_identity(phone)

    def forbidden(_):
        pytest.fail('an obsolete identity/cache archive must reject before construction')

    monkeypatch.setattr(state, 'construct', forbidden)
    with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
        load_state(phone, path)
    assert guest_identity(phone) == before
    assert state.VERSION == 3
    from phoneemu import savestates
    from w5200 import state as lg_state
    assert savestates.VERSION == 1
    assert lg_state.VERSION == 1


@pytest.mark.parametrize('damage', ['words', 'metadata'])
def test_current_manifest_cannot_authorize_old_query_graph_data(query_phone, tmp_path, damage):
    phone = query_phone
    if damage == 'words':
        phone.flash.query_words[0x10A] = 0x4F54
    else:
        phone.flash_identity['identity'] = b'OT715EMU00000001'.hex()
    before = guest_identity(phone)
    path = tmp_path / ('inconsistent-' + damage + '-packed-factory.ppst')
    save_state(phone, path)
    with pytest.raises(ValueError, match='virtual factory identity differs'):
        load_state(phone, path)
    assert guest_identity(phone) == before
