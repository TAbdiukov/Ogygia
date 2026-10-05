"""Host-only cancellation at the observed native Sounds timer/source API.

This isolated fixture supplies the observed UI call frame, not a DSP success
or a replacement native sound operation. Fresh native C-leave provenance is
recorded separately in the device evidence.
"""
import struct

import pytest

from ot715.host_sound_cancel import NativeSoundCancelObserver
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


TCB, STACK_BASE, STACK_SIZE = 0x16E0, 0x03073820, 0x2200
STACK, VIEW, SOURCE = 0x0307595C, 0x0309E484, 0x90A3A319


def native_call(machine, *, caller=0x03D5B881, source=SOURCE):
    machine.tasks[:] = [dict(tcb=TCB, entry=0x03DF07DD, handle=7,
                            stack_base=STACK_BASE, stack_size=STACK_SIZE)]
    machine.w32(0x25D4, TCB)
    machine.w32(TCB+0x18, STACK_BASE)
    machine.w32(TCB+0x1C, STACK_SIZE)
    machine.w32(STACK_BASE, 0x03DF07DD)
    machine.w32(0x030989AC, VIEW)
    machine.write(VIEW+0x88, struct.pack('<HHII', 0x080D, 0, source, 0x03090100))
    machine.w32(STACK, 0x03090100)
    machine.w32(STACK+4, caller)
    machine.cpu.branch(NativeSoundCancelObserver.PC | 1)
    machine.cpu.set_reg(13, STACK)
    machine.cpu.set_reg(14, caller)
    for register, value in enumerate((0x080D, 0, 7, source)):
        machine.cpu.set_reg(register, value)


def preview_descriptor(source=SOURCE, format_id=1):
    return struct.pack('<IBBBBHBB', source, 1, format_id, 0, 2, 0xFFFF, 1, 0)


@pytest.fixture
def observer(guarded):
    machine, guard = guarded
    machine.dsp_mailbox.guard = guard
    native_call(machine)
    guard.melody_stream.descriptor = preview_descriptor()
    # The fixture isolates a naturally completed host clip. Only the host's
    # finishing set is marked; no mailbox/firmware completion is fabricated.
    machine.host_audio.finishing.add('ot715-melody')
    model = NativeSoundCancelObserver(machine)
    yield machine, model
    model.close()


def observe(machine, observer):
    observer.observe(machine.uc, observer.PC, 2, None)


def test_original_idle_preview_cancel_retires_host_only(observer):
    machine, model = observer
    machine.host_audio.finishing.add('unrelated-device')
    before = (machine.time, [machine.cpu.reg(i) for i in range(16)],
              machine.cpu.cpsr, machine.read(VIEW, 0xA0), machine.read(STACK-32, 64),
              machine.dsp_mailbox.snapshot(), machine.ial_tone.snapshot(),
              machine.read(0x03A00000, 0x600000))
    observe(machine, model)
    assert model.observed == model.retired == 1
    assert machine.host_audio.finishing == {'unrelated-device'}
    assert before == (machine.time, [machine.cpu.reg(i) for i in range(16)],
                     machine.cpu.cpsr, machine.read(VIEW, 0xA0), machine.read(STACK-32, 64),
                     machine.dsp_mailbox.snapshot(), machine.ial_tone.snapshot(),
                     machine.read(0x03A00000, 0x600000))
    observe(machine, model)
    assert model.observed == 2 and model.retired == 1


@pytest.mark.parametrize('caller', NativeSoundCancelObserver.CALLERS)
def test_original_preview_rearm_and_exit_callers(observer, caller):
    machine, model = observer
    native_call(machine, caller=caller)
    observe(machine, model)
    assert model.retired == 1


@pytest.mark.parametrize('change', [
    'pc', 'arm', 'task', 'entry', 'stack', 'stack-size', 'caller', 'saved-lr',
    'view', 'timer0', 'timer1', 'category', 'source', 'flags', 'inactive-profile',
    'descriptor', 'wrong-owner', 'no-native-source-cancel',
])
def test_unmatched_native_context_preserves_original_path_and_output(observer, change):
    machine, model = observer
    cpu = machine.cpu
    if change == 'pc': cpu.branch(0x03D5B4C1)
    elif change == 'arm': cpu.branch(model.PC)
    elif change == 'task': machine.w32(0x25D4, TCB+4)
    elif change == 'entry': machine.tasks[0]['entry'] ^= 2
    elif change == 'stack': cpu.set_reg(13, STACK+1)
    elif change == 'stack-size': machine.w32(TCB+0x1C, STACK_SIZE-4)
    elif change == 'caller': cpu.set_reg(14, 0x03D5BC1B)
    elif change == 'saved-lr': machine.w32(STACK+4, 0x03D5BC19)
    elif change == 'view': machine.w32(0x030989AC, 0x03A00000)
    elif change == 'timer0': cpu.set_reg(0, 0)
    elif change == 'timer1': cpu.set_reg(1, 1)
    elif change == 'category': cpu.set_reg(2, 8)
    elif change == 'source': cpu.set_reg(3, SOURCE+1)
    elif change == 'flags': machine.w32(STACK, 0)
    elif change == 'no-native-source-cancel':
        machine.w32(STACK, 0x03090000)
        machine.w32(VIEW+0x90, 0x03090000)
    elif change == 'inactive-profile': machine.factory_fallback.active = False
    elif change == 'descriptor': machine.dsp_mailbox.guard.melody_stream.descriptor = preview_descriptor(SOURCE+1)
    elif change == 'wrong-owner': machine.dsp_mailbox.guard.melody_stream.descriptor = preview_descriptor(format_id=0)
    observe(machine, model)
    assert model.observed == model.retired == 0
    assert machine.host_audio.finishing == {'ot715-melody'}


def test_changed_original_cancel_instructions_never_authorize_host_stop(observer):
    machine, model = observer
    address, expected = model.code[0]
    try:
        machine.write(address, bytes((expected[0] ^ 1,)))
        observe(machine, model)
        assert model.observed == model.retired == 0
        assert machine.host_audio.finishing == {'ot715-melody'}
    finally:
        machine.write(address, expected)


def test_active_output_is_not_stopped_before_native_device_cancellation(observer, monkeypatch):
    machine, model = observer
    machine.host_audio.finishing.clear()
    calls = []
    monkeypatch.setattr(machine.host_audio, 'stop', calls.append)
    observe(machine, model)
    assert model.observed == 1 and model.retired == 0 and not calls


def test_all_admitted_catalogue_seq_and_ial_sources_use_the_same_native_cancel(observer):
    machine, model = observer
    melody, tone = machine.dsp_mailbox.guard.melody_stream, machine.ial_tone
    resources = melody.resources().resources
    counts = {0: 0, 1: 0}
    for resource in resources:
        if resource.filename.endswith('.SEQ'):
            owner, format_id, channel = melody, 1, 'ot715-melody'
        elif resource.filename.endswith('.IAL'):
            owner, format_id, channel = tone, 0, 'ot715-ial-tone'
        else:
            continue
        native_call(machine, source=resource.source)
        melody.descriptor = tone.descriptor = None
        owner.descriptor = preview_descriptor(resource.source, format_id)
        assert owner.admits(owner.descriptor)
        machine.host_audio.finishing.add(channel)
        observed = model.retired
        observe(machine, model)
        assert model.retired == observed+1 and channel not in machine.host_audio.finishing
        counts[format_id] += 1
    assert counts == {0: 10, 1: 24}


def test_closed_observer_owns_no_remaining_hook(observer):
    _, model = observer
    assert model.hook is not None
    model.close()
    assert model.hook is None
    model.close()
