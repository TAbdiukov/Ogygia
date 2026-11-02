"""Optional cold boot proves a real native L4-to-MMI queue transfer.

The test observes the active external-firmware profile. It never supplies queue
payloads, queue/status writes, scheduler actions, keys or DSP measurements.
"""
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import load_profile


def test_real_active_profile_cold_boot_confirms_native_l4_to_mmi_message_exchange():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    profile_path = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'
    profile = load_profile(profile_path)
    machine, gate, confirmed, boundaries = None, None, [], []

    def observe(category, event, **fields):
        if category == 'assertion' and event == 'native_two_task_message_exchange':
            assert fields['passed'] is True
            confirmed.append(dict(fields))
            gate.arm()

    machine = OT208Machine(value, profile, trace=observe)

    def stop_after_native_confirmation(uc, address, size, user):
        gate.disarm()
        boundaries.append(address)
        machine.pending = ('stop', 'native_m3_message_exchange')
        uc.emu_stop()

    # An inert host-only instruction boundary is installed before guest code.
    # Only the observer's actual positive native contract can arm it.
    gate = machine.cpu.native_hooks.pending_code_hook(machine.uc, stop_after_native_confirmation)
    assert not gate.active
    try:
        assert machine.run(5000) == 'native_m3_message_exchange'
        assert confirmed and boundaries and not gate.active
        state = machine.queue_evidence.snapshot()
        counts = state['counts']
        assert state['two_task_message_exchange_confirmed'] is True
        assert state['fifo_anchored'] is True and state['permanent_evidence_gap'] is False
        assert counts['evidence_gaps'] == counts['unsupported_mutations'] == 0
        assert counts['initial_empty_anchors'] >= 1
        assert counts['task_exchanges'] >= 1
        assert counts['matched_payloads'] >= counts['task_exchanges']
        assert counts['send_attempts'] >= counts['send_returns'] >= 1
        assert counts['receive_attempts'] >= counts['receive_returns'] >= 1
        transfer = state['exchanges'][-1]
        assert transfer['kind'] == 'native_two_task_message_exchange'
        assert transfer['sender']['name'] == 'L4' and transfer['receiver']['name'] == 'MMI'
        assert transfer['sender']['tcb'] != transfer['receiver']['tcb']
        assert transfer['words'] == 4 and transfer['queue'] == state['queue']
        assert transfer['send_sequence'] != transfer['receive_sequence']
        assert len(transfer['sha256']) == 64
        assert bytes.fromhex(transfer['sha256'])
        for task in (transfer['sender'], transfer['receiver']):
            assert machine.u32(task['tcb'] + 0x0C) == 0x5441534B
            assert machine.u32(task['tcb'] + 0x5C) == task['entry']
        observed = confirmed[-1]
        for field in ('queue', 'words', 'sha256', 'sender', 'receiver', 'send_sequence', 'receive_sequence'):
            assert observed[field] == transfer[field]
        assert machine.milestones['native_task_dispatch']
        assert machine.milestones['native_two_task_message_exchange']
        assert machine.task_evidence.snapshot()['counts']['confirmed_dispatches'] >= 2
        assert machine.display.frame_count >= 1
        assert state['gui_key_transition'] == 'NOT ESTABLISHED'
        assert machine.device_transaction is None
    finally:
        gate.close()
