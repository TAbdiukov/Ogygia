"""OT-756 v1 diagnostic reset-state adapter; native UI lifecycle unverified."""
import sys
from collections import deque
from .machine import POLICY

MODEL, VERSION = 'alcatel-ot756', 1
CLASSES = ('ot756.machine.OT756Machine', 'ot756.flash.NorFlash', 'ot756.board.Board',
           'ot756.interrupts.InterruptController', 'ot756.timers.Timers')
EXCLUDED = {'OT756Machine': ('_last_cpu_before',), 'NorFlash': ('path', 'read_only', '_baseline')}


def state_adapter():
    return sys.modules[__name__]


def configuration(machine):
    from .interrupts import POLICY as IRQ_POLICY
    from .timers import POLICY as TIMER_POLICY
    from .flash import POLICY as FLASH_POLICY
    return dict(profile=machine.profile.snapshot(), policy=POLICY,
                coverage='reset-scatter-and-strict-board-v1', gate_policy=IRQ_POLICY,
                timer_policy=TIMER_POLICY, flash_policy=FLASH_POLICY)


def before_save(machine):
    if machine.device_transaction is not None or machine.pending and machine.pending[0] == 'remap':
        raise ValueError('OT756 cannot save inside an unfinished bus/remap transaction')


def construct(machine):
    from .machine import OT756Machine
    return OT756Machine(machine.firmware.path, machine.profile, trace=machine.trace,
                        output=machine.output, nvram=machine.flash.path,
                        read_only=machine.flash.read_only, fresh=True)


def prepare_memory(machine, manifest):
    regions = manifest.get('memory', [])
    low = [region for region in regions if region.get('base') == 0]
    if len(low) != 1:
        raise ValueError('OT756 saved low mapping missing or duplicated')
    if low[0].get('name') == 'OT756 remapped low RAM':
        machine.remap()


def new_object(cls, machine):
    return cls.__new__(cls)


def after_load(machine):
    from .machine import ROM_BASE, ROM_OFFSET, ROM_SIZE
    if any(type(getattr(machine, field)) is not int or getattr(machine, field) < 0
           for field in ('quanta', 'requested_instructions', 'instruction_entries', 'irq_entries')):
        raise ValueError('Invalid OT756 saved core counters')
    if (not isinstance(machine.recent_instructions, deque)
            or machine.recent_instructions.maxlen != 32):
        raise ValueError('Invalid OT756 saved instruction history')
    for record in machine.recent_instructions:
        if (type(record) is not dict or set(record) != {'address', 'width', 'state'}
                or type(record['address']) is not int or not 0 <= record['address'] <= 0xFFFFFFFF
                or type(record['width']) is not int or record['width'] not in (2, 4)
                or record['state'] not in ('ARM', 'Thumb')):
            raise ValueError('Invalid OT756 saved instruction record')
    machine.board.validate_state()
    if machine.read(ROM_BASE, ROM_SIZE) != machine.firmware.data[ROM_OFFSET:]:
        raise ValueError('OT756 state modifies protected original NOR')
    if machine.flash.firmware_sha256 != machine.firmware.sha256:
        raise ValueError('OT756 saved NOR firmware identity mismatch')
    machine.flash.restore(machine.flash.snapshot())
    if type(machine.remapped) is not bool or machine.board.machine is not machine:
        raise ValueError('OT756 state has invalid mapping/board ownership')
    low = next(region for region in machine.memory.descriptors if region.base == 0)
    if machine.remapped != (low.name == 'OT756 remapped low RAM'):
        raise ValueError('OT756 state remap phase disagrees with its backing')
    if not machine.remapped and machine.read(0, 0x1000) != machine.read(0x03C00000, 0x1000):
        raise ValueError('OT756 state reset alias is incoherent')
    machine.board.interrupts.restore(machine.board.interrupts.snapshot())
    machine.board.timers.validate_state()


def dispose(machine):
    pass
