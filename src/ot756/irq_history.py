"""Fresh scalar deadline18/Source0 scans, with the original Python fallback.

Every retained row, embedded program and live bound is read on each call.
Only immutable grammar and function identities are retained between scans.
No guest memory, elapsed time or successful validation result is cached.
"""
from . import deadline_timer as d, source0_timer as s, frame_clock as f
from . import source1_geometry as geometry, time_grid
from .clock_history import get_validator, Validator
from .machine import OT756Machine
from .profile import OT756Profile

_CLOCK = f.Source1PeriodicClock
_SOURCE0 = s.Source0TimerIRQ
_DEADLINE = d.DeadlineTimerCounter18
_COMMON_METHODS = (_CLOCK._frame_sp, _SOURCE0._frame_sp, geometry.fields,
                   geometry.frame_sp, time_grid.corrected)
_DEADLINE_METHODS = (_DEADLINE._program, _DEADLINE._geometry, _DEADLINE._frame_fields,
                     d.nonnegative_integer_fields, d.frames_since, d.ticks_for_frame)
_SOURCE0_METHODS = (_SOURCE0._int, _SOURCE0._kind_generation, s.frames_since)
_DEADLINE_KEYS = (
    ('sequence', 'generation', 'tcb', 'sp', 'first_ticks', 'first_epoch',
     'retired_ticks', 'retired_epoch', 'low', 'high', 'gate'),
    ('generation', 'loaded', 'absolute_fn', 'native_frame', 'decrement', 'kind',
     'commit_frame', 'commit_ticks', 'commit_epoch', 'due_frame', 'due_ticks',
     'arm_ticks', 'arm_epoch', 'node', 'index', 'tcb', 'sp', 'source1_generation'),
    ('origin', 'program', 'handler_sp', 'irq_depth'))
_SOURCE0_KEYS = (
    ('deadline_generation', 'generation', 'tcb', 'frame_count', 'frame_number',
     'first_ticks', 'first_epoch', 'retired_ticks', 'retired_epoch',
     'status_first', 'status_final'), ('kind', 'handler_sp', 'irq_depth'))
_RECORD = frozenset(_DEADLINE_KEYS[0])
_PROGRAM = frozenset((*_DEADLINE_KEYS[1], 'origin'))
_GEOMETRY = frozenset(('handler_sp', 'irq_depth'))
_RECORD_SCHEMAS = (_RECORD, _RECORD | {'program'}, _RECORD | _GEOMETRY,
                   _RECORD | _GEOMETRY | {'program'}, _RECORD | {'irq_depth'},
                   _RECORD | {'irq_depth', 'program'})
_PROGRAM_SCHEMAS = (_PROGRAM, _PROGRAM | _GEOMETRY, _PROGRAM | {'irq_depth'})
_RECORD_INTEGERS = tuple(sorted(_RECORD))
_PROGRAM_INTEGERS = tuple(sorted(_PROGRAM - {'origin'}))
_SERVICE_FIELDS = frozenset((*_SOURCE0_KEYS[0], 'kind'))
_CLOCK_SCALARS = ('machine', 'generation', 'last_ticks', 'last_epoch', 'arm', 'frames')
_IRQ_SCALARS = ('machine', 'history', 'generation', 'counter_generation',
                'mailbox_generation', 'rx_generation', 'last_ticks', 'last_epoch')


def _schemas(actual, expected):
    return type(actual) is tuple and all(type(keys) is set for keys in actual) and actual == expected


def _plain(cls, fields):
    # A custom descriptor may return a different bound on each original read.
    return not any(key in vars(base) for base in cls.__mro__ for key in fields)


def _grid(machine, clock):
    if (type(machine) is not OT756Machine or type(clock) is not _CLOCK
            or OT756Machine.__getattribute__ is not object.__getattribute__
            or _CLOCK.__getattribute__ is not object.__getattribute__
            or OT756Profile.__getattribute__ is not object.__getattribute__
            or not _plain(_CLOCK, _CLOCK_SCALARS)
            or not _plain(OT756Machine, ('profile', 'board'))
            or clock.machine is not machine or type(machine.profile) is not OT756Profile
            or type(vars(OT756Profile).get('virtual_frame_timebase')) is not str
            or f.Source1PeriodicClock is not _CLOCK or s.Source0TimerIRQ is not _SOURCE0
            or geometry._clock is not f
            or any(actual is not expected for actual, expected in zip((
                getattr(clock._frame_sp, '__func__', None), _SOURCE0._frame_sp,
                geometry.fields, geometry.frame_sp, time_grid.corrected), _COMMON_METHODS))
            or (f.HANDLER_SP, f.IRQ_WORKSPACE_LOW, f.DISPATCH_R8) != (0x3C2E8, 0x3BEFC, 0x3C2FC)
            or (s.HANDLER_SP, s.IRQ_WORKSPACE_LOW, s.DISPATCH) != (0x3C2E8, 0x3BEFC, 0x3C2FC)
            or type(s.GEOMETRY_FIELDS) is not frozenset or s.GEOMETRY_FIELDS != _GEOMETRY
            or (time_grid.COUNTER_NUMERATOR, time_grid.COUNTER_DENOMINATOR,
                time_grid.LEGACY, time_grid.COUNTER) != (49152, 325, 'legacy1024', 'counter32768')
            or any(type(getattr(time_grid, name)) is not kind for name, kind in (
                ('COUNTER_NUMERATOR', int), ('COUNTER_DENOMINATOR', int), ('LEGACY', str), ('COUNTER', str)))):
        return None
    value = machine.profile.virtual_frame_timebase
    if type(value) is not str or value not in ('legacy1024', 'counter32768'):
        # The original row loop decides whether/when this invalid grid raises.
        return None
    return (49152, 325) if value == 'counter32768' else (1024, 1)


def deadline_accepts(counter, clock):
    validator = get_validator()
    if type(validator) is not Validator or validator.deadline_history is None:
        return False
    if (type(counter) is not _DEADLINE or d.DeadlineTimerCounter18 is not _DEADLINE
            or _DEADLINE.__getattribute__ is not object.__getattribute__
            or not _plain(_DEADLINE, ('machine', 'writes', 'history'))
            or any(actual is not expected for actual, expected in zip((
                getattr(counter._program, '__func__', None),
                getattr(counter._geometry, '__func__', None), counter._frame_fields,
                d.nonnegative_integer_fields, d.frames_since, d.ticks_for_frame), _DEADLINE_METHODS))
            or d.frame_sp is not geometry.frame_sp or (d.SP, d.COLLECTOR_SP, d.MODULUS, d.RECORD_BASE)
                != (0x3C2C8, 0x3C2B0, 0x297000, 0x03167C60)
            or type(d.FRAME_KEYS) is not set or d.FRAME_KEYS != _GEOMETRY
            or type(d.RECORD_KEYS) is not set or d.RECORD_KEYS != _RECORD
            or type(d.PROGRAM_KEYS) is not set or d.PROGRAM_KEYS != _PROGRAM
            or not _schemas(d._RECORD_SCHEMAS, _RECORD_SCHEMAS)
            or not _schemas(d._PROGRAM_SCHEMAS, _PROGRAM_SCHEMAS)
            or d._RECORD_INTEGERS != _RECORD_INTEGERS or d._PROGRAM_INTEGERS != _PROGRAM_INTEGERS):
        return False
    grid = _grid(counter.machine, clock)
    if grid is None:
        return False
    # Nested source0 geometry additionally depends on this exact peer method.
    peer = counter.machine.board.source0_timer
    if (type(peer) is not _SOURCE0
            or _SOURCE0.__getattribute__ is not object.__getattribute__
            or not _plain(_SOURCE0, ('machine',)) or peer.machine is not counter.machine
            or getattr(peer._frame_sp, '__func__', None) is not _COMMON_METHODS[1]):
        return False
    context = (counter.writes, clock.generation, clock.last_ticks, clock.last_epoch,
               clock.arm['ticks'], clock.arm['epoch'], *grid)
    return validator.deadline_history(tuple(counter.history), context, _DEADLINE_KEYS) == 1


def source0_accepts(irq):
    validator = get_validator()
    if type(validator) is not Validator or validator.source0_history is None:
        return False
    if (type(irq) is not _SOURCE0 or _SOURCE0.__getattribute__ is not object.__getattribute__
            or not _plain(_SOURCE0, _IRQ_SCALARS)
            or any(actual is not expected for actual, expected in zip((
                irq._int, getattr(irq._kind_generation, '__func__', None),
                s.frames_since), _SOURCE0_METHODS))
            or getattr(irq._frame_sp, '__func__', None) is not _COMMON_METHODS[1]
            or type(s.KINDS) is not tuple or s.KINDS != ('queued25', 'deadline18', 'mailbox-tx', 'mailbox-rx')
            or type(s.STATUS_WORDS) is not dict
            or s.STATUS_WORDS != {'queued25': 8, 'deadline18': 4, 'mailbox-tx': 1, 'mailbox-rx': 2}
            or s.MODULUS != 0x297000 or type(s.HISTORY_FIELDS) is not frozenset
            or s.HISTORY_FIELDS != _SERVICE_FIELDS):
        return False
    clock = irq.machine.board.frame_clock
    grid = _grid(irq.machine, clock)
    if grid is None or type(clock.arm) is not dict:
        return False
    context = (irq.generation, irq.counter_generation, irq.mailbox_generation,
               irq.rx_generation, irq.last_ticks, irq.last_epoch,
               clock.arm.get('ticks'), clock.frames, *grid)
    return validator.source0_history(tuple(irq.history), context, _SOURCE0_KEYS) == 1
