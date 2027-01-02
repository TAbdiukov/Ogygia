"""Read-only caller proof for the persisted first deferred IDLE interruption.

This adds no receive value or request credit.  The original provider still
checks its sealed first nine words, all eight commands, FIFO and current DTIRQ.
"""
import struct

from phoneemu.errors import Trap


TASK = 0x29798
STACK, STACK_SIZE, FRAME = 0x400079E0, 0x1F8, 0x40007BD4
ENTRY = 0x40000E75
WINDOWS = ((0x40000984, 0x0827CF14, 0x74),
           (0x40000E28, 0x0827D3B8, 0x20),
           (0x40000E74, 0x0827D404, 0xE0),
           (0x40001868, 0x0827DDF8, 0xA4))


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 persisted IDLE deferred context: ' + detail)


def callback_context(owner, context):
    """Prove current registered IDLE and native high-register inheritance.

    MMI can run during the immediate callback and yield before the deferred
    callback. Each interruption uses its own saved native frame.
    """
    from .receive_cold_job_context import MMI_TASK, _mmi_frame_matches

    previous_mmi = (type(context) is dict and context.get('interrupted_task') == MMI_TASK
        and _mmi_frame_matches(context.get('task_saved_sp'), context.get('task_saved_words'),
                               context.get('callee_saved_registers')))
    _guard(type(context) is dict and (context.get('interrupted_task') == TASK or previous_mmi)
        and context.get('frame_sp') == 0x40005C1C
        and type(context.get('callee_saved_registers')) is list
        and len(context['callee_saved_registers']) == 3
        and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in context['callee_saved_registers']),
        'the actual initial nine-word receipt must identify the observed IDLE or MMI caller')
    _guard(owner._u32(0x40006594) == TASK
        and owner._ordinary(TASK + 0xC, 9) == struct.pack('<I', 0x5441534B) + b'IDLE\0'
        and owner._u32(TASK + 0x24) == STACK
        and owner._u32(TASK + 0x28) == FRAME
        and owner._u32(TASK + 0x30) == STACK_SIZE
        and owner._u32(TASK + 0x5C) == ENTRY
        and FRAME == STACK + STACK_SIZE - 4,
        'the registered IDLE identity, entry, stack or retained frame pointer changed')
    saved_sp = owner._u32(TASK + 0x2C)
    _guard(type(saved_sp) is int and not saved_sp & 3
        and STACK <= saved_sp < saved_sp + 72 <= STACK + STACK_SIZE,
        'the current saved IDLE frame is outside its registered stack')
    words = struct.unpack('<18I', owner._ordinary(saved_sp, 72))
    inherited = [owner._regs(n) for n in (8, 9, 11)]
    _guard(words[:2] == (1, 0x13)
        and words[12:14] == (STACK, FRAME)
        and words[15] == saved_sp + 72
        and words[16:18] == (0x40000F1F, 0x40000E40)
        and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in inherited)
        and inherited == [words[7], words[8], words[13]]
        and (previous_mmi or inherited == context['callee_saved_registers'])
        and owner._ordinary(0x40005414, 8) == struct.pack('<2I', words[7], words[8]),
        'native saved R5/R6/frame and IRQ scratch must prove the inherited callback registers')
    for target, source, size in WINDOWS:
        offset = source - 0x08000000
        _guard(owner._ordinary(target, size) == owner._image[offset:offset + size],
            'native IRQ save, IDLE mask restore or FIFO dispatcher code changed')
