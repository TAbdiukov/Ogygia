"""Scoped scheduling of an evidenced original firmware deferred audio worker.

The guest's evidenced channel-four stop request is completed by guest instructions.
This is an emulator scheduling boundary, not a claim about historical FIQ wiring.
The hardware FIQ source selector is separate and remains unmodeled here.
"""
from unicorn import UC_HOOK_CODE
from .trace import Trap


class NativeAudioWorker:
    # File-relative instruction offsets verified against the supplied runtime.
    WAIT_OFFSETS = (0x5519E, 0x551A0, 0x551A2)
    WORKER_OFFSET = 0x4A688
    CHANNEL = 4
    STOP_MASK = 2
    FORMAT_CALLBACK_OFFSET = 0x4FEB0
    CHANNEL_BASE = 0x080E3BF0
    CHANNEL_STRIDE = 616
    PENDING_CHANNELS = 0x08007C3E
    SERVICE_FLAGS = 0x08007C3C
    ACTIVE_CHANNELS = 0x08007C48

    def __init__(self, machine):
        self.machine = machine
        self.cpu = machine.cpu
        memory = machine.config['memory']
        self.sentinel = memory['hle_base'] + memory['hle_size'] - 8
        if not memory['hle_base'] <= self.sentinel < memory['hle_base'] + memory['hle_size']:
            raise ValueError('Audio worker sentinel must lie inside the configured HLE aperture')
        self.wait_addresses = frozenset(machine.code_base + value for value in self.WAIT_OFFSETS)
        self.target = (machine.code_base + self.WORKER_OFFSET) | 1
        self.channel_address = self.CHANNEL_BASE + self.CHANNEL_STRIDE * self.CHANNEL
        self.active = None
        self._saved_context = None
        self.completed = 0
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self._returned_hook,
                                       begin=self.sentinel, end=self.sentinel)

    def _word(self, address):
        return int.from_bytes(self.machine.read(address, 2), 'little')

    def maybe_start(self):
        m = self.machine
        if self.active is not None or not m.config.get('mmio', {}).get('native_audio_worker', True):
            return False
        if self.cpu.reg(15) not in self.wait_addresses or not self.cpu.cpsr & 0x20:
            return False
        if (self.cpu.reg(4), self.cpu.reg(5), self.cpu.reg(7)) != (
                self.CHANNEL, self.channel_address, self.STOP_MASK):
            return False
        if m.callbacks is None:
            return False
        info = m.callbacks._safe_context()
        if info is None:
            return False
        pending = self._word(self.channel_address + 6)
        channels = self._word(self.PENDING_CHANNELS)
        flags = self._word(self.SERVICE_FLAGS)
        active_channels = self._word(self.ACTIVE_CHANNELS)
        request_bits = pending & 0x1FF
        was_active = bool(active_channels & (1 << self.CHANNEL))
        if request_bits not in (self.STOP_MASK, self.STOP_MASK | 1):
            return False
        descriptor = m.read(self.channel_address, self.CHANNEL_STRIDE)
        format_callback = int.from_bytes(descriptor[604:608], 'little')
        if request_bits != self.STOP_MASK or was_active:
            # SIM removal repeats resource78 before its earlier start has been
            # serviced: request=3, state1/format2, callback sub_4FEB0. The original
            # worker processes start before stop and owns every acknowledgement.
            expected_callback = (m.code_base + self.FORMAT_CALLBACK_OFFSET) | 1
            if (descriptor[0], descriptor[1], format_callback) != (1, 2, expected_callback):
                return False
        if not channels & (4 << self.CHANNEL) or not flags & 8:
            return False
        # Separate from NativeCallbacks state: an already suspended original
        # tick callback may belong to a different native task.
        saved = self.cpu.save()
        self.active = dict(channel=self.CHANNEL, mask=self.STOP_MASK,
                           origin_tcb=info['tcb'], origin_task=info['logical_id'],
                           origin_sp=self.cpu.reg(13), origin_pc=self.cpu.reg(15),
                           target=self.target, request_address=self.channel_address + 6,
                           original_request=pending, was_active=was_active, format_id=descriptor[1],
                           format_callback=format_callback, saved_cpu=self.cpu.snapshot())
        self._saved_context = saved
        self.cpu.set_reg(0, self.CHANNEL)
        self.cpu.set_reg(14, self.sentinel | 1)
        self.cpu.branch(self.target)
        m.trace('mmio', 'native_audio_worker_start',
                **{key: value for key, value in self.active.items() if key != 'saved_cpu'})
        return True

    def _returned_hook(self, uc, address, size, user):
        if self.active is None:
            self.machine.pending = ('trap', 'Unexpected audio worker sentinel without active guest work')
        else:
            self.machine.pending = ('audio_return', self.active['channel'])
        uc.emu_stop()

    def on_return(self):
        if self.cpu.reg(15) != self.sentinel:
            raise Trap('Audio worker completion attempted away from its return sentinel')
        if self.active is None or self._saved_context is None:
            raise Trap('Audio worker return without a saved context')
        work = self.active
        info = self.machine.native.current()
        if info is None or info['tcb'] != work['origin_tcb'] or self.cpu.reg(13) != work['origin_sp']:
            raise Trap('Audio worker returned on a different native task or stack; context retained')
        remaining = self._word(work['request_address'])
        if remaining & work['mask']:
            raise Trap('Original audio worker returned without clearing the requested stop bit')
        if (work['was_active'] or work['original_request'] & 1) and self._word(self.ACTIVE_CHANNELS) & (1 << self.CHANNEL):
            raise Trap('Original audio worker returned with the stopped channel still active')
        result = self.cpu.reg(0)
        self.cpu.restore(self._saved_context)
        if self.cpu.snapshot() != work['saved_cpu']:
            raise Trap('Audio worker CPU context restoration failed')
        self._saved_context = None
        self.active = None
        self.completed += 1
        self.machine.mark('native_audio_worker', channel=work['channel'], mask=work['mask'])
        self.machine.trace('mmio', 'native_audio_worker_complete', result=result,
                           remaining_request=remaining, completed=self.completed,
                           **{key: value for key, value in work.items() if key != 'saved_cpu'})
        return work

    def snapshot(self):
        return dict(active=self.active, completed=self.completed, sentinel=self.sentinel,
                    worker_target=self.target, wait_addresses=sorted(self.wait_addresses),
                    channel=self.CHANNEL, request_mask=self.STOP_MASK,
                    mechanism='original guest channel4 stop/start-stop worker; complete CPU context restored')
