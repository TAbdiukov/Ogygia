import copy
import struct
import pytest
from w5200.config import DEFAULT
from w5200.kernel import Kernel
from w5200.trace import Trap


class CPU:
    def __init__(self):
        self.registers = list(range(16))
        self.registers[13] = 0x800F000
        self.registers[14] = 0x1008001
        self.registers[15] = 0x1004008
        self.cpsr = 0xD3
        self.banked = {"fiq_sp": 0xFE4000, "irq_sp": 0xFE3000, "spsr": 0x12340000}
    def reg(self, n): return self.registers[n]
    def set_reg(self, n, value): self.registers[n] = value & 0xFFFFFFFF
    def branch(self, address):
        self.cpsr = (self.cpsr & ~0x20) | ((address & 1) << 5)
        self.registers[15] = address & ~1
    def return_call(self, value=0):
        self.set_reg(0, value)
        self.branch(self.reg(14))
    def save(self): return copy.deepcopy((self.registers, self.cpsr, self.banked))
    def restore(self, context): self.registers, self.cpsr, self.banked = copy.deepcopy(context)


class Machine:
    def __init__(self):
        self.cpu = CPU()
        self.config = copy.deepcopy(DEFAULT)
        self.memory = {}
        self.records = []
        self.milestones = {}
        self.write(0x8000100, b"TEST\0")
    def trace(self, category, event, **fields): self.records.append((category, event, fields))
    def read(self, address, size): return bytes(self.memory.get(address + i, 0) for i in range(size))
    def write(self, address, data):
        for i, byte in enumerate(data): self.memory[address + i] = byte
    def u32(self, address): return int.from_bytes(self.read(address, 4), "little")
    def w32(self, address, value): self.write(address, struct.pack("<I", value & 0xFFFFFFFF))
    def mark(self, name, **fields): self.milestones[name] = fields


@pytest.fixture
def pair():
    machine = Machine()
    return machine, Kernel(machine)


def call(machine, kernel, service, *args, stack=(), lr=0x1008001):
    for i in range(4): machine.cpu.set_reg(i, args[i] if i < len(args) else 0)
    for i in range(8): machine.w32(machine.cpu.reg(13) + 4 * i, stack[i] if i < len(stack) else 0)
    machine.cpu.set_reg(14, lr)
    kernel.dispatch(service)
    return machine.cpu.reg(0)


def child(machine, kernel, logical=64, entry=0x1006001, name="GUI"):
    machine.write(0x8000100, name.encode() + b"\0")
    call(machine, kernel, 0xFFFEA670, 0x8000200, 0x8000100, entry, 0x8004000,
         stack=(0x400, 0, 31, 0))
    handle = machine.u32(0x8000200)
    task = kernel.tasks[handle]
    machine.w32(task.tcb + 112, logical)  # Firmware-owned identity, not an HLE table.
    call(machine, kernel, 0xFFFEA210, handle)
    return task


def queue(machine, kernel):
    call(machine, kernel, 0xFFFEA6B8, 0x8000300, 0x8000100, 0x7FFF)
    return machine.u32(0x8000300)


def message(machine, pointer=0x8005000, destination=64, message_id=0x1A01):
    data = bytearray(16)
    data[5] = destination
    struct.pack_into("<H", data, 10, message_id)
    machine.write(pointer, data)
    return pointer


def test_kernel_is_dormant_until_exact_resident_service(pair):
    machine, kernel = pair
    before = dict(machine.memory)
    assert not kernel.after_quantum()
    assert kernel.tasks == {} and machine.memory == before
    with pytest.raises(Trap, match="STRICT_TRAP"):
        call(machine, kernel, 0x00FEA670, 0, 0, 0, 0)
    assert not kernel.engaged and kernel.tasks == {}


def test_create_resume_keeps_creator_running_and_honors_thumb(pair):
    machine, kernel = pair
    task = child(machine, kernel)
    assert kernel.current is None
    assert task.entry == 0x1006001 and task.state == "READY"
    assert task.priority == 31 and task.stack_size == 0x400
    assert kernel.after_quantum()
    assert kernel.current is task and kernel.current_id() == 64
    assert machine.cpu.reg(15) == 0x1006000
    assert machine.cpu.cpsr & 0x20
    assert machine.cpu.reg(13) == 0x8004400
    assert machine.cpu.reg(14) == kernel.task_return_address


def test_context_switch_preserves_banked_state_registers_and_flags(pair):
    machine, kernel = pair
    task = child(machine, kernel, entry=0x1006000)
    machine.cpu.set_reg(8, 0x88888888)
    machine.cpu.cpsr = 0x600000D3
    machine.cpu.banked["fiq_sp"] = 0xFE5550
    kernel.after_quantum()
    assert kernel.current is task
    assert not machine.cpu.cpsr & 0x20
    machine.cpu.set_reg(8, 0x12345678)
    machine.cpu.cpsr = 0x900000D3
    machine.cpu.banked["fiq_sp"] = 0xFE7770
    kernel.after_quantum()
    assert kernel.current is None
    assert machine.cpu.reg(8) == 0x88888888
    assert machine.cpu.cpsr == 0x600000D3
    assert machine.cpu.banked["fiq_sp"] == 0xFE5550
    kernel.after_quantum()
    assert kernel.current is task
    assert machine.cpu.reg(8) == 0x12345678
    assert machine.cpu.cpsr == 0x900000D3
    assert machine.cpu.banked["fiq_sp"] == 0xFE7770


def test_current_handle_and_guest_writable_tcb(pair):
    machine, kernel = pair
    handle = call(machine, kernel, 0xFFFEA17C)
    call(machine, kernel, 0xFFFEA654, handle, 0x8000300)
    assert machine.u32(0x8000300) == kernel.root.tcb
    task = child(machine, kernel, logical=9)
    kernel.after_quantum()
    assert call(machine, kernel, 0xFFFEA17C) == task.handle
    call(machine, kernel, 0xFFFEA654, task.handle, 0x8000300)
    machine.w32(machine.u32(0x8000300) + 112, 27)
    assert kernel.current_id() == 27


def test_queue_blocks_writes_output_and_preserves_guest_pointer_indirection(pair):
    machine, kernel = pair
    handle = queue(machine, kernel)
    task = child(machine, kernel)
    kernel.after_quantum()
    call(machine, kernel, 0xFFFEB018, handle, 0x8000400, 1, 0, lr=0x1009001)
    assert task.state == "BLOCKED_QUEUE" and kernel.current is None
    pointer = message(machine)
    machine.w32(0x8000500, pointer)
    call(machine, kernel, 0xFFFEBCE4, handle, 0x8000500, 0)
    assert machine.u32(0x8000400) == pointer
    assert task.state == "READY" and not kernel.queues[handle].messages
    assert kernel.dependencies[-1]["destination"] == 64
    assert kernel.dependencies[-1]["message_id"] == 0x1A01
    assert any(row[1] == "output" and row[2]["address"] == 0x8000400 for row in machine.records)
    kernel.after_quantum()
    assert kernel.current is task
    assert machine.cpu.reg(0) == 0 and machine.cpu.reg(15) == 0x1009000
    assert machine.cpu.cpsr & 0x20


def test_queue_try_receive_fails_without_blocking_and_success_is_fifo(pair):
    machine, kernel = pair
    handle = queue(machine, kernel)
    assert call(machine, kernel, 0xFFFEB018, handle, 0x8000400, 1, 0xFFFFFFFF) == 1
    assert machine.u32(0x8000400) == 0 and not kernel.queues[handle].waiters
    for pointer in (0x8005000, 0x8005100):
        kernel.enqueue(handle, message(machine, pointer))
    for pointer in (0x8005000, 0x8005100):
        assert call(machine, kernel, 0xFFFEB018, handle, 0x8000400, 1, 0xFFFFFFFF) == 0
        assert machine.u32(0x8000400) == pointer


def test_idle_queue_receiver_is_woken_by_external_input(pair):
    machine, kernel = pair
    handle = queue(machine, kernel)
    call(machine, kernel, 0xFFFEB018, handle, 0x8000400, 1, 0)
    assert kernel.idle and kernel.root.state == "BLOCKED_QUEUE"
    pointer = message(machine)
    kernel.enqueue(handle, pointer)
    assert not kernel.idle and kernel.root.state == "RUNNING"
    assert machine.u32(0x8000400) == pointer and machine.cpu.reg(0) == 0


def test_critical_lock_suppresses_quantum_switches(pair):
    machine, kernel = pair
    task = child(machine, kernel)
    call(machine, kernel, 0xFFFE6034)
    call(machine, kernel, 0xFFFE6034)
    assert kernel.lock_depth == 2 and not kernel.after_quantum()
    call(machine, kernel, 0xFFFE6024)
    assert not kernel.after_quantum()
    call(machine, kernel, 0xFFFE6024)
    assert kernel.after_quantum() and kernel.current is task
    with pytest.raises(Trap, match="Unbalanced"):
        call(machine, kernel, 0xFFFE6024)


def test_semaphore_blocks_then_release_wakes_with_reserved_count(pair):
    machine, kernel = pair
    call(machine, kernel, 0xFFFEA6DC, 0x8000300, 0x8000100, 0)
    handle = machine.u32(0x8000300)
    task = child(machine, kernel)
    kernel.after_quantum()
    call(machine, kernel, 0xFFFEADB4, handle, 1, 0)
    assert task.state == "BLOCKED_SEMAPHORE"
    call(machine, kernel, 0xFFFEBF4C, handle)
    assert task.state == "READY" and kernel.semaphores[handle].count == 0
    assert call(machine, kernel, 0xFFFEADB4, handle, 1, 0xFFFFFFFF) == 1
    call(machine, kernel, 0xFFFEBFF0, handle, 2)
    assert kernel.semaphores[handle].count == 2


def test_negative_one_semaphore_initial_argument_means_available(pair):
    machine, kernel = pair
    call(machine, kernel, 0xFFFEA6DC, 0x8000300, 0x8000100, 0xFFFFFFFF)
    handle = machine.u32(0x8000300)
    assert call(machine, kernel, 0xFFFEADB4, handle, 1, 0xFFFFFFFF) == 0
    assert kernel.semaphores[handle].count == 0


def test_event_wait_set_extract_and_explicit_clear(pair):
    machine, kernel = pair
    call(machine, kernel, 0xFFFEA5E8, 0x8000300, 0x8000100)
    handle = machine.u32(0x8000300)
    task = child(machine, kernel)
    kernel.after_quantum()
    call(machine, kernel, 0xFFFEAEAC, handle, 0xFFFF, 0xFFFF, 0, stack=(0,))
    assert task.state == "BLOCKED_EVENT"
    call(machine, kernel, 0xFFFEBBE4, handle, 0x0080, 0x0080, 0)
    assert task.state == "READY" and kernel.events[handle].flags == 0x80
    kernel.after_quantum()
    assert machine.cpu.reg(0) == 0x80
    assert call(machine, kernel, 0xFFFEAB2C, machine.cpu.reg(0)) == 0x80
    call(machine, kernel, 0xFFFEBBE4, handle, 0x80, 0, 0)
    assert kernel.events[handle].flags == 0


def test_fixed_pool_uses_firmware_descriptor_args_and_blocks_on_exhaustion(pair):
    machine, kernel = pair
    call(machine, kernel, 0xFFFEA79C, 0x8000300, 0x8000100, 0x8008000, 40,
         stack=(1, 32))
    handle = machine.u32(0x8000300)
    assert kernel.fixed_pools[handle].descriptor_size == 40
    call(machine, kernel, 0xFFFEB850, handle, 0x8000400, 1, 0)
    pointer = machine.u32(0x8000400)
    assert pointer == 0x8008000
    task = child(machine, kernel)
    kernel.after_quantum()
    call(machine, kernel, 0xFFFEB850, handle, 0x8000404, 1, 0)
    assert task.state == "BLOCKED_POOL"
    call(machine, kernel, 0xFFFEC190, pointer)
    assert task.state == "READY" and machine.u32(0x8000404) == pointer
    with pytest.raises(Trap, match="outside|Ambiguous"):
        call(machine, kernel, 0xFFFEA79C, 0x8000304, 0x8000100, 0x50000000, 40,
             stack=(1, 32))


def test_variable_pool_allocation_query_free_and_failure_outputs(pair):
    machine, kernel = pair
    call(machine, kernel, 0xFFFEA7CC, 0x8000300, 0x8000100, 0x8008000, 32)
    handle = machine.u32(0x8000300)
    assert call(machine, kernel, 0xFFFEB150, handle, 5, 0x8000400, 0x8000404) == 0
    pointer = machine.u32(0x8000400)
    assert pointer == 0x8008000 and machine.u32(0x8000404) == 8
    call(machine, kernel, 0xFFFEBE0C, pointer, 0x8000408)
    assert machine.u32(0x8000408) == 8
    assert call(machine, kernel, 0xFFFEB150, handle, 40, 0x8000400, 0x8000404) == 1
    assert machine.u32(0x8000400) == machine.u32(0x8000404) == 0
    call(machine, kernel, 0xFFFEB554, pointer)
    assert kernel.variable_pools[handle].free_ranges == [(0x8008000, 32)]
    with pytest.raises(Trap, match="Invalid"):
        call(machine, kernel, 0xFFFEB554, pointer)


def test_callbacks_preserve_odd_guest_function_pointers(pair):
    machine, kernel = pair
    call(machine, kernel, 0xFFFEA7F4, 7, 0x104C8A5)
    assert kernel.callbacks[7] == 0x104C8A5


def test_unknown_service_is_strict_and_never_returns_zero(pair):
    machine, kernel = pair
    with pytest.raises(Trap, match="STRICT_TRAP"):
        call(machine, kernel, 0xFFFE9364, 0x1234, 5, 6, 7)
    assert machine.cpu.reg(0) == 0x1234


def test_explicit_quarantine_blocks_only_allowed_non_ui_task():
    machine = Machine()
    machine.config["hle"]["services"] = {"0xFFFE9364": {
        "policy": "block_unsupported_task", "allowed_tasks": [5]}}
    kernel = Kernel(machine)
    radio = child(machine, kernel, logical=5, name="RADIO")
    kernel.after_quantum()
    call(machine, kernel, 0xFFFE9364)
    assert radio.state == "BLOCKED_UNSUPPORTED" and kernel.current is None
    with pytest.raises(Trap, match="not proven safe"):
        call(machine, kernel, 0xFFFE9364)


def test_quarantine_is_rejected_for_observed_ui_producer():
    machine = Machine()
    machine.config["hle"]["services"] = {"0xFFFE9364": {
        "policy": "block_unsupported_task", "allowed_tasks": [5]}}
    kernel = Kernel(machine)
    handle = queue(machine, kernel)
    child(machine, kernel, logical=5, name="RADIO")
    kernel.after_quantum()
    kernel.enqueue(handle, message(machine, destination=64), producer=5)
    with pytest.raises(Trap, match="not proven safe"):
        call(machine, kernel, 0xFFFE9364)


def test_scoped_status_query_requires_exact_callsite():
    machine = Machine()
    machine.config["hle"]["services"] = {"0xFFFEA198": {
        "policy": "synthetic_completion", "callsites": ["0x1009001"]}}
    kernel = Kernel(machine)
    machine.write(0x8000500, b"\xAA" * 36)
    with pytest.raises(Trap, match="exact evidenced callsite"):
        call(machine, kernel, 0xFFFEA198, 1, 0x8000500)
    assert machine.read(0x8000500, 36) == b"\xAA" * 36
    call(machine, kernel, 0xFFFEA198, 1, 0x8000500, lr=0x1009001)
    assert machine.read(0x8000500, 36) == bytes(36)


def test_task_return_terminates_and_resumes_creator(pair):
    machine, kernel = pair
    task = child(machine, kernel)
    kernel.after_quantum()
    assert kernel.terminate_current()
    assert task.state == "TERMINATED" and kernel.current is None
    assert kernel.snapshot()["tasks"][1]["state"] == "TERMINATED"


def test_actual_unicorn_scheduler_preserves_fiq_banked_registers_and_thumb():
    from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR
    from w5200.cpu import UnicornCPU
    machine = Machine()
    machine.cpu = UnicornCPU()
    cpu = machine.cpu
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD1)
    cpu.set_reg(13, 0xFE4320)
    cpu.uc.reg_write(UC_ARM_REG_SPSR, 0x12340013)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    cpu.set_reg(13, 0x800F000)
    kernel = Kernel(machine)
    task = child(machine, kernel)
    kernel.after_quantum()
    assert kernel.current is task and cpu.cpsr & 0x20
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD1)
    cpu.set_reg(13, 0xFE6780)
    cpu.uc.reg_write(UC_ARM_REG_SPSR, 0xF0000013)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xF3)
    kernel.after_quantum()
    assert kernel.current is None
    live = cpu.save()
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD1)
    assert cpu.reg(13) == 0xFE4320
    assert cpu.uc.reg_read(UC_ARM_REG_SPSR) == 0x12340013
    cpu.restore(live)
    kernel.after_quantum()
    assert kernel.current is task and cpu.cpsr & 0x20
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD1)
    assert cpu.reg(13) == 0xFE6780
    assert cpu.uc.reg_read(UC_ARM_REG_SPSR) == 0xF0000013
