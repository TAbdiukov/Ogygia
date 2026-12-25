"""Passive native RAM counting preserves original stores and observations."""
import ctypes
import gc
import weakref

import pytest
from unicorn import UC_HOOK_MEM_WRITE, UC_MEM_WRITE
from unicorn.unicorn_py3 import unicorn as binding

from phoneemu.machine import CoreMachine
from phoneemu.memory_write_counter import create


PC, BASE = 0x1000, 0x3000
PROOF = b'ownershipproof!!'


class Counter:
    def __init__(self, *, size=16, value=0, callback=None, callback_kind=None, fixed_span=False):
        self.core = CoreMachine(native_hooks='native', grouped_pending_hooks=True,
                                sparse_code_hooks=True)
        self.uc, self.hooks = self.core.uc, self.core.cpu.native_hooks
        self.uc.mem_map(PC, 0x1000)
        # ARM STR r0,[r1]; STRB r0,[r1]; STRH r0,[r1]; STRD r0,r1,[r2].
        self.uc.mem_write(PC, bytes.fromhex('000081e50000c1e5b000c1e1f000c2e1'))
        self.ram = (ctypes.c_ubyte*0x2000)()
        self.uc.mem_map_ptr(BASE, 0x2000, 7, ctypes.addressof(self.ram))
        self.proof = (ctypes.c_ubyte*len(PROOF)).from_buffer(self.ram, 0x1000)
        self.proof[:] = PROOF
        self.rows = []
        self.native = create(self.hooks, self.uc, callback or self.observe,
            begin=BASE, size=size, value=value, callback_kind=callback_kind, fixed_span=fixed_span)
        if self.native is None:
            pytest.skip('optional native RAM-write counter is unavailable')
        if fixed_span:
            self.native.resume()
        else:
            self.native.prepare(((self.proof, PROOF),), owners=(self.ram,))

    def observe(self, uc, access, address, width, stored, unused):
        self.rows.append((access, address, width, stored, self.native.value))
        if self.native.value != (1 << 64)-1:
            self.native.value += 1

    def store(self, *, offset=0, width=4, value=0x76543210):
        self.core.cpu.set_reg(0, value)
        self.core.cpu.set_reg(1, BASE+offset)
        self.core.cpu.branch(PC+{4:0, 1:4, 2:8}[width])
        self.core.cpu.run(1)


@pytest.mark.parametrize('width', [1, 2, 4])
def test_every_guest_store_executes_with_original_memory_registers_flags_and_work(width):
    counter = Counter()
    before = counter.core.cpu.snapshot()
    for index in range(8):
        counter.store(offset=(index % (16//width))*width, width=width,
                      value=0x76543210+index)
        address = BASE+(index % (16//width))*width
        assert bytes(counter.uc.mem_read(address, width)) == (
            (0x76543210+index) & ((1 << (8*width))-1)).to_bytes(width, 'little')
        assert counter.core.cpu.reg(0) == 0x76543210+index
        assert counter.core.cpu.reg(1) == address
        assert counter.core.cpu.cpsr == before['cpsr'] & ~32
    assert counter.native.value == counter.native.accepted == 8
    assert not counter.rows
    assert counter.core.cpu.reg(15) == PC+{4:0, 1:4, 2:8}[width]+4


def test_shared_count_is_visible_at_same_prewrite_position_to_later_observer():
    counter = Counter()
    seen = []
    counter.uc.hook_add(UC_HOOK_MEM_WRITE, lambda *args: seen.append((
        counter.native.value, bytes(counter.uc.mem_read(BASE, 4)))), begin=BASE, end=BASE+15)
    counter.store()
    assert seen == [(1, b'\0'*4)]
    assert bytes(counter.uc.mem_read(BASE, 4)) == bytes.fromhex('10325476')
    assert not counter.rows


def test_actual_python_barrier_can_revoke_future_native_stores():
    counter = Counter()
    seen = []
    def before(kind):
        seen.append((kind, counter.native.value))
        counter.native.revoke()
    counter.hooks.set_python_callback_barrier(before)
    counter.uc.hook_add(UC_HOOK_MEM_WRITE, lambda *args: None, begin=BASE, end=BASE+15)
    counter.store(value=1)
    counter.store(value=2)
    assert counter.native.accepted == 1 and counter.native.value == 2
    assert len(counter.rows) == 1 and counter.rows[0][4] == 1
    assert seen[0] == ('observer', 1)
    assert bytes(counter.uc.mem_read(BASE, 4)) == b'\2\0\0\0'


@pytest.mark.parametrize('index', range(len(PROOF)))
def test_each_live_proof_byte_is_rechecked_without_cached_result(index):
    counter = Counter()
    counter.store(value=1)
    counter.proof[index] ^= 1
    counter.store(value=2)
    assert counter.native.accepted == 1 and len(counter.rows) == 1
    counter.proof[index] ^= 1
    counter.store(value=3)
    assert counter.native.accepted == 2 and len(counter.rows) == 1
    assert counter.native.value == 3
    assert bytes(counter.uc.mem_read(BASE, 4)) == b'\3\0\0\0'


def test_original_guest_store_into_proof_memory_revokes_next_admission():
    counter = Counter()
    counter.store(value=1)
    counter.core.cpu.set_reg(0, counter.proof[0] ^ 1)
    counter.core.cpu.set_reg(1, BASE+0x1000)
    counter.core.cpu.branch(PC+4)  # The original STRB changes live ownership.
    counter.core.cpu.run(1)
    assert bytes(counter.uc.mem_read(BASE+0x1000, len(PROOF))) != PROOF
    assert counter.native.accepted == 1
    counter.store(value=2)
    assert counter.native.accepted == 1 and len(counter.rows) == 1
    assert counter.native.value == 2


def test_direct_host_memory_write_keeps_existing_unicorn_observation_semantics():
    counter = Counter()
    counter.uc.mem_write(BASE, b'abcd')
    assert bytes(counter.uc.mem_read(BASE, 4)) == b'abcd'
    assert counter.native.value == counter.native.accepted == 0 and not counter.rows


def test_all_sixteen_proofs_are_live_and_retained_until_replaced_or_closed():
    counter = Counter()
    proofs = [(ctypes.c_ubyte*2)(index, index+1) for index in range(16)]
    refs = [weakref.ref(proof) for proof in proofs]
    counter.native.prepare(((proof, bytes(proof)) for proof in proofs))
    del proofs
    gc.collect()
    assert all(ref() is not None for ref in refs)
    counter.store()
    refs[-1]()[1] ^= 1
    counter.store()
    assert counter.native.accepted == 1 and len(counter.rows) == 1
    counter.native.close()
    gc.collect()
    assert all(ref() is None for ref in refs)


@pytest.mark.parametrize('offset,width,native', [(0, 4, True), (12, 4, True),
    (15, 1, True), (14, 2, True), (15, 2, False), (14, 4, False),
    (16, 1, False), (-1, 1, False)])
@pytest.mark.parametrize('fixed_span', [False, True])
def test_bounded_span_including_overlap_uses_original_fallback(offset, width, native, fixed_span):
    counter = Counter(fixed_span=fixed_span)
    if offset < 0:
        # Directly exercise the installed callback for an out-of-range start;
        # Unicorn's range selector ordinarily omits that observer entirely.
        function = (counter.hooks.library.phoneemu_counted_fixed_ram_write_filter if fixed_span
                    else counter.hooks.library.phoneemu_counted_memory_write_filter)
        function(counter.uc._uch,
            UC_MEM_WRITE, BASE+offset, width, 3, ctypes.byref(counter.native._state))
    else:
        counter.store(offset=offset, width=width, value=3)
    # A store beginning exactly at end belongs outside this observer hook.
    if offset == 16:
        assert not counter.rows and counter.native.accepted == 0
    else:
        assert counter.native.accepted == int(native)
        assert len(counter.rows) == int(not native)


@pytest.mark.parametrize('width,native', [(0, False), (8, True), (9, False), (-1, False)])
def test_native_width_boundaries_preserve_callback_signature(width, native):
    counter = Counter()
    counter.hooks.library.phoneemu_counted_memory_write_filter(counter.uc._uch,
        UC_MEM_WRITE, BASE, width, 0x1234, ctypes.byref(counter.native._state))
    assert counter.native.accepted == int(native)
    assert len(counter.rows) == int(not native)
    if not native:
        assert counter.rows[0][:4] == (UC_MEM_WRITE, BASE, width, 0x1234)


def test_uint64_max_falls_back_without_wrapping_or_suppressing_callback():
    counter = Counter(value=(1 << 64)-1)
    counter.store()
    assert counter.native.value == (1 << 64)-1 and counter.native.accepted == 0
    assert len(counter.rows) == 1 and counter.rows[0][4] == (1 << 64)-1
    assert bytes(counter.uc.mem_read(BASE, 4)) == bytes.fromhex('10325476')


def test_exception_in_original_callback_keeps_unicorn_stop_and_exception_semantics():
    failure = LookupError('original observation failed')
    def fail(*args):
        raise failure
    counter = Counter(callback=fail)
    counter.native.revoke()
    with pytest.raises(LookupError) as caught:
        counter.store()
    assert caught.value is failure and counter.native.accepted == 0
    assert counter.core.cpu.reg(15) == PC


def test_dynamic_callback_kind_uses_same_router_and_exception_boundary():
    kinds = []
    counter = Counter(callback_kind=lambda: 'board')
    counter.hooks.set_python_callback_barrier(lambda kind: kinds.append(kind))
    counter.native.revoke()
    counter.store()
    assert kinds == ['board'] and len(counter.rows) == 1


@pytest.mark.parametrize('proofs', [(), ((b'bytes', b'bytes'),),
    (((ctypes.c_ubyte*1)(1), b''),), (((ctypes.c_ubyte*2)(1,2), b'1'),),
    (((ctypes.c_ubyte*1)(1), bytearray(b'1')),),
    tuple(((ctypes.c_ubyte*1)(1), b'1') for _ in range(17))])
def test_invalid_or_unbounded_proofs_are_rejected(proofs):
    counter = Counter()
    with pytest.raises(ValueError):
        counter.native.prepare(proofs)


def test_bytes_subclass_cannot_publish_a_false_expected_buffer_extent():
    counter = Counter()
    class FalseExtent(bytes):
        def __len__(self):
            return 2
    with pytest.raises(ValueError):
        counter.native.prepare((((ctypes.c_ubyte*2)(1,2), FalseExtent(b'1')),))


@pytest.mark.parametrize('value', [-1, 1 << 64, True, 1.0])
def test_invalid_counts_are_rejected(value):
    counter = Counter()
    with pytest.raises(ValueError):
        counter.native.value = value


@pytest.mark.parametrize('kwargs', [dict(begin=-1), dict(size=0), dict(size=True),
    dict(begin=(1 << 32)-1, size=2), dict(callback=1), dict(callback_kind=1)])
def test_invalid_registration_is_rejected(kwargs):
    counter = Counter()
    args = dict(begin=BASE, size=16, callback=counter.observe)
    with pytest.raises(ValueError):
        create(counter.hooks, counter.uc, **(args | kwargs))


def test_closed_observer_rejects_arming_and_removes_only_its_hook():
    counter = Counter()
    counter.native.close()
    counter.native.close()
    with pytest.raises(RuntimeError, match='closed'):
        counter.native.prepare(((counter.proof, PROOF),))
    with pytest.raises(RuntimeError, match='no live ownership proof'):
        counter.native.resume()
    counter.store()
    assert counter.native.accepted == counter.native.value == 0 and not counter.rows
    assert bytes(counter.uc.mem_read(BASE, 4)) == bytes.fromhex('10325476')


@pytest.mark.parametrize('mode', ['absent', 'old', 'layout', 'dynamic-only'])
def test_missing_or_incompatible_optional_helper_keeps_original_observer_available(mode):
    counter = Counter()
    library = counter.hooks.library
    class Older:
        def __getattr__(self, name):
            if mode == 'old' and name.startswith('phoneemu_counted_memory_write_'):
                raise AttributeError(name)
            if mode == 'layout' and name == 'phoneemu_counted_memory_write_size':
                return wrong_size
            if mode == 'dynamic-only' and name == 'phoneemu_counted_fixed_ram_write_filter':
                raise AttributeError(name)
            return getattr(library, name)
    def wrong_size():
        return 0
    counter.hooks.library = None if mode == 'absent' else Older()
    assert create(counter.hooks, counter.uc, counter.observe, begin=BASE, size=16,
                  fixed_span=mode == 'dynamic-only') is None
