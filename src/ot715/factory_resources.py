"""Default OT-only, image-specific factory data; original resource code runs.

These bytes are provisional board defaults, not recovered calibration. Unknown
fields trap before the native getter can expose their placeholder storage.
"""
from hashlib import sha256
import struct
from types import MappingProxyType
from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from .resources import FLASH_BASE, inspect_directory
from .task_resources import TASK_RESOURCE_FIELDS, TaskResourceGuard
from .watcher_resources import WATCHER_FIELDS, AnalogWatcherGuard
from .analog_requests import ANALOG_REQUEST_FIELDS, AnalogRequestGuard
from .analog_flags import ANALOG_FLAG_FIELDS, AnalogFlagsGuard
from .analog_control import ANALOG_CONTROL_FIELDS, AnalogControlGuard
from .analog_delay import ANALOG_DELAY_FIELDS, AnalogDelayGuard
from .output_resources import OUTPUT_FIELDS, OutputResourceGuard
from .sound_resources import SOUND_FIELDS, SoundResourceGuard
from .tone_resources import TONE_FIELDS, ToneResources
from .sound_feature import SOUND_FEATURE_FIELDS, SoundFeatureGuard
from .sound_cleanup import SoundCleanupGuard
from .dsp_factory_block import DSP_FACTORY_FIELDS, DspFactoryBlockGuard
from .serial_baud import SERIAL_BAUD_FIELDS, SerialBaudGuard
from .detection_resources import DETECTION_FIELDS, DetectionResourceGuard
from .key_sound_resources import KEY_SOUND_FIELDS, KeySoundResourceGuard
from .radio_resources import RADIO_FIELDS, RADIO_METADATA, RadioResourceGuard
from .sim_idle_resources import SIM_IDLE_FIELDS, SimIdleResourceGuard
from .display_timer_resources import DISPLAY_TIMER_FIELDS, DisplayTimerResourceGuard
from .serial_accessory import (CABLE_FIELDS, CABLE_BAUD_FIELDS,
                               SerialAccessoryGuard, SerialCableBaudGuard)

EXPECTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
EXPECTED_SIZE = 0x600000
ERASED_TAIL_BASE, ERASED_RECORD = 0x03FFE000, 0x03FFE014
SYNTHETIC_BASE, SYNTHETIC_SIZE = ERASED_RECORD, 0x2000 - 20
FACTORY_LAYOUT_POLICY = 'ot715-virtual-factory-calibrated-tail-v1'
TAIL_LINK = 0x03BEFF30
COMPILED_ROOT = 0x03C00A14
REDIRECT_PC, GETTER_PC, LENGTH_PC = 0x03C21454, 0x03C215BC, 0x03C21620
RADIO_METADATA_JOIN_PC = 0x03C214CA
RADIO_ORIGINAL_RECORD, RADIO_METADATA_RECORD = 0x03AF3168, 0x03F0C174
HANDLE_TABLE = 0x0308432C
COMPILED_METADATA = {0x10: (0x03F0BFB8, 17), 0x11: (0x03F0BFE8, 112),
                     0x12: (0x03F0C14C, 13), **RADIO_METADATA}
CLOCK_ROW_STRIDE, CLOCK_ROW_COUNT = 22, 2
# Sparse, provisional board mapping. The zero storage between known clients
# is inaccessible through the native consumer guards; it is not class-zero
# policy for unsupplied clients. Clients6/8 require native activation indices5/6.
# VOX client5 is the original stream1 activation index4, narrowly guarded
# below. Class1 extends the existing virtual active-stream policy; the missing
# physical1902 class and its electrical clock values remain unknown.
CLOCK_CLIENT_CLASSES = MappingProxyType({0: 1, 5: 1, 6: 1, 8: 1})
CLOCK_CLIENT_COUNT = len(CLOCK_CLIENT_CLASSES)
CLOCK_CLIENT_DATA = bytes(CLOCK_CLIENT_CLASSES.get(index, 0)
                          for index in range(max(CLOCK_CLIENT_CLASSES) + 1))
CLOCK_ACTIVATION_INDICES = MappingProxyType({5: 4, 6: 5, 8: 6})
CLOCK_VOX_CLIENT_POLICY = 'ot715-vox-stream1-activation4-client5-class1-v1'
CLOCK_ACTIVATION_FLAGS = 0x03094F9F
ACTIVATION_CLOCK_RANGES = (
    (0x03CC193C, 0x03CC1A84, -0x03A00000),
    (0x03CDB66C, 0x03CDB69C, -0x03A00000),
    (0x16CE8, 0x16D0C, 0x507188),
    (0x2F998, 0x2F9B8, 0x507188),
    # Original initialized activation-index map and clear lists.
    (0x030E33A2, 0x030E33AF, 0x53DF72 - 0x030E33A2),
    (0x030E334A, 0x030E335C, 0x53DF1A - 0x030E334A),
)
VOX_ACTION_CALLBACK_RANGES = (
    (0x61FA, 0x6332, 0x507188),
    (0x63F2, 0x6410, 0x507188),
    (0x6480, 0x6484, 0x507188),
    (0x6494, 0x6498, 0x507188),
    (0xCA2C, 0xCB80, 0x507188),
    (0x03CD84C4, 0x03CD861C, -0x03A00000),
)
# Virtual board: preserve the observed reset memory timings and board value13.
# Selector10 is deliberately assigned a sixfold CPU rate by the OT clock
# model. Its physical encoding/frequency are unknown, not recovered data.
CLOCK_ROWS = b''.join(struct.pack('<11H', 13, 0, 0x9F0E, 0x52, 0, 0, 0, 0, 0, selector, 0)
                      for selector in (0, 0x10))
CLOCK_APPLY_PC, CLOCK_CHOOSER_PC = 0x03C02604, 0x03C02548
CLOCK_CLIENT_PCS = (0x03C02482, 0x03C024AA, 0x03C024D2, 0x03C024FA)
CLOCK_STATIC_SELECTOR_PCS = (0x03C01B64, 0x03C01B86)
CLOCK_FIELD_GLOBALS = {0: 0x0307EB58, 2: 0x0307EB54, 3: 0x0307EB5C}
PANEL_RESOURCE_ID = 0x1A00
PANEL_INIT_PC, PANEL_CONFIG_PC = 0x03C1A374, 0x03C1A650
PANEL_CURVE_INIT_PC, PANEL_CURVE_PC = 0x03CF0258, 0x03CF02A2
PANEL_LEVEL_PC, PANEL_OVERRIDE_PC = 0x03C1A7EC, 0x03CF0296
PANEL_ENABLE_PC = 0x03CEFD7C
PANEL_INFO_PCS = (0x03C1AEC8, 0x03FE927A)
PANEL_CONFIG_GLOBAL, PANEL_CURVE_GLOBAL = 0x030005B4, 0x0307DF5C
PANEL_VTABLE = 0x03CF13A8
PANEL_LEVEL_COUNT, PANEL_POINT_COUNT = 1, 1
CALENDAR_SAVE_INTERVAL_MINUTES = 60
STARTUP_KEY_CODE = 0x19
STARTUP_KEY_SCAN_PC = 0x03C0A9DE
RESOURCE_131D_FLAGS = 0
RESOURCE_131D_CACHE, RESOURCE_131D_CONSUMER = 0x03092B42, 0x03C32604
STREAM_INIT_PC, STREAM_CACHE = 0x03C27810, 0x03085150
# Startup-only stream policy. The native allocator/check permits 132 records
# of twelve bytes plus a four-byte header in its fixed 0x63e-byte buffer.
# Unknown score/processing parameters remain copy-only; their consumers trap.
STREAM_RESOURCE_FIELDS = MappingProxyType({
    0x0E: b'\0', 0x0F: b'\0', 0x10: bytes(2), 0x11: struct.pack('<H', 132),
    0x12: bytes(2), 0x13: bytes(2), 0x14: bytes(2),
})
STREAM_CACHE_BYTES = struct.pack('<5H2B', 0, 132, 0, 0, 0, 0, 0)
STREAM_OPAQUE_CALLERS = {0x10: 0x03C27849, 0x12: 0x03C2788B,
                         0x13: 0x03C278A1, 0x14: 0x03C278B7}
STREAM_OPAQUE_PCS = (0x03C27D18, 0x03C27D98, 0x03C27E16, 0x03C28066)
STREAM_POLICY_PCS = (0x03C27244, 0x03C27264, 0x03C272CA, 0x03C2736C,
                     0x03C27558, 0x03C276C0, 0x03C277F0, 0x03C278DA,
                     0x03C27972, 0x03C27EB4, 0x03C27EF8, 0x03C27FFA,
                     0x03C2810A, 0x03C28114)
BOARD_INIT_PC = 0x03C027D6
BOARD_OPTION_FIELDS = MappingProxyType({0x0D: b'\0', 0x0E: b'\0'})
RANGE_INIT_PC, RANGE_RESET_PC, RANGE_APPLY_PC = 0x03C1A108, 0x03C1A190, 0x03CEFADC
# The native reset/recovery helper writes precisely this tuple, then invokes
# the same configuration packer as the resource initializer. Physical field
# names and electrical meaning are unknown; these are selectors, not units.
RANGE_CONTROL_FIELDS = MappingProxyType({0x1A: b'\0', 0x1B: b'\1', 0x1C: b'\0'})
ANALOG_ANCHORS = (800, 600)
# The user-selected full virtual battery is the existing4200mV gauge anchor.
ANALOG_BATTERY_SAMPLE = ANALOG_ANCHORS[0]
ANALOG_ID_SAMPLE = 128
ANALOG_INIT_PC, ANALOG_READY_PC, ANALOG_INVERSE_PC = 0x03C077EA, 0x03C07AAE, 0x03C07274
ANALOG_CACHE_BASE, ANALOG_TYPE_GLOBAL = 0x03000686, 0x0307FFA4
ANALOG_CACHE_LAYOUT = {0x33: 0, 0x28: 8, 0x2D: 16, 0x2A: 24, 0x29: 32,
                       0x2E: 40, 0x30: 48, 0x31: 56, 0x32: 64, 0x42: 72,
                       0x44: 80, 0x51: 88, 0x52: 96, 0x53: 104, 0x5F: 112}
ANALOG_TYPE_PCS = (0x03C06A08, 0x03C06B3E, 0x03C07F20, 0x03C07FBE,
                   0x03C0800C, 0x03C080BC, 0x03C09112, 0x03C09956,
                   0x03C09B96, 0x03C09CF2, 0x03C09D82)
# Explicit virtual-battery policy, not recovered battery/charging calibration.
# Native code converts these normalized voltage thresholds into ten-bit counts.
# Four supported type rows use the same source; no charging-state flags change.
ANALOG_THRESHOLD_MV = MappingProxyType({
    0x28: 4350, 0x29: 4250, 0x2A: 3500, 0x2D: 3200, 0x2E: 3750,
    0x30: 4150, 0x31: 3900, 0x32: 4200, 0x33: 4450,
    # Native080AE classifies equality with1151 as high voltage. Keep the
    # virtual full4200mV input below an explicit4350mV upper margin.
    0x42: 4400, 0x44: 4550, 0x51: 4350, 0x52: 3500, 0x53: 3300,
})
ANALOG_GAUGE_MV = (3300, 3500, 3650, 3800, 3950, 4100, 4200)
ANALOG_GAUGE_PERCENT = (0, 10, 25, 45, 65, 85, 100)


def _normalized_voltage(millivolts):
    return (millivolts * 1023 + 1575) // 3150


ANALOG_FIELDS = MappingProxyType({
    **WATCHER_FIELDS,
    **ANALOG_REQUEST_FIELDS,
    **ANALOG_FLAG_FIELDS,
    **ANALOG_CONTROL_FIELDS,
    **ANALOG_DELAY_FIELDS,
    **DETECTION_FIELDS,
    0: struct.pack('<H', ANALOG_ANCHORS[0]), 1: struct.pack('<H', ANALOG_ANCHORS[1]),
    **{index: struct.pack('<4H', *([_normalized_voltage(value)] * 4))
       for index, value in ANALOG_THRESHOLD_MV.items()},
    0x5F: struct.pack('<28H', *([_normalized_voltage(value) for value in ANALOG_GAUGE_MV] * 4)),
    # Raw08068 reads a smoothing percent; raw080AE uses an ADC-count hysteresis.
    0x1E: bytes((25,)), 0x1F: struct.pack('<H', 25), 0x49: struct.pack('<H', 8),
    0x54: bytes(ANALOG_GAUGE_PERCENT),
    # Native ID classification uses byte band limits plus one u16 upper bound.
    # The selected ten-bit sample lies inside 64..192. Original 09E58 still
    # overwrites the computed provisional class with type1; no host patch does.
    0x55: b'\0', 0x5A: bytes((64,)), 0x5B: bytes((192,)),
    0x5C: bytes((64,)), 0x5D: bytes((192,)), 0x5E: struct.pack('<H', 1024),
})
# Two optional-event u32s, level count, provisional metadata byte, five level
# slots, four packed controller-configuration bytes, point count, and one
# u16 threshold/i8 value/padding point. Only level slot zero is exposed. The
# zero packed configuration and contrast are provisional; the native enable
# callback still derives and writes controller registers from those bytes.
# The original curve clamps to one zero point without calculating slopes.
PANEL_PROFILE = bytes(8) + bytes((PANEL_LEVEL_COUNT,)) + bytes(10) + bytes((PANEL_POINT_COUNT,)) + bytes(4)

# Storage padding in an inaccessible unknown field aligns the1309 halfword
# after1308's byte and keeps later1310..1314 halfwords aligned after the
# six-byte1303 profile,1304 count, and new1309/130A delay/unit pair.
# Hidden130B padding keeps the halfword stream fields aligned after130C.
# This is not typed data:1305 remains rejected;130B is exposed only for
# the explicit virtual cable's guarded native fixed-baud setup.
# Likewise, hidden1701 padding aligns the native1702 word after the bounded
# sound table. Field1701 remains unknown and cannot expose its padding bytes.
SYNTHETIC_FIELD_PADDING = {(0x13, 0x05): 2, (0x13, 0x0B): 1, (0x17, 0x01): 2}

# 100F/1010 are provisional peripheral configuration halfwords. The 120x
# zero masks skip optional controller updates; 120B=0 remains explicitly
# provisional. 1301/1302 bound optional capabilities; 1303 supplies complete
# off/on level data in mode zero, paired with the exclusive 1304 count.
# 131F=0 selects its explicit native branch; 1417=0 is the bounded selector.
ALLOWED_FIELDS = MappingProxyType({
    tag: MappingProxyType(fields) for tag, fields in {
        0x30: dict(TASK_RESOURCE_FIELDS),
        0x10: {**SOUND_FEATURE_FIELDS, 0x0F: b'\0\0', 0x10: b'\0\0'},
        0x11: dict(ANALOG_FIELDS),
        0x12: {index: bytes(2 if index in (4, 5, 12) else 1) for index in range(13)},
        # Native 03C36D32 compares signed elapsed calendar minutes with this
        # u8 interval. Sixty minutes is an explicit provisional HLE policy,
        # not a recovered default; due/forced saves retain their native path.
        # 1300 is a native u32 capacity reservation, subtracted from reported
        # available bytes. Zero provisionally reserves no bytes; it neither
        # grants NOR writes nor replaces the filesystem's own accounting.
        # 1301 bit0 permits source-latch bit0x10; the native startup path
        # still requires the selected 130D contact to be physically held.
        0x13: {0: bytes(4), 1: b'\1', 2: b'\0', **OUTPUT_FIELDS,
               8: bytes((CALENDAR_SAVE_INTERVAL_MINUTES,)), **SIM_IDLE_FIELDS,
               **DISPLAY_TIMER_FIELDS, **RANGE_CONTROL_FIELDS,
               **STREAM_RESOURCE_FIELDS,
               # Native startup queries this logical key through the original
               # matrix scanner. 19 is an existing special-key code, not an
               # invented pressed state; its physical label is inferred.
               0x0D: bytes((STARTUP_KEY_CODE,)),
               # Bit0 gates an optional compressed display-message copy;
               # bit1=0 retains the original subsequent condition check.
               # The zero flag policy is provisional, not recovered data.
               0x1D: bytes((RESOURCE_131D_FLAGS,)), **SERIAL_BAUD_FIELDS, 0x1F: b'\0'},
        # Original 027D6 reads these as booleans. Zero selects the native
        # 06008034=3 path and leaves optional 06000004 bit0100 untouched.
        # Their physical functions remain unknown; neither supplies status.
        0x17: {**BOARD_OPTION_FIELDS, **SOUND_FIELDS, **KEY_SOUND_FIELDS, **TONE_FIELDS},
        0x1A: {0: PANEL_PROFILE}, 0x14: {**DSP_FACTORY_FIELDS, 0x17: b'\0'},
        # Two 22-byte rows keep 1901 naturally word-aligned. Original code
        # requests class1 for the CPU/middle domain and class0 for the third.
        0x19: {0: CLOCK_ROWS, 1: bytes(4), 2: CLOCK_CLIENT_DATA, 3: b'\0\0\1\1'},
        # Append explicit virtual RF storage using original ROM field extents.
        # Existing synthetic record addresses stay fixed. Tag22 remains ROM.
        **RADIO_FIELDS,
    }.items()
})


class FactoryResourceFallback:
    """Install a read-only data extension for one known erased resource tail."""
    def __init__(self, machine):
        self.machine = machine
        self._allowed_fields = {tag: dict(values) for tag, values in ALLOWED_FIELDS.items()}
        if getattr(getattr(machine, 'profile', None), 'serial_cable', False):
            self._allowed_fields[0x11].update(CABLE_FIELDS)
            self._allowed_fields[0x13].update(CABLE_BAUD_FIELDS)
        self._analog_values = self._allowed_fields[0x11]
        self.raw = machine.firmware.data
        self.active = False
        self.redirects = self.reads = self.length_reads = 0
        self.clock_applications = self.clock_client_lookups = self.clock_choices = 0
        self.panel_initializations = self.panel_configurations = self.panel_curve_initializations = 0
        self.panel_level_requests = self.panel_curve_lookups = self.panel_info_reads = 0
        self.panel_enables = 0
        self.analog_initializations = self.analog_conversions = self.analog_type_lookups = 0
        self.analog_ready = False
        self._resource_131d_active = False
        self._stream_resources_active = False
        self.stream_initializations = 0
        self._startup_key_active = False
        self.read_ids = {}
        self._hooks = []
        if (len(self.raw) != EXPECTED_SIZE or
                machine.firmware.sha256 != EXPECTED_SHA256 or
                sha256(self.raw).hexdigest() != EXPECTED_SHA256):
            raise Trap('OT715 factory resource fallback requires the exact supported firmware SHA-256 and size')
        directory = inspect_directory(self.raw)
        tags = {entry['tag'] for entry in directory['entries']}
        if (directory['reason'] != 'erased linked record' or
                directory['stop_address'] != ERASED_RECORD or
                not directory['entries'] or directory['entries'][-1]['address'] != TAIL_LINK or
                tags.intersection(ALLOWED_FIELDS)):
            raise Trap('OT715 factory resource fallback requires the known missing tags and directory link')
        self._runtime_guards = [(ERASED_TAIL_BASE, b'\xff' * 0x2000),
                                (TAIL_LINK, self._original(TAIL_LINK, 8)),
                                (REDIRECT_PC, self._original(REDIRECT_PC, 6)),
                                (GETTER_PC, self._original(GETTER_PC, 0x64)),
                                (LENGTH_PC, self._original(LENGTH_PC, 0x6A))]
        # Tag22 retains its actual split data record. Its unchanged open
        # searches for the disconnected original kind1002 metadata, reaching
        # the same erased tail through the second directory walk.
        self._runtime_guards.extend([
            (0x03C213DC, self._original(0x03C213DC, 0x180)),
            (RADIO_ORIGINAL_RECORD, self._original(RADIO_ORIGINAL_RECORD, 44)),
            (RADIO_METADATA_RECORD, self._original(RADIO_METADATA_RECORD, 20)),
        ])
        self._clock_code_guards = [
            (CLOCK_APPLY_PC, self._original(CLOCK_APPLY_PC, 0x180)),
            (CLOCK_CLIENT_PCS[0], self._original(CLOCK_CLIENT_PCS[0], 0xC6)),
            (CLOCK_CHOOSER_PC, self._original(CLOCK_CHOOSER_PC, 0xBC)),
            *((pc, self._original(pc, 6)) for pc in CLOCK_STATIC_SELECTOR_PCS),
            (0x03C01BE8, self._original(0x03C01BE8, 4)),
        ]
        self._runtime_guards.extend(self._clock_code_guards)
        # These original activation wrappers are copied during reset. Verify
        # them when client5/6/8 is consumed, after scatterload, not at construction.
        self._activation_clock_guards = [
            (start, self.raw[start + delta:end + delta])
            for start, end, delta in ACTIVATION_CLOCK_RANGES]
        self._resource_131d_code_guards = [
            (0x03C345AE, self._original(0x03C345AE, 14)),
            (0x03C34690, self._original(0x03C34690, 8)),
            (RESOURCE_131D_CONSUMER, self._original(RESOURCE_131D_CONSUMER, 0xCC)),
            (0x03C32790, self._original(0x03C32790, 16)),
            (0x03C254AE, self._original(0x03C254AE, 0x1C)),
            (0x03C256B0, self._original(0x03C256B0, 4)),
        ]
        self._runtime_guards.extend(self._resource_131d_code_guards)
        self._stream_code_guards = [
            (0x03C2720C, self._original(0x03C2720C, 0xF30)),
            (0x03C09EB6, self._original(0x03C09EB6, 0xA0)),
            (0x03C0AC64, self._original(0x03C0AC64, 0xAA)),
        ]
        self._runtime_guards.extend(self._stream_code_guards)
        self._startup_key_code_guards = [
            (0x03C0A570, self._original(0x03C0A570, 0x66)),
            (0x03C0A5F0, self._original(0x03C0A5F0, 12)),
            (0x03C0A9A4, self._original(0x03C0A9A4, 0xE0)),
            (0x03C1CC30, self._original(0x03C1CC30, 10)),
            (0x03C1CC50, self._original(0x03C1CC50, 4)),
            (0x03C46F79, self._original(0x03C46F79, 30)),
        ]
        self._startup_key_codes = frozenset(self._original(0x03C46F7E, 25)) - {0xFF}
        if (STARTUP_KEY_CODE not in self._startup_key_codes or
                self._original(0x03C46F7E, 25).index(STARTUP_KEY_CODE) != 4):
            raise Trap('OT715 startup-key profile requires the original bounded key matrix')
        self._runtime_guards.extend(self._startup_key_code_guards)
        self._panel_code_guards = [
            (PANEL_INIT_PC, self._original(PANEL_INIT_PC, 0x40)),
            (0x03C1A63C, self._original(0x03C1A63C, 4)),  # optional-event globals
            (PANEL_CONFIG_PC, self._original(PANEL_CONFIG_PC, 0x6E)),
            (0x03C1A7DC, self._original(0x03C1A7DC, 0x3E)),
            (0x03C1AA04, self._original(0x03C1AA04, 8)),  # driver globals
            (PANEL_CURVE_INIT_PC, self._original(PANEL_CURVE_INIT_PC, 0xF8)),
            (PANEL_ENABLE_PC, self._original(PANEL_ENABLE_PC, 0x1EC)),
            (0x03CF015C, self._original(0x03CF015C, 0x10)),
            (0x03CF0434, self._original(0x03CF0434, 8)),  # callback/global literals
            (PANEL_VTABLE, self._original(PANEL_VTABLE, 0x58)),
            (0x03C1AE90, self._original(0x03C1AE90, 0x50)),
            (0x03FE9244, self._original(0x03FE9244, 0x46)),
            (0x03FE929C, self._original(0x03FE929C, 8)),
        ]
        self._runtime_guards.extend(self._panel_code_guards)
        self._analog_code_guards = [
            (0x03C08048, self._original(0x03C08048, 0x20)),
            (0x03C0812C, self._original(0x03C0812C, 0x4C)),
            (0x03C07274, self._original(0x03C07274, 0x3E)),
            (0x03C07460, self._original(0x03C07460, 0x24)),
            (0x03C077C4, self._original(0x03C077C4, 0xB6)),
            (0x03C07894, self._original(0x03C07894, 4)),
            (0x03C078B8, self._original(0x03C078B8, 4)),
            (0x03C07940, self._original(0x03C07940, 0x172)),
            (0x03C07CAC, self._original(0x03C07CAC, 4)),
            (0x03C07FB2, self._original(0x03C07FB2, 0x96)),
            (0x03C080AE, self._original(0x03C080AE, 0x92)),
            (0x03C0829C, self._original(0x03C0829C, 0x34)),
            (0x03C09DFC, self._original(0x03C09DFC, 0x5E)),
            (0x03C09E9C, self._original(0x03C09E9C, 4)),
            *((pc, self._original(pc, 6)) for pc in ANALOG_TYPE_PCS),
        ]
        self._runtime_guards.extend(self._analog_code_guards)
        self._board_code_guards = [
            (BOARD_INIT_PC, self._original(BOARD_INIT_PC, 0xC0)),
            (0x03C02B2C, self._original(0x03C02B2C, 0x30)),
            (0x03C21880, self._original(0x03C21880, 0x12)),
            (0x03C218EC, self._original(0x03C218EC, 4)),
        ]
        self._runtime_guards.extend(self._board_code_guards)
        self._range_code_guards = [
            (RANGE_INIT_PC, self._original(RANGE_INIT_PC, 0x88)),
            (RANGE_RESET_PC, self._original(RANGE_RESET_PC, 0x34)),
            (RANGE_APPLY_PC, self._original(RANGE_APPLY_PC, 0xC4)),
            (0x03CF12F8, self._original(0x03CF12F8, 0x40)),
        ]
        self._runtime_guards.extend(self._range_code_guards)
        if self._original(ERASED_TAIL_BASE, 0x2000) != b'\xff' * 0x2000:
            raise Trap('OT715 factory resource fallback requires an erased original tail and header')
        if struct.unpack_from('<I', self._original(TAIL_LINK, 8))[0] != ERASED_RECORD:
            raise Trap('OT715 factory resource fallback has an unsupported tail link')
        self._indices = {}
        self._metadata_guards = {}
        for tag, (address, count) in COMPILED_METADATA.items():
            record = self._original(address, 10 + 2 * (count + 1))
            if struct.unpack_from('<HHH', record, 4) != (tag, 0x1002, count):
                raise Trap(f'OT715 factory resource fallback metadata layout differs for tag {tag:#x}')
            indices = struct.unpack_from('<' + str(count + 1) + 'H', record, 10)
            if indices[0] != 4 or any(a > b for a, b in zip(indices, indices[1:])):
                raise Trap('OT715 factory resource fallback indices are not bounded ordered offsets')
            self._indices[tag] = indices
            self._metadata_guards[tag] = (address, record)
            self._runtime_guards.append((address, record))
        compiled = inspect_directory(self.raw, COMPILED_ROOT)
        if compiled['reason'] != 'terminated':
            raise Trap('OT715 factory resource fallback requires the terminated compiled metadata chain')
        # Tag31 is already present at the head of the disconnected compiled
        # chain: one kind1000 field, with the original six-byte payload.
        # Expose that existing record, never manufacture another copy of it.
        original_tag31 = self._original(COMPILED_ROOT, 20)
        if (struct.unpack_from('<I5H', original_tag31) !=
                (COMPILED_METADATA[0x10][0], 0x31, 0x1000, 1, 10, 16) or
                original_tag31[14:] != b'   103'):
            raise Trap('OT715 original tag31 record layout differs from the supported image')
        self._runtime_guards.append((COMPILED_ROOT, original_tag31))
        for entry in compiled['entries']:
            address = entry['address']
            self._runtime_guards.append((address, self._original(address, 8)))
        self._validate_runtime()
        blob, self.records = self._build_records()
        self._owned = {record['node'] + 4: record for record in self.records}
        address, overlay = self.expected_factory_overlay()
        if hasattr(machine, 'flash_bus'):
            machine.flash_bus.install_array_overlay(address, overlay)
        else:
            # Isolated ABI fixtures map the external image read-only and have
            # no NOR device. The same virtual ARRAY bytes still execute natively.
            machine.write(address, overlay)
        self._runtime_guards[0] = (address, overlay)
        board_record = next(record for record in self.records if record['tag'] == 0x17)
        self._board_record_guard = (board_record['node'], machine.read(
            board_record['node'], board_record['size']))
        range_record = next(record for record in self.records if record['tag'] == 0x13)
        self._range_record_guard = (range_record['node'], machine.read(
            range_record['node'], range_record['size']))
        clock_record = next(record for record in self.records if record['tag'] == 0x19)
        clock_indices = struct.unpack('<5H', machine.read(clock_record['index_table'], 10))
        self.clock_fields = MappingProxyType({index: (clock_record['node'] + 4 + clock_indices[index],
                                                    len(value))
                                             for index, value in ALLOWED_FIELDS[0x19].items()})
        if self.clock_fields[0][0] % 2 or self.clock_fields[1][0] % 4:
            raise Trap('OT715 synthetic clock row/scalar alignment differs from its native access width')
        panel_record = next(record for record in self.records if record['tag'] == 0x1A)
        panel_offset = struct.unpack('<H', machine.read(panel_record['index_table'], 2))[0]
        self.panel_field = (panel_record['node'] + 4 + panel_offset, len(PANEL_PROFILE))
        if self.panel_field[0] % 4:
            raise Trap('OT715 synthetic panel optional-event words require native u32 alignment')
        analog_record = next(record for record in self.records if record['tag'] == 0x11)
        self.analog_fields = MappingProxyType({index: (analog_record['node'] + 4 + self._indices[0x11][index],
                                                      len(value))
                                              for index, value in self._analog_values.items()})
        self._analog_cache_bytes = self._expected_analog_cache()
        self._hooks = [machine._code_hook(self._getter, GETTER_PC),
                       machine._code_hook(self._length, LENGTH_PC),
                       machine._code_hook(self._resource_131d_consumer, RESOURCE_131D_CONSUMER),
                       *(machine._code_hook(self._stream_policy, pc) for pc in STREAM_POLICY_PCS),
                       *(machine._code_hook(self._stream_opaque, pc) for pc in STREAM_OPAQUE_PCS),
                       machine._code_hook(self._startup_key_scan, STARTUP_KEY_SCAN_PC),
                       machine._code_hook(self._clock_apply, CLOCK_APPLY_PC),
                       machine._code_hook(self._clock_choose, CLOCK_CHOOSER_PC),
                       *(machine._code_hook(self._clock_client, pc) for pc in CLOCK_CLIENT_PCS),
                       *(machine._code_hook(self._clock_static_selector, pc)
                         for pc in CLOCK_STATIC_SELECTOR_PCS),
                       machine._code_hook(self._panel_init, PANEL_INIT_PC),
                       machine._code_hook(self._panel_config, PANEL_CONFIG_PC),
                       machine._code_hook(self._panel_curve_init, PANEL_CURVE_INIT_PC),
                       machine._code_hook(self._panel_level, PANEL_LEVEL_PC),
                       machine._code_hook(self._panel_curve, PANEL_CURVE_PC),
                       machine._code_hook(self._panel_enable, PANEL_ENABLE_PC),
                       machine._code_hook(self._panel_override, PANEL_OVERRIDE_PC),
                       *(machine._code_hook(self._panel_info, pc) for pc in PANEL_INFO_PCS),
                       machine._code_hook(self._analog_init, ANALOG_INIT_PC),
                       machine._code_hook(self._analog_ready, ANALOG_READY_PC),
                       machine._code_hook(self._analog_inverse, ANALOG_INVERSE_PC),
                       machine._code_hook(self._analog_classify, 0x03C09DFC),
                       *(machine._code_hook(self._analog_type, pc) for pc in ANALOG_TYPE_PCS)]
        # The physical NOR mapping also holds executable firmware. Virtual
        # calibration bytes remain data, including through its low alias.
        views = getattr(getattr(machine, 'flash_bus', None), 'mappings', ())
        mappings = ([(view.guest_base, view.physical_base, view.size) for view in views]
                    if views else [(FLASH_BASE, FLASH_BASE, EXPECTED_SIZE)])
        for guest_base, physical_base, extent in mappings:
            start = max(ERASED_TAIL_BASE, physical_base)
            end = min(ERASED_TAIL_BASE+0x2000, physical_base+extent)
            if start < end:
                guest = guest_base+start-physical_base
                self._hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self._data_fetch,
                    begin=guest, end=guest+end-start-1))
        self.task_resources = TaskResourceGuard(self)
        self.analog_watcher = AnalogWatcherGuard(self)
        self.analog_requests = AnalogRequestGuard(self)
        self.analog_flags = AnalogFlagsGuard(self)
        self.analog_control = AnalogControlGuard(self)
        self.analog_delay = AnalogDelayGuard(self)
        self.output_resources = OutputResourceGuard(self)
        self.sound_resources = SoundResourceGuard(self)
        self.tone_resources = ToneResources(self)
        self.sound_feature = SoundFeatureGuard(self)
        self.sound_cleanup = SoundCleanupGuard(self)
        self.dsp_factory_block = DspFactoryBlockGuard(self)
        self.serial_baud = SerialBaudGuard(self)
        self.detection_resources = DetectionResourceGuard(self)
        self.serial_accessory = (SerialAccessoryGuard(self)
                                 if getattr(getattr(machine, 'profile', None), 'serial_cable', False)
                                 else None)
        self.serial_cable_baud = (SerialCableBaudGuard(self)
                                  if getattr(getattr(machine, 'profile', None), 'serial_cable', False)
                                  else None)
        self.key_sound_resources = KeySoundResourceGuard(self)
        self.radio_resources = RadioResourceGuard(self)
        self.sim_idle_resources = SimIdleResourceGuard(self)
        self.display_timer_resources = DisplayTimerResourceGuard(self)
        self.active = True
        machine.trace('hle', 'factory_resources_enabled', **self.snapshot())
        machine.trace('bootstrap', 'factory_resource_fallback_enabled',
                      synthetic_base=SYNTHETIC_BASE, firmware_sha256=EXPECTED_SHA256,
                      confidence='PROVISIONAL synthetic board defaults; unknown fields trap')

    def _original(self, address, length):
        offset = address - FLASH_BASE
        if not 0 <= offset < offset + length <= len(self.raw):
            raise Trap('OT715 factory resource fallback source extent is outside the original image')
        return self.raw[offset:offset + length]

    def _data_fetch(self, uc, address, size, data):
        self.machine.pending = ('trap', 'OT715 virtual factory ARRAY contains data, not executable code')
        uc.emu_stop()

    def _validate_runtime(self):
        for address, expected in self._runtime_guards:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 factory resource fallback runtime guard failed at {address:#010x}; '
                           'tail, link, native code or metadata differs')

    def validate_radio_original(self):
        """Bind the retained tag22 join to immutable external-image evidence.

        Saved runtime proof arrays cannot redefine original resource data,
        indices or the directory walk used to join them.
        """
        for address, length in ((0x03C213DC, 0x180),
                                (RADIO_ORIGINAL_RECORD, 44),
                                (RADIO_METADATA_RECORD, 20)):
            if self.machine.read(address, length) != self._original(address, length):
                raise Trap(f'OT715 original radio22 code, data or metadata changed at {address:#010x}')

    def expected_factory_overlay(self):
        """Derive the entire virtual tail from current policy and ROM metadata.

        The originalC1C390 validatesAA55 and the one's-complement byte sum.
        The native linked directory starts at+20 and ends at compiled metadata.
        Neither an empty checksum payload nor saved bytes define this policy.
        """
        blob, _ = self._build_records()
        if not blob or len(blob) > SYNTHETIC_SIZE:
            raise Trap('OT715 virtual factory payload must fit the physical tail')
        header = bytearray(b'\xff' * 20)
        struct.pack_into('<IHH', header, 8, len(blob), 0xAA55, (~sum(blob)) & 0xFFFF)
        return ERASED_TAIL_BASE, bytes(header) + blob + b'\xff'*(SYNTHETIC_SIZE-len(blob))

    def validate_factory_overlay(self):
        """Bind restored virtual data to a fresh immutable external image."""
        image = self.machine.firmware.data
        if len(image) != EXPECTED_SIZE or sha256(image).hexdigest() != EXPECTED_SHA256:
            raise Trap('OT715 virtual factory overlay requires its original image')
        indices = {tag: struct.unpack_from('<'+str(count+1)+'H', image, address-FLASH_BASE+10)
                   for tag, (address, count) in COMPILED_METADATA.items()}
        metadata = {tag: (address, image[address-FLASH_BASE:address-FLASH_BASE+10+2*(count+1)])
                    for tag, (address, count) in COMPILED_METADATA.items()}
        fields = {tag:dict(values) for tag, values in ALLOWED_FIELDS.items()}
        if getattr(getattr(self.machine, 'profile', None), 'serial_cable', False):
            fields[0x11].update(CABLE_FIELDS)
            fields[0x13].update(CABLE_BAUD_FIELDS)
        if (self.raw != image or type(self._indices) is not dict or self._indices != indices
                or any(type(tag) is not int or type(row) is not tuple
                       or any(type(value) is not int for value in row) for tag,row in self._indices.items())
                or self._metadata_guards != metadata
                or type(self._allowed_fields) is not dict or self._allowed_fields != fields
                or any(type(tag) is not int or type(row) is not dict
                       or any(type(index) is not int or type(value) is not bytes for index,value in row.items())
                       for tag,row in self._allowed_fields.items())
                or self._analog_values != fields[0x11]):
            raise Trap('OT715 saved virtual factory metadata or typed fields differ from current board policy')
        address, expected = self.expected_factory_overlay()
        _, records = self._build_records()
        if (type(self.records) is not tuple
                or any(type(row) is not dict or any(type(value) is not int for value in row.values())
                       for row in self.records)
                or self.records != records or self._owned != {row['node']+4:row for row in records}
                or self._runtime_guards[0] != (address, expected)
                or self.machine.read(address, len(expected)) != expected):
            raise Trap('OT715 virtual factory tail or directory differs from current board policy')
        if hasattr(self.machine, 'flash_bus'):
            from .cyberpoint import expected_overlays
            self.machine.flash_bus.validate_array_overlays(
                expected_overlays(self.machine) + ((address, expected),))
            offset = address-self.machine.flash.base
            if bytes(self.machine.flash.data[offset:offset+len(expected)]) != b'\xff'*len(expected):
                raise Trap('OT715 virtual factory data must not modify physical NOR')

    def checksum_read_allowed(self, address, width):
        """Permit opaque bytes only as part of the original integrity scan."""
        cpu = self.machine.cpu
        if (width != 1 or cpu.reg(15) != 0x03C13B34 or cpu.reg(14) != 0x03C1C3AB
                or cpu.cpsr & 0x3F != 0x33 or cpu.reg(2) != address
                or cpu.reg(4) != ERASED_TAIL_BASE or cpu.reg(5) != 0x030808E7
                or cpu.reg(6) != 0):
            return False
        base, overlay = self.expected_factory_overlay()
        length = struct.unpack_from('<I', overlay, 8)[0]
        if not SYNTHETIC_BASE <= address < SYNTHETIC_BASE+length or cpu.reg(1) != SYNTHETIC_BASE+length-address:
            return False
        self.validate_factory_overlay()
        for start, size in ((0x03C13B2A, 0x20), (0x03C1C390, 0x2A)):
            offset = start-FLASH_BASE
            if self.machine.read(start, size) != self.machine.firmware.data[offset:offset+size]:
                raise Trap('OT715 original virtual factory checksum code changed')
        return True

    def _build_records(self):
        parts, records, cursor = [], [], SYNTHETIC_BASE
        # Keep the baseline record builder's table source explicit. Tests use
        # it to compare an earlier typed directory without modifying live RAM.
        # Optional cable fields occupy existing compiled-metadata extents.
        rows = {tag: dict(values) for tag, values in ALLOWED_FIELDS.items()}
        if getattr(getattr(self.machine, 'profile', None), 'serial_cable', False):
            rows[0x11].update(CABLE_FIELDS)
            rows[0x13].update(CABLE_BAUD_FIELDS)
        for tag, fields in rows.items():
            metadata = COMPILED_METADATA.get(tag)
            if metadata:
                index_address, count = metadata
                # A restored lookup cache cannot redefine current data extents.
                indices = struct.unpack_from('<' + str(count+1) + 'H',
                    self.machine.firmware.data, index_address-FLASH_BASE+10)
                payload = bytearray(indices[-1] + 4)
                struct.pack_into('<HH', payload, 4, tag, 0x1001)
                table = index_address + 10
            else:
                count = max(fields, default=-1) + 1
                indices = [6 + 2 * (count + 1)]
                if tag in (0x13, 0x1A):
                    # Native 03C163A4 and 03C1A388/38E consume u32 fields.
                    # Leading padding lies outside the returned resource; its
                    # native length remains exactly the declared payload size.
                    indices[0] += (-(cursor + 4 + indices[0])) % 4
                for index in range(count):
                    size = len(fields[index]) if index in fields else SYNTHETIC_FIELD_PADDING.get((tag, index), 0)
                    indices.append(indices[-1] + size)
                payload = bytearray(4 + indices[-1])
                struct.pack_into('<HHH', payload, 4, tag, 0x1000, count)
                struct.pack_into('<' + str(count + 1) + 'H', payload, 10, *indices)
                table = cursor + 10
            for index, value in fields.items():
                if index >= count or len(value) != indices[index + 1] - indices[index]:
                    raise Trap(f'OT715 factory resource fallback data size differs for {tag:#x}/{index:#x}')
                payload[4 + indices[index]:4 + indices[index + 1]] = value
            payload.extend(bytes((-len(payload)) % 4))
            records.append(dict(tag=tag, node=cursor, count=count, size=len(payload),
                                index_table=table, kind=0x1001 if metadata else 0x1000))
            cursor += len(payload)
            parts.append(payload)
        if cursor > SYNTHETIC_BASE + SYNTHETIC_SIZE:
            raise Trap('OT715 factory resource fallback exceeds its bounded synthetic region')
        for index, payload in enumerate(parts):
            following = records[index + 1]['node'] if index + 1 < len(parts) else COMPILED_ROOT
            struct.pack_into('<I', payload, 0, following)
        return b''.join(parts), tuple(records)

    def _context_guard(self, expected_pc):
        cpu = self.machine.cpu
        if cpu.reg(15) != expected_pc or not cpu.cpsr & 0x20:
            raise Trap('OT715 factory resource fallback requires its exact native Thumb call site')

    def _check_field(self, expected_pc, *, length):
        cpu = self.machine.cpu
        handle, identifier = cpu.reg(0), cpu.reg(1)
        if handle >= 50:
            return
        descriptor = self.machine.read(HANDLE_TABLE + 16 * handle, 16)
        tag = struct.unpack_from('<H', descriptor)[0]
        base, table = struct.unpack_from('<II', descriptor, 4)
        owns = lambda pointer: SYNTHETIC_BASE <= pointer < SYNTHETIC_BASE + SYNTHETIC_SIZE
        if not owns(base) and not owns(table):
            return
        self._context_guard(expected_pc)
        record = self._owned.get(base)
        if (record is None or record['tag'] != tag or record['index_table'] != table or
                descriptor[12] == 0 or descriptor[13] != 0):
            raise Trap('OT715 factory resource fallback native descriptor differs from its synthetic record')
        if tag in self._metadata_guards:
            metadata_address, expected = self._metadata_guards[tag]
            if self.machine.read(metadata_address, len(expected)) != expected:
                raise Trap(f'OT715 factory resource fallback runtime metadata changed for tag {tag:#x}; '
                           'original lookup stopped')
        index = identifier & 255
        if identifier != (tag << 8) | index or index not in self._allowed_fields[tag]:
            self.machine.trace('hle', 'factory_resource_unknown_field', tag=tag,
                               identifier=identifier, handle=handle, **self.machine.context())
            raise Trap(f'OT715 factory resource fallback has no typed value for resource {identifier:#06x} '
                       f'(tag {tag:#x}); original lookup stopped')
        if tag == 0x11 and index in WATCHER_FIELDS:
            self.analog_watcher.field()
        if tag == 0x11 and index in ANALOG_REQUEST_FIELDS:
            self.analog_requests.field()
        if tag == 0x11 and index in ANALOG_FLAG_FIELDS:
            self.analog_flags.field()
        if tag == 0x11 and index in ANALOG_CONTROL_FIELDS:
            self.analog_control.field(index, length=length)
        if tag == 0x11 and index in ANALOG_DELAY_FIELDS:
            self.analog_delay.field(index, length=length)
        if tag == 0x11 and index in DETECTION_FIELDS:
            self.detection_resources.field(index, length=length)
        if tag == 0x11 and index in CABLE_FIELDS:
            if self.serial_accessory is None:
                raise Trap('OT715 virtual cable thresholds require the explicit cable profile')
            self.serial_accessory.field(index, length=length)
        if tag == 0x11 and index == 0x1E and not length:
            coefficient = self._analog_values[index]
            if (len(coefficient) != 1 or not 0 <= coefficient[0] <= 100
                    or cpu.reg(14) != 0x03C21859 or cpu.reg(2) != cpu.reg(13)
                    or self.machine.u32(cpu.reg(13)+4) != 0x03C08139):
                raise Trap('OT715 virtual111E requires its bounded original ADC filter consumer')
            self._analog_context(expected_pc)
        if tag == 0x30:
            self.task_resources.field(identifier, length=length)
        if tag in RADIO_FIELDS:
            self.radio_resources.field(identifier, length=length)
        if tag == 0x13 and index in OUTPUT_FIELDS:
            self.output_resources.field(index, length=length)
        if tag == 0x17 and index in SOUND_FIELDS:
            self.sound_resources.field(index, length=length)
        if tag == 0x17 and index in TONE_FIELDS:
            self.tone_resources.field(index, length=length)
        if tag == 0x17 and index in KEY_SOUND_FIELDS:
            self.key_sound_resources.field(index, length=length)
        if tag == 0x10 and index in SOUND_FEATURE_FIELDS:
            self.sound_feature.field(index, length=length)
        if tag == 0x14 and index in DSP_FACTORY_FIELDS:
            self.dsp_factory_block.field(index, length=length)
        if tag == 0x13 and index in SERIAL_BAUD_FIELDS:
            self.serial_baud.field(length=length)
        if tag == 0x13 and index in CABLE_BAUD_FIELDS:
            if self.serial_cable_baud is None:
                raise Trap('OT715 fixed-baud130B requires the explicit cable profile')
            self.serial_cable_baud.field(length=length)
        if tag == 0x13 and index in SIM_IDLE_FIELDS:
            self.sim_idle_resources.field(index, length=length)
        if tag == 0x13 and index in DISPLAY_TIMER_FIELDS:
            self.display_timer_resources.field(length=length)
        if tag == 0x17:
            for address, expected in self._board_code_guards:
                if self.machine.read(address, len(expected)) != expected:
                    raise Trap(f'OT715 synthetic board option runtime native-code guard failed at {address:#010x}')
            address, expected = self._board_record_guard
            if self.machine.read(address, len(expected)) != expected:
                raise Trap('OT715 synthetic board option record differs from its bounded data')
        if tag == 0x13 and index in RANGE_CONTROL_FIELDS:
            for address, expected in self._range_code_guards:
                if self.machine.read(address, len(expected)) != expected:
                    raise Trap(f'OT715 synthetic range-control runtime native-code guard failed at {address:#010x}')
            address, expected = self._range_record_guard
            if self.machine.read(address, len(expected)) != expected:
                raise Trap('OT715 synthetic range-control record differs from its bounded data')
        if identifier == 0x131D:
            self._resource_131d_validate()
            if not length:
                self._resource_131d_active = True
        if tag == 0x13 and index in STREAM_RESOURCE_FIELDS:
            self._stream_validate()
            if not length:
                if index in STREAM_OPAQUE_CALLERS and (
                        cpu.reg(14) != STREAM_OPAQUE_CALLERS[index] or
                        cpu.reg(2) != cpu.reg(13) + 4 or
                        handle != int.from_bytes(self.machine.read(cpu.reg(13), 2), 'little')):
                    raise Trap(f'OT715 opaque stream resource {identifier:#06x} requires its '
                               'exact native initializer copy and stack output')
                self._stream_resources_active = True
        if identifier == 0x130D:
            self._startup_key_validate()
            if not length:
                self._startup_key_active = True
        if length:
            self.length_reads += 1
        else:
            self.reads += 1
            key = f'{identifier:#06x}'
            self.read_ids[key] = self.read_ids.get(key, 0) + 1
        self.machine.trace('hle', 'factory_resource_length' if length else 'factory_resource_read',
                           tag=tag, identifier=identifier, handle=handle,
                           value=self._allowed_fields[tag][index].hex(), **self.machine.context())

    def _getter(self, uc, address, size, data):
        self._check_field(GETTER_PC, length=False)

    def _length(self, uc, address, size, data):
        self._check_field(LENGTH_PC, length=True)

    def _resource_131d_validate(self):
        for address, expected in self._resource_131d_code_guards:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 synthetic resource 0x131d native-code guard failed at {address:#010x}')
        address, expected = self._range_record_guard  # the same owned tag13 record
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 synthetic resource 0x131d record differs from its bounded data')

    def _stream_validate(self):
        for address, expected in self._stream_code_guards:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 stream resource native-code guard failed at {address:#010x}')
        address, expected = self._range_record_guard
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 stream resource record differs from its bounded data')

    def _stream_policy(self, uc, address, size, data):
        if not self._stream_resources_active:
            return
        self._context_guard(address)
        self._stream_validate()
        if self.machine.read(STREAM_CACHE, len(STREAM_CACHE_BYTES)) != STREAM_CACHE_BYTES:
            raise Trap('OT715 stream resource cached policy changed; active processing unsupported')
        if address == 0x03C278DA:
            self.stream_initializations += 1
            self.machine.trace('hle', 'factory_stream_resources_initialized',
                optional_ring=False, second_pass=False, record_capacity=132,
                opaque_fields=['0x1310', '0x1312', '0x1313', '0x1314'],
                policy='native startup only; unknown processing consumers stop',
                **self.machine.context())

    def _stream_opaque(self, uc, address, size, data):
        if not self._stream_resources_active:
            return
        self._stream_policy(uc, address, size, data)
        field = '0x1310 score threshold' if address == 0x03C28066 else '0x1312/0x1313/0x1314 parameters'
        raise Trap(f'OT715 opaque stream resource {field} would be consumed at {address:#010x}; '
                   'only native startup and disabled optional-stream policy are modeled')

    def _startup_key_validate(self):
        for address, expected in self._startup_key_code_guards:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 synthetic resource 0x130d native-code/matrix guard failed at {address:#010x}')
        address, expected = self._range_record_guard
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 synthetic resource 0x130d record differs from its bounded data')

    def _startup_key_scan(self, uc, address, size, data):
        if not self._startup_key_active:
            return
        self._context_guard(STARTUP_KEY_SCAN_PC)
        self._startup_key_validate()
        # The native search has no not-found check before dividing the index
        # and reading a five-byte drive table. Preserve all original valid
        # keys, but do not let a new caller turn missing data into row five.
        if self.machine.cpu.reg(5) not in self._startup_key_codes:
            raise Trap('OT715 startup-key scanner received a code outside the original matrix')

    def _resource_131d_consumer(self, uc, address, size, data):
        if not self._resource_131d_active:
            return
        self._context_guard(RESOURCE_131D_CONSUMER)
        self._resource_131d_validate()
        if self.machine.read(RESOURCE_131D_CACHE, 1) != bytes((RESOURCE_131D_FLAGS,)):
            raise Trap('OT715 synthetic resource 0x131d cached flags changed; optional message path unsupported')

    def _clock_cache(self, index):
        pointer = self.machine.u32(CLOCK_FIELD_GLOBALS[index])
        if not SYNTHETIC_BASE <= pointer < SYNTHETIC_BASE + SYNTHETIC_SIZE:
            return False
        expected, length = self.clock_fields[index]
        if pointer != expected or self.machine.read(expected, length) != ALLOWED_FIELDS[0x19][index]:
            raise Trap(f'OT715 synthetic clock cached field 0x{0x1900 + index:04x} differs from its bounded data')
        return True

    def _clock_context(self, pc):
        self._context_guard(pc)
        for address, expected in self._clock_code_guards:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 synthetic clock runtime native-code guard failed at {address:#010x}')

    def _clock_apply(self, uc, address, size, data):
        if not self._clock_cache(0):
            return
        self._clock_context(CLOCK_APPLY_PC)
        requested = self.machine.cpu.reg(0)
        current = self.machine.u32(0x0307EB7C)
        current_class = self.machine.u32(0x0307EB78)
        def classes(value):
            return [(value >> shift) & 0xFF for shift in (0, 8, 16)]
        if (requested >> 24 or current >> 24 or
                any(value >= CLOCK_ROW_COUNT for value in classes(requested) + classes(current)) or
                current_class != max(classes(current))):
            raise Trap(f'OT715 synthetic clock selector/transition unsupported: requested={requested:#x}, '
                       f'current={current:#x}, class={current_class}; only classes 0 and 1 are supplied')
        self.clock_applications += 1
        self.machine.trace('hle', 'factory_clock_selection', requested=requested, current=current,
                           policy='original clock writes; provisional baseline/sixfold CPU board',
                           **self.machine.context())

    def _clock_client(self, uc, address, size, data):
        if not self._clock_cache(2):
            return
        self._clock_context(address)
        client = self.machine.cpu.reg(0)
        if client not in CLOCK_CLIENT_CLASSES:
            raise Trap(f'OT715 synthetic clock client index {client} is unsupported; '
                       'only clients0,5,6,8 have typed mappings')
        if client in CLOCK_ACTIVATION_INDICES:
            index = CLOCK_ACTIVATION_INDICES[client]
            for pc, expected in self._activation_clock_guards:
                if self.machine.read(pc, len(expected)) != expected:
                    raise Trap(f'OT715 activation clock client{client} original contract changed at {pc:#010x}')
            cpu = self.machine.cpu
            request = address == 0x03C02482
            release = address == 0x03C024AA
            flag = self.machine.read(CLOCK_ACTIVATION_FLAGS + index, 1)
            if (not (request or release)
                    or cpu.reg(14) != (0x16D01 if request else 0x16CEF)
                    or self.machine.u32(cpu.reg(13) + 4) != (0x03CC19ED if request else 0x03CC1955)
                    or flag != bytes((1 if request else 0,))
                    or (request and (cpu.reg(5) != index
                                     or cpu.reg(6) != CLOCK_ACTIVATION_FLAGS))
                    or (release and cpu.reg(1) != 0x030E33A2)):
                raise Trap(f'OT715 activation clock client{client} requires its exact native request/release')
            if client == 5:
                self._vox_clock_client(request)
        self.clock_client_lookups += 1
        self.machine.trace('hle', 'factory_clock_client', client=client,
                           clock_class=CLOCK_CLIENT_CLASSES[client],
                           **self.machine.context())

    def _vox_clock_client(self, request):
        m, cpu = self.machine, self.machine.cpu
        stream = getattr(getattr(getattr(m, 'dsp_mailbox', None), 'guard', None), 'vox_stream', None)
        if stream is None:
            raise Trap('OT715 VOX clock client5 requires its exact native stream1 activation4 ownership')
        resources = self.sound_resources
        resources.validate()
        resources._vox_plan(consumed=True)
        sp = cpu.reg(13)
        from .file_sound_prestart import owns_retained_clock_release
        retained_release = not request and owns_retained_clock_release(stream)
        # Source-zero action6 dispatch runs on the native service stack while
        # retaining the interrupted task in25D4. That task does not own this
        # callback. Preserve the separately proved direct/cancel contexts too.
        task = m.u32(0x25D4)
        callback = self._vox_action_callback(request)
        if (not callback and task not in ((0x1A20,) if request else (0x1A20, 0x17E0, 0x16E0))
                or m.read(0x03098714, 2) != bytes((1, 1 if request else 0))
                or m.read(0x0309872B, 1) != b'\1'
                or m.read(0x0307EBA5, 1) != b'\0'
                or not {0, 2, 0x0C}.issubset(resources.active)
                or m.u32(sp + (28 if request else 12)) != (0x03CD8D23 if request else 0x03CD8E7D)
                or request and (stream.pending_descriptor is None or stream.phase != 'idle')
                or not request and not retained_release and (
                    stream.descriptor is None or stream.phase not in ('stopped', 'released')
                    or stream._serviced_count() != stream.stops)
                or not request and not retained_release and not callback and task == 0x16E0 and (
                    stream.starts <= 0 or stream.cancelled <= 0
                    or stream.cancel_candidate != (stream.starts, stream.request_id)
                    or type(stream.request_id) is not int
                    or m.read(0x03098733, 1)[0] != stream.request_id)):
            raise Trap('OT715 VOX clock client5 requires its exact native stream1 activation4 ownership')
        for start, end in ((0x03CD8CD8, 0x03CD8ED0),):
            if m.read(start, end-start) != self._original(start, end-start):
                raise Trap('OT715 VOX clock client5 original driver activation code changed')

    def _vox_action_callback(self, request):
        m, sp = self.machine, self.machine.cpu.reg(13)
        timer = getattr(m, 'frame_timer', None)
        # CC199C/CC193C and CD8CD8 retain the same CD84C4 -> CA2C ->
        # source-zero service chain at different stack offsets. Bind all four
        # native returns instead of borrowing the interrupted task's identity.
        offset = 64 if request else 48
        writable = not sp & 3 and any(
            'w' in region.permissions and region.base <= sp
            and sp + offset + 80 <= region.base + region.size
            for region in m.memory.descriptors)
        expected = (0x03CD84F9, 0xCB7F, 0x632B, 0x640D)
        returns = (tuple(m.u32(sp + offset + relative) for relative in (-12, -4, 44, 76))
                   if writable else ())
        snapshot = timer is not None and timer.service_snapshot_open
        if not snapshot and not any(actual == original for actual, original in zip(returns, expected)):
            return False
        # A damaged service callback cannot fall back to a coincidentally
        # admitted interrupted task. Direct callers have neither marker.
        if (not snapshot or returns != expected
                or not int.from_bytes(m.read(0x03080906, 2), 'little') & 4
                or m.read(0x03093DA4, 1) != b'\0' or m.read(0x03093DA8, 1) != b'\6'):
            raise Trap('OT715 VOX clock client5 requires its exact native action callback ownership')
        for start, end, delta in VOX_ACTION_CALLBACK_RANGES:
            if m.read(start, end-start) != self.raw[start+delta:end+delta]:
                raise Trap('OT715 VOX clock client5 original action callback code changed')
        return True

    def _clock_choose(self, uc, address, size, data):
        if not self._clock_cache(3):
            return
        self._clock_context(CLOCK_CHOOSER_PC)
        # Both native reference-count arrays have seven entries. Classes above
        # one are not backed by this two-row profile, even when a later client
        # updates the counters without using the four known mapping helpers.
        current = self.machine.u32(0x0307EB7C)
        if (any(self.machine.read(0x0307EB66, 5)) or
                any(self.machine.read(0x0307EB6D, 5)) or current >> 24 or
                any(((current >> shift) & 0xFF) >= CLOCK_ROW_COUNT for shift in (0, 8, 16))):
            raise Trap('OT715 synthetic clock chooser references an unsupported class')
        self.clock_choices += 1

    def _clock_static_selector(self, uc, address, size, data):
        if self._clock_cache(3):
            self._clock_context(address)

    def _panel_data(self, pointer, offset):
        if not SYNTHETIC_BASE <= pointer < SYNTHETIC_BASE + SYNTHETIC_SIZE:
            return False
        expected, length = self.panel_field
        if pointer != expected + offset or self.machine.read(expected, length) != PANEL_PROFILE:
            raise Trap('OT715 synthetic panel cached field 0x1a00 differs from its bounded data')
        return True

    def _panel_context(self, pc):
        self._context_guard(pc)
        for address, expected in self._panel_code_guards:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 synthetic panel runtime native-code guard failed at {address:#010x}')

    def _panel_cache(self, global_address, offset):
        pointer = self.machine.u32(global_address)
        initialized = (self.panel_configurations if global_address == PANEL_CONFIG_GLOBAL
                       else self.panel_curve_initializations)
        if initialized and pointer != self.panel_field[0] + offset:
            raise Trap('OT715 synthetic panel cached pointer changed after native initialization')
        return self._panel_data(pointer, offset)

    def _panel_vtable(self, pointer):
        if pointer != PANEL_VTABLE:
            raise Trap('OT715 synthetic panel requires its original compiled callback table')

    def _panel_init(self, uc, address, size, data):
        if not self._panel_data(self.machine.cpu.reg(1), 0):
            return
        self._panel_context(PANEL_INIT_PC)
        self._panel_vtable(self.machine.cpu.reg(0))
        self.panel_initializations += 1
        self.machine.trace('hle', 'factory_panel_initialize', resource=PANEL_RESOURCE_ID,
                           policy='one provisional level and flat point; optional events disabled',
                           **self.machine.context())

    def _panel_config(self, uc, address, size, data):
        if not self._panel_data(self.machine.cpu.reg(1), 8):
            return
        self._panel_context(PANEL_CONFIG_PC)
        self._panel_vtable(self.machine.cpu.reg(0))
        self.panel_configurations += 1

    def _panel_curve_init(self, uc, address, size, data):
        if not self._panel_data(self.machine.cpu.reg(0), 10):
            return
        self._panel_context(PANEL_CURVE_INIT_PC)
        if self.machine.cpu.reg(1) != PANEL_LEVEL_COUNT:
            raise Trap('OT715 synthetic panel curve initialization has an unsupported level count')
        self.panel_curve_initializations += 1

    def _panel_level(self, uc, address, size, data):
        if not self._panel_cache(PANEL_CONFIG_GLOBAL, 8):
            return
        self._panel_context(PANEL_LEVEL_PC)
        self._panel_vtable(self.machine.u32(PANEL_CONFIG_GLOBAL - 4))
        level = self.machine.cpu.reg(0)
        if level == 0:
            raise Trap('OT715 synthetic panel level zero would underflow its native cached index')
        # Larger levels retain the original bounds-check/error-7 path. Only
        # level one can reach the guarded index-zero curve callback.
        self.panel_level_requests += 1

    def _panel_curve(self, uc, address, size, data):
        if not self._panel_cache(PANEL_CURVE_GLOBAL, 10):
            return
        self._panel_context(PANEL_CURVE_PC)
        index, sample = self.machine.cpu.reg(0), self.machine.cpu.reg(1)
        if index >= PANEL_LEVEL_COUNT or sample > 0xFFFF:
            raise Trap(f'OT715 synthetic panel curve index/sample unsupported: index={index}, sample={sample}; '
                       'only index zero and a u16 sample are supplied')
        if self.machine.read(0x0307DF84, 1) != b'\0':
            raise Trap('OT715 synthetic panel calibration override is unsupported')
        self.panel_curve_lookups += 1
        self.machine.trace('hle', 'factory_panel_curve', index=index, sample=sample,
                           policy='native one-point clamp; physical contrast calibration unknown',
                           **self.machine.context())

    def _panel_override(self, uc, address, size, data):
        if self._panel_cache(PANEL_CURVE_GLOBAL, 10):
            self._panel_context(PANEL_OVERRIDE_PC)
            raise Trap('OT715 synthetic panel calibration override is unsupported')

    def _panel_enable(self, uc, address, size, data):
        if self._panel_cache(PANEL_CURVE_GLOBAL, 10):
            self._panel_context(PANEL_ENABLE_PC)
            self.panel_enables += 1
            self.machine.trace('hle', 'factory_panel_enable', resource=PANEL_RESOURCE_ID,
                               policy='native controller writes; packed configuration zeros provisional',
                               **self.machine.context())

    def _panel_info(self, uc, address, size, data):
        if self._panel_cache(PANEL_CONFIG_GLOBAL, 8):
            self._panel_context(address)
            self._panel_vtable(self.machine.u32(PANEL_CONFIG_GLOBAL - 4))
            self.panel_info_reads += 1

    def _analog_selected(self):
        handle = int.from_bytes(self.machine.read(0x0308464E, 2), 'little')
        if handle >= 50:
            return False
        descriptor = self.machine.read(HANDLE_TABLE + 16 * handle, 16)
        base = struct.unpack_from('<I', descriptor, 4)[0]
        record = self._owned.get(base)
        return record is not None and record['tag'] == 0x11

    def _analog_context(self, pc):
        self._context_guard(pc)
        for address, expected in self._analog_code_guards:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 synthetic analog runtime native-code guard failed at {address:#010x}')
        for index, (pointer, length) in self.analog_fields.items():
            if self.machine.read(pointer, length) != self._analog_values[index]:
                raise Trap(f'OT715 synthetic analog field 0x{0x1100 + index:04x} changed from its bounded profile')

    @staticmethod
    def _expected_analog_cache():
        anchor, other = ANALOG_ANCHORS
        delta = anchor - other
        if not 0 <= other < anchor <= 1023:
            raise Trap('OT715 synthetic analog anchors must have a positive nonzero ten-bit span')
        result = bytearray(168)
        for index, offset in ANALOG_CACHE_LAYOUT.items():
            raw = ANALOG_FIELDS[index]
            values = struct.unpack('<' + str(len(raw) // 2) + 'H', raw)
            # All configured numerators are positive, so this matches native
            # signed division. It asserts completed guest conversion only.
            converted = [min(1023, max(0, (delta * (value - 1364) + 358 * anchor) // 358))
                         for value in values]
            struct.pack_into('<' + str(len(converted)) + 'H', result, offset, *converted)
            if index == 0x5F:
                for row in range(4):
                    points = converted[row * 7:(row + 1) * 7]
                    if any(a >= b for a, b in zip(points, points[1:])):
                        raise Trap('OT715 synthetic analog gauge points must remain strictly ordered after conversion')
        return bytes(result)

    def _analog_init(self, uc, address, size, data):
        if not self._analog_selected():
            return
        self._analog_context(ANALOG_INIT_PC)
        self.analog_ready = False
        self.analog_initializations += 1
        self.machine.trace('hle', 'factory_analog_initialize', anchors=ANALOG_ANCHORS,
                           confidence='PROVISIONAL virtual battery; original conversion executes',
                           **self.machine.context())

    def _analog_ready(self, uc, address, size, data):
        if not self._analog_selected():
            return
        self._analog_context(ANALOG_READY_PC)
        if self.machine.read(ANALOG_CACHE_BASE, 168) != self._analog_cache_bytes:
            raise Trap('OT715 original analog conversion differs from the bounded synthetic profile')
        self.analog_ready = True

    def _analog_inverse(self, uc, address, size, data):
        if self._analog_selected():
            self._analog_context(ANALOG_INVERSE_PC)
            self.analog_conversions += 1

    def _analog_classify(self, uc, address, size, data):
        if self._analog_selected():
            self._analog_context(address)

    def _analog_type(self, uc, address, size, data):
        if not self.analog_ready:
            return
        self._analog_context(address)
        battery_type = self.machine.read(ANALOG_TYPE_GLOBAL, 1)[0]
        if battery_type >= 4:
            raise Trap(f'OT715 synthetic analog battery type {battery_type} is outside the four supplied rows')
        if self.machine.read(ANALOG_CACHE_BASE, 168) != self._analog_cache_bytes:
            raise Trap('OT715 synthetic analog converted thresholds changed after native initialization')
        self.analog_type_lookups += 1

    def snapshot(self):
        return dict(active=self.active, confidence='PROVISIONAL',
                    synthetic_base=SYNTHETIC_BASE, synthetic_size=SYNTHETIC_SIZE,
                    redirects=self.redirects, reads=self.reads, length_reads=self.length_reads,
                    read_ids=dict(self.read_ids), records=[dict(record) for record in self.records],
                    clock=dict(profile='provisional classes 0/1; sixfold virtual CPU; physical frequency unknown',
                               row_stride=CLOCK_ROW_STRIDE, rows=CLOCK_ROW_COUNT,
                               clients=CLOCK_CLIENT_COUNT, client_indices=list(CLOCK_CLIENT_CLASSES),
                               applications=self.clock_applications,
                               client_lookups=self.clock_client_lookups, choices=self.clock_choices,
                               fields={f'0x{0x1900 + index:04x}': dict(address=pointer, size=length)
                                       for index, (pointer, length) in self.clock_fields.items()}),
                    panel=dict(profile='one provisional level and flat point; physical contrast unknown',
                               resource=PANEL_RESOURCE_ID, address=self.panel_field[0], size=self.panel_field[1],
                               levels=PANEL_LEVEL_COUNT, points=PANEL_POINT_COUNT,
                               initializations=self.panel_initializations,
                               configurations=self.panel_configurations,
                               curve_initializations=self.panel_curve_initializations,
                               enables=self.panel_enables,
                               level_requests=self.panel_level_requests,
                               curve_lookups=self.panel_curve_lookups, info_reads=self.panel_info_reads),
                    analog=dict(profile='PROVISIONAL virtual battery; four identical types',
                                anchors=list(ANALOG_ANCHORS), battery_sample=ANALOG_BATTERY_SAMPLE,
                                battery_id_sample=ANALOG_ID_SAMPLE,
                                nominal_millivolts=4200, types=4, gauge_points=7,
                                ready=self.analog_ready, initializations=self.analog_initializations,
                                inverse_conversions=self.analog_conversions,
                                type_lookups=self.analog_type_lookups),
                    stream_resources=dict(profile='native startup only; optional ring and second pass disabled',
                                          record_capacity=132, initializations=self.stream_initializations,
                                          opaque_fields=['0x1310', '0x1312', '0x1313', '0x1314']),
                    task_resources=self.task_resources.snapshot(),
                    analog_watcher=self.analog_watcher.snapshot(),
                    analog_requests=self.analog_requests.snapshot(),
                    analog_flags=self.analog_flags.snapshot(),
                    analog_control=self.analog_control.snapshot(),
                    analog_delay=self.analog_delay.snapshot(),
                    output_resources=self.output_resources.snapshot(),
                    sound_resources=self.sound_resources.snapshot(),
                    tone_resources=self.tone_resources.snapshot(),
                    sound_feature=self.sound_feature.snapshot(),
                    sound_cleanup=self.sound_cleanup.snapshot(),
                    dsp_factory_block=self.dsp_factory_block.snapshot(),
                    serial_baud=self.serial_baud.snapshot(),
                    detection_resources=self.detection_resources.snapshot(),
                    serial_accessory=(None if self.serial_accessory is None
                                      else self.serial_accessory.snapshot()),
                    serial_cable_baud=(None if self.serial_cable_baud is None
                                       else self.serial_cable_baud.snapshot()),
                    key_sound_resources=self.key_sound_resources.snapshot(),
                    radio_resources=self.radio_resources.snapshot(),
                    sim_idle_resources=self.sim_idle_resources.snapshot(),
                    display_timer_resources=self.display_timer_resources.snapshot(),
                    unsupported_fields='trap before original resource lookup',
                    original_firmware_modified=False)

    def close(self):
        if self.serial_cable_baud is not None: self.serial_cable_baud.close()
        if self.serial_accessory is not None: self.serial_accessory.close()
        self.display_timer_resources.close()
        self.sim_idle_resources.close()
        self.key_sound_resources.close()
        self.detection_resources.close()
        self.sound_cleanup.close()
        self.serial_baud.close()
        self.dsp_factory_block.close()
        self.sound_feature.close()
        self.sound_resources.close()
        self.tone_resources.close()
        self.output_resources.close()
        self.analog_delay.close()
        self.analog_control.close()
        self.analog_flags.close()
        self.analog_requests.close()
        # CPU corrected-read guards wrap in constructor order; unwind them
        # in reverse so closing cannot retain or discard an inner reader.
        self.analog_watcher.close()
        self.task_resources.close()
        for hook in self._hooks:
            self.machine.uc.hook_del(hook)
        self._hooks.clear()
        self.active = False
