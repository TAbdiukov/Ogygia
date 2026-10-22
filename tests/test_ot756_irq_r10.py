"""Opaque inherited R10 survives controlled native IRQ service fragments.

Frames, task metadata and helper-entry contexts are controlled prerequisites.
Original PUSH/status/body/POLL/POP or deadline-collector instructions execute;
Source1 application housekeeping and ARM exception unwind are not claimed.
"""
import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_frame_clock import seed as seed1, due as due1, handler as handler1
from test_ot756_source1_nested import (
    ACTUAL_H as H1, FIRST as FIRST1, POLL as POLL1, enter_nested as enter1,
    post_housekeeping, finish as finish1, native_pop, protected as protected1,
)
from test_ot756_source0_nested import (
    ACTUAL_H as H0, FIRST as FIRST0, POLL as POLL0, enter_nested as enter0,
    protected as protected0,
)
from test_ot756_mailbox_source0_generic import seed as seed0, request, native_to, finish as finish0
from test_ot756_source0_body_activity import activity, protected as collector_state
from test_ot756_source0_timer import original_entry
from test_ot756_deadline18_active import due as deadline_due
from test_ot756_frame_poll_yield import pair, native_run, guest_state, assert_actual_card_watermark
from test_ot756_flash_execute import until


VALUES = (0, 0xDEADBEEF)


def source1(m, value, boundary):
    seed1(m); due1(m); handler1(m)
    enter1(m, r10=value)  # Input is declared before the original native PUSH.
    m.cpu.run(1)
    assert m.cpu.reg(15) == FIRST1+2 and m.cpu.reg(1) == 1
    if boundary == POLL1: post_housekeeping(m)
    else: assert boundary == FIRST1+2
    assert m.cpu.reg(10) == value
    return m


def source0(m, value, boundary):
    seed0(m); request(m); enter0(m)
    m.cpu.set_reg(10, value)  # Original PUSH has not executed yet.
    native_to(m, boundary)
    assert m.cpu.reg(10) == value
    return m


def saved_frames(m, h):
    root = m.u32(0x3C3F8)
    return root, m.read(root, 0x34), m.read(h, 0x44)


@pytest.mark.parametrize('value', VALUES)
@pytest.mark.parametrize('boundary', (FIRST1+2, POLL1))
def test_source1_original_status_archive_and_pop_preserve_inherited_r10(
        controlled_library, tmp_path, value, boundary):
    m = source1(controlled_library, value, boundary)
    before = guest_state(m); frames = saved_frames(m, H1)
    path = tmp_path/'CONTROLLED-source1-opaque-r10.ppst'
    save_state(m, path); r = load_state(m, path)
    assert r is not m and guest_state(r) == guest_state(m) == before
    if boundary == FIRST1+2: post_housekeeping(r)
    finish1(r); native_pop(r)
    assert r.cpu.reg(10) == value and r.cpu.reg(13) == H1+0x10
    assert saved_frames(r, H1) == frames and guest_state(m) == before


@pytest.mark.parametrize('value', VALUES)
@pytest.mark.parametrize('boundary', (FIRST0+2, POLL0))
def test_source0_original_empty_tx_body_archive_and_pop_preserve_inherited_r10(
        controlled_library, tmp_path, value, boundary):
    m = source0(controlled_library, value, boundary)
    before = guest_state(m); frames = saved_frames(m, H0)
    path = tmp_path/'CONTROLLED-source0-opaque-r10.ppst'
    save_state(m, path); r = load_state(m, path)
    assert r is not m and guest_state(r) == guest_state(m) == before
    if boundary != POLL0: native_to(r, POLL0)
    finish0(r); native_to(r, 0x214)
    assert r.cpu.reg(10) == value and r.cpu.reg(13) == H0+0x10
    assert saved_frames(r, H0) == frames and guest_state(m) == before


@pytest.mark.parametrize('value', VALUES)
@pytest.mark.parametrize('boundary', (0x1762E, 0x17630))
def test_source0_original_deadline_collector_preserves_r10_through_replacement(
        controlled_library, tmp_path, value, boundary):
    m = deadline_due(controlled_library)
    activity(m, (1, 0, 0)); original_entry(m); m.cpu.set_reg(10, value)
    until(m, boundary, budget=20, quantum=1000)
    assert m.cpu.reg(10) == value
    before = collector_state(m)
    path = tmp_path/'CONTROLLED-collector-opaque-r10.ppst'
    save_state(m, path); r = load_state(m, path)
    assert r is not m and collector_state(r) == collector_state(m) == before
    until(r, 0x16D0A, budget=20, quantum=1000)
    assert r.cpu.reg(10) == value
    assert r.board.deadline_timer.active is None and r.board.deadline_timer.due is not None
    assert collector_state(m) == before


@pytest.mark.parametrize('service', ('source1', 'source0'))
@pytest.mark.parametrize('changed', ('push', 'root-frame'))
def test_zero_r10_does_not_bypass_captured_frame_lifetime(controlled_library, service, changed):
    if service == 'source1':
        m = source1(controlled_library, 0, POLL1); h = H1
        protected, address = protected1, 0x06004010
    else:
        m = source0(controlled_library, 0, POLL0); h = H0
        protected, address = protected0, 0x0600400C
    target = h if changed == 'push' else m.u32(0x3C3F8)+8
    m.w32(target, m.u32(target)^1)
    before = protected(m)
    with pytest.raises(Trap): m.board.read(address, 2)
    assert protected(m) == before and m.cpu.reg(10) == 0


@pytest.mark.parametrize('value', VALUES)
def test_opaque_r10_busy_poll_yield_matches_native_cycles_and_final_return(
        controlled_library, tmp_path, monkeypatch, value):
    m = seed1(controlled_library)
    a, b = pair(m, tmp_path)
    for item in (a, b): item.cpu.set_reg(10, value)
    assert native_run(a, monkeypatch, 7) == b.run(1, quantum=7) == 'budget_exhausted'
    assert_actual_card_watermark(a); assert_actual_card_watermark(b)
    assert guest_state(a) == guest_state(b)
    for item in (a, b): until(item, 0x218, budget=20, quantum=1000)
    assert guest_state(a) == guest_state(b)
    assert a.cpu.reg(10) == b.cpu.reg(10) == value
    assert a.board.frame_clock.serviced == b.board.frame_clock.serviced == 1
