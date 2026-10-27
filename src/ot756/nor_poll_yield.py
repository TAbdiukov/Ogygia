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
from unicorn.arm_const import UC_ARM_REG_R6, UC_ARM_REG_R10

_REGISTER_READ, _REGISTER_METHOD = UnicornCPU._read_register, UnicornCPU.reg
_INSTANCE_READ, _DICT_GET = object.__getattribute__, dict.get
_VIEW_DICT = vars(FlashExecute)['__dict__']
_FLASH_DICT = vars(NorFlash)['__dict__']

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

# Import occurs at the END of machine.py, before any machine can be constructed.
# Capture originals now, never lazily capture a customized first-use owner.
_CLASSES = tuple((cls, tuple(vars(cls).items())) for cls in
    (CoreMachine, OT756Machine, AddressSpace, MemoryRegion, UnicornCPU, Board,
     Timers, InterruptController, NorFlash, FlashExecute, Source1PeriodicClock, RomLibrary))
_METHODS = ((CoreMachine, ('read',)),
    (OT756Machine, ('context', 'device_read', 'device_write', 'bus_write', 'mapped_write')),
    (AddressSpace, ('read', 'write', 'write_code')),
    (UnicornCPU, ('snapshot', 'reg')),
    (Board, ('read', 'write', '_record')),
    (Timers, ('read', 'write')),
    (InterruptController, ('read', 'eligible_irq')),
    (NorFlash, ('read', 'write', '_unit')),
    (FlashExecute, ('_read', '_write', '_image', '_before_instruction')),
    (Source1PeriodicClock, ('_poll_peers_quiescent',)),
    (RomLibrary, ('_image',)))
_ORIGINALS = tuple((cls, tuple((name, getattr(cls, name)) for name in names)) for cls, names in _METHODS)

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
_DISPATCH_OWNERS = tuple((field, cls, tuple(vars(cls).items()),
    tuple((name, getattr(cls, name)) for name in names)) for field, cls, names in _DISPATCH_FIELDS)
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
    for field, cls, shape, methods in _DISPATCH_OWNERS:
        current = vars(cls)
        if len(current) != len(shape) or any(current.get(k) is not v for k, v in shape):
            return False
        if cls.__getattribute__ is not object.__getattribute__:
            return False
        owner = getattr(board, field, None)
        if owner is None and field == 'external_link' and not board.machine.profile.virtual_external_port:
            continue
        if type(owner) is not cls:
            return False
        for name, original in methods:
            method = getattr(owner, name, None)
            if method is original:
                continue
            if getattr(original, '__self__', None) is cls:
                if (getattr(method, '__self__', None) is cls
                        and getattr(method, '__func__', None) is original.__func__):
                    continue  # Timers.handles is an original classmethod.
            elif (getattr(method, '__self__', None) is owner
                    and getattr(method, '__func__', None) is original):
                continue
            return False
    return True


def _classes_stock():
    for cls, shape in _CLASSES:
        current = vars(cls)
        if len(current) != len(shape) or any(current.get(k) is not v for k, v in shape):
            return False
    return True


def _stock(m, view):
    """Custom accessors/dispatch keep their original per-instruction callbacks."""
    owners = (m, m.memory, m.cpu, m.board, m.board.timers, m.board.interrupts,
              m.flash, view, m.board.frame_clock, m.rom_library)
    expected = (OT756Machine, AddressSpace, UnicornCPU, Board, Timers,
                InterruptController, NorFlash, FlashExecute, Source1PeriodicClock, RomLibrary)
    if any(type(owner) is not cls for owner, cls in zip(owners, expected)):
        return False
    for cls, methods in _ORIGINALS:
        owner = next((item for item in owners if isinstance(item, cls)), None)
        for name, original in methods:
            method = getattr(owner, name, None)
            if name == '_unit':  # Original static, pure bounded geometry.
                if method is not original:
                    return False
            elif (getattr(method, '__self__', None) is not owner
                    or getattr(method, '__func__', None) is not original):
                return False
    return True


class BusyPollWitness:
    """At most36 phase samples, fresh at every native run and archive join."""
    def __init__(self):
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
        # Negative-only: the later full proof already rejects completed status
        # and ARRAY phases. Read fresh primitive instance fields without running
        # a foreign accessor, descriptor, mapping method or equality callback.
        if (vars(FlashExecute).get('__dict__') is not _VIEW_DICT
                or vars(NorFlash).get('__dict__') is not _FLASH_DICT):
            self.clear()
            return False
        view_fields = _INSTANCE_READ(view, '__dict__')
        if type(view_fields) is not dict or any(type(k) is not str for k in view_fields):
            self.clear()
            return False
        early_flash = _DICT_GET(view_fields, '_mapped_flash')
        if type(early_flash) is not NorFlash:
            self.clear()
            return False
        flash_fields = _INSTANCE_READ(early_flash, '__dict__')
        if type(flash_fields) is not dict or any(type(k) is not str for k in flash_fields):
            self.clear()
            return False
        early_mode, early_status = _DICT_GET(flash_fields, 'mode'), _DICT_GET(flash_fields, 'status')
        if (type(early_mode) is not str or type(early_status) is not int
                or early_mode != 'status' or early_status != 0):
            self.clear()
            return False
        if not _classes_stock() or not _stock(m, view):
            self.clear()
            return False
        descriptors = m.memory.descriptors
        if (type(descriptors) is not list
                or any(type(region) is not MemoryRegion or type(region.base) is not int
                       or type(region.size) is not int or type(region.permissions) is not str
                       for region in descriptors)):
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
        cycle = _HEAD + (() if data == 0 else _PROGRAM if mode == 1 else _PROGRAM_MODE2 if mode == 2 else _ERASE) + _FEED + (
            _PROGRAM_STATUS if mode else _ERASE_STATUS) + _TAIL
        if address not in cycle:
            self.clear()
            return False
        entry = m.instruction_entries
        if (cycle != self.cycle or address != self.next_pc
                or self.last_entry is None or entry != self.last_entry + 1):
            self.clear()
            self.cycle = cycle
        self.active = True
        self.next_pc = cycle[(cycle.index(address)+1) % len(cycle)]
        self.last_entry = entry
        frame_size = 0x44 if mode == 2 else 0x40
        # Two exact native owners; every context bound and sentinel is live.
        if regs[10] == STACK_BASE:
            expected_tcb, stack_base, stack_size, entry_word = 0x1DFC, STACK_BASE, STACK_SIZE, ENTRY
        elif regs[10] == MAIN_STACK_BASE:
            expected_tcb, stack_base, stack_size, entry_word = MAIN_TCB, MAIN_STACK_BASE, MAIN_STACK_SIZE, MAIN_ENTRY
        else:
            self.clear()
            return False
        # All sampled storage is bounded ordinary RAM, not a new bus access.
        if (sp & 3 or not stack_base <= sp < sp+frame_size <= stack_base+stack_size
                or not all(any(type(r) is MemoryRegion and r.base <= start < start+size <= r.base+r.size
                                and 'r' in r.permissions and 'w' in r.permissions
                                for r in descriptors)
                           for start, size in ((0x660,12), (0x2D30,4), (0x5020,2), (sp,frame_size), (stack_base,4)))):
            self.clear()
            return False
        tcb = int.from_bytes(m.read(0x2D30,4),'little')
        if (m.read(0x660,12) != bytes.fromhex('3c1a00003200000040000000')
                or tcb != expected_tcb
                or m.read(tcb+0x18,8) != stack_base.to_bytes(4,'little')+stack_size.to_bytes(4,'little')
                or m.read(stack_base,4) != entry_word.to_bytes(4,'little')
                or mode == 2 and m.read(sp+0x40,4) != b'\2\0\0\0'):
            self.clear()
            return False
        sample = (entry, regs, cpsr, m.read(sp,frame_size), m.read(0x5020,2),
                  timer.service_word, timer.service_payload, timer.service_writes,
                  timer.elapsed_ticks, timer.epochs, irq.depth, irq.mask, irq.causes,
                  tuple(operation.items()))
        previous = self.samples.get(address)
        self.samples[address] = sample
        length = len(cycle)
        used, remaining = entry-run[1], run[0]-(entry-run[1])
        if (previous is None or entry-previous[0] != length or used < length
                or remaining < length or remaining % length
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
