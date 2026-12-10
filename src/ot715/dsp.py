"""OT-715 offline DSP power handshake and abstract frame-phase snapshots.

The original ARM/Thumb callers still request, poll and release the registers.
Revision identity, delays and frame frequency are provisional HLE choices;
this device does not execute a DSP or implement radio/network operation.
"""
from phoneemu.errors import Trap


def packed_frame_components(frames):
    """Encode T1, T2 and T3 from the abstract number of elapsed frames."""
    # The original readers extract 11 bits of T1. Its rollover period is
    # divisible by both 26 and 51, so T2 and T3 wrap with the packed counter.
    t1 = (frames // 1326) & 0x07FF
    half, low = divmod(frames % 26, 13)
    # Native T2 is low4 + 13*bit4. Bits10:8 use the same whole-frame phase
    # in the offline model.
    packed_t2 = low | (half << 4) | (half << 8)
    return t1, packed_t2, frames % 51


class DspControl:
    POWER_CONTROL = 0x06000800
    POWER_STATUS = 0x06000804
    POWER_CONFIG = 0x06000814
    REVISION = 0x0600403C
    FRAME_COUNTER_LOW = 0x06006000
    FRAME_COUNTER_HIGH = 0x06006004
    FRAME_T1 = 0x06006030
    FRAME_T2 = 0x06006038
    FRAME_T3 = 0x06006040
    FRAME_COMPONENTS = (FRAME_T1, FRAME_T2, FRAME_T3)
    FRAME_STATUS = 0x06006028
    FRAME_REQUEST = 0x06006048
    SUPPORTED_REVISION = 0x1043
    REGISTERS = (POWER_CONTROL, POWER_STATUS, POWER_CONFIG, REVISION,
                 FRAME_STATUS, FRAME_REQUEST, FRAME_COUNTER_LOW, FRAME_COUNTER_HIGH,
                 FRAME_T1, FRAME_T2, FRAME_T3)
    MMIO_RANGES = tuple((address, address + 2) for address in REGISTERS)
    COMPONENT_READ_SITES = {
        FRAME_T1: (0x55B6, 0x5680, 0x56EC, 0x6242, 0x63E2),
        FRAME_T2: (0x55B4, 0x55BA, 0x5682, 0x56EA, 0x56F0),
        FRAME_T3: (0x55B8, 0x5686, 0x56EE),
    }

    def __init__(self, trace=None, context=None, *, offline=False,
                 power_ticks=2, aux_power_ticks=2, snapshot_ticks=1, phase_ticks=1):
        if type(offline) is not bool:
            raise ValueError('OT715 offline DSP selection must be boolean')
        for name, value in (('power_ticks', power_ticks), ('aux_power_ticks', aux_power_ticks),
                            ('snapshot_ticks', snapshot_ticks),
                            ('phase_ticks', phase_ticks)):
            if type(value) is not int or value <= 0:
                raise ValueError(f'OT715 DSP {name} must be a positive integer')
        self.offline = offline
        self.trace, self.context = trace, context
        self.power_ticks, self.snapshot_ticks, self.phase_ticks = power_ticks, snapshot_ticks, phase_ticks
        self.aux_power_ticks = aux_power_ticks
        self.ticks = 0
        self.power_control = None
        self.auxiliary_command = None
        self.power_config = 0 if offline else None
        self.power_running = False
        self.power_due = self.power_target = None
        self.aux_power_running = False
        self.aux_power_due = self.aux_power_target = None
        self.aux_power_transitions = 0
        # Optional host storage for the existing snapshot latch. Native bus
        # writes and Python observers share these fields immediately; clocks
        # and completions remain owned by advance(). Neither handle is saved.
        self._frame_latch = None
        self._frame_latch_revoke = None
        self.frame_requested = False
        self.frame_due = None
        self.frame_word = 0
        self.power_transitions = self.frame_snapshots = 0
        self.idle_request = None
        self.idle_restore = None
        self.shutdown_request = None

    @property
    def frame_requested(self):
        latch = self._frame_latch
        return bool(latch.requested) if latch is not None else self.__dict__['frame_requested']

    @frame_requested.setter
    def frame_requested(self, value):
        latch = self.__dict__.get('_frame_latch')
        if latch is not None:
            if type(value) is not bool:
                self.bind_frame_latch(None)
            else:
                latch.requested = int(value)
        self.__dict__['frame_requested'] = value

    @property
    def frame_word(self):
        latch = self._frame_latch
        return latch.word if latch is not None else self.__dict__['frame_word']

    @frame_word.setter
    def frame_word(self, value):
        latch = self.__dict__.get('_frame_latch')
        if latch is not None:
            if type(value) is not int or not 0 <= value <= 0xffff:
                self.bind_frame_latch(None)
            else:
                latch.word = value
        self.__dict__['frame_word'] = value

    @property
    def frame_due(self):
        latch = self._frame_latch
        if latch is not None:
            return latch.due if latch.due_valid else None
        return self.__dict__['frame_due']

    @frame_due.setter
    def frame_due(self, value):
        latch = self.__dict__.get('_frame_latch')
        if latch is not None:
            if value is not None and (type(value) is not int or not 0 <= value < 1 << 64):
                self.bind_frame_latch(None)
            else:
                latch.due, latch.due_valid = (0, 0) if value is None else (value, 1)
        self.__dict__['frame_due'] = value

    def sync_frame_latch(self):
        """Copy live shared values to the existing serialized field names."""
        if self._frame_latch is not None:
            self.__dict__.update(frame_requested=self.frame_requested,
                                 frame_word=self.frame_word, frame_due=self.frame_due)

    def bind_frame_latch(self, values, *, revoke=None, restored=False):
        """Bind optional host storage without changing the device state.

        State graphs restore the original dictionary fields directly. Their
        rebind selects those fields, rather than the constructor's fresh latch.
        Unrepresentable diagnostic assignments keep ordinary Python storage.
        """
        if not restored:
            self.sync_frame_latch()
        previous = self._frame_latch_revoke
        if previous is not None:
            previous()
        self._frame_latch = self._frame_latch_revoke = None
        requested, word, due = (self.__dict__[name] for name in
                                ('frame_requested', 'frame_word', 'frame_due'))
        if values is None:
            return True
        if (type(requested) is not bool or type(word) is not int or not 0 <= word <= 0xffff
                or due is not None and (type(due) is not int or not 0 <= due < 1 << 64)):
            return False
        values.requested, values.word = int(requested), word
        values.due, values.due_valid = (0, 0) if due is None else (due, 1)
        self._frame_latch, self._frame_latch_revoke = values, revoke
        return True

    def record_frame_latch_write(self, value, *, context, ticks, due=None, aborted=False):
        """Publish an already applied native store's original diagnostic event.

        The shared latch changed at the architectural store, before any later
        observer. Replaying write() here would apply it twice. The journal
        supplies the original context/time even if more instructions ran.
        """
        if self.trace:
            fields = dict(context, ticks=ticks)
            if value == 1:
                self.trace('dsp', 'frame_request', **fields, due=due)
            else:
                self.trace('dsp', 'frame_release', **fields, aborted=aborted)

    @classmethod
    def contains(cls, address):
        return any(start <= address < end for start, end in cls.MMIO_RANGES)

    handles = contains

    def _event(self, event, **fields):
        if self.trace:
            context = dict(self.context()) if self.context else {}
            self.trace('dsp', event, **(context | dict(ticks=self.ticks) | fields))

    def _check(self, address, width):
        if address not in self.REGISTERS or width != 2:
            raise Trap(f'OT715 DSP unsupported register/width {address:#010x}/{width}')

    def _require_offline(self, address):
        if not self.offline:
            raise Trap(f'OT715 DSP/frame response at {address:#010x} requires explicit offline profile')

    def read(self, address, width):
        self._check(address, width)
        if address == self.POWER_CONTROL and self.power_control is not None:
            return self.power_control
        if address == self.POWER_CONFIG and self.power_config is not None:
            return self.power_config
        self._require_offline(address)
        if address == self.REVISION:
            return self.SUPPORTED_REVISION
        if address == self.POWER_STATUS:
            return int(self.power_running) | (int(self.aux_power_running) << 1)
        if address in (self.FRAME_COUNTER_LOW, self.FRAME_COUNTER_HIGH):
            # Original copied 000056D4 combines high/low halfwords into a
            # u32. Use the same abstract frame domain as phase snapshots;
            # no physical GSM rate or network synchronization is asserted.
            frames = (self.ticks // self.phase_ticks // 8) & 0xFFFFFFFF
            return (frames >> (16 if address == self.FRAME_COUNTER_HIGH else 0)) & 0xFFFF
        if address in self.COMPONENT_READ_SITES:
            if self.context:
                context = self.context()
                if (context.get('pc') not in self.COMPONENT_READ_SITES[address]
                        or context.get('state') != 'Thumb'):
                    raise Trap(f'OT715 frame component has an unverified consumer at '
                               f'{context.get("pc", 0):#010x}, register={address:#010x}')
            frames = self.ticks // self.phase_ticks // 8
            return packed_frame_components(frames)[self.FRAME_COMPONENTS.index(address)]
        if address == self.FRAME_STATUS:
            return self.frame_word
        if address == self.FRAME_REQUEST:
            return int(self.frame_requested)
        raise Trap(f'OT715 DSP register has no established initial value: {address:#010x}')

    def write(self, address, width, value):
        self._check(address, width)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT715 DSP register write must fit a halfword')
        if address == self.POWER_CONFIG:
            previous, self.power_config = self.power_config, value
            self._event('power_config', value=value, previous=previous,
                        confidence='observed RMW storage; offline reset zero TENTATIVE')
            return
        if address == self.POWER_CONTROL:
            if value == 1 and self.shutdown_request is not None:
                self._require_offline(address)
                self.shutdown_request()
                # The verified native final power cut retires an already-off
                # auxiliary request. No elapsed time, completion or RX is added.
                self.aux_power_due = self.aux_power_target = None
                self.power_control = value
                self._event('power_cut_request', value=value,
                            confidence='owned native final command; CPU stops at committed successor')
                return
            if value in (0x10, 0x20):
                self._require_offline(address)
                if self.aux_power_due is not None:
                    raise Trap('OT715 auxiliary power command during a pending transition')
                # B274 polls status bit1 clear after 10. B3F6/B422 issue
                # 10/20, delay, cache 0/1 and return. This domain is separate
                # from DSP bit0; command10 must not stop the ARM CPU.
                self.power_control = value
                self.aux_power_target = value == 0x20
                self.aux_power_due = self.ticks + self.aux_power_ticks
                self._event('aux_power_request', value=value,
                            running_target=self.aux_power_target, due=self.aux_power_due,
                            confidence='native command pair; HLE delayed status bit1')
                return
            if value == 4:
                self._require_offline(address)
                if self.idle_restore is None:
                    raise Trap('OT715 power-restore command requires its verified native consumer')
                self.idle_restore()
                self.power_control = value
                self._event('restore_control', value=value)
                return
            if value == 2:
                self._require_offline(address)
                if self.idle_request is None:
                    raise Trap('OT715 power-idle command requires its verified native consumer')
                self.idle_request()
                self.power_control = value
                self._event('idle_request', value=value)
                return
            if value in (0x100, 0x200):
                # Original 03CF081C brackets its C300-bank setup with these
                # disjoint strobes and native delays. They do not request the
                # 0040/0080 handshake's status bit0. Preserve the command;
                # do not invent auxiliary status, clock rates or completion.
                self._require_offline(address)
                self.power_control = self.auxiliary_command = value
                self._event('auxiliary_command', value=value,
                            confidence='CONFIRMED strobe; other domain effects UNKNOWN')
                return
            if value == 0x14:
                # Real early bootstrap stores this before the first revision
                # read. Its additional clock/reset fields are not decoded.
                if self.power_due is not None:
                    raise Trap('OT715 DSP early configuration during a pending power transition')
                self.power_control = value
                self._event('early_configuration', value=value,
                            confidence='CONFIRMED write; other domain effects UNKNOWN')
                return
            if value not in (0x40, 0x80):
                raise Trap(f'OT715 DSP unsupported power command {value:#06x}')
            self._require_offline(address)
            if self.power_due is not None:
                raise Trap('OT715 DSP power command during a pending transition')
            self.power_control = value
            self.power_target = value == 0x80
            self.power_due = self.ticks + self.power_ticks
            self._event('power_request', value=value, running_target=self.power_target,
                        due=self.power_due, confidence='native handshake; HLE delayed transition')
            return
        if address == self.FRAME_REQUEST:
            self._require_offline(address)
            if value not in (0, 1):
                raise Trap(f'OT715 frame snapshot unsupported request {value:#06x}')
            if value == 1:
                if self.frame_requested:
                    raise Trap('OT715 frame snapshot requested before prior release')
                self.frame_requested = True
                self.frame_word = 0
                self.frame_due = self.ticks + self.snapshot_ticks
                self._event('frame_request', due=self.frame_due)
            else:
                aborted = self.frame_due is not None
                self.frame_requested = False
                self.frame_due = None
                self.frame_word = 0
                self._event('frame_release', aborted=aborted)
            return
        raise Trap(f'OT715 DSP write to unmodeled/read-only register {address:#010x}')

    def advance(self, ticks):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT715 DSP advancement must be nonnegative integer ticks')
        self.ticks += ticks
        if self.power_due is not None and self.ticks >= self.power_due:
            completed_at = self.power_due
            self.power_running = self.power_target
            self.power_target = self.power_due = None
            self.power_transitions += 1
            self._event('power_complete', running=self.power_running, completed_at=completed_at)
        if self.aux_power_due is not None and self.ticks >= self.aux_power_due:
            completed_at = self.aux_power_due
            self.aux_power_running = self.aux_power_target
            self.aux_power_target = self.aux_power_due = None
            self.aux_power_transitions += 1
            self._event('aux_power_complete', running=self.aux_power_running,
                        completed_at=completed_at)
        if self.frame_due is not None and self.ticks >= self.frame_due:
            completed_at = self.frame_due
            # Abstract offline timebase, not a claimed GSM symbol/frame rate.
            # Sampling the deadline preserves bulk/split advancement behavior.
            phases = completed_at // self.phase_ticks
            phase, counter = phases & 7, (phases >> 3) & 0xFFF
            self.frame_word = 0x8000 | (phase << 12) | counter
            self.frame_due = None
            self.frame_snapshots += 1
            self._event('frame_snapshot', phase=phase, counter=counter,
                        value=self.frame_word, completed_at=completed_at,
                        confidence='HLE advancing phase/counter; physical frequency UNKNOWN')

    def snapshot(self):
        return dict(offline=self.offline, ticks=self.ticks,
                    revision=self.SUPPORTED_REVISION if self.offline else None,
                    power_control=self.power_control, power_config=self.power_config,
                    auxiliary_command=self.auxiliary_command,
                    power_running=self.power_running, power_due=self.power_due,
                    power_target=self.power_target, power_transitions=self.power_transitions,
                    aux_power_running=self.aux_power_running, aux_power_due=self.aux_power_due,
                    aux_power_target=self.aux_power_target,
                    aux_power_transitions=self.aux_power_transitions,
                    frame_requested=self.frame_requested, frame_due=self.frame_due,
                    frame_word=self.frame_word, frame_snapshots=self.frame_snapshots,
                    frame_counter=(self.ticks // self.phase_ticks // 8) & 0xFFFFFFFF if self.offline else None,
                    power_ticks=self.power_ticks, aux_power_ticks=self.aux_power_ticks,
                    snapshot_ticks=self.snapshot_ticks,
                    phase_ticks=self.phase_ticks,
                    limitation='offline handshake only; no DSP execution or physical frame-rate claim')
