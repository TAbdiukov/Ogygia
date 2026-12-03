"""Disabled observation and explicit Board/IRQ transport for the stop candidate.

Synthetic routing fixtures do not establish eligibility or authorize live input.
The provider's separate tests establish its finite native-state guards.
"""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from ot208.interrupts import InterruptController
from ot208.machine import OT208Machine
from ot208.virtual_wt_stop_service import VirtualWTStopService
from phoneemu.errors import Trap
from tests.test_ot208_receive_policy_machine import create_machine


def strict_stop_machine(create_machine):
    base = create_machine()
    return OT208Machine(base.firmware.path, replace(base.profile, wt_stop_policy='strict',
        keytone_start_policy='strict', second_wt_stop_policy='strict',
        second_keytone_start_policy='strict', third_wt_stop_policy='strict',
        keytone_cycle_policy='strict'))


def test_explicit_strict_constructor_installs_only_disabled_continuous_stop_observation(create_machine):
    m = strict_stop_machine(create_machine)
    owner = m.virtual_wt_stop_service
    assert isinstance(owner, VirtualWTStopService) and owner.enabled is False
    assert m.profile.wt_stop_policy == 'strict'
    before = owner.snapshot(), m.interrupts.snapshot()
    m.advance_timed_devices_once()
    assert owner.snapshot() == before[0] and m.interrupts.snapshot() == before[1]
    assert owner.next_deadline() is None
    assert len(m._wt_stop_code_hooks) == len(owner.hook_pcs)


def test_selected_constructor_does_not_invent_a_stop_request_or_irq(create_machine):
    m = create_machine()
    selected = OT208Machine(m.firmware.path,
        replace(m.profile, wt_stop_policy='virtual-first-stop'))
    owner = selected.virtual_wt_stop_service
    assert owner.enabled is True
    before = selected.interrupts.snapshot()
    selected.advance_timed_devices_once()
    assert owner.snapshot()['recorded_native_stop_requests'] == 0
    assert owner.snapshot()['issued_notifications'] == 0
    assert owner.next_deadline() is None and selected.interrupts.snapshot() == before


def test_synthetic_routing_checks_new_owner_before_spent_initial_reply(create_machine):
    m = create_machine()
    calls = []
    def read(address, width, **context):
        calls.append((address, width, context))
        return 2
    def old_read(*args, **kwargs):
        raise AssertionError('the spent initial-reply owner must not consume a new policy input')
    m.virtual_wt_stop_service = SimpleNamespace(read_override=read, snapshot=lambda: {})
    m.virtual_initial_playback_ack = SimpleNamespace(read_override=old_read)
    m.cpu.branch(0x080DCBB7)
    assert m.board.read(0x5800041C, 2) == 2
    assert calls == [(0x5800041C, 2, dict(pc=0x080DCBB6, sp=m.cpu.reg(13)))]


def test_disabled_routing_retains_initial_owner_diagnostic(create_machine):
    m = strict_stop_machine(create_machine)
    m.cpu.branch(0x080DCBB7)
    before = m.virtual_wt_stop_service.snapshot()
    with pytest.raises(Trap):
        m.board.read(0x5800041C, 2)
    assert m.virtual_wt_stop_service.snapshot() == before


@pytest.mark.parametrize('pc', [0x081880E6, 0x08188112])
def test_selected_stop_service_delegates_startup_control_to_its_initial_owner(create_machine, pc):
    base = create_machine()
    m = OT208Machine(base.firmware.path,
        replace(base.profile, wt_stop_policy='virtual-first-stop'))
    calls = []
    def initial_read(address, width, **context):
        calls.append((address, width, context))
        return 1  # Synthetic transport fixture, not recovered device data.
    m.virtual_initial_playback_ack = SimpleNamespace(read_override=initial_read, snapshot=lambda: {})
    m.cpu.branch(pc | 1)
    assert m.board.read(0x5800041C, 2) == 1
    assert calls == [(0x5800041C, 2, dict(pc=pc, sp=m.cpu.reg(13)))]
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications'] == 0


def test_virtual_irq_uses_native_mapping_and_preserves_native_masks():
    calls = []
    m = SimpleNamespace(profile=SimpleNamespace(interrupts=True),
        interrupts=InterruptController(), native_irq_line=lambda source: 12 if source == 31 else None,
        request_deadline_reschedule=lambda: calls.append('reschedule'),
        trace=lambda *args, **kwargs: calls.append((args, kwargs)))
    before = m.interrupts.mask, m.interrupts.mode
    OT208Machine.publish_wt_stop_irq(m)
    assert m.interrupts.pending == 1 << 12
    assert (m.interrupts.mask, m.interrupts.mode) == before
    assert not m.interrupts.can_deliver and calls[0] == 'reschedule'
    assert calls[1][1]['logical_source'] == 31 and calls[1][1]['hardware_line'] == 12
    with pytest.raises(Trap, match='existing DSP interrupt'):
        OT208Machine.publish_wt_stop_irq(m)


@pytest.mark.parametrize('interrupts,line', [(False, 31), (True, None)])
def test_virtual_irq_requires_enabled_delivery_and_installed_native_mapping(interrupts, line):
    controller = InterruptController()
    before = controller.snapshot()
    m = SimpleNamespace(profile=SimpleNamespace(interrupts=interrupts),
        interrupts=controller, native_irq_line=lambda source: line)
    with pytest.raises(Trap, match='installed DSP interrupt map'):
        OT208Machine.publish_wt_stop_irq(m)
    assert controller.snapshot() == before
