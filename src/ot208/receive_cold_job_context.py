"""Native context for the first receive pass after persisted cold startup.

Only actual accepted command records select this path. Queue positions derive
from the native FIFO, and timing derives from a real current DTIRQ request.
This module neither provides a word nor changes any native state.
"""
from copy import deepcopy
import hashlib
import json
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import _BPI_COLD_SETUP
from . import receive_registered_task_context as registered


IDLE_TASK = 0x29798
MMI_TASK, MMI_STACK, MMI_STACK_SIZE, MMI_ENTRY = 0x29490, 0x28490, 0x1000, 0x08031D99
MMI_FRAME_KEYS = {'task_saved_sp', 'task_saved_words'}
MMI_WINDOWS = (*registered.WINDOWS, (0x081A3F10, 0x081A3F10, 0x1C),
               (0x081ADDB8, 0x081ADDB8, 0x2A))


def _guard(condition, detail):
    if not condition: raise Trap('Unsupported OT208 persisted-cold receive context: '+detail)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def request_source(state):
    records = state.get('requests') if isinstance(state, dict) else None
    first = records[0] if isinstance(records, list) and records else None
    proof = first.get('bpi_prefix_proof') if isinstance(first, dict) else None
    if not isinstance(proof, dict) or 'initial_setup_data_writes' not in proof:
        return None
    _guard(len(records) >= 4 and type(state.get('job_batches_enabled')) is bool and state['job_batches_enabled']
        and type(state.get('native_request_limit')) is int and state['native_request_limit'] == 2740,
        'the original finite native job and its four captured commands are required')
    fields = dict(initial_setup_data_writes=4, initial_control_writes=9,
        initial_event_enable_writes=21, initial_opaque_enable_writes=7)
    for slot, row in enumerate(records[:4]):
        expected = dict(sequence=slot+1, logical_serial=slot+1, slot=slot, queue_ring_index=slot, batch=1,
            address=0x5000008A+4*slot, width=2, command=3, pc=0x080EE04E,
            queue_producer=4, queue_consumer=slot+1)
        _guard(isinstance(row, dict) and all(type(row.get(k)) is int and row[k] == v for k,v in expected.items()),
            'the actual first command order, slot or producer changed')
        current, job = row.get('bpi_prefix_proof'), row.get('native_job')
        expected = dict(fields, logical_serial=slot+1, previous_data_writes=4+5*slot,
            data_writes=9+5*slot, receive_prefix_data_writes=5, intervening_data_writes=0,
            accounted_intervening_data_writes=0, gap_after_logical_serial=0)
        _guard(isinstance(current, dict) and all(type(current.get(k)) is int and current[k] == v for k,v in expected.items())
            and current.get('native_initial_history_sha256') == proof.get('native_initial_history_sha256')
            and isinstance(job, dict) and all(type(job.get(k)) is int and job[k] == v for k,v in
                dict(address=0x444CC, issued=4, consumed=0, issue_limit=548, issue_index=4, consume_index=0).items()),
            'each fresh command must retain its sealed initial BPI source and native job')
        words = row.get('bpi_data_words')
        slots = (*range(4*slot, 4*slot+4), 35+slot)
        _guard(isinstance(words, dict) and set(words) == {0x80230004+4*n for n in slots}
            and all(type(v) is int and 0 <= v <= 0x3FF for v in words.values()),
            'actual per-request native BPI output words were lost')
    initial_rows = [dict(address=a, width=w, value=v) for a,w,v in _BPI_COLD_SETUP]
    initial_rows += [dict(address=a, width=2, value=v) for a,v in sorted(first['bpi_data_words'].items())]
    _guard(proof.get('native_initial_history_sha256') == digest(initial_rows),
        'the current input cannot reconstruct a missing first BPI ledger')
    return dict(request_digest=digest(records[:4]), native_initial_history_sha256=proof['native_initial_history_sha256'])


def _mmi_frame_matches(saved_sp, words, inherited):
    return (type(saved_sp) is int and not saved_sp & 3
            and MMI_STACK <= saved_sp < saved_sp + 72 <= MMI_STACK + MMI_STACK_SIZE
            and type(words) is list and len(words) == 18
            and all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in words)
            and words[:2] == [1, 0x80000033]
            and words[12:14] == [MMI_STACK, MMI_TASK - 4]
            and words[15:18] == [saved_sp + 72, 0x081ADDCF, 0x081A3F16]
            and type(inherited) is list and all(type(value) is int for value in inherited)
            and inherited == [words[7], words[8], words[13]])


def _mmi_callback_frame(owner, inherited):
    _guard(owner._ordinary(MMI_TASK + 0xC, 8) == struct.pack('<I', 0x5441534B) + b'MMI\0'
        and owner._u32(MMI_TASK + 0x24) == MMI_STACK and owner._u32(MMI_TASK + 0x28) == MMI_TASK - 4
        and owner._u32(MMI_TASK + 0x30) == MMI_STACK_SIZE and owner._u32(MMI_TASK + 0x5C) == MMI_ENTRY,
        'the verified interrupted MMI task registration changed')
    saved_sp = owner._u32(MMI_TASK + 0x2C)
    _guard(not saved_sp & 3 and MMI_STACK <= saved_sp < saved_sp + 72 <= MMI_STACK + MMI_STACK_SIZE,
        'the saved MMI caller frame is outside its registered stack')
    words = list(struct.unpack('<18I', owner._ordinary(saved_sp, 72)))
    _guard(_mmi_frame_matches(saved_sp, words, inherited)
           and owner._ordinary(0x40005414, 8) == struct.pack('<2I', *words[7:9]),
           'the MMI IRQ frame or inherited callback registers changed')
    registered._code(owner, MMI_WINDOWS)
    return dict(task_saved_sp=saved_sp, task_saved_words=words)


def callback_context(owner, sp, source):
    if source.get('context_kind') == registered.TAG:
        return registered.callback_context(owner, sp, source)
    _guard(sp == 0x40005C1C, 'the observed native HISR callback frame changed')
    producer, consumer = owner._u32(0xB9E3C), owner._u32(0xB9E40)
    _guard(((producer-consumer)&0xFFFFFFFF) == 3, 'this actual callback must retain its three native FIFO records')
    consumed = 0xB9E44+8*((consumer-1)&15)
    deferred = 0xB9E44+8*((producer-1)&15)
    marker = 0xB9E44+8*(consumer&15)
    _guard(owner._ordinary(consumed, 8) == struct.pack('<2I', 0x08183581, 6)
        and owner._ordinary(deferred, 8) == struct.pack('<2I', 0x08183655, 3)
        and owner._ordinary(marker, 8) == struct.pack('<2I', 0x08197419, 0)
        and owner._ordinary(0xB9E44+8*((consumer+1)&15), 8) == bytes(8),
        'consumed arg6, queued marker/delimiter or separate deferred arg3 changed')
    tcb = owner._u32(0x40006594)
    saved = [owner._regs(n) for n in (8, 9, 11)]
    _guard(all(type(value) is int and 0 <= value <= 0xFFFFFFFF for value in saved),
        'native callee-saved context is untyped')
    if tcb == MMI_TASK:
        task_frame = _mmi_callback_frame(owner, saved)
    else:
        _guard(tcb == IDLE_TASK and owner._ordinary(tcb+0xC, 8) == struct.pack('<I', 0x5441534B)+b'IDLE'
            and owner._u32(tcb+0x24) == 0x400079E0 and owner._u32(tcb+0x28) == owner._regs(11),
            'the actual interrupted IDLE task and retained native frame pointer changed')
        task_frame = {}
    for address, size in ((0x080EBEAC, 0x4C), (0x0819A250, 0x24)):
        offset = address-0x08000000
        _guard(owner._ordinary(address, size) == owner._image[offset:offset+size],
            'native FIFO enqueue or dispatcher caller code changed')
    # The ARM dispatcher is the copied sub_27DF0C body already checked by
    # the provider's original COPIES guard; it consumes (consumer&15) then
    # increments consumer before invoking the callback.
    candidate = dict(source, frame_sp=sp, fifo_producer=producer, fifo_consumer=consumer,
        consumed_callback=consumed, deferred_callback=deferred, marker_callback=marker,
        interrupted_task=tcb, callee_saved_registers=saved, **task_frame)
    retained = owner._cold_context
    if retained is not None:
        _guard(all(retained.get(k) == v and type(retained.get(k)) is type(v) for k,v in candidate.items()),
            'the first actual input\'s sealed native FIFO/task/caller source changed')
    return candidate


def request_pair(timing, frame):
    events = timing.get('timed_events')
    _guard(isinstance(events, dict) and type(frame) is int and frame >= 0,
        'the actual request frame is unavailable')
    pair = [row for row in events.get('recent', []) if isinstance(row, dict)
        and row.get('kind') == 'dtirq_timing_request']
    expected = [dict(counter=2, total_qbits=5000*frame+2, instruction=32*(5000*frame+2), asserted=True),
        dict(counter=3, total_qbits=5000*frame+3, instruction=32*(5000*frame+3), asserted=False)]
    _guard(len(pair) >= 2 and all(all(type(row.get(k)) is type(v) and row[k] == v for k,v in value.items())
        for row,value in zip(pair[-2:], expected)), 'the actual current second DTIRQ request/withdrawal is missing')


def timing_context(owner, timing, candidate):
    if candidate.get('context_kind') == registered.TAG:
        return registered.timing_context(owner, timing, candidate)
    events = timing.get('timed_events')
    counter, tick = timing.get('counter'), timing.get('last_instruction')
    total = events.get('total_qbits') if isinstance(events, dict) else None
    validation = events.get('validation_count') if isinstance(events, dict) else None
    _guard(type(total) is int and total >= 0 and type(tick) is int and tick >= 0
        and total == tick//32 and type(counter) is int and total%5000 == counter
        and 3382 <= counter < 4941 and type(validation) is int and validation == total//5000+1,
        'the actual input must remain in its native post-CTIRQ/pre-validation frame')
    frame = total//5000
    request_pair(timing, frame)
    if owner._cold_context is not None:
        _guard(owner._cold_context.get('tdma_frame') == frame
            and owner._cold_context.get('validation_count') == validation,
            'a later timing frame cannot recreate first-pass input credit')
    if owner._first_tick is not None:
        _guard(owner._first_tick//32//5000 == frame, 'the finite input pass crossed its actual first frame')
    return dict(candidate, tdma_frame=frame, validation_count=validation), tick


def initial_descriptor(initial, state):
    context = initial.get('native_cold_receive_context') if isinstance(initial, dict) else None
    if isinstance(context, dict) and context.get('context_kind') == registered.TAG:
        return registered.initial_descriptor(initial, state)
    source = request_source(state)
    if source is None:
        _guard(not isinstance(initial, dict) or 'native_cold_receive_context' not in initial,
            'the original input descriptor lost its actual captured command source')
        return None
    context = initial.get('native_cold_receive_context') if isinstance(initial, dict) else None
    _guard(isinstance(context, dict) and initial.get('issued_test_words') == 9
        and all(context.get(k) == v for k,v in source.items())
        and initial.get('pending_request_digest') == source['request_digest']
        and type(initial.get('first_device_tick')) is int and type(initial.get('last_device_tick')) is int
        and initial['first_device_tick'] <= initial['last_device_tick']
        and initial['first_device_tick']//32//5000 == initial['last_device_tick']//32//5000 == context.get('tdma_frame')
        and type(context.get('validation_count')) is int and context['validation_count'] == context['tdma_frame']+1
        and all(type(context.get(k)) is int and 0 <= context[k] <= 0xFFFFFFFF for k in ('fifo_producer','fifo_consumer'))
        and ((context['fifo_producer']-context['fifo_consumer'])&0xFFFFFFFF) == 3
        and context.get('deferred_callback') == 0xB9E44+8*((context['fifo_producer']-1)&15),
        'deferred input requires the actually completed cold initial pass and its sealed source')
    if context.get('interrupted_task') == MMI_TASK:
        _guard(_mmi_frame_matches(context.get('task_saved_sp'), context.get('task_saved_words'),
                                 context.get('callee_saved_registers')),
               'the first pass lost its retained native MMI frame')
    return context


def deferred_callback_context(owner, context):
    if context.get('context_kind') == registered.TAG:
        return registered.deferred_callback_context(owner, context)
    producer, consumer = owner._u32(0xB9E3C), owner._u32(0xB9E40)
    _guard(consumer == context['fifo_producer'] and producer == (consumer+3)&0xFFFFFFFF
        and owner._ordinary(context['deferred_callback'], 8) == struct.pack('<2I',0x08183655,3)
        and all(owner._ordinary(0xB9E44+8*((consumer+n)&15),8) == struct.pack('<2I',*value)
            for n,value in enumerate(((0x08183581,6),(0x08197419,0),(0,0)))),
        'the original queued deferred callback and next native batch/marker FIFO changed')
    tcb = owner._u32(0x40006594)
    if tcb == IDLE_TASK:
        from .receive_idle_deferred_context import callback_context as verify_idle
        return verify_idle(owner, context)
    _guard(tcb == 0x1FB48 and owner._ordinary(tcb+0xC,12) == struct.pack('<I',0x48495352)+b'DRVHISR\0'
        and owner._u32(tcb+0x24) == 0x400065E0 and owner._u32(tcb+0x28) == owner._regs(11),
        'the actual DRVHISR control block and native retained frame pointer changed')
    _guard(all(type(owner._regs(n)) is int and 0 <= owner._regs(n) <= 0xFFFFFFFF for n in (8,9,11)),
        'inherited unused native high registers are untyped')


def validate_retained(owner):
    context = owner._cold_context
    if context is None:
        if owner._next:
            _guard(type(owner._first_tick) is int and type(owner._last_tick) is int
                and owner._first_tick <= owner._last_tick
                and owner._first_tick//32//5000 == owner._last_tick//32//5000 == 676,
                'nonlegacy first-pass timing requires its actual sealed caller descriptor')
        return
    if isinstance(context, dict) and context.get('context_kind') == registered.TAG:
        return registered.validate_retained(owner)
    keys = {'request_digest', 'native_initial_history_sha256', 'frame_sp', 'fifo_producer', 'fifo_consumer',
        'consumed_callback', 'deferred_callback', 'marker_callback', 'interrupted_task',
        'callee_saved_registers', 'tdma_frame', 'validation_count'}
    mmi = isinstance(context, dict) and context.get('interrupted_task') == MMI_TASK
    if mmi:
        keys |= MMI_FRAME_KEYS
        _guard(_mmi_frame_matches(context.get('task_saved_sp'), context.get('task_saved_words'),
                                 context.get('callee_saved_registers')), 'saved MMI frame proof changed')
    _guard(isinstance(context, dict) and set(context) == keys and type(owner._next) is int and 1 <= owner._next <= 9
        and owner._sp == context.get('frame_sp') == 0x40005C1C
        and all(type(context.get(k)) is int and 0 <= context[k] <= 0xFFFFFFFF for k in
            ('fifo_producer', 'fifo_consumer', 'consumed_callback', 'deferred_callback', 'marker_callback',
                'interrupted_task', 'tdma_frame', 'validation_count'))
        and ((context['fifo_producer']-context['fifo_consumer'])&0xFFFFFFFF) == 3
        and context['consumed_callback'] == 0xB9E44+8*((context['fifo_consumer']-1)&15)
        and context['deferred_callback'] == 0xB9E44+8*((context['fifo_producer']-1)&15)
        and context['marker_callback'] == 0xB9E44+8*(context['fifo_consumer']&15)
        and context['interrupted_task'] in (IDLE_TASK, MMI_TASK)
        and type(context.get('callee_saved_registers')) is list and len(context['callee_saved_registers']) == 3
        and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in context['callee_saved_registers'])
        and owner._request_digest == context.get('request_digest')
        and type(owner._first_tick) is int and type(owner._last_tick) is int
        and owner._first_tick <= owner._last_tick
        and owner._first_tick//32//5000 == owner._last_tick//32//5000 == context.get('tdma_frame')
        and all(3382 <= (tick//32)%5000 < 4941 for tick in (owner._first_tick, owner._last_tick))
        and type(context.get('validation_count')) is int and context['validation_count'] == context['tdma_frame']+1,
        'the saved descriptor lacks actual issued input/frame/history receipts')
    source = request_source(owner._request())
    _guard(source is not None and all(context.get(k) == v for k,v in source.items()),
        'saved initial input belongs to another native request job')


def snapshot(context):
    if isinstance(context, dict) and context.get('context_kind') == registered.TAG:
        return registered.snapshot(context)
    return deepcopy(context)
