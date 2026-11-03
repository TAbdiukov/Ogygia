from pathlib import Path
import json
from collections import deque, Counter
from dataclasses import dataclass

from .errors import Trap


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
            print(f"[{category}] {event} {json.dumps(fields)}", flush=True)

    def close(self):
        self.file.close()
