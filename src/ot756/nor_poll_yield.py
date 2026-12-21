"""Whole fixed-point cycles of the original copied FT17 busy-status writer.

The witness is host-only and starts empty on EVERY CPU call. A real complete
cycle must retire before a whole-cycle remainder can close its ordinary epoch.
Native watchdog/service stores execute; their actual diagnostic counts decrease.
"""
from phoneemu.cpu import UnicornCPU
import sys
from types import ModuleType
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import AddressSpace, MemoryRegion
from .board import Board
from .flash import NorFlash, VOLUME_END
from .flash_execute import FlashExecute
from .frame_clock import Source1PeriodicClock
from .interrupts import InterruptController
from .machine import OT756Machine
from .nor_byte_tail import COPY_BASE, COPY_RAW, COPY_SIZE, ENTRY, STACK_BASE, STACK_SIZE
from .rom_library import RomLibrary
from .timers import Timers
from . import board as _board
from . import power_command_pulse
from .external_link import ExternalLink
from .clock_history import class_shapes_match as _native_class_shapes_match
from .clock_history import ft17_owners_match as _native_ft17_owners_match
from unicorn.arm_const import UC_ARM_REG_R6, UC_ARM_REG_R10

_REGISTER_READ, _REGISTER_METHOD = UnicornCPU._read_register, UnicornCPU.reg

MAIN_TCB, MAIN_STACK_BASE, MAIN_STACK_SIZE, MAIN_ENTRY = 0x1FFC, 0x0314E948, 0xC80, 0x03CD66DB

FIRST, END = 0x3C6D2, 0x3C778
_FEED = (0x3C6FC, 0x3C6FE, 0x3C700, 0x3C702, 0x3C704, 0x3C706, 0x3C708, 0x3C70A, 0x3C70C)
_TAIL = (0x3C76A, 0x3C76C, 0x3C76E, 0x3C770, 0x3C772, 0x3C774, 0x3C776)
_HEAD = (0x3C6D2, 0x3C6D4, 0x3C6D6)
_PROGRAM = (0x3C6D8, 0x3C6DA, 0x3C6EA, 0x3C6EC, 0x3C6EE, 0x3C6F0, 0x3C6F2)
_ERASE = (0x3C6D8, 0x3C6DA, 0x3C6DC, 0x3C6DE, 0x3C6E0)
_PROGRAM_MODE2 = (0x3C6D8, 0x3C6DA, 0x3C6EA, 0x3C6EC)
_PROGRAM_STATUS = (0x3C73C, 0x3C73E, 0x3C740, 0x3C742, 0x3C75C, 0x3C75E, 0x3C760, 0x3C762, 0x3C764, 0x3C766)
_ERASE_STATUS = (0x3C70E, 0x3C710, 0x3C712, 0x3C714, 0x3C72E, 0x3C730, 0x3C732, 0x3C734, 0x3C736, 0x3C738)

# Native PC sequences only. Every live ownership and repeated-phase check
# still runs before a yield can be admitted.
def _orbit(branch, status):
    cycle = _HEAD + branch + _FEED + status + _TAIL
    return cycle, dict(zip(cycle, cycle[1:] + cycle[:1]))


_NONZERO_ORBITS = (_orbit(_ERASE, _ERASE_STATUS), _orbit(_PROGRAM, _PROGRAM_STATUS),
                   _orbit(_PROGRAM_MODE2, _PROGRAM_STATUS))
_ZERO_ORBITS = (_orbit((), _ERASE_STATUS), _orbit((), _PROGRAM_STATUS), _orbit((), _PROGRAM_STATUS))
_TCB_POOL = bytes.fromhex('3c1a00003200000040000000')
_TASKS = {
    base: (base + size, (
        (0x660, _TCB_POOL),
        (0x2D30, tcb.to_bytes(4, 'little')),
        (tcb + 0x18, base.to_bytes(4, 'little') + size.to_bytes(4, 'little')),
        (base, entry.to_bytes(4, 'little')),
    ))
    for tcb, base, size, entry in ((0x1DFC, STACK_BASE, STACK_SIZE, ENTRY),
                                   (MAIN_TCB, MAIN_STACK_BASE, MAIN_STACK_SIZE, MAIN_ENTRY))
}

# Import occurs at the END of machine.py, before any machine can be constructed.
# Capture originals now, never lazily capture a customized first-use owner.
_CLASSES = tuple((cls, tuple(vars(cls).items())) for cls in
    (CoreMachine, OT756Machine, AddressSpace, MemoryRegion, UnicornCPU, Board,
     Timers, InterruptController, NorFlash, FlashExecute, Source1PeriodicClock, RomLibrary))
_CLASS_SCAN_CAPTURE = _CLASSES
_FT17_CLASS_CAPTURE = _CLASSES
_CLASS_SCAN_BUILTINS = (vars, len, any)
_INSTANCE_METHODS = (
    (OT756Machine, frozenset(('read', 'context', 'device_read', 'device_write', 'bus_write', 'mapped_write'))),
    (AddressSpace, frozenset(('read', 'write', 'write_code', 'first_mismatch'))),
    (UnicornCPU, frozenset(('snapshot', 'reg'))),
    (Board, frozenset(('read', 'write', '_record'))),
    (Timers, frozenset(('read', 'write'))),
    (InterruptController, frozenset(('read', 'eligible_irq'))),
    (NorFlash, frozenset(('read', 'write', '_unit'))),
    (FlashExecute, frozenset(('_read', '_write', '_image', '_before_instruction'))),
    (Source1PeriodicClock, frozenset(('_poll_peers_quiescent',))),
    (RomLibrary, frozenset(('_image',))),
)
# Ordinary instance fields of the owners above. Nonnegative indices refer to
# an earlier row. The instruction witness supplies the two roots directly.
_OWNER_FIELDS = (
    (-1, None), (0, 'memory'), (0, 'cpu'), (0, 'board'), (3, 'timers'),
    (3, 'interrupts'), (0, 'flash'), (-2, None), (3, 'frame_clock'), (0, 'rom_library'),
)
_INSTANCE_CAPTURE = _INSTANCE_METHODS
_NATIVE_OWNERS = tuple((parent, field, cls, cls.__mro__, tuple(sorted(methods)))
                       for (parent, field), (cls, methods) in zip(_OWNER_FIELDS, _INSTANCE_METHODS))
# Direct dictionary lookup is equivalent only for plain instance fields.
# These owner classes and their inheritance are checked live by the batch.
_PLAIN_OWNER_FIELDS = all(field is None or all(field not in vars(cls)
                          for cls in _INSTANCE_METHODS[parent][0].__mro__)
                          for parent, field in _OWNER_FIELDS)

# Board.write reaches each of these original address predicates BEFORE SERVICE.
# Pin that complete false-dispatch closure too: a foreign UART.handles could
# otherwise mutate unrelated RAM, return False, and still reach Timers.write.
_DISPATCH_FIELDS = (
    ('card_channel_transport', _board.CardChannelTransport, ('handles',)),
    ('uart', _board.UartChannels, ('handles',)),
    ('property_word', _board.PropertyWordInput, ('handles',)),
    ('window_config', _board.WindowConfig, ('handles',)),
    ('interrupt_setup', _board.InterruptSetup, ('handles',)),
    ('channel_config', _board.ChannelConfig, ('owns_site',)),
    ('external_link', ExternalLink, ('handles',)),
    ('external_port', _board.ExternalPort, ('handles',)),
    ('e2_init', _board.E2Initialization, ('handles',)),
    ('source1_sample', _board.Source1Sample, ('owns_site',)),
    ('source0_sample', _board.Source0Sample, ('owns_site',)),
    ('startup_sample', _board.StartupSample, ('owns_site',)),
    ('lcd', _board.LCDController, ('handles',)),
    ('keypad', _board.Keypad, ('handles',)),
    ('power', _board.PowerControl, ('handles',)),
    ('frame_power', _board.Source1PowerCommand, ('owns_site',)),
    ('pwm', _board.PwmConfig, ('handles',)),
    ('serial', _board.SerialFIFO, ('handles',)),
    ('free_counter_alarm', _board.FreeCounterAlarm, ('handles',)),
    ('frame_clock', Source1PeriodicClock, ('handles',)),
    ('dsp_mailbox', _board.DspMailbox, ('handles',)),
    ('source0_timer', _board.Source0TimerIRQ, ('handles', 'owns_site')),
    ('error_log_timestamp', _board.ErrorLogFrameTimestamp, ('handles',)),
    ('log_timestamp', _board.LogFrameTimestamp, ('handles',)),
    ('frame_snapshot', _board.Source1FrameSnapshot, ('handles',)),
    ('deadline_timer', _board.DeadlineTimerCounter18, ('handles', 'owns_site')),
    ('queued_timer', _board.QueuedTimerCounter, ('handles',)),
    ('interrupts', InterruptController, ('handles',)),
    ('timers', Timers, ('handles',)))
_DISPATCH_OWNERS = tuple((field, cls, frozenset(names)) for field, cls, names in _DISPATCH_FIELDS)
_DISPATCH_CLASSES = tuple((cls, tuple(vars(cls).items())) for _, cls, _ in _DISPATCH_FIELDS)
_DISPATCH_PREDICATES_OWNED = all(names <= vars(cls).keys() for _, cls, names in _DISPATCH_OWNERS)
_DISPATCH_MODULES = tuple(dict.fromkeys((
    _board, sys.modules[_board.aux_owns.__module__], _board.card_pin_mode, _board.e000_config,
    _board.pin810_config, _board.mailbox_selector_gate, _board.channel_parameters,
    _board.external_port_completion, power_command_pulse, _board.ui_leaf_type,
    *(sys.modules[cls.__module__] for _, cls, _ in _DISPATCH_FIELDS))))
_DISPATCH_GLOBALS = tuple((module, tuple(vars(module).items())) for module in _DISPATCH_MODULES)
_PACKAGE = sys.modules[__package__]
_PIN_SITES = tuple((address, tuple(sites.items())) for address, sites in _board.WRITE_ONLY_PIN_SITES.items())


def _dispatch_stock(board):
    # These original predicates reject SERVICE by address before inspecting any
    # task/device state. No predicate is executed speculatively by this proof.
    if (sys.modules.get(__package__) is not _PACKAGE
            or type(_PACKAGE) is not ModuleType
            or vars(_PACKAGE).get('power_command_pulse') is not power_command_pulse):
        return False
    # Board.write also performs this inline membership test before SERVICE.
    # Module identity alone cannot detect an in-place new SERVICE key.
    pins = _board.WRITE_ONLY_PIN_SITES
    if (type(pins) is not dict or any(type(key) is not int for key in pins)
            or tuple(pins) != tuple(address for address, _ in _PIN_SITES)):
        return False
    for address, expected in _PIN_SITES:
        sites = pins[address]
        if (type(sites) is not dict or any(type(k) is not int or type(v) is not int for k, v in sites.items())
                or tuple(sites.items()) != expected):
            return False
    for module, shape in _DISPATCH_GLOBALS:
        if type(module) is not ModuleType or sys.modules.get(module.__name__) is not module:
            return False
        current = vars(module)
        if len(current) != len(shape) or any(current.get(k) is not v for k, v in shape):
            return False
    if not _DISPATCH_PREDICATES_OWNED:
        return False
    native_classes = (vars is _CLASS_SCAN_BUILTINS[0] and len is _CLASS_SCAN_BUILTINS[1]
                      and any is _CLASS_SCAN_BUILTINS[2]
                      and _native_class_shapes_match(_DISPATCH_CLASSES) is True)
    if not native_classes:
        for cls, shape in _DISPATCH_CLASSES:
            current = vars(cls)
            if len(current) != len(shape) or any(current.get(k) is not v for k, v in shape):
                return False
    for field, cls, methods in _DISPATCH_OWNERS:
        if cls.__getattribute__ is not object.__getattribute__:
            return False
        owner = getattr(board, field, None)
        if owner is None and field == 'external_link' and not board.machine.profile.virtual_external_port:
            continue
        # The pinned classes define these predicates directly. An instance
        # shadow retains ordinary dispatch without binding a foreign value.
        if type(owner) is not cls or not vars(owner).keys().isdisjoint(methods):
            return False
    return True


def _classes_stock():
    # This repeats the complete live comparison in C, under the GIL. It does
    # not cache a successful class check. A reordered/foreign namespace or an
    # unavailable helper takes the original Python path, preserving its exact
    # qualification and diagnostic behavior. Shadowed validation builtins must
    # also retain that path rather than being bypassed by the optional helper.
    if (_CLASSES is _CLASS_SCAN_CAPTURE
            and vars is _CLASS_SCAN_BUILTINS[0]
            and len is _CLASS_SCAN_BUILTINS[1]
            and any is _CLASS_SCAN_BUILTINS[2]
            and _native_class_shapes_match(_CLASSES) is True):
        return True
    for cls, shape in _CLASSES:
        current = vars(cls)
        if len(current) != len(shape) or any(current.get(k) is not v for k, v in shape):
            return False
    return True


def _stock(m, view):
    """Check instance shadowing after the caller verifies all original classes."""
    owners = (m, m.memory, m.cpu, m.board, m.board.timers, m.board.interrupts,
              m.flash, view, m.board.frame_clock, m.rom_library)
    for owner, (cls, methods) in zip(owners, _INSTANCE_METHODS):
        # The class proof already pins the descriptors, including inherited
        # machine.read. Reject any instance shadow without binding methods.
        if type(owner) is not cls or not vars(owner).keys().isdisjoint(methods):
            return False
    return True


def _owners_stock(machine, view):
    if (_PLAIN_OWNER_FIELDS
            and _CLASSES is _FT17_CLASS_CAPTURE
            and _INSTANCE_METHODS is _INSTANCE_CAPTURE
            and vars is _CLASS_SCAN_BUILTINS[0]
            and len is _CLASS_SCAN_BUILTINS[1]
            and any is _CLASS_SCAN_BUILTINS[2]
            and _native_ft17_owners_match(machine, view, _CLASSES, _NATIVE_OWNERS) is True):
        return True
    return _classes_stock() and _stock(machine, view)


def _ram_covers_witness(regions, sp, frame_size, stack_base):
    """Prove that each live span fits in a single readable, writable region."""
    frame_end, entry_end = sp + frame_size, stack_base + 4
    pool = current_task = watchdog = frame = entry = False
    for region in regions:
        permissions = region.permissions
        if 'r' not in permissions or 'w' not in permissions:
            continue
        low = region.base
        high = low + region.size
        pool = pool or low <= 0x660 and 0x66C <= high
        current_task = current_task or low <= 0x2D30 and 0x2D34 <= high
        watchdog = watchdog or low <= 0x5020 and 0x5022 <= high
        frame = frame or low <= sp and frame_end <= high
        entry = entry or low <= stack_base and entry_end <= high
        if pool and current_task and watchdog and frame and entry:
            return True
    return False


class BusyPollWitness:
    """One sampled phase per continuous orbit, fresh at each native run."""
    def __init__(self, compare_bytes):
        self._compare_bytes = compare_bytes
        self.clear()

    def clear(self):
        self.active = False
        self.cycle = ()
        self.next_pc = self.last_entry = None
        self.samples = {}

    def observe(self, view, address, width):
        if (type(view) is not FlashExecute
                or FlashExecute.__getattribute__ is not object.__getattribute__):
            self.clear()
            return False
        m = view.machine
        if type(m) is not OT756Machine or OT756Machine.__getattribute__ is not object.__getattribute__:
            self.clear()
            return False
        run = getattr(m, '_frame_poll_run', None)
        if (not FIRST <= address < END or width != 2 or run is None
                or m.profile.virtual_epoch_policy != 'instruction-budget'):
            self.clear()
            return False
        # Unsupported native modes retain the cheap ordinary path. Check the
        # precise CPU accessors BEFORE one side-effect-free backend read; do not
        # scan hundreds of owner/dispatch fields for each unsupported opcode.
        if vars(OT756Machine).get('cpu') is not None or vars(CoreMachine).get('cpu') is not None:
            self.clear()
            return False
        cpu = m.cpu
        if (type(cpu) is not UnicornCPU or UnicornCPU.__getattribute__ is not object.__getattribute__
                or vars(UnicornCPU).get('_read_register') is not _REGISTER_READ
                or vars(UnicornCPU).get('reg') is not _REGISTER_METHOD
                or any(name in vars(UnicornCPU) for name in ('uc', '_register_pointer', '_register_value'))
                or '_read_register' in vars(cpu) or 'reg' in vars(cpu)
                or _REGISTER_READ(cpu, UC_ARM_REG_R6) not in (0, 1, 2)):
            self.clear()
            return False
        if (type(run) is not tuple or len(run) != 2
                or any(type(x) is not int or x < 0 for x in run)
                or run[0] <= 0 or type(m.instruction_entries) is not int
                or not run[1] <= m.instruction_entries <= sum(run)):
            raise Trap('OT756 FT17 invalid run-local native work witness')
        # The full proof already rejects a different worker stack. Decline
        # before scanning class shapes/snapshotting every register, using the
        # same pinned primitive reader admitted above. Keep run-error ordering.
        if _REGISTER_READ(cpu, UC_ARM_REG_R10) not in (STACK_BASE, MAIN_STACK_BASE):
            self.clear()
            return False
        if not _owners_stock(m, view):
            self.clear()
            return False
        memory = m.memory
        descriptors = memory.descriptors
        if type(descriptors) is not list:
            self.clear()
            return False
        for region in descriptors:
            if (type(region) is not MemoryRegion or type(region.base) is not int
                    or type(region.size) is not int or type(region.permissions) is not str):
                self.clear()
                return False
        cpu, board, flash = m.cpu, m.board, m.flash
        irq, timer = board.interrupts, board.timers
        state = cpu.snapshot()
        regs, cpsr = tuple(state['registers']), state['cpsr']
        target, data, mode, sp = regs[5], regs[4], regs[6], regs[13]
        operation = flash.pending
        if (m.pending is not None or m.device_transaction is not None or m.halted is not None
                or regs[15] != address or cpsr & 0x3F != 0x33
                or regs[2] != 1 or mode not in (0, 1, 2) or not 0 <= data <= 0xFFFF
                or irq.pending_irq or irq.eligible_irq(cpsr) or irq.fiq_selection != 0
                or flash.mode != 'status' or flash.status != 0 or flash.status_address != target
                or flash.phase is not None or flash.phase_address is not None
                or type(operation) is not dict
                or set(operation) != {'kind', 'address', 'value', 'remaining', 'suspended'}
                or operation['kind'] != ('program' if mode else 'erase')
                or operation['value'] != (data if mode else None)
                or operation['address'] != target or operation['suspended'] is not False
                or type(operation['remaining']) is not int or operation['remaining'] <= 0
                or target & 1 or flash._unit(target) is None
                or flash._unit(target)[0] not in flash.unlocked or flash.read_only
                or mode == 2 and target >= VOLUME_END
                or view is not m.flash_execute or view._mapped_flash is not flash
                or view._pending or view._ram_pending or view._crossing
                or view._retry is not None or view._callback_depth
                or board.machine is not m or timer._machine is not m
                or board.frame_clock.machine is not m or m.rom_library.machine is not m):
            self.clear()
            return False
        cycle, successors = (_NONZERO_ORBITS if data else _ZERO_ORBITS)[mode]
        next_pc = successors.get(address)
        if next_pc is None:
            self.clear()
            return False
        entry = m.instruction_entries
        if (cycle != self.cycle or address != self.next_pc
                or self.last_entry is None or entry != self.last_entry + 1):
            self.clear()
            self.cycle = cycle
        self.active = True
        self.next_pc = next_pc
        self.last_entry = entry
        frame_size = 0x44 if mode == 2 else 0x40
        # Two exact native owners; every context bound and sentinel is live.
        stack_base = regs[10]
        task = _TASKS.get(stack_base)
        if task is None:
            self.clear()
            return False
        stack_end, task_words = task
        # All sampled storage is bounded ordinary RAM, not a new bus access.
        if (sp & 3 or not stack_base <= sp < sp + frame_size <= stack_end
                or not _ram_covers_witness(descriptors, sp, frame_size, stack_base)):
            self.clear()
            return False
        # Cached mapping/expected bytes only. This compares the actual live RAM
        # each time, then checks the call-dependent mode2 argument in place.
        if self._compare_bytes is not None and memory._compare_bytes is self._compare_bytes:
            changed = memory.first_mismatch(task_words) is not None
        else:
            changed = any(memory.read(address, len(expected)) != expected for address, expected in task_words)
        if changed or mode == 2 and m.read(sp+0x40,4) != b'\2\0\0\0':
            self.clear()
            return False
        length = len(cycle)
        used = entry - run[1]
        remaining = run[0] - used
        # At a given phase the budget remainder changes only by whole orbits.
        # Other phases still establish continuity and ownership, but cannot
        # end this CPU call without changing its final architectural PC.
        if remaining < length or remaining % length:
            return False
        sample = (entry, regs, cpsr, m.read(sp,frame_size), m.read(0x5020,2),
                  timer.service_word, timer.service_payload, timer.service_writes,
                  timer.elapsed_ticks, timer.epochs, irq.depth, irq.mask, irq.causes,
                  tuple(operation.items()))
        previous = self.samples.get(address)
        self.samples[address] = sample
        if (previous is None or entry-previous[0] != length or used < length
                or sample[1:7] != previous[1:7] or sample[8:] != previous[8:]
                or sample[7] != previous[7]+1 or sample[4] != b'\x10\x27'
                or (sample[5],sample[6]) != (0xA814,0x14)):
            return False
        # A matching phase after exactly one orbit proves the current flags,
        # live registers and both stores. Re-read complete original code and
        # literal pool; do not cache a successful byte/permission comparison.
        if (not any(type(r) is MemoryRegion and r.base <= COPY_BASE < COPY_BASE+COPY_SIZE <= r.base+r.size
                    and all(p in r.permissions for p in 'rwx') for r in descriptors)
                or not _dispatch_stock(board)
                or not board.frame_clock._poll_peers_quiescent()):
            return False
        try:
            view._image()
            m.rom_library._image()
        except Trap:
            return False
        return m.read(COPY_BASE,COPY_SIZE) == m.firmware.data[COPY_RAW:COPY_RAW+COPY_SIZE]
