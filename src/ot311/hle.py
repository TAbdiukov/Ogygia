"""Guarded HLE for OT-311 high-window calls missing from the repair dump.


The supplied image ends at 0x03D9FFFF. Native boot calls library entries in
0x03DA0000-0x03DFFFFF. Those bodies are absent. Implemented services require
an established caller ABI. Caller access is default-allow; an unfamiliar
caller is not a denial. Unknown ABIs still trap and never become return-zero.
See docs/devices/alcatel-ot311/high-window-hle.md.
"""
from collections import deque
import struct

from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SP

from phoneemu.errors import Trap

from .hardware import HIGH_IMAGE_START, IMAGE_BASE, IMAGE_WINDOW, MAIN_RAM_BASE
from .hle_access import require_hle_access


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
MUTEX_TRY_LOCK = 0x03DDEC0E
MUTEX_UNLOCK = 0x03DDEC30
POOL_CREATE = 0x03DDFC48
POOL_ALLOC = 0x03DDFC6C
POOL_FREE = 0x03DDFAB6
BOARD_INIT = 0x03DFC214
SERIAL_START = 0x03DFC35C
SERIAL_STOP = 0x03DFC372
BOARD_SYNC = 0x03DFC3FC
BOARD_WAIT = 0x03DFCAAC
PANEL_COPY = 0x03DFD800
PANEL_MODE = 0x03DFDE76
PANEL_READY = 0x03DFDFF0
PANEL_HOOK_A = 0x03DFD810
PANEL_HOOK_B = 0x03DFD820
PANEL_HOOK_C = 0x03DFD830
PANEL_SERIAL = 0x03DFD850
PANEL_SETUP = 0x03DFD860
PANEL_CMD_INIT = 0x03DFD870
PANEL_CMD_CURSOR = 0x03DFD880
PANEL_CMD_ALT = 0x03DFD890
PANEL_CMD_DATA = 0x03DFD8A0
PANEL_CMD_CTRL = 0x03DFD8B0
PANEL_CONFIG = 0x03DFD8C0
PANEL_CMD_BUF = 0x03DFD900
MUTEX_SIGNAL = 0x03DDECFA
SLOT_START = 0x03DFE39A
STATUS_QUERY = 0x03DFD59C
INIT_QUERY = 0x03DDF2AC
OBJECT_CREATE = 0x03DDFA56
OBJECT_INIT = 0x03DDEAAC
OBJECT_INIT_B = 0x03DDECB2
CONTEXT_BIND = 0x03DDED54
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
SERVICE_QUERY = 0x03DDE35A
DELAY = 0x03DDE9CC
OBJECT_OPEN = 0x03DDA0AC
OBJECT_HANDLE = 0x03DDA0B8
OBJECT_BIND = 0x03DDA0C8
SERVICE_BIND = 0x03DDE72C
SERVICE_ARM = 0x03DDE2E6
SERVICE_READY = 0x03DDE3D8
SERVICE_OPEN = 0x03DDE95E
QUEUE_OPEN = 0x03DE04A8
QUEUE_OPEN_C = 0x03DDED78
QUEUE_BIND_B = 0x03DDFF22
SERVICE_REQUEST = 0x03DE0100
QUEUE_FETCH = 0x03DE0440
BUFFER_RELEASE = 0x03DE011A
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
EVENT_CLEAR = 0x03DDEAD8
EVENT_SET = 0x03DDEAC2
POOL_FREE_B = 0x03DDFCA2
EVENT_WAIT_MASK = 0x03DDEB5A
EVENT_WAIT_TIMEOUT = 0x03DDECE8
EVENT_SET_B = 0x03DDECC4
MAILBOX_CREATE = 0x03DDF2C0
SERVICE_ENABLE = 0x03DDEE3E
MAILBOX_QUERY = 0x03DDF552
RECORD_INIT = 0x03DDFCC8
RECORD_PUSH = 0x03DDFCD4
RECORD_POP = 0x03DDFD32
RECORD_FULL = 0x10001000
TASK_QUERY = 0x03DDE944
TASK_SET = 0x03DDE23C
TASK_READY_A = 0x03DDE218
TASK_READY_B = 0x03DDE22A
TASK_READY_C = 0x03DDED42
QUEUE_NOTIFY = 0x03DDFDE6
QUEUE_TRY_RECEIVE = 0x03DDFE0A
EVENT_FLAGS = 0x03DDEBB0
SERVICE_PAIR = 0x03DE0558
# Native 0x03C24778 indexes 20-byte records at 0x0303B754 by (id & 0x7FF).
# The repair dump never writes that table after the BSS clear; the missing
# library is treated as publishing a slot when the matching queue is opened.
SLOT_TABLE = 0x0303B754
SLOT_COUNT = 0x4D
SLOT_STRIDE = 20
TASK_STACK_BASE = MAIN_RAM_BASE + 0xC0000
# Nine firmware tasks plus the registered callback workers share this window.
# 0x1000 bytes is a virtual placement, not a recovered library stack size.
TASK_STACK_SIZE = 0x1000
POOL_HEAP_BASE = MAIN_RAM_BASE + 0xE0000
POOL_HEAP_LIMIT = MAIN_RAM_BASE + 0xF0000
# Virtual ARM C library FPSCR cell. Firmware receives this pointer and owns
# the word; the address itself is an emulator placement, not a recovered ROM
# symbol. Main RAM is already mapped and otherwise unused at this offset.
FP_STATUS_WORD = MAIN_RAM_BASE + 0xF0000

# Copied IRQ stub literal. The control block sits at this address; the
# native stub also switches SP to base-4 after saving the IRQ frame.
IRQ_CONTROL = 0x3FC4
IRQ_DEFAULT_HANDLER = 0x2F8  # low ARM `bx lr` beside the copied stub
IRQ_SOURCE_COUNT = 28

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
    MUTEX_TRY_LOCK: 'mutex_try_lock',
    MUTEX_UNLOCK: 'mutex_unlock',
    POOL_CREATE: 'pool_create',
    POOL_ALLOC: 'pool_alloc',
    POOL_FREE: 'pool_free',
    BOARD_INIT: 'board_init',
    SERIAL_START: 'serial_start',
    SERIAL_STOP: 'serial_stop',
    BOARD_SYNC: 'board_sync',
    BOARD_WAIT: 'board_wait',
    PANEL_COPY: 'panel_copy',
    PANEL_MODE: 'panel_mode',
    PANEL_READY: 'panel_ready',
    PANEL_HOOK_A: 'panel_hook',
    PANEL_HOOK_B: 'panel_hook',
    PANEL_HOOK_C: 'panel_hook',
    PANEL_SERIAL: 'panel_setup',
    PANEL_SETUP: 'panel_setup',
    PANEL_CMD_INIT: 'panel_cmd_init',
    PANEL_CMD_CURSOR: 'panel_cmd_cursor',
    PANEL_CMD_ALT: 'panel_cmd_init',
    PANEL_CMD_DATA: 'panel_cmd_data',
    PANEL_CMD_CTRL: 'panel_cmd_data',
    PANEL_CONFIG: 'panel_setup',
    MUTEX_SIGNAL: 'mutex_signal',
    SLOT_START: 'slot_start',
    STATUS_QUERY: 'status_query',
    INIT_QUERY: 'init_query',
    OBJECT_CREATE: 'object_create',
    OBJECT_INIT: 'object_init',
    OBJECT_INIT_B: 'object_init_b',
    CONTEXT_BIND: 'context_bind',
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
    SERVICE_QUERY: 'service_query',
    DELAY: 'delay',
    OBJECT_OPEN: 'object_open',
    OBJECT_HANDLE: 'object_handle',
    OBJECT_BIND: 'object_bind',
    SERVICE_BIND: 'service_bind',
    SERVICE_ARM: 'service_arm',
    SERVICE_READY: 'service_ready',
    SERVICE_OPEN: 'service_ready',
    QUEUE_OPEN: 'queue_open',
    QUEUE_OPEN_C: 'queue_open',
    QUEUE_BIND_B: 'queue_bind',
    SERVICE_REQUEST: 'service_request',
    QUEUE_FETCH: 'queue_try_receive',
    BUFFER_RELEASE: 'buffer_release',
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
    EVENT_CLEAR: 'event_consume',
    EVENT_SET: 'event_set',
    POOL_FREE_B: 'pool_free',
    EVENT_WAIT_MASK: 'event_wait_mask',
    EVENT_WAIT_TIMEOUT: 'event_wait_timeout',
    EVENT_SET_B: 'event_set',
    MAILBOX_CREATE: 'mailbox_create',
    SERVICE_ENABLE: 'service_start',
    MAILBOX_QUERY: 'mailbox_query',
    RECORD_INIT: 'record_init',
    RECORD_PUSH: 'record_push',
    RECORD_POP: 'record_pop',
    TASK_QUERY: 'task_query',
    TASK_SET: 'task_set',
    TASK_READY_A: 'task_ready',
    TASK_READY_B: 'task_ready',
    TASK_READY_C: 'task_ready',
    QUEUE_NOTIFY: 'queue_notify',
    QUEUE_TRY_RECEIVE: 'queue_try_receive',
    EVENT_FLAGS: 'event_flags',
    SERVICE_PAIR: 'service_pair',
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
        self.armed_events = set()
        self.callbacks_started = False
        self.pending_service_tasks = []
        self.contexts = {}
        self.next_object = 1
        self.queues = {}
        self.services = []
        self.object_handle = 0
        self.object_binds = []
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
        lr = cpu.reg(14)
        if name is None:
            raise Trap(
                f'Unknown OT311 high-window HLE at {pc:#010x}; '
                f'LR={lr:#010x} r0-r3={[hex(v) for v in args]}; '
                f'caller ABI is not established; '
                f'supplied image ends at {IMAGE_BASE + len(self.machine.firmware.data):#010x}')
        require_hle_access(name, lr)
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
        # Callers pass source-bit masks, including 0x80000 and -1. Native
        # reset already uses the hardware mask-set halves; this missing-window
        # helper is the matching firmware mask path.
        irq = self.machine.devices.irq
        previous = irq.mask
        irq.mask_set(mask)
        self.irq_mask = irq.mask
        return previous

    def _irq_enable(self, mask, *_unused):
        irq = self.machine.devices.irq
        previous = irq.mask
        irq.mask_clear(mask)
        self.irq_mask = irq.mask
        return previous

    def _mode_select(self, mode, *_unused):
        # Callers pass small mode bytes (1, 5, table values). Side effects on
        # clocks/power remain UNKNOWN; returning 0 matches ignored-result sites.
        return 0

    def _set_banked_sp(self, mode, stack):
        cpu = self.machine.cpu
        saved = cpu.cpsr
        cpu.uc.reg_write(UC_ARM_REG_CPSR, (saved & ~0x1F) | mode)
        cpu.uc.reg_write(UC_ARM_REG_SP, stack)
        cpu.uc.reg_write(UC_ARM_REG_CPSR, saved)

    def _lib_init(self, *_unused):
        # Native code after the call expects a return (BX lr at 0x03C01430).
        # Reset paints 0x3FC4 with 0xAA and only sets the SVC stack. The
        # copied IRQ stub then reads this block and needs a live IRQ SP.
        # OT-715 sibling init writes the same fields; OT-311 addresses come
        # from this dump's stub literal and handler table.
        memory = self.machine.memory
        memory.write(IRQ_CONTROL, (0).to_bytes(4, 'little'))
        memory.write(IRQ_CONTROL + 4, (0).to_bytes(4, 'little'))
        memory.write(IRQ_CONTROL + 8, (0).to_bytes(4, 'little'))
        for source in range(IRQ_SOURCE_COUNT):
            slot = IRQ_CONTROL + 0x0C + 4 * source
            current = int.from_bytes(memory.read(slot, 4), 'little')
            if current in (0, 0xAAAAAAAA):
                memory.write(slot, IRQ_DEFAULT_HANDLER.to_bytes(4, 'little'))
            memory.write(IRQ_CONTROL + 0x84 + 4 * source,
                         (1 << source).to_bytes(4, 'little'))
        for offset in (0x80, 0xF4, 0xF8, 0xFC, 0x100):
            memory.write(IRQ_CONTROL + offset, (0).to_bytes(4, 'little'))
        self._set_banked_sp(0x12, IRQ_CONTROL)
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

    def _mutex_try_lock(self, obj, *_unused):
        # Callers 0x03C234A4 and 0x03C82C6E use the same mutex objects as
        # 0x03DDEBEE, then treat return 0 as acquired. A held mutex returns
        # nonzero and does not block.
        if obj == 0:
            raise Trap('OT311 mutex try-lock with null object')
        depth = self.mutexes.get(obj, 0)
        if depth:
            return 1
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
        # Native 0x03C18DC2 allocates through 0x03DDFC6C, uses the buffer,
        # then calls 0x03DDFCA2 with that pointer. 0x03DDFAB6 is the earlier
        # free helper. Both ignore a missing block and return success.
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

    def _board_sync(self, *_unused):
        # Callers 0x03C13C76 and 0x03C13FB0 invoke this with leftover r0 after
        # writing 0x0600C31C=768. Both ignore the result. Cold success is 0.
        return 0

    def _board_wait(self, ticks=0, *_unused):
        # Callers pass 64,0 or no arguments after power-control writes and
        # ignore the result. Returning immediately matches the delay policy.
        if type(ticks) is not int or ticks < 0:
            raise Trap(f'OT311 board wait with invalid ticks {ticks!r}')
        return 0

    def _panel_copy(self, *_unused):
        # Native 0x03C220C4 calls the descriptor +0x30 routine with the
        # factory profile header and payload. Pixel upload remains UNKNOWN.
        return 0

    def _panel_mode(self, mode, *_unused):
        # Single caller 0x03C18606 passes the context byte written after
        # 0x03DDED54 and feeds the result to 0x03DDE944. The missing body is
        # treated as returning that same mode byte.
        if type(mode) is not int or not 0 <= mode <= 0xFF:
            raise Trap(f'OT311 panel mode {mode!r} is outside a byte')
        return mode

    def _panel_ready(self, status, *_unused):
        # Single caller 0x03C18630 passes the 0x03C145E2 result and feeds the
        # return to 0x03C1DB2C. The missing body is treated as preserving r0.
        return status

    def _panel_hook(self, *_unused):
        return 0

    def _panel_setup(self, *_unused):
        # Native 0x03C28904 BX-calls these descriptor slots and ignores the
        # result. Cold success is 0.
        return 0

    def _store_panel_cmd(self, out):
        if out == 0:
            raise Trap('OT311 panel command with null output')
        self._store_word(out, PANEL_CMD_BUF)
        # A zero-length command lets the native serial sender succeed without
        # inventing LCD controller bytes. Pixel payloads still travel through
        # the original 0x03C1F1DC path.
        return 0

    def _panel_cmd_init(self, out, *_unused):
        # 0x03C22266/0x03C222B8 pass an output cell and send the returned
        # length through 0x03C22168.
        return self._store_panel_cmd(out)

    def _panel_cmd_cursor(self, _x, _y, out, *_unused):
        # 0x03C221EA passes x, y and an output cell, then sends the returned
        # length through 0x03C221B4.
        return self._store_panel_cmd(out)

    def _panel_cmd_data(self, _arg, out, *_unused):
        # 0x03C2234E/0x03C222EA pass an argument and an output cell.
        return self._store_panel_cmd(out)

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
        # A clear mask blocks until 0x03DDEAC2 sets a matching bit.
        if obj == 0:
            raise Trap('OT311 event wait with null object')
        self.objects.add(obj)
        matched = self.events.get(obj, 0) & (mask & 0xFFFFFFFF)
        if matched:
            if out:
                self._store_word(out, matched)
            # Mode 1 is the idle-loop wait. Consume the matched bits so the
            # following 0x03DDEAC2 set is a new signal rather than a sticky poll.
            if mode == 1:
                self.events[obj] = self.events.get(obj, 0) & ~matched
            return 0
        if not self.scheduler_running:
            raise Trap(f'OT311 event {obj:#x} wait without a scheduler')
        self._block_current(('event', obj, mask & 0xFFFFFFFF, out))
        return 0

    def _event_set(self, obj, mask, *_unused):
        # Native 0x03C15EBA queues 0x03DDEAC2(object, mask). The software IRQ
        # handler 0x03C15E2C then calls that helper, and timer task 0x03C24052
        # waits on the same object through 0x03DDEB5A. Callers treat nonzero
        # as failure. Setting the bits and waking a matching waiter is the
        # established ABI.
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

    def _event_flags(self, obj, out, *_unused):
        # Callers 0x03C08C5A and 0x03C234CA pass event object 0x0304784C and
        # a stack cell, then test bit 8 of the stored word. The surrounding
        # loops continue when that bit is clear, so this is a nonblocking read
        # of the current event flags.
        if obj == 0 or out == 0:
            raise Trap('OT311 event flag read with null argument')
        self.objects.add(obj)
        self._store_word(out, self.events.get(obj, 0))
        return 0

    def _event_consume(self, obj, mask, *_unused):
        # Native 0x03C0B104 calls 0x03DDEAD8 at the start of a guarded
        # section and 0x03C0B3E0 calls 0x03DDEAC2 after the matching unlock.
        # Both treat nonzero as failure. Clearing the recorded bits is the
        # complementary operation to the event set.
        if obj == 0:
            raise Trap('OT311 event clear with null object')
        self.objects.add(obj)
        self.events[obj] = self.events.get(obj, 0) & ~(mask & 0xFFFFFFFF)
        return 0

    def _event_wait_timeout(self, obj, timeout, mode, out, *_unused):
        # Callers pass an object, timeout -1 or 1, mode 1, and an output cell.
        # 0x03C17B66 later sets the same object with mask 1. An infinite wait
        # blocks until that set. A finite timeout returns when the flag is
        # still clear so the native caller can continue.
        if obj == 0:
            raise Trap('OT311 timed event wait with null object')
        self.objects.add(obj)
        matched = self.events.get(obj, 0) & 1
        if matched:
            if out:
                self._store_word(out, matched)
            if mode == 1:
                self.events[obj] = self.events.get(obj, 0) & ~1
            return 0
        if timeout != 0xFFFFFFFF and timeout != -1:
            return 0
        if not self.scheduler_running:
            raise Trap(f'OT311 event {obj:#x} timed wait without a scheduler')
        self._block_current(('event', obj, 1, out))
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

    def _object_init_b(self, obj, *_unused):
        # Callers 0x03C0FD00, 0x03C17AE2 and 0x03C24064 pass a RAM object.
        # 0x03C17AE2 feeds the return value to 0x03DDE944 without reloading
        # r0, so the object pointer is preserved.
        if obj == 0:
            raise Trap('OT311 object init B with null object')
        self.objects.add(obj)
        return obj

    def _guest_pointer(self, address):
        return (MAIN_RAM_BASE <= address < MAIN_RAM_BASE + 0x100000
                or IMAGE_BASE <= address < IMAGE_BASE + IMAGE_WINDOW
                or 0 <= address < 0x60000)

    def _context_bind(self, cell, table, *_unused):
        # Callers 0x03C088F8 and 0x03C185FA pass a RAM byte cell and a
        # scatter-loaded descriptor. The following native code reads *cell.
        # The missing body is treated as recording the pair; the cell bytes
        # stay under firmware ownership.
        if not self._guest_pointer(cell) or not self._guest_pointer(table):
            raise Trap(f'OT311 context bind with invalid pointers '
                       f'{cell:#010x}, {table:#010x}')
        self._read_bytes(cell, 1)
        self._read_bytes(table, 4)
        self.contexts[cell] = table
        return 0

    def _static_ctor(self, *_unused):
        # Surviving table 0x03C0276C lists two high-window constructors.
        # Their bodies are absent; cold boot currently continues with the
        # objects left as firmware scatter/zero fill.
        return 0

    def _sched_init(self, *_unused):
        return 0

    def _spawn_task(self, entry, spec):
        if entry == 0:
            raise Trap('OT311 task create with null entry')
        stack = TASK_STACK_BASE + len(self.tasks) * TASK_STACK_SIZE
        if stack + TASK_STACK_SIZE > MAIN_RAM_BASE + 0xE0000:
            raise Trap('OT311 task stacks exhausted the reserved RAM window')
        self.tasks.append(dict(entry=entry, spec=spec, stack=stack + TASK_STACK_SIZE - 8,
                               context=None, state='ready'))

    def _task_create(self, entry, spec, *_unused):
        # Native 0x03C1C79C treats nonzero as create failure.
        self._spawn_task(entry, spec)
        return 0

    def _sched_start(self, *_unused):
        # Boot continues into a native idle lock/loop. Tasks run when that
        # thread blocks on a contended mutex.
        self.scheduler_running = True
        self._start_pending_service_tasks()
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

    def _callback_register(self, handler, queue, *_unused):
        # Native 0x03C1C68A passes a Thumb handler and a queue id such as
        # 0x1006. Several handlers are noreturn service loops, so registration
        # records a worker rather than an immediately invoked callback.
        if handler == 0:
            raise Trap('OT311 callback register with null handler')
        if queue == 0:
            raise Trap('OT311 callback register with null queue')
        self.callbacks.append(dict(handler=handler, queue=queue))
        self.queues.setdefault(queue, deque())
        return 0

    def _event_arm(self, event, *_unused):
        if event == 0:
            raise Trap('OT311 event arm with null id')
        self.armed_events.add(event)
        return 0

    def _start_registered_callbacks(self):
        # The only callers of 0x03DDE218/0x03DDE22A/0x03DDED42 are the three
        # ready calls at 0x03C1C746 after the callback table is complete.
        # Starting the registered handlers as tasks is a TENTATIVE library
        # model: the bodies are absent, and the UI handler 0x03C088B0 is a
        # noreturn loop that never ran while these calls were no-ops.
        if self.callbacks_started:
            return
        self.callbacks_started = True
        for entry in self.callbacks:
            self._spawn_task(entry['handler'], entry['queue'])
            self.machine.trace('hle', 'callback_task', handler=entry['handler'],
                               queue=entry['queue'], confidence='TENTATIVE')
        self._start_pending_service_tasks()

    def _start_pending_service_tasks(self):
        pending = self.pending_service_tasks
        self.pending_service_tasks = []
        for callback, ident in pending:
            self._spawn_service_task(callback, ident)

    def _spawn_service_task(self, callback, ident):
        # Bound service handlers such as 0x03D0823E and 0x03C9F1A0 are
        # noreturn receive loops. Starting them as tasks is the same
        # TENTATIVE library model used for callback registration.
        self._spawn_task(callback, ident)
        self.machine.trace('hle', 'service_task', handler=callback,
                           ident=ident, confidence='TENTATIVE')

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
        # Callers require return 0. An empty queue blocks once the scheduler
        # is running. The 12-byte record carries type, pointer and flags.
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
        # 0x03C029FC treats type 0 as a flag message and reads flags at +8.
        # 0x03D67778 and 0x03D91570 require type 1 and a pointer at +4.
        # 0x03CA9D18 returns the pointer for type 1 and the +8 word for type 0.
        record = bytearray(12)
        record[0] = message['type'] & 0xFF
        struct.pack_into('<I', record, 4, message['payload'])
        struct.pack_into('<I', record, 8, message['flag'])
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
        # 0x03D107EE and 0x03D0E61C pass a 16-byte header as the first
        # argument, then submit the allocated buffer without a later attach.
        # A zero first argument leaves the block cleared.
        if out == 0:
            raise Trap('OT311 heap alloc with null output')
        if size <= 0 or size > 0x10000:
            raise Trap(f'OT311 heap alloc size {size} is outside 1..65536')
        aligned = (size + 3) & ~3
        address = self.pool_heap
        if address + aligned > POOL_HEAP_LIMIT:
            raise Trap('OT311 virtual pool heap exhausted')
        block = bytearray(aligned)
        if flags and self._guest_pointer(flags):
            count = min(16, aligned)
            block[:count] = self._read_bytes(flags, count)
        self.machine.memory.write(address, bytes(block))
        self.pool_heap = address + aligned
        self.pool_blocks[address] = aligned
        self._store_word(out, address)
        return 0

    def _buffer_release(self, cell, *_unused):
        # Native 0x03D4D1FC passes the cell that holds a received message
        # pointer. 0x03C3BBFA and 0x03C085D2 pass the same cell shape, then
        # treat nonzero as failure. 0x03C3BBFA clears the cell after success.
        if cell == 0:
            raise Trap('OT311 buffer release with null cell')
        pointer = struct.unpack('<I', self._read_bytes(cell, 4))[0]
        if pointer:
            self.pool_blocks.pop(pointer, None)
        return 0

    def _service_request(self, ident, request, out, *_unused):
        # Callers treat nonzero as failure, except one accepted status code,
        # then consume the stored halfword as a handle for later fetches.
        # 0x03C183F6 posts dest 4100 with word 16 and descriptor 01 00 01.
        # Service 0x03C0971E then waits on 4100 and acts on flag bit 4.
        # Buffer-shaped requests such as word 0xFFFE stay handle-only until
        # their type-1 receive ABI is established.
        if request == 0 or out == 0:
            raise Trap('OT311 service request with null pointer')
        blob = self._read_bytes(request, 8)
        word = struct.unpack_from('<I', blob, 0)[0]
        handle = self.next_request
        self.next_request += 1
        self.services.append(dict(kind='request', ident=ident, handle=handle,
                                  word=word, desc=blob[4:7].hex()))
        self._store_half(out, handle)
        if (blob[4] == 1 and blob[5] == 0 and word <= 0xFFFF
                and word != 0xFFFE):
            message = dict(type=0, flag=word, payload=0, word=word)
            self.queues.setdefault(ident, deque()).append(message)
            self._refresh_slot(ident)
            self._wake(('queue', ident))
        return 0

    def _queue_open(self, ident, out, *_unused):
        # Callers treat nonzero as failure, then consume the stored halfword.
        # 0x03DDED78 uses the same id/output shape; 0x03C1DC44 later reads
        # the stored halfword at 0x0304C298 as a queue id.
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
        # frame base. RAM handle cells are only two bytes; a 12-byte read
        # from 0x0304744C overlaps factory-ready 0x03047454.
        if self._ram_handle_cell(header):
            return 0, 0
        blob = self._read_bytes(header, 12)
        if blob[9] == 0 and header >= MAIN_RAM_BASE:
            return blob[8], blob[10]
        return blob[0], blob[2]

    def _ram_handle_cell(self, header):
        # 0x03C09686 passes empty RAM cells as the send header, then later
        # callers read those same cells as halfword queue handles. Task stacks
        # keep the frame+8 descriptor form.
        return MAIN_RAM_BASE <= header < TASK_STACK_BASE

    def _queue_send(self, dest, payload, header, *_unused):
        if dest == 0 or payload == 0 or header == 0:
            raise Trap('OT311 queue send with null argument')
        kind, flag = self._queue_header(header)
        word = struct.unpack('<I', self._read_bytes(payload, 4))[0]
        if self._ram_handle_cell(header):
            stored = struct.unpack('<H', self._read_bytes(header, 2))[0]
            if stored == 0:
                # The missing send body is the only publisher of these cells.
                self._store_half(header, dest)
            # Handle-cell sends are type-0 flag messages. The payload word is
            # the mask later tested by 0x03C0971E and 0x03C185C0.
            kind = 0
            flag = word
        message = dict(type=kind, flag=flag, payload=payload, word=word)
        self.queues.setdefault(dest, deque()).append(message)
        self._refresh_slot(dest)
        self._wake(('queue', dest))
        return 0

    def _queue_notify(self, handle, mask, *_unused):
        # Callers load a published halfword handle and a flag mask such as
        # 1, 4, 8, 16 or 512. The service loop at 0x03C0971E tests those bits
        # after receive. A zero handle means the send publisher has not run.
        if handle == 0:
            raise Trap('OT311 queue notify with unpublished handle')
        if mask == 0:
            raise Trap('OT311 queue notify with empty mask')
        message = dict(type=0, flag=mask, payload=mask, word=mask)
        self.queues.setdefault(handle, deque()).append(message)
        self._refresh_slot(handle)
        self._wake(('queue', handle))
        return 0

    def _queue_try_receive(self, ident, out, *_unused):
        # Callers treat a stored zero as empty and otherwise consume the
        # payload pointer. Unlike blocking receive, an empty queue returns.
        # 0x03DE0440 uses the same id/output shape. 0x03C82B98 returns the
        # stored word, and 0x03C3BB7E treats a nonzero status as failure.
        if ident == 0 or out == 0:
            raise Trap('OT311 queue try-receive with null argument')
        pending = self.queues.get(ident)
        if not pending:
            self._store_word(out, 0)
            return 0
        message = pending.popleft()
        self._refresh_slot(ident)
        self._store_word(out, message['payload'])
        return 0

    def _subsys_init(self, *_unused):
        # Task init chains store the result and treat nonzero as failure.
        # Cold success is 0. One caller passes an unused argument.
        return 0

    def _service_start(self, ident, *_unused):
        # Callers pass ids such as 0x2000 and treat nonzero as failure.
        self.services.append(dict(kind='start', ident=ident))
        return 0

    def _service_query(self, ident, flags, *_unused):
        # Callers pass a service or queue id and usually 0. 0x03C826D0 and
        # 0x03CA9FDE treat nonzero as failure. Cold success is 0.
        self.services.append(dict(kind='query', ident=ident, flags=flags))
        return 0

    def _delay(self, ticks, *_unused):
        # Callers pass 50, 100 or 3000 and either ignore the result or feed it
        # to a later high-window call. Returning immediately lets those native
        # wait loops continue; the physical tick unit remains UNKNOWN.
        if type(ticks) is not int or ticks < 0:
            raise Trap(f'OT311 delay with invalid ticks {ticks!r}')
        return 0

    def _object_open(self, token, *_unused):
        # Single caller 0x03C02AA6 passes the 0x03DDE9CC result and feeds the
        # return to 0x03DDA0B8. The missing body is treated as an identity
        # open that preserves the token.
        return token

    def _object_handle(self, token, *_unused):
        # Single caller 0x03C02AAA stores the result as a byte at 0x03046674
        # and later passes that byte to 0x03C2890A. Cold handle 0 is the
        # identity of the incoming token until a live object table is known.
        if type(token) is not int or not 0 <= token <= 0xFF:
            raise Trap(f'OT311 object handle token {token!r} is outside a byte')
        self.object_handle = token
        return token

    def _object_bind(self, handle=0, index=0, callback=0, *_unused):
        # 0x03C02AB4 calls this with no useful incoming state, then three
        # times as (handle, 1..3, callback). Success is 0.
        self.object_binds.append(dict(handle=handle, index=index, callback=callback))
        return 0

    def _service_pair(self, first=0, second=0, *_unused):
        # 0x03D0814E calls this with leftover registers, then treats nonzero
        # as failure and continues into the 20480 receive. 0x03C19132 and
        # 0x03C1AAB4 pass a stored UI handle and 4100 or 4101 and ignore the
        # result. Side effects remain UNKNOWN; cold success is 0.
        return 0

    def _service_bind(self, callback, ident, *_unused):
        # Callers pass a Thumb callback and the same service id, then treat
        # nonzero as failure. 0x03D0E152 binds 0x03D0823E to 20480; that
        # handler receives the type-1 buffer later submitted to 20480.
        if callback == 0:
            raise Trap('OT311 service bind with null callback')
        if ident == 0:
            raise Trap('OT311 service bind with null id')
        self.services.append(dict(kind='bind', ident=ident, callback=callback))
        if self.scheduler_running or self.callbacks_started:
            self._spawn_service_task(callback, ident)
        else:
            self.pending_service_tasks.append((callback, ident))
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

    def _task_query(self, *_unused):
        # Callers pass unrelated leftover r0 values, then use the result as a
        # halfword or compare it with zero. The missing body is treated as
        # returning the current scheduler task index.
        if self.current_task is None:
            return 0
        return self.current_task

    def _task_set(self, task, value, *_unused):
        # Callers pass the 0x03DDE944 result and usually 0. 0x03C18458 can
        # pass a leftover service value. The result is ignored. Record the
        # pair and succeed when the task index is in range.
        if task != 0 and not 0 <= task < len(self.tasks):
            raise Trap(f'OT311 task set on unknown task {task:#x}')
        if 0 <= task < len(self.tasks):
            self.tasks[task]['set_value'] = value
        return 0

    def _task_ready(self, *_unused):
        self._start_registered_callbacks()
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
                    object_handle=self.object_handle,
                    object_binds=list(self.object_binds),
                    tasks=[{k: v for k, v in task.items() if k != 'context'}
                           for task in self.tasks],
                    callbacks=[dict(handler=hex(entry['handler']),
                                    queue=hex(entry['queue']))
                               for entry in self.callbacks],
                    contexts={hex(cell): hex(table)
                              for cell, table in self.contexts.items()},
                    armed_events=sorted(hex(event) for event in self.armed_events),
                    callbacks_started=self.callbacks_started,
                    scheduler_running=self.scheduler_running,
                    current_task=self.current_task,
                    calls=self.calls,
                    recent=list(self.recent), high_image_start=HIGH_IMAGE_START)
