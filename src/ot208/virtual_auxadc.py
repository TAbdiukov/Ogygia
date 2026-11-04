"""Explicit opt-in virtual battery/temperature ADC board inputs.

Explicit raw codes are test conditions, never physical SAR/board measurements.
Only an actual matching TDMA request may publish them. The user approved this
bounded unlocked policy; default profiles retain strict ADC behavior.
"""
from collections.abc import Mapping
from types import MappingProxyType
import hashlib
import struct

from .auxadc import AuxiliaryADC, CON0, CON1, CON2, CON3, NATIVE_CON3, SAMPLE_ADDRESSES


SUPPORTED_CHANNELS = frozenset((0, 6))
SUPPORTED_MASK = (1 << 0) | (1 << 6)


class VirtualAuxiliaryADC(AuxiliaryADC):
    def __init__(self, backing_dict, *, raw_samples, timing_snapshot=None, enabled=False):
        if type(enabled) is not bool:
            raise ValueError('Virtual ADC input enable must be boolean')
        if (not isinstance(raw_samples, Mapping) or set(raw_samples) != SUPPORTED_CHANNELS
                or any(type(channel) is not int for channel in raw_samples)
                or any(type(value) is not int or not 0 <= value <= 0x3FF for value in raw_samples.values())):
            raise ValueError('Virtual ADC inputs require explicit 10-bit codes for exactly channels0 and6')
        if enabled and not callable(timing_snapshot):
            raise ValueError('Enabled virtual ADC inputs require the actual TDMA timing source')
        self._virtual_enabled = enabled
        self._raw_samples = MappingProxyType(dict(raw_samples))
        self._virtual_complete = False
        self._virtual_verified = False
        self._samples = {}
        self._completion_event = self._last_notification_qbit = None
        self._observed_event1 = 0
        self._epoch_id = 0
        self._headset_inputs = None  # Optional host resource, never serialized.
        self.virtual_counts = dict(request_epochs=0, completed_epochs=0, verified_epochs=0,
                                   published_samples=0, sample_reads=0, unselected_event1_notifications=0)
        super().__init__(backing_dict, timing_snapshot=timing_snapshot)

    @property
    def enabled(self):
        return self._virtual_enabled

    def configure_headset_inputs(self, provider):
        if provider is not None and any(not callable(getattr(provider, name, None)) for name in
                ('prepare_request', 'accepted_request', 'owns_request', 'publish',
                 'verify_publication', 'observe_sample_read', 'validate_adc_owner')):
            raise ValueError('Headset ADC requires the complete explicit native-input provider API')
        self._headset_inputs = provider

    def _headset_request(self):
        return (self._headset_inputs is not None and self._request is not None
                and self._request.get('value') == 4
                and self._headset_inputs.owns_request(self._epoch_id, self._request))

    def pending_poll_deadline(self, address, width):
        """Return the fixed pending AUXEV1 device deadline, never a result.

        Board calls this only after its normal control read has corroborated
        current timing. Do not obtain another snapshot here: notification and
        sample publication remain owned by the actual TDMA callback. A generic
        poll watchdog may wait only until this first future request boundary.
        """
        if (not self.enabled or type(address) is not int or address != CON0
                or type(width) is not int or width != 2 or self._virtual_complete
                or self._request is None or self._timing_invalidated or self._triggered
                or self._trigger_record is not None or self._completion_event is not None
                or self._last_notification_qbit is not None or self._samples
                or type(self._matching_notifications) is not int or self._matching_notifications != 0
                or type(self._observed_event1) is not int or self._observed_event1 != 0):
            return None
        mask = self._request.get('value')
        allowed = SUPPORTED_MASK | (4 if self._headset_request() else 0)
        if (type(mask) is not int or not mask or mask & ~allowed
                or self._request.get('address') != CON0 or self._request.get('width') != 2
                or any(type(self.backing.get(control)) is not int or self.backing[control] != value
                       for control, value in ((CON0, mask), (CON1, 0), (CON2, 0), (CON3, NATIVE_CON3)))):
            return None
        baseline, current = self._request_timing, self._last_timing
        fields = ('epoch_instruction', 'last_instruction', 'instructions_per_qbit',
                  'phase_instructions', 'counter', 'wrap', 'total_qbits', 'event1_count', 'enabled')
        for state in (baseline, current):
            if (not isinstance(state, Mapping) or any(type(state.get(name)) is not int or state[name] < 0
                    for name in fields) or state['instructions_per_qbit'] <= 0 or state['wrap'] != 4999
                    or state['counter'] > state['wrap'] or state['phase_instructions'] >= state['instructions_per_qbit']
                    or state['counter'] != state['total_qbits'] % (state['wrap'] + 1)
                    or state['last_instruction'] != state['epoch_instruction']
                       + state['total_qbits'] * state['instructions_per_qbit'] + state['phase_instructions']
                    or not 0 <= state['enabled'] <= 3 or not state['enabled'] & 2
                    or not isinstance(state.get('active_positions'), Mapping)):
                return None
        position = baseline['active_positions'].get(0x80200404)
        current_position = current['active_positions'].get(0x80200404)
        if (type(position) is not int or not 0 <= position <= baseline['wrap']
                or type(current_position) is not int or current_position != position
                or any(current[name] != baseline[name] for name in ('epoch_instruction', 'instructions_per_qbit', 'wrap'))
                or current['last_instruction'] < baseline['last_instruction']
                or current['total_qbits'] < baseline['total_qbits']
                or current['event1_count'] != baseline['event1_count']):
            return None
        frame = baseline['wrap'] + 1
        target_qbit = baseline['total_qbits'] - baseline['counter'] + position
        if target_qbit <= baseline['total_qbits']:
            target_qbit += frame
        deadline = baseline['epoch_instruction'] + target_qbit * baseline['instructions_per_qbit']
        return deadline if baseline['last_instruction'] < deadline and current['last_instruction'] < deadline else None

    def _control_value(self, address):
        if self._virtual_enabled and self._virtual_complete and address == CON0:
            value = self.backing.get(CON0)
            if type(value) is not int or value != 0:
                self._reject('virtual completed selector is not the known AUTOCLR1 result', address=CON0, width=2)
            return 0
        return super()._control_value(address)

    def _event_fields(self, record):
        baseline = self._request_timing
        qbits, counter, instruction = (record.get(name) for name in ('total_qbits', 'counter', 'instruction'))
        if (baseline is None or any(type(value) is not int or value < 0 for value in (qbits, counter, instruction))
                or qbits <= baseline['total_qbits'] or counter != qbits % (baseline['wrap'] + 1)
                or counter != baseline['active_positions'].get(0x80200404)
                or instruction != baseline['epoch_instruction'] + qbits * baseline['instructions_per_qbit']
                or self._last_notification_qbit is not None and qbits <= self._last_notification_qbit):
            self._timing_invalidated = True
            self._reject('virtual input requires a fresh actual matching TDMA event boundary')
        return qbits, counter, instruction

    def observe_tdma_event(self, record):
        if not self._virtual_enabled:
            return super().observe_tdma_event(record)
        if (not isinstance(record, Mapping) or record.get('kind') != 'auxadc_timing_request'
                or self._request_timing is None):
            return
        index = record.get('index')
        if type(index) is not int or index not in (0, 1):
            self._timing_invalidated = True
            self._reject('virtual input notification has an unsupported AUX selector')
        if index == 0:
            return  # SYN7 remains known0 and cannot publish CON0 data.
        qbits, counter, instruction = self._event_fields(record)
        if self._timing_invalidated:
            self._reject('virtual inputs cannot repair an uncertain timer history')
        if self._virtual_complete:
            # AUTOCLR1 already cleared every selected channel. Keep the event
            # history corroborated without replaying the prior conversion.
            self._last_notification_qbit = qbits
            self._observed_event1 += 1
            self.virtual_counts['unselected_event1_notifications'] += 1
            return
        headset = self._headset_request()
        allowed = 4 if headset else SUPPORTED_MASK
        if (type(self.backing.get(CON0)) is not int or self.backing[CON0] != self._request['value']
                or not self._request['value'] or self._request['value'] & ~allowed
                or any(type(self.backing.get(address)) is not int or self.backing[address] != value
                       for address, value in ((CON1, 0), (CON2, 0), (CON3, NATIVE_CON3)))):
            self._timing_invalidated = True
            self._reject('virtual conversion lacks the exact selected channels and native AUTOCLR1 configuration')
        if headset:
            raw = self._headset_inputs.publish(record,request=self._request,
                timing=self._request_timing,epoch=self._epoch_id)
            if type(raw) is not int or raw != 400:
                self._reject('headset provider did not publish its exact selected raw400')
        super().observe_tdma_event(record)
        self._last_notification_qbit = qbits
        self._observed_event1 += 1
        self._samples = ({2:raw} if headset else {channel:self._raw_samples[channel]
            for channel in SUPPORTED_CHANNELS if self._request['value'] & (1 << channel)})
        self._completion_event = dict(epoch_id=self._epoch_id, total_qbits=qbits,
            counter=counter, instruction=instruction, channel_mask=self._request['value'])
        self.backing[CON0] = 0  # Explicit atomic virtual completion; not physical SAR timing.
        self._virtual_complete = True
        self._virtual_verified = False
        self.virtual_counts['completed_epochs'] += 1
        self.virtual_counts['published_samples'] += len(self._samples)

    def _verify_completed(self):
        current = self._capture_timing()  # Never called recursively from a TDMA notification.
        baseline, event = self._request_timing, self._completion_event
        headset = self._headset_request()
        if headset:
            self._headset_inputs.verify_publication(request=self._request,epoch=self._epoch_id,
                event=event,samples=self._samples)
        if (not self._virtual_complete or baseline is None or event is None or self._timing_invalidated
                or current['event1_count'] != baseline['event1_count'] + self._observed_event1
                or current['total_qbits'] < self._last_notification_qbit
                or current['last_instruction'] < event['instruction']
                or self._request['value'] & ~(4 if headset else SUPPORTED_MASK)
                or set(self._samples) != ({2} if headset else {channel for channel in SUPPORTED_CHANNELS
                                         if self._request['value'] & (1 << channel)})
                or not headset and any(self._samples[channel] != self._raw_samples[channel] for channel in self._samples)):
            self._timing_invalidated = True
            self._reject('virtual sample/control read lacks corroborated fresh-event provenance')
        for control in (CON0, CON1, CON2, CON3):
            self._control_value(control)
        if self.backing[CON3] != NATIVE_CON3:
            self._reject('virtual completion requires the unchanged native CON3 configuration')
        if not self._virtual_verified:
            self.virtual_counts['verified_epochs'] += 1
            self._virtual_verified = True

    def read_override(self, address, width, *, pc=None):
        if not self._virtual_enabled or not self.owns(address):
            return super().read_override(address, width, pc=pc)
        self._access(address, width)
        # Synchronization must precede deciding whether the event completed the
        # pending virtual operation. The callback can make it complete here.
        if self._request_timing is not None:
            current = self._capture_timing()
            if current['event1_count'] != self._request_timing['event1_count'] + self._observed_event1:
                self._timing_invalidated = True
                self._reject('virtual input event history contains a missing or extra notification')
        if not self._virtual_complete:
            return super().read_override(address, width, pc=pc)
        self._verify_completed()
        if address in SAMPLE_ADDRESSES:
            channel = (address - SAMPLE_ADDRESSES[0]) // 4
            if channel not in self._samples:
                self._reject('ADC channel has no selected explicit virtual input in the current epoch',
                             address=address, width=width)
            if channel == 2 and self._headset_request():
                self._headset_inputs.observe_sample_read(address,width,pc=pc,epoch=self._epoch_id)
            value = self._samples[channel]
            self.virtual_counts['sample_reads'] += 1
        elif address in (CON0, CON1, CON2, CON3):
            value = self._control_value(address)
        else:
            self._reject('register has no virtual control/sample contract', address=address, width=width)
        self.counts['reads'] += 1
        self.recent.append(dict(operation='virtual_completed_read', address=address, width=width,
                                value=value, pc=pc, epoch_id=self._epoch_id))
        return value

    def _new_epoch(self):
        self._verify_completed()
        if self._headset_request():
            self._headset_inputs.verify_publication(request=self._request,epoch=self._epoch_id,
                event=self._completion_event,samples=self._samples,retiring=True)
        self._request = self._request_timing = self._trigger_record = None
        self._matching_notifications = self._observed_event1 = 0
        self._triggered = False
        self._virtual_complete = self._virtual_verified = False
        self._completion_event = self._last_notification_qbit = None
        self._samples = {}  # A new request cannot consume prior-epoch samples.

    def write_override(self, address, width, value, *, pc=None):
        if not self._virtual_enabled or not self.owns(address):
            return super().write_override(address, width, value, pc=pc)
        if address == CON0:
            self._access(address, width)
            if type(value) is int and value == 4 and self._headset_inputs is not None:
                prepared = self._headset_inputs.prepare_request(address, width, value,
                    pc=pc, previous_epoch=self._epoch_id)
                if self._request is not None and not self._virtual_complete:
                    self._reject('fresh headset selector cannot replace a pending native conversion', address=address, width=width)
                if self._virtual_complete:
                    self._new_epoch()
                result = super().write_override(address, width, value, pc=pc)
                if result:
                    self._epoch_id += 1
                    self.virtual_counts['request_epochs'] += 1
                    self._headset_inputs.accepted_request(prepared, request=self._request,
                        timing=self._request_timing, epoch=self._epoch_id)
                return result
            if type(value) is not int or not 0 <= value <= SUPPORTED_MASK or value & ~SUPPORTED_MASK:
                self._reject('virtual ADC board has explicit inputs only for channels0 and6', address=address, width=width)
            if self._virtual_complete:
                if not value:
                    self._reject('a new virtual request epoch requires a nonzero native selector', address=address, width=width)
                self._new_epoch()
        previous_request = self._request
        result = super().write_override(address, width, value, pc=pc)
        if result and address == CON0 and value and previous_request is None:
            self._epoch_id += 1
            self.virtual_counts['request_epochs'] += 1
        return result

    def snapshot(self):
        state = super().snapshot()
        encoded = b''.join(struct.pack('<BH', channel, self._raw_samples[channel])
                           for channel in sorted(self._raw_samples))
        if self._virtual_enabled:
            state['samples'] = 'explicit virtual raw inputs for channels0/6 only after a corroborated native timing event'
            state['automatic_sampling_completion_and_irq'] = 'atomic virtual completion at native trigger; no IRQ generation'
        state['virtual_adc'] = dict(enabled=self._virtual_enabled,
            policy='EMULATOR POLICY: explicit virtual raw ADC board inputs; not physical measurements',
            configured_raw_samples=dict(self._raw_samples), input_config_sha256=hashlib.sha256(encoded).hexdigest(),
            completion_policy='atomic publication and native AUTOCLR1 at actual matching AUXEV1; physical SAR latency UNKNOWN',
            request_epoch=self._epoch_id, complete=self._virtual_complete, provenance_verified=self._virtual_verified,
            completion_event=None if self._completion_event is None else dict(self._completion_event),
            available_channels=sorted(self._samples), counts=dict(self.virtual_counts),
            unsupported='other ADC channels, physical battery/temperature/SAR/RF accuracy and IRQ generation',
            integration='explicit adc_policy=virtual-battery with both raw inputs; default strict')
        if self._headset_request():
            state['samples'] = 'base0/6 policy plus separately selected one-request virtual headset channel2; physical ADC UNKNOWN'
            state['virtual_adc']['headset_input'] = dict(selected=self._headset_inputs.enabled,
                configured_raw_code=400, request_epoch=self._epoch_id,
                published=self._headset_inputs._publication is not None,
                scope='fresh native channel2 request and actual AUXEV1 only; no IRQ')
        return state
