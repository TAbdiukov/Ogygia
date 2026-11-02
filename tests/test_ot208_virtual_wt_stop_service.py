"""Synthetic component fixtures for a disabled proposed WT19 convention.

Arranged ordinary-state transitions here test guards, not native execution or
live eligibility. Native execution is tested separately with external captures.
"""
import copy
import os
import struct
from types import SimpleNamespace

import pytest

from ot208.variant import load_unlocked, UNLOCKED_IMAGE_SHA256
from ot208.virtual_wt_stop_service import (VirtualWTStopService, STOP_PC,
    STOP_COMMIT_PC, OBJECT, STOP_BYTE, FRAME_SP, MED_TCB, CONTROL, MAILBOX,
    STATUS, TICK_END, TASK_END, HISR_END, END_STORE, END_COMMIT)
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def wt_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked image is not configured')
    return load_unlocked(path)[0].data


@pytest.fixture
def wt_fixture(wt_image):
    low, sram = bytearray(0x100000), bytearray(0xA000)
    def put(address, data):
        target, offset = (sram, address - 0x40000000) if address >= 0x40000000 else (low, address)
        target[offset:offset + len(data)] = data
    def word(address, value): put(address, struct.pack('<I', value))
    def read(address, size):
        if 0x08000000 <= address < 0x08400000:
            return wt_image[address - 0x08000000:address - 0x08000000 + size]
        target, offset = (sram, address - 0x40000000) if address >= 0x40000000 else (low, address)
        return bytes(target[offset:offset + size])
    regs = {0: 1, 4: OBJECT, 5: 0x1C54C, 6: 0, 7: 0x082482D8,
            13: FRAME_SP, 15: STOP_PC}
    put(OBJECT, b'\x03\0\x01\x64')
    put(OBJECT + 8, struct.pack('<8I', 0, 0, 0x7FFFFFFF, 0x1C54C,
        0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D))
    put(OBJECT + 0x28, b'\x01\0\x01\0')
    put(0x6B578, struct.pack('<4H', 1, 0, 6, 0))
    word(0x6B624, OBJECT)
    put(0xE5D8 + 31, b'\x1F')
    put(0x40005FA4 + 31 * 12, struct.pack('<3I', 31, 0x080E9BAD, 0x08230CFC))
    put(0xFC90, struct.pack('<H', 19))
    word(0xFC80, 0x080DCBB1)
    word(0xFC00, 0x080DCD15)
    word(0x40006594, MED_TCB)
    put(MED_TCB + 0xC, struct.pack('<I', 0x5441534B) + b'MED\0')
    for off, value in ((0x24, 0x081B5EA9), (0x4C, 0x0810BEC9), (0x64, 0x081B6761)):
        word(FRAME_SP + off, value)
    word(0x46510, 0x080E9195)
    word(0x293E8, 0x08030E65)
    put(0x45BAC, struct.pack('<6I', 0x10, 0, 1, 1, 0x08184AF9, 0x20040))
    word(0x40005ED8, 100)
    base = dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False)
    ack = dict(base, recorded_native_requests=1, issued_test_inputs=1,
        request={'source': 'observed-native-store', 'fixture': 'synthetic component metadata'},
        latest_input=dict(address=CONTROL, width=2, value=2, pc=0x08188112, iteration=1),
        invalidating_native_write=None)
    afe = dict(base, mcu_start_requests=1, pending_engine_request=True,
        mcu_configuration_reads=1, mcu_configuration_reasserts=1, shared_operation_bus_word=1)
    vbi = dict(base, mcu_notification_requests=1, pending_notification=True)
    analog = dict(base, mcu_power_requests=1, pending_analog_power_request=True, authored_configuration_word=255)
    f = SimpleNamespace(low=low, sram=sram, put=put, word=word, read=read,
        regs=regs, tick=1000, ack=ack, afe=afe, vbi=vbi, analog=analog,
        known=(1, 0xFFFF), pulses=[])
    f.kwargs = dict(memory_read=read, registers=lambda r: regs.get(r, 0),
        initial_ack_snapshot=lambda: ack, afe_start_snapshot=lambda: afe,
        vbi_snapshot=lambda: vbi, analog_power_snapshot=lambda: analog,
        sherif_snapshot=lambda: {'synthetic': True}, authored_word=lambda a: f.known,
        device_clock=lambda: f.tick, on_irq=lambda: f.pulses.append(f.tick))
    f.owner = VirtualWTStopService(wt_image, **f.kwargs)
    return f


def at(f, pc):
    f.regs[15] = pc
    return f.owner.observe_native_instruction(pc)


def capture_component_request(f):
    assert at(f, STOP_PC)
    assert f.owner.observe_native_store(STOP_BYTE, 1, 1, pc=STOP_PC, sp=FRAME_SP)
    f.put(STOP_BYTE, b'\x01')  # Arranged synthetic unit store, not a firmware replay.
    assert at(f, STOP_COMMIT_PC)


def start_component_event(f):
    f.owner.enabled = True
    f.tick += 2
    assert f.owner.advance(f.tick)


def serve_component_mmio(f):
    owner = f.owner
    for address, pc, value in ((STATUS, 0x080E9BB6, 0), (0x58000004, 0x080E9BBC, 0),
                               (MAILBOX, 0x080E9BDE, 19)):
        f.regs[15] = pc
        f.regs[0], f.regs[5] = 0x80320000, 0x58000000
        assert owner.read_override(address, 2, pc=pc) == value
    f.regs[15] = 0x080E9BEE
    assert owner.write_override(MAILBOX, 2, 0, pc=0x080E9BEE)
    for address, pc in ((0x5800000A, 0x080E9BF0), (0x5800000C, 0x080E9BFC)):
        f.regs[15] = pc
        assert owner.read_override(address, 2, pc=pc) == 0
    f.regs[15] = 0x080DCBB6
    f.regs[5] = 0x58000400
    assert owner.read_override(CONTROL, 2, pc=0x080DCBB6) == (0 if owner._event == 7 else 2)


def finish_component_event(f):
    owner, event = f.owner, f.owner._event
    if event in (2, 3, 4, 5):
        f.put(0x6B63C, bytes((event - 1, 4)))
    elif event == 6:
        f.regs.update({15: 0x080DCCA8, 0: 3, 5: 0x58000400})
        assert not owner.write_override(CONTROL, 2, 3, pc=0x080DCCA8)
        f.known = (3, 0xFFFF)
        f.ack['invalidating_native_write'] = copy.deepcopy(owner._control_stop)
        f.put(0x6B57E, b'\0\0')
    assert at(f, TICK_END)
    assert at(f, HISR_END)
    if event == 1:
        assert not owner.observe_native_store(STOP_BYTE, 1, 0, pc=0x0813D390, sp=FRAME_SP)
        f.put(OBJECT, b'\x05\0')
        f.put(0x6B63C, b'\0\x04')
        f.put(0x6B578, struct.pack('<4H', 0, 1, 6, 0xFFFE))
        assert at(f, TASK_END)


def test_intrinsic_disabled_observer_never_publishes_or_returns_a_value(wt_fixture):
    f = wt_fixture
    assert not f.owner.enabled
    capture_component_request(f)
    before = f.owner.snapshot()
    f.tick += 1000000
    assert not f.owner.advance() and f.owner.next_deadline() is None
    assert f.owner.read_override(CONTROL, 2, pc=0x08188112) is None
    assert f.owner.snapshot() == before and f.pulses == []


@pytest.mark.parametrize('pc', [0x081880E6, 0x08188112])
def test_selected_source_cold_provider_delegates_initial_playback_scope(wt_fixture, pc):
    f = wt_fixture
    f.owner.enabled = True
    assert f.owner.read_override(CONTROL, 2, pc=pc) is None
    assert f.owner.snapshot()['issued_notifications'] == 0 and f.pulses == []


def test_no_held_stop_bootstrap_or_input_without_continuous_real_store(wt_fixture):
    f = wt_fixture
    f.put(STOP_BYTE, b'\x01')
    f.owner.enabled = True
    assert not at(f, STOP_COMMIT_PC)
    f.tick += 100
    assert not f.owner.advance() and f.owner.snapshot()['recorded_native_stop_requests'] == 0
    assert f.pulses == []


def test_missing_native_store_observation_cannot_create_token(wt_fixture):
    f = wt_fixture
    assert at(f, STOP_PC)
    f.put(STOP_BYTE, b'\x01')
    with pytest.raises(Trap, match='continuous'):
        at(f, STOP_COMMIT_PC)
    assert f.owner.snapshot()['recorded_native_stop_requests'] == 0


def test_debug_pause_before_unexecuted_store_is_idempotent(wt_fixture):
    f = wt_fixture
    assert at(f, STOP_PC)
    before = copy.deepcopy(f.owner.__dict__)
    assert at(f, STOP_PC)
    assert f.owner.__dict__ == before
    assert f.owner.observe_native_store(STOP_BYTE, 1, 1, pc=STOP_PC, sp=FRAME_SP)
    f.put(STOP_BYTE, b'\x01')
    assert at(f, STOP_COMMIT_PC)
    assert f.owner.snapshot()['invalidating_stop_write'] is None


@pytest.mark.parametrize('change', [
    lambda f: setattr(f, 'tick', f.tick + 1),
    lambda f: f.regs.update({3: 1}),
    lambda f: f.word(0x40005ED8, 101),
])
def test_changed_clock_or_registers_are_not_debug_replay(wt_fixture, change):
    f = wt_fixture
    assert at(f, STOP_PC)
    change(f)
    assert not at(f, STOP_PC)
    assert f.owner.snapshot()['invalidating_stop_write'] is not None


def test_complete_synthetic_component_protocol_has_only_seven_ordered_inputs(wt_fixture):
    f = wt_fixture
    capture_component_request(f)
    before = bytes(f.low), bytes(f.sram)
    for expected in range(1, 8):
        start_component_event(f)
        assert f.owner._event == expected
        assert f.owner.next_deadline() is None
        serve_component_mmio(f)
        finish_component_event(f)
    assert len(f.pulses) == 7
    assert [r['control'] for r in f.owner.snapshot()['virtual_inputs']] == [2] * 6 + [0]
    assert f.owner.next_deadline() is None
    f.tick += 1000
    assert not f.owner.advance()
    # Component helpers arranged these native-progress states; the owner did
    # not write the ordinary memory and has no memory-write callback.
    assert before != (bytes(f.low), bytes(f.sram))
    assert f.owner.snapshot()['captured_native_control3'] == dict(address=CONTROL, width=2, value=3, pc=0x080DCCA8)


def arrange_component_shutdown_output(f, *, am_words=(0, 0, 2, 2)):
    capture_component_request(f)
    for _ in range(7):
        start_component_event(f)
        serve_component_mmio(f)
        finish_component_event(f)
    sp = 0x40005C34
    f.put(0x45BAC, struct.pack('<4I', *am_words))
    f.put(0x45B78, b'\x01')
    f.word(0x45BC4, 0x080D97F5)
    f.word(0x45BC8, 0)
    f.word(sp, 0x45BAC)
    f.word(sp + 4, 0x080D977F)
    f.word(sp + 36, 0x40003255)
    f.regs.update({0: 0, 1: 0x839, 2: 0x80320000, 4: 0x45BAC,
                   13: sp, 15: 0x080D9844})
    return sp


def test_constructed_exact_dequeued_shutdown_output_is_captured_once_without_reply(wt_fixture):
    f = wt_fixture
    sp = arrange_component_shutdown_output(f)
    before_memory, pulses = bytes(f.low), len(f.pulses)
    assert f.owner.write_override(0x80320004, 2, 0x839, pc=0x080D9844, sp=sp)
    assert bytes(f.low) == before_memory and len(f.pulses) == pulses == 7
    assert f.owner.snapshot()['captured_pending_vbi839'] == dict(
        address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    assert not f.owner.snapshot()['native_state2_observed']
    with pytest.raises(Trap):
        f.owner.write_override(0x80320004, 2, 0x839, pc=0x080D9844, sp=sp)


@pytest.mark.parametrize('am_words', [(0, 1, 2, 2), (0, 0, 2, 1)])
def test_changed_am_countdown_or_unconsumed_queue_cannot_capture_shutdown(wt_fixture, am_words):
    f = wt_fixture
    sp = arrange_component_shutdown_output(f, am_words=am_words)
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        f.owner.write_override(0x80320004, 2, 0x839, pc=0x080D9844, sp=sp)
    assert f.owner.snapshot() == before


def test_missing_actual_audio_clock_off_flag_cannot_capture_shutdown(wt_fixture):
    f = wt_fixture
    sp = arrange_component_shutdown_output(f)
    f.put(0x45B78, b'\0')
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        f.owner.write_override(0x80320004, 2, 0x839, pc=0x080D9844, sp=sp)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('change', [
    lambda f: f.ack.update(issued_test_inputs=0),
    lambda f: f.ack.update(invalidating_native_write=dict(address=CONTROL, width=2, value=1, pc=0x08188108)),
    lambda f: f.ack['request'].update(source='verified-held-poll'),
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.vbi.update(pending_notification=False),
    lambda f: f.analog.update(pending_analog_power_request=False),
    lambda f: f.put(0xE5D8 + 31, b'\x03'),
    lambda f: f.word(0xFC80, 0x080DCBB0),
    lambda f: f.word(0xFC00, 0),
    lambda f: f.put(0xFC90, b'\x12\0'),
    lambda f: f.word(0x6B624, OBJECT + 0x34),
    lambda f: f.word(OBJECT + 0x24, 0x0813D2F9),
    lambda f: f.put(0x6B63C, b'\0\x04'),
    lambda f: f.word(FRAME_SP + 0x24, 0),
    lambda f: f.word(0x293E8, 0),
    lambda f: setattr(f, 'known', (1, 3)),
])
def test_first_native_scope_changes_supply_no_input(wt_fixture, change):
    f = wt_fixture
    change(f)
    if f.ack['issued_test_inputs'] == 0:
        assert not at(f, STOP_PC)
    else:
        with pytest.raises(Trap):
            at(f, STOP_PC)
    assert f.pulses == [] and f.owner.snapshot()['recorded_native_stop_requests'] == 0


@pytest.mark.parametrize('width', [True, 1, 4])
def test_exact_halfword_width_is_required_without_consuming_the_stage(wt_fixture, width):
    f = wt_fixture
    capture_component_request(f)
    start_component_event(f)
    before = f.owner.snapshot()
    f.regs[15] = 0x080E9BB6
    with pytest.raises(Trap): f.owner.read_override(STATUS, width, pc=0x080E9BB6)
    assert f.owner.snapshot() == before


@pytest.mark.parametrize('address,pc', [(MAILBOX, 0x080E9BDE), (STATUS, 0x080E9BB8), (CONTROL, 0x080DCBB6)])
def test_wrong_read_order_or_pc_is_diagnostic(wt_fixture, address, pc):
    f = wt_fixture
    capture_component_request(f)
    start_component_event(f)
    f.regs[15] = pc
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.read_override(address, 2, pc=pc)
    assert f.owner.snapshot() == before


def test_a_second_event_requires_tick_hisr_and_native_task_progress(wt_fixture):
    f = wt_fixture
    capture_component_request(f)
    start_component_event(f)
    serve_component_mmio(f)
    at(f, TICK_END)
    at(f, HISR_END)
    f.tick += 100
    assert not f.owner.advance() and len(f.pulses) == 1
    with pytest.raises(Trap): at(f, TASK_END)
    assert f.owner._completed == 0


@pytest.mark.parametrize('change', [
    lambda f: f.afe.update(pending_engine_request=False),
    lambda f: f.vbi.update(pending_notification=False),
    lambda f: f.analog.update(pending_analog_power_request=False),
    lambda f: f.ack.update(invalidating_native_write=dict(address=CONTROL, width=2, value=1, pc=0x08188108)),
    lambda f: f.word(0xFC80, 0),
    lambda f: f.regs.update({0: 0}),
])
def test_changed_provenance_after_irq_publication_cannot_supply_first_input(wt_fixture, change):
    f = wt_fixture
    capture_component_request(f)
    start_component_event(f)
    f.regs.update({15: 0x080E9BB6, 0: 0x80320000})
    change(f)
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.read_override(STATUS, 2, pc=0x080E9BB6)
    assert f.owner.snapshot() == before and f.owner._stage == 0


def test_changed_live_code_after_irq_publication_is_not_admitted(wt_fixture):
    f = wt_fixture
    capture_component_request(f)
    start_component_event(f)
    f.regs.update({15: 0x080E9BB6, 0: 0x80320000})
    original_read = f.owner._read
    f.owner._read = lambda address, size: (bytes((original_read(address, size)[0] ^ 1,))
        + original_read(address, size)[1:] if address == STOP_PC - 0x42 else original_read(address, size))
    before = f.owner.snapshot()
    with pytest.raises(Trap, match='code changed'):
        f.owner.read_override(STATUS, 2, pc=0x080E9BB6)
    assert f.owner.snapshot() == before


def test_native_clear_observation_is_one_shot_and_progress_cannot_replace_it(wt_fixture):
    f = wt_fixture
    capture_component_request(f)
    start_component_event(f)
    serve_component_mmio(f)
    at(f, TICK_END)
    at(f, HISR_END)
    f.put(OBJECT, b'\x05\0')
    f.put(0x6B63C, b'\0\x04')
    f.put(0x6B578, struct.pack('<4H', 0, 1, 6, 0xFFFE))
    with pytest.raises(Trap, match='actually clear'):
        at(f, TASK_END)
    assert f.owner._completed == 0


def test_no_deadline_rebase_on_replayed_progress_observer(wt_fixture):
    f = wt_fixture
    capture_component_request(f)
    start_component_event(f)
    serve_component_mmio(f)
    finish_component_event(f)
    deadline = f.owner.next_deadline()
    f.tick += 100
    assert not at(f, TASK_END) and not at(f, HISR_END)
    assert f.owner.next_deadline() == deadline


@pytest.mark.parametrize('rewrite', [(1, STOP_PC), (0, 0x0813D314), (1, 0x080E90D8)])
def test_other_stop_rewrites_permanently_invalidate_request(wt_fixture, rewrite):
    f = wt_fixture
    capture_component_request(f)
    f.owner.observe_native_store(STOP_BYTE, 1, rewrite[0], pc=rewrite[1], sp=FRAME_SP)
    f.owner.enabled = True
    f.tick += 100
    with pytest.raises(Trap): f.owner.advance()
    assert f.pulses == []


def test_disabled_after_any_virtual_input_keeps_retired_ports_diagnostic(wt_fixture):
    f = wt_fixture
    capture_component_request(f)
    start_component_event(f)
    f.owner.enabled = False
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.read_override(STATUS, 2, pc=0x080E9BB6)
    with pytest.raises(Trap): f.owner.write_override(MAILBOX, 2, 0, pc=0x080E9BEE)
    assert f.owner.snapshot() == before


def test_nonowned_ports_delegate(wt_fixture):
    f = wt_fixture
    assert f.owner.read_override(0x5800041E, 2, pc=0) is None
    assert not f.owner.write_override(0x5800041E, 2, 0, pc=0)


@pytest.mark.parametrize('enabled', [0, 1, None, 'yes'])
def test_enable_requires_boolean(wt_fixture, wt_image, enabled):
    with pytest.raises(ValueError): VirtualWTStopService(wt_image, **wt_fixture.kwargs, enabled=enabled)


def test_mismatched_image_is_rejected(wt_fixture):
    with pytest.raises(ValueError): VirtualWTStopService(b'not firmware', **wt_fixture.kwargs)
