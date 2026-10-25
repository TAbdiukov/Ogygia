"""Host checkbox ownership/backpressure, not native AT acceptance proof."""
import pytest

from phoneemu.at_interfaces import ATInterfaceManager
from ot756 import native_at,uart_host
from ot756.uart_interface import Uart0Interface,Uart1Interface
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_uart import configured,protected


def test_raw_uart0_checkbox_reuses_manager_service_and_queues_native_init_without_guest_write(controlled_library):
    m=controlled_library;manager=ATInterfaceManager(m)
    try:
        service=manager._adapters['wired'].service;before=protected(m)
        assert native_at.service_for(m) is service
        assert manager.perform_preparation('uart0') is True
        assert uart_host.enabled(m,0) and service.requested and service.active is None
        assert protected(m)==before and not m.board.uart.ports[0]['armed']
        assert manager._adapters['uart0'].receive(b'AT\r\xff\0')==0
        assert protected(m)==before
        assert manager.after_run('budget_exhausted')=='budget_exhausted'
        assert protected(m)==before
    finally:manager.close()
    assert native_at.service_for(m) is None


def test_save_cancels_unconsumed_host_request_and_pending_raw_bytes_may_request_again(controlled_library):
    m=controlled_library;manager=ATInterfaceManager(m)
    try:
        service=manager._adapters['wired'].service;port=manager._adapters['uart0']
        port.perform_preparation();native_at.before_save(m)
        assert not service.requested and uart_host.enabled(m,0)
        before=protected(m);assert port.receive(b'AT\r')==0
        assert service.requested and protected(m)==before
        native_at.before_save(m)
        assert not service.requested
        assert manager.after_run('budget_exhausted')=='budget_exhausted'
        assert service.requested and protected(m)==before
        native_at.before_save(m);port.perform_preparation()
        assert not uart_host.enabled(m,0) and not service.requested
    finally:manager.close()


def test_uart0_missing_service_refuses_before_changing_force_or_guest_state(controlled_library):
    m=controlled_library;port=Uart0Interface(m);before=protected(m)
    with pytest.raises(ValueError,match='native wired service adapter'):
        port.perform_preparation()
    assert not uart_host.enabled(m,0) and protected(m)==before


def test_uart1_checkbox_does_not_start_wired_at_service(controlled_library):
    m=controlled_library;manager=ATInterfaceManager(m)
    try:
        service=manager._adapters['wired'].service;before=protected(m)
        manager.perform_preparation('uart1')
        assert uart_host.enabled(m,1) and not service.requested
        assert service.hook is None and protected(m)==before
    finally:manager.close()


def test_existing_native_uart0_can_remain_raw_without_an_at_adapter(controlled_library):
    m=configured(controlled_library,0);port=Uart0Interface(m)
    port.perform_preparation()
    assert uart_host.enabled(m,0) and native_at.service_for(m) is None
    assert port.receive(b'X\xff\0')==3
    assert bytes(m.board.uart.ports[0]['wire'])==b'X\xff\0'


def test_framing_alone_does_not_release_bytes_while_native_service_initializes(controlled_library):
    m=configured(controlled_library,0);service=native_at.NativeATService(m)
    try:
        service.connection=1  # Declared post-return host phase; no native result claim.
        port=Uart0Interface(m);uart_host.set_enabled(m,0,True)
        before=protected(m)
        assert service.ready() is None and port.receive(b'AT\r')==0
        assert protected(m)==before and not service.requested
    finally:service.close()
