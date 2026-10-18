"""Controlled wire fixtures; neither reset nor physical SIM evidence.

Synthetic task/descriptor ancestry is explicit. The fourteen-plus-two negative
protocols and four material protocols are genuinely retired, then the original
E0 wrappers/receiver and its stores/count return/cleanup execute. No task return,
reply output byte, native flag or callback result is supplied by the host.
"""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import serial_query_reply as query_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_serial_rx_error import e0  # noqa:F401
from test_ot756_serial_f0_error import f0  # noqa:F401
from test_ot756_serial_ea_error import ea  # noqa:F401
from test_ot756_queued_query import queued_query  # noqa:F401
from test_ot756_serial_task1008_tail import prefix, enter, finish as negative_finish
from test_ot756_serial_material_reply import seed as material_seed
from test_ot756_serial_material_passes import all_units
from test_ot756_flash_execute import until

BASE, TABLE, STACK, SIZE, TCB = 0x06009800, 0x03168314, 0x0314C524, 0x3E8, 0x1EFC
FIRST_SP = STACK+SIZE-0xC0


def endpoint(m): return m.board.serial.query_reply
def architecture(m): return export_context(m.cpu.save(), m.cpu)


def seed(m, status=0):
    prefix(m)
    material_seed(m)
    all_units(m)
    assert m.board.serial.material_reply.calls == 4
    assert m.board.serial.receive_error.cleanup_count == 16
    m.profile = replace(m.profile, virtual_task_query_status=status)
    return m


def protected(m):
    return (architecture(m), m.read(STACK, SIZE), m.read(TABLE, 0x2C),
        deepcopy(m.board.serial.summary()), deepcopy(endpoint(m).receipt),
        m.board.interrupts.snapshot(), m.board.requested_clock_mask, m.device_transaction)


def finish(m, ordinal):
    until(m, 0x03B499F6 if ordinal == 0 else 0x03B4A260, budget=150, quantum=1000)
    assert m.cpu.reg(0) == 1
    assert endpoint(m).calls == ordinal+1 and endpoint(m).phase == 'idle'
    assert endpoint(m).owner is endpoint(m).pending is None
    assert endpoint(m).tx_bytes == endpoint(m).rx_bytes == []
    assert m.board.serial.receive_error.cleanup_count == 16
    m.board.serial.validate_state()


@pytest.mark.parametrize('status', (0, 0x40, 0x80, 0xC0))
def test_original_wrappers_store_the_two_independent_reply_bits(queued_query, status, monkeypatch):
    m = seed(queued_query, status)
    for ordinal, bit in ((0, 7), (1, 6)):
        sp = enter(m, ordinal)
        neighbor = m.read(sp+0x51, 3)
        read = m.read
        def bounded(address, size):
            assert not (address < sp+0x42 and sp+0x41 < address+size), 'future reply scratch read by owner'
            if ordinal:
                assert not (address < sp+0x51 and sp+0x50 < address+size), 'second output read before native store'
            return read(address, size)
        with monkeypatch.context() as patch:
            patch.setattr(m, 'read', bounded)
            finish(m, ordinal)
        assert m.read(sp+0x41, 1) == bytes((status,))
        assert m.read(sp+0x50, 1) == bytes(((status >> bit) & 1,))
        assert m.read(sp+0x51, 3) == neighbor
    q = endpoint(m)
    assert [r['ordinal'] for r in q.history] == [0, 1]
    assert [r['reply'] for r in q.history] == [status, status]
    assert [r['request'] for r in q.history] == [0xE0, 0xE0]
    assert all(r['started_ticks'] < r['completed_ticks'] <= r['cleanup_ticks'] for r in q.history)


def test_original_outer_executes_both_queries_ram_clear_callbacks_and_skips_error_logs(queued_query):
    m = seed(queued_query)
    sp = enter(m)
    # The outer ancestry above A24A is synthetic. A24A itself reconstructs its
    # PUSH, B499EC's PUSH/MOV0 and both original query frames without CPU repair.
    m.w32(0x031680BC, 0xFFFF0000)
    for r, v in ((13, sp+0x70), (14, 0x03B47757)):
        m.cpu.set_reg(r, v)
    m.cpu.branch(0x03B4A24B)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    until(m, 0x03B4A280, budget=250, quantum=1000)
    assert endpoint(m).calls == 2 and endpoint(m).phase == 'idle'
    # The second request reuses the first predicate's expired byte at SP+50.
    # Its first predicate is instead proved by the native RAM bit20 clear.
    assert m.read(sp+0x60, 1) == b'\0'
    assert m.read(0x031680BE, 2) == b'\xDF\xFF'  # Native BIC of RAM bit20h.
    assert m.u32(0x03168258) == 0x03B499D5
    assert m.u32(0x0316824C) == 0x03B4A4B1
    assert m.board.error_log_timestamp.calls == 0
    assert m.board.serial.receive_error.cleanup_count == 16


def test_unrelated_fixture_global_neither_authorizes_nor_changes_the_native_queries(queued_query, monkeypatch):
    m = seed(queued_query)
    unrelated, sentinel = 0x0315F4E0, 0xDEADC0DE
    for ordinal in (0, 1):
        enter(m, ordinal)
        until(m, 0x1632A, budget=150, quantum=1000)
        # This field was inherited from a synthetic negative-query fixture.
        # Original A5AA consumes HANDLE at03168244, not this unrelated cell.
        m.w32(unrelated, sentinel)
        read = m.read
        def bounded(address, size):
            assert not (address < unrelated+4 and unrelated < address+size), 'unowned fixture global read'
            return read(address, size)
        with monkeypatch.context() as patch:
            patch.setattr(m, 'read', bounded)
            finish(m, ordinal)
        assert m.u32(unrelated) == sentinel
    assert endpoint(m).calls == 2


@pytest.mark.parametrize('ordinal,boundary', ((0, 0x16378), (0, 0x163D0),
    (0, 0x163D2), (1, 0x163F0)))
def test_actual_queue_rx_and_cleanup_archives_resume_returned_replacement(queued_query, tmp_path,
        ordinal, boundary):
    m = seed(queued_query, 0xC0)
    if ordinal:
        enter(m)
        finish(m, 0)
    sp = enter(m, ordinal)
    if boundary == 0x163D2:
        until(m, 0x163D0, budget=150, quantum=1000)
        before_native_store = m.read(sp+0x41, 1)
        assert before_native_store != b'\xC0'
    until(m, boundary, budget=150, quantum=1000)
    if boundary == 0x16378:
        assert endpoint(m).phase == 'queue' and endpoint(m).tx_bytes == [0xE0, 0]
    elif boundary == 0x163D0:
        assert endpoint(m).rx_bytes == [0xC0]
    elif boundary == 0x163D2:
        assert m.cpu.reg(2) == 0xC0 and endpoint(m).rx_bytes == []
        assert m.read(sp+0x41, 1) == before_native_store  # STRB has not yet run.
    else:
        assert endpoint(m).calls == 2 and endpoint(m).phase == 'idle'
    old = m
    before = protected(old)
    path = tmp_path/'CONTROLLED-positive-query.ppst'
    save_state(old, path)
    m = load_state(old, path)
    assert m is not old and protected(m) == before
    assert endpoint(m).transport is m.board.serial
    finish(m, ordinal)
    assert m.read(sp+0x41, 1) == b'\xC0'  # Original STRB retired after restoration.
    assert m.read(sp+0x50, 1) == b'\1'
    assert protected(old) == before


def test_component_completion_requires_positive_transport_epoch_and_never_writes_guest_output(queued_query):
    m = seed(queued_query)
    sp = enter(m)
    until(m, 0x16378, budget=150, quantum=1000)
    before = m.read(sp, 0xB8), m.read(TABLE, 0x2C), architecture(m)
    # Component-only host callback; deliberately not a serializable retired STRH.
    m.board.serial.write(BASE, 2, 1)
    assert endpoint(m).phase == 'busy'
    m.board.serial.advance(0)
    assert endpoint(m).phase == 'busy' and endpoint(m).rx_bytes == []
    m.board.serial.advance(1)
    assert endpoint(m).phase == 'complete' and endpoint(m).rx_bytes == [None, 0]
    assert (m.read(sp, 0xB8), m.read(TABLE, 0x2C), architecture(m)) == before
    path_receipt = deepcopy(endpoint(m).receipt)
    with pytest.raises(ValueError):
        endpoint(m).validate_state()
    assert endpoint(m).receipt == path_receipt


@pytest.mark.parametrize('changed', ('caller', 'clock', 'width', 'foreign-lease', 'task'))
def test_wrong_context_rejects_before_any_query_mutation(queued_query, changed):
    m = seed(queued_query)
    sp = enter(m)
    until(m, 0x1632A, budget=150, quantum=1000)
    if changed == 'caller': m.w32(sp+0x5C, 0x03B4A253)
    elif changed == 'clock': m.board.requested_clock_mask = 0
    elif changed == 'foreign-lease': m.device_transaction = (object(), BASE, BASE+2)
    elif changed == 'task': m.w32(TCB+0x1C, SIZE+4)
    before = protected(m)
    with pytest.raises(Trap):
        endpoint(m).write(BASE, 1 if changed == 'width' else 2, 0)
    assert protected(m) == before


def test_default_none_still_executes_the_existing_negative_route(queued_query):
    m = seed(queued_query, None)
    enter(m)
    negative_finish(m, 0)
    assert endpoint(m).calls == 0 and endpoint(m).phase == 'idle'
    assert m.board.serial.receive_error.cleanup_count == 17


def test_active_source_change_rejects_before_response_or_query_clock_commit(queued_query):
    m = seed(queued_query)
    sp = enter(m)
    until(m, 0x16378, budget=150, quantum=1000)
    m.board.serial.write(BASE, 2, 1)
    m.write(sp+0x40, b'\xF0')
    before = architecture(m), m.read(STACK, SIZE), deepcopy(endpoint(m).summary()), deepcopy(endpoint(m).receipt)
    # Transport time advances normally; failed owner validation cannot publish
    # query data or claim that its own last-observed epoch was consumed.
    with pytest.raises(Trap): m.board.serial.advance(1)
    assert (architecture(m), m.read(STACK, SIZE), endpoint(m).summary(), endpoint(m).receipt) == before


def test_retired_queries_never_reopen_task_stack_and_typed_history_is_required(queued_query, monkeypatch):
    m = seed(queued_query)
    enter(m)
    finish(m, 0)
    enter(m, 1)
    finish(m, 1)
    read = m.read
    def bounded(address, size):
        assert not (address < STACK+SIZE and STACK < address+size), 'expired task stack read'
        assert not (address < TCB+0x40 and TCB < address+size), 'expired TCB read'
        return read(address, size)
    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', bounded)
        endpoint(m).validate_state()
    endpoint(m).history[-1]['sequence'] = True
    with pytest.raises(ValueError): endpoint(m).validate_state()


def test_third_original_query_is_rejected_without_mutating_retired_records(queued_query):
    m = seed(queued_query)
    enter(m)
    finish(m, 0)
    enter(m, 1)
    finish(m, 1)
    enter(m)
    until(m, 0x1632A, budget=150, quantum=1000)
    before = protected(m)
    with pytest.raises(Trap): m.board.serial.write(BASE, 2, 0)
    assert protected(m) == before
    assert endpoint(m).calls == 2 and m.board.serial.receive_error.cleanup_count == 16


def test_incompatible_query_policy_rejects_before_replacement_construction(queued_query, tmp_path, monkeypatch):
    m = seed(queued_query)
    path = tmp_path/'CONTROLLED-incompatible-query.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(query_module, 'POLICY', 'CONTROLLED-incompatible-query-policy')
        save_state(m, path)
    before = protected(m)
    def forbidden(*args, **kwargs): pytest.fail('incompatible policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    with pytest.raises(ValueError): load_state(m, path)
    assert protected(m) == before
