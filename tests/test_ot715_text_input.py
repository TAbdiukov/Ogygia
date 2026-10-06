"""Host text must preserve native task, encoding, and callback ownership."""
from collections import Counter, deque
from types import SimpleNamespace

import pytest

from ot715 import text_input as module
from phoneemu.errors import Trap


class CPU:
    def __init__(self):
        self.regs = list(range(16))
        self.regs[1], self.regs[3], self.regs[13], self.regs[15] = 0, 0x06006020, 0x030711D4, 0x544C
        self.cpsr = 0x40000033

    def reg(self, i): return self.regs[i]
    def set_reg(self, i, value): self.regs[i] = value
    def branch(self, pc): self.regs[15] = pc & ~1
    def snapshot(self): return dict(registers=self.regs[:], cpsr=self.cpsr)
    def save(self): return self.snapshot()
    def restore(self, saved): self.regs, self.cpsr = saved['registers'][:], saved['cpsr']


@pytest.fixture
def bridge(monkeypatch):
    target = dict(controller=4, root=0x030A36D8, header=0x030A8568,
                  context=0x0309E484, widget=0x030A381C, id=101, style=4,
                  buffer=0x03011060, count=0, capacity=161, identity=(4, 101, 0x03011060),
                  encoding_is_numeric=False, native_numeric_characters=None)
    cpu, writes, hooks, deleted = CPU(), [], {}, []
    frame = cpu.reg(13) - 8
    memory = {frame: b'original', module.PollReadCache.PC: module.PollReadCache.CODE,
              0x03E0EDD0: b'original-code', module.NativeTextInput.WAP_TIMER_COUNT: b'\0\0'}
    m = SimpleNamespace(cpu=cpu, trace=lambda *a, **kw: None,
        read=lambda a, n: memory[a][:n], write=lambda a, data: writes.append((a, data)),
        u32=lambda address: {0x25D4: 0x6688, 0x66A0: 0x03070F80, 0x66A4: 0x700}[address],
        time=123, device_transaction=None,
        _frame_service_depth=0, irq=SimpleNamespace(gate_depth=1),
        irq_boundary=SimpleNamespace(running=False, replaying=False, transaction=None),
        power_idle=None, dsp=SimpleNamespace(frame_requested=True, frame_word=0),
        tasks=[dict(tcb=0x6688, stack_base=0x03070F80, stack_size=0x700)],
        context=lambda: {}, _code_hook=lambda callback, pc: hooks.setdefault(pc, callback),
        uc=SimpleNamespace(hook_del=deleted.append))
    text = module.NativeTextInput.__new__(module.NativeTextInput)
    text.machine, text.cpu, text.enabled, text.supported = m, cpu, True, True
    text.pending, text.recent, text.counts = deque(), deque(maxlen=32), Counter()
    text.active = text.saved = text.return_hook = None
    text.code = [(0x03E0EDD0, b'original-code')]
    monkeypatch.setattr(module, 'focused_text_target', lambda machine: target)
    return SimpleNamespace(text=text, target=target, cpu=cpu, machine=m,
                           writes=writes, hooks=hooks, deleted=deleted, memory=memory)


def test_disabled_unsupported_and_no_editor_are_distinct(bridge, monkeypatch):
    text = bridge.text
    text.set_enabled(False)
    assert text.queue_text('A')['rejected'][0]['reason'] == 'Direct typing is disabled'
    text.set_enabled(True)
    text.supported = False
    assert 'firmware image' in text.queue_text('A')['rejected'][0]['reason']
    text.supported = True
    monkeypatch.setattr(module, 'focused_text_target', lambda machine: None)
    assert 'text field' in text.queue_text('A')['rejected'][0]['reason']
    assert not text.pending


@pytest.mark.parametrize('char', ['\0', '\n', '\t', '\x7f', '\ud800', '\U0001f600'])
def test_nonprinting_or_non_u16_input_rejected(bridge, char):
    assert bridge.text.queue_text(char)['accepted'] == []
    assert not bridge.text.pending


def test_case_punctuation_and_unicode_preserved_bounded_queue(bridge):
    text = bridge.text
    value = 'Ab9 @[]{}éЖ'
    assert text.queue_text(value) == dict(accepted=list(map(ord, value)), rejected=[])
    assert [work['codepoint'] for work in text.pending] == list(map(ord, value))
    assert len(text.queue_text('Z' * 256)['accepted']) == 256 - len(value)
    text.active = {'native': 'in flight'}
    text.set_enabled(False)
    assert not text.pending and text.active == {'native': 'in flight'}


def test_native_number_field_keeps_digit_filter_and_single_byte_representation(bridge):
    bridge.target['encoding_is_numeric'] = True
    bridge.target['native_numeric_characters'] = '0123456789+P.*#'
    result = bridge.text.queue_text('1A5')
    assert result['accepted'] == [49, 53] and len(result['rejected']) == 1
    assert bridge.text.maybe_start()
    assert bridge.text.active['encoded_length'] == 1
    assert bridge.writes[0][1] == b'1' + bytes(7)
    assert bridge.text.queue_text('+P.*#')['rejected'] == []


def test_full_field_native_rejection_is_reported_after_normal_return(bridge):
    text, cpu = bridge.text, bridge.cpu
    text.queue_text('A')
    assert text.maybe_start()
    for phase in range(4):
        cpu.set_reg(15, text.active['return_pc'])
        cpu.set_reg(0, 1 if phase == 1 else 0)
        text.on_return()
    assert text.counts['completed'] == text.counts['native_rejected'] == 1
    assert text.recent[-1]['result'] == 1


@pytest.mark.parametrize('fault', ['irq_stack', 'nested_gate', 'other_pc', 'arm',
                                  'device', 'frame', 'replay', 'changed_code', 'small_stack'])
def test_rejects_unsafe_native_context(bridge, fault):
    cpu, m = bridge.cpu, bridge.machine
    if fault == 'irq_stack': cpu.set_reg(13, 0x418FC)
    elif fault == 'nested_gate': m.irq.gate_depth = 2
    elif fault == 'other_pc': cpu.set_reg(15, 0x03E0EDD0)
    elif fault == 'arm': cpu.cpsr &= ~0x20
    elif fault == 'device': m.device_transaction = object()
    elif fault == 'frame': m._frame_service_depth = 1
    elif fault == 'replay': m.irq_boundary.replaying = True
    elif fault == 'changed_code': bridge.memory[0x544A] = bytes(6)
    elif fault == 'small_stack': cpu.set_reg(13, 0x03070F90)
    bridge.text.queue_text('A')
    assert not bridge.text.maybe_start()
    assert len(bridge.text.pending) == 1 and not bridge.writes


def test_native_calls_use_encoded_argument_and_restore_context(bridge):
    text, cpu = bridge.text, bridge.cpu
    before = cpu.snapshot()
    text.queue_text('é')
    assert text.maybe_start()
    frame, origin_pc = text.active['frame'], text.active['return_pc']
    assert bridge.writes == [(frame, b'\x80\0\xe9' + bytes(5))]
    assert cpu.reg(0) == 101 and cpu.reg(15) == text.COMMIT
    for next_pc in (text.INSERT, text.COMMIT, text.REFRESH):
        cpu.set_reg(15, origin_pc)
        cpu.set_reg(0, 0)
        text.on_return()
        assert cpu.reg(15) == next_pc
        assert cpu.reg(14) == origin_pc | 1
        if next_pc == text.INSERT:
            assert (cpu.reg(1), cpu.reg(2)) == (3, frame)
    cpu.set_reg(15, origin_pc)
    text.on_return()
    assert cpu.snapshot() == before
    assert bridge.writes[-1] == (frame, b'original')
    assert text.counts['completed'] == 1 and text.recent[-1]['result'] == 0
    assert text.active is None and bridge.deleted
    assert bridge.machine.time == 123


def test_reused_editor_allocation_discards_queued_text(bridge):
    bridge.text.queue_text('A')
    bridge.target['identity'] = (4, 101, 0x03011064)
    # Queue captures a separate immutable target record, as real lookups do.
    bridge.text.pending[0]['target'] = dict(bridge.target, identity=(4, 101, 0x03011060))
    assert not bridge.text.maybe_start()
    assert bridge.text.counts['discarded_context'] == 1 and not bridge.writes


def test_native_composition_style_change_does_not_discard_or_trap(bridge):
    text, cpu = bridge.text, bridge.cpu
    bridge.target['style'] = 6
    text.queue_text('X')
    bridge.target['style'] = 2
    assert text.maybe_start()
    for phase in range(4):
        cpu.set_reg(15, text.active['return_pc'])
        cpu.set_reg(0, 0)
        bridge.target['style'] = 4 if phase == 1 else 2
        text.on_return()
    assert text.counts['completed'] == 1
    assert text.counts['discarded_context'] == 0


def test_save_discards_host_queue_but_refuses_active_callback(bridge):
    text = bridge.text
    text.queue_text('A')
    text.before_save()
    assert not text.pending
    text.queue_text('A')
    assert text.maybe_start()
    with pytest.raises(ValueError, match='callback'):
        text.before_save()


def test_modified_native_code_remains_explicit_blocker(bridge):
    bridge.text.queue_text('A')
    bridge.memory[0x03E0EDD0] = b'changed-bytes'
    with pytest.raises(Trap, match='code contract'):
        bridge.text.maybe_start()
    assert not bridge.writes


@pytest.mark.parametrize('fault', ['tcb', 'stack', 'target', 'gate'])
def test_return_guard_rejects_context_corruption(bridge, fault):
    text = bridge.text
    text.queue_text('A')
    assert text.maybe_start()
    if fault == 'gate': text.active['phase'], text.active['insert_result'] = 3, 0
    bridge.cpu.set_reg(15, text.active['return_pc'])
    if fault == 'tcb': bridge.machine.u32 = lambda address: 0x7777
    elif fault == 'stack': bridge.cpu.set_reg(13, 0x03071100)
    elif fault == 'target': bridge.target['identity'] = (5, 101, 0x03011060)
    elif fault == 'gate': bridge.machine.irq.gate_depth = 2
    with pytest.raises(Trap): text.on_return()


def test_bridge_is_host_only_save_state_infrastructure():
    from ot715.state import EXCLUDED
    assert 'text_input' in EXCLUDED['OT715Machine']


@pytest.fixture
def wap_bridge(bridge):
    bridge.target.update(kind='wap_address', id=0x4458, widget=0x030C0D34,
                         buffer=0x030C0DE0, buffer_handle=0x445D,
                         count=7, cursor=7, characters=7, capacity=32,
                         max_characters=100, lock_depth=0, identity=('wap_address', 0x4458, 0x445D))
    read_word = bridge.machine.u32
    bridge.machine.u32 = lambda address: 1 if address == bridge.target['widget'] + 72 else read_word(address)
    return bridge


def wap_returns(bridge, validation=0, insertion=1, timer=1):
    text, cpu = bridge.text, bridge.cpu
    pcs = []
    while text.active:
        pcs.append(cpu.reg(15))
        phase = text.active['phase']
        cpu.set_reg(15, text.active['return_pc'])
        cpu.set_reg(0, validation if phase == 1 else insertion if phase == 2 else timer if phase == 6 else 0)
        text.on_return()
    return pcs


def test_wap_native_calls_preserve_utf8_and_use_worker_for_redraw(wap_bridge):
    b, text, cpu = wap_bridge, wap_bridge.text, wap_bridge.cpu
    before = cpu.snapshot()
    assert text.queue_text('é')['rejected'] == []
    assert text.maybe_start() and cpu.reg(15) == text.WAP_LOCK
    frame = text.active['frame']
    pcs = wap_returns(b)
    assert pcs == [text.WAP_LOCK, text.WAP_VALIDATE, text.WAP_INSERT, text.WAP_CURSOR,
                   text.WAP_UNLOCK, text.WAP_NOOP, text.WAP_TIMER, text.WAP_REDRAW]
    assert b.writes == [(frame, b'\xc3\xa9' + bytes(6)),
                        (frame, b'\x02\0\0\0\xa9\xc3\0\0'),
                        (frame, b'\x01\0\0\0\xc3\xa9\0\0'), (frame, b'original')]
    assert cpu.snapshot() == before and text.recent[-1]['result'] == 0


def test_wap_layout_is_scheduled_on_original_worker_stack(wap_bridge):
    text, cpu = wap_bridge.text, wap_bridge.cpu
    text.queue_text('A')
    assert text.maybe_start()
    while text.active['phase'] < 6:
        phase = text.active['phase']
        cpu.set_reg(15, text.active['return_pc'])
        cpu.set_reg(0, 1 if phase == 2 else 0)
        text.on_return()
    assert cpu.reg(15) == text.WAP_TIMER
    assert (cpu.reg(0), cpu.reg(1), cpu.reg(2)) == (1, text.WAP_LAYOUT | 1, 0)


def test_wap_native_batch_schedules_one_original_worker_wake(wap_bridge):
    text = wap_bridge.text
    text.queue_text('AB')
    assert text.maybe_start()
    assert wap_returns(wap_bridge)[-1] == text.WAP_NOOP
    assert text.maybe_start()
    assert wap_returns(wap_bridge)[-2:] == [text.WAP_TIMER, text.WAP_REDRAW]


@pytest.mark.parametrize('validation,insertion', [(2, 1), (0, 0)])
def test_wap_validator_and_native_insertion_refusal_do_not_move_cursor(wap_bridge, validation, insertion):
    text = wap_bridge.text
    text.queue_text('A')
    assert text.maybe_start()
    pcs = wap_returns(wap_bridge, validation, insertion)
    assert pcs[2] == (text.WAP_INSERT if validation == 0 else text.WAP_NOOP)
    assert pcs[3] == text.WAP_NOOP and pcs[4] == text.WAP_UNLOCK
    assert text.counts['native_rejected'] == 1 and text.active is None


def test_wap_queued_text_respects_original_character_limit(wap_bridge):
    wap_bridge.target['characters'] = 99
    result = wap_bridge.text.queue_text('éX')
    assert result['accepted'] == [ord('é')]
    assert result['rejected'] == [dict(codepoint=ord('X'), reason='The phone text field is full')]


def test_wap_native_capacity_checked_again_after_queue_admission(wap_bridge):
    text = wap_bridge.text
    text.queue_text('A')
    wap_bridge.target['characters'] = 100
    assert text.maybe_start()
    pcs = wap_returns(wap_bridge)
    assert pcs[2:4] == [text.WAP_NOOP, text.WAP_NOOP]
    assert text.counts['native_rejected'] == 1


def test_wap_requires_room_for_original_native_call_stack(wap_bridge):
    text = wap_bridge.text
    # This is sufficient for the generic path's 256-byte reserve, but the
    # toolkit's original lower calls require the 512-byte host guard.
    wap_bridge.cpu.set_reg(13, 0x03070F80 + 0x180)
    text.queue_text('A')
    assert not text.maybe_start() and not wap_bridge.writes


def test_wap_saturated_original_lock_waits_without_consuming_host_text(wap_bridge):
    text = wap_bridge.text
    text.queue_text('A')
    wap_bridge.target['lock_depth'] = 7
    assert not text.maybe_start()
    assert len(text.pending) == 1 and text.active is None and not wap_bridge.writes
    wap_bridge.target['lock_depth'] = 6
    assert text.maybe_start()
    wap_bridge.target['lock_depth'] = 7  # Original lock acquired without wrapping.
    pcs = wap_returns(wap_bridge)
    assert pcs[0] == text.WAP_LOCK and pcs[4] == text.WAP_UNLOCK
    assert text.counts['completed'] == 1 and not text.pending


def test_wap_full_original_timer_list_waits_without_dequeuing(wap_bridge):
    text = wap_bridge.text
    text.queue_text('A')
    wap_bridge.memory[text.WAP_TIMER_COUNT] = (15).to_bytes(2, 'little')
    assert not text.maybe_start()
    assert len(text.pending) == 1 and not wap_bridge.writes
    wap_bridge.memory[text.WAP_TIMER_COUNT] = (14).to_bytes(2, 'little')
    assert text.maybe_start()


def test_wap_failed_timer_restores_then_retries_refresh_without_reinserting(wap_bridge):
    text, cpu = wap_bridge.text, wap_bridge.cpu
    before = cpu.snapshot()
    text.queue_text('A')
    assert text.maybe_start()
    pcs = wap_returns(wap_bridge, timer=0)
    assert pcs[-2:] == [text.WAP_TIMER, text.WAP_NOOP]
    assert cpu.snapshot() == before and text.counts['completed'] == 0
    assert text.pending[0]['refresh_only'] and text.counts['refresh_retry'] == 1
    with pytest.raises(ValueError, match='redraw'):
        text.before_save()
    text.set_enabled(False)
    assert text.pending and text.maybe_start()
    assert wap_returns(wap_bridge, timer=29) == [text.WAP_TIMER, text.WAP_REDRAW]
    assert text.counts['completed'] == 1 and text.counts['native_rejected'] == 0
    assert cpu.snapshot() == before


def test_wap_refresh_retry_is_bounded_and_reports_native_refusal(wap_bridge):
    text = wap_bridge.text
    text.queue_text('A')
    for attempt in range(text.MAX_REFRESH_RETRIES + 1):
        assert text.maybe_start()
        pcs = wap_returns(wap_bridge, timer=0)
        if attempt:
            assert text.WAP_INSERT not in pcs and text.WAP_REDRAW not in pcs
    assert not text.pending and text.counts['completed'] == 1
    assert text.counts['refresh_failed'] == text.counts['native_rejected'] == 1
    assert text.recent[-1]['result'] == 3


def test_wap_changed_owner_discards_refresh_continuation(wap_bridge):
    text = wap_bridge.text
    text.queue_text('A')
    assert text.maybe_start()
    wap_returns(wap_bridge, timer=0)
    wap_bridge.target['identity'] = ('wap_address', 0x4459, 0x445D)
    assert not text.maybe_start()
    assert not text.pending and text.counts['discarded_context'] == 1


def test_wap_refresh_survives_queue_capacity_and_option_cancellation(wap_bridge):
    text = wap_bridge.text
    text.queue_text('A')
    assert text.maybe_start()
    while text.active['phase'] < 6:
        phase = text.active['phase']
        wap_bridge.cpu.set_reg(15, text.active['return_pc'])
        wap_bridge.cpu.set_reg(0, 1 if phase == 2 else 0)
        text.on_return()
    assert wap_bridge.cpu.reg(15) == text.WAP_TIMER
    # Ordinary input can fill the host queue while the last character's
    # original timer call is in flight. It cannot discard its refresh.
    wap_bridge.target['max_characters'] = 1000
    assert len(text.queue_text('B' * text.MAX_PENDING)['accepted']) == text.MAX_PENDING
    wap_returns(wap_bridge, timer=0)
    assert text.pending[0]['refresh_only']
    text.set_enabled(False)
    assert len(text.pending) == 1 and text.pending[0]['refresh_only']
