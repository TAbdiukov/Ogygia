"""Shared nullable image-layout compatibility for original widget callbacks.

A surviving media singleton does not give a widget an image descriptor. When
the local descriptor is absent, use the helper's existing no-image path. This
does not repair, release or transfer media ownership, or supply an image.
"""
from phoneemu.errors import Trap

POLICY = 'ot756-shared-null-image-descriptor-no-image-v1'
ENTRY, SITE, RESUME = 0x03E588D8, 0x03E588E6, 0x03E5891A
WIDGET_CONTEXT, IMAGE_SINGLETON = 0x032A6960, 0x032D30E0
WIDGET_SIZE, FRAME_SIZE = 54, 24
CODE = ((ENTRY, 0x8E), (0x03E58C4C, 4),
        (0x03E3C12E, 6), (0x03E3C2A0, 4))


def _fail(machine, reason):
    raise Trap(f'OT756 image widget layout: {reason}; {machine.context()}')


def _ram(machine, address, size, purpose):
    from .machine import COPY_RANGES
    library = machine.rom_library
    library._ram(address, size, purpose)
    library._mapped(address, size, 'r', purpose)
    if any(address < start+count and start < address+size
           for start, _, count in COPY_RANGES):
        _fail(machine, purpose+' overlaps copied native code/data')


def prepare(machine, address, width):
    if address != SITE or not machine.profile.rom_library_hle:
        return None
    cpu, library = machine.cpu, machine.rom_library
    from .machine import OT756Machine
    from .rom_library import RomLibrary
    if (type(machine) is not OT756Machine or type(library) is not RomLibrary
            or library.machine is not machine):
        _fail(machine, 'foreign image layout service owner')
    if (type(address) is not int or type(width) is not int or width != 2
            or cpu.reg(15) != SITE or not cpu.cpsr & 0x20
            or machine.remapped is not True or machine.pending is not None
            or machine.device_transaction is not None or machine.halted is not None):
        _fail(machine, 'original Thumb operation or unfinished service')
    library._image()
    for start, size in CODE:
        library._original(start, size)
    widget = cpu.reg(4)
    if widget & 3 or not widget:
        _fail(machine, 'invalid widget context')
    _ram(machine, widget, WIDGET_SIZE, 'image widget context')
    # Native R4 captured this context before the getter/IRQ opportunity. A later
    # working-row change does not invalidate the helper's bounded local copy.
    # A real local descriptor keeps every original layout/start instruction.
    if machine.u32(widget) != 0:
        return None
    singleton = machine.u32(IMAGE_SINGLETON)
    sp = cpu.reg(13)
    if sp & 3:
        _fail(machine, 'unaligned native widget frame')
    _ram(machine, sp, FRAME_SIZE, 'native image widget frame')
    return dict(cpu=cpu.snapshot(), address=address, widget=widget,
                singleton=singleton)


def apply(machine, ticket):
    if (type(ticket) is not dict
            or set(ticket) != {'cpu', 'address', 'widget', 'singleton'}
            or machine.cpu.snapshot() != ticket['cpu']
            or prepare(machine, ticket['address'], 2) != ticket):
        _fail(machine, 'layout context changed before completion')
    # This is the target of the original BEQ for a widget with no image. The
    # original flag/text branch and real POP/return still execute. No result,
    # image pointer, ownership byte, RAM, interrupt or clock is manufactured.
    machine.cpu.branch(RESUME | 1)
    machine.trace('image_widget', 'missing_local_image', policy=POLICY,
                  widget=ticket['widget'], singleton=ticket['singleton'])


def summary():
    return dict(policy=POLICY, stateless=True,
                scope='shared image helper; NULL local descriptor takes native no-image path',
                effects='no descriptor, ownership, RAM, IRQ, clock or LCD writes')
