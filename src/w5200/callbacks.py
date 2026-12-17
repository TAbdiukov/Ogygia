"""Guest callbacks that may yield through the original native scheduler.

Callbacks borrow the active native task's existing stack. A complete CPU
context is restored only when that SAME task returns to the sentinel with
its original SP. Other tasks may run while a callback is suspended. This is
an explicit emulator input/time mechanism, not claimed historical IRQ wiring.
"""
from unicorn import UC_HOOK_CODE
from .trace import Trap

class NativeCallbacks:
    def __init__(self, machine, *, key_destination_cell=0x08007FCC,
                 min_stack_headroom=256, sentinel=None):
        self.machine = machine
        self.cpu = machine.cpu
        self.queue = []
        self.matrix_sources = []
        self.matrix_selected = None
        self.active = None
        self._saved_context = None
        self.ticks = 0
        self.completed_keys = 0
        self.key_destination_cell = key_destination_cell
        self.min_stack_headroom = min_stack_headroom
        memory = machine.config['memory']
        self.sentinel = sentinel if sentinel is not None else memory['hle_base'] + memory['hle_size'] - 4
        if not memory['hle_base'] <= self.sentinel < memory['hle_base'] + memory['hle_size']:
            raise ValueError('Callback sentinel must lie inside the configured synthetic HLE aperture')
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self._returned_hook,
                                       begin=self.sentinel, end=self.sentinel)

    def queue_tick(self, delta=1):
        if not isinstance(delta, int) or not 0 < delta <= 0xffffffff:
            raise ValueError('Tick delta must be a positive 32-bit integer')
        if self.queue and self.queue[-1]['kind'] == 'tick' and self.queue[-1]['delta'] + delta <= 0xffffffff:
            self.queue[-1]['delta'] += delta
        else:
            self.queue.append(dict(kind='tick', delta=delta))

    @property
    def key_work_pending(self):
        return ((self.active is not None and self.active['kind'] == 'key')
                or any(work['kind'] == 'key' for work in self.queue))

    def queue_key(self, code, action, physical=None):
        if not isinstance(code, int) or not 0 <= code <= 0xffff:
            raise ValueError('Logical key code must fit u16')
        if action not in (0, 1):
            raise ValueError('Key action must be 0 (up) or 1 (down)')
        if code >= 30:
            # Accessories and profile-specific codes are not scanner bits.
            self.queue.append(dict(kind='key', code=code, action=action, physical=physical))
            return
        # The original scanner (runtime 0104C7BC) reports one selected key,
        # choosing the lowest set bit in its 30-bit bitmap. A changed bitmap
        # releases that selection before pressing the new one, even when the
        # selected code stays the same. Calling its message helper with raw
        # overlapping host downs bypasses this contract during boot and later.
        source = dict(code=code, physical=physical)
        before = {key['code'] for key in self.matrix_sources}
        if action:
            if source in self.matrix_sources:
                return
            self.matrix_sources.append(source)
        else:
            if source not in self.matrix_sources:
                return
            self.matrix_sources.remove(source)
        held = {key['code'] for key in self.matrix_sources}
        if held == before:
            return  # Two host bindings for the same physical phone contact.
        if self.matrix_selected is not None:
            self.queue.append(dict(kind='key', action=0, **self.matrix_selected))
        self.matrix_selected = min(self.matrix_sources, key=lambda key: key['code'], default=None)
        if self.matrix_selected is not None:
            self.queue.append(dict(kind='key', action=1, **self.matrix_selected))

    def _safe_context(self):
        native = self.machine.native
        if native is None or not self.machine.milestones.get('task64_created'):
            return None
        info = native.current()
        if not info:
            return None
        state = info['scheduler_state']
        nesting = self.machine.read(state, 6)
        # Original native task mode is signed byte +0 == 1. Bytes +4/+5
        # are native lock/notification depths; flag +1 bit80 marks deferral.
        if nesting[0] != 1 or nesting[1] & 0x80 or nesting[4] or nesting[5]:
            return None
        # FIQ-disabled code can be a critical sequence even with depths zero.
        if self.cpu.cpsr & 0x40 or self.cpu.cpsr & 0x1f not in (0x13, 0x1f):
            return None
        record = native.tasks.get(info['handle'], {})
        base = record.get('stack_argument')
        arguments = record.get('stack_arguments', [])
        if base is None or not arguments:
            return None
        size = arguments[0]
        sp = self.cpu.reg(13)
        if not base + self.min_stack_headroom <= sp <= base + size:
            return None
        return info

    def maybe_start(self):
        if self.active is not None or not self.queue:
            return False
        info = self._safe_context()
        if info is None:
            return False
        work = self.queue[0]
        if work['kind'] == 'tick':
            semaphore = self.machine.u32(0x080C9994)
            if not semaphore or self.machine.native._read(semaphore + 0x13, 1) != b'\x53':
                return False
            target = self.machine.config["timer"]["callback"] - self.machine.firmware.payload_offset
            args = [work['delta']]
        else:
            if self.machine.config["input"]["message_id"] != 0x1a01:
                raise Trap("Native key callback has documented event 0x1A01; alternate IDs need an evidenced callback")
            destination = self.machine.read(self.key_destination_cell, 1)[0]
            expected = self.machine.config['input']['destination']
            if destination != expected:
                raise Trap(f'Native key destination {destination} differs from configured task {expected}')
            target = self.machine.config["input"]["callback"] - self.machine.firmware.payload_offset
            args = [work['code'], work['action']]
        saved = self.cpu.save()
        saved_cpu = self.cpu.snapshot()
        self.active = dict(self.queue.pop(0), origin_tcb=info['tcb'], origin_handle=info['handle'],
                           origin_task=info['logical_id'], origin_sp=self.cpu.reg(13),
                           target=target, saved_cpu=saved_cpu)
        if work['kind'] == 'key':
            # A host batch can reserve software timers faster than the guest
            # timer worker can reclaim them. Let the oldest due tick run
            # between keys, while preserving the order of key edges and ticks.
            for index, pending in enumerate(self.queue):
                if pending['kind'] == 'tick':
                    self.queue.insert(0, self.queue.pop(index))
                    break
        self._saved_context = saved
        for index, value in enumerate(args):
            self.cpu.set_reg(index, value)
        self.cpu.set_reg(14, self.sentinel | 1)
        self.cpu.branch(target)
        self.machine.trace('timer' if work['kind'] == 'tick' else 'key', 'native_callback_start',
                           **{k:v for k,v in self.active.items() if k != 'saved_cpu'})
        return True

    def _returned_hook(self, uc, address, size, user):
        if self.active is None:
            self.machine.pending = ('trap', 'Unexpected native callback sentinel without an active callback')
        else:
            self.machine.pending = ('callback_return', self.active['kind'])
        uc.emu_stop()

    def on_return(self):
        if self.cpu.reg(15) != self.sentinel:
            raise Trap('Native callback completion attempted away from its return sentinel')
        if self.active is None or self._saved_context is None:
            raise Trap('Native callback return without saved context')
        info = self.machine.native.current()
        work = self.active
        if info is None or info['tcb'] != work['origin_tcb'] or self.cpu.reg(13) != work['origin_sp']:
            raise Trap('Native callback returned on a different task or stack; interrupted context retained')
        result = self.cpu.reg(0)
        self.cpu.restore(self._saved_context)
        if self.cpu.snapshot() != work['saved_cpu']:
            raise Trap('Native callback CPU context restoration failed')
        self._saved_context = None
        self.active = None
        if work['kind'] == 'tick':
            self.ticks += work['delta']
            self.machine.mark('timer_callback', ticks=self.ticks)
        else:
            self.completed_keys += 1
            self.machine.mark('key_event', code=work['code'], action=work['action'], physical=work['physical'])
        self.machine.trace('timer' if work['kind'] == 'tick' else 'key', 'native_callback_complete',
                           result=result, **{k:v for k,v in work.items() if k != 'saved_cpu'})
        return work

    def snapshot(self):
        return dict(pending=list(self.queue), active=self.active, completed_tick_delta=self.ticks,
                    completed_key_callbacks=self.completed_keys, sentinel=self.sentinel,
                    matrix_sources=list(self.matrix_sources), matrix_selected=self.matrix_selected,
                    mechanism='native task stack, full context restored after same-task return')
