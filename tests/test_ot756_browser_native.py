"""Original browser producer/text procedures on a declared native text record.

Real heap/object allocation and the original class-format initializer execute.
The current text mode3 is an explicit fixture input, with its original copied
vtable and native no-op character filter. Full F02214 constructor activation
needs the platform SDK/IME environment and is not claimed here. Dispatcher
focus, reset, URL arrival, network and native worker/render acceptance are not
manufactured/claimed. The real produced event enters F02674 explicitly, and
original dequeue retires it.
"""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from ot756.text_input import BROWSER_POST,NativeTextInput
from ot756.text_targets import BROWSER_PRIORITY_QUEUE
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_flash_execute import until

HEAP,SIZE,STACK,RETURN=0x03200000,0x20000,0x58000,0x03BB9A6E


def call(m,address,*args):
    m.uc.reg_write(UC_ARM_REG_CPSR,0xA00000F3)
    for r in range(8,12):m.cpu.set_reg(r,0x57000 if r==10 else 0xBAD00000+r)
    nonvolatile=tuple(m.cpu.reg(r)for r in range(8,12))
    for r,v in enumerate(args[:4]):m.cpu.set_reg(r,v)
    for i,v in enumerate(args[4:]):m.w32(STACK+4*i,v)
    m.cpu.set_reg(13,STACK);m.cpu.set_reg(14,RETURN|1);m.cpu.branch(address|1)
    until(m,RETURN,budget=1000,quantum=1000)
    assert m.cpu.reg(13)==STACK and tuple(m.cpu.reg(r)for r in range(8,12))==nonvolatile
    assert m.cpu.reg(15)==RETURN and m.pending is None
    return m.cpu.reg(0)


@pytest.fixture
def native_browser_field(controlled_library):
    m=controlled_library
    call(m,0x03ECBAD0,HEAP,SIZE)
    handle=call(m,0x03ECBDA8,160,0)
    buffer_handle=call(m,0x03ECBDA8,32,0)
    widget=m.u32(handle);buffer=m.u32(buffer_handle)
    # Explicit original constructor-default record inputs, not a constructor
    # success or UI-field write claim. Native format initialization follows.
    m.write(widget,bytes(160));m.write(buffer,bytes(32))
    for offset,value in ((0,buffer_handle),(24,1),(40,1),(60,32),(64,128),
                         (80,0x03FBF238),(88,1)):
        m.w32(widget+offset,value)
    m.write(widget+56,(120).to_bytes(2,'little')+(16).to_bytes(2,'little'))
    m.write(widget+84,bytes.fromhex('03000300'))  # Actual declared mode3.
    # ROM table entry3 -> copied native mode record033CBDB0, whose text
    # callback is original F27214; no host callback or return is substituted.
    assert m.u32(0x03F7D0B8+12)==0x033CBDB0
    assert m.u32(0x033CBDB0+24)==0x03F27215
    assert m.read(0x03FBF264,3)==b'*M\0'
    call(m,0x03F2FE6C,widget,widget+96,0x03FBF264)
    assert HEAP<=handle<HEAP+0x7800
    widget=m.u32(handle);assert m.u32(widget-8)==handle and m.u32(widget-4)==160
    call(m,0x03F028F8,handle)  # Original field enable, not a host flag store.
    m.w32(0x03398878,1)  # Declared original queue-ready fixture prerequisite.
    return m,handle


@pytest.mark.parametrize('character',('A','/','\u0416'))
def test_original_producer_and_complete_native_utf8_event_consumer(native_browser_field,character):
    m,handle=native_browser_field;widget=m.u32(handle);buffer=m.u32(m.u32(widget))
    before=m.read(buffer,32);pins=m.u32(widget-12)
    event=NativeTextInput.encode_browser(character)
    assert call(m,BROWSER_POST,2,int.from_bytes(character.encode('utf-8'),'big'))==0
    assert m.read(BROWSER_PRIORITY_QUEUE+4,8)==event
    assert m.read(buffer,32)==before  # Posting cannot insert text itself.
    assert call(m,0x03F02674,handle,BROWSER_PRIORITY_QUEUE+4)==1
    widget=m.u32(handle);buffer=m.u32(m.u32(widget));raw=character.encode('utf-8')
    assert m.read(buffer,len(raw)+1)==raw+b'\0'
    assert int.from_bytes(m.read(widget+4,2),'little')==len(raw)
    assert int.from_bytes(m.read(widget+6,2),'little')==1
    assert m.u32(widget-12)==pins
    call(m,0x03F4B49C,BROWSER_PRIORITY_QUEUE)
    assert m.read(BROWSER_PRIORITY_QUEUE,2)==b'\0\0'


def test_original_full_queue_refusal_keeps_payload_and_field(native_browser_field):
    m,handle=native_browser_field;widget=m.u32(handle);buffer=m.u32(m.u32(widget))
    m.write(BROWSER_PRIORITY_QUEUE,(200).to_bytes(2,'little')+bytes(1602))
    before=m.read(BROWSER_PRIORITY_QUEUE,1604),m.read(widget,160),m.read(buffer,32)
    assert call(m,BROWSER_POST,2,65)==0xFFFFFFFF
    assert before==(m.read(BROWSER_PRIORITY_QUEUE,1604),m.read(widget,160),m.read(buffer,32))


def test_original_append_keeps_one_utf8_byte_stream_and_own_handles(native_browser_field):
    m,handle=native_browser_field
    for char in 'A\u0416':
        event=NativeTextInput.encode_browser(char)
        assert call(m,BROWSER_POST,2,int.from_bytes(char.encode('utf-8'),'big'))==0
        assert m.read(BROWSER_PRIORITY_QUEUE+4,8)==event
        assert call(m,0x03F02674,handle,BROWSER_PRIORITY_QUEUE+4)==1
        call(m,0x03F4B49C,BROWSER_PRIORITY_QUEUE)
    widget=m.u32(handle);buffer=m.u32(m.u32(widget))
    assert m.read(buffer,4)==b'A\xd0\x96\0'
    assert m.read(widget+4,4)==bytes.fromhex('03000200')
    assert m.u32(widget-8)==handle and m.u32(widget-12)&0xFF00==0
