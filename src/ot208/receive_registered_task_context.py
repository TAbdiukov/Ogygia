"""Read-only first-receive caller proof for the observed NVRAM interruption.

No input word, request credit, event or guest write is produced here. This
closed tagged context is distinct from the persisted-cold BPI setup proof.
"""
from copy import deepcopy
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


TAG = 'registered-nvram-original-first-pass-v1'
TASK, STACK, STACK_SIZE, TASK_ENTRY = 0x21F2C, 0x21730, 0x7F8, 0x081F7421
FRAME_SP, FIFO_BASE = 0x40005C1C, 0xB9E44
SOURCE_KEYS = {'context_kind', 'request_digest'}
CALLER_KEYS = SOURCE_KEYS | {'frame_sp', 'fifo_producer', 'fifo_consumer', 'consumed_callback',
    'marker_callback', 'deferred_callback', 'interrupted_task', 'task_stack_base', 'task_stack_size',
    'task_entry', 'task_saved_sp', 'task_saved_words', 'task_saved_frame_sha256',
    'callee_saved_registers', 'saved_register_sources'}
CONTEXT_KEYS = CALLER_KEYS | {'tdma_frame', 'validation_count'}
WINDOWS = ((0x08183580, 0x08183580, 0xB8),
           (0x40000984, 0x0827CF14, 0x74), (0x40001868, 0x0827DDF8, 0xA4))
SEMAPHORE_WINDOW = (0x400050A8, 0x08281638, 0x78)
FDM_SEMAPHORE = 0x21528


def _guard(ok, detail):
    if not ok: raise Trap('Unsupported OT208 registered initial receive context: ' + detail)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _fields(row, expected):
    return type(row) is dict and all(type(row.get(k)) is type(v) and row[k] == v for k, v in expected.items())


def _hash(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _registered_frame_site(words):
    if (words[1], words[16], words[17]) == (0x33, 0x081D430B, 0x080F9172):
        return True
    # The other cold path is interrupted immediately after acquiring FDM_P.
    return ((words[1], words[16], words[17]) == (0x60000033, 0x400050B9, 0x400050C2)
            and words[2] == words[7] == 0 and words[6] == FDM_SEMAPHORE)


def request_source(state, *, task_address=None):
    """Select only this registered task and actual ordinary first-four records."""
    if task_address != TASK: return None
    _guard(type(task_address) is int, 'untyped current task')
    records = state.get('requests') if type(state) is dict else None
    first = records[0] if type(records) is list and records else None
    if type(first) is not dict or 'logical_serial' not in first or 'native_job' not in first:
        return None  # Historical original schemas retain their original guards.
    if type(first.get('bpi_prefix_proof')) is dict and 'initial_setup_data_writes' in first['bpi_prefix_proof']:
        return None  # Never reinterpret the separate genuine persisted-cold proof.
    _guard(_fields(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
        pending=True, sequence_pending=False, job_batches_enabled=True, native_request_limit=2740))
        and type(state.get('request_count')) is int and 4 <= state['request_count'] <= 2740
        and len(records) == state['request_count']
        and type(state.get('pending_request_count')) is int and state['pending_request_count'] == len(records),
        'all original pending native requests and finite identified-job ownership are required')
    for slot, row in enumerate(records[:4]):
        _guard(_fields(row, dict(sequence=slot + 1, logical_serial=slot + 1, batch=1,
            slot=slot, queue_ring_index=slot, address=0x5000008A + 4 * slot, width=2, command=3,
            pc=0x080EE04E, queue_producer=4, queue_consumer=slot + 1))
            and 'bpi_prefix_proof' not in row and _hash(row.get('queue_record_sha256'))
            and _hash(row.get('native_frame_sha256'))
            and _fields(row.get('native_job'), dict(address=0x444CC, issued=4, consumed=0,
                issue_limit=548, issue_index=4, consume_index=0, pending_job_producer=4,
                pending_job_consumer=0, result_fifo_producer=0, result_fifo_consumer=0)),
            'ordinary first-four request/source job proof was lost or replaced')
        for key in ('bsi_data_words', 'bpi_data_words'):
            words = row.get(key)
            _guard(type(words) is dict and len(words) == 5
                and all(type(a) is int and type(v) is int and 0 <= v <= 0xFFFFFFFF for a, v in words.items()),
                'actual five-store BSI/BPI programming history is missing')
    return dict(context_kind=TAG, request_digest=digest(records[:4]))


def _code(owner, windows):
    for target, source, size in windows:
        offset = source - 0x08000000
        _guard(owner._ordinary(target, size) == owner._image[offset:offset + size],
               'native receive/high-register inheritance/dispatcher code changed')


def callback_context(owner, sp, source):
    _guard(type(source) is dict and set(source) == SOURCE_KEYS and source.get('context_kind') == TAG
        and _hash(source.get('request_digest')) and type(sp) is int and sp == FRAME_SP,
        'the separate registered-task source or immediate callback frame changed')
    producer, consumer = owner._u32(0xB9E3C), owner._u32(0xB9E40)
    _guard(0 <= consumer <= producer <= 0xFFFFFFFF and producer - consumer == 3,
           'the actual native callback FIFO must retain exactly three further entries')
    consumed = FIFO_BASE + 8 * ((consumer - 1) & 15)
    marker = FIFO_BASE + 8 * (consumer & 15)
    delimiter = FIFO_BASE + 8 * ((consumer + 1) & 15)
    deferred = FIFO_BASE + 8 * ((producer - 1) & 15)
    _guard(owner._ordinary(consumed, 8) == struct.pack('<2I', 0x08183581, 6)
        and owner._ordinary(marker, 8) == struct.pack('<2I', 0x08197419, 0)
        and owner._ordinary(delimiter, 8) == bytes(8)
        and owner._ordinary(deferred, 8) == struct.pack('<2I', 0x08183655, 3),
        'consumed arg6, marker, delimiter or separately queued deferred arg3 changed')
    _guard(owner._u32(0x40006594) == TASK
        and owner._ordinary(TASK + 0xC, 10) == struct.pack('<I', 0x5441534B) + b'NVRAM\0'
        and owner._u32(TASK + 0x24) == STACK and owner._u32(TASK + 0x30) == STACK_SIZE
        and owner._u32(TASK + 0x5C) == TASK_ENTRY
        and owner._u32(TASK + 0x28) == TASK - 8,
        'the actual registered interrupted NVRAM task/stack/entry changed')
    saved_sp = owner._u32(TASK + 0x2C)
    _guard(type(saved_sp) is int and not saved_sp & 3
        and STACK <= saved_sp < saved_sp + 72 <= STACK + STACK_SIZE,
        'native NVRAM context pointer extends outside its registered stack')
    data = owner._ordinary(saved_sp, 72); words = list(struct.unpack('<18I', data))
    inherited = [owner._regs(n) for n in (8, 9, 11)]
    _guard(words[0] == 1 and _registered_frame_site(words)
        and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in inherited)
        and inherited == [words[7], words[8], words[13]]
        and words[12] == STACK and words[13] == TASK - 8
        and saved_sp + 72 <= words[15] <= STACK + STACK_SIZE
        and owner._ordinary(0x40005414, 8) == struct.pack('<2I', words[7], words[8]),
        'callback R8/R9 must retain saved R5/R6, and R11 its native frame pointer')
    _code(owner, WINDOWS)
    if words[17] == 0x400050C2:
        _guard(owner._ordinary(FDM_SEMAPHORE + 0x0C, 10) == struct.pack('<I', 0x53454D41) + b'FDM_P\0'
            and owner._u32(FDM_SEMAPHORE + 0x18) == words[2],
            'native FDM_P semaphore ID or acquired count changed')
        _code(owner, (SEMAPHORE_WINDOW,))
    candidate = dict(source, frame_sp=sp, fifo_producer=producer, fifo_consumer=consumer,
        consumed_callback=consumed, marker_callback=marker, deferred_callback=deferred,
        interrupted_task=TASK, task_stack_base=STACK, task_stack_size=STACK_SIZE, task_entry=TASK_ENTRY,
        task_saved_sp=saved_sp, task_saved_words=words, task_saved_frame_sha256=sha256(data).hexdigest(),
        callee_saved_registers=inherited, saved_register_sources=[saved_sp + n for n in (0x1C, 0x20, 0x34)])
    retained = owner._cold_context
    if retained is not None:
        _guard(type(retained) is dict and all(type(retained.get(k)) is type(v) and retained[k] == v
            for k, v in candidate.items()), 'the first word\'s actual caller/FIFO/task source changed')
    return candidate


def timing_context(owner, timing, candidate):
    _guard(type(timing) is dict, 'TDMA snapshot is missing')
    events = timing.get('timed_events') if type(timing) is dict else None
    total = events.get('total_qbits') if type(events) is dict else None
    tick, counter = timing.get('last_instruction'), timing.get('counter')
    validation = events.get('validation_count') if type(events) is dict else None
    _guard(type(total) is int and total >= 0 and type(tick) is int and tick >= 0
        and total == tick // 32 and type(counter) is int and total % 5000 == counter
        and 3382 <= counter < 4941 and type(validation) is int and validation == total // 5000 + 1,
        'first inputs must stay in the actual post-CTIRQ/pre-validation frame')
    request = events.get('dsp_interrupt_request')
    _guard(_fields(request, dict(enabled=True, asserted=False, pulse_end_qbit=None,
        programmed_position=2, active_position=2))
        and request.get('event_counts') == dict(asserted=2, withdrawn=2),
        'the original real digital request/withdrawal pair is required, not a DSP result')
    frame = total // 5000
    pair = [row for row in events.get('recent', []) if type(row) is dict and row.get('kind') == 'dtirq_timing_request']
    expected = [dict(counter=2, total_qbits=5000 * frame + 2, instruction=32 * (5000 * frame + 2), asserted=True),
                dict(counter=3, total_qbits=5000 * frame + 3, instruction=32 * (5000 * frame + 3), asserted=False)]
    _guard(len(pair) >= 2 and all(_fields(row, values) for row, values in zip(pair[-2:], expected)),
        'the current frame has no actual native DTIRQ request and one-qbit withdrawal')
    if owner._clock is not None:
        _guard(owner._clock() == tick and type(owner._clock()) is int, 'device clock and actual TDMA epoch differ')
    retained = owner._cold_context
    if retained is not None:
        _guard(retained.get('tdma_frame') == frame and retained.get('validation_count') == validation,
               'a later frame cannot reconstruct first-pass test credit')
    if owner._first_tick is not None:
        _guard(owner._first_tick // 32 // 5000 == frame, 'finite nine-word pass crossed its actual first frame')
    return dict(candidate, tdma_frame=frame, validation_count=validation), tick


def _shape(context):
    _guard(type(context) is dict and set(context) == CONTEXT_KEYS and context.get('context_kind') == TAG
        and _hash(context.get('request_digest')) and _hash(context.get('task_saved_frame_sha256')),
        'registered-task tagged context is incomplete')
    constants = dict(frame_sp=FRAME_SP, interrupted_task=TASK, task_stack_base=STACK,
        task_stack_size=STACK_SIZE, task_entry=TASK_ENTRY)
    _guard(_fields(context, constants) and all(type(context.get(k)) is int and 0 <= context[k] <= 0xFFFFFFFF
        for k in ('fifo_producer', 'fifo_consumer', 'consumed_callback', 'marker_callback', 'deferred_callback',
                  'task_saved_sp', 'tdma_frame', 'validation_count'))
        and context['fifo_producer'] - context['fifo_consumer'] == 3
        and context['consumed_callback'] == FIFO_BASE + 8 * ((context['fifo_consumer'] - 1) & 15)
        and context['marker_callback'] == FIFO_BASE + 8 * (context['fifo_consumer'] & 15)
        and context['deferred_callback'] == FIFO_BASE + 8 * ((context['fifo_producer'] - 1) & 15)
        and context['validation_count'] == context['tdma_frame'] + 1,
        'retained callback slots, registered task or timing source changed')
    saved_sp, words = context['task_saved_sp'], context['task_saved_words']
    _guard(type(words) is list and len(words) == 18 and all(type(v) is int and 0 <= v <= 0xFFFFFFFF for v in words)
        and words[0] == 1 and _registered_frame_site(words) and words[12] == STACK and words[13] == TASK - 8
        and STACK <= saved_sp < saved_sp + 72 <= words[15] <= STACK + STACK_SIZE
        and context['task_saved_frame_sha256'] == sha256(struct.pack('<18I', *words)).hexdigest()
        and context['saved_register_sources'] == [saved_sp + n for n in (0x1C, 0x20, 0x34)]
        and context['callee_saved_registers'] == [words[7], words[8], words[13]],
        'retained saved-register inheritance or native task frame changed')


def validate_retained(owner):
    context = owner._cold_context
    _shape(context)
    _guard(type(owner._next) is int and 1 <= owner._next <= 9
        and owner._sp == context['frame_sp'] and owner._request_digest == context['request_digest']
        and type(owner._first_tick) is int and type(owner._last_tick) is int
        and owner._first_tick <= owner._last_tick
        and owner._first_tick // 32 // 5000 == owner._last_tick // 32 // 5000 == context['tdma_frame']
        and all(3382 <= (tick // 32) % 5000 < 4941 for tick in (owner._first_tick, owner._last_tick)),
        'registered-task context lost its real first word/frame history')
    source = request_source(owner._request(), task_address=TASK)
    _guard(source is not None and all(context[k] == value for k, value in source.items()),
           'registered-task input detached from the actual original four pending requests')


def initial_descriptor(initial, state):
    context = initial.get('native_cold_receive_context') if type(initial) is dict else None
    _shape(context)
    source = request_source(state, task_address=TASK)
    _guard(source is not None and all(context.get(k) == v for k, v in source.items())
        and initial.get('issued_test_words') == 9 and type(initial.get('issued_test_words')) is int
        and initial.get('pending_request_digest') == context['request_digest']
        and type(initial.get('first_device_tick')) is int and type(initial.get('last_device_tick')) is int
        and initial['first_device_tick'] <= initial['last_device_tick']
        and initial['first_device_tick'] // 32 // 5000 == initial['last_device_tick'] // 32 // 5000 == context['tdma_frame'],
        'later provider cannot manufacture the completed registered-task initial pass')
    return deepcopy(context)


def deferred_callback_context(owner, context):
    from .receive_registered_task_deferred import callback_context as verify_deferred
    return verify_deferred(owner, context)


def snapshot(context):
    _shape(context)
    return deepcopy(context)
