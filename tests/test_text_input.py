"""Semantic characters never share the handset matrix-key namespace."""
from collections import Counter, deque
from types import SimpleNamespace
import pytest
from w5200.text_input import NativeTextInput
from w5200.trace import Trap


def bridge(enabled=True):
    result = NativeTextInput.__new__(NativeTextInput)
    result.machine = SimpleNamespace(config={'input': {'allow_any': enabled}},
                                     trace=lambda *a, **kw: None)
    result.pending = deque()
    result.active = result.saved = None
    result.counts = Counter()
    result.recent = deque(maxlen=32)
    return result


def test_opt_in_is_required_and_does_not_queue_disabled_typing():
    text = bridge(False)
    assert text.queue_text('W') == {
        'accepted': [],
        'rejected': [{'codepoint': ord('W'), 'reason': 'Direct typing is disabled'}],
    }
    assert not text.pending
    assert text.counts['rejected'] == 1


def test_printable_bmp_characters_keep_case_unicode_and_order():
    text = bridge()
    typed = 'Ww 29!Жé中'
    assert text.queue_text(typed) == {'accepted': list(map(ord, typed)), 'rejected': []}
    assert list(text.pending) == list(map(ord, typed))


@pytest.mark.parametrize('character', ['\x00', '\n', '\t', '\x7f', '\u2100', '\u2214', '\ud800', '\U0001f600'])
def test_control_reserved_or_non_u16_characters_cannot_become_commands(character):
    text = bridge()
    result = text.queue_text(character)
    assert not result['accepted'] and len(result['rejected']) == 1
    assert not text.pending


def test_queue_is_bounded_and_cancellation_keeps_active_guest_work():
    text = bridge()
    text.active = {'codepoint': ord('A')}
    result = text.queue_text('W' * (text.MAX_PENDING + 3))
    assert len(result['accepted']) == text.MAX_PENDING
    assert len(result['rejected']) == 3
    assert text.cancel_pending() == text.MAX_PENDING
    assert text.active == {'codepoint': ord('A')}
    assert not text.pending


def test_non_text_objects_rejected():
    with pytest.raises(TypeError):
        bridge().queue_text(b'W')


class FakeCPU:
    def __init__(self):
        self.registers = list(range(16))
        self.registers[13] = 0x08012000
        self.cpsr = 0xb3
    def reg(self, i): return self.registers[i]
    def set_reg(self, i, v): self.registers[i] = v
    def snapshot(self): return {'registers': list(self.registers), 'cpsr': self.cpsr}
    def save(self): return self.snapshot()
    def restore(self, state):
        self.registers = list(state['registers']); self.cpsr = state['cpsr']
    def branch(self, address): self.registers[15] = address & ~1


def runnable():
    text = bridge()
    text.cpu = FakeCPU()
    text.sentinel = 0x7000ffe8
    text.machine.code_base = 0xfffff8
    text.machine.virtual_ticks = 123
    text.machine.native = SimpleNamespace(current=lambda: {'tcb': 42})
    text._safe_context = lambda: {'tcb': 42, 'logical_id': 64}
    text._contract = lambda: True
    text.queue_text('W')
    return text


def test_calls_original_semantic_producer_and_restores_complete_cpu():
    text = runnable()
    before = text.cpu.snapshot()
    assert text.maybe_start()
    assert text.cpu.reg(0) == 0x57
    assert text.cpu.reg(1) == 1
    assert text.cpu.reg(15) == text.machine.code_base + text.PRODUCER
    assert text.cpu.reg(13) == before['registers'][13]
    text.cpu.set_reg(15, text.sentinel)
    text.cpu.set_reg(0, 999)
    assert text.on_return()
    assert text.cpu.snapshot() == before
    assert text.counts['completed'] == 1
    assert text.active is text.saved is None


def test_different_callback_task_cannot_restore_interrupted_context():
    text = runnable()
    text.maybe_start()
    text.cpu.set_reg(15, text.sentinel)
    text.machine.native.current = lambda: {'tcb': 43}
    with pytest.raises(Trap, match='different task or stack'):
        text.on_return()
    assert text.active is not None


def test_changed_firmware_signature_rejected_before_popping_text():
    text = runnable()
    text._contract = lambda: False
    with pytest.raises(Trap, match='contract changed'):
        text.maybe_start()
    assert list(text.pending) == [ord('W')]
    assert text.active is None


@pytest.mark.parametrize('task,locked,busy', [(4, False, False), (64, True, False), (64, False, True)])
def test_callback_waits_for_gui_task_without_layout_or_helper_work(task, locked, busy):
    text = bridge()
    text.queue_text('W')
    text.machine.kernel = None
    text.machine.code_base = 0xfffff8
    text.cpu = FakeCPU()
    text.cpu.set_reg(15, text.machine.code_base + text.DISPATCH)
    text.machine.callbacks = SimpleNamespace(active={'origin_tcb': 42} if busy else None,
        _safe_context=lambda: {'logical_id': task, 'tcb': 42})
    text.machine.u32 = lambda address: int(locked)
    assert text._safe_context() is None


def test_other_task_suspended_timer_does_not_block_independent_gui_callback():
    text = bridge()
    text.queue_text('W')
    text.machine.kernel = None
    text.machine.code_base = 0xfffff8
    text.cpu = FakeCPU()
    text.cpu.set_reg(15, text.machine.code_base + text.DISPATCH)
    original = {'origin_tcb': 7, 'saved_cpu': {'retained': True}}
    text.machine.callbacks = SimpleNamespace(active=original,
        _safe_context=lambda: {'logical_id': 64, 'tcb': 42})
    text.machine.u32 = lambda address: 0
    assert text._safe_context() == {'logical_id': 64, 'tcb': 42}
    assert text.machine.callbacks.active is original
    text.cpu.set_reg(15, text.machine.code_base + text.DISPATCH + 2)
    assert text._safe_context() is None
    text.cpu.set_reg(15, text.machine.code_base + text.DISPATCH)
    text.machine.kernel = object()
    assert text._safe_context() is None
