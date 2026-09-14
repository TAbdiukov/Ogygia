"""Integration tests for the bus and exact resident-policy boundary."""
import struct
import pytest
from w5200.config import load_config
from w5200.machine import Machine
from w5200.trace import Trace,Trap

@pytest.fixture
def machine(tmp_path):
    image=bytearray(0x5000)
    struct.pack_into('<I',image,0,0x01000000)
    path=tmp_path/'independent.raw'
    path.write_bytes(image)
    config=load_config()
    config['nvram']['path']=None
    config['boot']['assertions']=False
    config['timer']['enabled']=False
    trace=Trace(tmp_path/'trace')
    m=Machine(path,config,trace)
    yield m
    trace.close()

def program(m,words):
    address=m.config['memory']['ram_base']+0x1000
    m.write(address,struct.pack('<'+'I'*len(words),*words))
    m.cpu.branch(address)
    return address

def test_unknown_external_service_traps_without_fabricated_return(machine):
    m=machine
    m.cpu.set_reg(14,0x08001000)
    with pytest.raises(Trap,match='STRICT_TRAP resident call'):
        m.dispatch_hle(0xfffe1234)
    assert m.kernel is not None
    assert m.cpu.reg(14)==0x08001000

def test_evidenced_external_critical_service_activates_stateful_kernel(machine):
    m=machine
    m.cpu.set_reg(14,0x08001000)
    m.dispatch_hle(0xfffe6034)
    assert m.kernel.engaged and m.kernel.lock_depth==1
    m.cpu.set_reg(14,0x08001004)
    m.dispatch_hle(0xfffe6024)
    assert m.kernel.lock_depth==0
    assert m.cpu.reg(15)==0x08001004

@pytest.mark.parametrize('address,value',[(0x01000aaa,0xaa),(0x01000555,0x55)])
def test_command_store_restored_at_quantum_boundary(machine,address,value):
    m=machine
    if value==0x55: m.flash.write(0x01000aaa,2,0xaa)
    original=m.read(address,2)
    program(m,[0xe1c010b0,0xe1a00000])
    m.cpu.set_reg(0,address);m.cpu.set_reg(1,value)
    m.config['scheduler']['quantum']=1
    m.run(1)
    assert m.read(address,2)==original
    assert not m.flash_restores
    assert m.flash.state==('UNLOCK1' if value==0xaa else 'UNLOCK2')

def test_unaligned_mmio_word_has_one_architectural_read(machine):
    m=machine
    program(m,[0xe5901000,0xe1a00000])
    m.cpu.set_reg(0,0x80040081)
    m.devices.put(0x80040080,4,0x44332211)
    reads=[]
    original=m.devices.read
    def read(address,size):
        reads.append((address,size))
        return original(address,size)
    m.devices.read=read
    m.run(1)
    assert m.cpu.reg(1)==0x11443322
    assert reads==[(0x80040080,4)]

def test_mmio_trap_crosses_callback_boundary_without_ctypes_failure(machine):
    m=machine
    program(m,[0xe5901000])
    m.cpu.set_reg(0,0x80040080)
    def bad(address,size): raise Trap('test device blocker')
    m.devices.read=bad
    with pytest.raises(Trap,match='test device blocker'): m.run(1)

def test_confirmed_ram_boundary_traps_page_padding(machine):
    m=machine
    program(m,[0xe5901000])
    m.cpu.set_reg(0,m.config['memory']['ram_base']+m.config['memory']['ram_size'])
    with pytest.raises(Trap,match='page padding'): m.run(1)

@pytest.mark.parametrize('override',[['timer.tick_hz=0'],['cpu.model=imaginary'],['memory=3'],['unknown.value=1']])
def test_bad_profile_is_an_actionable_value_error(override):
    with pytest.raises(ValueError): load_config(overrides=override)


@pytest.mark.parametrize('thumb', [False, True])
@pytest.mark.parametrize('offset', [0, 1])
def test_nor_store_preserves_original_halfword_transaction(machine,thumb,offset):
    m=machine
    address=program(m,[0xe1c010b0,0xe1a00000])
    if thumb:
        m.write(address,bytes.fromhex('018000bf')) # STRH r1,[r0]
        m.cpu.branch(address|1)
    m.flash.state='PROGRAM'
    m.cpu.set_reg(0,m.flash.nvram_base+offset)
    m.cpu.set_reg(1,0xaabb)
    m.config['scheduler']['quantum']=1
    writes=[]
    original=m.flash.write
    def write(address,size,value):
        writes.append((address,size,value))
        return original(address,size,value)
    m.flash.write=write
    m.run(1)
    assert writes==[(m.flash.nvram_base+offset,2,0xaabb)]
    assert m.flash.data[offset:offset+2]==bytes.fromhex('bbaa')
    assert m.device_transaction is None


def test_mmio_store_preserves_one_original_transaction(machine):
    m=machine
    program(m,[0xe1c010b0,0xe1a00000])
    m.cpu.set_reg(0,0x80450001);m.cpu.set_reg(1,0x1234)
    m.config['scheduler']['quantum']=1
    writes=[]
    m.devices.write=lambda address,size,value:writes.append((address,size,value))
    m.run(1)
    assert writes==[(0x80450001,2,0x1234)]
    assert m.device_transaction is None


@pytest.fixture
def text_store_machine(tmp_path):
    # Independent synthetic image exercises the observed instruction boundary;
    # no supplied firmware bytes are embedded in this regression.
    image = bytearray(0x131000)
    struct.pack_into('<I', image, 0, 0x01000000)
    struct.pack_into('<HH', image, 0x13020A, 0x8360, 0x46C0)  # STRH r0,[r4,#26]; NOP
    path = tmp_path / 'text-bus-independent.raw'
    path.write_bytes(image)
    config = load_config()
    config['nvram']['path'] = None
    config['boot']['assertions'] = False
    config['timer']['enabled'] = False
    config['scheduler']['quantum'] = 1
    trace = Trace(tmp_path / 'text-bus-trace')
    m = Machine(path, config, trace)
    sp = config['memory']['ram_base'] + 0x2000
    m.write(sp, bytes(64))
    m.w32(sp + 36, m.code_base + 0x12FFFD)
    m.cpu.set_reg(13, sp)
    m.cpu.set_reg(4, 0)
    m.cpu.set_reg(0, 0x31)
    m.cpu.branch((m.code_base + 0x13020A) | 1)
    yield m
    trace.close()


@pytest.mark.parametrize('value', [0, 0x31, 0xFFFF])
def test_only_original_null_text_store_executes_and_is_traced(text_store_machine, value):
    m = text_store_machine
    pc = m.cpu.reg(15)
    m.cpu.set_reg(0, value)
    assert m.run(1) == 'budget_exhausted'
    assert m.cpu.reg(15) == pc + 2
    assert m.low_bus_writes == 1
    rows = [row for row in m.trace.recent if row['event'] == 'null_text_store_tolerated']
    assert len(rows) == 1
    assert (rows[0]['address'], rows[0]['width'], rows[0]['value']) == (0x1A, 2, value)
    assert rows[0]['confidence'] == 'TENTATIVE'


@pytest.mark.parametrize('change', ['pc', 'arm', 'base_register', 'opcode', 'caller', 'arg5', 'arg6', 'address', 'width'])
def test_null_text_store_rejects_unproven_context(text_store_machine, change):
    from unicorn import UC_MEM_WRITE
    m = text_store_machine
    pc, sp = m.cpu.reg(15), m.cpu.reg(13)
    address, width = 0x1A, 2
    if change == 'pc': m.cpu.branch((pc + 2) | 1)
    elif change == 'arm': m.cpu.branch(pc & ~3)
    elif change == 'base_register': m.cpu.set_reg(4, 1)
    elif change == 'opcode': m.write(pc, bytes.fromhex('6082'))
    elif change == 'caller': m.w32(sp + 36, 0x01000101)
    elif change == 'arg5': m.w32(sp + 40, 1)
    elif change == 'arg6': m.w32(sp + 44, sp)
    elif change == 'address': address = 0x1C
    elif change == 'width': width = 4
    m.low_bus_store(m.uc, UC_MEM_WRITE, address, width, 0x31, None)
    assert m.pending[0] == 'trap'
    assert 'Unsupported low-address store' in m.pending[1]
    assert m.low_bus_writes == 0


@pytest.mark.parametrize('width,opcode', [(1, 0xE5C01000), (2, 0xE1C010B0), (4, 0xE5801000)])
def test_arbitrary_low_address_cpu_write_still_traps(machine, width, opcode):
    m = machine
    program(m, [opcode])
    m.cpu.set_reg(0, 0x1A)
    m.cpu.set_reg(1, 0x31)
    with pytest.raises(Trap, match='Unsupported low-address store'):
        m.run(1)
    assert m.low_bus_writes == 0


def test_write_sink_does_not_expose_guest_readback(text_store_machine):
    m = text_store_machine
    m.run(1)
    assert m.low_bus_writes == 1
    program(m, [0xE1D010B0])  # LDRH r1,[r0]
    m.cpu.set_reg(0, 0x1A)
    with pytest.raises(Trap, match='READ_PROT'):
        m.run(1)
    assert m.low_bus_writes == 1


def test_write_sink_does_not_expose_instruction_fetch(machine):
    m = machine
    m.cpu.branch(0x1B)
    with pytest.raises(Trap, match='FETCH_PROT'):
        m.run(1)
    assert m.low_bus_writes == 0



def test_disabling_low_bus_policies_keeps_low_memory_unmapped(machine, tmp_path):
    config = load_config()
    config['mmio']['null_text_store'] = False
    config['mmio']['null_ringtone_store'] = False
    config['nvram']['path'] = None
    config['boot']['assertions'] = False
    config['timer']['enabled'] = False
    trace = Trace(tmp_path / 'disabled-low-bus')
    try:
        m = Machine(machine.firmware.path, config, trace)
        program(m, [0xE1C010B0])
        m.cpu.set_reg(0, 0x1A)
        m.cpu.set_reg(1, 0x31)
        with pytest.raises(Trap, match='WRITE_UNMAPPED'):
            m.run(1)
        assert m.low_bus_writes == 0
        assert not any(base == 0 for base, size, kind in m.regions)
    finally:
        trace.close()


@pytest.mark.parametrize('status',[1,2,3,4,17,19,20])
def test_native_sim_status_clears_current_readiness_without_losing_history(machine,status):
    m=machine
    ready=dict(source=61,destination=64,event=0x3403,payload_length=264,payload_prefix='3d000000')
    m.native_message_received(64,ready)
    assert m.sim.firmware_ready and m.milestones['sim_ready']
    m.native_message_received(64,dict(source=61,destination=64,event=0x3405,payload_length=4,
                                     payload_prefix=bytes([61,status,0,0]).hex()))
    assert not m.sim.firmware_ready and m.milestones['sim_ready']



def test_realtime_uses_elapsed_host_time_and_deterministic_mode_is_unchanged(machine):
    from w5200.timing import HostTickClock
    m=machine
    program(m,[0xeafffffe])
    m.config['scheduler']['quantum']=1
    m.config['timer']['enabled']=True
    now=[0]
    m.config['timer']['tick_hz']=100
    m.host_clock=HostTickClock(100,clock_ns=lambda:now[0])
    m._timer_ready=lambda:False
    m.run(1,realtime=True)
    now[0]=5_000_000_000
    assert not m.host_clock.armed and m.virtual_ticks==0
    m._timer_ready=lambda:True
    m.run(1,realtime=True)
    assert m.host_clock.armed and m.virtual_ticks==0
    now[0]+=35_000_000
    m.run(1,realtime=True)
    assert m.virtual_ticks==3 and m.callbacks.queue==[dict(kind='tick',delta=3)]
    now[0]+=5_000_000
    m.run(1,realtime=True)
    assert m.virtual_ticks==4 and m.callbacks.queue==[dict(kind='tick',delta=4)]
    m.quanta=10
    now[0]+=20_000_000_000
    m.run(1,realtime=False)
    assert m.virtual_ticks==5

@pytest.mark.parametrize('rate', ['650/3', '1300/6'])
def test_repeated_short_runs_preserve_rational_host_clock(machine, rate):
    from w5200.timing import HostTickClock
    m = machine
    program(m, [0xeafffffe])
    m.config['scheduler']['quantum'] = 1
    m.config['timer']['enabled'] = True
    m.config['timer']['tick_hz'] = rate
    now = [0]
    clock = HostTickClock(rate, clock_ns=lambda: now[0])
    m.host_clock = clock
    m._timer_ready = lambda: True
    m.run(1, realtime=True)
    for ns in (4_615_384, 4_615_385, 250_000_000, 1_000_000_000, 3_000_000_000):
        now[0] = ns
        m.run(1, realtime=True)
        assert m.host_clock is clock
        assert m.virtual_ticks == ns * 650 // 3_000_000_000
    assert m.callbacks.queue == [dict(kind='tick', delta=650)]
