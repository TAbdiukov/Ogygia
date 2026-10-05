"""Causal evidence observes starts/waits without changing their producers."""
import json
from types import SimpleNamespace

import pytest

from ot715.causal_audit import CausalAudit


class Machine:
    def __init__(self):
        self.time = self.quanta = 0
        self.cpu = SimpleNamespace(reg=lambda n: 0, cpsr=0xD3)
        self.irq = SimpleNamespace(gate_depth=2)
        self.frame_timer = SimpleNamespace(frame_pending=True)
        self.pending = ('device_wait', {'source': 'dsp_snapshot', 'due': 1})
        self._board_tick_debt = 100
        self.dsp = SimpleNamespace(ticks=0, frame_due=1, power_due=None, aux_power_due=None)
        self.dsp_mailbox = None
        self.serial = SimpleNamespace(ticks=0, due=None,
                                      endpoint=SimpleNamespace(ticks=0, adc_due=None))
        self.aux_serial = SimpleNamespace(ticks=0, tx_due=None, rx_due=None)
        self.flash = SimpleNamespace(time=0, pending=None)
        self.calls = []
    def _advance_devices(self, ui):
        self.calls.append(ui)


def test_audit_delegates_once_and_does_not_supply_progress_or_read_mmio(tmp_path):
    audit = CausalAudit(tmp_path / 'causal.jsonl', clock_ns=lambda: 123)
    machine = Machine()
    audit.bind(machine)
    audit('dsp', 'frame_request', due=1, pc=0x5446)
    machine._advance_devices('host-ui')
    report = audit.snapshot()
    assert machine.calls == ['host-ui'] and machine.time == machine.dsp.ticks == 0
    assert machine.pending == ('device_wait', {'source': 'dsp_snapshot', 'due': 1})
    assert machine.irq.gate_depth == 2 and machine.frame_timer.frame_pending
    assert report['slice_kinds'] == {'device_wait': 1}
    assert report['blocked_examples'][0]['deadlines'] == {'dsp/frame_due': {'due': 1, 'now': 0}}
    audit.close()
    assert '_advance_devices' not in vars(machine)
    row = json.loads((tmp_path / 'causal.jsonl').read_text())
    assert row['pc'] == 0x5446 and row['guest_ticks'] == 0 and row['gate'] == 2


def test_audit_keeps_complete_counts_and_bounded_samples(tmp_path):
    audit = CausalAudit(tmp_path / 'causal.jsonl')
    for i in range(3000):
        audit('irq', 'pending_set', source=21)
    report = audit.snapshot()
    assert report['event_counts'] == [dict(category='irq', event='pending_set',
                                          source=21, address=None, count=3000)]
    assert report['events_written'] == 34
    assert len(report['last_events']) <= 64
    assert 'mmio' not in audit.categories and 'irq' not in audit.categories
    audit.close()


def test_audit_preserves_existing_host_override_and_other_observers(tmp_path):
    machine = Machine()
    custom = lambda ui: machine.calls.append(('custom', ui))
    machine._advance_devices = custom
    audit = CausalAudit(tmp_path / 'causal.jsonl')
    audit.bind(machine)
    machine._advance_devices(None)
    assert machine.calls == [('custom', None)]
    audit.close()
    assert machine._advance_devices is custom


@pytest.mark.parametrize('time,quanta,pc', [(1, 0, 0), (0, 1, 0), (0, 0, 4)])
def test_audit_requires_fresh_reset_and_closes_constructor_only_output(tmp_path, time, quanta, pc):
    audit = CausalAudit(tmp_path / 'causal.jsonl')
    machine = Machine()
    machine.time, machine.quanta = time, quanta
    machine.cpu.reg = lambda number: pc
    with pytest.raises(ValueError, match='fresh'):
        audit.bind(machine)
    audit.close()


@pytest.mark.parametrize('irq_event', ['shadow_write', 'gate_read', 'mask_set', 'mask_clear'])
def test_unknown_mmio_and_irq_loops_are_sampled_per_caller_with_complete_counts(tmp_path, irq_event):
    audit = CausalAudit(tmp_path / 'timeline.jsonl')
    for category, event in (('mmio', 'access'), ('irq', irq_event)):
        for pc in (0x6000, 0x7000):
            for _ in range(10000):
                audit(category, event, address=0x06003000, pc=pc, known=False)
    summary = audit.snapshot()
    audit.close()
    assert summary['events_written'] == 4 * (32 + 9)
    assert all(row['count'] == 20000 for row in summary['event_counts'])
