"""Original channel1 IrDA register tails over an already native-configured UART.

The caller's initialized UART is an explicit prerequisite. The two original
PUSH frames are executed, then only the register tails after power/allocator
calls are entered. No skipped allocator/power return is claimed. Optical peer,
UI activation, natural timeout callback and IrLAP responses remain unverified.
"""
import pytest
from phoneemu.errors import Trap
from phoneemu.savestates import save_state,load_state
from ot756.uart import BASES,PRESCALE
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_uart import configured,protected,epoch
from test_ot756_a800_serial import enter,stop,TX_SP,RETURN,close_prefix

CONTROL=BASES[1]+20


def irda_tail(m,enable=True,*,boundary=None):
    if enable:
        # Actual PUSH/SUB retain the declared original channel1 argument.
        enter(m,0x03B49096,TX_SP,((0,1),(4,1),(5,0x060080A0)),RETURN|1)
        stop(m,0x03B4909A)
        enter(m,0x03B490DA,m.cpu.reg(13),((4,1),(5,0x060080A0)))
        stop(m,0x03B490F6 if boundary is None else boundary)
    else:
        # Original prefix owns its 16-byte frame and the real GPIO8003 store.
        enter(m,0x03B490FA,TX_SP,((0,1),(1,0)),RETURN|1)
        stop(m,0x03B4910C)
        enter(m,0x03B49110,m.cpu.reg(13))
        stop(m,0x03B49126 if boundary is None else boundary)
    return m


def test_original_irda_enable_disable_uart_close_and_reenable_tails(controlled_library):
    m=configured(controlled_library)
    irda_tail(m)
    assert m.board.configuration[PRESCALE]==6 and m.board.configuration[CONTROL]==0x7B
    assert m.board.configuration[0x060080A8]==3
    epoch(m,64)
    assert not m.board.uart.ports[1]['rx'] and not m.board.uart.ports[1]['output']
    irda_tail(m,False)
    assert m.board.configuration[PRESCALE]==6 and m.board.configuration[CONTROL]==0x79
    close_prefix(m);stop(m,0x03B7177C)
    assert m.board.configuration[CONTROL]==0x78
    configured(m);irda_tail(m)
    assert m.board.configuration[CONTROL]==0x7B and m.board.configuration[PRESCALE]==6


@pytest.mark.parametrize('enabled',(False,True))
def test_current_irda_register_boundary_restores_without_optical_or_mmio_replay(
        controlled_library,tmp_path,monkeypatch,enabled):
    m=configured(controlled_library);irda_tail(m,enabled)
    before=protected(m);path=tmp_path/'irda-tail.ppst';save_state(m,path)
    with monkeypatch.context() as patch:
        def forbidden(*a,**k):pytest.fail('archive load performed UART/IrDA work')
        for name in ('read','write','advance','receive','_activate','_sync'):
            patch.setattr(type(m.board.uart),name,forbidden)
        clone=load_state(m,path)
    assert protected(clone)==before==protected(m)
    assert clone.board.configuration[PRESCALE]==6
    assert clone.board.configuration[CONTROL]==(0x7B if enabled else 0x79)


@pytest.mark.parametrize('bad',('width','code','frame','handle','value','lease'))
def test_irda_native_store_requires_own_code_frame_value_and_bus(controlled_library,bad):
    m=configured(controlled_library);irda_tail(m,boundary=0x03B490EE)
    if bad=='code':m.memory.write_code(0x03B490E0,bytes(2))
    elif bad=='frame':m.w32(m.cpu.reg(13)+4,0)
    elif bad=='handle':m.cpu.set_reg(4,0)
    elif bad=='value':m.cpu.set_reg(2,5)
    elif bad=='lease':m.device_transaction=(m.board,PRESCALE,PRESCALE+2)
    before=protected(m)
    with pytest.raises(Trap):m.board.uart.write(PRESCALE,2 if bad=='width' else 1,5 if bad=='value' else 6)
    assert protected(m)==before


@pytest.mark.parametrize('value',(True,0,7))
def test_unproved_irda_prescale_is_rejected_by_save_without_guest_changes(controlled_library,tmp_path,value):
    m=configured(controlled_library);m.board.configuration[PRESCALE]=value
    before=protected(m)
    with pytest.raises(ValueError):save_state(m,tmp_path/'invalid-irda.ppst')
    assert protected(m)==before
