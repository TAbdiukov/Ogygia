"""Native IIR discard and explicitly injected virtual-wire experiment."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn import arm_const as arm

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_uart_rx_cause import OpaqueUARTRXCause, DESCRIPTORS
from phoneemu.errors import Trap
from phoneemu.savestates import load_state


@pytest.fixture(scope='module',params=[0,1])
def evidence(request):
    index=request.param
    firmware, filename = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get(
        'OT208_UART1_RX_STATE' if index else 'OT208_UART_RX_STATE')
    if not firmware or not filename:
        pytest.skip('external image and genuine explicit-wire native pre-IIR archive required')
    path=Path(filename)
    assert sha256(path.read_bytes()).hexdigest() == (
        'bbd8a5b9de34d90f3acb48b7f366c4eaa8a8b907f627ed71355d826f94e5989d' if index else
        'c16f08e25b67be0eda37637169593ace85a36979b34c2ded24f39975f92dcc23')
    proof=json.loads((path.parent/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['guest_patches'] is False
    profile=OT208Profile(**json.loads((path.parent/'selected-profile.json').read_text()))
    return firmware,path,profile,index


@pytest.fixture(scope='module')
def actual(evidence):
    return load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])


@pytest.fixture
def source(actual,evidence):
    m=actual
    index=evidence[3];descriptor=DESCRIPTORS[index]
    f=SimpleNamespace(image=m.firmware.data, regs=[m.cpu.reg(n) for n in range(16)],
        index=index,descriptor=descriptor,
        channel=deepcopy(m.uarts.channels[index].snapshot()),irq=deepcopy(m.interrupts.snapshot()),
        line=m.native_irq_line(descriptor['logical_source']), clock=m.device_clock(),
        code=bytearray(m.read(descriptor['code_start'],descriptor['code_size'])))
    def read(address,size):
        assert (address,size)==(descriptor['code_start'],descriptor['code_size'])
        return bytes(f.code)
    f.owner=OpaqueUARTRXCause(f.image,memory_read=read,registers=lambda n:f.regs[n],
        channel_snapshot=lambda:f.channel,interrupt_snapshot=lambda:f.irq,
        native_irq_line=lambda source:f.line if source==descriptor['logical_source'] else None,
        device_clock=lambda:f.clock,channel_index=index,enabled=True)
    return f


def issue(f, **changes):
    return f.owner.read_override(**(dict(address=f.descriptor['base']+8,width=2,
        pc=f.descriptor['read_pc'],sp=f.regs[13])|changes))


def test_intrinsic_default_and_first_native_source_leave_all_inputs_unchanged(source):
    f=source
    f.owner.enabled=False
    assert issue(f) is None
    f.owner.enabled=True
    before=deepcopy((f.channel,f.irq,f.regs))
    assert issue(f)==4
    assert (f.channel,f.irq,f.regs)==before
    assert f.owner.snapshot()['known_mask']==0x1F
    assert f.owner.snapshot()['unknown_mask']==0xFFE0
    with pytest.raises(Trap):issue(f)


@pytest.mark.parametrize('kind',['byte','word','repeat','no-irq','wrong-map','five','seven','lcr','ier','fcr',
    'line-error','tx','empty-transmitter','source-register','stack','code'])
def test_missing_or_changed_native_sources_cannot_supply_a_cause(source,kind):
    f=source
    changes={}
    if kind=='byte':changes['width']=1
    elif kind=='word':changes['width']=4
    elif kind=='repeat':assert issue(f)==4
    elif kind=='no-irq':f.irq['recent'].pop()
    elif kind=='wrong-map':f.line^=1
    elif kind=='five':f.channel['queued_rx'].pop()
    elif kind=='seven':f.channel['queued_rx'].append(0)
    elif kind in ('lcr','ier','fcr'):f.channel[kind]^=1
    elif kind=='line-error':f.channel['modem_status']=1
    elif kind=='tx':f.channel['tx']=[1]
    elif kind=='empty-transmitter':f.channel['tx_ready']=False
    elif kind=='source-register':f.regs[0]^=4
    elif kind=='stack':changes['sp']=f.regs[13]+4
    elif kind=='code':f.code[0]^=1
    with pytest.raises(Trap):issue(f,**changes)
    assert f.owner.snapshot()['issued'] is (kind=='repeat')


def test_all_2048_unknown_upper_patterns_converge_with_identical_registers_and_flags(source):
    f=source
    cpu=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
    cpu.mem_map(0x08101000,8192)
    cpu.mem_write(f.descriptor['code_start'],bytes(f.code))
    results=set()
    for upper in range(2048):
        cpu.reg_write(arm.UC_ARM_REG_CPSR,0x10000033)
        cpu.reg_write(arm.UC_ARM_REG_R0,4|(upper<<5))
        cpu.reg_write(arm.UC_ARM_REG_R1,0xFFFFFFFF)
        cpu.emu_start(f.descriptor['path'][0]|1,f.descriptor['path'][-1],count=len(f.descriptor['path'])-1)
        results.add((cpu.reg_read(arm.UC_ARM_REG_R0),cpu.reg_read(arm.UC_ARM_REG_R1),
                     cpu.reg_read(arm.UC_ARM_REG_CPSR),cpu.reg_read(arm.UC_ARM_REG_PC)))
    assert results=={(4,0xF7C0 if f.index else 0,0x33 if f.index else 0x10000033,f.descriptor['path'][-1])}


def test_original_machine_consumes_six_explicit_wire_bytes_via_the_native_isr(evidence):
    m=load_state(OT208Machine(evidence[0],evidence[2]),evidence[1])
    index=evidence[3];descriptor=DESCRIPTORS[index]
    model=OpaqueUARTRXCause(m.firmware.data,memory_read=m.read,registers=m.cpu.reg,
        channel_snapshot=m.uarts.channels[index].snapshot,interrupt_snapshot=m.interrupts.snapshot,
        native_irq_line=m.native_irq_line,device_clock=m.device_clock,channel_index=index,enabled=True)
    original=m.uarts.read
    reads=[]
    def read(address,width):
        value=model.read_override(address,width,pc=m.cpu.reg(15),sp=m.cpu.reg(13))
        if value is not None:
            m.arm_opaque_control_sequence(model)
            return value
        value=original(address,width)
        if address==descriptor['base']:reads.append((width,value,m.cpu.reg(15)))
        return value
    # Explicit test-only route: production UART IRQ delivery remains strict.
    m.uarts.read=read
    before=m.diagnostic_memory_read(0,0x100000)
    keys=m.native_key_event_count
    limit=m.instruction_clock()+200000
    while m.instruction_clock()<limit:
        assert m.run(1,quantum=min(10000,limit-m.instruction_clock()))=='budget_exhausted'
    assert reads==[(2,value,0x081AC480) for value in b'AT\r\n\r\n']
    assert model.snapshot()['completed'] is True
    assert not m.uarts.channels[index].rx and not m.uarts.channels[index].tx
    after=m.diagnostic_memory_read(0,0x100000);payload=b'AT\r\n\r\n'
    assert any(after.startswith(payload,n) and not before.startswith(payload,n)
               for n in range(len(after)-len(payload)+1))
    if index==0:assert m.read(0x411C8,6)==payload
    assert m.native_key_event_count==keys


@pytest.mark.parametrize('kind',['unexpected-write','register','queue','path'])
def test_unknown_bits_remain_confined_until_native_convergence(source,kind):
    f=source
    path=f.descriptor['path']
    assert issue(f)==4
    if kind=='unexpected-write':
        with pytest.raises(Trap):f.owner.observe_guest_write(0,1,0,pc=path[0])
        return
    if kind=='register':f.regs[2]^=1
    elif kind=='queue':f.channel['queued_rx'][0]^=1
    with pytest.raises(Trap):f.owner.observe_instruction(path[0]+(2 if kind=='path' else 0),
        r0=4,r1=f.regs[1],cpsr=0x33,sp=f.regs[13])
