"""Nested Source0 mailbox tails with controlled saved-IRQ prerequisites.

Original PUSH, body, counters, ACK/POLL and POP execute. These fragments do
not establish a complete dispatcher entry, boot, or architectural IRQ return.
"""
from copy import deepcopy

import pytest

from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_source0_nested import build_nested_source0, enter_nested
from test_ot756_mailbox_source0_generic import native_to, finish

H30, POLL = 0x16DE2, 0x16BEE


def service(source):
    return dict(kind=source.kind, generation=source._selected_generation(),
                **{k: source.handler[k] for k in ('tcb', 'frame_count', 'frame_number')})


@pytest.mark.parametrize('handler_sp,depth', ((0x3C294, 2), (0x3C244, 3)))
def test_native_nested_counter_poll_and_pop_keep_opaque_callback_lr(
        controlled_library, tmp_path, handler_sp, depth):
    m = build_nested_source0(controlled_library, H30, handler_sp=handler_sp, irq_depth=depth)
    source, mailbox = m.board.source0_timer, m.board.dsp_mailbox
    identity = service(source)
    # Explicit callback residue, as in the retained ordinary-tail fixture.
    # The counter and poll consume the genuine nested frame, not this LR.
    m.cpu.set_reg(14, 0x03CD1FA5)
    assert mailbox.owns_source0_tail(H30, handler_sp-0x20)
    assert not mailbox.owns_source0_tail(H30, 0x3C2C8)
    native_to(m, H30+2)
    assert source.receipt['sp'] == handler_sp-0x20
    assert mailbox.owns_source0_tail_receipt(source.receipt, identity)
    path = tmp_path/'CONTROLLED-nested-opaque-mailbox-tail.ppst'
    before = m.cpu.snapshot(), deepcopy(source.summary()), deepcopy(mailbox.summary())
    save_state(m, path)
    clone = load_state(m, path)
    assert (clone.cpu.snapshot(), clone.board.source0_timer.summary(),
            clone.board.dsp_mailbox.summary()) == before
    source, mailbox = clone.board.source0_timer, clone.board.dsp_mailbox
    native_to(clone, POLL)
    assert mailbox.owns_source0_tail(POLL, handler_sp)
    finish(clone)
    assert source.history[-1]['handler_sp'] == handler_sp
    assert mailbox.owns_source0_tail_receipt(source.receipt, identity)
    native_to(clone, 0x214)
    assert clone.cpu.reg(13) == handler_sp+0x10
    assert (m.cpu.snapshot(), m.board.source0_timer.summary(),
            m.board.dsp_mailbox.summary()) == before


@pytest.mark.parametrize('changed', ('canonical-sp', 'nearby-sp', 'generation', 'time', 'value'))
def test_nested_tail_receipt_stays_bound_to_its_actual_service(controlled_library, changed):
    m = build_nested_source0(controlled_library, H30+2)
    source, mailbox = m.board.source0_timer, m.board.dsp_mailbox
    identity, receipt = service(source), deepcopy(source.receipt)
    assert mailbox.owns_source0_tail_receipt(receipt, identity)
    if changed == 'canonical-sp': receipt['sp'] = 0x3C2C8
    elif changed == 'nearby-sp': receipt['sp'] += 4
    elif changed == 'generation': receipt['generation'] += 1
    elif changed == 'time': receipt['ticks'] = source.handler['first_ticks']-1
    else: receipt['value'] ^= 1
    assert not mailbox.owns_source0_tail_receipt(receipt, identity)


def test_retired_nested_mailbox_receipt_never_reopens_reused_irq_stack(controlled_library, monkeypatch):
    m = build_nested_source0(controlled_library)
    identity = service(m.board.source0_timer)
    finish(m)
    source, mailbox = m.board.source0_timer, m.board.dsp_mailbox
    receipt = deepcopy(source.receipt)
    m.write(0x3BEFC, b'\xA5'*0x400)  # Retired stack may be reused normally.
    read = m.read
    def no_expired_stack(address, size):
        assert not (address < 0x3C2FC and 0x3BEFC < address+size)
        return read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', no_expired_stack)
        assert mailbox.owns_source0_tail_receipt(receipt, identity)
    # A retained ordinary record cannot authorize this nested receipt.
    row = source.history[-1]
    del row['handler_sp']; del row['irq_depth']
    assert not mailbox.owns_source0_tail_receipt(receipt, identity)


def test_original_known_rx_counter_and_final_poll_use_nested_source0_geometry(
        controlled_library, tmp_path):
    from test_ot756_dsp_mailbox_rx import prefix
    m = prefix(controlled_library)
    assert m.board.source0_timer.handler is None
    enter_nested(m)
    m.cpu.set_reg(10, m.u32(m.u32(0x2D30)+0x18))
    native_to(m, H30)
    source, mailbox = m.board.source0_timer, m.board.dsp_mailbox
    identity = service(source)
    assert mailbox.rx_phase == 'acknowledged'
    assert mailbox.owns_source0_tail(H30, 0x3C274)
    assert not mailbox.owns_source0_tail(H30, 0x3C2C8)
    native_to(m, H30+2)
    assert mailbox.owns_source0_tail_receipt(source.receipt, identity)
    path = tmp_path/'CONTROLLED-nested-known-rx-tail.ppst'
    before = m.cpu.snapshot(), deepcopy(source.summary()), deepcopy(mailbox.summary())
    save_state(m, path); clone = load_state(m, path)
    assert (clone.cpu.snapshot(), clone.board.source0_timer.summary(),
            clone.board.dsp_mailbox.summary()) == before
    native_to(clone, POLL+2)
    source, mailbox = clone.board.source0_timer, clone.board.dsp_mailbox
    assert source.phase == 'idle' and mailbox.rx_serviced == 1
    assert mailbox.owns_source0_tail_receipt(source.receipt, identity)
    native_to(clone, 0x214)
    assert clone.cpu.reg(13) == 0x3C2A4
