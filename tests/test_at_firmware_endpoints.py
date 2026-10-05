"""External firmware proves both real shared endpoints on every AT channel."""
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
import socket
import time

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.at_interfaces import ATInterfaceManager
from phoneemu.at_terminal import ATTerminal


@pytest.mark.parametrize('device_id', ['lg-w5200', 'alcatel-ot715'])
def test_socket_then_dedicated_console_use_original_firmware(device_id,tmp_path):
    env='W5200_FIRMWARE' if device_id=='lg-w5200' else 'OT715_FIRMWARE'
    filename=os.environ.get(env)
    if not filename:pytest.skip(f'Set {env} to the external original image')
    firmware=Path(filename);image_hash=sha256(firmware.read_bytes()).hexdigest()
    trace=None;hooks=[];counts=Counter();manager=None;pg=None
    if device_id=='lg-w5200':
        from w5200.config import load_config
        from w5200.machine import Machine
        from w5200.trace import Trace
        config=load_config();config['nvram'].update(path=None,fresh=True,read_only=False)
        config['audio']['playback']=False
        trace=Trace(tmp_path,'at,assertion')
        machine=Machine(firmware,config,trace)
        channel='native';identity='ATI';manufacturer=b'LG Electronics Inc.'
        advance=lambda:machine.run(5)
        dispose=lambda:machine.audio.close()
    else:
        from ot715.machine import OT715Machine
        from ot715.profile import OT715Profile
        from ot715.state import dispose as dispose_ot
        machine=OT715Machine(firmware,output_dir=tmp_path,
            profile=OT715Profile(serial_cable=True),audio_config={'enabled':False})
        channel='wired';identity='AT+CGMI';manufacturer=b'ALCATEL'
        advance=lambda:machine.run(100)
        dispose=lambda:dispose_ot(machine)
        for pc,name in ((0x03C64888,'ready'),(0x03C4C1E0,'rx'),(0x03C4D57C,'line'),
                        (0x03C4C0A4,'parser'),(0x03C4B938,'tx')):
            expected=machine.read(pc,8)
            def observe(uc,address,size,data,name=name,expected=expected):
                assert machine.read(address,8)==expected and machine.cpu.cpsr&0x20
                counts[name]+=1
            hooks.append(machine.uc.hook_add(UC_HOOK_CODE,observe,begin=pc,end=pc))
    try:
        if channel=='wired':
            deadline=time.monotonic()+120
            for _ in range(500):
                advance()
                if machine.wired_serial.enabled and counts['ready']:break
                if time.monotonic()>deadline:
                    pytest.fail(f'Native wired startup exceeded 120 seconds: quanta={machine.quanta}, '
                                f'calls={dict(counts)}, uart={machine.wired_serial.snapshot()}')
            else:pytest.fail('Original wired AT opener did not become ready')
        manager=ATInterfaceManager(machine)
        address=manager.enable_socket(channel,port=0)
        assert address[0]=='127.0.0.1' and address[1]>0
        responses=[]

        def exchange(command,send,collect):
            before=dict(counts)
            rx_before=machine.wired_serial.rx_consumed if channel=='wired' else 0
            send(command)
            response=bytearray()
            deadline=time.monotonic()+120
            for _ in range(100):
                advance();response.extend(collect())
                assert manager.state(channel)['endpoint']!='off', manager.state(channel)
                if b'\r\nOK\r\n' in response:break
                if time.monotonic()>deadline:
                    pytest.fail(f'Original {command} response exceeded 120 seconds: '
                                f'{manager.state(channel)}, quanta={machine.quanta}, bytes={response!r}')
            else:pytest.fail(f'No original {command} response over {manager.state(channel)}: {response!r}')
            assert b'\r\nOK\r\n' in response
            if channel=='wired':
                assert machine.wired_serial.rx_consumed-rx_before==len(command)+1
                assert all(counts[name]>before.get(name,0) for name in ('rx','line','parser','tx'))
            responses.append(bytes(response))
            return bytes(response)

        with socket.create_connection(address,timeout=1) as client:
            client.setblocking(False)
            def send_socket(command):
                data=command.encode('ascii')+b'\r'
                client.sendall(data[:1]);manager.poll();client.sendall(data[1:])
            def collect_socket():
                try:return client.recv(65536)
                except BlockingIOError:return b''
            exchange('AT',send_socket,collect_socket)
            assert manufacturer in exchange(identity,send_socket,collect_socket)
        manager.disable(channel)
        assert manager.state(channel)['endpoint']=='off'

        import pygame
        pg=pygame
        pg.display.init();pg.display.set_mode((320,240))
        pg.display.set_caption(f'{device_id} AT firmware endpoint validation')
        manager.set_console_factory(ATTerminal);manager.enable_console(channel)
        terminal=manager._endpoints[channel][1]
        output_position=0
        def send_console(command):
            assert manager.handle_event(pg.event.Event(pg.TEXTINPUT,window=terminal.window_id,text=command))
            assert manager.handle_event(pg.event.Event(pg.KEYDOWN,window=terminal.window_id,
                                                      key=pg.K_RETURN,mod=0))
        def collect_console():
            nonlocal output_position
            data=bytes(terminal.output[output_position:]);output_position=len(terminal.output)
            return data
        exchange('AT',send_console,collect_console)
        assert manufacturer in exchange(identity,send_console,collect_console)
        assert terminal.connected and manager.state(channel)['endpoint']=='console'
        assert manager.handle_event(pg.event.Event(pg.WINDOWCLOSE,window=terminal.window_id))
        assert not terminal.connected and manager.state(channel)['endpoint']=='off'
        if channel=='native':
            original=b''.join(bytes.fromhex(row['raw_hex']) for row in machine.at.records
                             if row['origin']=='firmware' and row['direction']=='tx')
            assert all(response in original for response in responses)
            assert machine.at.completed==0 and machine.at.waiting is None
        assert sha256(firmware.read_bytes()).hexdigest()==image_hash
    finally:
        if manager is not None:manager.close()
        for hook in hooks:machine.uc.hook_del(hook)
        dispose()
        if trace is not None:trace.close()
        if pg is not None:pg.display.quit()
