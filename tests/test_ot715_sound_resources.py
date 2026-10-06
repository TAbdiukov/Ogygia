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


@pytest.mark.parametrize('identifier', [0x170A])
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
    for field, length in ((0x1700, 288), (0x1702, 4)):
        assert sound.call(0x03C21620, sound.sound_handle, field, 0x00100088) == 0
        assert sound.u32(0x00100088) == length
    assert sound.read(0x03A00000, len(sound.firmware.data)) == sound.firmware.data


@pytest.mark.parametrize('mode', [9, 12, 25])
def test_other_sound_modes_cannot_read_provisional_mask_or_zero_storage_prefix(sound, mode):
    with pytest.raises(Trap, match='exact native sound caller|exact native admitted descriptor'):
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


def native_update_parameters(machine, *, mode=11, index=0, task=0x19A0,
                             event=0x1918, outer_return=None, stop=0x03C02EF4, map_low=True):
    """Isolated native1918 caller/stack, not a replacement sound function."""
    if map_low:
        machine.memory.map(MemoryRegion(0, 0x60000, 'original copied queue code', 'rwx', 0))
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    machine.w32(0x25D4, task)
    stack, packet = 0x03090000, 0x03001000
    machine.cpu.set_reg(13, stack)
    machine.cpu.set_reg(4, 0x0307EB94)
    machine.cpu.set_reg(5, 0x0307EB84)
    machine.cpu.set_reg(6, 0)
    machine.cpu.set_reg(7, 1)
    machine.w32(stack + 0x10, packet)
    machine.write(packet + 12, event.to_bytes(2, 'little'))
    machine.write(0x0307EB98, bytes((mode,)))
    machine.write(0x0307EB9B, b'\x08')
    machine.write(0x0307EBA1, bytes((3, index)))
    machine.write(0x0307EBE1, b'\x03')
    machine.write(0x0307EBF8, b'\0\x83\0\0')

    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original1918 sound update reached')
        uc.emu_stop()

    hook = machine._code_hook(reached, stop)
    def altered_caller(uc, address, size, data):
        machine.cpu.set_reg(14, outer_return)
    caller_hook = (machine._code_hook(altered_caller, 0x03C02ED4)
                   if outer_return is not None else None)
    try:
        machine.cpu.branch(0x03C045BD)
        assert machine.run(1, quantum=2000) == 'original1918 sound update reached'
    finally:
        machine.uc.hook_del(hook)
        if caller_hook is not None: machine.uc.hook_del(caller_hook)


def test_original1918_caller_consumes_existing_mode11_signed_column_zero(sound):
    native_update_parameters(sound)
    guard = sound.factory_fallback.sound_resources
    assert sound.cpu.reg(0) == 0  # The actual LDRSB result, not a supplied return.
    assert sound.cpu.reg(1) == guard.fields[0][0] + 121
    assert guard.update_candidate['reads'] == [0] and guard.update_reads == 1
    assert guard.signed_requests == guard.signed_enqueued == 0
    assert sound.read(0x03A00000, len(sound.firmware.data)) == sound.firmware.data


@pytest.mark.parametrize('arguments', [dict(mode=10), dict(mode=12), dict(index=1),
                                     dict(index=7), dict(task=0x19A1), dict(event=0x1919)])
def test_other_updates_cannot_receive_mode11_zero_row(sound, arguments):
    with pytest.raises(Trap, match='exact native1918 mode11 index-zero caller'):
        native_update_parameters(sound, **arguments)
    assert sound.factory_fallback.sound_resources.update_candidate is None
    assert sound.factory_fallback.sound_resources.update_reads == 0


@pytest.mark.parametrize('outer_return', [0x03C04EBD, 0x03C044F1, 0x00100001])
def test_other_native_outer_callers_cannot_reuse1918_update_authorization(sound, outer_return):
    with pytest.raises(Trap, match='exact native1918 mode11 index-zero caller'):
        native_update_parameters(sound, outer_return=outer_return)
    assert sound.factory_fallback.sound_resources.update_candidate is None


@pytest.mark.parametrize('mutation', ['pointer', 'column', 'code', 'literal', 'caller'])
def test_native1918_update_rejects_changed_row_or_original_contract(sound, mutation):
    native_update_parameters(sound)
    guard = sound.factory_fallback.sound_resources
    if mutation in ('code', 'literal'):
        address = 0x03C02F72 if mutation == 'code' else 0x03C03034
        original = sound.read(address, 1)
        sound.write(address, bytes((original[0] ^ 1,)))
        try:
            with pytest.raises(Trap, match='native update code changed'):
                guard.validate()
        finally:
            sound.write(address, original)
        return
    sound.cpu.branch(0x03C02F73)
    sound.cpu.set_reg(3, 10)
    if mutation == 'pointer': sound.cpu.set_reg(1, guard.fields[0][0])
    elif mutation == 'column': sound.cpu.set_reg(3, 9)
    else: sound.cpu.set_reg(13, sound.cpu.reg(13) + 4)
    with pytest.raises(Trap, match='unsupplied row or column|native caller continuation'):
        guard.update_row_load(None, 0x03C02F72, 2, None)
    assert guard.update_reads == 1


@pytest.mark.parametrize('full', [False, True])
def test_original1918_signed_producer_requires_successful_copied_queue_and_return(sound, full):
    native_update_parameters(sound)
    sound.memory.map(MemoryRegion(0x06002000, 0x1000, 'fixture IRQ gate', 'rw', 0))
    slot = 0x0307EC98
    sound.w32(0x0307EF98, slot)
    sound.w32(0x0307EF94, slot + (10 if full else 32))
    sound.w32(0x0307EF90, 0)
    def returned(uc, address, size, data):
        sound.pending = ('stop', 'original1918 update returned')
        uc.emu_stop()
    hook = sound._code_hook(returned, 0x03C045C6)
    try:
        assert sound.run(1, quantum=2000) == 'original1918 update returned'
        guard = sound.factory_fallback.sound_resources
        assert guard.update_reads == 2 and guard.updates == 1
        assert guard.update_candidate is guard.signed_candidate is None
        assert guard.signed_requests == 1
        assert guard.signed_enqueued == (0 if full else 1)
        assert guard.signed_queue == ([] if full else [slot + 6])
        assert sound.read(slot, 6) == bytes.fromhex('5e0300830000')
        if not full: assert sound.read(slot + 6, 4) == bytes.fromhex('430200e1')
    finally:
        sound.uc.hook_del(hook)


def test_another_native_signed_producer_cannot_take_suspended_update_token(sound):
    native_update_parameters(sound)
    guard = sound.factory_fallback.sound_resources
    candidate = guard.update_candidate
    candidate['signed'] = True
    candidate['token'] = 0x0307ECAC
    guard.update_tokens[candidate['token']] = dict(generation=(1, 9), returned=False, completed=False)
    # Isolate an independently recognized initialization producer's successful
    # copied stack. Both ordinary callers are native-tested above; ownership
    # must stay with the exact1918 producer stack while tasks are suspended.
    other_stack, slot = candidate['stack'] + 0x100, 0x0307ECB0
    guard.signed_candidate = (other_stack, False)
    sound.cpu.set_reg(13, other_stack - 40)
    sound.cpu.set_reg(4, slot)
    sound.cpu.branch(0x57C7)
    sound.w32(other_stack - 36, other_stack - 8)
    sound.w32(other_stack - 32, 2)
    sound.w32(other_stack - 12, 0x03C02A01)
    sound.write(slot, bytes.fromhex('430200e1'))
    guard.parameter_copied(None, 0x57C6, 2, None)
    assert guard.signed_queue == [slot] and guard.signed_candidate == (other_stack, True)
    assert candidate['token'] == 0x0307ECAC and slot not in guard.update_tokens


def native_volume_update(machine, *, flag=8, mutate=None, stop=0x03C02EF4):
    """Execute the original190F primary+1 calculation and signed-row path.

    Only an already-dispatched component and its outer stack are isolated;
    the producer's arithmetic, getter, loads, packer and queue stay native.
    """
    machine.memory.map(MemoryRegion(0, 0x60000, 'original copied queue code', 'rwx', 0))
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    machine.w32(0x25D4, 0x19A0)
    stack, packet, entity = 0x03090000, 0x03001000, 0x03C45844
    control = machine.u32(entity + 8)
    machine.write(0x0307EC1C, b'\1')
    machine.w32(0x030E2244, entity)
    machine.write(control + 4, b'\3')
    machine.w32(control + 8, packet)
    machine.write(packet + 12, b'\x0f\x19')
    machine.write(packet + 16, b'\0\6\3')
    machine.w32(stack + 4, 3)
    machine.w32(stack + 8, packet)
    machine.w32(stack + 16, entity)
    machine.write(0x0307EB89, b'\0\0\3')
    machine.write(0x0307EB98, b'\x0b')
    machine.write(0x0307EB9B, b'\x08')
    machine.write(0x0307EB9E, b'\xff\xff')
    machine.write(0x0307EBA1, b'\3\7')
    machine.write(0x0307EBA5, bytes((flag,)))
    machine.write(0x0307EBE1, b'\1')
    machine.write(0x0307EBF8, b'\0\x83\0\0')
    machine.write(0x0307EC04, b'\6\3')
    machine.cpu.set_reg(13, stack)
    for reg, value in {1: 1, 4: 0x0307EB94, 5: 0x0307EB84,
                       6: 0x0307EC04, 7: 0x0307EB84}.items():
        machine.cpu.set_reg(reg, value)

    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original190F update reached')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    def altered_context(uc, address, size, data):
        mutate(machine, stack, packet, control)
    mutation_hook = machine._code_hook(altered_context, 0x03C02ED4) if mutate else None
    try:
        machine.cpu.branch(0x03C04DB1)
        assert machine.run(1, quantum=2000) == 'original190F update reached'
    finally:
        machine.uc.hook_del(hook)
        if mutation_hook is not None:
            machine.uc.hook_del(mutation_hook)


@pytest.mark.parametrize('flag,second', [(0, 10), (0x8A, 8)])
def test_native190F_update_reuses_existing_row_and_both_original_maximum_branches(sound, flag, second):
    protected = sound.read(0x03A00000, len(sound.firmware.data))
    native_volume_update(sound, flag=flag)
    guard = sound.factory_fallback.sound_resources
    assert sound.cpu.reg(5) == 7 and sound.cpu.reg(0) == 0
    assert guard.update_candidate['reads'] == [7]
    assert guard.update_candidate['generation'] is None
    assert guard.update_candidate['second'] == second
    sound.memory.map(MemoryRegion(0x06002000, 0x1000, 'fixture IRQ gate', 'rw', 0))
    slot = 0x0307EC98
    sound.w32(0x0307EF98, slot)
    sound.w32(0x0307EF94, slot + 32)
    sound.w32(0x0307EF90, 0)
    def returned(uc, address, size, data):
        sound.pending = ('stop', 'native190F update returned')
        uc.emu_stop()
    hook = sound._code_hook(returned, 0x03C04DF6)
    try:
        assert sound.run(1, quantum=2000) == 'native190F update returned'
    finally:
        sound.uc.hook_del(hook)
    assert guard.update_reads == 2 and guard.updates == 1
    assert guard.update_candidate is guard.signed_candidate is None
    assert sound.read(slot + 6, 4) == bytes.fromhex('430200e1')
    assert guard.update_tokens[slot + 6] == dict(generation=None, returned=True, completed=False)
    guard.parameter_completed(slot + 6)
    assert not guard.update_tokens and guard.update_completions == 1
    assert sound.read(0x03A00000, len(sound.firmware.data)) == protected


@pytest.mark.parametrize('address,value', [
    (0x25D4, (0x19A1).to_bytes(4, 'little')),
    (0x0300100C, b'\x18\x19'), (0x03001010, b'\0\5\3'),
    (0x0307EB89, b'\1'), (0x0307EB8A, b'\1'), (0x0307EB8B, b'\2'),
    (0x0307EB98, b'\x0c'), (0x0307EB9B, b'\7'), (0x0307EB9E, b'\0\0'),
    (0x0307EBA1, b'\0'), (0x0307EBA2, b'\0'), (0x0307EBE1, b'\3'),
    (0x03007F34, b'\2'), (0x03007F38, (0x03001020).to_bytes(4, 'little')),
    (0x03090004, b'\2\0\0\0'),
])
def test_native_volume_update_rejects_unowned_or_unsupported_context(sound, address, value):
    def mutate(machine, stack, packet, control):
        machine.write(address, value)
    with pytest.raises(Trap, match='native190F mode11 column-seven caller'):
        native_volume_update(sound, mutate=mutate)
    assert sound.factory_fallback.sound_resources.update_candidate is None
