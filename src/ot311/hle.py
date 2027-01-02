"""Guarded HLE for OT-311 high-window calls missing from the repair dump.


The supplied image ends at 0x03D9FFFF. Native boot calls library entries in
0x03DA0000-0x03DFFFFF. Those bodies are absent; this module implements only
services whose caller ABI is established from the dump and the external IDA C.
Unknown entries trap. See docs/devices/alcatel-ot311/high-window-hle.md.
"""
from collections import deque
import struct

from phoneemu.errors import Trap

from .hardware import HIGH_IMAGE_START, IMAGE_BASE, IMAGE_WINDOW, MAIN_RAM_BASE


IRQ_DISABLE = 0x03DFC1F2
IRQ_ENABLE = 0x03DFC1D0
MODE_SELECT = 0x03DFC248
LIB_INIT = 0x03DFC12C
BOARD_FLAG = 0x03DDD7CA
FP_STATUS_ADDR = 0x03DDD7CC
IRQ_SOURCE_ENABLE = 0x03DFC000
IRQ_SOURCE_DISABLE = 0x03DFC01C
HEAP_ATTACH = 0x03DDF6CC
IRQ_HOOK = 0x03DDE528
EVENT_QUERY = 0x03DDFE54
MUTEX_CREATE = 0x03DDEBD8
MUTEX_LOCK = 0x03DDEBEE
MUTEX_UNLOCK = 0x03DDEC30
POOL_CREATE = 0x03DDFC48
POOL_ALLOC = 0x03DDFC6C
POOL_FREE = 0x03DDFAB6
BOARD_INIT = 0x03DFC214
SERIAL_START = 0x03DFC35C
SERIAL_STOP = 0x03DFC372
PANEL_COPY = 0x03DFD800
PANEL_HOOK_A = 0x03DFD810
PANEL_HOOK_B = 0x03DFD820
PANEL_HOOK_C = 0x03DFD830
MUTEX_SIGNAL = 0x03DDECFA
SLOT_START = 0x03DFE39A
STATUS_QUERY = 0x03DFD59C
INIT_QUERY = 0x03DDF2AC
OBJECT_CREATE = 0x03DDFA56
OBJECT_INIT = 0x03DDEAAC
CTOR_A = 0x03DDD7E4
CTOR_B = 0x03DDD808
SCHED_INIT = 0x03DDE4B4
TASK_CREATE = 0x03DDE7C0
SCHED_START = 0x03DDE4E6
TASK_EXIT = 0x03DFD840
TASK_ARM = 0x03DDE1F4
CALLBACK_REGISTER = 0x03DDEC6A
EVENT_ARM = 0x03DDE206
QUEUE_BIND = 0x03DDFDB0
QUEUE_SEND = 0x03DDFDC2
QUEUE_RECEIVE = 0x03DDFDF8
SUBSYS_INIT = 0x03DDE728
SUBSYS_INIT_B = 0x03DDF6C8
SUBSYS_INIT_C = 0x03DDE278
SERVICE_START = 0x03DDE2B4
SERVICE_BIND = 0x03DDE72C
SERVICE_ARM = 0x03DDE2E6
SERVICE_READY = 0x03DDE3D8
SERVICE_OPEN = 0x03DDE95E
QUEUE_OPEN = 0x03DE04A8
QUEUE_BIND_B = 0x03DDFF22
SERVICE_REQUEST = 0x03DE0100
HEAP_ALLOC = 0x03DE06CC
BOARD_QUERY = 0x03DFD598
QUEUE_OPEN_B = 0x03DDFE1C
BUFFER_ATTACH = 0x03DE0682
MSG_ALLOC = 0x03DDFE2E
BUFFER_SUBMIT = 0x03DE0158
MSG_POST = 0x03DDFDD4
SERVICE_RECEIVE = 0x03DE0324
EVENT_WAIT = 0x03DDEA66
BOARD_STATE = 0x03DFE08C
BOARD_RECORD = 0x03DFE02C
BOARD_NOTIFY = 0x03DFE0A6
BOARD_MODE = 0x03DFE0AE
MUTEX_LOCK_B = 0x03DDED0C
MUTEX_UNLOCK_B = 0x03DDED1E
POOL_ALLOC_B = 0x03DDFB22
EVENT_WAIT_FLAGS = 0x03DDEAEE
OBJECT_SET = 0x03DDEAD8
EVENT_CONSUME = 0x03DDEAC2
EVENT_WAIT_MASK = 0x03DDEB5A
MAILBOX_CREATE = 0x03DDF2C0
SERVICE_ENABLE = 0x03DDEE3E
MAILBOX_QUERY = 0x03DDF552
RECORD_INIT = 0x03DDFCC8
RECORD_PUSH = 0x03DDFCD4
RECORD_POP = 0x03DDFD32
RECORD_FULL = 0x10001000
TASK_READY_A = 0x03DDE218
TASK_READY_B = 0x03DDE22A
TASK_READY_C = 0x03DDED42
# Native 0x03C24778 indexes 20-byte records at 0x0303B754 by (id & 0x7FF).
# The repair dump never writes that table after the BSS clear; the missing
# library is treated as publishing a slot when the matching queue is opened.
SLOT_TABLE = 0x0303B754
SLOT_COUNT = 0x4D
SLOT_STRIDE = 20
TASK_STACK_BASE = MAIN_RAM_BASE + 0xC0000
TASK_STACK_SIZE = 0x2000
POOL_HEAP_BASE = MAIN_RAM_BASE + 0xE0000
POOL_HEAP_LIMIT = MAIN_RAM_BASE + 0xF0000
# Virtual ARM C library FPSCR cell. Firmware receives this pointer and owns
# the word; the address itself is an emulator placement, not a recovered ROM
# symbol. Main RAM is already mapped and otherwise unused at this offset.
FP_STATUS_WORD = MAIN_RAM_BASE + 0xF0000

# TENTATIVE names from caller shape, not recovered ROM symbols.
SERVICES = {
    IRQ_DISABLE: 'irq_disable',
    IRQ_ENABLE: 'irq_enable',
    MODE_SELECT: 'mode_select',
    LIB_INIT: 'lib_init',
    BOARD_FLAG: 'board_flag',
    FP_STATUS_ADDR: 'fp_status_addr',
    IRQ_SOURCE_ENABLE: 'irq_source_enable',
    IRQ_SOURCE_DISABLE: 'irq_source_disable',
    HEAP_ATTACH: 'heap_attach',
    IRQ_HOOK: 'irq_hook',
    EVENT_QUERY: 'event_query',
    MUTEX_CREATE: 'mutex_create',
    MUTEX_LOCK: 'mutex_lock',
    MUTEX_UNLOCK: 'mutex_unlock',
    POOL_CREATE: 'pool_create',
    POOL_ALLOC: 'pool_alloc',
    POOL_FREE: 'pool_free',
    BOARD_INIT: 'board_init',
    SERIAL_START: 'serial_start',
    SERIAL_STOP: 'serial_stop',
    PANEL_COPY: 'panel_copy',
    PANEL_HOOK_A: 'panel_hook',
    PANEL_HOOK_B: 'panel_hook',
    PANEL_HOOK_C: 'panel_hook',
    MUTEX_SIGNAL: 'mutex_signal',
    SLOT_START: 'slot_start',
    STATUS_QUERY: 'status_query',
    INIT_QUERY: 'init_query',
    OBJECT_CREATE: 'object_create',
    OBJECT_INIT: 'object_init',
    CTOR_A: 'static_ctor',
    CTOR_B: 'static_ctor',
    SCHED_INIT: 'sched_init',
    TASK_CREATE: 'task_create',
    SCHED_START: 'sched_start',
    TASK_EXIT: 'task_exit',
    TASK_ARM: 'task_arm',
    CALLBACK_REGISTER: 'callback_register',
    EVENT_ARM: 'event_arm',
    QUEUE_BIND: 'queue_bind',
    QUEUE_SEND: 'queue_send',
    QUEUE_RECEIVE: 'queue_receive',
    SUBSYS_INIT: 'subsys_init',
    SUBSYS_INIT_B: 'subsys_init',
    SUBSYS_INIT_C: 'subsys_init',
    SERVICE_START: 'service_start',
    SERVICE_BIND: 'service_bind',
    SERVICE_ARM: 'service_arm',
    SERVICE_READY: 'service_ready',
    SERVICE_OPEN: 'service_ready',
    QUEUE_OPEN: 'queue_open',
    QUEUE_BIND_B: 'queue_bind',
    SERVICE_REQUEST: 'service_request',
    HEAP_ALLOC: 'heap_alloc',
    BOARD_QUERY: 'board_query',
    QUEUE_OPEN_B: 'queue_open',
    BUFFER_ATTACH: 'buffer_attach',
    MSG_ALLOC: 'heap_alloc',
    BUFFER_SUBMIT: 'buffer_submit',
    MSG_POST: 'msg_post',
    SERVICE_RECEIVE: 'service_receive',
    EVENT_WAIT: 'event_wait',
    BOARD_STATE: 'board_state',
    BOARD_RECORD: 'board_record',
    BOARD_NOTIFY: 'board_notify',
    BOARD_MODE: 'board_mode',
    MUTEX_LOCK_B: 'mutex_lock',
    MUTEX_UNLOCK_B: 'mutex_unlock',
    POOL_ALLOC_B: 'pool_alloc',
    EVENT_WAIT_FLAGS: 'event_wait_flags',
    OBJECT_SET: 'event_set',
    EVENT_CONSUME: 'event_consume',
    EVENT_WAIT_MASK: 'event_wait_mask',
    MAILBOX_CREATE: 'mailbox_create',
    SERVICE_ENABLE: 'service_start',
    MAILBOX_QUERY: 'mailbox_query',
    RECORD_INIT: 'record_init',
    RECORD_PUSH: 'record_push',
    RECORD_POP: 'record_pop',
    TASK_READY_A: 'task_ready',
    TASK_READY_B: 'task_ready',
    TASK_READY_C: 'task_ready',
}


class HighWindowHLE:
    def __init__(self, machine, *, enabled=True):
        self.machine = machine
        self.enabled = enabled
        self.irq_mask = 0
        self.board_flag = 0
        self.irq_sources = 0
        self.heap = 0
        self.irq_hook_mask = 0
        self.mutexes = {}
        self.pools = {}
        self.next_pool = 1
        self.pool_heap = POOL_HEAP_BASE
        self.pool_blocks = {}
        self.slot_count = 0
        self.status_byte = 0
        self.board_state = 0
        self.board_record = bytes(8)
        self.board_mode = 0
        self.objects = set()
        self.events = {}
        self.tasks = []
        self.scheduler_running = False
        self.current_task = None
        self.boot_context = None
        self.blocked = {}
        self.callbacks = []
        self.next_object = 1
        self.queues = {}
        self.services = []
        self.next_request = 1
        self.mailboxes = {}
        self.next_mailbox = 1
        self.records = {}
        self.switched = False
        self.calls = 0
        self._handlers = {}
        self.machine.memory.write(FP_STATUS_WORD, b'\x00\x00\x00\x00')
        self.recent = deque(maxlen=64)

    def owns(self, address):
        pc = address & ~1
        image_end = IMAGE_BASE + len(self.machine.firmware.data)
        return image_end <= pc < IMAGE_BASE + IMAGE_WINDOW

    def dispatch(self, address, *, complete=True):
        if not self.enabled:
            raise Trap(self._missing(address))
        pc = address & ~1
        name = SERVICES.get(pc)
        cpu = self.machine.cpu
        args = [cpu.reg(n) for n in range(4)]
        if name is None:
            lr = cpu.reg(14)
            raise Trap(
                f'Unknown OT311 high-window HLE at {pc:#010x}; '
                f'LR={lr:#010x} r0-r3={[hex(v) for v in args]}; '
                f'supplied image ends at {IMAGE_BASE + len(self.machine.firmware.data):#010x}')
        handler = self._handlers.get(name)
        if handler is None:
            handler = getattr(self, f'_{name}')
            self._handlers[name] = handler
        result = handler(*args)
        self.calls += 1
        # Headless boots make hundreds of thousands of HLE calls. Build the
        # diagnostic row only when a trace sink is attached.
        if self.machine.trace_enabled:
            lr = cpu.reg(14)
            row = dict(service=name, address=pc, args=args, result=result, lr=lr,
                       cpsr=cpu.cpsr)
            self.recent.append(row)
            self.machine.trace('hle', name, **row, confidence=self._confidence(name))
        else:
            self.recent.append(dict(service=name, address=pc, result=result))
        if self.switched:
            return result
        if complete:
            cpu.return_call(result)
        else:
            # The trampoline stub returns through LR. A Thumb code hook cannot
            # rely on a PC write, so the service only publishes r0.
            cpu.set_reg(0, 0 if result is None else result)
        return result

    def _missing(self, address):
        image_end = IMAGE_BASE + len(self.machine.firmware.data)
        return (f'OT311 PC entered missing high image {address & ~1:#010x}; '
                f'supplied image ends at {image_end:#010x}')

    def _confidence(self, name):
        if name in ('irq_disable', 'irq_enable', 'fp_status_addr',
                    'irq_source_enable', 'irq_source_disable',
                    'mutex_create', 'mutex_lock', 'mutex_unlock',
                    'pool_create', 'pool_alloc',
                    'serial_start', 'serial_stop'):
            return 'STRONG INFERENCE'
        return 'TENTATIVE'

    def _store_word(self, address, value):
        if address & 3:
            raise Trap(f'OT311 HLE store to unaligned pointer {address:#010x}')
        self.machine.memory.write(address, struct.pack('<I', value & 0xFFFFFFFF))

    def _store_half(self, address, value):
        if address & 1:
            raise Trap(f'OT311 HLE store to unaligned halfword {address:#010x}')
        self.machine.memory.write(address, struct.pack('<H', value & 0xFFFF))

    def _read_bytes(self, address, size):
        try:
            return self.machine.memory.read(address, size)
        except Exception as exc:
            raise Trap(f'OT311 HLE read failed at {address:#010x}/{size}') from exc

    def _irq_disable(self, mask, *_unused):
        previous = self.irq_mask
        self.irq_mask = (self.irq_mask | (mask & 0xFFFFFFFF)) & 0xFFFFFFFF
        return previous

    def _irq_enable(self, mask, *_unused):
        previous = self.irq_mask
        self.irq_mask = (self.irq_mask & ~(mask & 0xFFFFFFFF)) & 0xFFFFFFFF
        return previous

    def _mode_select(self, mode, *_unused):
        # Callers pass small mode bytes (1, 5, table values). Side effects on
        # clocks/power remain UNKNOWN; returning 0 matches ignored-result sites.
        return 0

    def _lib_init(self, *_unused):
        # Native code after the call expects a return (BX lr at 0x03C01430).
        return 0

    def _board_flag(self, flag, *_unused):
        # Single boot caller 0x03C1C9E2 passes the stored 0x0304C256 byte and
        # ignores the result. Physical side effects remain UNKNOWN.
        self.board_flag = flag & 0xFF
        return 0

    def _fp_status_addr(self, *_unused):
        # Callers dereference the result, clear it, and test bits 0x800 and
        # 0x1000000. Soft-float helpers OR 8 into the word. That matches the
        # ARM C library FPSCR pointer, not a recovered OT-311 symbol.
        return FP_STATUS_WORD

    def _irq_source_enable(self, source, *_unused):
        if not 0 <= source < 32:
            raise Trap(f'OT311 IRQ source enable id {source} is outside 0..31')
        self.irq_sources |= 1 << source
        return 0

    def _irq_source_disable(self, source, *_unused):
        if not 0 <= source < 32:
            raise Trap(f'OT311 IRQ source disable id {source} is outside 0..31')
        self.irq_sources &= ~(1 << source)
        return 0

    def _heap_attach(self, heap, *_unused):
        # Single boot caller 0x03C1C9F8 passes the native heap-init result.
        # The saved r4 copy is overwritten before any later use.
        self.heap = heap
        return 0

    def _irq_hook(self, mask, *_unused):
        # Single boot caller 0x03C1CA06 passes the irq_enable(0x80000) result.
        self.irq_hook_mask = mask
        return 0

    def _event_query(self, *_unused):
        # Boot caller ignores the result. Later callers treat nonzero as a
        # pending event. Cold boot currently reports none.
        return 0

    def _mutex_create(self, obj, *_unused):
        # Callers treat nonzero as failure. Object addresses are native RAM
        # control blocks such as 0x03047458.
        if obj == 0:
            raise Trap('OT311 mutex create with null object')
        self.mutexes.setdefault(obj, 0)
        return 0

    def _mutex_lock(self, obj, *_unused):
        if obj == 0:
            raise Trap('OT311 mutex lock with null object')
        depth = self.mutexes.get(obj)
        if depth is None:
            # Some callers lock objects created on earlier paths. Auto-create
            # so a missing create does not invent a lock failure.
            depth = 0
            self.mutexes[obj] = 0
        if depth:
            if not self.scheduler_running:
                raise Trap(f'OT311 mutex {obj:#010x} locked again without a scheduler')
            self._block_current(('mutex', obj))
            return 0
        self.mutexes[obj] = 1
        return 0

    def _mutex_unlock(self, obj, *_unused):
        if obj == 0:
            raise Trap('OT311 mutex unlock with null object')
        depth = self.mutexes.get(obj, 0)
        if not depth:
            raise Trap(f'OT311 mutex {obj:#010x} unlock while not locked')
        self.mutexes[obj] = 0
        self._wake(('mutex', obj))
        return 0

    def _pool_create(self, out, *_unused):
        # Callers pass a RAM cell, then later allocate with the stored handle.
        handle = self.next_pool
        self.next_pool += 1
        self.pools[handle] = dict(created=True)
        self._store_word(out, handle)
        return 0

    def _pool_alloc(self, handle, size, out, *_unused):
        # 0x03C04BA0 creates an object at 0x030467E4, then allocates from the
        # stored handle through 0x03DDFB22. Object handles are accepted as
        # pool handles for that caller ABI.
        if handle not in self.pools and handle in self.objects:
            self.pools[handle] = dict(created=True, object=True)
        if handle not in self.pools:
            raise Trap(f'OT311 pool alloc on unknown handle {handle:#x}')
        if size <= 0 or size > 0x10000:
            raise Trap(f'OT311 pool alloc size {size} is outside 1..65536')
        aligned = (size + 3) & ~3
        address = self.pool_heap
        if address + aligned > POOL_HEAP_LIMIT:
            raise Trap('OT311 virtual pool heap exhausted')
        self.machine.memory.write(address, b'\x00' * aligned)
        self.pool_heap = address + aligned
        self.pool_blocks[address] = aligned
        self._store_word(out, address)
        return 0

    def _pool_free(self, address, *_unused):
        self.pool_blocks.pop(address, None)
        return 0

    def _board_init(self, *_unused):
        # Single caller 0x03C1EA38 ignores the result, then runs native helpers.
        return 0

    def _serial_start(self, *_unused):
        # Native registrar 0x03C1F190 stores this Thumb callback; transfer
        # code calls it through BX r0 before writing the 0x06009800 FIFO.
        return 0

    def _serial_stop(self, *_unused):
        return 0

    def _panel_copy(self, *_unused):
        # Native 0x03C220C4 calls the descriptor +0x30 routine with the
        # factory profile header and payload. Pixel upload remains UNKNOWN.
        return 0

    def _panel_hook(self, *_unused):
        return 0

    def _mutex_signal(self, obj, *_unused):
        # Callers pair this with earlier creates; treat it as an unlock/signal
        # that succeeds when no waiter is modeled.
        if obj:
            self.mutexes.setdefault(obj, 0)
        return 0

    def _slot_start(self, count, *_unused):
        # Single boot caller 0x03C1CBEC passes the 0x03C232EA result (3) after
        # clearing three words at 0x03000140. The result is ignored.
        if not 0 <= count <= 16:
            raise Trap(f'OT311 slot start count {count} is outside 0..16')
        self.slot_count = count
        return 0

    def _status_query(self, out, *_unused):
        # Callers pass a byte cell, then compare the stored value with
        # 0x03047B37. Value 5 is treated as a special unavailable state.
        # Cold virtual input 0 is TENTATIVE.
        if out == 0:
            raise Trap('OT311 status query with null output')
        self.machine.memory.write(out, bytes([self.status_byte & 0xFF]))
        return 0

    def _init_query(self, *_unused):
        # Boot caller 0x03C1CD3E ignores the result. A later checker treats a
        # following nonzero service result as failure. Cold success is 0.
        return 0

    def _object_create(self, obj, *_unused):
        # Callers treat nonzero as failure. 0x03C3C200 returns the word stored
        # at the caller cell, and 0x03C1C5D4 passes that word to queue bind.
        if obj == 0:
            raise Trap('OT311 object create with null object')
        handle = self.next_object
        self.next_object += 1
        self.objects.add(handle)
        self._store_word(obj, handle)
        return 0

    def _object_arm(self, obj, *_unused):
        # Callers pass an object cell plus small counts and treat nonzero as
        # failure. The fourth argument is a companion cell. Cold success is 0.
        if obj == 0:
            raise Trap('OT311 object arm with null object')
        self.objects.add(obj)
        return 0

    def _event_wait_flags(self, obj, mask, mode, out, *_unused):
        # Callers 0x03CBD39E, 0x03C0Axxx and 0x03C0Dxxx pass an event object,
        # a flag mask, mode 1 or 2, and an output cell. Nonzero is failure.
        # A clear mask blocks until 0x03DDEAD8 sets a matching bit.
        if obj == 0:
            raise Trap('OT311 event wait with null object')
        self.objects.add(obj)
        matched = self.events.get(obj, 0) & (mask & 0xFFFFFFFF)
        if matched:
            if out:
                self._store_word(out, matched)
            # Mode 1 is the idle-loop wait. Consume the matched bits so the
            # following 0x03DDEAD8 set is a new signal rather than a sticky poll.
            if mode == 1:
                self.events[obj] = self.events.get(obj, 0) & ~matched
            return 0
        if not self.scheduler_running:
            raise Trap(f'OT311 event {obj:#x} wait without a scheduler')
        self._block_current(('event', obj, mask & 0xFFFFFFFF, out))
        return 0

    def _event_set(self, obj, mask, *_unused):
        # Native callers 0x03C0Bxxx pass object 0x0304784C and a flag mask,
        # and treat nonzero as failure. The missing body is treated as a
        # successful flag set.
        if obj == 0:
            raise Trap('OT311 event set with null object')
        self.objects.add(obj)
        self.events[obj] = self.events.get(obj, 0) | (mask & 0xFFFFFFFF)
        for owner, blocked_on in list(self.blocked.items()):
            if (isinstance(blocked_on, tuple) and blocked_on
                    and blocked_on[0] == 'event' and blocked_on[1] == obj
                    and self.events[obj] & blocked_on[2]):
                del self.blocked[owner]
                if owner != 'boot':
                    self.tasks[owner]['state'] = 'ready'
        return 0

    def _event_consume(self, obj, mask, *_unused):
        # Callers use the same object and mask after waits or mutex sections,
        # and treat nonzero as failure. Clearing the recorded bits and
        # returning success lets those native checks continue.
        if obj == 0:
            raise Trap('OT311 event consume with null object')
        self.objects.add(obj)
        self.events[obj] = self.events.get(obj, 0) & ~(mask & 0xFFFFFFFF)
        return 0

    def _event_wait_mask(self, obj, mask, mode, out, *_unused):
        # Callers pass mode 2 and a stack cell, then require return 0.
        # A set flag completes immediately. An unset flag blocks the task.
        if obj == 0:
            raise Trap('OT311 event wait with null object')
        self.objects.add(obj)
        if self.events.get(obj, 0) & mask:
            if out:
                self._store_word(out, self.events.get(obj, 0) & mask)
            return 0
        if not self.scheduler_running:
            raise Trap(f'OT311 event {obj:#x} wait without a scheduler')
        self._block_current(('event', obj, mask, out))
        return 0

    def _object_init(self, obj, *_unused):
        if obj == 0:
            raise Trap('OT311 object init with null object')
        self.objects.add(obj)
        return 0

    def _static_ctor(self, *_unused):
        # Surviving table 0x03C0276C lists two high-window constructors.
        # Their bodies are absent; cold boot currently continues with the
        # objects left as firmware scatter/zero fill.
        return 0

    def _sched_init(self, *_unused):
        return 0

    def _task_create(self, entry, spec, *_unused):
        # Native 0x03C1C79C treats nonzero as create failure.
        if entry == 0:
            raise Trap('OT311 task create with null entry')
        stack = TASK_STACK_BASE + len(self.tasks) * TASK_STACK_SIZE
        if stack + TASK_STACK_SIZE > MAIN_RAM_BASE + 0xE0000:
            raise Trap('OT311 task stacks exhausted the reserved RAM window')
        self.tasks.append(dict(entry=entry, spec=spec, stack=stack + TASK_STACK_SIZE - 8,
                               context=None, state='ready'))
        return 0

    def _sched_start(self, *_unused):
        # Boot continues into a native idle lock/loop. Tasks run when that
        # thread blocks on a contended mutex.
        self.scheduler_running = True
        return 0

    def _task_exit(self, *_unused):
        if self.current_task is None:
            raise Trap('OT311 task exit on the boot thread')
        self.tasks[self.current_task]['state'] = 'exited'
        self._switch_to_ready()
        return 0

    def _block_current(self, reason):
        cpu = self.machine.cpu
        context = cpu.save()
        if self.current_task is None:
            self.boot_context = context
            self.blocked['boot'] = reason
        else:
            task = self.tasks[self.current_task]
            task['context'] = context
            task['state'] = 'blocked'
            self.blocked[self.current_task] = reason
        self._switch_to_ready()

    def _wake(self, reason):
        for owner, blocked_on in list(self.blocked.items()):
            if blocked_on != reason:
                continue
            del self.blocked[owner]
            if owner == 'boot':
                continue
            self.tasks[owner]['state'] = 'ready'

    def preempt(self):
        # A polling task can stay runnable forever. Rotate to the next ready
        # task so blocked waiters are not starved. This is a virtual slice,
        # not a recovered timer interrupt.
        if not self.scheduler_running or self.current_task is None:
            return False
        if not any(task['state'] == 'ready' for task in self.tasks):
            return False
        task = self.tasks[self.current_task]
        task['context'] = self.machine.cpu.save()
        task['state'] = 'ready'
        self._switch_to_ready()
        self.switched = False
        return True

    def _switch_to_ready(self):
        start = 0 if self.current_task is None else self.current_task + 1
        order = list(range(start, len(self.tasks))) + list(range(0, start))
        for index in order:
            task = self.tasks[index]
            if task['state'] != 'ready':
                continue
            entry = task['entry'] & ~1
            image_end = IMAGE_BASE + len(self.machine.firmware.data)
            if image_end <= entry < IMAGE_BASE + IMAGE_WINDOW and task['context'] is None:
                # The task body is outside the repair dump. Park it until a
                # caller message or MMIO side effect identifies the ABI.
                task['state'] = 'blocked'
                self.blocked[index] = ('missing_task', entry)
                self.machine.trace('hle', 'missing_task', task=index, entry=entry,
                                   spec=task['spec'], confidence='TENTATIVE')
                continue
            self.current_task = index
            task['state'] = 'running'
            cpu = self.machine.cpu
            if task['context'] is not None:
                cpu.restore(task['context'])
            else:
                cpu.set_reg(13, task['stack'])
                cpu.set_reg(14, TASK_EXIT | 1)
                cpu.set_reg(0, 0)
                cpu.branch(task['entry'])
            self.switched = True
            self.machine.trace('hle', 'task_switch', task=index, entry=task['entry'],
                               confidence='TENTATIVE')
            return
        raise Trap('OT311 scheduler has no ready task')

    def _task_arm(self, *_unused):
        return 0

    def _callback_register(self, obj, callback, *_unused):
        self.callbacks.append(dict(object=obj, callback=callback))
        return 0

    def _event_arm(self, event, *_unused):
        return 0

    def _slot_index(self, ident):
        index = ident & 0x7FF
        if index >= SLOT_COUNT:
            return None
        return index

    def _refresh_slot(self, ident):
        index = self._slot_index(ident)
        if index is None:
            return
        pending = 1 if self.queues.get(ident) else 0
        record = bytearray(SLOT_STRIDE)
        record[0] = 1
        record[2] = 1
        record[10] = 1
        struct.pack_into('<I', record, 16, pending)
        self.machine.memory.write(SLOT_TABLE + index * SLOT_STRIDE, bytes(record))

    def _msg_post(self, message, *_unused):
        # Callers fill an allocated block, including a halfword id at +10,
        # then post it. Receive consumers that expect type 1 read a pointer.
        if message == 0:
            raise Trap('OT311 message post with null message')
        dest = struct.unpack('<H', self._read_bytes(message + 10, 2))[0]
        self.queues.setdefault(dest, deque()).append(
            dict(type=1, flag=0, payload=message, word=message))
        self._refresh_slot(dest)
        self._wake(('queue', dest))
        return 0

    def _buffer_submit(self, buffer, *_unused):
        # Attached headers observed at submit start with the sender id and the
        # destination id as the next halfword. Callers treat nonzero as failure.
        if buffer == 0:
            raise Trap('OT311 buffer submit with null buffer')
        dest = struct.unpack('<H', self._read_bytes(buffer + 2, 2))[0]
        self.queues.setdefault(dest, deque()).append(
            dict(type=1, flag=0, payload=buffer, word=buffer))
        self._refresh_slot(dest)
        self._wake(('queue', dest))
        return 0

    def _board_notify(self, field, *_unused):
        # Single caller 0x03D05456 passes object+12 and ignores the result.
        # The following mode query is a separate call. Side effects remain
        # UNKNOWN; cold boot continues without changing the field.
        if field == 0:
            raise Trap('OT311 board notify with null field')
        return 0

    def _board_mode(self, out, *_unused):
        # Same caller reads one byte and treats 1, 2, and 3 as distinct paths.
        # Cold virtual input 0 is TENTATIVE and takes the default path.
        if out == 0:
            raise Trap('OT311 board mode query with null output')
        self.machine.memory.write(out, bytes([self.board_mode & 0xFF]))
        return 0

    def _board_record(self, out, *_unused):
        # Single caller 0x03D04EA4 reads bytes at +0, +1, +2, and +4, then
        # maps the combination onto object flags. Cold virtual zeros are
        # TENTATIVE; the physical fields remain UNKNOWN.
        if out == 0:
            raise Trap('OT311 board record query with null output')
        self.machine.memory.write(out, self.board_record)
        return 0

    def _board_state(self, out, *_unused):
        # Single caller 0x03D053E6 writes one byte, then treats 1, 2, and 3 as
        # distinct flag updates. Other values leave those flags unchanged.
        # Cold virtual input 0 is TENTATIVE; the physical meaning is UNKNOWN.
        if out == 0:
            raise Trap('OT311 board state query with null output')
        self.machine.memory.write(out, bytes([self.board_state & 0xFF]))
        return 0

    def _event_wait(self, *_unused):
        # Single caller 0x03C3B6A8 polls this at the top of a flag wait loop.
        # The watched bytes are written by other native paths. Returning lets
        # the caller re-check; preemption gives those writers a turn.
        return 0

    def _service_receive(self, ident, out, *_unused):
        # Callers require return 0, status byte 1, and a message pointer at +4.
        # An empty queue blocks once the scheduler is running.
        if out == 0:
            raise Trap('OT311 service receive with null output')
        pending = self.queues.get(ident)
        if not pending:
            if not self.scheduler_running:
                raise Trap(f'OT311 service {ident:#x} receive without a scheduler')
            self._block_current(('queue', ident))
            return 0
        message = pending.popleft()
        self._refresh_slot(ident)
        record = bytearray(8)
        record[0] = 1
        struct.pack_into('<I', record, 4, message['payload'])
        self.machine.memory.write(out, bytes(record))
        return 0

    def _buffer_attach(self, header, buffer, *_unused):
        # Callers fill a small header, pass the allocated buffer, ignore the
        # result, then submit the buffer. Copy the observed 16-byte header.
        if header == 0 or buffer == 0:
            raise Trap('OT311 buffer attach with null pointer')
        self.machine.memory.write(buffer, self._read_bytes(header, 16))
        return 0

    def _board_query(self, *_unused):
        # Single caller 0x03D0E1C8 passes the result to 0x03C086CA, which
        # ignores it. Cold success is 0.
        return 0

    def _heap_alloc(self, flags, size, handle, out, *_unused):
        # Callers pass a size and a prior handle, then use the stored pointer.
        # Nonzero is failure. The virtual block comes from the pool heap.
        if out == 0:
            raise Trap('OT311 heap alloc with null output')
        if size <= 0 or size > 0x10000:
            raise Trap(f'OT311 heap alloc size {size} is outside 1..65536')
        aligned = (size + 3) & ~3
        address = self.pool_heap
        if address + aligned > POOL_HEAP_LIMIT:
            raise Trap('OT311 virtual pool heap exhausted')
        self.machine.memory.write(address, b'\x00' * aligned)
        self.pool_heap = address + aligned
        self.pool_blocks[address] = aligned
        self._store_word(out, address)
        return 0

    def _service_request(self, ident, request, out, *_unused):
        # Callers treat nonzero as failure, except one accepted status code,
        # then consume the stored halfword as a handle for later fetches.
        if request == 0 or out == 0:
            raise Trap('OT311 service request with null pointer')
        handle = self.next_request
        self.next_request += 1
        self.services.append(dict(kind='request', ident=ident, handle=handle))
        self._store_half(out, handle)
        return 0

    def _queue_open(self, ident, out, *_unused):
        # Callers treat nonzero as failure, then consume the stored halfword.
        if out == 0:
            raise Trap('OT311 queue open with null output')
        self.queues.setdefault(ident, deque())
        self._store_half(out, ident)
        self._refresh_slot(ident)
        return 0

    def _queue_bind(self, ident, obj, out, *_unused):
        # Callers pass the stored halfword to queue receive. The requested id
        # is kept as the receive key until a runtime assignment is observed.
        if out == 0:
            raise Trap('OT311 queue bind with null output')
        self.queues.setdefault(ident, deque())
        self._store_half(out, ident)
        self.objects.add(obj or ident)
        self._refresh_slot(ident)
        return 0

    def _queue_header(self, header):
        # Native send sites write a 3-byte descriptor at frame+8 and pass the
        # frame base. RAM handle cells are read from the pointer itself.
        blob = self._read_bytes(header, 12)
        if blob[9] == 0 and header >= MAIN_RAM_BASE:
            return blob[8], blob[10]
        return blob[0], blob[2]

    def _queue_send(self, dest, payload, header, *_unused):
        if dest == 0 or payload == 0 or header == 0:
            raise Trap('OT311 queue send with null argument')
        kind, flag = self._queue_header(header)
        word = struct.unpack('<I', self._read_bytes(payload, 4))[0]
        message = dict(type=kind, flag=flag, payload=payload, word=word)
        self.queues.setdefault(dest, deque()).append(message)
        self._refresh_slot(dest)
        self._wake(('queue', dest))
        return 0

    def _subsys_init(self, *_unused):
        # Task init chains store the result and treat nonzero as failure.
        # Cold success is 0. One caller passes an unused argument.
        return 0

    def _service_start(self, ident, *_unused):
        # Callers pass ids such as 0x2000 and treat nonzero as failure.
        self.services.append(dict(kind='start', ident=ident))
        return 0

    def _service_bind(self, callback, ident, *_unused):
        # Callers pass a Thumb callback and the same service id, then treat
        # nonzero as failure.
        self.services.append(dict(kind='bind', ident=ident, callback=callback))
        return 0

    def _service_arm(self, *_unused):
        return 0

    def _service_ready(self, *_unused):
        return 0

    def _queue_receive(self, ident, out, *_unused):
        if out == 0:
            raise Trap('OT311 queue receive with null output')
        pending = self.queues.get(ident)
        if not pending:
            if not self.scheduler_running:
                raise Trap(f'OT311 queue {ident:#x} receive without a scheduler')
            self._block_current(('queue', ident))
            return 0
        message = pending.popleft()
        self._refresh_slot(ident)
        # Callers read a type byte at +0, a word at +4, and flags at +8.
        record = bytearray(12)
        record[0] = message['type'] & 0xFF
        struct.pack_into('<I', record, 4, message['payload'])
        struct.pack_into('<I', record, 8, message['flag'])
        self.machine.memory.write(out, bytes(record))
        return 0

    def _task_ready(self, *_unused):
        return 0

    def _mailbox_create(self, cell, *_unused):
        # Native 0x03CA9C42 passes a RAM cell, then 0x03C8ED48 loads one byte
        # from that cell and hands it to 0x03DDF552. Nonzero is failure. The
        # stored handle is a provisional byte id, not a recovered library value.
        if cell == 0:
            raise Trap('OT311 mailbox create with null cell')
        handle = self.mailboxes.get(cell)
        if handle is None:
            handle = self.next_mailbox
            self.next_mailbox += 1
            if handle > 0xFF:
                raise Trap('OT311 virtual mailbox handles exhausted')
            self.mailboxes[cell] = handle
        self.machine.memory.write(cell, bytes([handle]))
        return 0

    def _mailbox_query(self, handle, out, *_unused):
        # Native 0x03CA9EC0 returns the stored byte. One caller treats nonzero
        # as a pending event. Cold idle is 0; the physical meaning is UNKNOWN.
        if out == 0:
            raise Trap('OT311 mailbox query with null output')
        if handle == 0:
            raise Trap('OT311 mailbox query with null handle')
        self.machine.memory.write(out, b'\x00')
        return 0

    def _record_cell(self, record):
        cell = self.records.get(record)
        if cell is None:
            cell = dict(kind=0xFF, items=[])
            self.records[record] = cell
        return cell

    def _publish_record(self, record):
        # Native 0x03D4DA04 reads the low byte at record+4 as the item count.
        # Kind at +0 is the provisional capacity written from the init argument.
        cell = self.records[record]
        blob = bytearray(12)
        blob[0] = cell['kind'] & 0xFF
        blob[4] = len(cell['items']) & 0xFF
        self.machine.memory.write(record, bytes(blob))

    def _record_init(self, record, kind, *_unused):
        # Native 0x03D4DBAC initializes three 12-byte cells and ignores the
        # result. 0x03C82DCE treats return 0 as success. Kind values 5, 5 and
        # 20 match the later full-queue check at 0x03D4DBC8.
        if record:
            self.records[record] = dict(kind=kind & 0xFF, items=[])
            self._publish_record(record)
        return 0

    def _record_push(self, record, node, tag, *_unused):
        # Native 0x03D4D910 allocates an 8-byte node, stores the payload at
        # +4, and treats a zero return as success. 0x03D4DBC8 retries through
        # a native fallback when the helper returns 0x10001000.
        if record == 0 or node == 0:
            raise Trap('OT311 record push with null pointer')
        cell = self._record_cell(record)
        if len(cell['items']) >= cell['kind']:
            return RECORD_FULL
        cell['items'].append(dict(node=node, tag=tag & 0xFFFF))
        self._publish_record(record)
        return 0

    def _record_pop(self, record, out, *_unused):
        # Native 0x03D4D938 zeros the output, then reads node+4 when the
        # helper stores a node. An empty record leaves that pointer clear.
        if record == 0 or out == 0:
            raise Trap('OT311 record pop with null pointer')
        cell = self._record_cell(record)
        if not cell['items']:
            self._store_word(out, 0)
            return 0
        item = cell['items'].pop(0)
        self._store_word(out, item['node'])
        self._publish_record(record)
        return 0

    def snapshot(self):
        return dict(enabled=self.enabled, irq_mask=self.irq_mask,
                    board_flag=self.board_flag, fp_status_word=FP_STATUS_WORD,
                    irq_sources=self.irq_sources,
                    mutexes={hex(k): v for k, v in self.mutexes.items()},
                    pools=sorted(self.pools), pool_heap=self.pool_heap,
                    slot_count=self.slot_count, status_byte=self.status_byte,
                    objects=sorted(hex(v) for v in self.objects),
                    queues={hex(k): len(v) for k, v in self.queues.items()},
                    mailboxes={hex(k): v for k, v in self.mailboxes.items()},
                    services=list(self.services),
                    tasks=[{k: v for k, v in task.items() if k != 'context'}
                           for task in self.tasks],
                    scheduler_running=self.scheduler_running,
                    current_task=self.current_task,
                    calls=self.calls,
                    recent=list(self.recent), high_image_start=HIGH_IMAGE_START)
