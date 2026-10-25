"""Small OT-715 bring-up profile, independent of LG configuration/ABIs."""
from dataclasses import dataclass, asdict, fields
import json
from pathlib import Path
from phoneemu.sim_card import DEFAULT_OPERATOR_NAME


@dataclass(frozen=True)
class OT715Profile:
    machine: str = 'alcatel-ot715'
    quantum: int = 1000
    # Compatibility instruction allowance, not oscillator Hz. Half the former
    # allowance matches the observed boot stages while retaining native input
    # admission; smaller tested rates can starve the main-loop key epoch.
    cpu_work_scale: str | int = '1/2'
    cpu_slice_divisor: int = 1
    ticks_per_quantum: int = 1
    frame_interval: int = 32
    free_counter_ratio: str | int = '6144/325'
    # Independent timer0 compatibility domain; physical source is still unknown.
    timer0_board_clock: bool = True
    # Experimental NOR lifecycle; its physical latency remains uncalibrated.
    nor_deadline_clock: bool = False
    # Diagnostic HLE declines unsupported sound before native DSP ownership.
    sound_diagnostics: bool = True
    reset_cause: int = 1
    cold_memory_flags: int = 0
    clock_control_reset: int = 0
    scale: str | int = 'auto'
    flash_sector_size: int | None = None
    # None selects the evidenced filesystem partition in compatibility mode;
    # an explicit empty list/tuple keeps all NOR protected.
    flash_writable_ranges: tuple | None = None
    factory_resource_fallback: bool = True
    auto_power_on: bool = True
    sim_inserted: bool = False
    sim_operator_name: str = DEFAULT_OPERATOR_NAME
    # Optional virtual wired accessory; original detector, UART and AT run.
    serial_cable: bool = False
    # Opt-in visible chooser entry for the existing native Cyberpoint game.
    enable_cyberpoint: bool = False

    def __post_init__(self):
        from .timers import Timers
        from .clock import VirtualClock
        VirtualClock(work_scale=self.cpu_work_scale, slice_divisor=self.cpu_slice_divisor)
        # Reuse the device's rate validation; this does not advance guest time.
        Timers(free_counter_ratio=self.free_counter_ratio,
               timer0_board_clock=self.timer0_board_clock)
        if self.machine != 'alcatel-ot715':
            raise ValueError('An OT715 profile must select alcatel-ot715')
        if type(self.sound_diagnostics) is not bool:
            raise ValueError('OT715 sound_diagnostics must be a boolean')
        if type(self.nor_deadline_clock) is not bool:
            raise ValueError('OT715 nor_deadline_clock must be a boolean')
        if type(self.factory_resource_fallback) is not bool:
            raise ValueError('OT715 factory_resource_fallback must be a boolean')
        if type(self.auto_power_on) is not bool:
            raise ValueError('OT715 auto_power_on must be a boolean')
        if type(self.sim_inserted) is not bool:
            raise ValueError('OT715 sim_inserted must be a boolean')
        if type(self.serial_cable) is not bool:
            raise ValueError('OT715 serial_cable must be a boolean')
        if type(self.enable_cyberpoint) is not bool:
            raise ValueError('OT715 enable_cyberpoint must be a boolean')
        if self.serial_cable and not self.factory_resource_fallback:
            raise ValueError('The OT715 virtual serial cable requires factory-resource HLE')
        if (not isinstance(self.sim_operator_name, str) or
                not 1 <= len(self.sim_operator_name) <= 16 or
                any(not 32 <= ord(char) <= 126 or char == '%' for char in self.sim_operator_name)):
            raise ValueError('OT715 sim_operator_name must be 1..16 printable ASCII characters without percent signs')
        if self.sim_inserted and not self.factory_resource_fallback:
            raise ValueError('The OT715 local SIM requires factory-resource HLE; use --no-sim for strict mode')
        for name in ('quantum', 'ticks_per_quantum', 'frame_interval'):
            value = getattr(self, name)
            if type(value) is not int or value <= 0:
                raise ValueError(f'OT715 {name} must be a positive integer')
        if self.scale != 'auto' and (type(self.scale) is not int or not 1 <= self.scale <= 12):
            raise ValueError('OT715 scale must be auto or 1..12')
        if type(self.reset_cause) is not int or not 0 <= self.reset_cause <= 0xFFFF:
            raise ValueError('OT715 reset_cause must be a halfword')
        if type(self.cold_memory_flags) is not int or not 0 <= self.cold_memory_flags <= 0xFFFFFFFF:
            raise ValueError('OT715 cold_memory_flags must be a word')
        if type(self.clock_control_reset) is not int or not 0 <= self.clock_control_reset <= 0xFFFF:
            raise ValueError('OT715 clock_control_reset must be a halfword')
        if self.flash_sector_size is not None and (type(self.flash_sector_size) is not int or
                self.flash_sector_size < 4096 or self.flash_sector_size & (self.flash_sector_size - 1)):
            raise ValueError('OT715 flash_sector_size must be a power of two >= 4096, or null when unknown')
        if self.flash_writable_ranges is None:
            return
        try:
            ranges = tuple(tuple(pair) for pair in self.flash_writable_ranges)
        except TypeError as error:
            raise ValueError('OT715 flash_writable_ranges must contain address pairs') from error
        if any(len(pair) != 2 or any(type(v) is not int for v in pair) or
               not 0x03A00000 <= pair[0] < pair[1] <= 0x04000000 for pair in ranges):
            raise ValueError('OT715 writable ranges must be physical flash start/end pairs')
        object.__setattr__(self, 'flash_writable_ranges', ranges)

    def snapshot(self):
        return asdict(self)


def load_profile(path=None):
    if path is None:
        return OT715Profile()
    value = json.loads(Path(path).read_text(encoding='utf8'))
    names = {field.name for field in fields(OT715Profile)}
    if not isinstance(value, dict) or set(value) - names:
        raise ValueError('OT715 profile must contain only documented OT715 fields')
    return OT715Profile(**value)
