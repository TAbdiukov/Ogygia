"""Optional lookup changes preserve the sorted dispatcher's observable work."""
import ctypes
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu import native_hooks as module
from test_sparse_code_hooks import core, dispatcher


@pytest.fixture(params=['sorted', 'hash'])
def sparse(request, monkeypatch):
    path = os.environ.get('PHONEEMU_TEST_NATIVE_DLL')
    if path:
        monkeypatch.setattr(module, '_candidate_paths', lambda: iter((Path(path),)))
    helper = module.NativeHooks('auto')
    if not helper.sparse_code_available:
        pytest.skip('optional native sparse-code export unavailable')
    if request.param == 'hash' and not helper.sparse_code_hash_available:
        pytest.skip('optional native sparse-code hash export unavailable')
    if request.param == 'sorted':
        original = helper.library

        class OlderHelper:
            def __getattr__(self, name):
                if name in ('phoneemu_sparse_code_hash_size', 'phoneemu_sparse_code_hash_filter'):
                    raise AttributeError(name)
                return getattr(original, name)

        monkeypatch.setattr(module, '_load_library', lambda: (OlderHelper(), helper.path))
    machine = core('native')
    result = dispatcher(machine)
    assert (result._buckets is not None) == (request.param == 'hash')
    return result


def dispatch(sparse, address, size=4):
    library = sparse.helper.library
    callback = (library.phoneemu_sparse_code_hash_filter if sparse._buckets is not None
                else library.phoneemu_sparse_code_filter)
    callback(None, address, size, ctypes.byref(sparse._state))


def test_zero_full_u64_and_colliding_keys_are_exact(sparse):
    addresses = [0, 1, 0xFFFFFFFFFFFFFFFF, 0x100000000, 0xFFFFFFFF00000000]
    target = module.SparseCodeHooks._hash_index(0)
    candidate = 2
    while len(addresses) < 12:
        if module.SparseCodeHooks._hash_index(candidate) == target:
            addresses.append(candidate)
        candidate += 2
    calls = []
    for address in addresses:
        sparse.add(address, lambda uc, pc, size, data: calls.append((pc, size, data)), address)
    sparse.reset_meter()
    for address in reversed(addresses):
        dispatch(sparse, address, 2)
    dispatch(sparse, 0xDEADBEEF)
    assert calls == [(address, 2, address) for address in reversed(addresses)]
    assert sparse.instruction_entries == len(addresses) + 1
    assert sparse.meter_snapshot()['last_address'] == 0xDEADBEEF


def test_live_other_pc_addition_keeps_order_and_closed_head(sparse):
    calls = []
    first = None

    def callback(uc, pc, size, data):
        calls.append('first')
        first.close()
        sparse.add(0x1004, lambda *args: calls.append('new-other'))
        sparse.add(pc, lambda *args: calls.append('new-same'))

    first = sparse.add(0x1000, callback)
    sparse.add(0x1000, lambda *args: calls.append('second'))
    sparse.add(0x1004, lambda *args: calls.append('other'))
    sparse.uc._hook_exception = None
    dispatch(sparse, 0x1000)
    dispatch(sparse, 0x1004)
    dispatch(sparse, 0x1000)
    assert sparse.uc._hook_exception is None
    assert calls == ['first', 'second', 'new-same', 'other', 'new-other', 'second', 'new-same']


def test_capacity_remains_1024_distinct_full_width_addresses(sparse):
    calls = []
    addresses = [0xFEDCBA9800000000 + i * 0x100000003 for i in range(1024)]
    for address in reversed(addresses):
        sparse.add(address, lambda uc, pc, *args: calls.append(pc))
    with pytest.raises(ValueError, match='address limit'):
        sparse.add(0x1000, lambda *args: None)
    for address in addresses:
        dispatch(sparse, address)
    assert calls == addresses


def test_reentrant_dispatch_rejects_before_later_callback_and_admission(sparse):
    calls = []

    def reenter(*args):
        calls.append('first')
        dispatch(sparse, 0x1000)

    sparse.add(0x1000, reenter)
    sparse.add(0x1000, lambda *args: calls.append('later'))
    sparse.reset_meter()
    dispatch(sparse, 0x1000)
    assert isinstance(sparse.uc._hook_exception, RuntimeError)
    assert 'Reentrant sparse-code' in str(sparse.uc._hook_exception)
    assert calls == ['first']
    assert sparse.instruction_entries == 0
    assert not sparse.meter_snapshot()['last_seen_admitted']


def test_original_guest_instruction_and_live_hook_addition(sparse):
    calls = []

    def first(uc, pc, *args):
        calls.append(pc)
        uc.hook_add(UC_HOOK_CODE, lambda uc, pc, *args: calls.append(pc),
                    begin=0x1004, end=0x1004)

    sparse.uc.hook_add(UC_HOOK_CODE, first, begin=0x1000, end=0x1000)
    sparse.uc.emu_start(0x1000, 0, count=2)
    assert calls == [0x1000, 0x1004]
    assert sparse.uc.reg_read(module.arm_const.UC_ARM_REG_R0) == 2
