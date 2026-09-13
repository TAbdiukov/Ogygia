"""Observer optimizations must retain native task/message semantics and checks."""
from types import SimpleNamespace
import pytest
from w5200.native_rtos import NativeRtosObserver, SERVICES, ESSENTIAL_SERVICES

BASE = 0x08000000
STATE, TCB, HANDLE = BASE + 0x8000, BASE + 0x9000, BASE + 0xa000
QUEUE, SP = BASE + 0xb000, BASE + 0x10000

class Memory:
    def __init__(self):
        self.data = bytearray(0x40000)
        self.reads = []
    def read(self, address, size):
        self.reads.append((address, size))
        offset = address - BASE
        if offset < 0 or offset + size > len(self.data):
            raise ValueError('unmapped')
        return bytes(self.data[offset:offset + size])
    def put(self, address, value, size=4):
        offset = address - BASE
        self.data[offset:offset + size] = value.to_bytes(size, 'little')

class CPU:
    def __init__(self):
        self.registers = [0] * 16
        self.registers[13:16] = [SP, 0x01050001, 0x01040000]
        self.cpsr = 0xb3
    def reg(self, number):
        return self.registers[number]

class Hooks:
    def __init__(self):
        self.entries = []
    def hook_add(self, kind, callback, *args, **kwargs):
        self.entries.append((callback, args, kwargs))
        return len(self.entries)

@pytest.fixture(params=[False, True], ids=['essential', 'detailed'])
def observer(request):
    memory, cpu, uc = Memory(), CPU(), Hooks()
    events, marks, received = [], {}, []
    def trace(category, event, **fields):
        events.append(dict(category=category, event=event, **fields))
    machine = SimpleNamespace(cpu=cpu, uc=uc, read=memory.read, trace=trace,
                              code_base=0x00fffff8, mark=lambda name, **kw: marks.setdefault(name, kw),
                              native_message_received=lambda task, message: received.append((task, message)))
    memory.put(0x080077e8, STATE)
    memory.put(STATE, 1, 1)
    memory.put(STATE + 0x14, TCB)
    memory.put(HANDLE + 0x13, 0x50, 1)
    memory.put(HANDLE + 0x28, TCB)
    memory.put(TCB + 0x0c, HANDLE)
    memory.put(TCB + 112, 64)
    memory.put(TCB + 0x30, 0x0114407f)
    memory.put(TCB + 0x34, SP)
    memory.put(TCB + 0x3c, 0x2000)
    memory.put(TCB + 0x10, 7)
    memory.put(QUEUE + 0x13, 0x4d, 1)
    for offset, value in [(0x1c, 0x111), (0x20, 0x222), (0x24, 16), (0x28, 0xffffffff), (0x2c, 9)]:
        memory.put(QUEUE + offset, value)
    native = NativeRtosObserver(machine, descriptor_count=0, detailed=request.param)
    return SimpleNamespace(native=native, memory=memory, cpu=cpu, uc=uc,
                           events=events, marks=marks, received=received, detailed=request.param)

def enter(fixture, service, args):
    fixture.cpu.registers[:4] = args
    address = next(address for address, name in fixture.native.service_addresses.items() if name == service)
    fixture.native._entry(fixture.uc, address, 2, service)

def returned(fixture, result=0):
    fixture.cpu.registers[0] = result
    fixture.native._returned(fixture.uc, fixture.cpu.reg(14) & ~1, 2, None)

def test_only_explicit_service_subset_is_hooked_and_reported(observer):
    n = observer.native
    expected = set(SERVICES.values()) if observer.detailed else ESSENTIAL_SERVICES
    assert set(n.service_addresses.values()) == expected
    report = n.snapshot()
    assert report['observation_mode'] == ('detailed' if observer.detailed else 'essential')
    assert set(report['observed_services']) == expected
    assert report['service_calls'] == {}  # Unobserved services are not false zeroes.

def test_current_task_fields_validate_each_link_with_four_reads(observer):
    n, m = observer.native, observer.memory
    m.reads.clear()
    assert n.current() == dict(handle=HANDLE, tcb=TCB, logical_id=64, entry=0x0114407f,
                               native_saved_sp=SP, stack_size=0x2000, native_status_word=7,
                               scheduler_state=STATE)
    assert len(m.reads) == 4
    m.put(TCB + 112, 65)
    m.put(TCB + 0x10, 12)
    assert n.current_id() == 65
    assert n.current()['native_status_word'] == 12
    m.put(HANDLE + 0x28, TCB + 4)
    assert n.current() is None

@pytest.mark.parametrize('address,value,size', [(STATE, 0, 1), (STATE, 0x80, 1),
    (HANDLE + 0x13, 0x4d, 1), (TCB + 0x0c, 0, 4), (STATE + 0x14, 0xdead0000, 4)])
def test_invalid_native_context_still_is_rejected(observer, address, value, size):
    observer.memory.put(address, value, size)
    assert observer.native.current() is None
    assert observer.native.current_id() == 'bootstrap'

def test_task_and_queue_structures_use_batched_reads(observer):
    n, m = observer.native, observer.memory
    m.reads.clear()
    assert n.task_info(HANDLE)['tcb'] == TCB
    assert len(m.reads) == 2
    m.reads.clear()
    assert n.queue_info(QUEUE) == dict(handle=QUEUE, capacity=16, native_balance=-1,
        native_transfer_counter=9, list_next=0x111, list_previous=0x222)
    assert m.reads == [(QUEUE, 0x30)]
    m.put(TCB + 0x0c, HANDLE + 4)
    assert n.task_info(HANDLE) is None

def test_creation_retains_stack_and_descriptor_identity(observer):
    n, m = observer.native, observer.memory
    output, argument, stack_argument = BASE + 0x2000, 0x0114407f, SP
    m.put(SP, 0x2000)
    n.descriptors[(argument, stack_argument, 0x2000)] = 64
    enter(observer, 'task_create', [output, 0, argument, stack_argument])
    m.put(output, HANDLE)
    returned(observer)
    assert n.tasks[HANDLE]['entry_argument'] == argument
    assert n.tasks[HANDLE]['stack_argument'] == stack_argument
    assert n.tasks[HANDLE]['stack_arguments'] == [0x2000, 0, 0, 0]
    assert n.tasks[HANDLE]['descriptor_logical_id'] == 64
    assert 'stateful_rtos' in observer.marks
    enter(observer, 'task_resume', [HANDLE, 0, 0, 0])
    assert observer.marks['task64_created'] == dict(handle=HANDLE, tcb=TCB)
    returned(observer)

def test_queue_lifecycle_message_callbacks_and_dependency_unchanged(observer):
    n, m = observer.native, observer.memory
    output, pointer_cell, message = BASE + 0x38c48 + 64 * 4, BASE + 0x3000, BASE + 0x5000
    enter(observer, 'queue_create', [output, 0, 0, 0])
    m.put(output, QUEUE)
    returned(observer)
    assert n.queues[QUEUE]['logical_id'] == 64
    m.put(message + 4, 26, 1)
    m.put(message + 5, 64, 1)
    m.put(message + 8, 4, 2)
    m.put(message + 10, 0x1a01, 2)
    m.put(message + 12, 0x00010006)
    m.put(pointer_cell, message)
    enter(observer, 'queue_send', [QUEUE, pointer_cell, 0, 0])
    returned(observer)
    assert (64, 0x1a01, 64) in n.dependencies
    m.put(pointer_cell, 0)
    enter(observer, 'queue_receive', [QUEUE, pointer_cell, 0, 0xffffffff])
    m.put(pointer_cell, message)
    returned(observer)
    assert len(observer.received) == 1
    task, received = observer.received[0]
    assert task == 64 and received['event'] == 0x1a01
    assert received['source'] == 26 and received['destination'] == 64
    assert received['payload_prefix'] == '06000100'
    assert not n.pending_returns

def test_essential_skips_generic_argument_snapshots_and_unused_stack(observer):
    unused = BASE + 0x15000
    observer.memory.reads.clear()
    enter(observer, 'queue_receive', [QUEUE, BASE + 0x3000, unused, 0xffffffff])
    call = observer.native.pending_returns[observer.cpu.reg(14) & ~1][-1]
    assert bool(call['before']) == observer.detailed
    assert ((unused, 16) in observer.memory.reads) == observer.detailed
    assert ((SP, 16) in observer.memory.reads) == observer.detailed
    returned(observer, result=1)
    assert not observer.received

def test_return_observation_option_is_preserved(observer):
    observer.native.observe_returns = False
    enter(observer, 'queue_receive', [QUEUE, BASE + 0x3000, 0, 0])
    assert not observer.native.pending_returns
    assert not observer.native.return_hooks
