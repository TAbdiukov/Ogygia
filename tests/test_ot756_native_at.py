"""AT host scheduling/restoration units; declared returns are not native AT proof."""
from copy import deepcopy
from types import SimpleNamespace
import pytest

from ot756 import native_at as module
from phoneemu.errors import Trap
from test_ot756_text_input import CPU,Machine
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


@pytest.fixture
def host(monkeypatch):
    m=Machine();memory={};hooks={};deleted=[]
    def put(address,value,size=4):
        raw=value if type(value) is bytes else value.to_bytes(size,'little')
        memory.update((address+i,v)for i,v in enumerate(raw))
    m.read=lambda address,size:bytes(memory.get(address+i,0)for i in range(size))
    m.u32=lambda address:int.from_bytes(m.read(address,4),'little')
    m.cpu=CPU();m.pending=m.device_transaction=m.halted=None;m.remapped=True
    m.quanta=20;m.irq_entries=4
    m.board=SimpleNamespace(interrupts=SimpleNamespace(depth=0),uart=SimpleNamespace(_image=lambda:None))
    m.memory=SimpleNamespace(descriptors=(SimpleNamespace(base=0,size=0x60000,permissions='rw'),
        SimpleNamespace(base=0x03000000,size=0x3CEBB8,permissions='rw')))
    m.rom_library=SimpleNamespace(_original=lambda *a:None)
    def add(*a,**k):key=max(hooks,default=0)+1;hooks[key]=(a,k);return key
    def delete(key):deleted.append(key);del hooks[key]
    m.uc=SimpleNamespace(hook_add=add,hook_del=delete,emu_stop=lambda:None)
    base,size,sp,tcb,channel=0x34CF8,0x1F40,0x36BD8,0x1BBC,0x03149A40
    for a,v in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),(0x2D30,tcb),
        (tcb+0x18,base),(tcb+0x1C,size),(base,0x03E3D585),(base+size-12,0x03B80EF3),
        (0x03B848A8,40),(0x03B848B0,0x031496A8)):
        put(a,v)
    for i,v in enumerate((sp+32,0x100,channel+12,0,0,0,0,0x03E3D6A3)):put(sp+4*i,v)
    put(sp+32,b'\1'+bytes(11))
    for r,v in ((4,channel),(7,sp+32),(13,sp),(15,module.BOUNDARY)):m.cpu.set_reg(r,v)
    service=module.NativeATService(m)
    monkeypatch.setattr(service,'_code',lambda:None)
    monkeypatch.setattr(service,'ready',lambda:None)
    monkeypatch.setattr(module,'architecture',lambda c,saved=None:deepcopy(vars(c)if saved is None else saved))
    yield SimpleNamespace(m=m,s=service,put=put,memory=memory,hooks=hooks,sp=sp,tcb=tcb,channel=channel)
    service.close()


def start(h):
    h.s.request();h.s._boundary(h.m.uc,module.BOUNDARY,2,None)
    assert h.m.pending==('stop',h.s._begin_token)
    h.m.pending=None
    assert h.s.after_run(h.s._begin_token)=='budget_exhausted'


@pytest.mark.parametrize('native_result',(2,0xFFFFFFFF))
def test_original_producer_arguments_and_declared_return_restore_all_cpu_without_ram_write(host,native_result):
    h=host;before=deepcopy(vars(h.m.cpu));memory=dict(h.memory)
    start(h)
    assert h.m.cpu.reg(0)==1 and h.m.cpu.reg(1)==0
    assert h.m.cpu.reg(15)==module.OPEN and h.m.cpu.reg(14)==module.BOUNDARY|1
    assert h.m.cpu.reg(13)==h.sp and h.memory==memory
    h.m.cpu.set_reg(0,native_result);h.m.cpu.set_reg(15,module.BOUNDARY)
    h.m.cpu.banks['irq']=[88,99];h.m.cpu.cp15['control']=5
    h.m.quanta+=3;h.m.irq_entries+=1
    h.s._boundary(h.m.uc,module.BOUNDARY,2,None)
    h.m.pending=None;assert h.s.after_run(h.s._return_token)=='budget_exhausted'
    assert vars(h.m.cpu)==before and h.memory==memory
    assert h.s.connection==(2 if native_result==2 else None) and not module.borrowed(h.m)
    assert (h.s.last_error is not None)==(native_result!=2)
    assert h.s.recent[-1]['native_irq_entries']==1
    assert h.s.recent[-1]['full_cpu_restored'] is True
    h.s.request();assert not h.s.requested  # Queued native initialization is not duplicated.


@pytest.mark.parametrize('change',('mode','depth','gate','irq','pool','stack','lifetime','frame','output'))
def test_receive_admission_guards_refuse_before_borrow(host,change):
    h=host
    if change=='mode':h.m.cpu.cpsr=0x13
    elif change=='depth':h.put(0x2D35,1,1)
    elif change=='gate':h.put(0x2D34,1,1)
    elif change=='irq':h.m.board.interrupts.depth=1
    elif change=='pool':h.put(0x664,49)
    elif change=='stack':h.m.cpu.set_reg(13,0x34D00)
    elif change=='lifetime':h.put(0x34CF8+0x1F40-12,0)
    elif change=='frame':h.put(h.sp+8,0)
    else:h.m.cpu.set_reg(7,h.sp-8)
    h.s.request();before=(deepcopy(vars(h.m.cpu)),dict(h.memory))
    h.s._boundary(h.m.uc,module.BOUNDARY,2,None)
    assert h.m.pending is None and not module.borrowed(h.m)
    assert before==(vars(h.m.cpu),h.memory)


def test_save_cancels_only_unconsumed_request_and_rejects_actual_borrow(host):
    h=host;h.s.request();module.before_save(h.m);assert h.s.requested is False
    start(h)
    with pytest.raises(ValueError,match='native AT'):module.before_save(h.m)
    h.s.close()
    with pytest.raises(ValueError,match='native AT'):module.before_save(h.m)


@pytest.mark.parametrize('change',('frame','output','owner'))
def test_changed_retained_receive_is_terminal_without_fabricating_return(host,change):
    h=host;start(h);h.m.cpu.set_reg(0,1);h.m.cpu.set_reg(15,module.BOUNDARY)
    h.s._boundary(h.m.uc,module.BOUNDARY,2,None);h.m.pending=None
    h.put(h.sp if change=='frame' else h.sp+32 if change=='output' else h.tcb+0x18,0)
    with pytest.raises(Trap,match='retained receive'):h.s.after_run(h.s._return_token)
    assert module.borrowed(h.m) and h.m.halted is not None


@pytest.mark.parametrize('address',(0x03D37380,0x03D37B84,0x1B930))
def test_actual_original_connection_and_receive_code_guards(controlled_library,address):
    m=controlled_library;s=module.NativeATService(m)
    try:
        s._code()
        m.memory.write_code(address,bytes(2))
        with pytest.raises((ValueError,Trap)):s._code()
    finally:s.close()
