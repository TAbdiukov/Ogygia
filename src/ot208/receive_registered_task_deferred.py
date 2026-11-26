"""Readonly caller proof for the actual NVRAM-interrupted deferred slot3.

The separate existing provider owns all three finite test words and their
timing. This helper creates no input, event, request, credit or guest write.
"""
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from . import receive_registered_task_context as initial


FIRST_SP, TASK, STACK, STACK_SIZE, ENTRY = 0x40005C38, initial.TASK, initial.STACK, initial.STACK_SIZE, initial.TASK_ENTRY
WINDOWS = ((0x08183654, 0x08183654, 0x80),
           (0x40000984, 0x0827CF14, 0x74),
           (0x40000E28, 0x0827D3B8, 0x20),
           (0x40001B70, 0x0827E100, 0x38))
FLASH_POLL_WINDOW = (0x2226, 0x0826F8B6, 0x46)


def _guard(ok, detail):
    if not ok: raise Trap('Unsupported OT208 registered deferred receive context: ' + detail)


def callback_context(owner, context):
    initial._shape(context)
    producer, consumer = owner._u32(0xB9E3C), owner._u32(0xB9E40)
    _guard(consumer == context['fifo_producer'] and producer == consumer + 3
        and owner._ordinary(context['deferred_callback'], 8) == struct.pack('<2I', 0x08183655, 3)
        and all(owner._ordinary(initial.FIFO_BASE + 8 * ((consumer + n) & 15), 8) == struct.pack('<2I', *record)
            for n, record in enumerate(((0x08183581, 6), (0x08197419, 0), (0, 0)))),
        'the original queued arg3 or fresh following immediate/marker/delimiter changed')
    _guard(type(owner._next) is int and 0 <= owner._next < 3
        and owner._regs(13) == (FIRST_SP if owner._next == 0 else FIRST_SP - 0x14)
        and owner._u32(0x40006594) == TASK
        and owner._ordinary(TASK + 0xC, 10) == struct.pack('<I', 0x5441534B) + b'NVRAM\0'
        and owner._u32(TASK + 0x24) == STACK and owner._u32(TASK + 0x30) == STACK_SIZE
        and owner._u32(TASK + 0x5C) == ENTRY and owner._u32(TASK + 0x28) == TASK - 8,
        'the separately observed NVRAM task/deferred pre-PUSH or companion frame changed')
    saved_sp = owner._u32(TASK + 0x2C)
    _guard(type(saved_sp) is int and not saved_sp & 3 and STACK <= saved_sp < saved_sp + 72 <= STACK + STACK_SIZE,
           'the deferred native saved task frame is outside its registered stack')
    data = owner._ordinary(saved_sp, 72); words = list(struct.unpack('<18I', data))
    inherited = [owner._regs(n) for n in (8, 9, 11)]
    # IRQ may be taken in the ARM mask restore or at the next native Thumb
    # flash-program poll after restoring interrupts.
    flash_poll = (words[1] == 0x33 and words[17] == 0x2258
        and words[7] == 0x083D2000 and words[8] < 0x100
        and words[9] == 2 * words[8] and words[2] == words[7] + words[9])
    mask_restore = words[1] == 0x20000013 and words[17] == 0x40000E40
    _guard(words[0] == 1 and (mask_restore or flash_poll)
        and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in inherited)
        and inherited == [words[7], words[8], words[13]]
        and words[12] == STACK and words[13] == TASK - 8
        and saved_sp + 72 <= words[15] <= STACK + STACK_SIZE
        and words[16] == 0x40001B9D
        and owner._ordinary(0x40005414, 8) == struct.pack('<2I', words[7], words[8]),
        'deferred R8/R9 must retain saved R5/R6 through the actual native interrupt frame')
    windows = WINDOWS
    if flash_poll:
        _guard(words[15] + 0x2C <= STACK + STACK_SIZE
            and owner._u32(words[15] + 0x14) == words[2] and owner._u32(words[15] + 0x28) == 0x100,
            'native flash poll address or halfword count changed')
        windows += (FLASH_POLL_WINDOW,)
    for target, source, size in windows:
        offset = source - 0x08000000
        _guard(owner._ordinary(target, size) == owner._image[offset:offset + size],
               'native deferred consumer/context-save/interrupted code changed')
    return dict(context_kind=context['context_kind'], interrupted_task=TASK,
        task_saved_sp=saved_sp, task_saved_frame_sha256=sha256(data).hexdigest(),
        callee_saved_registers=inherited, saved_register_sources=[saved_sp + n for n in (0x1C, 0x20, 0x34)],
        fifo_producer=producer, fifo_consumer=consumer, consumed_callback=context['deferred_callback'])
