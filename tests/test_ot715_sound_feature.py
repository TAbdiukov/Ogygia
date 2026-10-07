"""Native missing-feature mask test and inactive return, without a sound stub."""
import pytest

from ot715.sound_feature import LOAD_PC, SOUND_BASE
from phoneemu.errors import Trap
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def feature(abi):
    handle = open_tag(abi, 0x10)
    abi.write(0x0308464C, handle.to_bytes(2, 'little'))
    abi.feature_handle = handle
    return abi


def native_feature(machine, *, mode=11, cached=0, outer=0x03C054DB, stop=0x03C054DA):
    machine.write(SOUND_BASE + 0x14, bytes((mode,)))
    machine.write(SOUND_BASE + 0x10, bytes((cached, 9)))
    machine.cpu.set_reg(0, 1)
    machine.cpu.set_reg(13, 0x00100FC0)
    machine.cpu.set_reg(14, outer)
    machine.cpu.branch(0x03C03809)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original sound feature return')
        uc.emu_stop()

    hook = machine._code_hook(returned, stop)
    try:
        assert machine.run(1, quantum=10000) == 'original sound feature return'
    finally:
        machine.uc.hook_del(hook)


def test_original_word_bit_test_returns_with_cached_feature_inactive(feature):
    # The shared isolated ABI fixture only stands in for the two resource
    # mutex boundaries. Original sound code, getter, LDR and branch all run.
    guard = feature.factory_fallback.sound_feature
    assert guard.pointer % 4 == 0
    native_feature(feature)
    assert guard.loads == guard.branches == 1
    assert not guard.active
    assert feature.read(SOUND_BASE + 0x10, 2) == b'\0\x09'
    assert feature.cpu.reg(13) == 0x00100FC0
    assert feature.cpu.reg(0) == 0
    assert feature.call(0x03C21620, feature.feature_handle, 0x100E, 0x00100088) == 0
    assert feature.u32(0x00100088) == 4
    assert_virtual_nor_views(feature)


@pytest.mark.parametrize('mode', [0, 12])
def test_other_mode_cannot_consume_the_placeholder_mask(feature, mode):
    with pytest.raises(Trap, match='inactive mode-eleven consumer|exact native admitted descriptor'):
        native_feature(feature, mode=mode)
    assert feature.factory_fallback.sound_feature.loads == 0


def test_native_mode_ten_bypasses_the_feature_resource_without_using_provisional_data(feature):
    # Its original ROM kind is nine, so C0381A skips the getter entirely.
    native_feature(feature, mode=10)
    guard = feature.factory_fallback.sound_feature
    assert guard.loads == guard.branches == 0
    assert not guard.active


@pytest.mark.parametrize('cached', [1, 2, 255])
def test_active_or_unknown_cached_feature_cannot_be_disabled_by_provisional_data(feature, cached):
    with pytest.raises(Trap, match='inactive mode-eleven consumer'):
        native_feature(feature, cached=cached)
    assert feature.factory_fallback.sound_feature.loads == 0
    assert feature.read(SOUND_BASE + 0x10, 1) == bytes((cached,))


def test_other_outer_caller_is_rejected_before_returning_the_word(feature):
    with pytest.raises(Trap, match='exact native sound caller'):
        native_feature(feature, outer=0x03C052AF)
    assert feature.factory_fallback.sound_feature.loads == 0


def test_direct_getter_does_not_receive_the_provisional_word(feature):
    feature.write(0x00100084, b'KEEP')
    with pytest.raises(Trap, match='sound feature100E'):
        feature.call(0x03C215BC, feature.feature_handle, 0x100E, 0x00100084)
    assert feature.read(0x00100084, 4) == b'KEEP'


@pytest.mark.parametrize('mutation', ['data', 'load', 'branch', 'wrapper', 'literal', 'kind-table', 'metadata', 'record'])
def test_changed_value_or_native_contract_is_rejected(feature, mutation):
    guard = feature.factory_fallback.sound_feature
    address = {'data': guard.pointer, 'load': LOAD_PC, 'branch': 0x03C0382A,
               'wrapper': 0x03C21838, 'literal': 0x03C03880,
               'kind-table': 0x03C46636, 'metadata': 0x03F0BFB8 + 38,
               'record': guard.record[0]}[mutation]
    original = feature.read(address, 1)
    feature.write(address, bytes((original[0] ^ 1,)))
    try:
        with pytest.raises(Trap, match='sound feature100E'):
            guard.validate()
    finally:
        feature.write(address, original)


def test_changed_word_pointer_is_rejected_before_load(feature):
    native_feature(feature, stop=0x03C03822)
    feature.cpu.set_reg(1, 1)
    feature.cpu.set_reg(0, feature.cpu.reg(0) + 4)
    feature.cpu.branch(LOAD_PC | 1)
    with pytest.raises(Trap, match='word pointer changed'):
        feature.factory_fallback.sound_feature.load(None, LOAD_PC, 2, None)
    assert feature.factory_fallback.sound_feature.loads == 0


def test_neighboring_unknown_field_remains_unknown(feature):
    with pytest.raises(Trap, match='no typed value'):
        feature.call(0x03C215BC, feature.feature_handle, 0x100D, 0x00100084)


def test_close_is_idempotent(feature):
    guard = feature.factory_fallback.sound_feature
    guard.close()
    guard.close()
    assert not guard.hooks
