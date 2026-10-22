"""Observe the original source1 command80 store without inventing status.

The physical command meaning is unknown. Native flag clearing, delay, gate
release and return remain original instructions; no CPU or guest RAM is written.
"""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from .source1_geometry import fields, keys as geometry_keys, frame_sp, same_owner, current_depth

POLICY = 'ot756-source1-native-80-write-observation-v2'
BASE, WRITE, POST = 0x06000800, 0x03B429EE, 0x03B429F0
SP, LR, FLAG = 0x3C2D8, 0x16EEB, 0x03163E05
GATE, SHADOW = 0x060028C0, 0x03166B1E
FRAME_WORDS = (0x06004000, LR, 0x06002800, 0x16E57)
CODE_SPANS = (
    (0x03B429D6, 0xB429D6, 0x26),  # Complete conditional command helper.
    (0x03B42A10, 0xB42A10, 0xC),  # Native flag base, gate and command literals.
    (0x16ECC, 0xFD6428, 0x9C),     # Native source1 helper and literal pools.
    (0x120E0, 0xFD163C, 0x10),     # Its actual Thumb/ARM bridge and target.
    (0x03C00960, 0xC00960, 0x10),
    (0x03C009F8, 0xC009F8, 8),
    (0x03BB9BB8, 0xBB9BB8, 0x4A), # Native delay helper; no new completion.
    (0x03BB9C2C, 0xBB9C2C, 4),
)
RECORD_KEYS = {'sequence','generation','tcb','sp','lr','ticks','epoch','value','flag_after'}


class Source1PowerCommand:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        self.calls = 0
        self.history = deque(maxlen=32)
        self.receipt = None

    def owns_site(self, address):
        from .frame_clock import Source1PeriodicClock
        clock=getattr(self.machine.board,'frame_clock',None)
        return (type(address) is int and address==BASE and self.machine.context()['pc']==WRITE
                and type(clock) is Source1PeriodicClock and clock.machine is self.machine
                and clock.phase in ('ack-pending','ack-ready') and clock.handler is not None)

    def _fail(self, reason):
        raise Trap(f'OT756 source1 command80: {reason}; {self.machine.context()}')

    @staticmethod
    def _int(value):
        return type(value) is int and value >= 0

    def _code(self):
        image = getattr(self.machine, 'firmware', None)
        data, raw = getattr(image, 'data', None), getattr(image, 'file_data', None)
        immutable = type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        cached = self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached) != 4
                or image is not cached[0] or data is not cached[1] or raw is not cached[2]
                or immutable is not cached[3]):
            self._fail('image/raw owner changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256 or data is not raw and data != raw
                    or not immutable and getattr(image, 'sha256', None) != IMAGE_SHA256):
                self._fail('unsupported actual immutable image')
            self.firmware = (image, data, raw, immutable)
        if self.machine.remapped is not True:
            self._fail('native copied helper lifetime ended')
        for address, offset, size in CODE_SPANS:
            original = data[offset:offset+size]
            if len(original) != size or self.machine.read(address, size) != original:
                self._fail(f'original helper/bridge/delay/literal identity at {address:#x}')

    def _source(self, *, write=False, active=True):
        from .frame_clock import Source1PeriodicClock, SOURCE, OWNER
        from .interrupts import InterruptController, SOURCE_MASK
        from .timers import Timers
        b = self.machine.board
        clock, irq = getattr(b, 'frame_clock', None), b.interrupts
        if (getattr(b, 'frame_power', None) is not self or b.machine is not self.machine
                or type(clock) is not Source1PeriodicClock or clock.machine is not self.machine
                or type(self.machine.profile.virtual_periodic_clock) is not bool
                or self.machine.profile.virtual_periodic_clock is not True):
            self._fail('opted-in Board/source1 ownership changed')
        lease = self.machine.device_transaction
        if write:
            if lease is not None and (type(lease) is not tuple or len(lease) != 3
                    or lease[0] is not b or type(lease[1]) is not int or type(lease[2]) is not int
                    or (lease[1], lease[2]) != (BASE, BASE+2)):
                self._fail('only the exact native Board STRH lease is owned')
            # Same typed hardware proof as clock._hardware, with only this exact
            # live Board write exception. Never clear the Core lease or call a
            # normal validator that intentionally requires lease=None.
            if (type(b.timers) is not Timers or type(irq) is not InterruptController
                    or type(irq.owners) is not dict or irq.owners.get(SOURCE) != OWNER
                    or type(irq.depth) is not int or not 0 <= irq.depth <= 0xFFFF
                    or any(type(v) is not int or not 0 <= v <= SOURCE_MASK for v in (irq.mask, irq.causes))
                    or type(irq.configuration) is not list or len(irq.configuration) != 28
                    or type(irq.configuration[SOURCE]) is not int or irq.configuration[SOURCE] != 0x13
                    or type(irq.initialization_control) is not int or irq.initialization_control != 0
                    or type(irq.fiq_selection) is not int or irq.fiq_selection != 0
                    or clock._word(0x3C30C) != 0x16E35):
                self._fail('typed source1 installation/counter/controller changed')
            clock._structure(); clock._clock(); clock._code(); clock._setup()
        else:
            if lease is not None:
                self._fail('archive cannot adopt a live/foreign bus lease')
            try:
                clock.validate_state()
            except ValueError as error:
                self._fail(f'invalid source1 owner: {error}')
        if active:
            if clock.phase not in ('ack-pending', 'ack-ready') or clock.handler is None:
                self._fail('owned native source1 handler required')
            clock._handler(clock.handler)
            if not irq.mask & (1 << SOURCE):
                self._fail('native dispatcher source1 in-service mask was removed')
            if not clock._ram(SHADOW, 2) or self.machine.read(SHADOW, 2) != b'\1\0':
                self._fail('native source1 bit0 shadow is not1')
        return clock

    def _context(self, clock, pc):
        from .power import PowerControl
        from .aux_serial_config import AuxSerialConfig
        from .platform_services import StartupSample
        c, cpu, b = self.machine.context(), self.machine.cpu, self.machine.board
        if (c['pc'] != pc or c['state'] != 'Thumb' or c['mode'] != 0x13
                or c['sp'] != frame_sp(clock,SP) or c['lr'] != LR or not current_depth(clock)
                or cpu.reg(0) != 0x80 or cpu.reg(1) != BASE or cpu.reg(2) != 0x10
                or cpu.reg(4) != GATE or cpu.reg(5) != SHADOW or cpu.reg(7) != 0x06002800
                or cpu.reg(8) != 0x3C2FC or cpu.reg(10) != clock.handler['stack_base']
                or type(b.interrupts.depth) is not int or b.interrupts.depth != 1):
            self._fail('native STRH/register/current-frame/gate1 context changed')
        sp=frame_sp(clock,SP)
        if (not clock._ram(sp, 16) or self.machine.read(sp, 16) !=
                b''.join(value.to_bytes(4, 'little') for value in FRAME_WORDS)):
            self._fail('original command/helper saved words changed')
        if not clock._ram(FLAG, 1):
            self._fail('native consumed flag byte extent')
        flag = self.machine.read(FLAG, 1)[0]
        if flag & 0x10:
            self._fail('original branch has not retired its flag-bit clear')
        if (type(b.power) is not PowerControl or b.power.machine is not self.machine
                or b.power.phase != 'idle' or b.power.pending is not None or b.power.owner is not None
                or type(b.aux_serial_config) is not AuxSerialConfig
                or b.aux_serial_config.machine is not self.machine or b.aux_serial_config.owner is not None
                or type(b.startup_sample) is not StartupSample
                or b.startup_sample.machine is not self.machine or b.startup_sample.active
                or type(b.configuration.get(BASE)) is not int or b.configuration[BASE] != 0x14):
            self._fail('shared BASE still belongs to another live transaction or lacks init14')
        b.aux_serial_config.cold_access()  # Pure step ownership; safe with this live Board STRH lease.
        return flag

    def _structure(self):
        if (set(vars(self)) != {'machine','firmware','calls','history','receipt'}
                or not self._int(self.calls) or type(self.history) is not deque
                or self.history.maxlen != 32 or len(self.history) != min(self.calls, 32)
                or (self.receipt is None) != (self.calls == 0)):
            self._fail('invalid scalar command journal structure')
        previous = None
        for index, record in enumerate(self.history):
            if (type(record) is not dict or set(record) != geometry_keys(RECORD_KEYS,record)
                    or any(not self._int(value) for value in record.values())
                    or record['sequence'] != self.calls-len(self.history)+index+1
                    or record['generation'] < record['sequence']
                    or record['sp'] != frame_sp(self.machine.board.frame_clock,SP,record) or record['lr'] != LR
                    or not 0x1A3C <= record['tcb'] < 0x26BC or (record['tcb']-0x1A3C) % 0x40
                    or not 0 < record['epoch'] <= record['ticks'] or record['value'] != 0x80
                    or not 0 <= record['flag_after'] <= 0xFF or record['flag_after'] & 0x10
                    or previous is not None and (record['generation'] <= previous['generation']
                        or record['ticks'] < previous['ticks'] or record['epoch'] < previous['epoch'])):
                self._fail('invalid typed retired command record')
            previous = record
        if self.receipt is not None and (type(self.receipt) is not dict
                or any(type(value) is not int for value in self.receipt.values())
                or self.receipt != self.history[-1]):
            self._fail('latest original-store scalar receipt changed')

    def _history_time(self, clock):
        from .frame_clock import PERIOD
        if self.calls > clock.generation or self.calls and type(clock.arm) is not dict:
            self._fail('command history has no retained arm witness')
        for record in self.history:
            if (record['ticks'] > clock.last_ticks or record['epoch'] > clock.last_epoch
                    or record['generation'] > clock.generation
                    or record['generation'] > (record['ticks']-clock.arm['ticks'])//PERIOD
                    or record['ticks'] < clock.arm['ticks'] or record['epoch'] < clock.arm['epoch']):
                self._fail('command record predates its source1 generation or exceeds time')

    def write(self, address, width, value):
        if (type(address) is not int or type(width) is not int or address != BASE
                or width != 2 or type(value) is not int or value != 0x80):
            self._fail('only the exact original halfword command80 is owned')
        self._structure(); self._code()
        clock = self._source(write=True)
        flag = self._context(clock, WRITE)
        self._history_time(clock)
        if self.receipt is not None and self.receipt['generation'] >= clock.generation:
            self._fail('original command already accepted in this source1 generation')
        record = dict(sequence=self.calls+1, generation=clock.generation,
            tcb=clock.handler['tcb'], sp=frame_sp(clock,SP), lr=LR,
            ticks=clock.last_ticks, epoch=clock.last_epoch, value=0x80, flag_after=flag,
            **fields(clock.handler))
        self.history.append(record); self.calls += 1; self.receipt = dict(record)
        self.machine.trace('source1_power_command', 'native_command80_accepted', **record)

    def read(self, address, width):
        self._fail(f'no status/read backing is supplied at {address:#x} width={width}')

    def validate_state(self):
        try:
            self._structure()
            if not self.calls:
                return
            clock = self._source(active=False)
            self._history_time(clock)
            c = self.machine.context()
            if c['state'] == 'Thumb' and c['mode'] == 0x13 and c['pc'] in (WRITE, POST):
                if c['pc'] == WRITE and self.receipt['generation'] == clock.generation:
                    self._fail('accepted original STRH has not retired')
                if c['pc'] == POST:
                    self._code()
                    clock = self._source()
                    self._context(clock, POST)
                    if (self.receipt['generation'] != clock.generation
                            or self.receipt['tcb'] != clock.handler['tcb']
                            or not same_owner(clock,SP,self.receipt)):
                        self._fail('native post-STRH receipt owner changed')
        except Trap as error:
            raise ValueError(str(error)) from error

    def summary(self):
        return dict(policy=POLICY, calls=self.calls, history=deepcopy(list(self.history)),
            receipt=deepcopy(self.receipt),
            coverage='exact source1 command80 store observation; physical command meaning UNKNOWN',
            effects='no status/ready, time, guest RAM/CPU, callback, queue or scheduler mutation')
