"""Opt-in causal device timeline; observes boundaries without supplying time.

Use deterministic runs for reproducible instruction/event relationships. This
observer costs host work, so elapsed results are diagnostic rather than quiet
performance measurements. No MMIO reads, injected IRQs or guest writes occur.
"""
from collections import Counter, deque
from time import perf_counter_ns
import json


class CausalAudit:
    # Do not request full MMIO/IRQ gate traffic or disarm its native batching.
    categories = frozenset({'timer', 'dsp', 'serial', 'aux_serial', 'flash', 'audio', 'battery',
                            'bootstrap', 'assertion', 'poll'})
    NOISY = frozenset({'frame_request', 'frame_ready', 'frame_snapshot', 'frame_release', 'frame_pending',
                       'pending_set', 'pending_clear', 'delivered',
                       'service_status_consumed', 'frame_status_consumed',
                       'command_service_pending', 'status_read', 'register_write',
                       'timebase_write', 'rx_pop', 'tx_enqueue', 'control_write'})

    def __init__(self, path, *, clock_ns=perf_counter_ns):
        self.file = path.open('x', encoding='utf8')
        self.clock_ns, self.origin = clock_ns, clock_ns()
        self.machine = None
        self.counts, self.slices, self.zero_slices = Counter(), Counter(), Counter()
        self.samples = Counter()
        self.last_events = deque(maxlen=64)
        self.blocked_examples = deque(maxlen=64)
        self.events_written = 0
        self._advance = None

    def bind(self, machine):
        if self.machine is not None or machine.time or machine.quanta or machine.cpu.reg(15):
            raise ValueError('Causal audit requires one fresh PC/time-zero machine')
        self.machine, self.origin = machine, self.clock_ns()
        self._advance = machine._advance_devices
        self._missing = object()
        self._instance_advance = machine.__dict__.get('_advance_devices', self._missing)

        def advance(ui):
            before = machine.time
            self._advance(ui)
            kind = machine.pending[0] if machine.pending else 'cpu'
            self.slices[kind] += 1
            if machine.time == before and machine._board_tick_debt:
                key = (kind, machine.cpu.reg(15), machine.frame_timer.frame_pending,
                       machine.irq.gate_depth)
                self.zero_slices[key] += 1
                self.blocked_examples.append(dict(guest_ticks=before, kind=kind,
                    pc=key[1], frame_pending=key[2], gate=key[3],
                    cpsr=machine.cpu.cpsr, debt=machine._board_tick_debt,
                    deadlines=self.deadlines()))

        self._wrapper = advance
        machine._advance_devices = advance

    def deadlines(self):
        machine, result = self.machine, {}
        for name, device, fields in (
                ('dsp', machine.dsp, ('frame_due', 'power_due', 'aux_power_due')),
                ('mailbox', machine.dsp_mailbox, ('due', 'selftest_due', 'sound_due')),
                ('serial', machine.serial, ('due',)),
                ('adc', machine.serial.endpoint, ('adc_due',)),
                ('sim', machine.aux_serial, ('tx_due', 'rx_due'))):
            if device is not None:
                for field in fields:
                    value = getattr(device, field)
                    if value is not None:
                        result[name + '/' + field] = dict(due=value, now=device.ticks)
        operation = machine.flash.pending
        if operation is not None and not operation.finished:
            result['nor'] = dict(due=operation.ready_at, now=machine.flash.time)
        return result

    def __call__(self, category, event, **fields):
        key = (category, event, fields.get('address'), fields.get('source'))
        self.counts[key] += 1
        unknown_mmio = category == 'mmio' and fields.get('known') is False
        # Bounded samples preserve first causes plus a rolling terminal tail;
        # aggregate counts remain complete even for noisy counter/poll events.
        sample_key = ((category, event) if category == 'flash' and event in {'write', 'poll', 'state'}
                      else (key, fields.get('pc')) if unknown_mmio or (
                          category == 'irq' and event in {
                              'shadow_write', 'gate_read', 'mask_set', 'mask_clear'}) else key)
        self.samples[sample_key] += 1
        if (event in self.NOISY or sample_key != key) and self.samples[sample_key] > 32:
            if self.samples[sample_key] % 1024:
                return
        if (category not in self.categories and category != 'irq'
                and not unknown_mmio and event not in {'trap', 'unmapped'}):
            return
        row = dict(category=category, event=event, **fields,
                   host_seconds=(self.clock_ns() - self.origin) / 1e9)
        machine = self.machine
        if machine is not None:
            row.update(guest_ticks=machine.time, quanta=machine.quanta,
                       pc=fields.get('pc', machine.cpu.reg(15)), cpsr=machine.cpu.cpsr,
                       gate=machine.irq.gate_depth)
        self.last_events.append(row)
        self.file.write(json.dumps(row) + '\n')
        self.events_written += 1

    def snapshot(self):
        return dict(schema_version=1,
            observation='no guest reads/writes or time advancement; expensive elapsed diagnostics',
            event_counts=[dict(category=k[0], event=k[1], address=k[2], source=k[3], count=v)
                          for k, v in sorted(self.counts.items(), key=lambda item: str(item[0]))],
            events_written=self.events_written, slice_kinds=dict(self.slices),
            zero_time_slices=[dict(kind=k[0], pc=k[1], frame_pending=k[2], gate=k[3], count=v)
                              for k, v in self.zero_slices.items()],
            blocked_examples=list(self.blocked_examples), last_events=list(self.last_events))

    def close(self):
        if self.machine is not None and self.machine.__dict__.get('_advance_devices') is self._wrapper:
            # Remove the instance override rather than serializing a bound observer.
            if self._instance_advance is self._missing:
                del self.machine._advance_devices
            else:
                self.machine._advance_devices = self._instance_advance
        self.file.close()
