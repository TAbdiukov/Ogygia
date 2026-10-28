"""Declared host witnesses for stack-relative CONTROL RMW; no live guest setup."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ot756 import external_port_completion as config
from ot756.board import Board
from ot756.channel_config import ChannelConfig
from ot756.external_port import ExternalPort
from ot756.interrupts import InterruptController
from ot756.rom_library import RomLibrary
from phoneemu.errors import Trap


@pytest.fixture
def witness():
    # Typed but uninitialized host doubles expose only declared scalar inputs.
    # There is no CPU engine, firmware data or writable guest memory backing.
    m=SimpleNamespace()
    b=Board.__new__(Board);port=ExternalPort.__new__(ExternalPort)
    channel=ChannelConfig.__new__(ChannelConfig);library=RomLibrary.__new__(RomLibrary)
    irq=InterruptController.__new__(InterruptController)
    b.machine=port.machine=channel.machine=library.machine=m
    b.external_port=port;b.channel_config=channel;b.interrupts=irq
    port.stage='available';port.probe_count=1
    port.configuration={config.FIELD:0x2000,config.CONTROL:0x80}
    port.validate_state=lambda:None
    channel.step=0;channel.owner=channel.pending=None;channel.validate_state=lambda:None
    irq.depth=0
    registers={15:config.READ,14:config.LR,13:0x0314C110,10:config.STACK,
               2:config.CONTROL,1:0x1928,4:0x1928,5:0x1928,
               6:0x031639A8,7:0x031639C8}
    words={0x3C330:0x03B24CE7,0x660:0x1A3C,0x664:50,0x668:0x40,
           0x2D30:config.TCB,config.TCB+0x18:config.STACK,
           config.TCB+0x1C:config.SIZE,config.STACK:config.ENTRY,
           registers[13]+0x14:config.LR}
    events=[]
    m.board=b;m.cpu=SimpleNamespace(cpsr=0x60000033,reg=lambda n:registers[n])
    m.rom_library=library;m.device_transaction=None;m.remapped=True;m.pending=None
    m.profile=SimpleNamespace(virtual_external_port=True)
    m.memory=SimpleNamespace(descriptors=(SimpleNamespace(base=config.STACK,size=config.SIZE,permissions='rw'),))
    m.context=lambda:{'pc':registers[15],'sp':registers[13]}
    m.u32=lambda address:words[address]
    m.read=lambda address,size:b'\0' if (address,size)==(0x2D35,1) else pytest.fail('undeclared RAM read')
    library._image=lambda:events.append('image')
    library._original=lambda address,size:events.append(('code',address,size))
    library._ram=lambda address,size,label:events.append(('extent',address,size,label))
    return SimpleNamespace(m=m,port=port,regs=registers,words=words,events=events)


@pytest.mark.parametrize('sp',(0x0314C178,0x0314C110,config.STACK+4,config.STACK+config.SIZE-0x18))
def test_native_leaf_uses_bounded_current_frame_at_each_depth(witness,sp):
    h=witness;h.regs[13]=sp;h.words[sp+0x14]=config.LR
    before=deepcopy(h.regs),deepcopy(h.words),h.m.cpu.cpsr
    assert config.read(h.m,config.CONTROL,2)==0x80
    assert (h.regs,h.words,h.m.cpu.cpsr)==before
    h.regs.update({15:config.WRITE,1:0x2000,0:0x2080})
    before=deepcopy(h.regs),deepcopy(h.words),h.m.cpu.cpsr
    config.write(h.m,config.CONTROL,2,0x2080)
    assert h.port.configuration=={config.FIELD:0x2000,config.CONTROL:0x2080}
    assert (h.regs,h.words,h.m.cpu.cpsr)==before


@pytest.mark.parametrize('changed',('unaligned','bool-sp','below-entry','past-end','return',
                                  'tcb','stack-size','r10','lr','mode','gate'))
def test_changed_stack_or_caller_witness_rejects_without_register_or_memory_effect(witness,changed):
    h=witness
    if changed=='unaligned':h.regs[13]+=2
    elif changed=='bool-sp':h.regs[13]=True
    elif changed=='below-entry':h.regs[13]=config.STACK
    elif changed=='past-end':h.regs[13]=config.STACK+config.SIZE-0x14
    elif changed=='return':h.words[h.regs[13]+0x14]=0x03B27E27
    elif changed=='tcb':h.words[0x2D30]+=0x40
    elif changed=='stack-size':h.words[config.TCB+0x1C]+=4
    elif changed=='r10':h.regs[10]+=4
    elif changed=='lr':h.regs[14]+=2
    elif changed=='mode':h.m.cpu.cpsr=0x13
    elif changed=='gate':h.m.board.interrupts.depth=1
    before=deepcopy(h.regs),deepcopy(h.words),deepcopy(h.port.configuration)
    with pytest.raises(Trap,match='external CONTROL'):
        config.read(h.m,config.CONTROL,2)
    assert (h.regs,h.words,h.port.configuration)==before
