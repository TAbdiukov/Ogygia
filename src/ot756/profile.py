"""Strict OT-756 policies; instruction budgets are not physical clock rates."""
from dataclasses import asdict, dataclass, fields
import json
from pathlib import Path


@dataclass(frozen=True)
class OT756Profile:
    machine: str = 'alcatel-ot756'
    quantum: int = 1000
    virtual_reset_remap: bool = True
    startup_latch: int = 0
    reset_cause: int = 1
    counter_ticks_per_opportunity: int = 1

    def __post_init__(self):
        if self.machine != 'alcatel-ot756':
            raise ValueError('OT756 profile must select alcatel-ot756')
        if type(self.quantum) is not int or not 1 <= self.quantum <= 1000000:
            raise ValueError('OT756 quantum must be 1..1000000 instructions')
        if type(self.virtual_reset_remap) is not bool:
            raise ValueError('OT756 virtual_reset_remap must be boolean')
        if type(self.startup_latch) is not int or self.startup_latch not in (0, 0x10):
            raise ValueError('OT756 startup_latch virtual policy must be 0 or 0x10')
        if type(self.reset_cause) is not int or self.reset_cause not in (0, 1):
            raise ValueError('OT756 reset_cause virtual policy must be 0 or 1')
        if type(self.counter_ticks_per_opportunity) is not int or not 1 <= self.counter_ticks_per_opportunity <= 0xFFFF:
            raise ValueError('OT756 counter_ticks_per_opportunity must be 1..65535 virtual raw ticks')

    def snapshot(self):
        return asdict(self)


def load_profile(path=None, **overrides):
    values = {} if path is None else json.loads(Path(path).read_text(encoding='utf8'))
    allowed = {field.name for field in fields(OT756Profile)}
    if not isinstance(values, dict) or set(values) - allowed:
        raise ValueError('Unknown OT756 profile settings')
    values.update({key: value for key, value in overrides.items() if value is not None})
    return OT756Profile(**values)
