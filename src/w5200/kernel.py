"""Exact-address resident ABI HLE; never intercept copied native FE code.

This module is opt-in at the machine integration boundary. The supplied image
currently supplies executable FE services itself; this HLE is for profiles that
actually call missing FFFE resident entries. Synthetic objects, FIFO scheduling,
and allocator implementation choices are explicitly emulator policy.
"""
from collections import deque
from dataclasses import dataclass
import json
import struct
from .objects import Task, TaskState, FIFOQueue, Semaphore, EventFlags, FixedPool, VariablePool
from .trace import Trap


@dataclass
class Wait:
    task: int
    kind: str
    service: int
    output: int | None = None
    result: int = 0


class Kernel:
    def __init__(self, machine):
        self.m = machine
        self.cpu = machine.cpu
        self.trace = machine.trace
        self.config = machine.config
        memory = self.config["memory"]
        self.aperture_base = memory["hle_base"]
        self.aperture_end = self.aperture_base + memory["hle_size"]
        self.task_return_address = self.aperture_base
        self.cursor = self.aperture_base + 16
        self.tasks = {}
        self.root = None
        self.current = None
        self.ready = deque()
        self.queues = {}
        self.semaphores = {}
        self.events = {}
        self.fixed_pools = {}
        self.variable_pools = {}
        self.callbacks = {}
        self.dependencies = []
        self.queue_producers = {}
        self.lock_depth = 0
        self.idle = False
        self.engaged = False
        self.service = None
        self.first_use = set()
        self.policies = {int(address, 0) if isinstance(address, str) else address: policy
                         for address, policy in self.config.get("hle", {}).get("services", {}).items()}
        self.handlers = {
            0xFFFE6034: self.enter_critical, 0xFFFE6024: self.leave_critical,
            0xFFFEA17C: self.current_handle, 0xFFFEA654: self.task_info,
            0xFFFEA670: self.create_task, 0xFFFEA210: self.resume_task,
            0xFFFEA6B8: self.create_queue, 0xFFFEB018: self.receive,
            0xFFFEBCE4: self.send, 0xFFFEA6DC: self.create_semaphore,
            0xFFFEADB4: self.acquire_semaphore, 0xFFFEBF4C: self.signal_semaphore,
            0xFFFEBFF0: self.release_semaphore, 0xFFFEA5E8: self.create_event,
            0xFFFEAEAC: self.wait_event, 0xFFFEAB2C: self.extract_event,
            0xFFFEBBE4: self.update_event, 0xFFFEA79C: self.create_fixed_pool,
            0xFFFEB850: self.allocate_fixed, 0xFFFEC190: self.free_fixed,
            0xFFFEA7CC: self.create_variable_pool, 0xFFFEB150: self.allocate_variable,
            0xFFFEBE0C: self.allocation_size, 0xFFFEB554: self.free_variable,
            0xFFFEA7F4: self.register_callback, 0xFFFE4E08: self.settle_barrier,
            0xFFFEA198: self.task_status,
        }

    def reg(self, n):
        return self.cpu.reg(n)

    def stack(self, byte_offset):
        return self.m.u32(self.reg(13) + byte_offset)

    def current_id(self):
        task = self.current if self.current is not None else self.root
        if task is None:
            return "bootstrap"
        value = self.m.u32(task.tcb + 112)
        if value != 0xFFFFFFFF:
            return value
        return "bootstrap" if task is self.root else f"task:{task.handle:08x}"

    def _write(self, address, data, service=None):
        data = bytes(data)
        self.m.write(address, data)
        self.trace("hle", "output", target=service or self.service,
                   address=address, size=len(data), data=data.hex(), synthetic=
                   self.aperture_base <= address < self.aperture_end)

    def _w32(self, address, value, service=None):
        self._write(address, struct.pack("<I", value & 0xFFFFFFFF), service)

    def _arena(self, size):
        pointer = (self.cursor + 3) & ~3
        if pointer + size > self.aperture_end:
            raise Trap("Synthetic HLE aperture exhausted")
        self.cursor = pointer + size
        self._write(pointer, bytes(size))
        return pointer

    def _handle(self):
        return self._arena(4)

    def _name(self, pointer):
        data = bytearray()
        for i in range(64):
            byte = self.m.read(pointer + i, 1)[0]
            if not byte:
                break
            data.append(byte)
        return data.decode("ascii", errors="replace")

    def _ensure_root(self):
        if self.root is None:
            handle, tcb = self._handle(), self._arena(128)
            self._w32(tcb + 112, 0xFFFFFFFF)
            self.root = Task(handle, "bootstrap", self.reg(15), self.reg(13), 0, 0, tcb,
                             state=TaskState.RUNNING)
            self.tasks[handle] = self.root
            self.trace("task", "synthetic_root", handle=handle, tcb=tcb,
                       policy="lazy current-context identity; not a firmware-created child")
        return self.root

    def _active(self):
        return self.current if self.current is not None else self._ensure_root()

    def _finish(self, result=0):
        self.trace("hle", "return", target=self.service, task=self.current_id(),
                   result=result & 0xFFFFFFFF, lr=self.reg(14))
        self.cpu.return_call(result)

    def _ready(self, task):
        task.state = TaskState.READY
        if task.handle not in self.ready:
            self.ready.append(task.handle)

    def _switch(self):
        while self.ready:
            task = self.tasks[self.ready.popleft()]
            if task.state != TaskState.READY:
                continue
            if task.context is None:
                raise Trap(f"Ready task {task.name} lacks a CPU context")
            self.current = None if task is self.root else task
            self.cpu.restore(task.context)
            task.state = TaskState.RUNNING
            self.idle = False
            self.trace("task", "switch", handle=task.handle, name=task.name,
                       logical_id=self.current_id(), cpsr=self.cpu.cpsr, pc=self.reg(15))
            return True
        self.idle = True
        self.trace("task", "idle", states={str(h): str(t.state) for h, t in self.tasks.items()})
        return False

    def after_quantum(self):
        """Call only when this HLE scheduler owns execution, never for native RTOS."""
        if not self.engaged or self.lock_depth or self.idle:
            return False
        task = self._active()
        if task.state != TaskState.RUNNING:
            return self._switch()
        task.context = self.cpu.save()
        self._ready(task)
        return self._switch()

    def _block(self, wait, state):
        if self.lock_depth:
            raise Trap("Blocking resident service attempted under scheduler lock")
        task = self._active()
        task.wait = wait
        # Return semantics are established now; output memory/result are completed
        # before the saved context becomes runnable again.
        self.cpu.return_call(wait.result)
        task.context = self.cpu.save()
        task.state = state
        self.trace("task", "block", handle=task.handle, name=task.name,
                   logical_id=self.current_id(), state=str(state), service=wait.service)
        self._switch()

    def _wake(self, wait, result=0, output_value=None):
        task = self.tasks[wait.task]
        if task.wait is not wait:
            raise Trap("Stale RTOS waiter attempted to wake a different pending call")
        if wait.output is not None and output_value is not None:
            self._w32(wait.output, output_value, wait.service)
        live = self.cpu.save()
        self.cpu.restore(task.context)
        self.cpu.set_reg(0, result)
        task.context = self.cpu.save()
        self.cpu.restore(live)
        task.wait = None
        self._ready(task)
        self.trace("task", "wake", handle=task.handle, name=task.name,
                   service=wait.service, result=result, output=output_value)

    def terminate_current(self):
        if self.lock_depth:
            raise Trap("Task returned while holding the scheduler lock")
        task = self._active()
        task.context = self.cpu.save()
        task.state = TaskState.TERMINATED
        self.trace("task", "terminated", handle=task.handle, name=task.name)
        return self._switch()

    def _wait(self, kind, output=None):
        return Wait(self._active().handle, kind, self.service, output)

    def _blocking(self, timeout):
        if timeout == 0:
            return True
        if timeout == 0xFFFFFFFF:
            return False
        raise Trap(f"Finite RTOS timeout {timeout} has no established tick contract")

    def _valid_ram_span(self, address, size):
        if size < 0 or address + size > 0x100000000:
            return False
        memory = self.config["memory"]
        regions = [(memory["sram_base"], memory["sram_size"]),
                   (memory["ram_base"], memory["ram_size"])] + list(memory.get("shared", []))
        return any(base <= address and address + size <= base + extent for base, extent in regions)

    def _resolve(self, objects, handle, kind):
        if handle not in objects:
            raise Trap(f"Unknown {kind} handle {handle:#010x}")
        return objects[handle]

    def dispatch(self, target):
        self.service = target
        first = target not in self.first_use
        self.first_use.add(target)
        try:
            stack = [self.stack(i) for i in range(0, 32, 4)]
        except Exception:
            stack = []
        self.trace("hle", "service_call", target=target, first_use=first,
                   task=self.current_id(), name=self.current.name if self.current else "bootstrap",
                   lr=self.reg(14), cpsr=self.cpu.cpsr, thumb=bool(self.cpu.cpsr & 0x20),
                   registers=[self.reg(i) for i in range(13)], sp=self.reg(13), stack=stack)
        policy = self.policies.get(target, {})
        mode = policy.get("policy", "stateful" if target in self.handlers else "strict_trap").lower()
        if policy:
            self.trace("hle", "policy_override", target=target, override=policy)
        if mode == "block_unsupported_task":
            self._quarantine(target, policy)
            return
        if mode == "strict_trap" or target not in self.handlers:
            self._unknown(target)
        if mode not in {"stateful", "synthetic_completion"}:
            raise Trap(f"Unimplemented policy {mode!r} for {target:#010x}; no generic success override")
        self.engaged = True
        try:
            self.handlers[target]()
        except (ValueError, KeyError) as error:
            raise Trap(f"Resident contract {target:#010x}: {error}") from error

    def _unknown(self, target):
        report = {"target": target, "lr": self.reg(14), "task": self.current_id(),
                  "cpsr": self.cpu.cpsr, "registers": [self.reg(i) for i in range(16)],
                  "scheduler": self.snapshot()}
        self.trace("hle", "trap", **report)
        raise Trap("STRICT_TRAP resident call " + json.dumps(report, default=str))

    def _quarantine(self, target, policy):
        identity = self.current_id()
        name = self.current.name if self.current else "bootstrap"
        allowed = policy.get("allowed_tasks", [])
        critical = {64}
        changed = True
        while changed:
            previous = set(critical)
            critical.update(edge["producer"] for edge in self.dependencies if edge["destination"] in critical)
            changed = critical != previous
        if identity in critical or (identity not in allowed and name not in allowed):
            raise Trap(f"Quarantine is not proven safe/explicitly allowed for task {identity} ({name})")
        self.engaged = True
        self._block(self._wait("unsupported"), TaskState.BLOCKED_UNSUPPORTED)

    def enter_critical(self):
        self.lock_depth += 1
        self.trace("task", "critical_enter", depth=self.lock_depth)
        self._finish()

    def leave_critical(self):
        if self.lock_depth == 0:
            raise Trap("Unbalanced scheduler critical-section exit")
        self.lock_depth -= 1
        self.trace("task", "critical_leave", depth=self.lock_depth)
        self._finish()

    def current_handle(self):
        self._finish(self._active().handle)

    def task_info(self):
        handle, output = self.reg(0), self.reg(1)
        task = self._resolve(self.tasks, handle, "task")
        self._w32(output, task.tcb)
        self._finish()

    def create_task(self):
        output, name_ptr, entry, base = [self.reg(i) for i in range(4)]
        size, priority = self.stack(0), self.stack(8)
        if not size or not self._valid_ram_span(base, size):
            raise Trap(f"Task stack is outside configured writable RAM: {base:#x}+{size:#x}")
        self._ensure_root()
        handle, tcb = self._handle(), self._arena(128)
        self._w32(tcb + 112, 0xFFFFFFFF)
        task = Task(handle, self._name(name_ptr), entry, base, size, priority, tcb)
        live = self.cpu.save()
        self.cpu.branch(entry)
        self.cpu.set_reg(13, task.initial_sp(self.config["scheduler"].get("stack_alignment", 8)))
        self.cpu.set_reg(14, self.task_return_address)
        task.context = self.cpu.save()
        self.cpu.restore(live)
        self.tasks[handle] = task
        self._w32(output, handle)
        self.trace("task", "create_task", handle=handle, name=task.name, entry=entry,
                   pc=task.entry_pc, thumb=task.entry_thumb, stack_base=base, stack_size=size,
                   priority=priority, tcb=tcb, policy="inherit creator CPU mode/registers; aligned descending stack")
        self.m.mark("hle_task_created", handle=handle)
        self._finish()

    def resume_task(self):
        task = self._resolve(self.tasks, self.reg(0), "task")
        if task.state == TaskState.CREATED_SUSPENDED:
            self._ready(task)
        elif task.state not in {TaskState.READY, TaskState.RUNNING}:
            raise Trap(f"Resume is not established for task state {task.state}")
        self._finish()

    def create_queue(self):
        output, name_ptr = self.reg(0), self.reg(1)
        handle = self._handle()
        queue = FIFOQueue()
        queue.name = self._name(name_ptr)
        queue.limit = self.reg(2)
        self.queues[handle] = queue
        self._w32(output, handle)
        self.trace("queue", "create", handle=handle, name=queue.name, capacity_metadata=queue.limit)
        self._finish()

    def receive(self):
        handle, output = self.reg(0), self.reg(1)
        if self.reg(2) != 1:
            raise Trap("Only single-word queue receive is established")
        queue = self._resolve(self.queues, handle, "queue")
        blocking = self._blocking(self.reg(3))
        wait = self._wait("queue", output)
        pointer = queue.receive(wait, blocking=blocking)
        if pointer is not None:
            self._w32(output, pointer)
            self.trace("queue", "receive", handle=handle, pointer=pointer, task=self.current_id())
            self._finish()
        elif blocking:
            self._block(wait, TaskState.BLOCKED_QUEUE)
        else:
            self._w32(output, 0)
            self._finish(1)

    def enqueue(self, handle, pointer, producer="host"):
        """External injection uses a real guest allocation and the normal queue."""
        queue = self._resolve(self.queues, handle, "queue")
        header = self.m.read(pointer, 12)
        destination, event = header[5], int.from_bytes(header[10:12], "little")
        edge = {"producer": producer, "destination": destination, "message_id": event, "queue": handle}
        self.dependencies.append(edge)
        self.queue_producers.setdefault(handle, set()).add(producer)
        self.trace("dependency", "message", **edge)
        waiter = queue.send(pointer)
        if waiter is not None:
            self._wake(waiter, output_value=pointer)
        self.trace("queue", "send", handle=handle, pointer=pointer, producer=producer, destination=destination, message_id=event)
        if self.idle:
            self._switch()

    def send(self):
        handle, pointer_cell = self.reg(0), self.reg(1)
        pointer = self.m.u32(pointer_cell)
        self.enqueue(handle, pointer, self.current_id())
        self._finish()

    def create_semaphore(self):
        output, name_ptr, initial = self.reg(0), self.reg(1), self.reg(2)
        handle = self._handle()
        sem = Semaphore(1 if initial == 0xFFFFFFFF else initial)
        sem.name = self._name(name_ptr)
        self.semaphores[handle] = sem
        self._w32(output, handle)
        self.trace("semaphore", "create", handle=handle, initial_argument=initial, count=sem.count)
        self._finish()

    def acquire_semaphore(self):
        sem = self._resolve(self.semaphores, self.reg(0), "semaphore")
        blocking = self._blocking(self.reg(2))
        wait = self._wait("semaphore")
        if sem.acquire(wait, blocking):
            self._finish()
        elif blocking:
            self._block(wait, TaskState.BLOCKED_SEMAPHORE)
        else:
            self._finish(1)

    def _release_semaphore(self, count):
        sem = self._resolve(self.semaphores, self.reg(0), "semaphore")
        for wait in sem.release(count):
            self._wake(wait)
        self._finish()

    def signal_semaphore(self):
        self._release_semaphore(1)

    def release_semaphore(self):
        self._release_semaphore(self.reg(1))

    def create_event(self):
        output = self.reg(0)
        handle = self._handle()
        self.events[handle] = EventFlags()
        self._w32(output, handle)
        self._finish()

    def wait_event(self):
        event = self._resolve(self.events, self.reg(0), "event")
        # Established wrapper requests any low-16-bit flag, then clears it explicitly.
        if (self.reg(1), self.reg(2), self.reg(3), self.stack(0)) != (0xFFFF, 0xFFFF, 0, 0):
            raise Trap("Event wait predicate outside established (FFFF,FFFF,0,0) contract")
        wait = self._wait("event")
        bits = event.wait(self.reg(1), wait)
        if bits is None:
            self._block(wait, TaskState.BLOCKED_EVENT)
        else:
            self._finish(bits)

    def extract_event(self):
        self._finish(self.reg(0) & 0xFFFF)

    def update_event(self):
        event = self._resolve(self.events, self.reg(0), "event")
        for wait, bits in event.update(self.reg(1), self.reg(2)):
            self._wake(wait, bits)
        self._finish()

    def create_fixed_pool(self):
        output, name_ptr, arg2, arg3 = [self.reg(i) for i in range(4)]
        count, capacity = self.stack(0), self.stack(4)
        if not count or not capacity:
            raise Trap("Fixed-pool count/capacity must be positive")
        candidates = [(base, extent) for base, extent in ((arg2, arg3), (arg3, arg2))
                      if extent >= count * capacity and self._valid_ram_span(base, extent)]
        if len(candidates) != 1:
            raise Trap(f"Ambiguous fixed-pool backing: args={arg2:#x},{arg3:#x}, count={count}, capacity={capacity}")
        base, extent = candidates[0]
        pool = FixedPool(base, capacity, count)
        pool.descriptor_size = extent
        pool.waiters = deque()
        handle = self._handle()
        self.fixed_pools[handle] = pool
        self._w32(output, handle)
        self.trace("allocator", "fixed_create", handle=handle, base=base, capacity=capacity,
                   count=count, descriptor_size=extent, name=self._name(name_ptr),
                   policy="host free list; native allocator overhead is not guest metadata")
        self._finish()

    def allocate_fixed(self):
        pool = self._resolve(self.fixed_pools, self.reg(0), "fixed pool")
        if self.reg(2) != 1:
            raise Trap("Only single-block fixed allocation is established")
        output = self.reg(1)
        blocking = self._blocking(self.reg(3))
        pointer = pool.allocate()
        if pointer is not None:
            self._w32(output, pointer)
            self._finish()
        elif blocking:
            wait = self._wait("fixed_pool", output)
            pool.waiters.append(wait)
            self._block(wait, "BLOCKED_POOL")
        else:
            self._w32(output, 0)
            self._finish(1)

    def _owner(self, pools, pointer):
        owners = [pool for pool in pools.values() if pointer in pool.allocations]
        if len(owners) != 1:
            raise Trap(f"Invalid or multiply-owned allocation {pointer:#010x}")
        return owners[0]

    def free_fixed(self):
        pool = self._owner(self.fixed_pools, self.reg(0))
        pool.free(self.reg(0))
        if pool.waiters:
            self._wake(pool.waiters.popleft(), output_value=pool.allocate())
        self._finish()

    def create_variable_pool(self):
        output, name_ptr, base, size = [self.reg(i) for i in range(4)]
        if not size or not self._valid_ram_span(base, size):
            raise Trap("Variable pool backing is outside configured writable RAM")
        handle = self._handle()
        self.variable_pools[handle] = VariablePool(base, size)
        self._w32(output, handle)
        self.trace("allocator", "variable_create", handle=handle, base=base, size=size, name=self._name(name_ptr))
        self._finish()

    def allocate_variable(self):
        pool = self._resolve(self.variable_pools, self.reg(0), "variable pool")
        pointer = pool.allocate(self.reg(1))
        self._w32(self.reg(2), pointer if pointer is not None else 0)
        self._w32(self.reg(3), pool.allocation_size(pointer) if pointer is not None else 0)
        self._finish(0 if pointer is not None else 1)

    def allocation_size(self):
        pointer, output = self.reg(0), self.reg(1)
        self._w32(output, self._owner(self.variable_pools, pointer).allocation_size(pointer))
        self._finish()

    def free_variable(self):
        pointer = self.reg(0)
        self._owner(self.variable_pools, pointer).free(pointer)
        self._finish()

    def register_callback(self):
        index, callback = self.reg(0), self.reg(1)
        self.callbacks[index] = callback
        self.trace("timer", "callback_registration", index=index, callback=callback, thumb=bool(callback & 1))
        self._finish()

    def settle_barrier(self):
        devices = getattr(self.m, "devices", None)
        if devices is not None and hasattr(devices, "barrier"):
            devices.barrier()
        self.trace("mmio", "settle_barrier", confidence="STRONG INFERENCE", policy="synthetic completion")
        self._finish()

    def task_status(self):
        # The 36-byte storage status query is documented, but its precise return
        # callsites are profile-dependent after runtime rebasing discoveries.
        callsites = self.policies.get(self.service, {}).get("callsites", [])
        allowed = [int(value, 0) if isinstance(value, str) else value for value in callsites]
        if self.reg(14) not in allowed:
            raise Trap("Task-status synthetic completion requires an exact evidenced callsite override")
        self._write(self.reg(1), bytes(36))
        self._finish()

    def snapshot(self):
        return {"current": self.current.handle if self.current else None,
                "idle": self.idle, "ready": list(self.ready), "lock_depth": self.lock_depth,
                "tasks": [{"handle": task.handle, "name": task.name, "entry": task.entry,
                           "stack_base": task.stack_base, "stack_size": task.stack_size,
                           "priority": task.priority, "tcb": task.tcb, "state": str(task.state),
                           "wait": vars(task.wait) if task.wait else None}
                          for task in self.tasks.values()],
                "queues": {str(handle): {"messages": list(queue.messages),
                            "waiters": [vars(wait) for wait in queue.waiters]}
                           for handle, queue in self.queues.items()},
                "semaphores": {str(handle): {"count": sem.count, "waiters": len(sem.waiters)}
                               for handle, sem in self.semaphores.items()},
                "events": {str(handle): event.flags for handle, event in self.events.items()},
                "callbacks": self.callbacks, "dependencies": self.dependencies[-64:]}
