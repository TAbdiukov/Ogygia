from collections import deque
import random
import pytest
from w5200.objects import (EventFlags, FIFOQueue, FixedPool, Semaphore,
                            Task, TaskState, VariablePool)


def test_queue_preserves_fifo_guest_pointers_without_payload_copy():
    queue = FIFOQueue()
    for pointer in (0x8001000, 0x8001040, 0x8001080):
        assert queue.send(pointer) is None
    assert queue.receive() == 0x8001000
    assert queue.receive() == 0x8001040
    assert queue.receive() == 0x8001080
    assert queue.receive(blocking=False) is None
    assert not queue.waiters


def test_queue_blocking_and_fifo_wakeup_use_direct_handoff():
    queue = FIFOQueue()
    receiver1 = {"task": 64, "output_pointer": 0x8010000}
    receiver2 = {"task": 1, "output_pointer": 0x8010020}
    assert queue.receive(receiver1) is None
    assert queue.receive(receiver2) is None
    assert queue.send(0x8002000) is receiver1
    assert queue.send(0x8002100) is receiver2
    assert not queue.messages and not queue.waiters
    queue.send(0x8002200)
    assert queue.receive() == 0x8002200


def test_nonblocking_queue_never_registers_a_waiter():
    queue = FIFOQueue()
    assert queue.receive("task", blocking=False) is None
    assert not queue.waiters
    for bad in (-1, 1 << 32, "host payload"):
        with pytest.raises(ValueError):
            queue.send(bad)


def test_queue_does_not_confuse_null_word_with_empty_queue():
    queue = FIFOQueue()
    queue.send(0)
    assert queue.receive() == 0  # Guest pointer validity belongs to the ABI owner.
    assert queue.receive() is None


def test_semaphore_wait_release_consumes_permit_before_wakeup():
    sem = Semaphore(1)
    assert sem.acquire("task1")
    assert not sem.acquire("task2")
    assert not sem.acquire("task3")
    assert list(sem.waiters) == ["task2", "task3"]
    assert sem.release() == ["task2"]
    assert sem.count == 0
    assert sem.release(3) == ["task3"]
    assert sem.count == 2
    assert sem.acquire() and sem.acquire()
    assert sem.count == 0


def test_nonblocking_semaphore_and_invalid_counts():
    sem = Semaphore()
    assert not sem.acquire("task", blocking=False)
    assert not sem.waiters
    assert sem.release(0) == []
    with pytest.raises(ValueError):
        Semaphore(-1)  # ABI's -1 sentinel must be translated to initial availability.
    with pytest.raises(ValueError):
        sem.release(-1)


def test_event_masked_set_clear_and_wait_without_implicit_consumption():
    flags = EventFlags(0x80000000)
    assert flags.wait(3, "any") is None
    assert flags.wait(3, "all", all_bits=True) is None
    assert flags.wait(2, "bit2") is None
    assert flags.update(1, 0xFFFFFFFF) == [("any", 1)]
    assert flags.flags == 0x80000001
    assert flags.update(2, 2) == [("all", 3), ("bit2", 2)]
    assert flags.flags == 0x80000003
    assert flags.wait(3) == 3
    assert flags.wait(3, all_bits=True) == 3
    assert flags.update(3, 0) == []
    assert flags.flags == 0x80000000
    assert flags.wait(3, blocking=False) is None
    assert not flags.waiters


def test_event_broadcast_wakes_all_eligible_waiters():
    flags = EventFlags()
    flags.wait(8, "a")
    flags.wait(8, "b")
    assert flags.update(8, 8) == [("a", 8), ("b", 8)]
    assert flags.flags == 8
    assert flags.wait(0, all_bits=True) == 0
    with pytest.raises(ValueError):
        flags.update(0x100000000, 0)


def test_fixed_pool_exhaustion_reuse_size_and_invalid_frees():
    pool = FixedPool(0x8001000, 32, 3)
    pointers = [pool.allocate() for _ in range(3)]
    assert pointers == [0x8001000, 0x8001020, 0x8001040]
    assert pool.allocate() is None
    assert pool.allocation_size(pointers[1]) == 32
    for pointer in (0x8000FE0, 0x8001001, 0x8001060):
        with pytest.raises(ValueError):
            pool.free(pointer)
    pool.free(pointers[1])
    with pytest.raises(ValueError):
        pool.free(pointers[1])
    assert pool.allocate() == pointers[1]
    pool.free(pointers[2])
    pool.free(pointers[0])
    assert pool.allocate() == pointers[0]  # Lowest free address is deterministic.
    assert pool.allocate() == pointers[2]


def test_variable_pool_actual_size_and_first_fit():
    pool = VariablePool(0x8083C94, 0x45D00)
    a = pool.allocate(1)
    b = pool.allocate(5)
    assert (a, b) == (0x8083C94, 0x8083C98)
    assert pool.allocation_size(a) == 4
    assert pool.allocation_size(b) == 8
    pool.free(a)
    assert pool.allocate(3) == a
    assert pool.base + pool.size == 0x80C9994


def test_variable_pool_coalesces_both_neighbors_and_restores_full_extent():
    pool = VariablePool(0x1000, 64)
    a, b, c, d = [pool.allocate(16) for _ in range(4)]
    assert pool.allocate(1) is None
    pool.free(a)
    pool.free(c)
    assert pool.allocate(24) is None  # Fragmented free space cannot fit.
    pool.free(b)
    assert pool.free_ranges == [(0x1000, 48)]
    e = pool.allocate(40)
    assert e == 0x1000
    pool.free(d)
    pool.free(e)
    assert pool.free_ranges == [(0x1000, 64)]
    assert pool.allocate(64) == 0x1000
    assert pool.free_ranges == []


def test_variable_pool_unaligned_backing_preserves_prefix_and_size_accounting():
    pool = VariablePool(0x1001, 31, alignment=8)
    pointer = pool.allocate(1)
    assert pointer == 0x1008
    assert pool.allocation_size(pointer) == 8
    assert pool.free_ranges == [(0x1001, 7), (0x1010, 16)]
    pool.free(pointer)
    assert pool.free_ranges == [(0x1001, 31)]


def test_variable_pool_rejects_zero_interior_double_and_unowned_free():
    pool = VariablePool(0x1000, 64)
    with pytest.raises(ValueError):
        pool.allocate(0)
    pointer = pool.allocate(16)
    for invalid in (pointer + 1, pointer + 16, 0):
        with pytest.raises(ValueError):
            pool.free(invalid)
    pool.free(pointer)
    with pytest.raises(ValueError):
        pool.free(pointer)
    with pytest.raises(ValueError):
        pool.allocation_size(pointer)


@pytest.mark.parametrize("constructor,args", [
    (FixedPool, (-1, 4, 1)), (FixedPool, (0xFFFFFFF0, 32, 1)),
    (FixedPool, (0x1000, 0, 1)), (FixedPool, (0x1000, 4, -1)),
    (VariablePool, (0xFFFFFFF0, 32)), (VariablePool, (0x1000, -1)),
    (VariablePool, (0x1000, 64, 3)),
])
def test_invalid_pool_configuration(constructor, args):
    with pytest.raises(ValueError):
        constructor(*args)


def test_variable_pool_randomized_trace_preserves_nonoverlapping_extent():
    rng = random.Random(5200)
    pool = VariablePool(0x8000, 1024)
    for _ in range(400):
        if pool.allocations and rng.random() < 0.45:
            pool.free(rng.choice(list(pool.allocations)))
        else:
            pool.allocate(rng.randint(1, 160))
        segments = sorted(pool.free_ranges + list(pool.allocations.items()))
        cursor = pool.base
        for start, size in segments:
            assert start == cursor
            cursor += size
        assert cursor == pool.base + pool.size
    for pointer in list(pool.allocations):
        pool.free(pointer)
    assert pool.free_ranges == [(0x8000, 1024)]


def test_task_preserves_arm_thumb_pointer_and_guest_stack_metadata():
    task = Task(1, "BKGD", 0x11F7059, 0x815D324, 3000, 97, 0x70001000)
    assert task.entry == 0x11F7059
    assert task.entry_pc == 0x11F7058
    assert task.entry_thumb
    assert task.initial_sp() == (0x815D324 + 3000) & ~7
    assert task.state == "CREATED_SUSPENDED"
    assert task.context is None and task.wait is None
    task.state = TaskState.BLOCKED_QUEUE
    task.wait = ("queue", 5)
    assert task.state == "BLOCKED_QUEUE"
    arm = Task(2, "ARM", 0x1004008, 0x8000000, 4096, 20, 0x70001200)
    assert not arm.entry_thumb
