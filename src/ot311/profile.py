"""Overrideable OT-311 bring-up profile. Unknown keys are rejected."""
from dataclasses import asdict, dataclass, fields
import json
from pathlib import Path


@dataclass(frozen=True)
class OT311Profile:
    machine: str = 'alcatel-ot311'
    backend: str = 'TI925T'
    image_base: int = 0x03C00000
    reset_cpsr: int = 0xD3
    quantum: int = 10000
    reset_cause: int = 1
    cold_memory_flags: int = 0
    board_status: int = 0
    high_window_hle: bool = True
    mode: str = 'strict'

    def __post_init__(self):
        if self.machine != 'alcatel-ot311':
            raise ValueError('An OT311 profile must select alcatel-ot311')
        if self.backend not in ('TI925T', 'ARM926'):
            raise ValueError('OT311 backend must be TI925T or ARM926')
        if type(self.image_base) is not int or self.image_base != 0x03C00000:
            raise ValueError('OT311 image_base is the confirmed 0x03C00000 code window')
        if type(self.reset_cpsr) is not int or not 0 <= self.reset_cpsr <= 0xFFFFFFFF:
            raise ValueError('OT311 reset_cpsr must be a 32-bit value')
        if type(self.quantum) is not int or self.quantum <= 0:
            raise ValueError('OT311 quantum must be a positive instruction count')
        if type(self.reset_cause) is not int or not 0 <= self.reset_cause <= 0xFFFF:
            raise ValueError('OT311 reset_cause must be a halfword')
        if type(self.cold_memory_flags) is not int or not 0 <= self.cold_memory_flags <= 0xFFFFFFFF:
            raise ValueError('OT311 cold_memory_flags must be a word')
        if type(self.board_status) is not int or not 0 <= self.board_status <= 0xFFFF:
            raise ValueError('OT311 board_status must be a halfword')
        if type(self.high_window_hle) is not bool:
            raise ValueError('OT311 high_window_hle must be boolean')
        if self.mode not in ('strict', 'ui-first'):
            raise ValueError('OT311 mode must be strict or ui-first')

    def snapshot(self):
        return asdict(self)


def load_profile(path=None, overrides=()):
    values = {}
    if path:
        path = Path(path)
        if path.suffix.lower() == '.toml':
            import tomllib
            values = tomllib.loads(path.read_text(encoding='utf8'))
        else:
            values = json.loads(path.read_text(encoding='utf8'))
        if not isinstance(values, dict):
            raise ValueError('OT311 profile must be an object')
    allowed = {field.name for field in fields(OT311Profile)}
    for assignment in overrides:
        key, separator, value = assignment.partition('=')
        if not separator:
            raise ValueError('profile overrides require key=value')
        try:
            value = json.loads(value)
        except ValueError:
            try:
                value = int(value, 0)
            except ValueError:
                pass
        values[key] = value
    unknown = set(values) - allowed
    if unknown:
        raise ValueError(f'Unknown OT311 settings: {", ".join(sorted(unknown))}')
    return OT311Profile(**values)
