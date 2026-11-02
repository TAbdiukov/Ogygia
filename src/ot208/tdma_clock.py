"""Continuous TDMA counter with explicit instruction-clock timing policy.

MT6223 Rev2.10 section7.1 describes inclusive counting through TDMA_WRAP;
its register map documents 14-bit TQCNT and WRAP/WRAPIMD reset4999. The
counter's initial phase and instructions/qbit ratio here are virtual policy.
The opt-in timed slice copies event positions at the end of EVTVAL+1 and
generates one-qbit MCU pulses and digital DSP/AFC/ADC/BDL0 requests.
Changed wraps, DSP processing, radio/ADC results and pause remain unmodeled.
"""
from collections import deque

from phoneemu.errors import Trap


BASE = 0x80200000
DEFAULT_WRAP = 4999
INACTIVE_EVENT_POSITION = 10000
INACTIVE_EVENT_OFFSETS = frozenset((0x10, 0x14, 0x18))
EVENT_ENABLE_OFFSET = 0x150
EVENT_ENABLE1_OFFSET = 0x154
AUX_ENABLE_OFFSET = 0x16C
AUX_EVENT_OFFSETS = (0x400, 0x404)
REGISTER_BIAS_OFFSET = 0x174
BDL0_EVENT_OFFSETS = (0x30, 0x34)
SUPPORTED_EVENT_ENABLES = 0x3047  # CTIRQ1/2 plus DTIRQ/AFC0/1/BDL0 timing requests.
# Passive fields never synthesize a transmit/receive completion. Optional
# timed control requests below do not implement the physical radio path.
PASSIVE_CONFIG_MASKS = {0x20: 0x3FFF, 0x24: 0x3FFF, 0x180: 0xF, 0x184: 0x3FF,
                        0x188: 0xFF3F, 0x18C: 0xFFFF, 0x190: 0xFF}
# Only the bounded native receive-setup table entries. These retain
# programming, not active comparators or hardware readback. EVTENA2..6 remain
# unsupported here; Board's existing disabled-only latch path rejects activation.
OFFCHIP_POSITION_OFFSETS = frozenset((
    *range(0xB0, 0xE0, 4), *range(0x100, 0x140, 4), *range(0x1DC, 0x1EC, 4)))
# The same finite caller programs windows1..3. Their position capture remains
# separate from the existing timed BDL0 implementation; enabling them is strict.
PASSIVE_BDL_POSITION_OFFSETS = frozenset((0x38, 0x3C, 0x40, 0x44, 0x48, 0x4C))


class TDMAClock:
    def __init__(self, clock, *, instructions_per_qbit=32, base=BASE,
                 timed_events=False, on_irq=None, on_event=None):
        if not callable(clock):
            raise ValueError('TDMA clock requires a monotonic instruction-count callback')
        if type(instructions_per_qbit) is not int or instructions_per_qbit <= 0:
            raise ValueError('instructions_per_qbit must be a positive integer')
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x404:
            raise ValueError('TDMA base must be word aligned within the 32-bit address space')
        self.clock, self.base = clock, base
        self.instructions_per_qbit = instructions_per_qbit
        self.wrap = DEFAULT_WRAP
        self.counter = self.phase = 0
        self.initialize_register_bias()
        self.initialize_event_enable1()
        self.inactive_events = {}
        self.passive_configuration = {}
        self.initialize_offchip_event_programming()
        self.event_validation_position = 0  # Documented TDMA_EVTVAL reset.
        self.epoch_instruction = self.last_instruction = self._now()
        self.timed_events = False
        if type(timed_events) is not bool:
            raise ValueError('timed_events must be boolean')
        if timed_events:
            self.enable_timed_events(on_irq=on_irq, on_event=on_event)
        elif on_irq is not None or on_event is not None:
            raise ValueError('TDMA callbacks require explicitly enabled timed events')

    def initialize_register_bias(self):
        """Add documented reset0 to a held pre-bias model, without replay/time."""
        if not hasattr(self, 'register_bias'):
            self.register_bias = 0

    def initialize_event_enable1(self):
        """Retain documented reset0 for the unimplemented TX/APC enable bank.

        The earlier variant latch supplied reset0 and accepted zero writes only,
        so a held object retains disabled state without reconstructing events.
        This does not advance the clock, reset another enable bank or emit events.
        """
        if not hasattr(self, 'event_enable1'):
            self.event_enable1 = 0

    def initialize_offchip_event_programming(self):
        """Add an empty MCU write ledger, without reset values or event replay.

        These BSI/BPI and BDL1..3 positions do not own active buffers, comparator
        requests, pin waveforms or RF results. Reads remain diagnostic after programming.
        """
        if not hasattr(self, 'offchip_event_programming'):
            self.offchip_event_programming = {}
        if not hasattr(self, 'passive_receive_event_programming'):
            self.passive_receive_event_programming = {}

    def bias_event_position(self, value):
        """Apply bias only to an identified documented event-position family.

        Native signed halfword offsets are accepted when the resulting field
        is in range. Arithmetic wrapping/underflow remains unestablished.
        This helper neither advances time nor emits an event.
        """
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('Unsupported TDMA biased position: bus value is not an unsigned halfword')
        if value <= 0x3FFF:
            offset = value
        elif value >= 0xE000:
            offset = value - 0x10000  # Canonical sign-extended 14-bit offset.
        else:
            raise Trap('Unsupported TDMA biased position: value is not a documented field or signed offset')
        result = offset + self.register_bias
        if not 0 <= result <= 0x3FFF:
            raise Trap('Unsupported TDMA biased position: wrapping/underflow semantics are UNKNOWN')
        return result

    def enable_timed_events(self, *, on_irq=None, on_event=None):
        """Opt in without changing an existing counter's epoch or phase.

        A held passive counter has no reconstructed event history. Its retained
        write banks become active only at the next real validation boundary.
        Fresh boot is required to validate the complete native event sequence.
        """
        if getattr(self, 'timed_events', False):
            raise ValueError('TDMA timed events are already enabled')
        if any(callback is not None and not callable(callback) for callback in (on_irq, on_event)):
            raise ValueError('TDMA event callbacks must be callable or None')
        # Account for the elapsed passive interval without replaying its event
        # history. This also upgrades objects created by the earlier class.
        self.timed_events = False
        self.advance()
        self.timed_events = True
        self.on_irq, self.on_event = on_irq, on_event
        self.event_enable = 0  # Manufacturer EVTENA0 reset, not a ready response.
        self.active_event_positions, self.active_afc_positions = {}, {}
        self.total_qbits = (self.last_instruction - self.epoch_instruction) // self.instructions_per_qbit
        self.pulse_ends = {}
        self.irq_levels = {1: False, 2: False}
        self.event_counts = {'ctirq1': 0, 'ctirq2': 0, 'afc0': 0, 'afc1': 0}
        self.validation_count = 0
        self.recent_events = deque(maxlen=64)
        self.initialize_auxadc_events()
        self.initialize_receive_window0_positions()
        self.initialize_dtirq_requests()

    def initialize_dtirq_requests(self):
        """Add inactive digital DSP-request bookkeeping, with no replay/ack."""
        if not self.timed_events:
            raise ValueError('TDMA DSP timing requests require timed events')
        if not hasattr(self, 'dtirq_request_counts'):
            self.dtirq_request_counts = dict(asserted=0, withdrawn=0)
            self.dtirq_request_active = False
            self.dtirq_pulse_end = None

    def initialize_receive_window0_positions(self):
        """Add empty native BDL0 write/active banks, without invented reset data."""
        if not self.timed_events:
            raise ValueError('TDMA receive window positions require timed event validation')
        if not hasattr(self, 'bdl_event_positions'):
            self.bdl_event_positions, self.active_bdl_positions = {}, {}
        self.initialize_receive_window0_requests()

    def initialize_receive_window0_requests(self):
        """Add zero request counts without replaying a held counter's history."""
        if not self.timed_events or not hasattr(self, 'bdl_event_positions'):
            raise ValueError('TDMA receive requests require initialized timed position banks')
        if not hasattr(self, 'bdl_event_counts'):
            self.bdl_event_counts = dict(on=0, off=0, rxwin=0)

    def _validate_receive_window0(self):
        if any(offset not in self.bdl_event_positions for offset in BDL0_EVENT_OFFSETS):
            raise Trap('Unsupported TDMA event enable: BDL0 requires both prior native programmed positions')
        rxcon = self.passive_configuration.get(0x184)
        bdlcon = self.passive_configuration.get(0x188)
        if rxcon is None or rxcon & 0xFC00 or bdlcon is None:
            raise Trap('Unsupported TDMA event enable: BDL0 requires known single-shot RXCON and BDLCON')
        start, end = (self.bdl_event_positions[offset] for offset in BDL0_EVENT_OFFSETS)
        if start > self.wrap and end > self.wrap:
            return  # Both inactive; neither comparator can request a window.
        if not 0 <= start < end <= self.wrap or start + (bdlcon >> 8) >= end:
            raise Trap('Unsupported TDMA event enable: overlapping or cross-frame BDL0 window timing')

    def initialize_auxadc_events(self):
        """Add request-only AUX bookkeeping to a held timed counter.

        No prior measurement or event history is reconstructed. A fresh boot
        is required to validate programming performed before this upgrade.
        """
        if not self.timed_events or hasattr(self, 'aux_event_enable'):
            raise ValueError('TDMA AUX requests require a timed counter without existing AUX state')
        self.aux_event_enable = 0  # Detailed EVTENA7 table defines both bits reset0.
        self.aux_event_positions, self.active_aux_positions = {}, {}
        self.aux_event_counts = {0: 0, 1: 0}

    def _distance(self, position):
        return (position - self.counter) % (self.wrap + 1) or self.wrap + 1

    def _next_boundary(self):
        # Copy completes after the entire EVTVAL+1 qbit, at entry to EVTVAL+2.
        distances = [self._distance((self.event_validation_position + 2) % (self.wrap + 1))]
        distances.extend(end - self.total_qbits for end in self.pulse_ends.values())
        if self.dtirq_pulse_end is not None:
            distances.append(self.dtirq_pulse_end - self.total_qbits)
        if self.event_enable & 1:
            position = self.active_event_positions.get(0x10)
            if position is not None and position <= self.wrap:
                distances.append(self._distance(position))
        for logical, offset in ((1, 0x14), (2, 0x18)):
            position = self.active_event_positions.get(offset)
            if self.event_enable & (1 << logical) and position is not None and position <= self.wrap:
                distances.append(self._distance(position))
        for index, offset in enumerate((0x20, 0x24)):
            position = self.active_afc_positions.get(offset)
            if self.event_enable & (0x1000 << index) and position is not None and position <= self.wrap:
                distances.append(self._distance(position))
        for index, offset in enumerate(AUX_EVENT_OFFSETS):
            position = self.active_aux_positions.get(offset)
            if self.aux_event_enable & (1 << index) and position is not None and position <= self.wrap:
                distances.append(self._distance(position))
        if self.event_enable & 0x40:
            for position in self.active_bdl_positions.values():
                if position <= self.wrap:
                    distances.append(self._distance(position))
        return min(distances)

    def _record(self, kind, **fields):
        record = dict(kind=kind, counter=self.counter, total_qbits=self.total_qbits,
                      instruction=self.last_instruction, **fields)
        self.recent_events.append(record)
        if self.on_event is not None:
            self.on_event(dict(record))

    def _irq(self, logical, asserted):
        self.irq_levels[logical] = asserted
        self._record('ctirq_pulse', logical_source=logical, asserted=asserted)
        if self.on_irq is not None:
            self.on_irq(logical, asserted)

    def _boundary(self):
        if self.dtirq_pulse_end == self.total_qbits:
            self.dtirq_pulse_end = None
            self.dtirq_request_active = False
            self.dtirq_request_counts['withdrawn'] += 1
            self._record('dtirq_timing_request', asserted=False,
                scope='documented one-qbit request withdrawal; no DSP acknowledgement or CPU IRQ')
        for logical, end in tuple(self.pulse_ends.items()):
            if end == self.total_qbits:
                del self.pulse_ends[logical]
                self._irq(logical, False)
        if self.counter == (self.event_validation_position + 2) % (self.wrap + 1):
            if self.event_enable & 0x40:
                self._validate_receive_window0()
            self.active_event_positions = dict(self.inactive_events)
            self.active_afc_positions = {offset: self.passive_configuration[offset]
                                         for offset in (0x20, 0x24) if offset in self.passive_configuration}
            self.active_aux_positions = dict(self.aux_event_positions)
            self.active_bdl_positions = dict(self.bdl_event_positions)
            self.validation_count += 1
            self._record('event_validation_copy')
        for logical, offset in ((1, 0x14), (2, 0x18)):
            if self.event_enable & (1 << logical) and self.active_event_positions.get(offset) == self.counter:
                self.event_counts[f'ctirq{logical}'] += 1
                self.pulse_ends[logical] = self.total_qbits + 1
                self._irq(logical, True)
        for index, offset in enumerate((0x20, 0x24)):
            if self.event_enable & (0x1000 << index) and self.active_afc_positions.get(offset) == self.counter:
                self.event_counts[f'afc{index}'] += 1
                self._record('afc_digital_event', index=index,
                             scope='digital DAC power request only; no analog output, result or CPU reply')
        for index, offset in enumerate(AUX_EVENT_OFFSETS):
            if self.aux_event_enable & (1 << index) and self.active_aux_positions.get(offset) == self.counter:
                self.aux_event_counts[index] += 1
                self._record('auxadc_timing_request', index=index,
                    selector=('AUXADC_CON2 SYN7' if index == 0 else 'AUXADC_CON0 SYNn'),
                    scope='timing request only; ADC selection, conversion, data, status and IRQ are unmodeled')
        if self.event_enable & 0x40:
            for name, offset in (('on', 0x30), ('off', 0x34)):
                if self.active_bdl_positions.get(offset) == self.counter:
                    self.bdl_event_counts[name] += 1
                    self._record('bdl0_timing_request', transition=name,
                        scope='digital control request only; no physical receiver, ADC/RF data or CPU IRQ')
                    if name == 'off':
                        self.bdl_event_counts['rxwin'] += 1
                        self._record('rxwin0_single_shot_request', interval_qbits=self.passive_configuration[0x184] & 0x3FF,
                            scope='DSP timing request at deassertion only; interval inactive; no DSP IRQ, processing or result')
        if self.event_enable & 1 and self.active_event_positions.get(0x10) == self.counter:
            self.dtirq_request_active = True
            self.dtirq_pulse_end = self.total_qbits + 1
            self.dtirq_request_counts['asserted'] += 1
            self._record('dtirq_timing_request', asserted=True,
                scope='one-qbit active-low DSP timing request only; no DSP ISA, acknowledgement, result or CPU IRQ')

    def instructions_until_event(self):
        """Bound execution by a copy, pulse edge or supported digital request."""
        self.advance()
        if not self.timed_events or not (self.event_enable or self.aux_event_enable or self.pulse_ends
                                         or self.dtirq_pulse_end is not None):
            return None
        return self._next_boundary() * self.instructions_per_qbit - self.phase

    def _now(self, now=None):
        value = self.clock() if now is None else now
        if type(value) is not int or value < 0:
            raise Trap('TDMA instruction clock must return a nonnegative integer')
        return value

    def advance(self, now=None):
        now = self._now(now)
        if now < self.last_instruction:
            raise Trap(f'TDMA instruction clock moved backwards: {now} < {self.last_instruction}')
        ticks, final_phase = divmod(self.phase + now - self.last_instruction,
                                   self.instructions_per_qbit)
        if self.timed_events:
            while ticks:
                distance = self._next_boundary()
                step = min(ticks, distance)
                self.counter = (self.counter + step) % (self.wrap + 1)
                self.total_qbits += step
                ticks -= step
                self.last_instruction = self.epoch_instruction + self.total_qbits * self.instructions_per_qbit
                self.phase = 0
                if step == distance:
                    self._boundary()
        else:
            self.counter = (self.counter + ticks) % (self.wrap + 1)
        self.phase = final_phase
        self.last_instruction = now
        return self.counter

    def _access(self, address, width, direction):
        if type(address) is not int or address - self.base not in (
                0, 4, 8, 0xC, *INACTIVE_EVENT_OFFSETS, *PASSIVE_CONFIG_MASKS,
                REGISTER_BIAS_OFFSET, EVENT_ENABLE1_OFFSET, *OFFCHIP_POSITION_OFFSETS,
                *PASSIVE_BDL_POSITION_OFFSETS,
                *((EVENT_ENABLE_OFFSET, AUX_ENABLE_OFFSET, *AUX_EVENT_OFFSETS, *BDL0_EVENT_OFFSETS)
                  if self.timed_events else ())):
            raise Trap(f'Unknown essential TDMA {direction}: address={address!r}, width={width!r}')
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported TDMA access width: address={address:#010x}, width={width!r}')
        return address - self.base

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        if offset in OFFCHIP_POSITION_OFFSETS:
            raise Trap('Unsupported TDMA off-chip position read: hardware readback is UNKNOWN')
        if offset in PASSIVE_BDL_POSITION_OFFSETS:
            raise Trap('Unsupported TDMA passive receive position read: hardware readback is UNKNOWN')
        if offset == EVENT_ENABLE1_OFFSET:
            self.advance()
            return self.event_enable1
        if offset == REGISTER_BIAS_OFFSET:
            self.advance()
            return self.register_bias
        if self.timed_events and offset == EVENT_ENABLE_OFFSET:
            self.advance()
            return self.event_enable
        if self.timed_events and offset == AUX_ENABLE_OFFSET:
            self.advance()
            return self.aux_event_enable
        if self.timed_events and offset in AUX_EVENT_OFFSETS:
            if offset not in self.aux_event_positions:
                raise Trap('TDMA AUX event has no prior native programmed position')
            self.advance()
            return self.aux_event_positions[offset]
        if self.timed_events and offset in BDL0_EVENT_OFFSETS:
            if offset not in self.bdl_event_positions:
                raise Trap('TDMA BDL0 event has no prior native programmed position')
            self.advance()
            return self.bdl_event_positions[offset]
        if offset in PASSIVE_CONFIG_MASKS:
            if offset not in self.passive_configuration:
                raise Trap('TDMA passive configuration has no prior native programmed value')
            self.advance()
            return self.passive_configuration[offset]
        if offset in INACTIVE_EVENT_OFFSETS:
            if offset not in self.inactive_events:
                raise Trap('TDMA interrupt event has no prior native programmed position')
            self.advance()
            return self.inactive_events[offset]
        self.advance()
        if offset == 0xC:
            return self.event_validation_position
        return self.counter if offset == 0 else self.wrap

    def write(self, address, width, value):
        offset = self._access(address, width, 'write')
        if offset in OFFCHIP_POSITION_OFFSETS or offset in PASSIVE_BDL_POSITION_OFFSETS:
            try:
                position = self.bias_event_position(value)
            except Trap as error:
                raise Trap(f'Unsupported TDMA off-chip position programming: {error}') from error
            if position == (self.event_validation_position + 1) % (self.wrap + 1):
                raise Trap('Unsupported TDMA off-chip position at the documented validation-copy collision')
            self.advance()
            ledger = (self.offchip_event_programming if offset in OFFCHIP_POSITION_OFFSETS
                      else self.passive_receive_event_programming)
            ledger[offset] = dict(raw_halfword=value,
                register_bias=self.register_bias, programmed_position=position)
            return
        if offset == EVENT_ENABLE1_OFFSET:
            if type(value) is not int or value != 0:
                raise Trap('Unsupported TDMA EVTENA1 enable: TX/APC/GPRS event behavior is unmodeled')
            self.advance()
            self.event_enable1 = 0
            return
        if offset == REGISTER_BIAS_OFFSET:
            if type(value) is not int or value < 0 or value & ~0x3FFF:
                raise Trap('Unsupported TDMA register bias: undefined or invalid fields')
            self.advance()
            self.register_bias = value
            return
        if self.timed_events and offset == AUX_ENABLE_OFFSET:
            if type(value) is not int or value < 0 or value & ~3:
                raise Trap('Unsupported TDMA AUX event enable: undefined fields')
            if any(value & (1 << index) and position_offset not in self.aux_event_positions
                   for index, position_offset in enumerate(AUX_EVENT_OFFSETS)):
                raise Trap('TDMA AUX event enable requires a prior native programmed position')
            self.advance()
            self.aux_event_enable = value
            return
        if self.timed_events and offset in AUX_EVENT_OFFSETS:
            try:
                value = self.bias_event_position(value)
            except Trap as error:
                raise Trap(f'Unsupported TDMA AUX event position: {error}') from error
            if value == (self.event_validation_position + 1) % (self.wrap + 1):
                raise Trap('Unsupported TDMA AUX event position at the documented validation-copy collision')
            self.advance()
            self.aux_event_positions[offset] = value
            return
        if self.timed_events and offset in BDL0_EVENT_OFFSETS:
            try:
                value = self.bias_event_position(value)
            except Trap as error:
                raise Trap(f'Unsupported TDMA BDL0 event position: {error}') from error
            if value == (self.event_validation_position + 1) % (self.wrap + 1):
                raise Trap('Unsupported TDMA BDL0 event position at the documented validation-copy collision')
            self.advance()
            self.bdl_event_positions[offset] = value
            return
        if self.timed_events and offset == EVENT_ENABLE_OFFSET:
            if type(value) is not int or value < 0 or value & ~SUPPORTED_EVENT_ENABLES:
                raise Trap('Unsupported TDMA event enable: DSP, other RX, RF or reserved behavior is unmodeled')
            if value & 0x40:
                self._validate_receive_window0()
            if value & 1 and 0x10 not in self.inactive_events:
                raise Trap('Unsupported TDMA event enable: DTIRQ requires a prior native programmed position')
            for bit, bank, position_offset in (
                    (2, self.inactive_events, 0x14), (4, self.inactive_events, 0x18),
                    (0x1000, self.passive_configuration, 0x20), (0x2000, self.passive_configuration, 0x24)):
                if value & bit and position_offset not in bank:
                    raise Trap('TDMA event enable requires a prior native programmed position')
            self.advance()
            self.event_enable = value
            return
        if offset in PASSIVE_CONFIG_MASKS:
            if offset in (0x20, 0x24):
                try:
                    value = self.bias_event_position(value)
                except Trap as error:
                    raise Trap(f'Unsupported TDMA passive configuration: {error}') from error
            if offset == 0x184 and type(value) is int and value >= 0 and value & 0xFC00:
                raise Trap('Unsupported TDMA passive configuration: repetitive receive IRQ modes are unmodeled')
            if type(value) is not int or value < 0 or value & ~PASSIVE_CONFIG_MASKS[offset]:
                raise Trap('Unsupported TDMA passive configuration: reserved or invalid fields')
            if (self.timed_events and offset in (0x20, 0x24)
                    and value == (self.event_validation_position + 1) % (self.wrap + 1)):
                raise Trap('Unsupported TDMA event position at the documented validation-copy collision')
            self.advance()
            self.passive_configuration[offset] = value
            return
        if offset == 0:
            raise Trap('TDMA TQCNT is read-only')
        if offset == 0xC:
            if type(value) is not int or value != 4939:
                raise Trap('Unsupported TDMA event validation position')
            if self.timed_events and any(position == value + 1 for position in (
                    *self.inactive_events.values(),
                    *(self.passive_configuration[offset] for offset in (0x20, 0x24)
                      if offset in self.passive_configuration),
                    *self.active_event_positions.values(), *self.active_afc_positions.values(),
                    *self.aux_event_positions.values(), *self.active_aux_positions.values(),
                    *self.bdl_event_positions.values(), *self.active_bdl_positions.values())):
                raise Trap('Unsupported TDMA event validation position: programmed event collides with copy')
            self.advance()
            self.event_validation_position = value
            return
        if offset in INACTIVE_EVENT_OFFSETS:
            valid_timed = (self.timed_events and type(value) is int and 0 <= value <= self.wrap
                           and value != (self.event_validation_position + 1) % (self.wrap + 1))
            if not valid_timed and (type(value) is not int or value != INACTIVE_EVENT_POSITION or value <= self.wrap):
                raise Trap('Unsupported TDMA interrupt event: only the native inactive position is modeled')
            self.advance()
            self.inactive_events[offset] = value
            return
        if type(value) is not int or value != DEFAULT_WRAP:
            raise Trap('Unsupported TDMA wrap change: latched/deferred event semantics require evidence')
        # Reasserting the documented existing value creates no event, resets
        # no phase, and cannot be used as a synthetic completion handshake.
        self.advance()

    def snapshot(self):
        self.advance()
        rxcon = self.passive_configuration.get(0x184)
        result = dict(counter=self.counter, wrap=self.wrap, wrap_immediate=self.wrap,
                    event_enable1=self.event_enable1,
                    event_enable1_scope='documented disabled reset/readback only; TX/APC/GPRS events unsupported',
                    register_bias=self.register_bias,
                    register_bias_scope='additive future AFC/AUX/BDL0 and retained BSI-BPI/BDL1..3 position programming; CTIRQ/DTIRQ/counter unchanged',
                    register_bias_overflow='UNKNOWN; only in-range unsigned or signed-offset sums supported',
                    event_validation_position=self.event_validation_position,
                    offchip_event_programming={self.base + offset: dict(record)
                                               for offset, record in self.offchip_event_programming.items()},
                    passive_receive_event_programming={self.base + offset: dict(record)
                        for offset, record in self.passive_receive_event_programming.items()},
                    passive_receive_event_programming_scope=(
                        'MCU-authored BDL1..3 raw halfwords and biased write positions only; '
                        'readback, active buffers, requests, receiver samples and DSP results unsupported; '
                        'BDL1..3 activation diagnostic'),
                    offchip_event_programming_scope=(
                        'MCU-authored raw halfword and biased write position only; readback, active buffers, '
                        'BSI/BPI comparator events and RF results unsupported; EVTENA2..6 activation diagnostic'),
                    programmed_inactive_events={self.base + offset: value
                                                for offset, value in self.inactive_events.items()
                                                if value > self.wrap},
                    passive_configuration={self.base + offset: value
                                           for offset, value in self.passive_configuration.items()},
                    programmed_afc_event_positions={self.base + offset: self.passive_configuration[offset]
                                                    for offset in (0x20, 0x24)
                                                    if offset in self.passive_configuration},
                    afc_event_position_scope=(
                        'write-buffer readback; timed active-buffer digital requests only; no analog output'
                        if self.timed_events else
                        'write-buffer configuration only; no validation, event or analog action'),
                    receive_interrupt_configuration=(None if rxcon is None else dict(
                        interval_qbits=rxcon & 0x3FF, repetitive_window_mask=(rxcon >> 10) & 0x3F,
                        scope=('retained configuration; optional window0 timing requests only; no receiver data or IRQ'
                               if self.timed_events else
                               'configuration only; no receive window, data or IRQ is generated'))),
                    phase_instructions=self.phase,
                    instructions_per_qbit=self.instructions_per_qbit,
                    epoch_instruction=self.epoch_instruction,
                    last_instruction=self.last_instruction,
                    policy='EMULATOR POLICY: continuous instruction-clock TDMA counter; zero phase at construction',
                    physical_clock_calibration='UNKNOWN',
                    rtccount_relationship='separate RTC/slow-clock domain; no calibrated ratio established',
                    events_and_interrupts=('timed MCU CTIRQ pulses and digital DTIRQ/AFC/ADC/BDL0 timing requests only'
                                           if self.timed_events else 'unsupported'))
        if self.timed_events:
            result['timed_events'] = dict(enabled=self.event_enable,
                programmed_interrupt_positions={self.base + offset: value for offset, value in self.inactive_events.items()},
                active_interrupt_positions={self.base + offset: value for offset, value in self.active_event_positions.items()},
                active_afc_positions={self.base + offset: value for offset, value in self.active_afc_positions.items()},
                dsp_interrupt_request=dict(enabled=bool(self.event_enable & 1),
                    programmed_position=self.inactive_events.get(0x10), active_position=self.active_event_positions.get(0x10),
                    asserted=self.dtirq_request_active, pulse_end_qbit=self.dtirq_pulse_end,
                    active_low=True, pulse_width_qbits=1, route='DSP request; never the MCU CIRQ mapping',
                    event_counts=dict(self.dtirq_request_counts),
                    scope='one-qbit digital timing request only; no DSP execution, acknowledgement, result or CPU IRQ'),
                receive_window0=dict(programmed_positions={self.base + offset: value
                                             for offset, value in self.bdl_event_positions.items()},
                    active_positions={self.base + offset: value for offset, value in self.active_bdl_positions.items()},
                    enabled=bool(self.event_enable & 0x40), event_counts=dict(self.bdl_event_counts),
                    mode='single-shot; RXCON interval inactive',
                    scope='digital BDL0 and RXWIN requests only; no receiver samples, DSP IRQ/results, completion or CPU IRQ'),
                auxiliary_adc=dict(enabled=self.aux_event_enable,
                    programmed_positions={self.base + offset: value for offset, value in self.aux_event_positions.items()},
                    active_positions={self.base + offset: value for offset, value in self.active_aux_positions.items()},
                    event_counts=dict(self.aux_event_counts),
                    scope='TDMA timing requests only; no ADC data, completion status or IRQ'),
                irq_levels=dict(self.irq_levels), event_counts=dict(self.event_counts),
                validation_count=self.validation_count, total_qbits=self.total_qbits,
                recent=[dict(event) for event in self.recent_events],
                enable_timing='EMULATOR POLICY: immediate documented enable gating; event positions remain double buffered',
                physical_clock_calibration='UNKNOWN', dsp_rf_adc_results='unsupported')
        return result
