"""Fresh native scan of active queued25 records, with Python fallback.

Only the immutable schema and function identities are reused. Every scalar,
program, grid bound and cross-record relation is read again on every call.
Disabled, foreign and out-of-range inputs retain Python's
original validation and diagnostic ordering.
"""
from . import queued_timer as q, source1_geometry as geometry, time_grid
from .frame_clock import Source1PeriodicClock
from . import frame_clock
from .profile import OT756Profile
from .clock_history import get_validator
from .machine import OT756Machine

_METHODS = (q.QueuedTimerCounter._scalar_record, q.QueuedTimerCounter._program,
            q.geometry_keys, q.frame_sp, q.fields, q.frames_since, q.ticks_for_frame,
            geometry.fields, geometry.frame_sp, Source1PeriodicClock._frame_sp,
            time_grid.corrected)
_RECORD_KEYS = tuple(sorted(q._ACTIVE_WRITE_FIELDS - {'operation', 'program'}))
_PROGRAM_KEYS = tuple(sorted(q.PROGRAM_KEYS))
_NATIVE_KEYS = (
    ('sequence', 'write_sequence', 'generation', 'tcb', 'sp', 'first_ticks',
     'first_epoch', 'retired_ticks', 'retired_epoch', 'low', 'high'),
    ('generation', 'loaded', 'prior_delta', 'commit_frame', 'commit_ticks',
     'commit_epoch', 'duration_frames', 'due_frame', 'due_ticks', 'arm_ticks',
     'arm_epoch', 'node', 'handle', 'tcb', 'sp', 'source1_generation'),
    ('operation', 'program', 'sampled_frame', 'sampled_word', 'irq_depth'))


def accepts(counter, clock):
    validator = get_validator()
    scan = getattr(validator, 'queued_history', None)
    if scan is None:
        return False
    if (type(counter) is not q.QueuedTimerCounter or type(clock) is not Source1PeriodicClock
            or type(clock.machine) is not OT756Machine
            or OT756Machine.__getattribute__ is not object.__getattribute__
            or type(clock.machine.profile) is not OT756Profile
            or q.QueuedTimerCounter.__getattribute__ is not object.__getattribute__
            or Source1PeriodicClock.__getattribute__ is not object.__getattribute__
            or OT756Profile.__getattribute__ is not object.__getattribute__
            or any('profile' in vars(cls) for cls in OT756Machine.__mro__)
            or type(vars(OT756Profile).get('virtual_frame_timebase')) is not str
            or any(actual is not expected for actual, expected in zip((
                getattr(counter._scalar_record, '__func__', None),
                getattr(counter._program, '__func__', None), q.geometry_keys, q.frame_sp,
                q.fields, q.frames_since, q.ticks_for_frame, geometry.fields,
                geometry.frame_sp, getattr(clock._frame_sp, '__func__', None),
                time_grid.corrected), _METHODS))
            or q.SP != 0x3C2D0 or q.MAX_LOADED != 0x1FFFFFF
            or frame_clock.Source1PeriodicClock is not Source1PeriodicClock
            or (frame_clock.HANDLER_SP, frame_clock.IRQ_WORKSPACE_LOW,
                frame_clock.DISPATCH_R8) != (0x3C2E8, 0x3BEFC, 0x3C2FC)
            or (q.SLOT_BASE, q.SLOT_END, q.SLOT_SIZE) != (0x58E8, 0x5E48, 0x20)
            or q._ACTIVE_WRITE_FIELDS != frozenset((*_RECORD_KEYS, 'operation', 'program'))
            or q._ACTIVE_READ_FIELDS != q._ACTIVE_WRITE_FIELDS | {'sampled_frame', 'sampled_word'}
            or q._ACTIVE_WRITE_INTEGERS != _RECORD_KEYS
            or q._ACTIVE_READ_INTEGERS != tuple(sorted((*_RECORD_KEYS, 'sampled_frame', 'sampled_word')))
            or q.PROGRAM_KEYS != frozenset(_PROGRAM_KEYS)
            or (time_grid.COUNTER_NUMERATOR, time_grid.COUNTER_DENOMINATOR,
                time_grid.LEGACY, time_grid.COUNTER) != (49152, 325, 'legacy1024', 'counter32768')
            or any(type(getattr(time_grid, name)) is not kind for name, kind in (
                ('COUNTER_NUMERATOR', int), ('COUNTER_DENOMINATOR', int), ('LEGACY', str), ('COUNTER', str)))):
        return False
    # _structure has already checked the exact arm and clock scalar owners.
    corrected = time_grid.corrected(clock.machine.profile)
    context = (counter.writes, counter.reads, clock.generation, clock.last_ticks,
               clock.last_epoch, clock.arm['ticks'], clock.arm['epoch'],
               49152 if corrected else 1024, 325 if corrected else 1)
    return scan(tuple(counter.history), context, _NATIVE_KEYS) == 1
