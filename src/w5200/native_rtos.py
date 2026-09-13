"""Read-only observation of the firmware's actual copied RTOS implementation.

No call is intercepted, returned, skipped, or replaced. Addresses named FFFE
in the old decompiler are relocated through machine.code_base, exactly as
PC-relative branches in the runtime image are. Pointer-chain offsets below
were verified against copied instructions and a running task-5 snapshot.
"""
from collections import defaultdict
from unicorn import UC_HOOK_CODE

ESSENTIAL_SERVICES = frozenset({
    "task_create", "task_resume", "queue_create", "queue_send", "queue_receive",
})

SERVICES = {
    0xFFFE6034: 'fiq_mask_set', 0xFFFE6024: 'fiq_mask_clear',
    0xFFFEA17C: 'current_task', 0xFFFEA654: 'task_info',
    0xFFFEA670: 'task_create', 0xFFFEA210: 'task_resume',
    0xFFFEA6B8: 'queue_create', 0xFFFEB018: 'queue_receive', 0xFFFEBCE4: 'queue_send',
    0xFFFEA6DC: 'semaphore_create', 0xFFFEADB4: 'semaphore_wait',
    0xFFFEBF4C: 'semaphore_signal', 0xFFFEBFF0: 'semaphore_signal_count',
    0xFFFEA5E8: 'event_create', 0xFFFEAEAC: 'event_wait',
    0xFFFEAB2C: 'event_extract', 0xFFFEBBE4: 'event_update',
    0xFFFEA79C: 'fixed_pool_create', 0xFFFEB850: 'fixed_pool_allocate', 0xFFFEC190: 'fixed_pool_free',
    0xFFFEA7CC: 'variable_pool_create', 0xFFFEB150: 'variable_pool_allocate',
    0xFFFEBE0C: 'variable_pool_size', 0xFFFEB554: 'variable_pool_free',
    0xFFFEA7F4: 'callback_register',
    0xFFFEC2B4: 'bootstrap_first', 0xFFFEC1E4: 'bootstrap_second',
}

class NativeRtosObserver:
    def __init__(self, machine, *, state_global=0x080077E8,
                 queue_table=0x08038C48, logical_id_offset=112,
                 task_descriptor_address=0x01283E18, descriptor_count=50,
                 observe_returns=True, detailed=False):
        self.machine = machine
        self.cpu = machine.cpu
        self.uc = machine.uc
        self.trace = machine.trace
        self.state_global = state_global
        self.queue_table = queue_table
        self.logical_id_offset = logical_id_offset
        self.task_descriptor_address = task_descriptor_address
        self.descriptor_count = descriptor_count
        self.observe_returns = observe_returns
        self.detailed = detailed
        self.tasks = {}
        self.descriptors = {}
        for index in range(descriptor_count):
            row = self._read(task_descriptor_address + index * 16, 16)
            if row is not None:
                key = (int.from_bytes(row[4:8], 'little'), int.from_bytes(row[8:12], 'little'), int.from_bytes(row[12:14], 'little'))
                self.descriptors[key] = row[0]
        self.queues = {}
        self.dependencies = set()
        self.pending_returns = defaultdict(list)
        self.return_hooks = {}
        self.hooks = []
        self.calls = defaultdict(int)
        self.completed = defaultdict(int)
        self.last_task = None
        # These hooks observe original instructions; detailed diagnostics are
        # optional because semaphore polling can execute hundreds of thousands
        # of calls between visible UI changes. Lifecycle/message hooks remain
        # active in both modes and drive the same host device observations.
        self.service_addresses = {(machine.code_base + old) & 0xffffffff: name
                                  for old, name in SERVICES.items()
                                  if detailed or name in ESSENTIAL_SERVICES}
        for address, name in self.service_addresses.items():
            self.hooks.append(self.uc.hook_add(UC_HOOK_CODE, self._entry, name, begin=address, end=address))
        self.trace('task', 'native_observer_attached', services=len(self.service_addresses),
                   state_global=state_global, detailed=detailed,
                   observed_services=sorted(self.service_addresses.values()),
                   semantics='observe original guest instructions')

    @property
    def task_count(self):
        return len(self.tasks)

    @property
    def application_task_count(self):
        return sum('descriptor_logical_id' in task for task in self.tasks.values())

    def _read(self, address, size):
        if not isinstance(address, int) or address < 0 or address + size > 1 << 32:
            return None
        try:
            return self.machine.read(address, size)
        except Exception:
            return None

    def _u32(self, address):
        data = self._read(address, 4)
        return int.from_bytes(data, 'little') if data is not None else None

    def _task_fields(self, handle, tcb, data):
        word = lambda offset: int.from_bytes(data[offset:offset + 4], 'little')
        return dict(handle=handle, tcb=tcb,
                    logical_id=word(self.logical_id_offset) & 0xff,
                    entry=word(0x30), native_saved_sp=word(0x34),
                    stack_size=word(0x3c), native_status_word=word(0x10))

    def _tcb_data(self, tcb):
        return self._read(tcb, max(0x40, self.logical_id_offset + 4))

    def task_info(self, handle):
        if not handle:
            return None
        obj = self._read(handle, 0x2c)
        if obj is None or obj[0x13] != 0x50:
            return None
        tcb = int.from_bytes(obj[0x28:0x2c], 'little')
        data = self._tcb_data(tcb) if tcb else None
        if data is None or int.from_bytes(data[0x0c:0x10], 'little') != handle:
            return None
        return self._task_fields(handle, tcb, data)

    def current(self):
        # Read each contiguous guest structure once. The state mode, object
        # type, and both TCB/handle links remain checked on every observation;
        # no scheduler identity is cached across guest execution.
        state = self._u32(self.state_global)
        if not state:
            return None
        state_data = self._read(state, 0x18)
        if state_data is None or not 0 < state_data[0] < 0x80:
            return None
        tcb = int.from_bytes(state_data[0x14:0x18], 'little')
        data = self._tcb_data(tcb) if tcb else None
        if data is None:
            return None
        handle = int.from_bytes(data[0x0c:0x10], 'little')
        obj = self._read(handle, 0x2c) if handle else None
        if obj is None or obj[0x13] != 0x50 or int.from_bytes(obj[0x28:0x2c], 'little') != tcb:
            return None
        info = self._task_fields(handle, tcb, data)
        info['scheduler_state'] = state
        return info

    def current_id(self):
        info = self.current()
        return info['logical_id'] if info else 'bootstrap'

    def context(self):
        info = self.current()
        result = dict(task=info['logical_id'] if info else 'bootstrap', pc=self.cpu.reg(15))
        if info:
            result.update(native_tcb=info['tcb'], native_handle=info['handle'])
        return result

    def queue_info(self, handle):
        data = self._read(handle, 0x30) if handle else None
        if data is None or data[0x13] != 0x4d:
            return None
        word = lambda offset: int.from_bytes(data[offset:offset + 4], 'little')
        value = word(0x28)
        balance = value - (1 << 32) if value & 0x80000000 else value
        return dict(handle=handle, capacity=word(0x24),
                    native_balance=balance, native_transfer_counter=word(0x2c),
                    list_next=word(0x1c), list_previous=word(0x20))

    def message_info(self, pointer):
        data = self._read(pointer, 12)
        if data is None:
            return None
        length = int.from_bytes(data[8:10], 'little')
        result = dict(pointer=pointer, pool=data[0], ownership=data[1],
                      source=data[4], destination=data[5], payload_length=length,
                      event=int.from_bytes(data[10:12], 'little'))
        payload = self._read(pointer + 12, min(length, 16))
        if payload is not None:
            result['payload_prefix'] = payload.hex()
        return result

    def _entry(self, uc, address, size, name):
        args = [self.cpu.reg(i) for i in range(4)]
        sp, lr = self.cpu.reg(13), self.cpu.reg(14)
        task = self.current_id()
        if task != self.last_task:
            self.trace('task', 'native_task_observed', task=task, previous=self.last_task,
                       pc=address, sp=sp)
            self.last_task = task
        self.calls[name] += 1
        stack = self._read(sp, 16) if self.detailed or name == "task_create" else None
        call = dict(service=name, target=address, args=args, sp=sp, lr=lr,
                    cpsr=self.cpu.cpsr, task=task,
                    stack_args=[int.from_bytes(stack[i:i+4], 'little') for i in range(0, 16, 4)] if stack else [])
        self.trace('task', 'native_service_enter', **call)
        if name == 'task_create':
            self.machine.mark('native_task_creation', pc=address)
        elif name == 'task_resume':
            info = self.task_info(args[0])
            if info:
                self.tasks.setdefault(args[0], {}).update(info)
                self.trace('task', 'native_task_resume', **info)
                if info['logical_id'] == 64:
                    self.machine.mark('task64_created', handle=args[0], tcb=info['tcb'])
        elif name == 'queue_send':
            pointer = self._u32(args[1])
            message = self.message_info(pointer) if pointer else None
            call['message'] = message
            self.trace('queue', 'native_send_enter', task=task, queue=args[0], message=message)
        elif name == 'queue_receive':
            self.trace('queue', 'native_receive_enter', task=task, queue=args[0],
                       output=args[1], timeout=args[3])
        if not self.observe_returns:
            return
        before = {}
        # Generic argument memory snapshots are diagnostics, not RTOS
        # behavior. Essential observations read only the specific output
        # handles/message pointers required below.
        if self.detailed:
            for pointer in args:
                data = self._read(pointer, 16)
                if data is not None:
                    before[pointer] = data
        call['before'] = before
        return_address = lr & ~1
        self.pending_returns[return_address].append(call)
        if return_address not in self.return_hooks:
            self.return_hooks[return_address] = self.uc.hook_add(UC_HOOK_CODE, self._returned,
                                                               begin=return_address, end=return_address)

    def _returned(self, uc, address, size, user):
        pending = self.pending_returns.get(address)
        if not pending:
            return
        sp = self.cpu.reg(13)
        thumb = bool(self.cpu.cpsr & 0x20)
        index = next((i for i in range(len(pending) - 1, -1, -1)
                      if pending[i]['sp'] == sp and bool(pending[i]['lr'] & 1) == thumb), None)
        if index is None:
            return
        call = pending.pop(index)
        if not pending:
            del self.pending_returns[address]
        name, args, result = call['service'], call['args'], self.cpu.reg(0)
        self.completed[name] += 1
        changes = []
        for pointer, before in call['before'].items():
            after = self._read(pointer, len(before))
            if after is not None and before != after:
                changes.append(dict(address=pointer, before=before.hex(), after=after.hex()))
        self.trace('task', 'native_service_return', service=name, target=call['target'],
                   callsite=address, task=call['task'], current_task=self.current_id(),
                   result=result, outputs=changes)
        if result != 0:
            return
        if name == 'task_create':
            handle = self._u32(args[0])
            info = self.task_info(handle)
            if info:
                info.update(entry_argument=args[2], stack_argument=args[3],
                            stack_arguments=call['stack_args'])
                descriptor = self.descriptors.get((args[2], args[3], call['stack_args'][0])) if call['stack_args'] else None
                if descriptor is not None:
                    info['descriptor_logical_id'] = descriptor
                self.tasks[handle] = info
                self.machine.mark('stateful_rtos', implementation='original copied RTOS')
                self.trace('task', 'native_task_created', count=self.task_count, **info)
                if self.application_task_count >= self.descriptor_count:
                    self.machine.mark('task_count', count=self.application_task_count, native_total=self.task_count)
        elif name == 'queue_create':
            handle = self._u32(args[0])
            info = self.queue_info(handle)
            if info:
                if self.queue_table <= args[0] < self.queue_table + 256 * 4:
                    info['logical_id'] = (args[0] - self.queue_table) // 4
                self.queues[handle] = info
                self.trace('queue', 'native_queue_created', **info)
        elif name == 'queue_send':
            message = call.get('message')
            if message:
                self.dependencies.add((call['task'], message['event'], message['destination']))
            self.trace('queue', 'native_send_complete', task=call['task'], queue=args[0], message=message)
        elif name == 'queue_receive':
            pointer = self._u32(args[1])
            message=self.message_info(pointer) if pointer else None
            self.trace('queue', 'native_receive_complete', task=call['task'], queue=args[0],message=message)
            self.machine.native_message_received(call['task'],message)

    def snapshot(self):
        tasks = []
        for handle, recorded in self.tasks.items():
            tasks.append(dict(recorded, **(self.task_info(handle) or {})))
        queues = []
        for logical in range(256):
            handle = self._u32(self.queue_table + 4 * logical)
            info = self.queue_info(handle)
            if info:
                queues.append(dict(logical_id=logical, **info))
        pending = [dict(service=call['service'], target=call['target'], return_address=address,
                        task=call['task'], sp=call['sp'], args=call['args'])
                   for address, calls in self.pending_returns.items() for call in calls]
        return dict(implementation='native guest RTOS, read-only observer',
                    observation_mode='detailed' if self.detailed else 'essential',
                    observed_services=sorted(self.service_addresses.values()),
                    current=self.current(),
                    task_count=self.task_count, application_task_count=self.application_task_count, tasks=tasks, queues=queues,
                    service_calls=dict(self.calls), service_completions=dict(self.completed),
                    pending_calls=pending,
                    dependencies=[dict(producer=p, event=e, consumer=c) for p,e,c in
                                  sorted(self.dependencies, key=lambda item: (str(item[0]), item[1], item[2]))])