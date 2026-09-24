"""Original resource wrapper and unsigned channel-byte load; no sound success stub."""
import pytest

from ot715.sound_resources import LOAD_PC
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def sound(abi):
    handle = open_tag(abi, 0x17)
    abi.write(0x03084656, handle.to_bytes(2, 'little'))
    abi.sound_handle = handle
    return abi


def native_load(machine, index=0, stop=0x03C04784):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original sound routing byte loaded')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        stack = 0x00100FC0
        machine.cpu.set_reg(13, stack)
        machine.cpu.set_reg(7, 0xA5A5)
        machine.write(stack + 12, index.to_bytes(4, 'little'))
        # Original literal1706, wrapper, resource getter and LDRB execute.
        # As in the shared ABI fixture, only the uninitialized RTOS mutex
        # boundaries are test stand-ins. No sound routine return is replaced.
        machine.cpu.branch(0x03C0477B)
        assert machine.run(1, quantum=10000) == 'original sound routing byte loaded'
    finally:
        machine.uc.hook_del(hook)


def test_original_getter_and_load_consume_only_the_single_provisional_byte(sound):
    guard = sound.factory_fallback.sound_resources
    before = sound.read(0x0307EB84, 0xA0)
    native_load(sound)
    assert sound.cpu.reg(0) == guard.pointer
    assert sound.cpu.reg(1) == sound.cpu.reg(7) == 0
    assert guard.active and guard.loads == 1
    assert sound.read(0x0307EB84, 0xA0) == before
    assert sound.call(0x03C21620, sound.sound_handle, 0x1706, 0x00100088) == 0
    assert sound.u32(0x00100088) == 1
    assert sound.read(0x03A00000, len(sound.firmware.data)) == sound.firmware.data


@pytest.mark.parametrize('index', [1, 6, 255])
def test_unsupplied_channel_stops_before_reading_placeholder_bytes(sound, index):
    with pytest.raises(Trap, match='unsupported pointer or channel index'):
        native_load(sound, index)
    assert sound.factory_fallback.sound_resources.loads == 0
    assert sound.cpu.reg(7) == 0xA5A5


def test_unverified_getter_caller_does_not_receive_the_provisional_pointer(sound):
    sound.write(0x00100084, b'KEEP')
    with pytest.raises(Trap, match='exact native sound caller'):
        sound.call(0x03C215BC, sound.sound_handle, 0x1706, 0x00100084)
    assert sound.read(0x00100084, 4) == b'KEEP'
    assert not sound.factory_fallback.sound_resources.active


@pytest.mark.parametrize('mutation', ['value', 'load', 'branch', 'wrapper', 'literal', 'record'])
def test_changed_provisional_data_or_native_contract_is_rejected(sound, mutation):
    guard = sound.factory_fallback.sound_resources
    address = {'value': guard.pointer, 'load': LOAD_PC, 'branch': 0x03C04778,
               'wrapper': 0x03C21880, 'literal': 0x03C04884,
               'record': sound.factory_fallback._board_record_guard[0]}[mutation]
    original = sound.read(address, 1)
    sound.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='sound resource1706'):
            guard.validate()
    finally:
        sound.write(address, original)


def test_pointer_change_between_getter_and_native_load_stops(sound):
    native_load(sound, stop=0x03C04780)
    sound.cpu.branch(LOAD_PC | 1)
    sound.cpu.set_reg(1, 0)
    sound.cpu.set_reg(0, sound.cpu.reg(0) + 1)
    with pytest.raises(Trap, match='unsupported pointer or channel index'):
        sound.factory_fallback.sound_resources.load(None, LOAD_PC, 2, None)
    assert sound.factory_fallback.sound_resources.loads == 0


@pytest.mark.parametrize('identifier', [0x1705, 0x1707])
def test_neighboring_unknown_fields_still_trap(sound, identifier):
    with pytest.raises(Trap, match='no typed value'):
        sound.call(0x03C215BC, sound.sound_handle, identifier, 0x00100084)


def test_close_removes_the_owned_observer_and_is_idempotent(sound):
    guard = sound.factory_fallback.sound_resources
    guard.close()
    guard.close()
    assert not guard.hooks


def native_mode_parameters(machine, mode=10):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original sound mask and row consumed')
        uc.emu_stop()
    hook = machine._code_hook(reached, 0x03C0525C)
    try:
        machine.cpu.set_reg(13, 0x00100FC0)
        machine.cpu.set_reg(4, mode)
        machine.cpu.set_reg(5, 0x0307EBE4)
        machine.write(0x0307EBFA, b'\x07\0')
        machine.cpu.branch(0x03C0521D)
        assert machine.run(1, quantum=10000) == 'original sound mask and row consumed'
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('mode', [10, 11])
def test_original_word_mask_and_supplied_row_reads_are_bounded_and_aligned(sound, mode):
    native_mode_parameters(sound, mode)
    guard = sound.factory_fallback.sound_resources
    assert guard.fields[2][0] % 4 == 0
    assert guard.mask_loads == guard.row_loads == 1
    assert sound.cpu.reg(0) == 0
    assert sound.cpu.reg(6) == guard.fields[0][0] + 11 * mode
    assert sound.read(0x0307EBFA, 2) == b'\0\0'  # Original bitfield packing.
    for field, length in ((0x1700, 132), (0x1702, 4)):
        assert sound.call(0x03C21620, sound.sound_handle, field, 0x00100088) == 0
        assert sound.u32(0x00100088) == length
    assert sound.read(0x03A00000, len(sound.firmware.data)) == sound.firmware.data


@pytest.mark.parametrize('mode', [0, 9, 12, 25])
def test_other_sound_modes_cannot_read_provisional_mask_or_zero_storage_prefix(sound, mode):
    with pytest.raises(Trap, match='exact native sound caller'):
        native_mode_parameters(sound, mode)
    assert sound.factory_fallback.sound_resources.mask_loads == 0


@pytest.mark.parametrize('index', [0, 9, 10, 11, 255])
@pytest.mark.parametrize('mode,pc,target_register', [(10, 0x03C05284, 0), (11, 0x03C052C4, 1)])
def test_native_parameter_load_rejects_indices_outside_the_supplied_eleven_byte_row(sound, index, mode, pc, target_register):
    native_mode_parameters(sound, mode)
    sound.cpu.branch(pc | 1)
    sound.cpu.set_reg(0, index)
    if index >= 11:
        with pytest.raises(Trap, match='unsupplied byte'):
            sound.factory_fallback.sound_resources.row_load(None, pc, 2, None)
        assert sound.cpu.reg(0) == index
        return
    def reached(uc, address, size, data):
        machine = sound
        machine.pending = ('stop', 'native row byte loaded')
        uc.emu_stop()
    hook = sound._code_hook(reached, pc + 2)
    try:
        assert sound.run(1, quantum=100) == 'native row byte loaded'
        assert sound.cpu.reg(target_register) == 0
    finally:
        sound.uc.hook_del(hook)


def test_native_row_pointer_cannot_be_redirected_into_zero_storage_padding(sound):
    native_mode_parameters(sound)
    sound.cpu.branch(0x03C05285)
    sound.cpu.set_reg(0, 0)
    sound.cpu.set_reg(6, sound.factory_fallback.sound_resources.fields[0][0])
    with pytest.raises(Trap, match='unsupplied byte'):
        sound.factory_fallback.sound_resources.row_load(None, 0x03C05284, 2, None)


def test_original_signed_row_load_and_producer_publish_the_bounded_two_word_packet(sound):
    native_mode_parameters(sound, 11)
    sound.cpu.set_reg(7, 0x0307EB94)
    sound.write(0x0307EBA2, b'\x07')
    sound.cpu.branch(0x03C052C3)
    def published(uc, address, size, data):
        sound.pending = ('stop', 'original signed sound packet')
        uc.emu_stop()
    hook = sound._code_hook(published, 0x03C413D0)
    try:
        assert sound.run(1, quantum=100) == 'original signed sound packet'
        assert sound.cpu.reg(1) == 2
        assert sound.read(sound.cpu.reg(0), 4) == bytes.fromhex('430200e1')
        assert sound.factory_fallback.sound_resources.signed_requests == 1
    finally:
        sound.uc.hook_del(hook)


@pytest.mark.parametrize('mutation', ['mode', 'argument', 'row'])
def test_signed_sound_authorization_rejects_unverified_context(sound, mutation):
    native_mode_parameters(sound, 11)
    sound.cpu.branch(0x03C029E3)
    sound.cpu.set_reg(14, 0x03C052CD)
    sound.cpu.set_reg(0, 1)
    sound.cpu.set_reg(1, 0)
    if mutation == 'mode':
        sound.cpu.set_reg(4, 10)
    elif mutation == 'argument':
        sound.cpu.set_reg(1, 1)
    else:
        sound.cpu.set_reg(6, sound.cpu.reg(6) - 11)
    guard = sound.factory_fallback.sound_resources
    with pytest.raises(Trap, match='mode-eleven zero row'):
        guard.signed_parameter(None, 0x03C029E2, 2, None)
    assert guard.signed_requests == 0


@pytest.mark.parametrize('full', [False, True])
def test_original_queue_success_or_full_result_controls_one_packet_authorization(sound, full):
    # Original copied queue, critical sections, and memcpy execute unchanged.
    sound.memory.map(MemoryRegion(0, 0x60000, 'original copied queue code', 'rwx', 0))
    sound.write(0, sound.firmware.data[0x507188:0x567188])
    # An isolated disabled IRQ gate; this fixture has no running RTOS/devices.
    sound.memory.map(MemoryRegion(0x06002000, 0x1000, 'fixture IRQ gate', 'rw', 0))
    native_mode_parameters(sound, 11)
    sound.cpu.set_reg(7, 0x0307EB94)
    sound.write(0x0307EBA2, b'\x07')
    slot = 0x0307EC98
    sound.write(0x0307EF98, slot.to_bytes(4, 'little'))
    sound.write(0x0307EF94, (slot + (4 if full else 8)).to_bytes(4, 'little'))
    sound.write(0x0307EF90, bytes(4))  # Isolate enqueue from its later publisher.
    sound.cpu.branch(0x03C052C3)
    def returned(uc, address, size, data):
        sound.pending = ('stop', 'original enqueue returned')
        uc.emu_stop()
    hook = sound._code_hook(returned, 0x03C052CE)
    try:
        assert sound.run(1, quantum=2000) == 'original enqueue returned'
        guard = sound.factory_fallback.sound_resources
        assert guard.signed_requests == 1
        assert guard.signed_candidate is None
        assert guard.signed_enqueued == (0 if full else 1)
        assert guard.signed_queue == ([] if full else [slot])
        assert sound.cpu.reg(0) == (0x10003800 if full else 0)
        if not full:
            assert sound.read(slot, 4) == bytes.fromhex('430200e1')
    finally:
        sound.uc.hook_del(hook)
