"""Explicit virtual wire policy over original driver/FIFO state, not AT proof."""
from copy import deepcopy
import pytest

from phoneemu.savestates import save_state,load_state
from ot756 import uart_host
from ot756.uart_interface import Uart1Interface
from ot756.uart import PHASE_SCALE
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_uart import configured,epoch,state,protected
from test_ot756_a800_serial import enter,stop,TX_SP
from test_at_interface_ui import ui,channel,attach,click,open_interfaces,BytePort  # noqa:F401


@pytest.mark.parametrize('index',(0,1))
def test_force_before_native_framing_is_visible_but_cannot_create_a_byte(controlled_library,index):
    m=controlled_library;u=m.board.uart;before=protected(m)
    uart_host.set_enabled(m,index,True)
    assert uart_host.enabled(m,index) is True
    assert u.receive(index,b'AT\r\xff\0')==0
    assert protected(m)==before


@pytest.mark.parametrize('index',(0,1))
def test_force_overrides_only_wire_gates_and_removal_preserves_pending_bytes(controlled_library,index):
    m=configured(controlled_library,index);u=m.board.uart;p=u.ports[index]
    # Declared disabled hardware gates isolate this explicit host policy;
    # bank publication and framing were produced by original driver code.
    m.board.configuration[0x0600A000+index*0x800+20]&=~1
    m.board.requested_clock_mask&=~(1<<(2+index))
    before=protected(m)
    uart_host.set_enabled(m,index,True)
    assert protected(m)==before and u.receive(index,b'AB')==2
    epoch(m,32);assert bytes(p['rx'])==b'A'
    uart_host.set_enabled(m,index,False)
    waiting=deepcopy(p);epoch(m,1024)
    assert p==waiting  # No catch-up and no discarded wire byte.
    uart_host.set_enabled(m,index,True);epoch(m,32)
    assert bytes(p['rx'])==b'AB' and p['rx_arrived']==2
    u.validate_state()


@pytest.mark.parametrize('index',(0,1))
def test_arbitrary_host_byte_burst_uses_fifo_overrun_instead_of_host_exception(controlled_library,index):
    m=configured(controlled_library,index);u=m.board.uart;p=u.ports[index]
    uart_host.set_enabled(m,index,True)
    assert u.receive(index,bytes(range(256)))==256
    epoch(m,32*256)
    assert p['rx_arrived']==256 and len(p['rx'])==16
    assert p['rx_overruns']==240 and p['errors']&4
    assert bytes(p['rx'])==bytes(range(16))
    u.validate_state()


def test_force_does_not_reanimate_a_freed_native_driver(controlled_library):
    m=configured(controlled_library);u=m.board.uart
    m.board.configuration[0x0600A814]&=~1
    m.w32(state(1),0)  # Declared completed native close for this wire-policy unit.
    uart_host.set_enabled(m,1,True)
    before=protected(m)
    assert u.receive(1,b'\xffAT\0')==0 and protected(m)==before


@pytest.mark.parametrize('index,value',((True,True),(2,True),(0,1),(1,None)))
def test_malformed_force_requests_reject_before_any_guest_change(controlled_library,index,value):
    m=controlled_library;before=protected(m)
    with pytest.raises(ValueError):uart_host.set_enabled(m,index,value)
    assert protected(m)==before


def test_host_force_is_not_serialized_or_reapplied_after_public_load(controlled_library,tmp_path):
    m=configured(controlled_library);uart_host.set_enabled(m,1,True)
    assert Uart1Interface(m).preparation_checked() is True
    path=tmp_path/'force-is-host-only.ppst';save_state(m,path)
    replacement=load_state(m,path)
    assert uart_host.enabled(m,1) is True
    assert uart_host.enabled(replacement,1) is False
    assert replacement.board.uart.ports==m.board.uart.ports


def test_original_uart0_modem_query_consumes_active_low_flags(controlled_library):
    m=configured(controlled_library,0);before=deepcopy(m.board.uart.ports)
    ticks=m.board.timers.elapsed_ticks
    # Original B23D0A calls the complete B77A50 query. Output storage is
    # declared; the original leaf loads and both result stores execute.
    enter(m,0x03B77A50,TX_SP,((0,0),(1,0x50000),(2,0x50004)),0x03B23D0F)
    stop(m,0x03B23D0E)
    assert m.cpu.reg(0)==0 and m.u32(0x50000)==m.u32(0x50004)==3
    elapsed=m.board.timers.elapsed_ticks-ticks
    assert elapsed>0
    expected=deepcopy(before)
    expected[0]['clock_units']+=elapsed*PHASE_SCALE
    assert m.board.uart.ports==expected


def test_shared_interface_checkbox_changes_only_the_optional_adapter_choice(ui):
    class HostOption(BytePort):
        checked=False
        def preparation_action(self):return 'force_fixture'
        def preparation_label(self):return 'Force UART enabled'
        def preparation_checked(self):return self.checked
        def perform_preparation(self):self.checked=not self.checked
    option=HostOption();entry=channel(activation_label='Force UART enabled')
    manager,_=attach(ui,(entry,),{entry.id:option})
    open_interfaces(ui)
    assert manager.preparation_checked(entry.id) is False
    click(ui,ui.interface_items[(entry.id,'prepare')]);ui.present()
    assert manager.preparation_checked(entry.id) is True
    assert ui.menu_group=='interfaces' and not ui.host_commands
    assert manager.state(entry.id)['endpoint']=='off' and option.received==b''
