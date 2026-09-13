"""Native presence interception exercised through the actual ARM/Thumb CPU."""
import struct
from types import SimpleNamespace
import pytest
from w5200.cpu import UnicornCPU
from w5200.sim import SimCard, NativeSimTransport
from w5200.trace import Trap


@pytest.fixture
def transport():
    cpu=UnicornCPU()
    cpu.uc.mem_map(0x01000000,0x60000)
    cpu.uc.mem_map(0x08000000,0x10000)
    cpu.uc.mem_map(0x70000000,0x1000)
    current={'tcb':0x08008000,'logical_id':4}
    trace=[]
    m=SimpleNamespace(cpu=cpu,uc=cpu.uc,code_base=0x01000000,quanta=0,pending=None,
        config={'memory':{'hle_base':0x70000000,'hle_size':0x1000}},
        read=lambda address,size:bytes(cpu.uc.mem_read(address,size)),
        trace=lambda category,event,**fields:trace.append(dict(category=category,event=event,**fields)),
        context=lambda:dict(task=current['logical_id'],pc=cpu.reg(15)),
        native=SimpleNamespace(current=lambda:current),
        callbacks=SimpleNamespace(_safe_context=lambda:current))
    m.rows=trace
    t=NativeSimTransport(m,SimCard({'inserted':False}))
    cpu.set_reg(13,0x08009000)
    cpu.set_reg(0,0xABCDEF)
    cpu.branch(0x01001001)
    start=m.code_base+0x4BB00
    pred=m.code_base+0x530C0
    # Synthetic detector has the observed prologue/call position, then stores
    # the sampled presence byte. It contains no copied firmware image.
    code=bytearray(0x24)
    for offset,word in ((0,0xB500),(2,0xB082),(4,0x46C0),(6,0x46C0),
                        (8,0x46C0),(10,0x46C0),(16,0x4903),(18,0x7008),
                        (20,0xB002),(22,0xBC08),(24,0x4718)):
        struct.pack_into('<H',code,offset,word)
    relative=pred-(start+12+4)
    struct.pack_into('<HH',code,12,0xF000|((relative>>12)&0x7FF),0xF800|((relative>>1)&0x7FF))
    struct.pack_into('<I',code,32,0x08001000)
    cpu.uc.mem_write(start,bytes(code))
    cpu.uc.mem_write(pred,bytes.fromhex('01207047'))
    return m,t


@pytest.mark.parametrize('inserted',[False,True])
def test_native_presence_value_continues_guest_code_and_restores_cpu(transport,inserted):
    m,t=transport
    t.card.inserted=not inserted
    t.set_inserted(inserted)
    before=m.cpu.snapshot()
    assert t.maybe_start()
    assert t.active['target']==m.code_base+0x4BB01
    m.cpu.run(100)
    assert m.pending==('sim_return',None)
    assert m.read(0x08001000,1)==bytes([inserted])
    assert t.active['presence_sampled']
    t.on_return()
    assert m.cpu.snapshot()==before
    assert t.active is None and t.saved is None and t.completed==1
    assert t.pending_presence is None
    sample=[row for row in m.rows if row['event']=='physical_presence_sample']
    assert len(sample)==1 and sample[0]['inserted'] is inserted


def test_boot_presence_constant_remains_original_outside_detection_callback(transport):
    m,t=transport
    assert not t.card.inserted
    m.cpu.set_reg(14,0x01001001)
    m.cpu.branch(t.presence_address|1)
    m.cpu.run(2)
    assert m.cpu.reg(0)==1
    assert m.cpu.reg(15)==0x01001000
    assert not any(row['event']=='physical_presence_sample' for row in m.rows)


@pytest.mark.parametrize('change',['caller','stack','opcode','arm'])
def test_scoped_presence_rejects_changed_native_contract(transport,change):
    m,t=transport
    t.set_inserted(True)
    assert t.maybe_start()
    m.cpu.set_reg(13,t.active['sp']-12)
    m.cpu.set_reg(14,m.code_base+0x4BB11)
    m.cpu.branch(t.presence_address|1)
    if change=='caller':m.cpu.set_reg(14,m.code_base+0x4BB13)
    elif change=='stack':m.cpu.set_reg(13,t.active['sp']-8)
    elif change=='opcode':m.uc.mem_write(t.presence_address,bytes.fromhex('02207047'))
    elif change=='arm':m.cpu.branch(t.presence_address)
    m.cpu.run(1)
    assert m.pending[0]=='trap'
    assert 'Scoped SIM presence predicate changed' in m.pending[1]
    assert not t.active['presence_sampled']


def test_other_native_task_keeps_original_presence_behavior(transport):
    m,t=transport
    t.set_inserted(True);assert t.maybe_start()
    t.active['presence']=False
    m.native.current()['tcb']+=4
    m.cpu.set_reg(14,0x01001001)
    m.cpu.branch(t.presence_address|1)
    m.cpu.run(2)
    assert m.cpu.reg(0)==1
    assert not t.active['presence_sampled']


def test_presence_detection_can_be_disabled_without_inventing_input(transport):
    m,t=transport
    t.card.config['presence_detection']=False
    t.set_inserted(True)
    assert t.card.inserted
    assert t.pending_presence is None
    assert not t.maybe_start()


def test_presence_work_waits_for_safe_task_without_losing_transition(transport):
    m,t=transport
    m.callbacks._safe_context=lambda:None
    t.set_inserted(True)
    assert not t.maybe_start()
    assert t.pending_presence is True and t.active is None


def test_second_transition_is_queued_while_first_detector_is_active(transport):
    m,t=transport
    t.set_inserted(True);assert t.maybe_start()
    t.set_inserted(False)
    assert t.active['presence'] is True and t.pending_presence is False
    assert not t.maybe_start()
    m.cpu.run(100);t.on_return()
    assert m.read(0x08001000,1)==bytes([1])
    m.pending=None
    assert t.maybe_start()
    m.cpu.run(100);t.on_return()
    assert m.read(0x08001000,1)==bytes([0])
    assert t.completed==2


@pytest.mark.parametrize('change',['task','stack','sentinel','unsampled'])
def test_detector_completion_keeps_context_when_native_return_is_wrong(transport,change):
    m,t=transport
    t.set_inserted(True);assert t.maybe_start()
    m.cpu.run(100)
    if change=='task':m.native.current()['tcb']+=4
    elif change=='stack':m.cpu.set_reg(13,m.cpu.reg(13)+4)
    elif change=='sentinel':m.cpu.branch(0x01001001)
    elif change=='unsampled':t.active['presence_sampled']=False
    with pytest.raises(Trap):t.on_return()
    assert t.saved is not None and t.active is not None


def test_original_reset_line_releases_atr_only_for_inserted_card(transport):
    m,t=transport
    m.cpu.set_reg(0,1)
    t.reset_hook(m.uc,m.code_base+0x531CC,2,None)
    assert not t.card.rx and t.card.resets==0
    t.card.set_inserted(True)
    t.reset_hook(m.uc,m.code_base+0x531CC,2,None)
    assert bytes(t.card.rx)==bytes.fromhex('3b00') and t.card.resets==1
    m.cpu.set_reg(0,0)
    t.reset_hook(m.uc,m.code_base+0x531CC,2,None)
    assert not t.card.rx


def test_firmware_ready_snapshot_is_an_observation_not_card_presence(transport):
    m,t=transport
    assert t.snapshot()['firmware_ready'] is False
    t.set_inserted(True)
    assert t.snapshot()['firmware_ready'] is False
    t.firmware_ready=True
    assert t.snapshot()['firmware_ready'] is True
    assert t.card.inserted is True
