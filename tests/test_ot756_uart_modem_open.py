"""Real UART0 modem helper over a declared initialized native open parent.

The complete B48FB8 PUSH, FLAGS consumers and cache stores execute. Allocator,
GPIO continuation and full UART open are separate native242 route evidence.
"""
from copy import deepcopy
import pytest

from phoneemu.errors import Trap
from ot756.uart import BASES,PHASE_SCALE
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_uart import configured,protected,state
from test_ot756_a800_serial import enter,stop,TX_SP


def helper(m,boundary=0x03B48FDA):
    configured(m,0)
    # Captured channel0 and parent R4/R5/R6/LR match the actual native242
    # B719A0 call. These declared parent inputs are not an allocator claim.
    m.w32(TX_SP+0x20,0)
    enter(m,0x03B48FB8,TX_SP,((0,0),(4,state(0)),(5,0),(6,0)),0x03B71B07)
    stop(m,boundary)
    return m


def test_original_uart0_open_helper_reads_flags_and_publishes_native_modem_cache(controlled_library):
    m=configured(controlled_library,0)
    before=deepcopy(m.board.uart.ports);ticks=m.board.timers.elapsed_ticks
    m.w32(TX_SP+0x20,0)
    enter(m,0x03B48FB8,TX_SP,((0,0),(4,state(0)),(5,0),(6,0)),0x03B71B07)
    stop(m,0x03B48FDA)
    assert m.cpu.reg(13)==TX_SP-8 and m.u32(TX_SP-4)==0x03B71B07
    assert m.read(0x031656C0,2)==b'\0\0'
    expected=deepcopy(before)
    expected[0]['clock_units']+=(m.board.timers.elapsed_ticks-ticks)*PHASE_SCALE
    assert m.board.uart.ports==expected


@pytest.mark.parametrize('change',('width','bank','caller','saved-parent','channel','parent-index','code','depth'))
def test_foreign_modem_open_contexts_reject_atomically(controlled_library,change):
    m=helper(controlled_library,0x03B48FC2);sp=m.cpu.reg(13)
    if change=='bank':m.cpu.set_reg(2,BASES[1])
    elif change=='caller':m.cpu.set_reg(14,0x03B23D0F)
    elif change=='saved-parent':m.w32(sp,state(1))
    elif change=='channel':m.cpu.set_reg(6,1)
    elif change=='parent-index':m.w32(sp+0x28,1)
    elif change=='code':m.memory.write_code(0x03B48FC2,bytes(2))
    elif change=='depth':m.write(0x2D35,b'\1')
    before=protected(m)
    with pytest.raises(Trap):m.board.uart.read(BASES[0]+24,2 if change=='width'else 1)
    assert protected(m)==before
