"""Strict OT-756 policies; instruction budgets are not physical clock rates."""
from dataclasses import asdict, dataclass, fields
import json
from pathlib import Path
from types import MappingProxyType


@dataclass(frozen=True)
class OT756Profile:
    machine: str = 'alcatel-ot756'
    quantum: int = 1000
    virtual_reset_remap: bool = True
    rom_library_hle: bool = True
    virtual_revision_id: int | None = 0x20C3
    hold_startup_contact: bool = False
    startup_latch: int = 0
    virtual_boot_accessory: str | None = None
    reset_cause: int = 1
    counter_ticks_per_opportunity: int = 1
    virtual_startup_sample: bool = True
    virtual_periodic_clock: bool = False
    virtual_property_word: int | None = None
    virtual_property_pair: int | None = None
    virtual_nor_property: str | None = None
    virtual_task_query_status: int | None = None
    virtual_dsp_mailbox: bool = False
    virtual_external_port: bool = False
    virtual_full_battery: bool = True
    virtual_voltage_adc: int | None = None
    virtual_uart_clock_multiplier: int = 1
    virtual_frame_timebase: str = 'legacy1024'
    virtual_sound: bool = True  # Best-effort processor/host synthesis; payloads remain authoritative.
    virtual_epoch_policy: str = 'legacy-yields'
    fast_nor: bool = False
    large_java_heap: bool = False
    large_openwave_heap: bool = False

    def __post_init__(self):
        from .time_grid import corrected
        corrected(self)
        if type(self.fast_nor) is not bool:
            raise ValueError('OT756 fast_nor must be an exact boolean')
        if type(self.large_java_heap) is not bool:
            raise ValueError('OT756 large_java_heap must be an exact boolean')
        if type(self.large_openwave_heap) is not bool:
            raise ValueError('OT756 large_openwave_heap must be an exact boolean')
        if (type(self.virtual_epoch_policy) is not str
                or self.virtual_epoch_policy not in ('legacy-yields', 'instruction-budget')):
            raise ValueError('OT756 epoch policy requires legacy-yields or instruction-budget')
        if type(self.virtual_sound) is not bool:
            raise ValueError('OT756 virtual_sound must be an exact boolean')
        if type(self.virtual_full_battery) is not bool:
            raise ValueError('OT756 virtual_full_battery must be boolean')
        if self.virtual_voltage_adc is not None and (
                type(self.virtual_voltage_adc) is not int or not 0 <= self.virtual_voltage_adc <= 1023):
            raise ValueError('OT756 virtual_voltage_adc must be null or an exact 10-bit integer')
        if (type(self.virtual_uart_clock_multiplier) is not int
                or not 1 <= self.virtual_uart_clock_multiplier <= 64):
            raise ValueError('OT756 virtual_uart_clock_multiplier must be an exact integer 1..64')
        if type(self.virtual_external_port) is not bool:
            raise ValueError('OT756 virtual_external_port must be boolean')
        if type(self.virtual_dsp_mailbox) is not bool:
            raise ValueError('OT756 virtual_dsp_mailbox must be boolean')
        if self.virtual_task_query_status is not None and (
                type(self.virtual_task_query_status) is not int
                or self.virtual_task_query_status not in (0, 0x40, 0x80, 0xC0)):
            raise ValueError('OT756 virtual_task_query_status must be null or exactly 0, 0x40, 0x80 or 0xC0')
        if self.virtual_nor_property is not None and (
                type(self.virtual_nor_property) is not str
                or len(self.virtual_nor_property) != 16
                or any(c not in '0123456789abcdefABCDEF' for c in self.virtual_nor_property)):
            raise ValueError('OT756 virtual_nor_property must be null or exactly eight hex-encoded bytes')
        if self.virtual_property_pair is not None and (
                type(self.virtual_property_pair) is not int
                or not 0 <= self.virtual_property_pair <= 0xFFFFFFFF):
            raise ValueError('OT756 virtual_property_pair must be null or an exact 32-bit integer')
        if self.virtual_property_word is not None and (
                type(self.virtual_property_word) is not int
                or not 0 <= self.virtual_property_word <= 0xFFFF):
            raise ValueError('OT756 virtual_property_word must be null or an exact 16-bit integer')
        if type(self.virtual_periodic_clock) is not bool:
            raise ValueError('OT756 virtual_periodic_clock must be boolean')
        if type(self.virtual_startup_sample) is not bool:
            raise ValueError('OT756 virtual_startup_sample must be boolean')
        if self.machine != 'alcatel-ot756':
            raise ValueError('OT756 profile must select alcatel-ot756')
        if type(self.quantum) is not int or not 1 <= self.quantum <= 1000000:
            raise ValueError('OT756 quantum must be 1..1000000 instructions')
        if type(self.virtual_reset_remap) is not bool:
            raise ValueError('OT756 virtual_reset_remap must be boolean')
        if type(self.rom_library_hle) is not bool:
            raise ValueError('OT756 rom_library_hle must be boolean')
        if self.virtual_revision_id is not None and (
                type(self.virtual_revision_id) is not int or self.virtual_revision_id not in (0x1043, 0x20C3)):
            raise ValueError('OT756 virtual_revision_id must be null, 0x1043 or 0x20C3')
        if type(self.hold_startup_contact) is not bool:
            raise ValueError('OT756 hold_startup_contact must be boolean')
        if type(self.startup_latch) is not int or self.startup_latch not in (0, 8, 0x10):
            raise ValueError('OT756 startup_latch virtual policy must be 0, 8 (RTC alarm) or 0x10')
        if self.virtual_boot_accessory is not None and (
                type(self.virtual_boot_accessory) is not str
                or self.virtual_boot_accessory not in ('diagnostic-uart0', 'diagnostic-uart1')):
            raise ValueError('OT756 virtual_boot_accessory must be null, diagnostic-uart0 or diagnostic-uart1')
        if type(self.reset_cause) is not int or self.reset_cause not in (0, 1):
            raise ValueError('OT756 reset_cause virtual policy must be 0 or 1')
        if type(self.counter_ticks_per_opportunity) is not int or not 1 <= self.counter_ticks_per_opportunity <= 0xFFFF:
            raise ValueError('OT756 counter_ticks_per_opportunity must be 1..65535 virtual raw ticks')

    def snapshot(self):
        result = asdict(self)
        if not self.fast_nor:
            del result['fast_nor']  # Preserve the existing stock save-state identity.
        if not self.large_java_heap:
            del result['large_java_heap']
        if not self.large_openwave_heap:
            del result['large_openwave_heap']
        # This omitted default preserves every existing legacy identity exactly.
        # A corrected grid is explicit and cannot retime a loaded legacy state.
        if self.virtual_frame_timebase == 'legacy1024':
            del result['virtual_frame_timebase']
        if self.virtual_sound:
            del result['virtual_sound']  # Keep historical profile hashes; state adds its own sound policy.
        if self.virtual_epoch_policy == 'legacy-yields':
            del result['virtual_epoch_policy']
        if self.virtual_boot_accessory is None:
            del result['virtual_boot_accessory']  # Preserve prior default/archive profile identity.
        if self.virtual_voltage_adc is None:
            del result['virtual_voltage_adc']  # Retain both preceding battery-policy identities.
        if self.virtual_uart_clock_multiplier == 1:
            del result['virtual_uart_clock_multiplier']  # Keep the preceding wire timing identity.
        return result


def load_profile(path=None, **overrides):
    values = {} if path is None else json.loads(Path(path).read_text(encoding='utf8'))
    allowed = {field.name for field in fields(OT756Profile)}
    if not isinstance(values, dict) or set(values) - allowed:
        raise ValueError('Unknown OT756 profile settings')
    values.update({key: value for key, value in overrides.items() if value is not None})
    return OT756Profile(**values)


# Complete virtual startup inputs used by the native reset-to-Home profile.
# These are model-owned compatibility policies, not physical board calibration.
# Diagnostic constructors/load_profile and archived profile values stay exact.
RUNTIME_DEFAULTS = MappingProxyType({
    'machine': 'alcatel-ot756',
    'quantum': 2000,
    'virtual_frame_timebase': 'counter32768',
    'virtual_epoch_policy': 'instruction-budget',
    'virtual_reset_remap': True,
    'rom_library_hle': True,
    'virtual_revision_id': 0x20C3,
    'hold_startup_contact': True,
    'startup_latch': 0x10,
    'reset_cause': 1,
    'counter_ticks_per_opportunity': 4,
    'virtual_startup_sample': True,
    'virtual_periodic_clock': True,
    'virtual_property_word': 0x0A04,
    'virtual_property_pair': 270472716,
    'virtual_nor_property': '9a09570600000071',
    'virtual_task_query_status': 0,
    'virtual_dsp_mailbox': True,
    'virtual_external_port': True,
    'virtual_full_battery': True,
    'fast_nor': True,
})


def load_runtime_profile(path=None, **overrides):
    """Merge CLI startup defaults, explicit JSON, then supplied overrides.

    JSON false/null values remain explicit. As in load_profile, a None keyword
    means no CLI override. SIM presence is a separate constructor argument.
    """
    values = dict(RUNTIME_DEFAULTS)
    if path is not None:
        supplied = json.loads(Path(path).read_text(encoding='utf8'))
        allowed = {field.name for field in fields(OT756Profile)}
        if not isinstance(supplied, dict) or set(supplied) - allowed:
            raise ValueError('Unknown OT756 profile settings')
        values.update(supplied)
    values.update({key: value for key, value in overrides.items() if value is not None})
    return OT756Profile(**values)
