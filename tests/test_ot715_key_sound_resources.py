"""Original key-tone row selection and packing; no audio or GUI return stub."""
import pytest

from ot715.key_sound_resources import LOAD_PC, RESULT_PC, KEY_SOUND_PARAMETERS, SOUND_BASE
from phoneemu.errors import Trap
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def key_sound(abi):
    handle = open_tag(abi, 0x17)
    abi.write(0x03084656, handle.to_bytes(2, 'little'))
    abi.key_sound_handle = handle
    return abi


def native_pack(machine, *, row=0, state=0, selector=0, stop=RESULT_PC):
    stack = 0x00100FC0
    machine.write(SOUND_BASE + 8, bytes((selector, row, row)))
    machine.write(SOUND_BASE + 0x5D, b'\3')
    machine.write(SOUND_BASE + 0x78, b'X' * 8)
    machine.write(SOUND_BASE + 0x1E, b'X')
    machine.write(stack, bytes(4) + state.to_bytes(4, 'little'))
    machine.cpu.set_reg(7, SOUND_BASE)
    machine.cpu.set_reg(13, stack)
    # Start after the native message ownership/state retrieval boundaries.
    # All selector branches, row selection, wrapper/getter, byte loads and
    # parameter stores run from the unchanged external original image.
    machine.cpu.branch(0x03C04B9D)

    def reached(uc, address, size, data):
        machine.pending = ('stop', 'original key sound parameters packed')
        uc.emu_stop()

    hook = machine._code_hook(reached, stop)
    try:
        assert machine.run(1, quantum=10000) == 'original key sound parameters packed'
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('state', [0, 3])
@pytest.mark.parametrize('selector', [0, 1])
def test_original_row_zero_getter_and_packing_repeat_without_guest_patches(key_sound, state, selector):
    guard = key_sound.factory_fallback.key_sound_resources
    for expected in (1, 2):
        native_pack(key_sound, state=state, selector=selector)
        assert key_sound.read(SOUND_BASE + 0x78, 8) == KEY_SOUND_PARAMETERS[selector]
        assert key_sound.read(SOUND_BASE + 0x1E, 1) == b'\0'
        assert guard.loads == guard.packed == expected
        assert guard._call is None
        assert key_sound.cpu.reg(13) == 0x00100FC0
    assert key_sound.call(0x03C21620, key_sound.key_sound_handle, 0x1708 + selector, 0x00100088) == 0
    assert key_sound.u32(0x00100088) == 7
    assert_virtual_nor_views(key_sound)


@pytest.mark.parametrize('row', [1, 7, 255])
@pytest.mark.parametrize('selector', [0, 1])
def test_unsupplied_rows_stop_before_native_loads(key_sound, row, selector):
    with pytest.raises(Trap, match='row-zero caller'):
        native_pack(key_sound, row=row, selector=selector)
    guard = key_sound.factory_fallback.key_sound_resources
    assert guard.loads == guard.packed == 0
    assert key_sound.read(SOUND_BASE + 0x78, 8) == b'X' * 8


@pytest.mark.parametrize('selector', [2, 7, 255])
def test_other_original_table_selection_still_stops(key_sound, selector):
    with pytest.raises(Trap):
        native_pack(key_sound, selector=selector)
    assert key_sound.factory_fallback.key_sound_resources.loads == 0


@pytest.mark.parametrize('resource', [0x1708, 0x1709])
def test_length_does_not_authorize_direct_getter(key_sound, resource):
    assert key_sound.call(0x03C21620, key_sound.key_sound_handle, resource, 0x00100088) == 0
    key_sound.write(0x00100084, b'KEEP')
    with pytest.raises(Trap, match='exact native getter caller'):
        key_sound.call(0x03C215BC, key_sound.key_sound_handle, resource, 0x00100084)
    assert key_sound.read(0x00100084, 4) == b'KEEP'
    assert key_sound.factory_fallback.key_sound_resources._call is None


@pytest.mark.parametrize('mutation', ['data', 'record', 'selector', 'load', 'store', 'wrapper', 'literal'])
def test_modified_data_or_native_contract_stops(key_sound, mutation):
    guard = key_sound.factory_fallback.key_sound_resources
    address = {'data': guard.pointer, 'record': guard.record[0],
               'selector': 0x03C04BB2, 'load': LOAD_PC, 'store': 0x03C04C44,
               'wrapper': 0x03C21880, 'literal': 0x03C4652C}[mutation]
    value = key_sound.read(address, 1)
    key_sound.write(address, bytes((value[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='key sound1708'):
            guard.validate()
    finally:
        key_sound.write(address, value)


def test_changed_row_pointer_is_rejected_before_byte_load(key_sound):
    native_pack(key_sound, stop=0x03C04C28)
    guard = key_sound.factory_fallback.key_sound_resources
    key_sound.cpu.set_reg(1, guard.pointer + 7)
    key_sound.cpu.branch(LOAD_PC | 1)
    with pytest.raises(Trap, match='byte-load pointer'):
        guard.load(None, LOAD_PC, 2, None)
    assert guard.loads == 0


def test_alternate_table_pointer_cannot_be_substituted_with_primary_pointer(key_sound):
    native_pack(key_sound, selector=1, stop=LOAD_PC)
    guard = key_sound.factory_fallback.key_sound_resources
    key_sound.cpu.set_reg(0, guard.pointers[8])
    key_sound.cpu.set_reg(1, guard.pointers[8])
    with pytest.raises(Trap, match='byte-load pointer'):
        guard.load(None, LOAD_PC, 2, None)


def test_selector_cannot_change_during_an_authorized_row_consumption(key_sound):
    native_pack(key_sound, selector=1, stop=LOAD_PC)
    key_sound.write(SOUND_BASE + 8, b'\0')
    with pytest.raises(Trap, match='consumer selector changed'):
        key_sound.factory_fallback.key_sound_resources.load(None, LOAD_PC, 2, None)


def test_alternate_row_corruption_is_rejected(key_sound):
    guard = key_sound.factory_fallback.key_sound_resources
    key_sound.write(guard.pointers[9] + 6, b'\1')
    with pytest.raises(Trap, match='key sound1709.*row-zero policy'):
        guard.validate()


def test_changed_native_output_is_rejected(key_sound):
    native_pack(key_sound, stop=0x03C04C68)
    guard = key_sound.factory_fallback.key_sound_resources
    key_sound.write(SOUND_BASE + 0x78, b'\4')
    key_sound.write(SOUND_BASE + 0x1E, b'\0')
    key_sound.cpu.branch(RESULT_PC | 1)
    with pytest.raises(Trap, match='parameter packing changed'):
        guard.result(None, RESULT_PC, 2, None)
    assert guard.packed == 0


def test_alignment_and_native_lengths_of_other_resources_remain_valid(key_sound):
    fallback = key_sound.factory_fallback
    assert fallback.sound_resources.fields[2][0] % 4 == 0
    assert fallback.sound_resources.fields[2][1] == 4
    assert all(record['node'] % 4 == 0 for record in fallback.records)
    assert fallback.panel_field[0] % 4 == 0
    assert fallback.clock_fields[1][0] % 4 == 0


def test_close_is_idempotent(key_sound):
    guard = key_sound.factory_fallback.key_sound_resources
    guard.close()
    guard.close()
    assert not guard.hooks


@pytest.mark.parametrize('packed,selector,source', [
    (0, 0, KEY_SOUND_PARAMETERS[0]), (1, None, None),
    (1, True, KEY_SOUND_PARAMETERS[1]), (1, 0, KEY_SOUND_PARAMETERS[1]),
    (1, 1, b'forged!!'), (-1, None, None),
])
def test_saved_last_packed_source_cannot_authorize_another_native_unit(
        key_sound, packed, selector, source):
    guard = key_sound.factory_fallback.key_sound_resources
    guard.packed, guard.last_selector, guard.last_source = packed, selector, source
    with pytest.raises(Trap, match='last native packed row ownership'):
        guard.validate()


def test_restored_code_cache_cannot_authorize_a_changed_native_packer(key_sound):
    guard = key_sound.factory_fallback.key_sound_resources
    address = LOAD_PC
    key_sound.write(address, bytes((key_sound.read(address, 1)[0] ^ 1,)))
    guard.code = [(address, key_sound.read(address, 1))]
    with pytest.raises(Trap, match='native code changed'):
        guard.validate()
