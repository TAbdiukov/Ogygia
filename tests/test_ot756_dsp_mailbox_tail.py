"""Controlled original source0 tail after separately controlled mailbox fragments.

The source0/task/ring inputs and native default callback choice are controlled
prerequisites, not a reset or registered application callback claim. Original
callback initialization, native deferred publication, H30, poll and POP execute.
IRQ19 is explicitly masked, preserving its cause without forcing its handler.
"""
from copy import deepcopy

import pytest

from phoneemu.savestates import load_state, save_state
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_dsp_mailbox import (seed, tx_done, start, box, protected,
    STACK, SIZE, BODY_SP, HEADER, WINDOW, CONTROL, PACKET)
from test_ot756_flash_execute import until

FIRST_POLL, POST_POLL, RETURN = 0x16BEE, 0x16BF0, 0x214
CALLBACKS, ACTIVE_QUEUE, QUEUE_BUFFER = 0x031667B0, 0x03166AD0, 0x031667C8
SOURCE19 = 1 << 19


def native_tail(m, *, prepared=False):
    seed(m, prepared=prepared); tx_done(m)
    # These are independent original initializer fragments. Their ancestry is
    # synthetic; neither supplies a callback result or deferred-queue record.
    sp = STACK+SIZE-0x20
    start(m, 0x03B46746, sp, 0x16DB3, ((0, 0),))
    until(m, 0x16DB2, budget=20, quantum=1000)
    assert m.u32(CALLBACKS+0xC) == 0x03B46805
    start(m, 0x03B76B54, sp, 0x16DB3)
    until(m, 0x16DB2, budget=20, quantum=1000)
    assert m.u32(ACTIVE_QUEUE) == QUEUE_BUFFER
    assert m.read(QUEUE_BUFFER, 1) == b'\0'
    m.board.interrupts.mask |= SOURCE19  # Cause remains native; no nested fixture.
    # Readback through the entire original tail is one native fragment. The
    # observed VM work-result1 selects the original default callback here.
    start(m, 0x03B72070, BODY_SP, 0x16DB7, ((4, 1), (5, 0), (7, 0)))
    return m


@pytest.mark.parametrize('changed', ('r8', 'body-port', 'gate'))
def test_published_request_does_not_authorize_a_foreign_deferred_return(controlled_library, changed):
    m = native_tail(controlled_library)
    until(m, 0x16DE2, budget=30, quantum=1000)
    assert box(m).owns_source0_tail(0x16DE2, BODY_SP) is True
    if changed == 'r8': m.cpu.set_reg(8, 0x3C300)
    elif changed == 'body-port': m.w32(BODY_SP+0xC, 0x06004004)
    elif changed == 'gate': m.board.interrupts.depth = 1
    elif changed == 'queue': m.w32(QUEUE_BUFFER+8, 0x1576F)
    elif changed == 'cause': m.board.interrupts.causes &= ~SOURCE19
    else: m.memory.write_code(0x03B76B1C, b'\0\0')
    before = protected(m), deepcopy(m.board.source0_timer.summary())
    assert box(m).owns_source0_tail(0x16DE2, BODY_SP) is False
    with pytest.raises(Trap): m.board.read(0x06006030, 2)
    assert (protected(m), m.board.source0_timer.summary()) == before


@pytest.mark.parametrize('r10', (0, 0xDEADBEEF), ids=('zero', 'opaque'))
def test_published_native_counter_tail_preserves_inherited_r10(controlled_library, r10):
    m = native_tail(controlled_library)
    until(m, 0x16DE2, budget=30, quantum=1000)
    m.cpu.set_reg(10, r10)
    before = protected(m), deepcopy(m.board.source0_timer.summary())
    assert box(m).owns_source0_tail(0x16DE2, BODY_SP)
    assert (protected(m), m.board.source0_timer.summary()) == before
    source = m.board.source0_timer
    assert source.kind == 'deadline18'
    value = source.handler['frame_number']//1326
    context = m.context()
    expected = deepcopy(before[1])
    assert expected['inputs']['last30'] is False
    expected['inputs']['last30'] = True
    expected['receipt'] = dict(kind='deadline18', generation=source.counter_generation,
        pc=context['pc'], sp=context['sp'], lr=context['lr'], register=0, value=value,
        ticks=source.last_ticks, epoch=source.last_epoch)
    assert m.board.read(0x06006030, 2) == value
    assert protected(m) == before[0]
    assert m.board.source0_timer.summary() == expected
    assert m.cpu.reg(10) == r10


@pytest.mark.parametrize('changed',('queue','cause','code','callback-lr'))
def test_owned_counter_read_does_not_authorize_or_depend_on_deferred_work(controlled_library,changed):
    m=native_tail(controlled_library);until(m,0x16DE2,budget=30,quantum=1000)
    if changed=='queue':m.w32(QUEUE_BUFFER+8,0x1576F)
    elif changed=='cause':m.board.interrupts.causes &= ~SOURCE19
    elif changed=='code':m.memory.write_code(0x03B76B1C,b'\0\0')
    else:m.cpu.set_reg(14,0x03CD1FA5)
    cpu=m.cpu.snapshot();queue=m.read(QUEUE_BUFFER,16);causes=m.board.interrupts.causes
    assert box(m).owns_source0_tail(0x16DE2,BODY_SP)
    assert m.board.read(0x06006030,2)==m.board.source0_timer.handler['frame_number']//1326
    assert (m.cpu.snapshot(),m.read(QUEUE_BUFFER,16),m.board.interrupts.causes)==(cpu,queue,causes)


@pytest.mark.parametrize('boundary',(0x16DE4,FIRST_POLL,POST_POLL))
def test_callback_link_register_is_opaque_across_native_counter_poll_and_restore(controlled_library,tmp_path,boundary):
    m=native_tail(controlled_library);until(m,0x16DE2,budget=30,quantum=1000)
    # Controlled callback residue; the native continuation and real counter
    # LDRH/POLL/return execute. No callback or boot execution is claimed here.
    m.cpu.set_reg(14,0x03CD1FA5)
    until(m,boundary,budget=30,quantum=1000)
    before=protected(m),deepcopy(m.board.source0_timer.summary())
    path=tmp_path/'CONTROLLED-opaque-callback-lr.ppst';save_state(m,path)
    restored=load_state(m,path)
    assert (protected(restored),restored.board.source0_timer.summary())==before
    until(restored,RETURN,budget=30,quantum=1000)
    assert restored.board.source0_timer.phase=='idle'


@pytest.mark.parametrize('changed',('time-before','time-after','value','sp','register','lr-width'))
def test_counter_tail_receipt_remains_bound_to_actual_service(controlled_library,changed):
    m=native_tail(controlled_library);until(m,0x16DE4,budget=30,quantum=1000)
    s=m.board.source0_timer;r=deepcopy(s.receipt)
    service=dict(kind=s.kind,generation=s._selected_generation(),**{k:s.handler[k] for k in ('tcb','frame_count','frame_number')})
    assert box(m).owns_source0_tail_receipt(r,service)
    if changed=='time-before':r['ticks']=s.handler['first_ticks']-1
    elif changed=='time-after':r['epoch']=s.last_epoch+1
    elif changed=='value':r['value']^=1
    elif changed=='sp':r['sp']+=4
    elif changed=='register':r['register']=1
    else:r['lr']=0x100000001
    assert not box(m).owns_source0_tail_receipt(r,service)


@pytest.mark.parametrize('boundary', (0x16DE2, FIRST_POLL, POST_POLL))
def test_original_post_publish_deferred_request_tail_and_irq_callback_return(
        controlled_library, tmp_path, boundary):
    m = native_tail(controlled_library)
    until(m, boundary, budget=30, quantum=1000)
    assert m.cpu.reg(14) == 0x03B76B43  # Native gate BL, not restored by POPpc.
    assert m.board.interrupts.depth == 0
    assert m.board.interrupts.causes & SOURCE19
    assert m.board.interrupts.mask & SOURCE19
    assert m.read(QUEUE_BUFFER, 1) == b'\1'
    assert m.read(QUEUE_BUFFER+4, 1) == b'\0'  # Native record kind0.
    assert m.u32(QUEUE_BUFFER+8) == 0x1576D
    assert m.u32(QUEUE_BUFFER+0xC) == 0
    assert (box(m).published, box(m).header, box(m).control) == (1, 0x400, 0x101)
    assert box(m).summary()['completed'] == box(m).summary()['replies'] == 0
    assert (m.board.source0_timer.inputs is None) == (boundary == POST_POLL)
    if boundary != POST_POLL:
        assert m.board.source0_timer.inputs['last30'] is (boundary == FIRST_POLL)
        assert m.board.deadline_timer.due is not None
    else:
        assert m.cpu.reg(0) == 0x8000 and m.board.deadline_timer.due is None
    before = protected(m), deepcopy(m.board.source0_timer.summary())
    path = tmp_path/'CONTROLLED-native-mailbox-tail.ppst'
    save_state(m, path); restored = load_state(m, path)
    assert restored is not m
    assert (protected(restored), restored.board.source0_timer.summary()) == before
    until(restored, RETURN, budget=20, quantum=1000)
    assert restored.cpu.reg(13) == 0x3C2F8
    assert restored.board.source0_timer.phase == 'idle'
    assert restored.board.deadline_timer.due is None
    assert restored.board.source0_timer.history[-1]['status_final'] == 0x8000
    assert restored.board.interrupts.causes & SOURCE19
    assert restored.read(QUEUE_BUFFER, 1) == b'\1'  # Still deferred, never invoked here.
    assert restored.read(0x2D35, 1) == b'\1'  # Common IRQ epilogue is not claimed.
    assert (protected(m), m.board.source0_timer.summary()) == before
