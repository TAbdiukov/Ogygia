"""Guarded virtual completion of the original cold and normal shutdown callers.

Only original command10 -> bit1 polling -> command1 is owned. Two raw ticks
are investigation policy, not recovered power silicon timing or readiness.
"""
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-native-cold-shutdown-virtual-prepare-v1'
BASE, STATUS = 0x06000800, 0x06000804
PREPARE_PC, STATUS_PC, OFF_PC = 0x03B4279A, 0x03B427A6, 0x03B427AE
ENTRY_LR, POLL_LR = 0x03B48A05, 0x03BB9C01
NORMAL_ENTRY_LR = 0x03B39E33
ENTRY_LRS = (ENTRY_LR, NORMAL_ENTRY_LR)
PREPARE_TICKS = 2
CODE_START, CODE_RAW, CODE_SIZE = 0x03B42790, 0xB42790, 0x24


class PowerControl:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None  # Host-only immutable-image cache, reconstructed after load.
        self.phase = 'idle'
        self.owner = None
        self.pending = None
        self.ready_observed = False
        self.elapsed_ticks = self.epochs = 0
        self.started_ticks = self.started_epoch = None
        self.prepared_ticks = self.prepared_epoch = None
        self.off_ticks = self.off_epoch = None

    @staticmethod
    def handles(address):
        return address in (BASE, STATUS)

    def _fail(self, reason):
        raise Trap(f'OT756 cold power: {reason}; {self.machine.context()}')

    def _ram(self, address, size):
        from .machine import LOW_RAM_END, MAIN_RAM_END
        return (type(address) is int and any(start <= address and address+size <= end
                for start, end in ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                and any(region.base <= address and address+size <= region.base+region.size
                        and 'w' in region.permissions for region in self.machine.memory.descriptors))

    def _image_code(self, caller=ENTRY_LR):
        firmware = getattr(self.machine, 'firmware', None)
        if self.firmware is None:
            if firmware is None or firmware.sha256 != IMAGE_SHA256:
                self._fail('unsupported image identity')
            self.firmware = firmware
        if (firmware is not self.firmware
                or not (type(firmware) is FirmwareImage and type(firmware.data) is bytes
                        and type(firmware.file_data) is bytes) and firmware.sha256 != IMAGE_SHA256):
            self._fail('image object/identity changed')
        # Full original noreturn routine, its two hardware-address literals,
        # and the native cold-admission caller must all retain byte identity.
        ranges = ((CODE_START, CODE_RAW, CODE_SIZE),
                                      (0x03B42820, 0xB42820, 8),
                                      (0x03B48A00, 0xB48A00, 4),
                                      (0x03BB9BB8, 0xBB9BB8, 0x4A),
                                      (0x03BB9C2C, 0xBB9C2C, 4))
        if caller == NORMAL_ENTRY_LR:
            # Original B39D7C cleanup ends in BL B42790 at B39E2E. Its
            # complete caller body and consumed literal words remain intact.
            ranges += ((0x03B39D7C, 0xB39D7C, 0xB8),
                       (0x03B39EA0, 0xB39EA0, 4), (0x03B39EAC, 0xB39EAC, 4))
        for address, offset, size in ranges:
            if self.machine.read(address, size) != firmware.data[offset:offset+size]:
                self._fail(f'original shutdown/caller/literal identity at {address:#x}')

    def _context(self, address, width, pc, lr, value=None):
        context = self.machine.context()
        expected_lr = ENTRY_LRS if pc == PREPARE_PC else (lr,)
        if (width != 2 or context['pc'] != pc or context['lr'] not in expected_lr
                or context['state'] != 'Thumb' or context['mode'] != 0x13):
            transaction = f'{address:#010x} width={width}'
            if value is not None:
                transaction += f' value={value:#x}'
            self._fail(f'unsupported halfword command/status context {transaction}')
        sp = context['sp']
        if (sp & 3 or not self._ram(sp, 16)
                or self.machine.cpu.reg(4) != 0x060028C0
                or self.machine.cpu.reg(5) != BASE
                or self.machine.board.configuration.get(BASE) != 0x14):
            self._fail('native shutdown frame, registers or prior initialization ownership')
        caller = int.from_bytes(self.machine.read(sp+12, 4), 'little')
        if caller not in ENTRY_LRS or pc == PREPARE_PC and caller != context['lr']:
            self._fail('original shutdown caller and saved return')
        self._image_code(caller)
        depth = self.machine.board.interrupts.depth
        if self.owner is None:
            if pc != PREPARE_PC or not 1 <= depth <= 0xFFFF:
                self._fail('shutdown prepare lacks native gate acquisition')
        elif (sp != self.owner['sp']
                or depth != self.owner['entry_gate_depth'] - (pc != PREPARE_PC)):
            self._fail('native shutdown stack/gate ownership changed')
        # BB9BEE returns with POP{r4,r5,pc}; the last nested BL at BB9BFC
        # leaves volatile LR=BB9C01. It does not retain the outer BL's LR.
        # The still-live shutdown frame remains the independent caller guard.
        return context

    def write(self, address, width, value):
        from . import card_channel_pulse
        if card_channel_pulse.owns_site(self.machine, address, value):
            return card_channel_pulse.write(self.machine, address, width, value)
        if address != BASE:
            self._fail(f'unimplemented power write {address:#x} width={width} value={value:#x}')
        if self.machine.context()['pc'] == PREPARE_PC:
            context = self._context(address, width, PREPARE_PC, ENTRY_LR, value)
            if type(value) is not int or value != 0x10 or self.phase != 'idle':
                self._fail('unsupported prepare value or overlapping cold shutdown')
            self.owner = dict(sp=context['sp'], entry_gate_depth=self.machine.board.interrupts.depth)
            self.pending = dict(remaining_ticks=PREPARE_TICKS)
            self.phase = 'preparing'
            self.started_ticks, self.started_epoch = self.elapsed_ticks, self.epochs
            return
        self._context(address, width, OFF_PC, POLL_LR, value)
        if (type(value) is not int or value != 1 or self.phase != 'prepared'
                or self.pending is not None or not self.ready_observed):
            self._fail('off command requires completed prepare and native zero-busy observation')
        self.phase = 'off'
        self.off_ticks, self.off_epoch = self.elapsed_ticks, self.epochs

    def read(self, address, width):
        if address != STATUS:
            self._fail(f'unimplemented power read {address:#x} width={width}')
        self._context(address, width, STATUS_PC, POLL_LR)
        if self.phase == 'preparing':
            return 2
        if self.phase == 'prepared':
            self.ready_observed = True
            return 0
        self._fail('status read has no owned cold-shutdown preparation')

    def advance(self, ticks):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT756 power ticks must be a nonnegative integer')
        if not ticks:
            return
        self.elapsed_ticks += ticks
        self.epochs += 1
        if self.pending is None:
            return
        self.pending['remaining_ticks'] = max(0, self.pending['remaining_ticks']-ticks)
        if not self.pending['remaining_ticks']:
            self.pending = None
            self.phase = 'prepared'
            self.prepared_ticks = self.started_ticks + PREPARE_TICKS
            self.prepared_epoch = self.epochs

    def validate_state(self):
        def integer(value, lower=0, upper=None):
            return type(value) is int and lower <= value and (upper is None or value <= upper)

        if (self.phase not in ('idle', 'preparing', 'prepared', 'off')
                or type(self.ready_observed) is not bool
                or not integer(self.elapsed_ticks) or not integer(self.epochs, 0, self.elapsed_ticks)):
            raise ValueError('Invalid OT756 cold power phase/time')
        time_fields = ('started_ticks', 'started_epoch', 'prepared_ticks', 'prepared_epoch', 'off_ticks', 'off_epoch')
        if self.phase == 'idle':
            if (self.owner is not None or self.pending is not None or self.ready_observed
                    or any(getattr(self, field) is not None for field in time_fields)):
                raise ValueError('Invalid OT756 idle cold power state')
            return
        owner = self.owner
        if (type(owner) is not dict or set(owner) != {'sp', 'entry_gate_depth'}
                or not integer(owner['sp']) or owner['sp'] & 3 or not self._ram(owner['sp'], 16)
                or not integer(owner['entry_gate_depth'], 1, 0xFFFF)
                or not integer(self.started_ticks, 0, self.elapsed_ticks)
                or not integer(self.started_epoch, 0, min(self.epochs, self.started_ticks))
                or self.epochs-self.started_epoch > self.elapsed_ticks-self.started_ticks):
            raise ValueError('Invalid OT756 cold power native owner')
        caller = int.from_bytes(self.machine.read(owner['sp']+12, 4), 'little')
        try:
            self._image_code(caller)
        except Trap as error:
            raise ValueError('Invalid OT756 cold power original code identity') from error
        if (self.machine.board.configuration.get(BASE) != 0x14
                or caller not in ENTRY_LRS):
            raise ValueError('Invalid OT756 cold power saved frame/initialization')
        if self.phase == 'preparing':
            if (type(self.pending) is not dict or set(self.pending) != {'remaining_ticks'}
                    or not integer(self.pending['remaining_ticks'], 1, PREPARE_TICKS)
                    or self.pending['remaining_ticks'] != PREPARE_TICKS-(self.elapsed_ticks-self.started_ticks)
                    or self.epochs-self.started_epoch != self.elapsed_ticks-self.started_ticks
                    or self.ready_observed or any(getattr(self, field) is not None for field in time_fields[2:])):
                raise ValueError('Invalid OT756 pending cold power prepare')
            return
        if (self.pending is not None or not integer(self.prepared_ticks)
                or self.prepared_ticks != self.started_ticks+PREPARE_TICKS
                or self.prepared_ticks > self.elapsed_ticks
                or not integer(self.prepared_epoch, self.started_epoch+1,
                               min(self.epochs, self.started_epoch+PREPARE_TICKS))):
            raise ValueError('Invalid OT756 completed cold power prepare')
        if self.phase == 'prepared':
            if self.off_ticks is not None or self.off_epoch is not None:
                raise ValueError('Invalid OT756 prepared cold power state')
        elif (not self.ready_observed or not integer(self.off_ticks, self.prepared_ticks, self.elapsed_ticks)
              or not integer(self.off_epoch, self.prepared_epoch, self.epochs)):
            raise ValueError('Invalid OT756 off cold power state')

    def summary(self):
        return dict(policy=POLICY, phase=self.phase, prepare_ticks=PREPARE_TICKS,
                    pending=self.pending, owner=self.owner, ready_observed=self.ready_observed,
                    elapsed_ticks=self.elapsed_ticks, epochs=self.epochs,
                    started_ticks=self.started_ticks, prepared_ticks=self.prepared_ticks,
                    off_ticks=self.off_ticks,
                    coverage='virtual cold shutdown completion and original normal caller; native poll and off loop remain guest code')
