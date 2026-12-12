"""Import files through the OT-715 GUI task and original media filesystem."""
from hashlib import sha256
from pathlib import Path

from phoneemu.errors import Trap
from phoneemu.file_transfer import CANCELLED_AFTER_OPEN, CANCELLED_BEFORE_OPEN, check_source, read_phone_file
from phoneemu.savestates import export_context

from .resources import FLASH_BASE


# The GUI has polled its inbox and has no message to dispatch at this branch.
GUI_IDLE = 0x03DC38EE
GUI_RECEIVED = 0x03DC3910
GUI_RETURN = 0x03DF0867
WAIT_RETURN = 0x03C423D2
GUI_TIMER = 0x03DED3C8
WAKE_AFTER = 64
FS_READY = 0x030803AC
OPEN, CLOSE = 0x03C145CE, 0x03C14C62
WRITE, READ = 0x03C156FE, 0x03C1510A
LOOKUP, FLUSH_QUERY, SLEEP = 0x03C17A72, 0x03C12E56, 0x03C41640
ORIGINAL = ((0x03DC3884, 0xF0), (0x03DF0862, 6), (OPEN, 0x6A6), (CLOSE, 0x148),
            (0x03C15478, 0x296), (READ, 0x13A), (LOOKUP, 0xF0),
            (FLUSH_QUERY, 0x1C), (SLEEP, 8), (0x03C0B950, 0x3A),
            (WAIT_RETURN - 4, 0x16), (GUI_TIMER, 0x2C), (0x03DF0A74, 0x28),
            (0x03DC2BF8, 0x26), (0x03DC32A6, 0x46), (0x03DC3768, 0xE2))
DUPLICATE = 0x10003467
SCRATCH_SIZE, STACK_RESERVE, CHUNK = 0x280, 0x800, 512
PATH, HANDLE, VALUE, BUFFER = 0, 0x48, 0x4C, 0x80
MAX_BYTES = 1024 * 1024 - 1
MAX_WAIT, MAX_WORK = 8192, 65536
STANDBY_VIEWS = (0x0008, 0x0019)
WAIT_STANDBY = 'Return to Home or Insert SIM. Sending starts automatically when storage is ready.'
WAIT_BOUNDARY = 'Waiting for a safe phone task boundary.'
FORMATS = {
    '.imy': 'MELO', '.ial': 'MELO', '.seq': 'MELO', '.vox': 'MELO',
    '.pic': 'ICO', '.ani': 'ANI',
}
FOLDERS = {'MELO': 'Melodies', 'ICO': 'Pictures', 'ANI': 'Animations'}
FILE_TYPES = (
    ('OT-715 media', ' '.join('*' + suffix for suffix in FORMATS)),
    ('Melodies', '*.imy *.ial *.seq *.vox'),
    ('Pictures and animations', '*.pic *.ani'),
)


def success_notice(receipt):
    _, folder, name = receipt['path'].rsplit('/', 2)
    return f'Saved {name} to the phone’s {FOLDERS[folder]} folder.'


class Rejected(ValueError):
    """A completed native call failed or its readback differed."""


class NativeFileTransfer:
    """One transfer on the native GUI stack, yielding across regular quanta."""

    def __init__(self, machine):
        if machine.file_transfer is not None:
            raise ValueError('This phone already has a file-transfer owner')
        self.machine = machine
        self.pending = self.work = self.wake = self.last_result = None
        self.hooks = ()
        self.timer_id = None
        self._progress = None
        self._cancel_requested = False
        self.sequence = 0
        machine.file_transfer = self

    @property
    def busy(self):
        return self.pending is not None or self.work is not None

    @property
    def progress(self):
        return None if self._progress is None else dict(self._progress, active=self.busy)

    def request(self, path):
        self._queue(path, verify_only=False)

    def verify_existing(self, path):
        self._queue(path, verify_only=True)

    def _queue(self, path, *, verify_only):
        from .display import GUI_IMAGE_SHA256

        m = self.machine
        if self.busy:
            raise ValueError('Wait for the current file transfer to finish')
        if m.firmware.sha256 != GUI_IMAGE_SHA256 or sha256(m.firmware.data).hexdigest() != GUI_IMAGE_SHA256:
            raise ValueError('Sending files requires the supported OT-715 KK188451 firmware')
        if m.flash.read_only or m.flash.path is None or not m.flash.writable_ranges:
            raise ValueError('Sending a file requires writable persistent phone storage')
        source = Path(path)
        suffix = source.suffix.lower()
        folder = FORMATS.get(suffix)
        if folder is None:
            raise ValueError('Choose an IMY, IAL, SEQ, VOX, PIC or ANI file for the OT-715')
        check_source(source, m.firmware.path, m.flash.path)
        payload = read_phone_file(source, MAX_BYTES)
        self._check_code()
        self.sequence += 1
        self.last_result = self.timer_id = self.file_id = None
        self._cancel_requested = False
        ready = self._ready()
        self.pending = dict(path=f'/user_data/{folder}/{source.stem}{suffix.upper()}',
                            payload=payload, ready_since=m.quanta if ready else None, verify_only=verify_only)
        self._progress = dict(transfer_id=self.sequence, filename=source.name, size=len(payload),
            stage='waiting', detail=WAIT_BOUNDARY if ready else WAIT_STANDBY, accepted=0, can_cancel=True,
            verified=0, verification_complete=False, durable=False, completed=[])
        self.hooks = (m._code_hook(self._boundary, GUI_IDLE),
                      m._code_hook(self._boundary, GUI_RECEIVED),
                      m._code_hook(self._wake_boundary, WAIT_RETURN))
        m.trace('host', 'file_transfer_queued', path=self.pending['path'], size=len(payload))

    def _ready(self):
        from .display_views import native_view_id

        return (self.machine.read(FS_READY, 1) == b'\x01'
                and native_view_id(self.machine, visible=True) in STANDBY_VIEWS)

    def cancel(self):
        if not self.busy or not self._progress.get('can_cancel'):
            return False
        if self.pending is not None and self.wake is None:
            self._finish(self.pending, None, cancelled=CANCELLED_BEFORE_OPEN)
        else:
            self._cancel_requested = True
            self._progress.update(can_cancel=False, cancelling=True,
                                  detail='Waiting for the current phone call to return.')
        return True

    def _check_code(self):
        m = self.machine
        for address, count in ORIGINAL:
            offset = address - FLASH_BASE
            if m.read(address, count) != m.firmware.data[offset:offset + count]:
                raise Trap(f'OT715 file-transfer original code differs at {address:#010x}')

    def _boundary(self, uc, address, width, _):
        from .startup_settings import CURRENT_TASK, UI_ENTRY
        from .text_targets import _ram

        m, cpu = self.machine, self.machine.cpu
        if m.pending is not None or m.text_input.active or self.wake is not None:
            return
        tcb, sp = m.u32(CURRENT_TASK), cpu.reg(13)
        if self.work is not None:
            if (address != GUI_IDLE or width != 2 or tcb != self.tcb or sp != self.scratch
                    or cpu.cpsr & 0xBF != 0x33 or m.irq.gate_depth):
                raise Trap(f'OT715 file transfer returned on an unexpected task/stack '
                           f'at {address:#010x}, width={width}, task={tcb:#x}, SP={sp:#x}')
        else:
            if self.pending is None:
                return
            if address == GUI_IDLE:
                if self.timer_id is not None or cpu.reg(0) != 0 or not self._ready():
                    return
            elif self.timer_id is None:
                return
            if (width != 2 or cpu.cpsr & 0xBF != 0x33 or m.irq.gate_depth
                    or m.device_transaction is not None or m.irq_boundary.transaction is not None):
                return
            task = next((task for task in m.tasks if task['tcb'] == tcb
                         and task['entry'] == UI_ENTRY and task['handle'] == 7), None)
            if task is None:
                return
            self.scratch = (sp - SCRATCH_SIZE) & ~7
            base, size = task['stack_base'], task['stack_size']
            if (m.u32(tcb + 0x18) != base or m.u32(tcb + 0x1C) != size
                    or m.u32(base) != UI_ENTRY
                    or sp % 4 or not base + STACK_RESERVE <= self.scratch < sp <= base + size - 32):
                raise Trap(f'OT715 file transfer requires its native GUI stack, '
                           f'task={tcb:#x}, SP={sp:#x}, base={base:#x}, size={size:#x}')
            if m.u32(sp + 28) != GUI_RETURN:
                return
            self.received_packet = None
            if address == GUI_RECEIVED:
                packet = m.u32(sp + 8)
                if not _ram(packet, 24, 4):
                    return
                frame = m.read(packet, 24)
                if (frame[12:16] != b'\0\x60\0\0' or frame[20:22] != b'\x01\0'
                        or int.from_bytes(frame[16:18], 'little') != self.timer_id):
                    return
                m.trace('host', 'file_transfer_gui_wake_received', timer_id=self.timer_id,
                        packet=packet, **m.context())
                self.timer_id = None
                if not self._ready():
                    return
                self.received_packet = (packet, frame)
            self.tcb, self.stack_top = tcb, sp
            self.stack_extent = base, size
        m.pending = ('host_file_transfer', None)
        uc.emu_stop()

    def _wake_boundary(self, uc, address, width, _):
        from .startup_settings import CURRENT_TASK, UI_ENTRY
        m, cpu = self.machine, self.machine.cpu
        if (m.pending is not None or width != 2 or cpu.cpsr & 0xBF != 0x33 or m.irq.gate_depth
                or m.text_input.active or m.device_transaction is not None):
            return
        tcb, sp = m.u32(CURRENT_TASK), cpu.reg(13)
        if self.wake is not None:
            if tcb != self.wake['tcb'] or sp != self.wake['scratch']:
                return
        else:
            if (self.pending is None or self.timer_id is not None
                    or self.pending['ready_since'] is None
                    or m.quanta - self.pending['ready_since'] < WAKE_AFTER
                    or cpu.reg(0) != 0 or cpu.reg(6) != tcb or cpu.reg(14) != 0x03C434D7
                    or not self._ready()):
                return
            task = next((task for task in m.tasks if task['tcb'] == tcb
                         and task['entry'] != UI_ENTRY), None)
            scratch = (sp - 8) & ~7
            if (task is None or m.u32(tcb + 0x18) != task['stack_base']
                    or m.u32(tcb + 0x1C) != task['stack_size']
                    or not task['stack_base'] + 0x200 <= scratch < sp
                    <= task['stack_base'] + task['stack_size'] - 12):
                return
        m.pending = ('host_file_wake', None)
        uc.emu_stop()

    def on_wake(self):
        from .startup_settings import CURRENT_TASK
        m, cpu = self.machine, self.machine.cpu
        if cpu.reg(15) != WAIT_RETURN:
            raise Trap('OT715 file-transfer wake left its kernel wait boundary')
        if self.wake is None:
            self._check_code()
            sp = cpu.reg(13)
            scratch = (sp - 8) & ~7
            saved = cpu.save()
            self.wake = dict(tcb=m.u32(CURRENT_TASK), scratch=scratch, saved=saved,
                architecture=export_context(saved, cpu), backup=m.read(scratch, sp - scratch),
                started=m.quanta)
            # The original GUI timer has a tag-1, argument-0 one-shot route.
            # Native GUI checks for animation callbacks take arguments 1–3.
            m.write(scratch, b'\0' * 4)
            for index, value in enumerate((1, 3, 0, 1)):
                cpu.set_reg(index, value)
            cpu.set_reg(13, scratch)
            cpu.set_reg(14, WAIT_RETURN | 1)
            cpu.branch(GUI_TIMER | 1)
            self._progress['detail'] = 'Waking the phone’s file service with a native timer.'
            return
        wake = self.wake
        self.timer_id = cpu.reg(0) & 0xFFFF
        m.write(wake['scratch'], wake['backup'])
        cpu.restore(wake['saved'])
        if export_context(cpu.save(), cpu) != wake['architecture']:
            raise Trap('OT715 file-transfer wake CPU restoration differs')
        self.wake = None
        m.trace('host', 'file_transfer_gui_wake', timer_id=self.timer_id, **m.context())
        if self._cancel_requested:
            # The booked one-shot belongs to the original GUI from here on.
            self._finish(self.pending, None, cancelled=CANCELLED_BEFORE_OPEN)

    def on_boundary(self):
        m, cpu = self.machine, self.machine.cpu
        if cpu.reg(15) not in (GUI_IDLE, GUI_RECEIVED):
            raise Trap('OT715 file-transfer execution left its GUI boundary')
        if self.work is None:
            self._check_code()
            self.started = m.quanta
            self.saved = cpu.save()
            self.architecture = export_context(self.saved, cpu)
            self.retained = m.read(self.stack_top, 32)
            self.backup = m.read(self.scratch, self.stack_top - self.scratch)
            self.flow = self._transfer()
            self.work, self.pending = self.pending, None
            self._progress['can_cancel'] = not self.work['verify_only']
            operation = next(self.flow)
        else:
            try:
                operation = self.flow.send(cpu.reg(0))
            except StopIteration:
                return
        address, args = operation
        for i, value in enumerate(args):
            cpu.set_reg(i, value)
        cpu.set_reg(13, self.scratch)
        cpu.set_reg(14, GUI_IDLE | 1)
        cpu.branch(address | 1)

    def _scratch_write(self, offset, data):
        self.machine.write(self.scratch + offset, data)

    def _value(self):
        return self.machine.u32(self.scratch + VALUE)

    @staticmethod
    def _require(status, operation):
        if status:
            if operation == 'create the file' and status == DUPLICATE:
                raise Rejected('A file with this name already exists on the phone.')
            raise Rejected(f'The phone could not {operation} (native status {status:#x}).')

    def _open(self, flags, operation):
        self._scratch_write(HANDLE, b'\xff')
        result = yield OPEN, (self.scratch + PATH, self.scratch + HANDLE, flags, 0x700)
        self._require(result, operation)
        handle = self.machine.read(self.scratch + HANDLE, 1)[0]
        if handle >= 20:
            raise Trap(f'OT715 {operation} returned invalid handle {handle}')
        return handle

    def _drain(self):
        self._progress.update(stage='cleanup', detail='Waiting for the phone to finish its storage work.')
        while True:
            self._scratch_write(VALUE, b'\xff')
            response = yield FLUSH_QUERY, (self.scratch + VALUE,)
            self._require(response, 'check storage work')
            waiting = self.machine.read(self.scratch + VALUE, 1)[0]
            if waiting == 0:
                return
            if waiting not in (1, 2, 3):
                raise Trap(f'OT715 file-transfer storage query returned unknown flags {waiting:#x}')
            yield SLEEP, (100,)

    def _write_file(self, payload):
        self._progress.update(detail='The phone is opening the file.')
        handle = yield from self._open(0x1A, 'create the file')
        self._progress.update(stage='sending', detail='The phone is accepting file data.')
        error = None
        try:
            for start in range(0, len(payload), CHUNK):
                if self._cancel_requested:
                    break
                chunk = payload[start:start + CHUNK]
                if start + len(chunk) == len(payload):
                    self._progress['can_cancel'] = False
                self._scratch_write(BUFFER, chunk)
                self._scratch_write(VALUE, b'\0' * 4)
                status = yield WRITE, (handle, self.scratch + BUFFER, len(chunk), self.scratch + VALUE)
                count = self._value()
                if count > len(chunk):
                    raise Trap(f'OT715 file writer returned an invalid length {count}')
                self._progress['accepted'] += count
                self._require(status, 'write file data')
                if count != len(chunk):
                    raise Rejected('The phone accepted only part of the file.')
        except Rejected as failure:
            error = failure
        self._progress.update(stage='cleanup', can_cancel=False, detail='The phone is closing the file.')
        status = yield CLOSE, (handle,)
        self._require(status, 'close the file')
        if error is not None:
            yield from self._drain()
            raise error
        if not self._cancel_requested:
            self._progress['completed'] = ['sending']

    def _verify(self, payload):
        self._progress.update(stage='verifying', completed=['sending', 'cleanup'],
                              detail='Reading back the original bytes and checking the end of the file.')
        self._scratch_write(VALUE, b'\xff' * 4)
        status = yield LOOKUP, (self.scratch + PATH, self.scratch + VALUE)
        self._require(status, 'find the saved file')
        self.file_id = self._value()
        if self.file_id == 0xFFFFFFFF or not self.file_id & 0x80000000:
            raise Trap(f'OT715 file lookup returned invalid ID {self.file_id:#x}')
        handle = yield from self._open(1, 'reopen the saved file')
        error = None
        try:
            for start in range(0, len(payload) + 1, CHUNK):
                expected = payload[start:start + CHUNK]
                count = min(CHUNK, len(expected) + 1)
                self._scratch_write(VALUE, b'\0' * 4)
                status = yield READ, (handle, self.scratch + BUFFER, count, self.scratch + VALUE)
                actual = self._value()
                self._require(status, 'read the saved file')
                if actual != len(expected) or self.machine.read(self.scratch + BUFFER, actual) != expected:
                    raise Rejected('The phone’s readback did not match the selected file.')
                self._progress['verified'] += actual
        except Rejected as failure:
            error = failure
        status = yield CLOSE, (handle,)
        self._require(status, 'close the saved file after verification')
        if error is not None:
            raise error
        self._progress.update(verification_complete=True, completed=['sending', 'cleanup', 'verifying'])

    def _transfer(self):
        m, work = self.machine, self.work
        # The scheduler runs the generator only after publishing the work item.
        payload = work['payload']
        self.file_id = None
        error = None
        rejected = False
        self._scratch_write(PATH, work['path'].encode('ascii') + b'\0')
        try:
            if not work['verify_only']:
                yield from self._write_file(payload)
            yield from self._drain()
            if not self._cancel_requested:
                yield from self._verify(payload)
                yield from self._drain()
            m.flash.save()
        except Rejected as failure:
            error, rejected = str(failure), True
        except OSError as failure:
            error = f'Could not persist phone storage: {failure}'
        if (self.stack_extent != (m.u32(self.tcb + 0x18), m.u32(self.tcb + 0x1C))
                or m.read(self.stack_top, 32) != self.retained):
            raise Trap('OT715 file transfer changed its retained GUI frame')
        m.write(self.scratch, self.backup)
        m.cpu.restore(self.saved)
        if export_context(m.cpu.save(), m.cpu) != self.architecture:
            raise Trap('OT715 file-transfer CPU restoration differs')
        if self.received_packet is not None:
            packet, original = self.received_packet
            if m.read(packet, len(original)) != original:
                raise Trap('OT715 file transfer changed the retained GUI timer packet')
        self.work = None
        self.flow = self.saved = None
        cancelled = CANCELLED_AFTER_OPEN if self._cancel_requested and error is None else None
        self._finish(work, error, rejected, cancelled=cancelled)

    def _finish(self, work, error, rejected=False, *, cancelled=None):
        self._remove_hooks()
        self.pending = self.timer_id = None
        self._cancel_requested = False
        progress = self._progress
        progress.update(stage='cancelled' if cancelled else 'error' if error else 'done',
                        durable=not (error or cancelled), can_cancel=False, cancelling=False,
                        detail=cancelled or error or 'The file was saved and its original bytes were verified.',
                        error=error, rejected=rejected)
        self.last_result = dict(status='CANCELLED' if cancelled else 'FAIL' if error else 'PASS', path=work['path'],
            operation='verify-existing' if work['verify_only'] else 'import', file_id=getattr(self, 'file_id', None),
            sha256=sha256(work['payload']).hexdigest(), size=progress['size'],
            **{name: progress[name] for name in ('accepted', 'verified', 'verification_complete',
                                                'durable', 'error', 'rejected')})
        if cancelled:
            self.last_result['detail'] = cancelled
        self.machine.trace('host', 'file_transfer_finished', **self.last_result)

    def after_run(self, result):
        return result

    def tick(self):
        quanta = self.machine.quanta
        if self.wake is not None and quanta - self.wake['started'] >= MAX_WAIT:
            raise Trap('OT715 file-transfer wake timed out in the native timer producer')
        if self.pending is not None and self.wake is None:
            if not self._ready():
                self.pending['ready_since'] = None
                self._progress['detail'] = WAIT_STANDBY
            else:
                ready_since = self.pending['ready_since']
                if ready_since is None:
                    self.pending['ready_since'] = quanta
                elif quanta - ready_since >= MAX_WAIT:
                    self._finish(self.pending, 'The phone did not reach a safe file-transfer boundary.')
                    return
                self._progress['detail'] = ('Waiting for the phone to receive its wake timer.'
                                            if self.timer_id is not None else WAIT_BOUNDARY)
        if self.work is not None and quanta - self.started >= MAX_WORK:
            raise Trap('OT715 file transfer timed out in original code. Reboot or load a state.')

    def before_save(self):
        if self.work is not None or self.wake is not None or (self.busy and self.timer_id is not None):
            raise ValueError('Finish sending the file before saving, or reboot the phone')
        if self.pending is not None:
            self.cancel()

    def _remove_hooks(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks = ()

    def close(self):
        self._remove_hooks()
        if self.machine.file_transfer is self:
            self.machine.file_transfer = None
        self.pending = self.work = self.wake = None
        self.flow = self.saved = None
