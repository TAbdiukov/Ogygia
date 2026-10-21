"""Optional watcher data retains native zero-period scheduling behavior."""
import pytest

from ot715.watcher_resources import (
    WATCHER_FIELDS, WATCHER_REQUEST_PC, WATCHER_REQUEST, WATCHER_PERIOD_DESCRIPTOR,
    WATCHER_THRESHOLD_CACHE, WATCHER_PERIOD_CACHE,
)
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware, open_tag, assert_virtual_nor_views  # noqa: F401


@pytest.fixture
def watcher(abi):
    abi.watcher_handle = open_tag(abi, 0x11)
    guard = abi.factory_fallback.analog_watcher
    for cache, index in ((WATCHER_THRESHOLD_CACHE, 0x6C), (WATCHER_PERIOD_CACHE, 0x6D)):
        abi.w32(cache, guard.fields[index][0])
    abi.w32(WATCHER_REQUEST + 8, WATCHER_PERIOD_DESCRIPTOR)
    abi.w32(WATCHER_PERIOD_DESCRIPTOR, 0)
    return abi


@pytest.mark.parametrize('index', WATCHER_FIELDS)
def test_external_watcher_native_getter_and_length_preserve_u16_metadata(watcher, index):
    assert watcher.call(0x03C215BC, watcher.watcher_handle, 0x1100 + index, 0x00100084) == 0
    pointer = watcher.u32(0x00100084)
    assert watcher.call(0x03C21620, watcher.watcher_handle, 0x1100 + index, 0x00100088) == 0
    assert watcher.u32(0x00100088) == 2
    assert watcher.read(pointer, 2) == WATCHER_FIELDS[index] == b'\0\0'


def test_external_original_request_takes_zero_period_branch_without_scheduling(watcher):
    visits = []

    def disabled_branch(uc, address, size, data):
        visits.append(address)

    def scheduler_not_reached(uc, address, size, data):
        raise AssertionError('zero period must not reach native request scheduling')

    watcher.w32(WATCHER_REQUEST + 4, 0x12345678)
    before = watcher.read(WATCHER_REQUEST, 24)
    hooks = [watcher._code_hook(disabled_branch, 0x03C095B0),
             watcher._code_hook(scheduler_not_reached, 0x03C08AE4)]
    try:
        assert watcher.call(WATCHER_REQUEST_PC, WATCHER_REQUEST) == 0
    finally:
        for hook in hooks:
            watcher.uc.hook_del(hook)
    assert visits == [0x03C095B0]
    assert watcher.read(WATCHER_REQUEST, 24) == before
    assert watcher.factory_fallback.analog_watcher.disabled_requests == 1


@pytest.mark.parametrize('opcode,offset', [('0888', 0), ('0878', 1), ('0868', -2)])
def test_external_unknown_threshold_guest_reads_and_overlaps_stop(watcher, opcode, offset):
    pointer, _ = watcher.factory_fallback.analog_watcher.fields[0x6C]
    # Test data instructions only; the original firmware file is never patched.
    watcher.write(0x00100200, bytes.fromhex(opcode + '7047'))
    with pytest.raises(Trap, match='opaque resource 0x116c threshold guest read'):
        watcher.call(0x00100200, 0, pointer + offset)
    assert watcher.read(pointer, 2) == b'\0\0'  # host diagnostics remain available


def test_external_threshold_hook_does_not_observe_unrelated_reads_in_same_page(firmware,tmp_path):
    from ot715 import state
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    from phoneemu.native_hooks import NativeHooks
    if not NativeHooks('auto').pending_group_available:
        pytest.skip('optional native callback router unavailable')
    machine = OT715Machine(firmware,native_hooks='native',output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False),audio_config={'enabled':False})
    try:
        guard = machine.factory_fallback.analog_watcher
        pointer, length = guard.fields[0x6C]
        address = (pointer & ~0xFFF)+0x800
        assert address > pointer+length and address+4 <= (pointer & ~0xFFF)+0x1000
        helper = machine.cpu.native_hooks
        calls = []
        # A page-wide observer would revoke audio read proofs before its
        # threshold overlap check returned without performing any operation.
        helper.set_python_callback_barrier(lambda kind: calls.append(kind))
        expected = machine.read(address,4)
        machine.write(0x1200,bytes.fromhex('000091e5'))  # LDR r0,[r1].
        machine.cpu.set_reg(1,address)
        machine.cpu.branch(0x1200)
        machine.cpu.run(1)
        assert machine.cpu.reg(0) == int.from_bytes(expected,'little')
        assert calls == []
    finally:
        state.dispose(machine)


@pytest.mark.parametrize('mutation', ['threshold', 'period', 'code', 'cache', 'active-period', 'descriptor'])
def test_external_watcher_guard_rejects_changed_data_or_contract(watcher, mutation):
    guard = watcher.factory_fallback.analog_watcher
    if mutation in ('threshold', 'period'):
        pointer, _ = guard.fields[0x6C if mutation == 'threshold' else 0x6D]
        watcher.write(pointer, b'\1')
    elif mutation == 'code':
        watcher.write(0x03C095AE, b'\0\0')
    elif mutation == 'cache':
        watcher.w32(WATCHER_THRESHOLD_CACHE, guard.fields[0x6C][0] + 2)
    elif mutation == 'descriptor':
        watcher.w32(WATCHER_REQUEST + 8, WATCHER_PERIOD_DESCRIPTOR + 4)
    else:
        watcher.w32(WATCHER_PERIOD_DESCRIPTOR, 1)
    with pytest.raises(Trap, match='offline analog watcher'):
        watcher.call(WATCHER_REQUEST_PC, WATCHER_REQUEST)


def test_external_real_reset_completes_original_watcher_pointer_initialization(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=True))

    def initialized(uc, address, size, data):
        machine.pending = ('stop', 'native_watcher_initializer_returned')
        uc.emu_stop()

    machine._code_hook(initialized, 0x03C257B0)
    assert machine.run(6000, quantum=1000) == 'native_watcher_initializer_returned'
    assert machine.cpu.reg(0) == 0
    guard = machine.factory_fallback.analog_watcher
    assert machine.u32(WATCHER_THRESHOLD_CACHE) == guard.fields[0x6C][0]
    assert machine.u32(WATCHER_PERIOD_CACHE) == guard.fields[0x6D][0]
    assert machine.factory_fallback.read_ids['0x116c'] == 1
    assert machine.factory_fallback.read_ids['0x116d'] == 1
    assert_virtual_nor_views(machine)

@pytest.mark.parametrize('state,code', [
    ('ARM', bytes.fromhex('000091e5')),  # LDR r0,[r1]
    ('Thumb', bytes.fromhex('0868')),  # LDR r0,[r1]
])
def test_external_rotated_word_correction_cannot_read_unknown_threshold(watcher, state, code):
    pointer, _ = watcher.factory_fallback.analog_watcher.fields[0x6C]
    address = pointer + 1  # unaligned; CPU fetches the containing aligned word
    assert pointer % 4 == 2
    watcher.write(0x00100200, code)
    watcher.cpu.set_reg(0, 0xDEADBEEF)
    watcher.cpu.set_reg(1, address)
    watcher.cpu.branch(0x00100200 | (state == 'Thumb'))
    with pytest.raises(Trap, match='0x116c threshold guest read.*corrected'):
        watcher.run(1, quantum=1)
    assert watcher.cpu.reg(0) == 0xDEADBEEF
    assert watcher.cpu.reg(15) == 0x00100200
    assert watcher.cpu.unaligned_loads == 0


def test_external_corrected_word_uses_actual_aligned_span_not_cancelled_backend_span(watcher):
    pointer, _ = watcher.factory_fallback.analog_watcher.fields[0x6C]
    address = pointer - 3
    assert address & 3 == 3
    # The backend's byte-spanning request would touch 116C, but the ARM7
    # aligned word is entirely before it. The CPU cancels that backend read.
    aligned = address & ~3
    assert aligned + 4 <= pointer
    expected = int.from_bytes(watcher.read(aligned, 4), 'little')
    expected = ((expected >> 24) | (expected << 8)) & 0xFFFFFFFF
    watcher.write(0x00100200, bytes.fromhex('000091e5'))
    watcher.cpu.set_reg(1, address)
    watcher.cpu.branch(0x00100200)
    assert watcher.run(1, quantum=1) == 'budget_exhausted'
    assert watcher.cpu.reg(0) == expected
    assert watcher.cpu.unaligned_loads == 1


class _FixtureHalfwordPolicy:
    """Authorize exactly one synthetic instruction, never a production OT site."""
    def __init__(self, address):
        self.address = address

    def validate_halfword(self, cpu, pending):
        assert pending['pc'] == 0x00100240
        assert pending['opcode'] == 0xE1D100B0  # LDRH r0,[r1]
        assert pending['address'] == self.address
        return {'fixture': 'one bytewise halfword instruction'}

    def validate_thumb_bx_pc(self, cpu, pending):
        raise AssertionError('unrelated fixture instruction')


def test_external_scoped_odd_halfword_checks_exact_bytewise_span(watcher):
    pointer, _ = watcher.factory_fallback.analog_watcher.fields[0x6C]
    address = pointer - 1
    assert address & 1
    # Rounding this halfword down would miss the threshold's first byte.
    assert (address & ~1) + 2 == pointer
    watcher.write(0x00100240, (0xE1D100B0).to_bytes(4, 'little'))
    watcher.cpu.configure_compatibility(halfword_policy='bytewise-scoped',
        halfword_sites=[0x00100240], instruction_policy=_FixtureHalfwordPolicy(address))
    watcher.cpu.set_reg(0, 0xDEADBEEF)
    watcher.cpu.set_reg(1, address)
    watcher.cpu.branch(0x00100240)
    with pytest.raises(Trap, match='0x116c threshold guest read.*corrected'):
        watcher.run(1, quantum=1)
    assert watcher.cpu.reg(0) == 0xDEADBEEF
    assert watcher.cpu.unaligned_halfword_loads == 0


def test_external_ot_odd_halfword_policy_remains_strict(watcher):
    pointer, _ = watcher.factory_fallback.analog_watcher.fields[0x6C]
    watcher.write(0x00100240, (0xE1D100B0).to_bytes(4, 'little'))
    watcher.cpu.set_reg(1, pointer - 1)
    watcher.cpu.branch(0x00100240)
    with pytest.raises(Trap, match='UNPREDICTABLE; no scoped policy'):
        watcher.run(1, quantum=1)
    assert watcher.cpu.unaligned_halfword_loads == 0
