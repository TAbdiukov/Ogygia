"""Passive fresh-reset stage evidence; no clock, callback or guest state changes."""
from time import perf_counter_ns, process_time_ns
from hashlib import sha256

from .display import GUI_IMAGE_SHA256


def home_fields(machine):
    """Known native home descriptor, separate from proving physical OK works."""
    pointer = machine.u32(0x030989B0)
    return (machine.read(0x030989EE, 1) == b'\x02'
            and machine.read(0x030989E4, 2) == b'\x01\x02'
            and 0x03000000 <= pointer <= 0x031FFFFC
            and machine.read(pointer, 4) == bytes.fromhex('19000c1c'))


class BootMeasurement:
    def __init__(self, machine, *, wall_ns=perf_counter_ns, cpu_ns=process_time_ns):
        self.machine, self.wall_ns, self.cpu_ns = machine, wall_ns, cpu_ns
        self.events, self.selectors, self.calibrations, self.hooks = {}, [], [], []
        self.active = False
        self._sound_due = None
        self._saved_write = machine.system.write
        self._missing = object()
        self._saved_instance_write = machine.system.__dict__.get('write', self._missing)
        self._home_calls, self._home_returns = {}, {}
        self._home_render_origin = None

    def activate(self):
        machine = self.machine
        if self.active or machine.time != 0 or machine.quanta != 0 or machine.cpu.reg(15) != 0:
            raise ValueError('Boot measurement requires uninterrupted fresh reset at PC/time zero')
        if machine.firmware.sha256 != GUI_IMAGE_SHA256:
            raise ValueError('Boot stage predicates are restricted to the known external OT715 image')
        self.wall_origin, self.cpu_origin = self.wall_ns(), self.cpu_ns()
        self.active = True
        self.mark('guest_reset')
        self._selector(machine.system.clock_control)

        def write(address, width, value):
            old = machine.system.clock_control
            self._saved_write(address, width, value)
            if address == machine.system.CLOCK_CONTROL and width == 2 and value != old:
                self._selector(value)

        self._write = write
        machine.system.write = write
        for pc, callback in ((0x03DB4D88, self._animation_end),
                             (0x03D7FCAC, self._home_entry),
                             (0x03D7FCC0, self._home_pop),
                             (0x03C1C8F0, self._baseline),
                             (0x03C1C1DC, self._calibration)):
            self.hooks.append(machine._code_hook(callback, pc))

    def _stamp(self):
        machine = self.machine
        meter = getattr(machine.cpu, 'work_meter', None)
        return dict(wall_seconds=(self.wall_ns() - self.wall_origin) / 1e9,
                    process_cpu_seconds=(self.cpu_ns() - self.cpu_origin) / 1e9,
                    guest_ticks=machine.time, guest_seconds=machine.time * 3 / 5200,
                    frame_events=machine.frame_timer.frame_events, quanta=machine.quanta,
                    requested_work=None if meter is None else meter.requested,
                    committed_instructions=None if meter is None else meter.committed)

    def mark(self, name, **fields):
        if name not in self.events:
            self.events[name] = dict(self._stamp(), **fields)

    def _selector(self, value):
        self.selectors.append(dict(self._stamp(), control=value, selector=value & 0x70,
                                   pc=self.machine.cpu.reg(15)))

    def _animation_end(self, uc, pc, size, data):
        machine = self.machine
        context = machine.u32(0x030989AC)
        descriptor = machine.u32(0x030989B0)
        current_task = machine.u32(0x25D4)
        native_ui_task = any(task['tcb'] == current_task and task['handle'] == 7
                             and task['entry'] == 0x03DF07DD for task in machine.tasks)
        if (machine.cpu.cpsr & 0x3F == 0x33 and native_ui_task
                and machine.cpu.reg(4) == context and context % 4 == 0
                and 0x03000000 <= context <= 0x031FFFE0
                and machine.read(context + 0x1C, 1) == b'\0'
                and machine.read(0x030989EE, 1) == b'\x02'
                and machine.read(0x030989E4, 2) == b'\x01\x02'
                and 0x03000000 <= descriptor <= 0x031FFFFC
                and machine.read(descriptor, 4) == bytes.fromhex('06000501')):
            index = int.from_bytes(machine.read(context + 0x18, 2), 'little')
            count = int.from_bytes(machine.read(context + 0x1A, 2), 'little')
            if count and index >= count:
                frame = machine.display.frames.get('main')
                self._animation_digest = None if frame is None else sha256(frame.raw).hexdigest()
                self._animation_writes = machine.display.lcd_writes + machine.display.gui_writes
                self.mark('animation_end', native_pc=pc, index=index, count=count)

    def _home_entry(self, uc, pc, size, data):
        machine, cpu = self.machine, self.machine.cpu
        if cpu.cpsr & 0x3F != 0x33 or machine.read(pc, 2) != bytes.fromhex('80b5'):
            return
        key = (cpu.reg(13), cpu.reg(14) & ~1, machine.u32(0x25D4))
        self._home_calls[key] = dict(lr=cpu.reg(14), popped=False)
        if self._home_render_origin is None:
            frame = machine.display.frames.get('main')
            # A captured frame may lag a final startup LCD transfer. Compare
            # live GRAM at entry, then require its native committed return.
            raw = getattr(machine.display, 'lcd_raw', None)
            if raw is None and frame is not None:
                raw = frame.raw
            self._home_render_origin = (machine.display.lcd_writes,
                None if raw is None else sha256(raw).hexdigest())
        if key[1] not in self._home_returns:
            hook = machine._code_hook(self._home_return, key[1])
            self._home_returns[key[1]] = hook
            self.hooks.append(hook)
        self.mark('home_entry', native_pc=pc)

    def _home_pop(self, uc, pc, size, data):
        machine, cpu = self.machine, self.machine.cpu
        if cpu.cpsr & 0x3F != 0x33 or machine.read(pc, 2) != bytes.fromhex('80bd'):
            return
        # Original PUSH {r7,lr} frame; reaching POP alone is not a return.
        saved_lr = machine.u32(cpu.reg(13) + 4)
        key = (cpu.reg(13) + 8, saved_lr & ~1, machine.u32(0x25D4))
        call = self._home_calls.get(key)
        if call is not None and call['lr'] == saved_lr:
            call['popped'] = True

    def _home_return(self, uc, pc, size, data):
        machine, cpu = self.machine, self.machine.cpu
        key = (cpu.reg(13), pc, machine.u32(0x25D4))
        call = self._home_calls.get(key)
        if call is not None and call['popped'] and cpu.cpsr & 0x3F == 0x33:
            del self._home_calls[key]
            self.mark('home_return', native_pc=pc,
                      criterion='original Home POP committed to its caller with restored stack/task')

    def _baseline(self, uc, pc, size, data):
        self.calibrations.append(dict(self._stamp(), kind='baseline', native_pc=pc,
            baseline=int.from_bytes(self.machine.read(0x030808E4, 2), 'little')))

    def _calibration(self, uc, pc, size, data):
        machine = self.machine
        self.calibrations.append(dict(self._stamp(), kind='comparison' if machine.cpu.reg(7) == 0 else 'measurement', native_pc=pc,
            baseline=int.from_bytes(machine.read(0x030808E4, 2), 'little'),
            measurement=machine.cpu.reg(4), mode=machine.cpu.reg(7),
            limitation='tiny/zero deltas can pass tolerance; not independent frequency evidence'))

    def observe(self):
        if not self.active:
            raise ValueError('Boot measurement is inactive')
        machine = self.machine
        frame = machine.display.frames.get('main')
        if frame is not None and 'first_nonblank' not in self.events:
            extrema = frame.image.getextrema()
            if isinstance(extrema[0], int):
                extrema = (extrema,)
            if any(low != high for low, high in extrema):
                self.mark('first_nonblank', criterion='nonuniform pixels; uniform white excluded')
        if machine.dsp_mailbox is not None:
            mailbox = machine.dsp_mailbox
            endpoint = mailbox.guard.sound_endpoint
            if endpoint.completions and 'startup_audio_begin' not in self.events:
                self.mark('startup_audio_begin', rendered=endpoint.rendered,
                          output_error=endpoint.output_error, playback_ticks=endpoint.playback_ticks)
            if mailbox.sound_due is not None:
                self._sound_due = mailbox.sound_due
            elif self._sound_due is not None and 'startup_audio_end' not in self.events:
                self.mark('startup_audio_end', original_deadline_ticks=self._sound_due,
                          criterion='native DSP completion publication; host PCM duration reported separately')
        if 'home_entry' in self.events and home_fields(machine):
            self.mark('home_fields_initialized', criterion='original home entry and native view descriptor; visibility and physical OK tested separately')
            if ('home_return' in self.events and self._home_render_origin is not None
                    and 'animation_end' in self.events and frame is not None
                    and machine.display.lcd_writes > self._home_render_origin[0]
                    and sha256(frame.raw).hexdigest() != self._home_render_origin[1]):
                self.mark('home_visible', criterion='committed native Home return, native view, LCD writes/pixels changed from live GRAM at Home entry; physical input validated separately')

    def snapshot(self):
        # RAM-only terminal observation distinguishes a native no-SIM view from
        # a stalled SIM-present Home predicate without promoting a milestone.
        # Do not read MMIO or change the original completion/return criteria.
        machine = self.machine
        pointer = machine.u32(0x030989B0)
        view = dict(depth=machine.read(0x030989EE, 1).hex(),
                    stack=machine.read(0x030989E4, 2).hex(),
                    descriptor_pointer=pointer,
                    descriptor=(machine.read(pointer, 4).hex()
                                if 0x03000000 <= pointer <= 0x031FFFFC else None))
        return dict(origin='first PC0 execution after image load/constructor',
                    events=self.events, selector_history=self.selectors,
                    native_calibration=self.calibrations,
                    terminal_native_view=view,
                    guest_time_conversion='compatibility phases * 3/5200; electrical time sources unverified',
                    last=self._stamp())

    def close(self):
        if self.active:
            if self.machine.system.__dict__.get('write') is self._write:
                if self._saved_instance_write is self._missing:
                    del self.machine.system.write
                else:
                    self.machine.system.write = self._saved_instance_write
            for hook in self.hooks:
                self.machine.uc.hook_del(hook)
            self.hooks.clear()
            self.active = False
