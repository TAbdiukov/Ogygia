"""Original external panel-resource consumers with passive test peripherals."""
import pytest
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from ot715.factory_resources import (
    PANEL_CONFIG_GLOBAL, PANEL_CURVE_GLOBAL, PANEL_CURVE_PC, PANEL_ENABLE_PC,
    PANEL_INIT_PC, PANEL_OVERRIDE_PC, PANEL_PROFILE, PANEL_RESOURCE_ID, PANEL_VTABLE,
)
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion

# Reuse the native resource ABI fixture, including its external-input skip and
# two isolated RTOS mutex stand-ins. No display callback is stubbed here.
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


COMMAND_PORT, DATA_PORT = 0x02800000, 0x02880000
LEVEL_ENTRY = 0x03C1A7DC


def native_panel_pointer(machine):
    handle = open_tag(machine, 0x1A)
    assert machine.call(0x03C215BC, handle, PANEL_RESOURCE_ID, 0x00100084) == 0
    pointer = machine.u32(0x00100084)
    assert machine.call(0x03C21620, handle, PANEL_RESOURCE_ID, 0x00100088) == 0
    assert machine.u32(0x00100088) == 24
    assert pointer % 4 == 0
    assert machine.factory_fallback.panel_field == (pointer, 24)
    return pointer


def test_external_panel_native_resource_keeps_u32_alignment_and_exact_length(abi):
    unaligned_before = abi.cpu.unaligned_loads
    pointer = native_panel_pointer(abi)
    assert abi.read(pointer, 24) == PANEL_PROFILE
    assert abi.read(pointer, 8) == bytes(8)  # disabled optional-event words
    assert abi.read(pointer + 8, 2) == b'\x01\x00'
    assert abi.read(pointer + 19, 5) == b'\x01\x00\x00\x00\x00'
    assert abi.cpu.unaligned_loads == unaligned_before
    assert abi.read(0x03A00000, len(abi.firmware.data)) == abi.firmware.data


@pytest.fixture
def panel(abi):
    for base in (COMMAND_PORT, DATA_PORT, 0x06008000, 0x0600D000):
        abi.memory.map(MemoryRegion(base, 0x1000, 'panel test peripheral', 'rw', 0))
    writes, timer_reads, hooks = [], [], []

    def record_write(uc, access, address, size, value, data):
        writes.append((address, size, value))

    def advance_fixture_timer(uc, access, address, size, value, data):
        # Native delay reads each timer sample twice until stable. Each pair
        # sees the same value; the fixture advances between sample pairs.
        tick = len(timer_reads) // 2
        timer_reads.append(tick)
        abi.write(0x0600D000, tick.to_bytes(2, 'little'))

    for base in (COMMAND_PORT, DATA_PORT, 0x06008000):
        hooks.append(abi.uc.hook_add(UC_HOOK_MEM_WRITE, record_write,
                                     begin=base, end=base + 0xFFF))
    hooks.append(abi.uc.hook_add(UC_HOOK_MEM_READ, advance_fixture_timer,
                                 begin=0x0600D000, end=0x0600D001))
    pointer = native_panel_pointer(abi)
    unaligned_before = abi.cpu.unaligned_loads
    assert abi.call(PANEL_INIT_PC, PANEL_VTABLE, pointer) == 0
    assert abi.cpu.unaligned_loads == unaligned_before
    assert abi.u32(PANEL_CONFIG_GLOBAL) == pointer + 8
    assert abi.u32(PANEL_CURVE_GLOBAL) == pointer + 10
    assert abi.read(0x0308079E, 2) == b'\x01\x00'
    assert abi.read(0x03080730, 8) == bytes(8)
    assert abi.read(0x0308074B, 2) == b'\x01\x00'
    abi.panel_writes, abi.panel_timer_reads = writes, timer_reads
    try:
        yield abi
    finally:
        for hook in hooks:
            abi.uc.hook_del(hook)


def enable_native_level_api(machine):
    # The real enable(false) path marks the driver ready without invoking the
    # optional controller-configuration callback; no fixture flag is written.
    assert machine.call(0x03C1ACB6, 0) == 0
    assert machine.read(0x0308079F, 1) == b'\x01'


def test_external_panel_initialization_executes_native_reset_timer_and_curve(panel):
    assert panel.panel_writes == [(0x06008024, 2, 3), (0x06008024, 2, 0x8003)]
    assert len(panel.panel_timer_reads) >= 66
    assert panel.read(0x0307DF60, 0x24) == bytes(0x24)  # no slope division/stores
    snapshot = panel.factory_fallback.snapshot()['panel']
    assert snapshot['initializations'] == snapshot['configurations'] == 1
    assert snapshot['curve_initializations'] == 1
    assert snapshot['curve_lookups'] == snapshot['enables'] == 0
    assert panel.read(0x03A00000, len(panel.firmware.data)) == panel.firmware.data


@pytest.mark.parametrize('sample', [0, 1, 0xFFFF])
def test_external_panel_level_one_runs_original_flat_curve_and_byte_stores(panel, sample):
    enable_native_level_api(panel)
    panel.panel_writes.clear()
    assert panel.call(LEVEL_ENTRY, 1, sample) == 0
    assert panel.panel_writes == [(COMMAND_PORT, 1, 0), (COMMAND_PORT, 1, 4),
                                  (DATA_PORT, 1, 0), (DATA_PORT, 1, 0)]
    assert panel.read(0x0307DF56, 2) == b'\x00\x00'
    snapshot = panel.factory_fallback.snapshot()['panel']
    assert snapshot['level_requests'] == snapshot['curve_lookups'] == 1


def test_external_panel_native_enable_derives_controller_words_from_packed_fields(panel):
    panel.panel_writes.clear()
    assert panel.call(PANEL_ENABLE_PC) == 0
    writes = panel.panel_writes
    assert len(writes) % 2 == 0 and all(width == 1 for _, width, _ in writes)
    words = []
    for first, second in zip(writes[::2], writes[1::2]):
        assert first[0] == second[0]
        words.append((first[0], (first[2] << 8) | second[2]))
    assert words == [(COMMAND_PORT, 0)] * 4 + [
        (COMMAND_PORT, 3), (DATA_PORT, 0x100),
        (COMMAND_PORT, 1), (DATA_PORT, 0),
        (COMMAND_PORT, 2), (DATA_PORT, 0),
        (COMMAND_PORT, 4), (DATA_PORT, 0),
        (COMMAND_PORT, 5), (DATA_PORT, 4),
        (COMMAND_PORT, 7), (DATA_PORT, 0),
    ]
    assert panel.factory_fallback.snapshot()['panel']['enables'] == 1


def test_external_panel_level_zero_stops_before_native_index_underflow(panel):
    enable_native_level_api(panel)
    panel.panel_writes.clear()
    with pytest.raises(Trap, match='level zero would underflow'):
        panel.call(LEVEL_ENTRY, 0, 0)
    assert panel.panel_writes == []
    assert panel.factory_fallback.panel_curve_lookups == 0


@pytest.mark.parametrize('level', [2, 255, 0xFFFFFFFF])
def test_external_panel_higher_level_keeps_original_rejection(panel, level):
    enable_native_level_api(panel)
    panel.panel_writes.clear()
    assert panel.call(LEVEL_ENTRY, level, 0) == 7
    assert panel.panel_writes == []
    assert panel.factory_fallback.panel_curve_lookups == 0


@pytest.mark.parametrize('index,sample', [(1, 0), (255, 0), (0, 0x10000)])
def test_external_panel_cached_curve_rejects_unprovided_index_or_sample(panel, index, sample):
    panel.panel_writes.clear()
    with pytest.raises(Trap, match='curve index/sample unsupported'):
        panel.call(PANEL_CURVE_PC, index, sample)
    assert panel.panel_writes == []
    assert panel.factory_fallback.panel_curve_lookups == 0


@pytest.mark.parametrize('method', ['setter', 'changed-flag'])
def test_external_panel_calibration_overrides_stop_before_use(panel, method):
    panel.panel_writes.clear()
    if method == 'changed-flag':
        panel.write(0x0307DF84, b'\x01')
    before = panel.read(0x0307DF84, 8)
    with pytest.raises(Trap, match='calibration override is unsupported'):
        if method == 'setter':
            panel.call(PANEL_OVERRIDE_PC, 0x03001000)
        else:
            panel.call(PANEL_CURVE_PC, 0, 0)
    assert panel.read(0x0307DF84, 8) == before
    assert panel.panel_writes == []


@pytest.mark.parametrize('offset,entry,args', [
    (15, PANEL_ENABLE_PC, ()), (19, PANEL_CURVE_PC, (0, 1)),
])
def test_external_panel_cached_consumers_recheck_payload(panel, offset, entry, args):
    pointer, _ = panel.factory_fallback.panel_field
    original = panel.read(pointer + offset, 1)[0]
    panel.write(pointer + offset, bytes((original ^ 1,)))
    panel.panel_writes.clear()
    with pytest.raises(Trap, match='cached field 0x1a00 differs'):
        panel.call(entry, *args)
    assert panel.panel_writes == []


@pytest.mark.parametrize('entry', [PANEL_CURVE_PC, PANEL_ENABLE_PC])
def test_external_panel_cached_consumers_recheck_native_code(panel, entry):
    original = panel.read(entry, 2)
    panel.write(entry, bytes((original[0] ^ 1, original[1])))
    panel.panel_writes.clear()
    with pytest.raises(Trap, match='panel runtime native-code guard failed'):
        panel.call(entry, 0, 0)
    assert panel.panel_writes == []


@pytest.mark.parametrize('global_address,offset,entry,args', [
    (PANEL_CONFIG_GLOBAL, 8, LEVEL_ENTRY, (1, 0)),
    (PANEL_CURVE_GLOBAL, 10, PANEL_CURVE_PC, (0, 0)),
])
@pytest.mark.parametrize('location', ['wrong-synthetic-offset', 'outside-synthetic-region'])
def test_external_panel_cached_pointer_changes_stop_after_native_initialization(
        panel, global_address, offset, entry, args, location):
    enable_native_level_api(panel)
    pointer, _ = panel.factory_fallback.panel_field
    wrong = pointer + offset + 2 if location == 'wrong-synthetic-offset' else 0x03001000
    panel.write(global_address, wrong.to_bytes(4, 'little'))
    panel.panel_writes.clear()
    with pytest.raises(Trap, match='cached pointer changed after native initialization'):
        panel.call(entry, *args)
    assert panel.panel_writes == []


def test_external_panel_info_preserves_native_metadata_copy(panel):
    assert panel.call(0x03C1AE90, 0x001000A0) == 0
    assert panel.read(0x001000A5, 2) == b'\x01\x00'
    assert panel.factory_fallback.snapshot()['panel']['info_reads'] == 1
