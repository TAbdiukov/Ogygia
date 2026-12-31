"""Host handoff/guard units, not native callback or GUI execution claims.

Declared CPU returns below exercise restoration and refusal semantics only.
The ignored native166 pair separately executes all original APIs from the
external154 editor archive through ordinary Machine.run and real interrupts.
"""
from collections import Counter, deque
from copy import deepcopy
from types import SimpleNamespace
from weakref import ref

import pytest

import ot756.text_input as module
from phoneemu.errors import Trap


class Machine:
    pass


class CPU:
    def __init__(self):
        self.registers = list(range(16))
        self.cpsr = 0x60000033
        self.banks = dict(irq=[0x1122, 0x3344], fiq=list(range(7)))
        self.cp15 = dict(control=0x79, access=0x33333333)
    def reg(self, register): return self.registers[register]
    def set_reg(self, register, value): self.registers[register] = value
    def branch(self, address): self.registers[15] = address & ~1
    def save(self): return deepcopy(vars(self))
    def restore(self, saved): self.__dict__.update(deepcopy(saved))


@pytest.fixture
def host(monkeypatch):
    """Declared ordinary receive frame and host CPU, not a firmware fixture."""
    m = Machine(); memory = {}; writes = []; hooks = {}; deleted = []
    def put(address, value, size=4):
        raw = value if type(value) is bytes else value.to_bytes(size, 'little')
        memory.update((address+i, byte) for i, byte in enumerate(raw))
    def read(address, size): return bytes(memory.get(address+i, 0) for i in range(size))
    def write(address, value):
        writes.append((address, bytes(value))); put(address, bytes(value))
    def hook_add(*args, **kwargs):
        key = max(hooks, default=0)+1; hooks[key] = (args, kwargs); return key
    def hook_del(key): deleted.append(key); del hooks[key]
    m.cpu = CPU(); m.read = read; m.write = write
    m.u32 = lambda address: int.from_bytes(read(address, 4), 'little')
    m.uc = SimpleNamespace(hook_add=hook_add, hook_del=hook_del, emu_stop=lambda: None)
    m.pending = m.halted = m.device_transaction = m._startup_settings = m._wap_udp = None
    m.profile = SimpleNamespace(large_java_heap=False)
    m.remapped = True; m.quanta = 12; m.irq_entries = 7
    m.board = SimpleNamespace(interrupts=SimpleNamespace(depth=0),
        timers=SimpleNamespace(elapsed_ticks=384, epochs=12), untouched_cause=0x200)
    m.memory = SimpleNamespace(descriptors=[SimpleNamespace(base=0,size=0x60000,permissions='rw'),
        SimpleNamespace(base=0x03000000,size=0x3CEBB8,permissions='rw')])
    m.trace = lambda *args, **kwargs: None
    base, size, sp, tcb, channel = 0x34CF8, 0x1F40, 0x36BD8, 0x1BBC, 0x03149A40
    for address, value in ((0x660,0x1A3C),(0x664,50),(0x668,0x40),
        (module.TCB_CURRENT,tcb),(tcb+0x18,base),(tcb+0x1C,size),(base,module.GUI_ENTRY),
        (0x03B848A8,40),(0x03B848B0,0x031496A8)):
        put(address,value)
    put(0x2D34,0,1);put(0x2D35,0,1)
    frame = [sp+32, 0x100, channel+0xC, 0, 0, 0, 0, 0x03E3D6A3]
    for index,value in enumerate(frame): put(sp+4*index,value)
    put(sp+32, b'\x01'+bytes(11)); put(sp-8,b'OLD-FRAM')
    m.cpu.set_reg(4,channel);m.cpu.set_reg(7,sp+32)
    m.cpu.set_reg(13,sp);m.cpu.set_reg(15,module.BOUNDARY)
    target = dict(id=109, widget=0x032BA600, buffer=0x0300BEB0, capacity=160,
        state=0x032ACF10,header=0x032ACF10,context=0x032ADA88,root=0x032BA2FC,
        view_state=0x032C730C, encoding_is_numeric=True,
        native_numeric_characters='0123456789+P.*#', identity=('declared host field',1))
    adapter = module.NativeTextInput.__new__(module.NativeTextInput)
    adapter.machine,adapter.cpu=m,m.cpu
    adapter.enabled=adapter.supported=True;adapter.pending=deque()
    adapter.active=adapter.saved=adapter.return_hook=None
    adapter.counts=Counter();adapter.recent=deque(maxlen=32)
    adapter._begin_token,adapter._return_token=object(),object()
    adapter._handoff=None
    adapter.boundary_hook=hook_add('host-only boundary')
    monkeypatch.setattr(adapter,'_validate_code',lambda:None)
    monkeypatch.setattr(module,'focused_text_target',lambda machine:target)
    monkeypatch.setattr(module,'_architecture',lambda cpu,saved=None:deepcopy(vars(cpu) if saved is None else saved))
    module._owners[m]=ref(adapter)
    yield SimpleNamespace(m=m,a=adapter,target=target,put=put,memory=memory,writes=writes,
        hooks=hooks,deleted=deleted,sp=sp,tcb=tcb,channel=channel)
    adapter.close(disposing=True)


def test_host_admission_encodes_bmp_and_keeps_phone_state_untouched(host):
    h=host;before=(deepcopy(vars(h.m.cpu)),dict(h.memory),deepcopy(vars(h.m.board.timers)))
    assert h.a.queue_text('200')['accepted']==list(map(ord,'200'))
    assert module.NativeTextInput.encode('0',True)==b'0'
    assert module.NativeTextInput.encode('A')==b'\x80\x00A'
    assert module.NativeTextInput.encode('\u0416')==b'\x80\x04\x16'
    assert not h.writes and before==(vars(h.m.cpu),h.memory,vars(h.m.board.timers))


@pytest.mark.parametrize('text',('\n','\x00','\ud800','\U0001f600','A','\u0416'))
def test_invalid_or_non_number_input_rejected_before_any_borrow(host,text):
    h=host
    assert h.a.queue_text(text)['accepted']==[]
    assert not h.a.pending and not h.writes and h.a.active is None


def test_printable_bmp_general_field_uses_original_wide_representation(host):
    h=host;h.target['encoding_is_numeric']=False
    assert h.a.queue_text('A\u0416')['accepted']==[65,0x416]
    assert not h.writes


@pytest.mark.parametrize('changed',('entry','pool','stride','tcb','depth','gate','scheduler',
    'saved-output','saved-channel','channel-index','output-overlap','output-kind','stack-reserve','lease','pending'))
def test_foreign_receive_context_never_starts_a_call(host,changed):
    h=host;h.a.queue_text('2')
    if changed=='entry':h.put(0x34CF8,module.GUI_ENTRY+2)
    elif changed=='pool':h.put(0x660,0x1A40)
    elif changed=='stride':h.put(0x668,0x44)
    elif changed=='tcb':h.put(module.TCB_CURRENT,h.tcb+4)
    elif changed=='depth':h.put(0x2D35,1,1)
    elif changed=='gate':h.m.board.interrupts.depth=1
    elif changed=='scheduler':h.put(0x2D34,1,1)
    elif changed=='saved-output':h.put(h.sp,h.sp+36)
    elif changed=='saved-channel':h.put(h.sp+8,h.channel+0x10)
    elif changed=='channel-index':h.m.cpu.set_reg(4,0x031496A8+41*0x28)
    elif changed=='output-overlap':h.m.cpu.set_reg(7,h.sp-16);h.put(h.sp,h.sp-16)
    elif changed=='output-kind':h.put(h.sp+32,3,1)
    elif changed=='stack-reserve':h.put(h.tcb+0x18,h.sp-0x100)
    elif changed=='lease':h.m.device_transaction=object()
    elif changed=='pending':h.m.pending=('irq',2)
    before=(deepcopy(vars(h.m.cpu)),dict(h.memory),h.m.pending)
    h.a._boundary(h.m.uc,module.BOUNDARY,2,None)
    assert h.a.active is None and h.a._handoff is None and not h.writes
    assert before==(vars(h.m.cpu),h.memory,h.m.pending)


def test_save_cancels_idle_host_queue_but_refuses_actual_borrow_before_mutation(host):
    h=host;h.a.queue_text('2');module.before_save(h.m)
    assert not h.a.pending and not h.writes
    h.a.queue_text('2');assert h.a.begin()
    before=(dict(h.memory),deepcopy(vars(h.m.cpu)))
    with pytest.raises(ValueError,match='Finish'):module.before_save(h.m)
    assert before==(h.memory,vars(h.m.cpu))


def test_state_preflight_refuses_borrow_before_any_device_validation(host, monkeypatch):
    from ot756 import state
    h=host;h.a.queue_text('2');assert h.a.begin()
    before=(dict(h.memory),deepcopy(vars(h.m.cpu)))
    monkeypatch.setattr(state, '_bank_timer_live_state',
        lambda machine: pytest.fail('Device validation ran before the borrow preflight'))
    with pytest.raises(ValueError,match='Finish'):
        state.before_save(h.m)
    assert before==(h.memory,vars(h.m.cpu))


def test_changed_code_refuses_before_argument_or_cpu_mutation(host, monkeypatch):
    # Explicitly prevalidated host identity; this does not claim a supported ROM.
    h=host;raw=b'declared original code'
    h.a.image=raw
    h.a.firmware=h.m.firmware=SimpleNamespace(data=raw,file_data=raw)
    h.a.code=((0x03E60E76,b'ABC'),)
    h.put(0x03E60E76,b'ABD')
    monkeypatch.setattr(h.a,'_validate_code',
        module.NativeTextInput._validate_code.__get__(h.a))
    h.a.queue_text('2');before=(dict(h.memory),deepcopy(vars(h.m.cpu)))
    with pytest.raises(Trap,match='original code/table'):
        h.a.begin()
    assert before==(h.memory,vars(h.m.cpu)) and not h.writes
    assert h.a.active is None and len(h.a.pending)==1


def test_owned_return_handoffs_restore_full_cpu_and_only_argument_frame(host):
    """Declared host returns test restoration; no native instructions claimed."""
    h=host;h.a.queue_text('2');origin=h.m.cpu.save()
    receive=h.m.read(h.sp,44);assert h.a.begin()
    assert h.m.cpu.reg(15)==module.COMMIT and h.m.cpu.reg(13)==h.sp-8
    for phase in range(4):
        h.m.cpu.set_reg(15,module.BOUNDARY);h.m.cpu.set_reg(0,0)
        h.m.cpu.cp15['control']^=1;h.m.cpu.banks['irq'][0]^=1
        h.m.quanta+=1;h.m.board.timers.elapsed_ticks+=32
        h.a._returned(h.m.uc,module.BOUNDARY,2,None)
        assert h.m.pending==('stop',h.a._return_token)
        h.m.pending=None
        assert h.a.after_run(h.a._return_token)=='budget_exhausted'
    assert vars(h.m.cpu)==origin and h.m.read(h.sp,44)==receive
    assert h.m.read(h.sp-8,8)==b'OLD-FRAM'
    assert h.m.board.timers.elapsed_ticks==512 and h.m.board.untouched_cause==0x200
    assert h.a.active is None and h.m not in module._borrowed
    assert h.a.recent[-1]['result']==0 and h.a.counts['completed']==1
    assert all(address==h.sp-8 for address,_ in h.writes)


@pytest.mark.parametrize('changed',('frame','output'))
def test_receive_frame_and_output_corruption_cannot_complete_restore(host,changed):
    h=host;h.a.queue_text('2');assert h.a.begin()
    h.m.cpu.set_reg(15,module.BOUNDARY)
    h.put(h.sp+(4 if changed=='frame' else 32),0x55,1)
    with pytest.raises(Trap,match='owner/frame/output'):h.a.on_return()
    with pytest.raises(ValueError,match='Finish'):module.before_save(h.m)


def test_foreign_receive_does_not_complete_owned_callback_and_timeout_is_terminal(host):
    h=host;h.a.queue_text('2');assert h.a.begin()
    h.put(module.TCB_CURRENT,h.tcb+0x40)
    before=(dict(h.memory),deepcopy(vars(h.m.cpu)))
    h.a._returned(h.m.uc,module.BOUNDARY,2,None)
    assert h.m.pending is None and h.a.active is not None
    assert before==(h.memory,vars(h.m.cpu))
    h.m.quanta+=h.a.MAX_CALL_OPPORTUNITIES
    with pytest.raises(Trap,match='bounded host call'):h.a.after_run('budget_exhausted')
    assert h.m.halted and not h.hooks
    with pytest.raises(ValueError,match='interrupted'):module.before_save(h.m)


@pytest.fixture
def posted_browser_character(host):
    h = host
    h.a.drive_browser_dispatch = True
    h.target.update(kind='native_browser', read_only=False, lock_depth=0, owned_extents=[],
                    content=b'', cursor=0)
    h.a.browser_outstanding = dict(codepoint=ord('f'), identity=h.target['identity'],
                                   expected=b'f', cursor=1, started_quanta=h.m.quanta)
    h.put(module.BROWSER_PRIORITY_QUEUE, 1, 2)
    h.put(module.BROWSER_PRIORITY_QUEUE + 4, h.a.encode_browser('f'))
    h.put(module.BROWSER_PUMP_ENABLED, 1, 1)
    return h


def test_campaign_pumps_one_already_posted_character_after_producer_return(posted_browser_character):
    h = posted_browser_character
    original_cpu = h.m.cpu.save()
    h.m.quanta += h.a.MAX_CALL_OPPORTUNITIES
    h.a.after_run('budget_exhausted')
    assert h.a.browser_outstanding and not h.a.counts['browser_delivery_unobserved']
    assert h.a.begin()
    assert h.m.cpu.reg(15) == module.BROWSER_PUMP
    assert h.a.active['kind'] == 'browser_pump'
    assert h.m.read(module.BROWSER_PRIORITY_QUEUE + 4, 8) == h.a.encode_browser('f')

    # The callback and the queued text are guest-owned. Declare what the
    # native return and consumed queue would supply to the host observer.
    h.put(module.BROWSER_PRIORITY_QUEUE, 0, 2)
    h.target.update(content=b'f', cursor=1)
    h.m.cpu.set_reg(15, module.BOUNDARY)
    h.a.on_return()
    assert h.m.cpu.save() == original_cpu
    assert h.m.read(h.sp - 8, 8) == b'OLD-FRAM'
    h.a.after_run('budget_exhausted')
    assert h.a.counts['browser_pumped'] == h.a.counts['completed'] == 1
    assert h.a.counts['browser_posted'] == 0 and h.a.browser_outstanding is None


@pytest.mark.parametrize('blocked', ['foreign character', 'normal event', 'busy', 'already called', 'disabled'])
def test_campaign_pump_requires_the_exact_idle_browser_event(posted_browser_character, blocked):
    h = posted_browser_character
    if blocked == 'foreign character':
        h.put(module.BROWSER_PRIORITY_QUEUE + 4, h.a.encode_browser('z'))
    elif blocked == 'normal event':
        h.put(module.BROWSER_EVENT_QUEUE, 1, 2)
    elif blocked == 'busy':
        h.put(module.BROWSER_DISPATCH_BUSY, 1)
    elif blocked == 'already called':
        h.a.browser_outstanding['pump_called'] = True
    else:
        h.a.drive_browser_dispatch = False
    assert not h.a.begin()
    assert not h.writes


def test_close_refuses_active_context_until_explicit_old_machine_disposal(host):
    h=host;h.a.queue_text('2');assert h.a.begin()
    before=(dict(h.memory),deepcopy(vars(h.m.cpu)),dict(h.hooks))
    with pytest.raises(ValueError,match='active'):h.a.close()
    assert before==(h.memory,vars(h.m.cpu),h.hooks)
    h.a.close(disposing=True)
    assert h.m.halted and not h.hooks
    assert before[:2]==(h.memory,vars(h.m.cpu))
    with pytest.raises(ValueError,match='interrupted'):module.before_save(h.m)


def test_transient_unbound_focus_defers_and_known_different_owner_cancels(host,monkeypatch):
    h=host;h.a.queue_text('2')
    monkeypatch.setattr(module,'focused_text_target',lambda machine:None)
    assert h.a.begin() is False and len(h.a.pending)==1 and not h.writes
    monkeypatch.setattr(module,'focused_text_target',lambda machine:dict(h.target,identity=('different',2)))
    assert h.a.begin() is False and not h.a.pending and not h.writes


@pytest.mark.parametrize('blocked', ('unbound', 'pinned', 'dispatch-busy', 'native-event'))
def test_unavailable_browser_target_does_not_stop_the_original_receive(host, monkeypatch, blocked):
    h = host
    h.target.update(kind='native_browser', read_only=False, lock_depth=0, encoding_is_numeric=False)
    assert h.a.queue_text('F')['accepted'] == [ord('F')]
    if blocked == 'unbound':
        monkeypatch.setattr(module, 'focused_text_target', lambda machine: None)
    elif blocked == 'pinned':
        h.target['lock_depth'] = 1
    elif blocked == 'dispatch-busy':
        h.put(module.BROWSER_DISPATCH_BUSY, 1)
    else:
        h.put(module.BROWSER_PRIORITY_QUEUE, 1, 2)

    monkeypatch.setattr(h.m.uc, 'emu_stop', lambda: pytest.fail('Original receive was stopped'))
    before = h.m.cpu.save()
    h.a._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending is None and h.a._handoff is None and h.a.active is None
    assert len(h.a.pending) == 1 and h.m.cpu.save() == before and not h.writes

    monkeypatch.setattr(module, 'focused_text_target', lambda machine: h.target)
    h.target['lock_depth'] = 0
    h.put(module.BROWSER_DISPATCH_BUSY, 0)
    h.put(module.BROWSER_PRIORITY_QUEUE, 0, 2)
    monkeypatch.setattr(h.m.uc, 'emu_stop', lambda: None)
    h.a._boundary(h.m.uc, module.BOUNDARY, 2, None)
    assert h.m.pending == ('stop', h.a._begin_token)
