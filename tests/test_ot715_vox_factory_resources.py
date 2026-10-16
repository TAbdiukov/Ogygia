"""Normalized VOX options and virtual mode12 rows require original provenance."""
from types import SimpleNamespace
import struct

import pytest

from ot715.vox_resources import VoxResources
from ot715.file_sound_prestart import initialize as initialize_prestart
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_sound_resources import sound, native_mode_parameters  # noqa: F401
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401
from test_ot715_sound_feature import native_feature


@pytest.fixture
def vox(sound):
    return prepare_vox_context(sound)


def prepare_vox_context(machine, *, source=0x90A6A60E, repeats=1):
    descriptor = struct.pack('<IBBBBHBB', source, 1, 2, 0, repeats, 0xFFFF, 1, 0)
    plan = VoxResources(machine.firmware.data).plan(descriptor)
    stream = SimpleNamespace(machine=machine, pending_descriptor=descriptor, descriptor=None,
                             starts=0, phase='idle', plan=lambda data: plan)
    # The production cleanup dispatcher inspects idle file ownership even
    # before START. Build its real empty state, without a cancellation token,
    # queue result or substituted native signed-parameter producer.
    initialize_prestart(stream)
    machine.dsp_mailbox = SimpleNamespace(guard=SimpleNamespace(vox_stream=stream))
    machine.write(0x0307EBDC, descriptor)
    if not any(region.base <= 0x2000 and region.base+region.size >= 0x3000
               for region in machine.memory.descriptors):
        machine.memory.map(MemoryRegion(0x2000, 0x1000, 'fixture sound task identity', 'rw', 0))
    machine.w32(0x25D4, 0x19A0)
    stack = 0x03090000
    machine.write(stack + 0x20, b'.VOX')
    for offset, value in ((0x3C, 2), (0x40, 1), (0x44, source),
                          (0x48, 0x0307EBA4), (0x5C, 0x03C041C7), (0x6C, 0x03C0425D)):
        machine.w32(stack + offset, value)
    machine.w32(0x0307EBBC, 4)
    machine.w32(0x0307EBC8, len(plan.source_body))
    machine.cpu.set_reg(13, stack)
    for register, value in ((4, 0), (5, 4), (6, 0x0307EBD4), (7, 0x0307EB84)):
        machine.cpu.set_reg(register, value)
    machine.vox_stack, machine.vox_plan = stack, plan
    return machine


def native_options(machine):
    def cached(uc, address, size, data):
        machine.pending = ('stop', 'original VOX factory option cached')
        uc.emu_stop()

    hook = machine._code_hook(cached, 0x03C041A6)
    try:
        machine.cpu.branch(0x03C04195)
        assert machine.run(1, quantum=1000) == 'original VOX factory option cached'
    finally:
        machine.uc.hook_del(hook)


def test_original_vox_getter_extracts_normalized_option_without_file_or_dsp_success(vox):
    before = vox.read(0x0307EBDC, 12)
    native_options(vox)
    guard = vox.factory_fallback.sound_resources
    assert 0x0C in guard.active
    assert vox.read(0x0307EBA5, 1) == b'\0'
    assert vox.factory_fallback.read_ids['0x170c'] == 1
    assert vox.read(0x0307EBDC, 12) == before
    assert_virtual_nor_views(vox)


@pytest.mark.parametrize('change', ['descriptor', 'no-descriptor', 'header', 'format', 'source',
                                   'cache', 'parser-return', 'parent-return', 'register', 'task',
                                   'extent', 'header-extent', 'source-data', 'native-code', 'factory-data'])
def test_unproved_vox_option_context_traps_before_cache_or_pointer(vox, change):
    machine, stack = vox, vox.vox_stack
    guard = machine.factory_fallback.sound_resources
    if change == 'no-descriptor':
        machine.dsp_mailbox.guard.vox_stream.pending_descriptor = None
    elif change == 'register':
        machine.cpu.set_reg(5, 24)
    else:
        address = {'descriptor': 0x0307EBDC, 'header': stack + 0x20, 'format': stack + 0x3C,
                   'source': stack + 0x44, 'cache': stack + 0x48, 'parser-return': stack + 0x5C,
                   'parent-return': stack + 0x6C, 'task': 0x25D4, 'extent': 0x0307EBC8,
                   'header-extent': 0x0307EBBC, 'source-data': machine.vox_plan.resource_address,
                   'native-code': 0x03C0419E, 'factory-data': guard.fields[0x0C][0]}[change]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    machine.write(0x0307EBA5, b'K')
    with pytest.raises(Trap, match='VOX|sound resource170[Cc]|sound resource1700 native update'):
        native_options(machine)
    assert 0x0C not in guard.active
    assert machine.read(0x0307EBA5, 1) == b'K'


def test_same_virtual_row_mask_is_available_only_after_native_vox_normalization(vox):
    native_options(vox)
    vox.write(0x0307EB98, b'\x0c')
    native_mode_parameters(vox, 12)
    guard = vox.factory_fallback.sound_resources
    assert guard.mask_loads == guard.row_loads == 1
    assert vox.cpu.reg(6) == guard.fields[0][0] + 12 * 11
    assert vox.cpu.reg(0) == 0
    assert_virtual_nor_views(vox)


def test_original_body_consumption_decrements_repeat_before_mode_getters(vox):
    native_options(vox)
    before = vox.read(0x0307EBDC, 12)
    def decremented(uc, address, size, data):
        vox.pending = ('stop', 'original VOX repeat consumed')
        uc.emu_stop()
    hook = vox._code_hook(decremented, 0x03C03E52)
    try:
        vox.cpu.set_reg(4, 0x0307EBD4)
        vox.cpu.branch(0x03C03E47)
        assert vox.run(1, quantum=100) == 'original VOX repeat consumed'
    finally:
        vox.uc.hook_del(hook)
    assert vox.read(0x0307EBDC, 12) == before[:7] + b'\0' + before[8:]
    vox.write(0x0307EB98, b'\x0c')
    native_mode_parameters(vox, 12)
    assert vox.factory_fallback.sound_resources.mask_loads == 1
    assert vox.vox_plan.descriptor == before


def test_original_a3_repeat_counter_rewinds_body_offset4_without_new_header(sound):
    machine = prepare_vox_context(sound, source=0x90A3A326, repeats=2)
    native_options(machine)
    initial = machine.read(0x0307EBDC, 12)
    def reached(uc, address, size, data):
        machine.pending = ('stop', address)
        uc.emu_stop()
    decrement = machine._code_hook(reached, 0x03C03E52)
    seek = machine._code_hook(reached, 0x03C14FA4)
    try:
        machine.cpu.set_reg(4, 0x0307EBD4)
        machine.cpu.branch(0x03C03E47)
        assert machine.run(1, quantum=100) == 0x03C03E52
        assert machine.read(0x0307EBE3, 1) == b'\1'
        machine.uc.hook_del(decrement)
        decrement = None
        machine.cpu.branch(0x03C03E53)
        assert machine.run(1, quantum=100) == 0x03C14FA4
        # Native format2 rewinds to its saved four-byte-header extent. This
        # observation stops before seek; it supplies no file/DSP success.
        assert machine.cpu.reg(1) == 4 and machine.cpu.reg(2) == 0
        machine.write(0x0307EB98, b'\x0c')
        native_mode_parameters(machine, 12)
        decrement = machine._code_hook(reached, 0x03C03E52)
        machine.cpu.set_reg(4, 0x0307EBD4)
        machine.cpu.branch(0x03C03E47)
        assert machine.run(1, quantum=100) == 0x03C03E52
        assert machine.read(0x0307EBE3, 1) == b'\0'
        native_mode_parameters(machine, 12)
        assert machine.vox_plan.descriptor == initial
    finally:
        if decrement is not None:
            machine.uc.hook_del(decrement)
        machine.uc.hook_del(seek)


def test_original_mode12_signed_row_publishes_only_original_zero_parameter(vox):
    native_options(vox)
    vox.write(0x0307EB98, b'\x0c')
    native_mode_parameters(vox, 12)
    vox.cpu.set_reg(5, 0x0307EB84)
    vox.cpu.set_reg(7, 0x0307EB94)
    vox.write(0x0307EBA2, b'\x07')
    def published(uc, address, size, data):
        vox.pending = ('stop', 'original VOX signed parameter')
        uc.emu_stop()
    hook = vox._code_hook(published, 0x03C413D0)
    try:
        vox.cpu.branch(0x03C052C3)
        assert vox.run(1, quantum=100) == 'original VOX signed parameter'
        assert vox.cpu.reg(1) == 2
        assert vox.read(vox.cpu.reg(0), 4) == bytes.fromhex('430200e1')
        assert vox.factory_fallback.sound_resources.signed_requests == 1
    finally:
        vox.uc.hook_del(hook)


@pytest.mark.parametrize('pc,base', [(0x03C0525A, 0x0307EB84),
                                   (0x03C052C4, 0x0307EBE4)])
def test_mode12_row_stages_cannot_exchange_globals_and_packet_bases(vox, pc, base):
    native_options(vox)
    vox.write(0x0307EB98, b'\x0c')
    native_mode_parameters(vox, 12)
    vox.cpu.set_reg(5, base)
    vox.cpu.set_reg(7, 0x0307EB94)
    vox.cpu.branch(pc | 1)
    with pytest.raises(Trap, match='mode12 normalized-option context'):
        vox.factory_fallback.sound_resources.row_load(None, pc, 2, None)


@pytest.mark.parametrize('change', ['descriptor', 'repeat', 'counter-code', 'mode', 'flags',
                                   'no-normalization', 'task'])
def test_mode12_cannot_read_placeholder_rows_without_live_native_vox_context(vox, change):
    native_options(vox)
    vox.write(0x0307EB98, b'\x0c')
    if change == 'descriptor':
        vox.write(0x0307EBDC, b'X')
    elif change == 'repeat':
        vox.write(0x0307EBE3, b'\2')
    elif change == 'counter-code':
        vox.write(0x03C03E50, b'X')
    elif change == 'mode':
        vox.write(0x0307EB98, b'\x0b')
    elif change == 'flags':
        vox.write(0x0307EBA5, b'\1')
    elif change == 'no-normalization':
        vox.factory_fallback.sound_resources.active.remove(0x0C)
    else:
        vox.w32(0x25D4, 0x1620)
    with pytest.raises(Trap, match='VOX'):
        native_mode_parameters(vox, 12)
    assert vox.factory_fallback.sound_resources.mask_loads == 0


def test_normalized_option_never_authorizes_unknown_byte_or_wide_consumers(vox):
    native_options(vox)
    guard = vox.factory_fallback.sound_resources
    for pc, address, width in ((0x03C041A4, 0x0307EBA5, 1),
                                (0x03C05272, 0x0307EBA4, 4)):
        vox.cpu.branch(pc | 1)
        with pytest.raises(Trap, match='bit3 consumers'):
            guard.vox_option_read(None, 0, address, width, 0, None)
    vox.cpu.branch(0x03C05273)
    guard.vox_option_read(None, 0, 0x0307EBA5, 1, 0, None)


@pytest.mark.parametrize('pc,base', [(0x03C04730, 0x0307EBA4), (0x03C049DC, 0x0307EBA4)])
def test_original_unproved_byte_and_wide_loads_cannot_consume_normalized_vox_option(vox, pc, base):
    native_options(vox)
    vox.cpu.set_reg(0, base)
    vox.cpu.branch(pc | 1)
    with pytest.raises(Trap, match='bit3 consumers'):
        vox.run(1, quantum=1)


def test_shared_parser_result_leaves_original_seq_context_untouched(sound):
    sound.write(0x0307EBE1, b'\1')
    sound.write(0x0307EBA5, b'K')
    before = sound.read(0x0307EB84, 0xA0)
    sound.cpu.branch(0x03C041A5)
    sound.factory_fallback.sound_resources.vox_flags_cached(None, 0x03C041A4, 2, None)
    assert sound.read(0x0307EB84, len(before)) == before
    assert not sound.factory_fallback.sound_resources.active


@pytest.fixture
def vox_feature(vox):
    native_options(vox)
    vox.write(0x0307EB98, b'\x0c')
    native_mode_parameters(vox, 12)
    handle = open_tag(vox, 0x10)
    vox.write(0x0308464C, handle.to_bytes(2, 'little'))
    return vox


@pytest.mark.parametrize('repeat', [1, 0])
def test_original_vox_bit12_mask_retains_inactive_feature_without_dsp_success(vox_feature, repeat):
    machine = vox_feature
    machine.write(0x0307EBE3, bytes((repeat,)))
    before = machine.read(0x0307EBDC, 12)
    native_feature(machine, mode=12)
    feature = machine.factory_fallback.sound_feature
    assert feature.loads == feature.branches == 1 and not feature.active
    assert machine.cpu.reg(0) == 0
    assert machine.read(0x0307EB94, 2) == b'\0\x09'
    assert machine.read(0x0307EBDC, 12) == before
    assert_virtual_nor_views(machine)


@pytest.mark.parametrize('change', ['descriptor', 'repeat', 'no-plan', 'normalized-option',
                                   'no-mode-row', 'task', 'kind', 'source-data',
                                   'counter-code', 'outer-caller', 'cached'])
def test_vox_bit12_policy_cannot_activate_or_borrow_other_contexts(vox_feature, change):
    machine = vox_feature
    if change == 'no-plan':
        machine.dsp_mailbox.guard.vox_stream.pending_descriptor = None
    elif change == 'no-mode-row':
        machine.factory_fallback.sound_resources.active.remove(0)
    elif change not in ('outer-caller', 'cached'):
        address = {'descriptor': 0x0307EBDC, 'repeat': 0x0307EBE3,
                   'normalized-option': 0x0307EBA5, 'task': 0x25D4,
                   'kind': 0x03C46637, 'source-data': machine.vox_plan.resource_address,
                   'counter-code': 0x03C03E50}[change]
        machine.write(address, bytes((machine.read(address, 1)[0] ^ 2,)))
    with pytest.raises(Trap, match='VOX|sound feature100E'):
        native_feature(machine, mode=12, cached=int(change == 'cached'),
                       outer=0x03C052B5 if change == 'outer-caller' else 0x03C054DB)
    assert machine.factory_fallback.sound_feature.loads == 0
    assert not machine.factory_fallback.sound_feature.active
