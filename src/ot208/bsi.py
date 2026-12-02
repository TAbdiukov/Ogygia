"""BSI boot context, inactive slots and bounded MCU-authored immediate TX.

Native L1 reads D0_DAT as retained boot context, optionally D1_DAT when its
marker matches. Their physical reset contents are UNKNOWN. Configured initial
values are not RF responses. Only the observed D0 24-bit immediate transmit
sequence is supported. Opt-in guarded receive-batch write-bank configuration
is retained without validation or transmission. A later direct D0 sequence
requires non-immediate peer provenance and stable actual validation timing;
RF input, active timed readback and timed transfers stay strict.
"""
from collections import deque
from copy import deepcopy

from phoneemu.errors import Trap


BASE = 0x80220000
DATA_OFFSETS = frozenset((0x08, 0x10))
CONTROL_OFFSETS = frozenset(4 + 8 * index for index in range(40)) | frozenset(
    0x144 + 0x10 * index for index in range(4))
PASSIVE_CONTROL_MASK = 0x1F7  # Retained R/W fields exclude the write-only IMOD request.
IMMEDIATE_SLOT_CONTROL = 0x177F
IMMEDIATE_STAGING_CONTROL, IMMEDIATE_TRIGGER_CONTROL = 0x1A7, 0xAF
EVENT_ENABLE_MASKS = {0x190: 0xFFFF, 0x194: 0xF}
PASSIVE_TIMED_SLOT_CONTROL = 0x1700
# Exact formats authored by the three native receive helpers for the captured
# row's bounded prefix of four windows. No arbitrary slot/event/length format.
PASSIVE_TIMED_SLOT_CONTROLS = {
    **{4 + 8 * (3 * index + member): 0x1700 | (2 * index)
       for index in range(4) for member in (0, 1)},
    **{4 + 8 * (3 * index + 2): 0x1100 | (2 * index + 1) for index in range(4)},
    **{4 + 8 * (12 + 2 * index + member): 0x1700 | (8 + index)
       for index in range(4) for member in (0, 1)},
}
PASSIVE_TIMED_SLOT_OFFSETS = frozenset(PASSIVE_TIMED_SLOT_CONTROLS)
PASSIVE_TIMED_DATA_OFFSETS = frozenset(offset + 4 for offset in PASSIVE_TIMED_SLOT_OFFSETS)
TDMA_BSI_ENABLE_ADDRESSES = (0x80200158, 0x8020015C)


class BSIRegisters:
    def __init__(self, boot_data=0, boot_aux=0, *, base=BASE, on_transmit=None,
                 tdma_enable_snapshot=None, tdma_timing_snapshot=None):
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x1A4:
            raise ValueError('BSI base must be word aligned within the 32-bit address space')
        for name, value in (('boot_data', boot_data), ('boot_aux', boot_aux)):
            if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
                raise ValueError(f'{name} must be an unsigned word')
        if on_transmit is not None and not callable(on_transmit):
            raise ValueError('BSI transmit observer must be callable or None')
        self.base = base
        self.boot_data, self.boot_aux = boot_data, boot_aux
        self.registers = {0x08: boot_data, 0x10: boot_aux}
        self.control = 0  # Documented BSI_CON R/W-field reset.
        self.write_controls, self.active_controls = {}, {}
        self.pair_count = None
        self.active_data = {}
        self.tx_phase = 'idle'
        self.transmissions = deque(maxlen=64)
        self.transmission_count = 0
        self.on_transmit = on_transmit
        self.event_enables = {}  # This slice exposes only guest-programmed readback.
        self.initialize_passive_timed_slots(tdma_enable_snapshot=tdma_enable_snapshot)
        self.initialize_post_timed_immediate(tdma_timing_snapshot=tdma_timing_snapshot)

    def initialize_post_timed_immediate(self, *, tdma_timing_snapshot=None):
        """Attach actual validation timing without replaying or clearing history."""
        if tdma_timing_snapshot is not None and not callable(tdma_timing_snapshot):
            raise ValueError('BSI post-timed immediate staging requires a callable TDMA timing snapshot or None')
        if not hasattr(self, 'tdma_timing_snapshot'):
            self.tdma_timing_snapshot = None
            self.post_timed_immediate_staging_count = 0
            self.post_timed_immediate_transmission_count = 0
            self._post_timed_epoch = self._post_timed_timing_binding = None
            self._post_timed_last_tick = self._post_timed_last_qbit = None
        if tdma_timing_snapshot is not None:
            self.tdma_timing_snapshot = tdma_timing_snapshot

    def _post_timed_peers(self):
        if (self.base != BASE or self.pair_count != 44
                or set(self.write_controls) != CONTROL_OFFSETS
                or set(self.active_controls) != CONTROL_OFFSETS):
            raise Trap('Unsupported BSI post-timed immediate: complete known native peer histories are required')
        for offset in CONTROL_OFFSETS:
            expected = PASSIVE_TIMED_SLOT_CONTROLS.get(offset)
            for bank in (self.write_controls, self.active_controls):
                value = bank[offset]
                if (type(value) is not int or not (value == 20 or (
                        expected is not None and value == expected) or (
                        bank is self.active_controls and offset == 4 and value == IMMEDIATE_SLOT_CONTROL))):
                    raise Trap('Unsupported BSI post-timed immediate: a peer has unknown or additional immediate-event provenance')
        return self._require_disabled_tdma_bsi()

    def _post_timed_timing(self, *, first=False):
        callback = getattr(self, 'tdma_timing_snapshot', None)
        if callback is None:
            raise Trap('Unsupported BSI post-timed immediate: no actual TDMA validation timing owner')
        if not first and callback is not getattr(self, '_post_timed_timing_binding', None):
            raise Trap('Unsupported BSI post-timed immediate: validation owner changed after native staging')
        try:
            state = callback()
        except Exception as error:
            raise Trap('Unsupported BSI post-timed immediate: validation timing snapshot unavailable') from error
        events = state.get('timed_events') if isinstance(state, dict) else None
        keys = ('wrap', 'event_validation_position', 'epoch_instruction', 'instructions_per_qbit')
        if (not isinstance(events, dict) or any(type(state.get(key)) is not int for key in (*keys, 'last_instruction', 'counter'))
                or type(events.get('validation_count')) is not int
                or type(events.get('total_qbits')) is not int
                or state['wrap'] != 4999 or not 0 <= state['event_validation_position'] < state['wrap']
                or state['epoch_instruction'] < 0 or state['instructions_per_qbit'] <= 0
                or events['validation_count'] < 0 or events['total_qbits'] < 0
                or state['last_instruction'] < state['epoch_instruction']
                or events['total_qbits'] != (state['last_instruction'] - state['epoch_instruction']) // state['instructions_per_qbit']
                or state['counter'] != events['total_qbits'] % (state['wrap'] + 1)):
            raise Trap('Unsupported BSI post-timed immediate: incomplete or inconsistent validation timing provenance')
        epoch = tuple(state[key] for key in keys) + (events['validation_count'],)
        if not first and (epoch != getattr(self, '_post_timed_epoch', None)
                or state['last_instruction'] < self._post_timed_last_tick
                or events['total_qbits'] < self._post_timed_last_qbit):
            raise Trap('Unsupported BSI post-timed immediate: TDMA validation crossed or regressed after native staging')
        return epoch, state['last_instruction'], events['total_qbits'], callback

    def initialize_passive_timed_slots(self, *, tdma_enable_snapshot=None):
        """Add opt-in passive receive-batch programming, preserving history.

        The callback must expose actual retained TDMA EVTENA2/3 values. Missing
        values are not replaced with resets. Initialization produces no event.
        """
        if tdma_enable_snapshot is not None and not callable(tdma_enable_snapshot):
            raise ValueError('BSI passive timed slots require a callable TDMA enable snapshot or None')
        if not hasattr(self, 'passive_timed_slot_controls'):
            self.passive_timed_slot_controls = {}
            self.passive_timed_slot_write_count = 0
            self.passive_timed_tdma_enables = {}
            self.tdma_enable_snapshot = None
        if not hasattr(self, 'passive_timed_data_write_count'):
            self.passive_timed_data_write_count = 0
        if tdma_enable_snapshot is not None:
            self.tdma_enable_snapshot = tdma_enable_snapshot

    def _require_disabled_tdma_bsi(self):
        callback = self.tdma_enable_snapshot
        if callback is None:
            raise Trap('Unsupported BSI passive timed slot: no explicit disabled-TDMA owner')
        try:
            enables = callback()
        except Exception as error:
            raise Trap('Unsupported BSI passive timed slot: TDMA enable snapshot unavailable') from error
        if (not isinstance(enables, dict) or any(
                type(enables.get(address)) is not int or enables[address] != 0
                for address in TDMA_BSI_ENABLE_ADDRESSES)):
            raise Trap('Unsupported BSI passive timed slot: actual TDMA BSI enable banks must both be known zero')
        return {address: enables[address] for address in TDMA_BSI_ENABLE_ADDRESSES}

    def _retain_passive_timed_slot(self, offset, value):
        if (self.base != BASE or self.control != 0xA7 or self.tx_phase != 'idle'
                or self.pair_count != 44 or set(self.write_controls) != CONTROL_OFFSETS
                or any(control != 20 and not (
                    port in PASSIVE_TIMED_SLOT_CONTROLS and control == PASSIVE_TIMED_SLOT_CONTROLS[port])
                    for port, control in self.write_controls.items())):
            raise Trap('Unsupported BSI passive timed slot: requires native A7 write-bank and complete known peers')
        enables = self._require_disabled_tdma_bsi()
        self.write_controls[offset] = value
        self.passive_timed_slot_controls[offset] = value
        self.passive_timed_slot_write_count += 1
        self.passive_timed_tdma_enables = enables

    def _access(self, address, width, direction):
        data_offsets = DATA_OFFSETS | (PASSIVE_TIMED_DATA_OFFSETS if self.tdma_enable_snapshot is not None else frozenset())
        if (type(address) is not int or address - self.base not in
                (data_offsets | CONTROL_OFFSETS | EVENT_ENABLE_MASKS.keys() | {0, 0x1A4})):
            raise Trap(f'Unknown essential BSI {direction}: address={address!r}, width={width!r}')
        expected = 4 if address - self.base in data_offsets else 2
        if type(width) is not int or width != expected:
            raise Trap(f'Unsupported BSI data access width: address={address:#010x}, width={width!r}')
        return address - self.base

    def _control_bank(self):
        return self.active_controls if self.control & 0x100 else self.write_controls

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        if offset == 0:
            return self.control
        if offset in EVENT_ENABLE_MASKS:
            if offset not in self.event_enables:
                raise Trap('BSI event enable has no prior native programmed value')
            return self.event_enables[offset]
        if offset in CONTROL_OFFSETS:
            if self.control & 0x100 and self.passive_timed_slot_write_count:
                raise Trap('Unsupported BSI active control read after passive timed programming: validation effects UNKNOWN')
            if offset not in self._control_bank():
                raise Trap('BSI slot control has no prior native programmed value')
            return self._control_bank()[offset]
        if offset == 0x1A4:
            if self.pair_count is None:
                raise Trap('BSI pair count has no prior native programmed value')
            return self.pair_count
        if self.control & 0x100:
            raise Trap('Unsupported BSI active-buffer data read')
        if offset not in self.registers:
            raise Trap('BSI write-buffer data has no prior native programmed value')
        return self.registers[offset]

    def write(self, address, width, value):
        offset = self._access(address, width, 'write')
        if offset in EVENT_ENABLE_MASKS:
            if type(value) is not int or value < 0 or value & ~EVENT_ENABLE_MASKS[offset]:
                raise Trap('Unsupported BSI event enable: reserved or invalid fields')
            if (self.pair_count != 44 or set(self.active_controls) != CONTROL_OFFSETS
                    or any(value != 20 and not (offset == 4 and value == IMMEDIATE_SLOT_CONTROL)
                           for offset, value in self.active_controls.items())):
                raise Trap('Unsupported BSI event enable: unknown or timed active slot configuration')
            if self.passive_timed_slot_write_count:
                self._require_disabled_tdma_bsi()
            self.event_enables[offset] = value
            return
        if offset == 0:
            if type(value) is not int or value < 0 or value & ~(PASSIVE_CONTROL_MASK | 8):
                raise Trap('Unsupported BSI control: immediate transfer or reserved fields')
            if value & 8:
                if value != IMMEDIATE_TRIGGER_CONTROL:
                    raise Trap('Unsupported BSI control: immediate transfer or reserved fields')
                self._transmit(value)
                return
            self.control = value
            self.tx_phase = 'control' if value == IMMEDIATE_STAGING_CONTROL else 'idle'
            self._post_timed_epoch = self._post_timed_timing_binding = None
            if value == IMMEDIATE_STAGING_CONTROL:
                self.active_data.pop(8, None)  # A new native request needs a fresh data store.
            return
        if offset in CONTROL_OFFSETS:
            if (offset in PASSIVE_TIMED_SLOT_CONTROLS
                    and type(value) is int and value == PASSIVE_TIMED_SLOT_CONTROLS[offset]):
                self._retain_passive_timed_slot(offset, value)
                return
            if offset == 4 and value == IMMEDIATE_SLOT_CONTROL and type(value) is int:
                if self.control != IMMEDIATE_STAGING_CONTROL or self.tx_phase != 'control':
                    raise Trap('Unsupported BSI immediate slot outside the native active staging sequence')
                if self.passive_timed_slot_write_count:
                    self._post_timed_peers()
                    epoch, tick, qbit, binding = self._post_timed_timing(first=True)
                    self._post_timed_epoch, self._post_timed_timing_binding = epoch, binding
                    self._post_timed_last_tick, self._post_timed_last_qbit = tick, qbit
                    self.post_timed_immediate_staging_count += 1
                self.active_controls[offset] = value
                self.tx_phase = 'data'
                return
            if type(value) is not int or value != 20:
                raise Trap('Unsupported BSI slot: only native inactive event20 is modeled')
            self._control_bank()[offset] = value
            self.tx_phase = 'idle'
            return
        if offset == 0x1A4:
            if type(value) is not int or value != 44:
                raise Trap('Unsupported BSI pair count: only native44-slot configuration is modeled')
            self.pair_count = value
            return
        if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
            raise Trap(f'Unsupported BSI data word: address={address:#010x}, value={value!r}')
        if offset not in DATA_OFFSETS:
            control_offset = offset - 4
            if (self.control != 0xA7 or self.tx_phase != 'idle' or self.pair_count != 44
                    or self.passive_timed_slot_controls.get(control_offset) != PASSIVE_TIMED_SLOT_CONTROLS[control_offset]
                    or self.write_controls.get(control_offset) != PASSIVE_TIMED_SLOT_CONTROLS[control_offset]):
                raise Trap('Unsupported BSI passive timed data: requires its prior native write-bank control')
        if self.passive_timed_slot_write_count and not self.control & 0x100:
            self._require_disabled_tdma_bsi()
        if self.control & 0x100:
            if (offset != 8 or self.control != IMMEDIATE_STAGING_CONTROL
                    or self.tx_phase != 'data'
                    or self.active_controls.get(4) != IMMEDIATE_SLOT_CONTROL):
                raise Trap('Unsupported BSI active-buffer data write')
            if self.passive_timed_slot_write_count:
                self._post_timed_peers()
                _, tick, qbit, _ = self._post_timed_timing()
                self._post_timed_last_tick, self._post_timed_last_qbit = tick, qbit
            self.active_data[offset] = value
            self.tx_phase = 'armed'
            return
        self.registers[offset] = value
        if offset not in DATA_OFFSETS:
            self.passive_timed_data_write_count += 1

    def _transmit(self, command):
        if (self.control != IMMEDIATE_STAGING_CONTROL or self.tx_phase != 'armed'
                or self.pair_count != 44 or set(self.active_controls) != CONTROL_OFFSETS
                or self.active_controls.get(4) != IMMEDIATE_SLOT_CONTROL
                or (not self.passive_timed_slot_write_count and any(
                    value != 20 for offset, value in self.active_controls.items() if offset != 4))
                or 8 not in self.active_data):
            raise Trap('Unsupported BSI immediate transfer: requires one fresh D0 word and known peer event provenance')
        post_timed = bool(self.passive_timed_slot_write_count)
        if post_timed:
            self._post_timed_peers()
            epoch, tick, qbit, _ = self._post_timed_timing()
        data = self.active_data[8]
        length = ((IMMEDIATE_SLOT_CONTROL >> 8) & 0x7F) + 1
        wire_value = data & ((1 << length) - 1)
        record = dict(sequence=self.transmission_count + 1, slot=0, device=0,
                      event_id=31, slot_control_word=IMMEDIATE_SLOT_CONTROL,
                      command_word=command, data_word=data, bit_length=length,
                      wire_value=wire_value,
                      bits_msb_first=tuple((wire_value >> bit) & 1 for bit in range(length - 1, -1, -1)),
                      wire_projection_classification='STRONG INFERENCE: length-limited low bits; MSB-first projection',
                      clock_divider=(2, 4, 6, 8)[(command >> 1) & 3],
                      clock_inverted=bool(command & 1),
                      chip_select_inverted=bool(command & 0x20),
                      chip_select_short_pulse=bool(command & 0x10))
        if post_timed:
            record['post_timed_provenance'] = dict(validation_epoch=list(epoch),
                last_instruction=tick, total_qbits=qbit,
                non_d0_possible_event_ids='only initialized20 or admitted timed0..11; no other immediate1F',
                active_timed_buffer_readback='UNKNOWN; no validation copy fabricated')
            self.post_timed_immediate_transmission_count += 1
        self.control = command & ~8  # IMOD is a write-only request, never a completion status.
        self.tx_phase = 'idle'
        self._post_timed_epoch = self._post_timed_timing_binding = None
        self.transmission_count += 1
        self.transmissions.append(record)
        if self.on_transmit is not None:
            self.on_transmit(deepcopy(record))

    def receive_snapshot(self):
        """Report the live write-bank fields the native receive proof reads."""
        return dict(
            data_registers={self.base + offset: value for offset, value in self.registers.items()},
            control=self.control, pair_count=self.pair_count,
            write_controls={self.base + offset: value for offset, value in self.write_controls.items()},
            passive_timed_slot_configuration=dict(
                enabled=self.tdma_enable_snapshot is not None,
                control_write_count=self.passive_timed_slot_write_count,
                selected_bank='active' if self.control & 0x100 else 'write'))

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: retained BSI data with configured virtual cold-boot inputs',
                    configured_boot_data=self.boot_data, configured_boot_aux=self.boot_aux,
                    data_registers={self.base + offset: value for offset, value in self.registers.items()},
                    control=self.control, pair_count=self.pair_count,
                    inactive_write_controls={self.base + offset: value
                                             for offset, value in self.write_controls.items() if value == 20},
                    inactive_active_controls={self.base + offset: value
                                              for offset, value in self.active_controls.items() if value == 20},
                    write_controls={self.base + offset: value for offset, value in self.write_controls.items()},
                    active_controls={self.base + offset: value for offset, value in self.active_controls.items()},
                    active_data_registers={self.base + offset: value for offset, value in self.active_data.items()},
                    programmed_event_enables={self.base + offset: value
                                              for offset, value in self.event_enables.items()},
                    passive_timed_slot_configuration=dict(
                        enabled=self.tdma_enable_snapshot is not None,
                        captured_controls={self.base + offset: value
                                           for offset, value in self.passive_timed_slot_controls.items()},
                        control_write_count=self.passive_timed_slot_write_count,
                        extended_data_write_count=self.passive_timed_data_write_count,
                        tdma_enables_at_last_control_write=dict(self.passive_timed_tdma_enables),
                        selected_bank='active' if self.control & 0x100 else 'write',
                        scope='exact D0..D19 bounded receive-batch formats under known disabled TDMA BSI banks; '
                              'no validation, active-bank readback, timed transmission or RF result'),
                    post_timed_immediate=dict(
                        timing_owner_configured=getattr(self, 'tdma_timing_snapshot', None) is not None,
                        staging_count=getattr(self, 'post_timed_immediate_staging_count', 0),
                        transmission_count=getattr(self, 'post_timed_immediate_transmission_count', 0),
                        staged_validation_epoch=(list(self._post_timed_epoch)
                            if getattr(self, '_post_timed_epoch', None) is not None else None),
                        scope='fresh direct D0 control/data with non-immediate peer possibilities and stable actual validation epoch; '
                              'no exact active timed readback, validation copy, timed transfer or RF result'),
                    timed_events='unsupported; enable writes do not generate events or automatic validation updates',
                    transmit_phase=self.tx_phase, transmission_count=self.transmission_count,
                    recent_transmissions=[dict(deepcopy(record), bits_msb_first=list(record['bits_msb_first']))
                                          for record in self.transmissions],
                    transmit_timing='EMULATOR POLICY: atomic digital stream capture; no physical serial timing',
                    physical_reset_contents='UNKNOWN', rf_responses='unsupported',
                    controls_and_transfers='inactive configuration and bounded D0 immediate TX; other active transfers unsupported')
