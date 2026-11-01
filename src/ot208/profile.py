"""Explicit OT-208 hypotheses and overrideable virtual-board policies."""
from dataclasses import asdict, dataclass, fields
import json
from pathlib import Path


FIRMWARE_SHA256 = '899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0'


@dataclass(frozen=True)
class OT208Profile:
    machine: str = 'alcatel-ot208'
    variant: str = 'original'
    # BLX instructions establish ARMv5+, not the historical silicon revision.
    backend: str = 'ARM926'
    image_base: int = 0x08000000
    entry: int = 0
    reset_cpsr: int = 0xD3
    boot_window_size: int = 0x1000
    ram_base: int = 0x40000000
    ram_size: int = 0x9000
    low_ram_size: int = 0x100000
    quantum: int = 100000
    mode: str = 'strict'
    remap: bool = True
    boot_registers: bool = True
    hardware_code: int = 0x6223
    software_revision: int = 0
    boot_flags: int = 0
    reset_reason: int = 0
    nor_identification: bool = True
    manufacturer_id: int = 0x01
    device_id: int = 0x227E
    memory_controller: bool = True
    clock_setup: bool = True
    seed_completion: bool = True
    seed_low: int = 0x300
    seed_high: int = 0
    assert_bootstrap: bool = True
    board_init: bool = True
    interrupts: bool = True
    startup_config: bool = True
    downloads: bool = True
    gpio: bool = True
    gpio_input0: int = 0
    gpio_input1: int = 0
    lcd: bool = True
    advanced_startup: bool = True
    timers: bool = True
    instructions_per_tick: int = 32
    boot_inputs: bool = True
    power_cause: int = 0
    external_pin_levels: int = 0
    keypad: bool = True
    boot_power: bool = True
    uarts: bool = True
    i2c_setup: bool = True
    rtc_calendar: bool = True
    capture_frames: bool = True
    frame_width: int = 128
    frame_height: int = 128
    coordinate_bias: int = 128
    timestamp: bool = True
    timestamp_divisor: int = 32
    tdma_divisor: int = 32
    bsi_boot_data: int = 0
    bsi_boot_aux: int = 0
    feature_flags: int = 0x8000
    release_boot_power: bool = True
    security_engine: bool = True
    security_replay: str | None = None
    secro_policy: str = 'strict'
    nvram_policy: str = 'strict'
    dsp_policy: str = 'strict'
    analog_revision: int | None = None
    keypad_irq: bool = True
    poll_limit: int = 10000

    def __post_init__(self):
        if self.machine != 'alcatel-ot208':
            raise ValueError('OT-208 profile machine must be alcatel-ot208')
        if self.variant not in ('original', 'alnl1-unlocked'):
            raise ValueError('variant must be original or explicitly selected alnl1-unlocked')
        for name in ('image_base', 'entry', 'reset_cpsr', 'boot_window_size',
                     'ram_base', 'ram_size', 'low_ram_size', 'quantum', 'poll_limit',
                     'hardware_code', 'software_revision', 'boot_flags', 'reset_reason',
                     'manufacturer_id', 'device_id', 'seed_low', 'seed_high', 'gpio_input0', 'gpio_input1', 'instructions_per_tick', 'power_cause', 'external_pin_levels', 'frame_width', 'frame_height', 'coordinate_bias', 'timestamp_divisor', 'tdma_divisor', 'bsi_boot_data', 'bsi_boot_aux', 'feature_flags'):
            value = getattr(self, name)
            if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
                raise ValueError(f'{name} must be an unsigned 32-bit integer')
        if self.variant == 'alnl1-unlocked' and self.ram_size < 0xA000:
            raise ValueError('alnl1-unlocked scatter requires explicit ram_size >= 0xa000')
        if self.backend not in ('ARM926', 'TI925T'):
            raise ValueError('backend must be ARM926 or TI925T')
        if self.mode not in ('strict', 'ui-first'):
            raise ValueError('mode must be strict or ui-first; unknown services always trap')
        if any(type(getattr(self, n)) is not bool for n in ('remap', 'boot_registers', 'nor_identification', 'memory_controller', 'clock_setup', 'seed_completion', 'assert_bootstrap', 'board_init', 'interrupts', 'startup_config', 'downloads', 'gpio', 'lcd', 'advanced_startup', 'timers', 'boot_inputs', 'keypad', 'boot_power', 'uarts', 'i2c_setup', 'rtc_calendar', 'capture_frames', 'timestamp', 'release_boot_power', 'security_engine', 'keypad_irq')):
            raise ValueError('board policy switches must be boolean')
        if self.security_replay is not None and (not isinstance(self.security_replay, str) or not self.security_replay):
            raise ValueError('security_replay must be an external manifest path or null')
        if self.security_replay is not None and (self.mode != 'ui-first' or not self.security_engine):
            raise ValueError('security_replay requires ui-first mode with the Security Engine enabled')
        if self.secro_policy not in ('strict', 'provided-clear'):
            raise ValueError('secro_policy must be strict or explicitly selected provided-clear')
        if self.secro_policy == 'provided-clear' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or not self.security_engine or self.security_replay is not None):
            raise ValueError('provided-clear SECRO requires alnl1-unlocked, ui-first, enabled Security Engine and no replay')
        if self.nvram_policy not in ('strict', 'virtual'):
            raise ValueError('nvram_policy must be strict or explicitly selected virtual')
        if self.nvram_policy == 'virtual' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or self.secro_policy != 'provided-clear'):
            raise ValueError('virtual NVRAM requires alnl1-unlocked, ui-first and provided-clear SECRO')
        if self.dsp_policy not in ('strict', 'boot-peer'):
            raise ValueError('dsp_policy must be strict or explicitly selected boot-peer')
        if self.dsp_policy == 'boot-peer' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or not self.startup_config):
            raise ValueError('DSP boot-peer requires alnl1-unlocked, ui-first and startup configuration')
        if self.analog_revision is not None:
            if type(self.analog_revision) is not int or not 0 <= self.analog_revision <= 0xFFFF:
                raise ValueError('analog_revision must be null or an explicit unsigned halfword')
            if self.variant != 'alnl1-unlocked' or self.mode != 'ui-first' or not self.startup_config:
                raise ValueError('Explicit analog_revision requires alnl1-unlocked, ui-first and startup configuration')
        if any(getattr(self, n) > 0xFFFF for n in ('hardware_code', 'software_revision', 'boot_flags', 'reset_reason', 'manufacturer_id', 'device_id', 'seed_low', 'seed_high', 'gpio_input0', 'gpio_input1', 'power_cause', 'external_pin_levels', 'coordinate_bias', 'feature_flags')):
            raise ValueError('board identity values must be halfwords')
        if self.entry & 3 or self.image_base & 0xFFF or self.ram_base & 0xFFF:
            raise ValueError('entry must be ARM aligned and memory bases page aligned')
        if any(getattr(self, n) <= 0 for n in ('quantum', 'poll_limit', 'ram_size', 'low_ram_size', 'boot_window_size', 'instructions_per_tick', 'frame_width', 'frame_height', 'timestamp_divisor', 'tdma_divisor')):
            raise ValueError('sizes and execution/poll budgets must be positive')
        if self.frame_width * self.frame_height * 2 > 8 * 1024 * 1024:
            raise ValueError('display canvas must fit the supported capture byte bound')
        if self.ram_size & 0xFFF or self.low_ram_size & 0xFFF or self.boot_window_size & 0xFFF:
            raise ValueError('memory sizes must be page aligned')
        if not 0x1000 <= self.boot_window_size < self.low_ram_size <= self.image_base:
            raise ValueError('low RAM must contain the boot window without overlapping the runtime image')
        if self.ram_base + self.ram_size > 0x100000000:
            raise ValueError('RAM must fit the 32-bit address space')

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
            raise ValueError('profile must be an object')
    allowed = {f.name for f in fields(OT208Profile)}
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
        raise ValueError(f'Unknown OT-208 settings: {", ".join(sorted(unknown))}')
    return OT208Profile(**values)
