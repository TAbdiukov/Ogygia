"""Original IRQ pending loads observe every real controller mutation."""
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot715 import state
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.native_hooks import NativeHooks
from phoneemu.savestates import load_state, save_state
from test_ot715_dsp_read_cache import Trace


@pytest.fixture
def phones(tmp_path):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT715 image')
    if not getattr(NativeHooks('auto'), 'live_scalar_reads_available', False):
        pytest.skip('optional live scalar MMIO extension is unavailable')
    instances = []
    def create(enabled=True, trace_type=Trace):
        phone = OT715Machine(Path(filename), native_hooks='native',
            native_poll_cache_enabled=enabled, trace=trace_type(),
            profile=OT715Profile(auto_power_on=False), fresh_nvram=True,
            output_dir=tmp_path/str(len(instances)), audio_config={'enabled': False})
        instances.append(phone)
        return phone
    create.instances = instances
    yield create
    for phone in reversed(instances):
        state.dispose(phone)


def load(phone, address=0x060028A8, pc=0xD4):
    opcode = int.from_bytes(phone.read(pc, 4), 'little')
    assert opcode & 0xFFF000F0 == 0xE1D000B0
    rn, rd = (opcode >> 16) & 15, (opcode >> 12) & 15
    addend = ((opcode >> 4) & 0xF0) | (opcode & 15)
    phone.cpu.set_reg(rn, address-addend)
    phone.cpu.branch(pc)
    phone._run_cpu(1)
    assert phone.pending is None
    return phone.cpu.reg(rd)


def observable(phone):
    return (phone.cpu.snapshot(), phone.devices.snapshot(), dict(phone.devices.polls),
            phone.irq.snapshot(), phone.time, phone.pending)


@pytest.mark.parametrize('address,pc', [(0x060028A8,0xD4),(0x060028A8,0x248),
                                     (0x060028AC,0xD0),(0x060028AC,0x244)])
def test_original_loads_follow_mask_pending_and_fiq_routes(phones,address,pc):
    slow, fast = phones(False), phones(True)
    shift = 16 if address == 0x060028AC else 0
    for source, fiq in ((3,False),(17,False),(17,True),(27,False),(3,True)):
        for phone in (slow, fast):
            phone.irq.mask = 0
            phone.irq.pending = 1 << source
            phone.irq.config[source] = 0x20 if fiq else 0
            for _ in range(8):
                assert load(phone,address,pc) == (phone.irq.irq_pending >> shift) & 0xFFFF
            phone.irq.write(0x06002898+(4 if source >= 16 else 0),2,1 << (source%16))
            assert load(phone,address,pc) == 0
        assert observable(fast) == observable(slow)
    assert fast.irq_gate_reads.status_fast_reads > 0
    assert slow.irq_gate_reads.status_fast_reads == 0


def test_same_interval_real_controller_mutations_refresh_the_live_source(phones):
    slow, fast = phones(False), phones(True)
    for phone in (slow, fast):
        for _ in range(3):
            assert load(phone) == 0
        phone.irq_boundary.running = True
        phone.irq_gate_reads.begin_slice()
        phone.dsp_read_cache.begin_slice()
        try:
            for pending, mask in ((8,0),(0x20008,8),(0,0),(8,8),(8,0)):
                # Public controller operations are the same ones used by real
                # MMIO and peripheral completion callbacks between loads.
                phone.irq.pending = pending
                phone.irq.mask = mask
                phone.irq.sync_gate_counter()
                opcode = int.from_bytes(phone.read(0xD4,4),'little')
                phone.cpu.set_reg((opcode>>16)&15,0x06002800)
                phone.cpu.branch(0xD4)
                phone.cpu.run(1)
                assert phone.cpu.reg((opcode>>12)&15) == pending & ~mask & 0xFFFF
            phone.irq_gate_reads.flush()
        finally:
            phone.dsp_read_cache.end_slice()
            phone.irq_gate_reads.end_slice()
            phone.irq_boundary.running = False
    assert observable(fast) == observable(slow)
    assert fast.irq_gate_reads.status_fast_reads > 0


@pytest.mark.parametrize('change', ['owner','reader','trace','opaque-observer'])
def test_unknown_owners_and_observers_retain_original_callbacks(phones,change):
    phone = phones()
    for _ in range(3):
        load(phone)
    before = phone.irq_gate_reads.status_fast_reads
    calls = []
    original = phone.irq.read
    def read(address,width):
        calls.append((address,width))
        return original(address,width)
    if change == 'owner':
        # A replacement route retains its own normal bus behavior.
        proxy = type('Proxy',(),{'read':staticmethod(read)})()
        phone.devices.routes.insert(0,(0x060028A8,0x060028AA,proxy))
        phone.devices._route_cache.clear()
    elif change == 'reader':
        phone.irq.read = read
    elif change == 'trace':
        phone.irq.trace = lambda *args,**kwargs: None
    else:
        phone.uc.hook_add(UC_HOOK_CODE,lambda *args: None,begin=0xD4,end=0xD4)
    load(phone)
    assert phone.irq_gate_reads.status_fast_reads == before
    if change in ('owner','reader'):
        assert calls == [(0x060028A8,2)]


def test_saved_controller_rebinds_a_fresh_runtime_source(phones,tmp_path):
    phone = phones()
    for _ in range(3):
        load(phone)
    saved = tmp_path/'irq-status.ppst'
    save_state(phone,saved)
    clone = load_state(phone,saved)
    phones.instances.append(clone)
    assert clone.irq_gate_reads.status_source is not phone.irq_gate_reads.status_source
    clone.irq.pending, clone.irq.mask = 8, 0
    assert load(clone) == 8
    assert load(phone) == 0
