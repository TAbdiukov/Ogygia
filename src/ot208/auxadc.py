"""Documented AUXADC controls and optional causal pre-trigger configuration.

This is not an ADC. Samples are unavailable even though the manual describes
data-register reset bits. A request never produces a sample, busy/idle reply,
automatic SYN clear, completion or interrupt.
"""
from collections import deque
from collections.abc import Mapping

from phoneemu.errors import Trap


BASE, END = 0x80270000, 0x80270030
CON0, CON1, CON2, CON3 = (BASE + offset for offset in (0, 4, 8, 12))
SAMPLE_ADDRESSES = tuple(range(BASE + 0x10, END, 4))
CONTROL_MASKS = {CON0: 0x7F, CON1: 0x7F, CON2: 1}
NATIVE_CON3 = 0x0B98


class AuxiliaryADC:
    def __init__(self, backing_dict, *, timing_snapshot=None):
        if not isinstance(backing_dict, dict):
            raise ValueError('AUXADC requires a shared backing dictionary')
        if timing_snapshot is not None and not callable(timing_snapshot):
            raise ValueError('AUXADC pre-trigger timing snapshot must be callable or None')
        # An inherited nonzero channel selector lacks request provenance. Never
        # turn it into a known reset or silently infer that sampling completed.
        for address in (CON0, CON1, CON2, CON3):
            if address in backing_dict:
                value = backing_dict[address]
                allowed = (0, NATIVE_CON3) if address == CON3 else (0,)
                if type(value) is not int or value not in allowed:
                    raise ValueError('AUXADC inherited control is not an established reset/native configuration')
        self.backing = backing_dict
        for address in (CON0, CON1, CON2, CON3):
            self.backing.setdefault(address, 0)
        self._request = None
        self._timing_source = timing_snapshot
        self._request_timing = self._last_timing = self._trigger_record = None
        self._matching_notifications = 0
        self._triggered = self._timing_invalidated = False
        self.counts = dict(reads=0, writes=0, timer_requests=0, rejected=0,
                           sample_read_rejections=0, pending_control_read_rejections=0,
                           pretrigger_accumulations=0, matching_timer_triggers=0)
        self.recent = deque(maxlen=32)

    @staticmethod
    def owns(address):
        return type(address) is int and BASE <= address < END

    def _reject(self, detail, *, address=None, width=None):
        self.counts['rejected'] += 1
        self.recent.append(dict(operation='rejected', detail=detail, address=address, width=width))
        raise Trap('Unsupported OT208 AUXADC: ' + detail)

    def _access(self, address, width):
        if type(width) is not int or width != 2 or address & 3:
            self._reject('only exact halfword accesses at defined four-byte-spaced registers are supported',
                         address=address, width=width)

    def _control_value(self, address):
        value = self.backing.get(address)
        allowed = (0, NATIVE_CON3) if address == CON3 else (
            (self._request['value'],) if address == CON0 and self._request is not None else (0,))
        if type(value) is not int or value not in allowed:
            self._reject('retained control lacks an established passive value', address=address, width=2)
        return value

    def _capture_timing(self):
        state = self._timing_source()
        timed = state.get('timed_events') if isinstance(state, Mapping) else None
        aux = timed.get('auxiliary_adc') if isinstance(timed, Mapping) else None
        if not isinstance(aux, Mapping):
            self._reject('pre-trigger accumulation requires actual timed AUX event metadata')
        fields = {name: state.get(name) for name in (
            'epoch_instruction', 'last_instruction', 'instructions_per_qbit', 'phase_instructions', 'counter', 'wrap')}
        fields['total_qbits'] = timed.get('total_qbits')
        counts, positions = aux.get('event_counts'), aux.get('active_positions')
        if (any(type(value) is not int or value < 0 for value in fields.values())
                or fields['instructions_per_qbit'] <= 0 or fields['wrap'] != 4999
                or not 0 <= fields['counter'] <= fields['wrap']
                or fields['counter'] != fields['total_qbits'] % (fields['wrap'] + 1)
                or fields['phase_instructions'] >= fields['instructions_per_qbit']
                or fields['last_instruction'] != fields['epoch_instruction']
                   + fields['total_qbits'] * fields['instructions_per_qbit'] + fields['phase_instructions']
                or type(aux.get('enabled')) is not int or not 0 <= aux['enabled'] <= 3
                or not isinstance(counts, Mapping) or any(type(counts.get(index)) is not int
                    or counts[index] < 0 for index in (0, 1))
                or not isinstance(positions, Mapping) or any(type(address) is not int
                    or address not in (0x80200400, 0x80200404) or type(value) is not int
                    or not 0 <= value <= 0x3FFF for address, value in positions.items())):
            self._timing_invalidated = True
            self._reject('timed AUX metadata has no exact monotonic counter/event contract')
        fields.update(event0_count=counts[0], event1_count=counts[1],
                      enabled=aux['enabled'], active_positions=dict(positions))
        previous = self._last_timing
        if previous is not None and (
                any(fields[name] != previous[name] for name in ('epoch_instruction', 'instructions_per_qbit', 'wrap'))
                or any(fields[name] < previous[name] for name in (
                    'last_instruction', 'total_qbits', 'event0_count', 'event1_count'))):
            self._timing_invalidated = True
            self._reject('timed AUX epoch, clock or event history changed/backtracked')
        self._last_timing = fields
        return fields

    def observe_tdma_event(self, record):
        """Consume actual TDMA notifications; this never creates an ADC result.

        The source must also be supplied lazily through timing_snapshot so a
        missing notification cannot leave a stale pre-trigger latch readable.
        """
        if (self._timing_source is None or self._request_timing is None
                or not isinstance(record, Mapping) or record.get('kind') != 'auxadc_timing_request'):
            return
        index = record.get('index')
        if type(index) is not int or index not in (0, 1):
            self._timing_invalidated = True
            self._reject('timed AUX notification has an unsupported event selector')
        if index == 0:
            return  # Dedicated SYN7 is known0; it cannot consume CON0's SYNn.
        baseline = self._request_timing
        qbits, counter, instruction = (record.get(name) for name in ('total_qbits', 'counter', 'instruction'))
        if (any(type(value) is not int or value < 0 for value in (qbits, counter, instruction))
                or qbits <= baseline['total_qbits'] or counter != qbits % (baseline['wrap'] + 1)
                or instruction != baseline['epoch_instruction'] + qbits * baseline['instructions_per_qbit']
                or self._trigger_record is not None and qbits <= self._trigger_record['total_qbits']):
            self._timing_invalidated = True
            self._reject('timed AUX notification lacks a new matching native event boundary')
        self._triggered = True
        self._matching_notifications += 1
        self.counts['matching_timer_triggers'] += 1
        self._trigger_record = dict(kind='auxadc_timing_request', index=1, total_qbits=qbits,
            counter=counter, instruction=instruction, selected_channel_mask=self._request['value'])

    def _before_trigger(self):
        if self._timing_source is None or self._request_timing is None:
            self._reject('control/status after a channel request requires unknown sampling/autoclear behavior')
        current = self._capture_timing()  # Advancing the owner emits due notifications first.
        baseline = self._request_timing
        if current['event1_count'] != baseline['event1_count'] + self._matching_notifications:
            self._timing_invalidated = True
        if self._triggered or self._timing_invalidated:
            self._reject('control/status after a matching timer trigger or uncertain event history is unavailable')
        for control in (CON0, CON1, CON2, CON3):
            self._control_value(control)
        if self.backing[CON3] != NATIVE_CON3:
            self._reject('pre-trigger configuration requires native AUTOSET0 and known immediate/SYN7 selectors0')

    def _accumulate(self, value, pc):
        self._before_trigger()
        previous = self._request['value']
        if value & ~CONTROL_MASKS[CON0] or value & previous != previous:
            self._reject('pre-trigger CON0 writes may only accumulate defined SYNn channel bits', address=CON0, width=2)
        self.backing[CON0] = value
        self._request.update(value=value, last_configuration_pc=pc,
            selected_channels=[channel for channel in range(7) if value & (1 << channel)])
        self.counts['writes'] += 1
        self.counts['timer_requests'] += 1
        self.counts['pretrigger_accumulations'] += 1
        self.recent.append(dict(operation='pretrigger_accumulation', address=CON0, width=2, value=value, pc=pc))
        return True

    def read_override(self, address, width, *, pc=None):
        if not self.owns(address):
            return None
        self._access(address, width)
        if address in SAMPLE_ADDRESSES:
            self.counts['sample_read_rejections'] += 1
            self._reject('analog sample is unavailable; data reset bits are not a measured input',
                         address=address, width=width)
        if address not in (CON0, CON1, CON2, CON3):
            self._reject('register has no supported control contract', address=address, width=width)
        if self._request is not None:
            if address == CON0 and self._timing_source is not None:
                self._before_trigger()
            else:
                self.counts['pending_control_read_rejections'] += 1
                self._reject('control/status after a channel request requires unknown sampling/autoclear behavior',
                             address=address, width=width)
        value = self._control_value(address)
        self.counts['reads'] += 1
        self.recent.append(dict(operation='read', address=address, width=width, value=value, pc=pc))
        return value

    def write_override(self, address, width, value, *, pc=None):
        if not self.owns(address):
            return False
        self._access(address, width)
        if address in SAMPLE_ADDRESSES:
            self._reject('sample registers are read-only and no conversion engine is implemented',
                         address=address, width=width)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            self._reject('control value is not an unsigned halfword', address=address, width=width)
        if self._request is not None:
            if address == CON0 and self._timing_source is not None:
                return self._accumulate(value, pc)
            self._reject('later control requests require unmodeled pending-conversion semantics',
                         address=address, width=width)
        for control in (CON0, CON1, CON2, CON3):
            self._control_value(control)  # Shared backing must not hide an unobserved request.
        if address == CON3:
            if value != NATIVE_CON3:
                self._reject('only the exact existing native CON3 configuration is supported',
                             address=address, width=width)
        elif address in CONTROL_MASKS:
            if value & ~CONTROL_MASKS[address]:
                self._reject('channel request sets reserved control bits', address=address, width=width)
            if value and address != CON0:
                self._reject('immediate or dedicated-channel conversion start remains unsupported',
                             address=address, width=width)
            if value:
                if self._control_value(CON3) != NATIVE_CON3:
                    self._reject('timer channel request requires the preceding native CON3 configuration',
                                 address=address, width=width)
                if self._timing_source is not None:
                    timing = self._capture_timing()
                    position = timing['active_positions'].get(0x80200404)
                    if not timing['enabled'] & 2 or type(position) is not int or position > timing['wrap']:
                        self._reject('pre-trigger epoch requires an enabled actual active AUXEV1 comparator')
                    self._request_timing = {**timing, 'active_positions': dict(timing['active_positions'])}
                self._request = dict(address=address, width=width, value=value, initial_value=value,
                    pc=pc, last_configuration_pc=pc,
                    selected_channels=[channel for channel in range(7) if value & (1 << channel)],
                    trigger='TDMA_AUXEV1', conversion_completion_and_samples='UNKNOWN')
                self.counts['timer_requests'] += 1
        else:
            self._reject('register has no supported control contract', address=address, width=width)
        self.backing[address] = value
        self.counts['writes'] += 1
        self.recent.append(dict(operation='write', address=address, width=width, value=value, pc=pc))
        return True

    def snapshot(self):
        return dict(policy='documented passive AUXADC controls; optional causal pre-trigger SYN accumulation',
            base=BASE, registers={f'{address:08x}': self.backing.get(address)
                                  for address in (CON0, CON1, CON2, CON3)},
            counts=dict(self.counts), request=None if self._request is None else {
                **self._request, 'selected_channels': list(self._request['selected_channels'])},
            conversion_pending_unknown=self._request is not None,
            pretrigger_accumulation=dict(enabled=self._timing_source is not None,
                baseline=None if self._request_timing is None else {
                    **self._request_timing, 'active_positions': dict(self._request_timing['active_positions'])},
                matching_notifications=self._matching_notifications, matching_trigger_observed=self._triggered,
                timing_history_invalidated=self._timing_invalidated,
                last_matching_trigger=None if self._trigger_record is None else dict(self._trigger_record),
                last_timing_snapshot=None if self._last_timing is None else {
                    **self._last_timing, 'active_positions': dict(self._last_timing['active_positions'])},
                scope='only MCU CON0 SYNn accumulation before actual matching AUXEV1; no samples/status/IRQ'),
            documented_reset_fields=dict(CON0_SYN_mask=0x7F, CON1_IMM_mask=0x7F,
                CON2_SYN7_mask=1, value=0, CON3_named_control_and_STA_fields=0),
            reserved_read_bits='EMULATOR POLICY: zero before requests; not a physical reserved-bit observation',
            con3_native_configuration='retained exact MCU-authored0B98, including family-defined calibration/test fields',
            post_request_control_and_status='diagnostic by default; optional pre-trigger CON0 configuration only; no busy/idle or autoclear reply',
            samples='always diagnostic; no battery, charger, temperature, RF or other analog input supplied',
            automatic_sampling_completion_and_irq='not implemented', recent=[dict(item) for item in self.recent])
