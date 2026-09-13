"""AT host boundaries and preserved native message injection contracts."""
from types import SimpleNamespace
from io import StringIO
import json
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR
from w5200.cpu import UnicornCPU
from w5200.config import load_config
from w5200.atconsole import NativeATConsole
from w5200.trace import Trap

@pytest.fixture
def console(tmp_path):
    cpu=UnicornCPU(arm7_unaligned=False);u=cpu.uc
    u.mem_map(0x01000000,0x100000);u.mem_map(0x08000000,0x180000);u.mem_map(0x70000000,0x10000)
    u.reg_write(UC_ARM_REG_CPSR,0xB3);cpu.set_reg(13,0x08031000);cpu.branch(0x01001001)
    info=dict(tcb=0x08030000,logical_id=4)
    m=SimpleNamespace(cpu=cpu,uc=u,code_base=0x00FFFFF8,config=load_config(),quanta=42,kernel=None,pending=None)
    m.read=lambda a,s:bytes(u.mem_read(a,s));m.write=lambda a,d:u.mem_write(a,bytes(d))
    m.u32=lambda a:int.from_bytes(m.read(a,4),'little')
    m.trace=lambda *args,**kwargs:None
    m.callbacks=SimpleNamespace(active=None,_safe_context=lambda:dict(info))
    m.native=SimpleNamespace(current=lambda:dict(info))
    m.write(NativeATConsole.QUEUE_TABLE+29*4,(0x08060000).to_bytes(4,'little'))
    m.write(NativeATConsole.TERMINATOR,b'\r');m.write(0x08030FE0,b'Z'*32)
    a=NativeATConsole(m,transcript_path=tmp_path/'at.jsonl',timeout_quanta=5)
    return a,m,info

@pytest.mark.parametrize('line',['AT\nATI','AT\x00','ATé','A'*251])
def test_invalid_host_lines_do_not_enter_guest(console,line):
    a,m,_=console;before=m.cpu.snapshot()
    with pytest.raises(ValueError):a.submit(line)
    assert not a.commands and not a.active and m.cpu.snapshot()==before


def test_host_controls_are_labeled_and_unknown_is_not_ok(console):
    a,m,_=console
    a.submit(':help');a.submit(':anything');a.submit('AT');a.submit(':quit')
    assert a.closed and not a.commands
    assert all(row['origin']=='emulator' for row in a.records if row['direction']!='queued')
    assert a.records[1]['direction']=='error' and 'OK' not in a.records[1]['text']
    assert m.cpu.reg(15)==0x01001000


def test_stdin_thread_only_queues_until_main_thread_poll(console):
    a,m,_=console;before=m.cpu.snapshot()
    a.start_stdin(StringIO('AT\nATI\n'))
    a._stdin_thread.join(timeout=1)
    assert not a.commands and m.cpu.snapshot()==before
    a.poll_stdin();assert [x['command'] for x in a.commands]==['AT','ATI']


def test_script_shapes_and_line_filtering(console,tmp_path):
    a,m,_=console;p=tmp_path/'commands.txt';p.write_text('# comment\nAT\n\nATI\n')
    assert a.load_script(p)==2
    p=tmp_path/'commands.json';p.write_text(json.dumps(['AT+CSQ','AT+COPS?']))
    assert a.load_script(p)==2
    p.write_text('{"command":"AT"}')
    with pytest.raises(ValueError):a.load_script(p)


def finish_allocation(a,m):
    work=a.active;message=0x08050000
    m.write(message+10,work['event'].to_bytes(2,'little'))
    m.write(work['scratch'],(message+10).to_bytes(4,'little')+(message+12).to_bytes(4,'little'))
    m.cpu.branch(a.sentinel|1)
    assert a.on_return() is False
    return message


def test_native_open_event_then_original_allocate_send_restore(console):
    a,m,_=console;a.submit('AT');before=m.cpu.snapshot();original=m.read(0x08030FE0,32)
    assert a.maybe_start();assert a.active['event']==0x5C01
    assert m.cpu.reg(0)==0x5C01 and m.cpu.reg(1)==4
    message=finish_allocation(a,m)
    assert m.read(message+12,4)==b'\x01\x00\x00\x00'
    assert m.cpu.reg(0)==29 and m.cpu.reg(15)==m.code_base+0x296D8
    m.cpu.branch(a.sentinel|1);assert a.on_return() is True
    assert a.session_open and m.cpu.snapshot()==before and m.read(0x08030FE0,32)==original
    assert a.maybe_start();message=finish_allocation(a,m)
    assert m.read(message+12,5)==b'\x03AT\r\x00'
    m.cpu.branch(a.sentinel|1);assert a.on_return()
    assert m.cpu.snapshot()==before and a.waiting['command']=='AT'


def test_changed_firmware_s3_terminator_is_used(console):
    a,m,_=console;a.session_open=True;m.write(a.TERMINATOR,b'\n');a.submit('AT')
    assert a.maybe_start();message=finish_allocation(a,m)
    assert m.read(message+12,4)==b'\x03AT\n'


def test_wrong_native_return_keeps_saved_context(console):
    a,m,info=console;a.submit('AT');assert a.maybe_start();saved=a._saved_context
    m.cpu.branch(a.sentinel|1);info['tcb']+=4
    with pytest.raises(Trap,match='different native task'):a.on_return()
    assert a.active and a._saved_context is saved


def transmit(a,m,data,destination=28,event=0x5B07):
    message=0x08050000;header=bytearray(12);header[5]=destination
    header[8:10]=(len(data)+1).to_bytes(2,'little');header[10:12]=event.to_bytes(2,'little')
    m.write(message,header+bytes([len(data)])+data)
    m.write(0x08060000,message.to_bytes(4,'little'));m.cpu.set_reg(1,0x08060000)
    a._observe_tx(m.uc,0,4,None)


def test_replies_are_original_native_tx_and_unknown_error_is_preserved(console):
    a,m,_=console;a.session_open=True;a.waiting=dict(id=1,command='AT+UNKNOWN',start_quanta=42)
    transmit(a,m,b'AT+UNKNOWN\r');assert a.waiting
    transmit(a,m,b'\r\nERROR\r\n');assert a.waiting is None and a.completed==1
    assert a.records[-1]['origin']=='firmware' and a.records[-1]['text']=='\r\nERROR\r\n'
    before=len(a.records);transmit(a,m,b'OK\r\n',destination=64)
    assert len(a.records)==before


def test_unanswered_command_has_explicit_host_timeout(console):
    a,m,_=console;a.waiting=dict(id=1,command='ATQ1',start_quanta=40);m.quanta=46
    assert not a.maybe_start()
    assert a.waiting is None and a.records[-1]['origin']=='emulator'
    assert a.records[-1]['direction']=='timeout' and a.completed==0

def test_original_firmware_at_responses_and_unknown_error(tmp_path):
    """External runtime oracle; neither source nor firmware bytes are embedded."""
    import os
    from w5200.machine import Machine
    from w5200.trace import Trace
    firmware=os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to the external original image')
    config=load_config();config['nvram'].update(path=None,fresh=True,read_only=False)
    trace=Trace(tmp_path,'at,assertion')
    machine=Machine(firmware,config,trace)
    try:
        commands=['AT','ATI','AT+CSQ','AT+COPS?','AT+THISCOMMANDDOESNOTEXIST']
        for command in commands:machine.at.submit(command)
        for _ in range(20):
            machine.run(20)
            if machine.at.completed==len(commands) and not machine.at.active:break
        assert machine.at.completed==len(commands)
        assert machine.at.active is None and machine.at.waiting is None
        replies={index:'' for index in range(1,6)}
        for row in machine.at.records:
            if row['origin']=='firmware' and row.get('command_id') in replies:
                replies[row['command_id']]+=row['text']
        assert '\r\nOK\r\n' in replies[1]
        assert 'LG Electronics' in replies[2] and 'Revision:' in replies[2]
        assert '+CSQ:' in replies[3] and '+COPS:' in replies[4]
        assert '\r\nERROR\r\n' in replies[5]
        assert not any(row['origin']=='emulator' and row['direction']=='tx' for row in machine.at.records)
    finally:trace.close()