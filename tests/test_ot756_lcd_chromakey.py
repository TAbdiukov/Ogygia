"""Controlled complete original ARM chromakey copies, not boot/Home proof.

The copied instruction bytes are original. Probe/window/key/source/stack inputs
are explicitly arranged; no graphics callback or routine is replaced. These
fixtures validate RGB565 wire traffic and the existing virtual GRAM projection,
not physical panel orientation, native GUI admission, or the 666 format.
"""
from copy import deepcopy
import struct

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.lcd import DATA_BASE,DATA_SIZE,SELECTOR_BASE,BUS_CONFIGURATION
from ot756.state import dispose
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_flash_execute import until
from test_ot756_frame_poll_yield import guest_state
from test_ot756_mailbox_demand import architecture

FRONT,BACK,STACK,RETURN=0x03110000,0x03112000,0x58000,0x03BB9A6E
KEY_ADDRESS,KEY=0x0315F674,0xF821F81F
# entry, native store, front pixels per 256-byte row (0 means contiguous),
# original saved-register bytes. Counts are positive multiples of the row.
ROUTINES=((0x10BA4,0x10C48,32,52),(0x10C78,0x10D1C,64,52),
          (0x10D4C,0x10E6C,0,56))


def at(m,pc,cpsr=0xA00000F3):
    m.uc.reg_write(UC_ARM_REG_CPSR,cpsr)
    m.cpu.branch(pc|(1 if cpsr&32 else 0))


def window(m,count,*,x=5,y=7,width=8):
    """Declared original probe plus known endpoint configuration, not boot."""
    lcd=m.board.lcd
    if not lcd.id_read_count:
        m.board.configuration[BUS_CONFIGURATION]=3
        m.cpu.set_reg(14,0x03BBAFAD);at(m,0x03BBAF5E)
        lcd.write(SELECTOR_BASE,2,0);at(m,0x03BBAF64)
        assert lcd.read(DATA_BASE,2)==0x0773
    at(m,0x03BBB4B8)
    height=count//width
    for index,value in ((0x16,(x+width-1)<<8|x),
            (0x17,(y+height-1)<<8|y),(0x21,y<<8|x),(5,0x1230)):
        lcd.write(SELECTOR_BASE,2,index);lcd.write(DATA_BASE,2,value)
    m.board.configuration[BUS_CONFIGURATION]=3
    lcd.write(SELECTOR_BASE,2,0x22)
    return lcd


def merged(front,back):
    """Independent ordered branch oracle, including unequal key halves."""
    if front==KEY:return back
    if front>>16==KEY&0xFFFF:return (back&0xFFFF0000)|(front&0xFFFF)
    if front&0xFFFF==KEY>>16:return (front&0xFFFF0000)|(back&0xFFFF)
    return front


def inputs(m,routine,count,*,constant=None):
    _,_,row,_=routine
    words=(KEY,0xF81F1234,0x2345F821,0x56783456,
           0xF81FF821,0x0000FFFF,0xF821F81F,0xABCD0123)
    stride=128 if row else count
    rows=count//row if row else 1
    front=bytearray(b'\xAD\xDE'*(stride*rows))
    back=[];expected=[]
    for i in range(count//2):
        value=constant if constant is not None else words[i%len(words)]
        background=(0x4000+i*2)<<16|(0x2000+i*2+1)
        offset=(i//(row//2)*256+i%(row//2)*4) if row else i*4
        front[offset:offset+4]=struct.pack('<I',value)
        back.append(background);expected.append(merged(value,background))
    m.w32(KEY_ADDRESS,KEY)
    m.write(FRONT-4,b'F'*4+front+b'F'*4)
    m.write(BACK-4,b'B'*4+struct.pack('<'+'I'*len(back),*back)+b'B'*4)
    return bytes(front),struct.pack('<'+'I'*len(back),*back),expected


def enter(m,routine,count):
    for r in range(13):m.cpu.set_reg(r,0x12340000+r)
    for r,value in enumerate((FRONT,BACK,DATA_BASE,count)):m.cpu.set_reg(r,value)
    m.cpu.set_reg(13,STACK);m.cpu.set_reg(14,RETURN|1)
    m.write(STACK-64,b'S'*72)
    at(m,routine[0],0xA00000D3)  # ARM SVC, interrupts explicitly inhibited.
    return tuple(m.cpu.reg(r) for r in range(15))


def run_original(m,routine,count):
    registers=enter(m,routine,count)
    until(m,RETURN,budget=100,quantum=1000)
    assert tuple(m.cpu.reg(r) for r in range(15))==registers
    # The terminal original SUBS reaches zero. BX returns to the declared
    # Thumb sentinel without executing its first instruction.
    assert m.cpu.cpsr&0xF000003F==0x60000033
    assert m.cpu.reg(15)==RETURN and m.pending is None
    assert m.read(STACK-64,64-routine[3])==b'S'*(64-routine[3])
    assert m.read(STACK,8)==b'S'*8


@pytest.mark.parametrize('routine,count',(
    (ROUTINES[2],8),(ROUTINES[2],16),(ROUTINES[2],24),
    (ROUTINES[0],64),(ROUTINES[0],96),
    (ROUTINES[1],128),(ROUTINES[1],192)))
def test_complete_original_arm_copies_merge_key_and_preserve_sources_and_registers(
        controlled_library,routine,count):
    m=controlled_library;lcd=window(m,count)
    front,back,words=inputs(m,routine,count)
    outside=deepcopy(lcd.gram_pixels);irq=deepcopy(m.board.interrupts.snapshot())
    flash=m.flash.snapshot();flash_backing=m.flash._baseline
    ticks=m.board.timers.elapsed_ticks;baseline=lcd.wire_word_writes
    run_original(m,routine,count)
    traffic=[r for r in lcd.transactions if r['pc']==routine[1]]
    assert [(r['address'],r['width'],r['value']) for r in traffic]==[
        (DATA_BASE+4*i,4,value) for i,value in enumerate(words)]
    assert lcd.wire_word_writes==baseline+count//2
    pixels=[half for value in words for half in (value&0xFFFF,value>>16)]
    expected=outside[:]
    for i,value in enumerate(pixels):expected[(7+i//8)*128+5+i%8]=value
    assert lcd.gram_pixels==expected and lcd.gram_written_count==count
    assert lcd.gram_formats==[16 if value is not None else None for value in expected]
    assert lcd.gram_cursor==(5,7) and lcd.pending_sample is lcd.pending_entry is None
    assert lcd.projection()['rgb'] is None
    assert m.read(FRONT-4,len(front)+8)==b'F'*4+front+b'F'*4
    assert m.read(BACK-4,len(back)+8)==b'B'*4+back+b'B'*4
    assert m.u32(KEY_ADDRESS)==KEY
    expected_flash=deepcopy(flash)
    expected_flash['elapsed_ticks']+=m.board.timers.elapsed_ticks-ticks
    assert m.board.interrupts.snapshot()==irq and m.flash.snapshot()==expected_flash
    assert type(flash_backing) is bytes and m.flash._baseline is flash_backing
    lcd.validate_state()


def test_duplicate_original_burst_keeps_known_rgb_cache_but_advances_native_diagnostics(controlled_library):
    m=controlled_library;lcd=window(m,20480,x=0,y=0,width=128)
    # Existing endpoint traffic explicitly supplies this known baseline plane;
    # it is not a reset frame or a claim that a full native GUI was rendered.
    at(m,0x10AA8,0x13)
    for _ in range(20480//2):lcd.write(DATA_BASE,4,0x12341234)
    rgb=lcd.projection()['rgb'];plane=lcd.gram_pixels[:]
    window(m,8);inputs(m,ROUTINES[2],8,constant=0x12341234)
    before=(lcd.wire_word_writes,lcd.gram_pixel_writes)
    run_original(m,ROUTINES[2],8)
    assert lcd.gram_pixels==plane and lcd.projection()['rgb'] is rgb
    assert (lcd.wire_word_writes,lcd.gram_pixel_writes)==(before[0]+4,before[1]+8)
    assert lcd.gram_cursor==(5,7)
    lcd.validate_state()


def test_new_arm_transaction_history_replaces_resaves_and_continues_without_source_effects(
        controlled_library,tmp_path):
    m=controlled_library;window(m,8);inputs(m,ROUTINES[2],8)
    run_original(m,ROUTINES[2],8)
    before=guest_state(m);a=b=None
    try:
        first=tmp_path/'chromakey.ppst';second=tmp_path/'chromakey-resaved.ppst'
        save_state(m,first);a=load_state(m,first)
        assert a is not m and guest_state(a)==before
        save_state(a,second);b=load_state(a,second)
        assert b is not a and guest_state(b)==before
        window(b,64,x=20,y=30);inputs(b,ROUTINES[0],64)
        run_original(b,ROUTINES[0],64)
        b.board.lcd.validate_state()
        assert b.board.lcd.gram_written_count==72
        assert guest_state(a)==guest_state(m)==before
    finally:
        if b is not None:dispose(b)
        if a is not None:dispose(a)


@pytest.mark.parametrize('fault',('code','pool','lifetime','Thumb','mode','bus',
    'byte','extent','alignment','selector','unknown-pc'))
def test_bad_execution_or_bus_form_rejects_before_lcd_pixels_or_diagnostics(
        controlled_library,fault):
    m=controlled_library;lcd=window(m,8);inputs(m,ROUTINES[2],8)
    enter(m,ROUTINES[2],8);at(m,0x10E6C,0x13)
    address,width,value=DATA_BASE,4,0x12345678
    if fault=='code':m.memory.write_code(0x10D4C,bytes([m.read(0x10D4C,1)[0]^1]))
    elif fault=='pool':m.w32(0x10E80,m.u32(0x10E80)^4)
    elif fault=='lifetime':m.remapped=False
    elif fault=='Thumb':at(m,0x10E6C,0x33)
    elif fault=='mode':at(m,0x10E6C,0x12)
    elif fault=='bus':m.board.configuration[BUS_CONFIGURATION]=0x8003
    elif fault=='byte':width=1
    elif fault=='extent':address=DATA_BASE+DATA_SIZE//2
    elif fault=='alignment':address=DATA_BASE+2
    elif fault=='selector':lcd.selected=None
    else:at(m,0x10E80,0x13)
    before=(architecture(m),deepcopy(lcd.summary()),lcd.gram_pixels[:],
            lcd.gram_formats[:],m.flash.snapshot(),m.board.interrupts.snapshot())
    with pytest.raises(Trap):lcd.write(address,width,value)
    assert (architecture(m),lcd.summary(),lcd.gram_pixels,lcd.gram_formats,
            m.flash.snapshot(),m.board.interrupts.snapshot())==before
