"""Synthetic transport fixtures using the verified external native code image.

These unit fixtures do not execute a guest callback or claim native plug-in/UI
completion. The sole produced input is the selected virtual pending EINT bit.
"""
from copy import deepcopy
import os
from types import SimpleNamespace

import pytest

from ot208.variant import load_unlocked
from ot208.virtual_headset import VirtualHeadset, STATUS, ACK, MASK_CLEAR, MASK_SET, CONFIG, CALLBACK, CALLBACK_TABLE, AUX_STATE, MAP_ROM, MAP_RAM, SW_POINTER, SW_RECORD, UNMASK_PC, DEFERRED_ACTIVE
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('verified external unlocked image required')
    return load_unlocked(path)[0].data


@pytest.fixture
def f(image):
    f = SimpleNamespace(image=image, ram=bytearray(0x100000), tick=100, irq=[], registered=True)
    table = image[MAP_ROM - 0x08000000:MAP_ROM - 0x08000000 + 32]
    inverse = bytearray(32)
    for hardware, logical in enumerate(table):
        inverse[logical] = hardware
    f.ram[MAP_RAM:MAP_RAM + 32] = inverse
    f.ram[CALLBACK_TABLE:CALLBACK_TABLE + 4] = CALLBACK.to_bytes(4, 'little')
    f.ram[SW_POINTER:SW_POINTER + 4] = (0x4B24).to_bytes(4, 'little')
    f.ram[0x4B24] = 50
    f.ram[SW_RECORD:SW_RECORD + 3] = b'\x82\0\0'
    f.eint = dict(levels=0x80, mask=0x7E, mask_known_mask=0xFF, config={CONFIG: 0x87FF})
    def read(address, size):
        if 0 <= address < address + size <= len(f.ram):
            return bytes(f.ram[address:address + size])
        if 0x08000000 <= address < address + size <= 0x08400000:
            return image[address - 0x08000000:address - 0x08000000 + size]
        pytest.fail('headset attempted a nonordinary source read')
    f.read = read
    f.kwargs = dict(memory_read=read, eint_snapshot=lambda: deepcopy(f.eint),
                    native_irq_line=lambda logical: inverse[logical] if f.registered else None,
                    set_irq_level=lambda line, asserted: f.irq.append((line, asserted)), device_clock=lambda: f.tick)
    f.owner = VirtualHeadset(image, **f.kwargs, enabled=True)
    return f


def complete_callback(f, connected):
    # Explicit synthetic native-output metadata for transport unit tests only.
    f.ram[AUX_STATE] = int(connected)
    f.eint['config'][CONFIG] = 0x8864 if connected else 0x8064
    f.ram[0x4B24] = 100 if connected else 50


def ack(f, value=1):
    f.tick += 1
    if value & 1:
        if f.ram[SW_RECORD + 1] == 1:
            f.ram[DEFERRED_ACTIVE] = 1  # Native allowed LISR queues EINT_HISR.
        f.eint['mask'] |= 1
        f.owner.observe_eint_write(MASK_SET, 4, 1, pc=0x080DD120)
        f.ram[SW_RECORD + 1] = 0
        f.tick += 1
    return f.owner.observe_eint_write(ACK, 4, value, pc=0x080DD150)


def qualify(f):
    # Synthetic output of the original timer, never a host-side IRQ shortcut.
    f.tick += 1
    f.ram[SW_RECORD + 1] = 1
    f.eint['mask'] &= ~1
    return f.owner.observe_eint_write(MASK_CLEAR, 4, 1, pc=UNMASK_PC)


def finish_plugin(f):
    ack(f)
    qualify(f)
    ack(f)
    complete_callback(f, True)
    ack(f)
    f.ram[DEFERRED_ACTIVE] = 0  # Original EINT_HISR clears it after callback return.
    f.owner.service()


def test_disabled_capability_and_pristine_enabled_owner_have_no_bus_or_irq_effect(f):
    strict = VirtualHeadset(f.image, **f.kwargs)
    with pytest.raises(ValueError, match='disabled'):
        strict.set_connected(True)
    for owner in (strict, f.owner):
        assert owner.read_override(STATUS, 4) is None
        assert owner.service() is False
        assert owner.snapshot()['active'] is False
        owner.validate_state()
    assert not f.irq


def test_first_false_selects_virtual_absent_without_irq_and_preserves_other_status(f):
    f.owner.set_connected(False)
    assert f.owner.service()
    assert f.owner.read_override(STATUS, 4) == 0x80 and not f.irq
    assert f.owner.snapshot()['host_actions'][0]['event_ordinal'] is None
    assert f.owner.snapshot()['native_absent_baseline']['aux_state'] == 0
    f.owner.validate_state()


def test_plugin_latches_one_bit_without_writing_guest_state(f):
    before = bytes(f.ram), deepcopy(f.eint)
    f.owner.set_connected(True)
    assert f.owner.service() and f.irq == [(10, True)]
    assert f.owner.read_override(STATUS, 4) == 0x81
    assert (bytes(f.ram), f.eint) == before
    state = f.owner.snapshot()
    assert state['pending_event_ordinal'] == 1 and state['events'][0]['acknowledgement'] is None
    f.owner.service()
    assert f.irq == [(10, True)]
    f.owner.validate_state()


def test_masked_edge_is_retained_and_publishes_only_after_native_unmask(f):
    f.eint['mask'] |= 1
    f.owner.set_connected(True)
    f.owner.service()
    assert f.owner.read_override(STATUS, 4) == 0x81 and not f.irq
    f.eint['mask'] &= ~1
    f.owner.observe_eint_write(MASK_CLEAR, 4, 1, pc=0x080DD2B2)
    assert f.irq == [(10, True)]
    f.eint['mask'] |= 1
    f.owner.observe_eint_write(MASK_SET, 4, 1, pc=0x080DD120)
    assert f.irq == [(10, True), (10, False)]
    assert f.owner.read_override(STATUS, 4) == 0x81
    f.owner.validate_state()


def test_ack_other_line_does_not_consume_the_headset_event(f):
    f.owner.set_connected(True)
    f.owner.service()
    ack(f, 0x80)
    assert f.owner.read_override(STATUS, 4) == 0x81 and len(f.owner.snapshot()['events']) == 1
    assert f.irq == [(10, True)]
    f.owner.validate_state()


def test_repeated_values_add_no_edges_and_opposite_waits_ack_aux_and_polarity(f):
    for connected in (True, True, False):
        f.owner.set_connected(connected)
    f.owner.service()
    assert len(f.owner.snapshot()['events']) == 1
    ack(f)  # Native callback is intentionally not complete yet.
    assert f.owner.read_override(STATUS, 4) == 0x80 and f.irq == [(10, True), (10, False)]
    f.owner.service()
    assert len(f.owner.snapshot()['events']) == 1
    qualify(f)
    assert f.owner.read_override(STATUS, 4) == 0x81
    ack(f)
    f.ram[AUX_STATE] = 1  # AUX state alone cannot invent the polarity write.
    f.owner.service()
    assert len(f.owner.snapshot()['events']) == 1
    complete_callback(f, True)
    ack(f)
    assert f.owner.read_override(STATUS, 4) == 0x80
    assert len(f.owner.snapshot()['events'][0]['acknowledgements']) == 3
    f.ram[DEFERRED_ACTIVE] = 0
    f.owner.service()
    assert f.owner.read_override(STATUS, 4) == 0x81
    assert [e['connected'] for e in f.owner.snapshot()['events']] == [True, False]
    assert len(f.owner.snapshot()['events'][0]['acknowledgements']) == 3
    assert len(f.owner.snapshot()['events'][0]['qualifications']) == 2
    assert f.owner.snapshot()['events'][0]['native_completion'] is not None
    # The queued unplug is retained while the native callback still masks0.
    assert f.irq == [(10, True), (10, False), (10, True), (10, False)]
    f.owner.validate_state()


def test_selected_cold_action_waits_for_actual_native_registration(f):
    f.registered = False
    f.owner.set_connected(True)
    assert f.owner.service() is False and not f.irq
    assert f.owner.snapshot()['native_absent_baseline'] is None
    f.owner.validate_state()
    f.registered = True
    f.ram[CALLBACK_TABLE:CALLBACK_TABLE + 4] = bytes(4)
    assert f.owner.service() is False
    f.ram[CALLBACK_TABLE:CALLBACK_TABLE + 4] = CALLBACK.to_bytes(4, 'little')
    assert f.owner.service() and f.irq == [(10, True)]


@pytest.mark.parametrize('bad', ['callback', 'map', 'code', 'aux', 'baseline-present', 'polarity', 'reserved', 'unknown-mask'])
def test_invalid_native_source_cannot_create_an_event_or_irq(f, bad):
    if bad == 'callback': f.ram[CALLBACK_TABLE] ^= 2
    elif bad == 'map': f.ram[MAP_RAM] ^= 1
    elif bad == 'code':
        original = f.owner._read
        f.owner._read = lambda a, n: bytes(n) if a == 0x080DD204 else original(a, n)
    elif bad == 'aux': f.ram[AUX_STATE] = 2
    elif bad == 'baseline-present': f.ram[AUX_STATE] = 1
    elif bad == 'polarity': f.eint['config'][CONFIG] |= 0x800
    elif bad == 'reserved': f.eint['config'][CONFIG] |= 0x1000
    else: f.eint['mask_known_mask'] = 0
    f.owner.set_connected(True)
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.service()
    assert f.owner.snapshot() == before and not f.irq


@pytest.mark.parametrize('value', [0, 1, None, 'connected', [], 1.0])
def test_host_selection_is_strict_boolean_and_atomic(f, value):
    before = f.owner.snapshot()
    with pytest.raises(ValueError): f.owner.set_connected(value)
    assert f.owner.snapshot() == before and not f.irq


@pytest.mark.parametrize('width', [1, 2, True, 8])
def test_selected_status_retains_original_word_width(f, width):
    f.owner.set_connected(False)
    with pytest.raises(Trap): f.owner.read_override(STATUS, width)
    assert f.owner.read_override(STATUS + 4, 4) is None


def test_snapshot_is_detached_and_ack_requires_native_metadata(f):
    f.owner.set_connected(True); f.owner.service()
    view = f.owner.snapshot(); view['events'][0]['source']['aux_state'] = 9
    assert f.owner.snapshot()['events'][0]['source']['aux_state'] == 0
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_eint_write(ACK, 2, 1, pc=0x080DD150)
    assert f.owner.snapshot() == before
    finish_plugin(f)
    f.owner.validate_state()


@pytest.mark.parametrize('bad', ['source-padding', 'baseline-code', 'event-action', 'ack', 'level', 'cursor', 'clock', 'lost-edge', 'pending-bool', 'published'])
def test_saved_history_corruption_is_rejected(f, bad):
    f.owner.set_connected(True); f.owner.service(); finish_plugin(f)
    if bad == 'source-padding': f.owner._events[0]['source']['extra'] = 1
    elif bad == 'baseline-code': f.owner._baseline['native_code_sha256'][0] = '0' * 64
    elif bad == 'event-action': f.owner._events[0]['action_ordinal'] = 0
    elif bad == 'ack': f.owner._events[0]['acknowledgement']['value'] = 0
    elif bad == 'level': f.owner._irq_asserted = True
    elif bad == 'cursor': f.owner._action_cursor = True
    elif bad == 'lost-edge': f.owner._actions[0]['event_ordinal'] = None
    elif bad == 'pending-bool': f.owner._pending_event = False
    elif bad == 'published': f.owner._published_line = None
    else: f.owner._last_device_tick = 0
    with pytest.raises((ValueError, Trap)): f.owner.validate_state()


def test_debounce_ack_clears_status_but_retains_the_same_stable_host_action(f):
    f.owner.set_connected(True); f.owner.service(); ack(f)
    state = f.owner.snapshot()
    assert state['pending_event_ordinal'] == 1 and state['events'][0]['pending_status'] is False
    assert state['events'][0]['native_completion'] is None
    assert f.owner.read_override(STATUS, 4) == 0x80
    before = deepcopy(state)
    f.tick += 1
    f.owner.service()
    assert f.owner.snapshot()['events'] == before['events']  # A poll creates no second status.
    qualify(f)
    state = f.owner.snapshot()
    assert len(state['host_actions']) == len(state['events']) == 1
    assert len(state['events'][0]['qualifications']) == 2
    assert state['events'][0]['acknowledgements'] == before['events'][0]['acknowledgements']
    assert f.owner.read_override(STATUS, 4) == 0x81
    f.owner.validate_state()


@pytest.mark.parametrize('bad', ['pc', 'allow', 'delay', 'handle', 'aux', 'polarity', 'deferred'])
def test_second_status_requires_the_actual_native_debounce_unmask_source(f, bad):
    f.owner.set_connected(True); f.owner.service(); ack(f)
    f.tick += 1; f.ram[SW_RECORD + 1] = 1; f.eint['mask'] &= ~1
    pc = UNMASK_PC
    if bad == 'pc': pc += 2
    elif bad == 'allow': f.ram[SW_RECORD + 1] = 0
    elif bad == 'delay': f.ram[0x4B24] = 49
    elif bad == 'handle': f.ram[SW_RECORD] ^= 1
    elif bad == 'aux': f.ram[AUX_STATE] = 1
    elif bad == 'polarity': f.eint['config'][CONFIG] |= 0x800
    else: f.ram[0x1013C] = 1
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.observe_eint_write(MASK_CLEAR, 4, 1, pc=pc)
    assert f.owner.snapshot() == before and f.owner.read_override(STATUS, 4) == 0x80


def test_final_hisr_unmask_observes_native_completion_before_qualification(f):
    f.owner.set_connected(True); f.owner.service(); ack(f); qualify(f); ack(f)
    complete_callback(f, True); ack(f)
    assert f.owner.snapshot()['events'][0]['native_completion'] is None
    f.ram[DEFERRED_ACTIVE] = 0
    f.eint['mask'] &= ~1
    f.tick += 1
    f.owner.observe_eint_write(MASK_CLEAR, 4, 1, pc=0x080DD09E)
    state = f.owner.snapshot()
    assert state['pending_event_ordinal'] is None
    assert state['events'][0]['native_completion'] is not None
    assert len(state['events'][0]['qualifications']) == 2
    assert len(state['events'][0]['acknowledgements']) == 3
    assert f.owner.read_override(STATUS, 4) == 0x80
    f.owner.validate_state()
