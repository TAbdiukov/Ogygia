"""Native transport of ordinary instruction admissions and bounded history.

The same emulation thread publishes all entries before every Python engine
observer and on return from CPU.run. Special sites, IRQ arbitration, active
assists and unfamiliar owners keep the original Python instruction hook.
No guest work, clock, device value or architectural register is replaced.
"""
from collections import deque
import ctypes

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR
from unicorn.unicorn_py3 import unicorn as binding

from phoneemu.memory import AddressSpace, MemoryRegion
from phoneemu.cpu import UnicornCPU
from phoneemu.machine import CoreMachine
from .clock_history import get_validator
from .interrupts import InterruptController
from . import machine as model
from . import debug_channel


class Entry(ctypes.Structure):
    _fields_ = [('address', ctypes.c_uint64), ('width', ctypes.c_uint32),
                ('thumb', ctypes.c_uint32)]


class Range(ctypes.Structure):
    _fields_ = [('start', ctypes.c_uint64), ('end', ctypes.c_uint64)]


class ObserverState(ctypes.Structure):
    _fields_ = [('callback', ctypes.c_void_p), ('reg_read', ctypes.c_void_p),
                ('mem_read', ctypes.c_void_p), ('sites', ctypes.c_void_p),
                ('ranges', ctypes.c_void_p), ('site_count', ctypes.c_uint32),
                ('range_count', ctypes.c_uint32), ('active', ctypes.c_uint32),
                ('cpsr_register', ctypes.c_uint32), ('count', ctypes.c_uint64),
                ('next', ctypes.c_uint32), ('retained', ctypes.c_uint32),
                ('entries', Entry * 32)]


_INSTRUCTION = model.OT756Machine._instruction
_SITES = model.INSTRUCTION_SITES
_IRQ_PENDING = vars(InterruptController)['pending_irq']
_IRQ_ELIGIBLE = InterruptController.eligible_irq
_CPU_CPSR = vars(UnicornCPU)['cpsr']
_CPU_READ = UnicornCPU._read_register
_REGISTER_READ = binding.uclib.uc_reg_read
_MEMORY_READ = binding.uclib.uc_mem_read
_DEBUG_RECOGNIZER = debug_channel.recognizes
_REGION_ACCESS = (MemoryRegion.__getattribute__, *(vars(MemoryRegion).get(k)
                  for k in ('base', 'size', 'permissions')))


def available():
    validator = get_validator()
    library = getattr(validator, 'native', None)
    size = getattr(library, 'ot756_instruction_observer_size', None)
    observe = getattr(library, 'ot756_instruction_observe', None)
    if size is None or observe is None:
        return False
    size.argtypes = []
    size.restype = ctypes.c_uint32
    return size() == ctypes.sizeof(ObserverState)


def install(machine):
    helper = machine.cpu.native_hooks
    if not available() or not helper.available:
        machine.uc.hook_add(UC_HOOK_CODE, machine._instruction)
        return None
    return InstructionObserver(machine)


class InstructionObserver:
    def __init__(self, machine):
        self.machine = machine
        self.helper = machine.cpu.native_hooks
        self.validator = get_validator()
        self.state = ObserverState()
        self.running = False
        self.enabled = True
        self._ranges = None
        self._range_signature = None
        sites = sorted(_SITES | {0, 0x03C005AC, 0x03C00868, 0x03B7FC50,
                                 0x03B4B532, 0x03B427B0})
        self._sites = (ctypes.c_uint64 * len(sites))(*sites)
        self.state.sites = ctypes.addressof(self._sites)
        self.state.site_count = len(sites)
        self.state.reg_read = ctypes.cast(binding.uclib.uc_reg_read, ctypes.c_void_p)
        self.state.mem_read = ctypes.cast(binding.uclib.uc_mem_read, ctypes.c_void_p)
        self.state.cpsr_register = UC_ARM_REG_CPSR

        @binding.uccallback(machine.uc, binding.HOOK_CODE_CFUNC)
        def fallback(uc, address, width, unused):
            self.helper._python_callback('observer', machine._instruction,
                                         uc, address, width, None)

        self._callback = fallback
        self.state.callback = ctypes.cast(fallback, ctypes.c_void_p)
        function = self.validator.native.ot756_instruction_observe
        self.hook = self.helper._register(machine.uc, UC_HOOK_CODE, function,
                                          ctypes.byref(self.state), (self, fallback))
        self.helper.set_python_callback_barrier(self._before_callback, self._after_callback)
        self._run = machine.cpu.run
        machine.cpu.run = self.run_cpu
        self._start = machine.uc.emu_start
        machine.uc.emu_start = self.emu_start

    def drain(self):
        s = self.state
        if not s.count:
            return
        m = self.machine
        m.instruction_entries += s.count
        for index in range(s.retained):
            entry = s.entries[(s.next-s.retained+index) & 31]
            m.recent_instructions.append(dict(address=entry.address, width=entry.width,
                state='Thumb' if entry.thumb else 'ARM'))
        last = s.entries[(s.next-1) & 31]
        m.last_instruction = (last.address, last.width)
        s.count = s.next = s.retained = 0

    def _before_callback(self, kind):
        self.state.active = 0
        self.drain()

    def _after_callback(self, kind):
        self.publish()

    def publish(self):
        self.state.active = 0
        if not self.running or not self.enabled:
            return
        m = self.machine
        irq = m.board.interrupts
        # A changed observer/class or custom record keeps immediate Python
        # delivery. Pending causes cannot cache CPSR.I: guest MSR may unmask it.
        if (type(m) is not model.OT756Machine or model.OT756Machine.__getattribute__ is not object.__getattribute__
                or getattr(m._instruction, '__func__', None) is not _INSTRUCTION
                or model.INSTRUCTION_SITES is not _SITES
                or debug_channel.recognizes is not _DEBUG_RECOGNIZER
                or type(debug_channel.WORD) is not int or debug_channel.WORD != 0xEE010E10
                or binding.uclib.uc_reg_read is not _REGISTER_READ
                or binding.uclib.uc_mem_read is not _MEMORY_READ
                or type(irq) is not InterruptController
                or InterruptController.__getattribute__ is not object.__getattribute__
                or vars(InterruptController).get('pending_irq') is not _IRQ_PENDING
                or getattr(irq.eligible_irq, '__func__', None) is not _IRQ_ELIGIBLE
                or type((irq_fields := (irq.depth, irq.mask, irq.causes))[0]) is not int
                or type(irq_fields[1]) is not int or type(irq_fields[2]) is not int
                or irq.depth == 0 and irq.pending_irq
                or m.pending is not None or m.flash_execute._poll_witness.active
                or m.jpeg_library.active is not None or m.gif_library.active is not None
                or type(m.instruction_entries) is not int
                or type(m.recent_instructions) is not deque or m.recent_instructions.maxlen != 32
                or type(m.cpu) is not UnicornCPU
                or UnicornCPU.__getattribute__ is not object.__getattribute__
                or vars(UnicornCPU).get('cpsr') is not _CPU_CPSR
                or getattr(m.cpu._read_register, '__func__', None) is not _CPU_READ
                or type(m.memory) is not AddressSpace
                or AddressSpace.__getattribute__ is not object.__getattribute__
                or any('descriptors' in vars(cls) for cls in AddressSpace.__mro__)
                or getattr(m.read, '__func__', None) is not CoreMachine.read
                or getattr(m.memory.read, '__func__', None) is not AddressSpace.read
                or (region_access := (MemoryRegion.__getattribute__, vars(MemoryRegion).get('base'),
                                      vars(MemoryRegion).get('size'), vars(MemoryRegion).get('permissions')))[0] is not _REGION_ACCESS[0]
                or region_access[1] is not _REGION_ACCESS[1]
                or region_access[2] is not _REGION_ACCESS[2]
                or region_access[3] is not _REGION_ACCESS[3]
                or type(m.memory.descriptors) is not list):
            return
        match = getattr(self.validator, 'instruction_ranges', None)
        if match is not None and match(m.memory.descriptors, self._range_signature,
                                      MemoryRegion, ('base','size','permissions')) == 1:
            self.state.active = 1
            return
        if any(type(r) is not MemoryRegion for r in m.memory.descriptors):
            return
        signature = tuple((r.base, r.size, r.permissions) for r in m.memory.descriptors)
        if any(type(base) is not int or type(size) is not int or type(perms) is not str
               for base, size, perms in signature):
            return
        if signature != self._range_signature:
            ranges = [(base, base+size) for base, size, perms in signature if 'r' in perms and 'x' in perms]
            self._ranges = (Range * len(ranges))(*(Range(*r) for r in ranges))
            self._range_signature = signature
            self.state.ranges = ctypes.addressof(self._ranges)
            self.state.range_count = len(ranges)
        self.state.active = 1

    def run_cpu(self, count):
        if self.running:
            return self._run(count)  # Nested public calls retain immediate Python observation.
        self.running = True
        try:
            return self._run(count)
        finally:
            self.state.active = 0
            self.drain()
            self.running = False

    def emu_start(self, *args, **kwargs):
        self.publish()
        try:
            return self._start(*args, **kwargs)
        finally:
            # CPU exception/unaligned repair and their diagnostic callbacks
            # run after emu_start, before the public CPU interval returns.
            self.state.active = 0
            self.drain()

    def close(self):
        self.state.active = 0
        self.drain()
        self.helper.set_python_callback_barrier(None)
        if self.hook is not None:
            self.machine.uc.hook_del(self.hook)
            self.hook = None
        if self.machine.cpu.run == self.run_cpu:
            self.machine.cpu.run = self._run
        if self.machine.uc.emu_start == self.emu_start:
            self.machine.uc.emu_start = self._start
