"""Raw host transports over OT756-owned UART bytes, with no AT parser."""
import argparse
from copy import deepcopy
import socket
import time
from types import SimpleNamespace
import pytest

from phoneemu.at_interfaces import (ATChannel, ATInterfaceManager, add_at_arguments,
                                    at_requests, channels_for, list_channels)
from ot756 import cli
from ot756.uart_interface import Uart0Interface, Uart1Interface
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_uart import configured, epoch, tx


@pytest.mark.parametrize('flag,dest',(
    ('--serial-list-ports','at_list_channels'),('--serial-console','at_console'),
    ('--serial-stdio','at_stdio'),('--serial-socket','at_socket')))
def test_model_cli_serial_aliases_use_existing_bounded_endpoint_contract(flag,dest):
    args=cli.build_parser().parse_args([flag]+([] if flag.endswith('ports') else ['uart1']))
    assert getattr(args,dest)==(True if dest=='at_list_channels' else ['uart1'])
    assert args.sim is False


def test_raw_metadata_keeps_other_models_at_default_and_does_not_advertise_spi():
    ports=channels_for('alcatel-ot756')
    assert [(c.id,c.protocol,c.adapter) for c in ports]==[
        ('wired','at','ot756.uart_interface:WiredATInterface'),
        ('uart0','raw','ot756.uart_interface:Uart0Interface'),
        ('uart1','raw','ot756.uart_interface:Uart1Interface')]
    assert all(c.endpoints==('console','stdio','socket') for c in ports)
    assert 'serial and AT ports:' in list_channels('alcatel-ot756')
    assert all(c.protocol=='at' for model in ('alcatel-ot715','lg-w5200') for c in channels_for(model))
    assert ATChannel('legacy','Legacy',('socket',),'fixture:Port').protocol=='at'


@pytest.mark.parametrize('args',(
    ['--serial-socket','uart0','--at-console','uart0'],
    ['--serial-stdio','uart0','--serial-stdio','uart1'],
    ['--serial-console','uart0'],['--serial-socket','spi'],))
def test_unsafe_or_duplicate_endpoint_requests_reject_before_guest_construction(args):
    parsed=cli.build_parser().parse_args(args)
    with pytest.raises(ValueError):at_requests(parsed,'alcatel-ot756',headless=True)


@pytest.mark.parametrize('count',(0,3))
def test_headless_interfaces_are_polled_between_ordinary_native_opportunities(count):
    events=[]
    class Machine:
        def run(self,n):
            events.append(('run',n))
            return 'native_stop' if count==0 and events.count(('run',1))==2 else 'budget_exhausted'
    class Interfaces:
        def poll(self):events.append(('poll',))
    result=cli._run_headless(Machine(),count,interfaces=Interfaces())
    used=2 if count==0 else count
    assert result==('native_stop' if count==0 else 'budget_exhausted')
    assert events==[item for _ in range(used) for item in (('poll',),('run',1),('poll',))]


@pytest.mark.parametrize('index,adapter',( (0,Uart0Interface),(1,Uart1Interface) ))
def test_endpoint_detach_never_discards_already_accepted_guest_uart_bytes(controlled_library,index,adapter):
    m=configured(controlled_library,index);port=adapter(m)
    assert port.receive(b'raw\0')==4
    before=deepcopy(m.board.uart.ports)
    port.clear_host_input();port.reset_host_buffers()
    assert m.board.uart.ports==before
    assert port.drain_tx(9)==b''


def spin(manager,predicate):
    deadline=time.monotonic()+2
    while not predicate():
        manager.poll()
        if time.monotonic()>deadline:pytest.fail('bounded localhost transport did not make progress')
        time.sleep(.001)


def test_actual_tcp_bytes_wait_for_board_time_then_return_only_native_tx(controlled_library):
    m=configured(controlled_library);u=m.board.uart;manager=ATInterfaceManager(m)
    client=None
    try:
        address=manager.enable_socket('uart1',port=0)
        client=socket.create_connection(address,timeout=2);client.setblocking(False)
        client.sendall(b'AT\r')
        spin(manager,lambda:u.ports[1]['rx_accepted']==3)
        assert not u.ports[1]['rx'] and not u.ports[1]['output']
        epoch(m,96)
        assert bytes(u.ports[1]['rx'])==b'AT\r'
        # Only original native TX calls can produce the returned wire bytes.
        for byte in b'raw!':tx(m,byte)
        epoch(m,128)
        data=bytearray()
        def received():
            try:data.extend(client.recv(1024))
            except BlockingIOError:pass
            return bytes(data)==b'raw!'
        spin(manager,received)
        assert bytes(data)==b'raw!' and not u.ports[1]['output']
        assert manager.state('uart0')['endpoint']=='off'
        before=deepcopy(u.ports)
        manager.disable('uart1')
        assert u.ports==before
    finally:
        if client is not None:client.close()
        manager.close()


def test_shared_parser_retains_at_only_contract_without_model_opt_in():
    parser=argparse.ArgumentParser();add_at_arguments(parser)
    with pytest.raises(SystemExit):parser.parse_args(['--serial-socket','uart0'])


def test_real_state_replacement_rebinds_fresh_host_owner_without_resetting_wire(controlled_library,tmp_path):
    from phoneemu.savestates import save_state,load_state
    m=configured(controlled_library);manager=ATInterfaceManager(m)
    assert m.board.uart.receive(1,b'Q')==1
    path=tmp_path/'uart-wire.ppst';save_state(m,path)
    manager.enable_socket('uart1',port=0)
    before=deepcopy(m.board.uart.ports)
    try:
        clone=load_state(m,path);manager.rebind(clone)
        assert manager.machine is clone and clone.at_interfaces is manager
        assert m.at_interfaces is None and manager.state('uart1')['endpoint']=='off'
        assert clone.board.uart.ports==before==m.board.uart.ports
        assert manager._adapters['uart1'].machine is clone
    finally:manager.close()
