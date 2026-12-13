from pathlib import Path
import json
from collections import deque, Counter
from dataclasses import dataclass

from .errors import Trap


_HEX_FIELDS = {
    'addr', 'address', 'base', 'cpsr', 'entry', 'handler', 'lr', 'payload_offset',
    'pc', 'pointer', 'ptr', 'raw_source', 'registers', 'sp', 'spsr', 'target',
    'task', 'tcb',
}
_HEX_SUFFIXES = ('_addr', '_address', '_base', '_cpsr', '_entry', '_lr',
                 '_pc', '_pointer', '_ptr', '_sp', '_spsr', '_tcb')
_TRACE_ONLY_MILESTONES = (
    'key_event', 'key_received', 'frame_after_key',
    'MILESTONE_FIRST_KEYPAD_IRQ', 'MILESTONE_FIRST_UI_KEY_EVENT',
)


def is_console_milestone(name):
    """Select milestones for live console output and terminal summaries."""
    return name not in _TRACE_ONLY_MILESTONES


def console_run_result(result):
    """Report a diagnostic milestone stop without printing its name."""
    reason, separator, detail = result.partition('; ')
    if is_console_milestone(reason):
        return result
    return 'milestone_reached' + separator + detail


def _console_value(field, value):
    if isinstance(value, dict):
        return {name: _console_value(name, item) for name, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_console_value(field, item) for item in value]
    if type(value) is int and value >= 0 and isinstance(field, str):
        if field == 'mode':
            return f'{value:#04x}'
        if field in _HEX_FIELDS or field.endswith(_HEX_SUFFIXES):
            return f'{value:#010x}'
    return value


def print_trace_event(category, event, fields):
    """Format a console event without changing its structured trace fields."""
    if (event == 'milestone' and fields.get('passed') is True
            and not is_console_milestone(fields.get('name'))):
        return
    print(f"[{category}] {event} {json.dumps(_console_value(None, fields))}", flush=True)


@dataclass(frozen=True)
class _StructuredCounterField:
    kind: str
    data: str


def _counter_field(value):
    try:
        hash(value)
    except TypeError:
        return _StructuredCounterField(type(value).__module__ + '.' + type(value).__qualname__,
            json.dumps(value, sort_keys=True, separators=(',', ':')))
    return value


class Trace:
    # Events only record diagnostics; they never mutate guest/device state.
    # Native producers may journal them until the next Python observation.
    # Custom trace classes must explicitly declare their own contract rather
    # than inheriting this promise accidentally.
    deferred_events = True

    def __init__(self, directory, categories=None):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.file = (self.directory / "trace.jsonl").open("w", encoding="utf8")
        self.recent = deque(maxlen=64)
        self.seq = 0
        self.counts = Counter()
        self.suppressed = Counter()
        self.categories = set(categories.split(",")) if categories else None
        self.on_lcd_frame = None

    def __call__(self, category, event, **fields):
        self.seq += 1
        row = dict(seq=self.seq, category=category, event=event, **fields)
        self.recent.append(row)
        key=(category,event,*(_counter_field(fields.get(name)) for name in ("target","address","task")))
        self.counts[key]+=1
        allowed=self.counts[key]<=100 or self.counts[key]%10000==0 or category in {"assertion","bootstrap","poll","lcd","key"}
        if not allowed: self.suppressed[str(key)]+=1
        if allowed and (self.categories is None or category in self.categories or category in {"assertion", "bootstrap", "poll"}):
            self.file.write(json.dumps(row, sort_keys=True) + "\n")
        if category in {"assertion", "bootstrap", "poll"} or event in {"trap", "milestone", "create_task"}:
            print_trace_event(category, event, fields)
        if category == "lcd" and event == "frame" and self.on_lcd_frame is not None:
            self.on_lcd_frame(fields)

    def close(self):
        self.file.close()
