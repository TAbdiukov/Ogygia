"""AT host boundaries and preserved native message injection contracts."""
from types import SimpleNamespace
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


def test_colon_lines_are_guest_input_not_emulator_controls(console):
    a,m,_=console
    a.submit(':help');a.submit(':anything');a.submit('AT');a.submit(':quit')
    assert [item['command'] for item in a.commands] == [':help', ':anything', 'AT', ':quit']
    assert all(row['origin']=='host' for row in a.records)
    assert m.cpu.reg(15)==0x01001000


def test_receive_only_stages_bytes_until_native_safe_context(console):
    a,m,_=console;before=m.cpu.snapshot()
    assert a.receive(b'AT\r\n\x00\xff') == 6
    assert a._host_rx == b'AT\r\n\x00\xff'
    assert not a.commands and not a.active and m.cpu.snapshot()==before
    m.callbacks.active = object()
    assert not a.maybe_start()
    assert a._host_rx == b'AT\r\n\x00\xff' and m.cpu.snapshot()==before


def test_raw_host_staging_is_bounded_and_clear_drops_only_host_bytes(console):
    a,m,_=console
    assert a.receive(b'x' * (a.HOST_BUFFER + 20)) == a.HOST_BUFFER
    assert a.receive(b'next') == 0
    assert len(a._host_rx) == a.HOST_BUFFER
    a.clear_host_input()
    assert not a.has_pending_input
    assert a.receive(b'new') == 3 and a._host_rx == b'new'


@pytest.mark.parametrize('value', ['AT', None, [65]])
def test_receive_rejects_nonbytes(console,value):
    a,m,_=console
    with pytest.raises(ValueError,match='requires bytes'):a.receive(value)
    assert not a.has_pending_input


def test_host_buffer_reset_preserves_native_script_work_and_transcript(console,tmp_path):
    a,m,_=console
    script=tmp_path/'queued-at.txt';script.write_text('AT\nATI\n',encoding='utf-8')
    a.load_script(script);a.session_open=True
    assert a.maybe_start()
    active=a.active;saved=a._saved_context;waiting=a.waiting
    a.reset_host_buffers()
    assert a.active is active and a._saved_context is saved and a.waiting is waiting
    assert [x['command'] for x in a.commands]==['ATI']
    before=m.cpu.snapshot()
    a.submit('AT+CSQ')
    assert m.cpu.snapshot()==before
    transmit(a,m,b'\r\nOK\r\n')
    assert a.completed==1 and a.waiting is None and a.active is active
    assert a.records[-1]['origin']=='firmware'
    rows=[json.loads(line) for line in a.transcript_path.read_text(encoding='utf-8').splitlines()]
    assert rows[-1]['text']=='\r\nOK\r\n'
    assert a.drain_tx(65536)==b'\r\nOK\r\n'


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


def test_raw_fragments_and_terminators_use_original_messages_unchanged(console):
    a,m,_=console;a.session_open=True;m.write(a.TERMINATOR,b'\n')
    data = b'AT\r\n\x00\xff' + bytes(range(256)) + b'AT\n'
    for fragment in (data[:1], data[1:9], data[9:]):
        assert a.receive(fragment)==len(fragment)
    before=m.cpu.snapshot();collected=bytearray()
    while a.has_pending_input:
        assert a.maybe_start() and a.active['kind']=='stream'
        assert a.waiting is None
        message=finish_allocation(a,m)
        length=m.read(message+12,1)[0]
        collected.extend(m.read(message+13,length))
        m.cpu.branch(a.sentinel|1);assert a.on_return()
        assert m.cpu.snapshot()==before
    assert collected==data
    assert a.completed==0 and a.waiting is None


def test_raw_and_script_input_have_one_owner(console):
    a,m,_=console;a.submit('AT')
    assert a.receive(b'ATI\r')==0 and not a._host_rx
    a.commands.clear();assert a.receive(b'AT\r')==3
    with pytest.raises(ValueError,match='cannot share'):a.submit('ATI')


def test_reset_buffers_keeps_started_native_work_and_discards_pending_fragments(console):
    a,m,_=console;a.session_open=True
    a.receive(b'A' * 300);assert a.maybe_start()
    active=a.active;saved=a._saved_context
    assert len(a._host_rx)==45
    a.reset_host_buffers()
    assert a.active is active and a._saved_context is saved and not a._host_rx
    message=finish_allocation(a,m)
    assert m.read(message+12,256)==b'\xff'+b'A'*255
    m.cpu.branch(a.sentinel|1);assert a.on_return()


def test_unsolicited_native_tx_is_exact_and_not_interpreted(console):
    a,m,_=console;a.session_open=True
    data=b'\x00\xff\r\n+UNSOLICITED: 7\r\n'
    transmit(a,m,data[:4]);transmit(a,m,data[4:])
    assert a.drain_tx(3)+a.drain_tx(65536)==data
    assert a.completed==0 and a.waiting is None
    assert a.drain_tx(0)==b''


def test_native_output_overflow_is_explicit_and_resettable(console):
    a,m,_=console;a.session_open=True;a.HOST_BUFFER=8
    transmit(a,m,b'123456789')
    assert len(a._host_tx)==8 and a._host_tx_overflow and m.pending is None
    with pytest.raises(ValueError,match='host buffer'):a.drain_tx(8)
    a.reset_host_buffers();transmit(a,m,b'next')
    assert a.drain_tx(8)==b'next'
    assert any(row['direction']=='overflow' for row in a.records)


@pytest.mark.parametrize('value', [-1, True, None, '8'])
def test_native_drain_budget_is_validated(console,value):
    a,m,_=console
    with pytest.raises(ValueError,match='nonnegative'):a.drain_tx(value)


def test_original_firmware_raw_stream_handles_fragmented_changed_s3(tmp_path):
    import os
    from w5200.machine import Machine
    from w5200.trace import Trace
    firmware=os.environ.get('W5200_FIRMWARE')
    if not firmware:
        pytest.skip('Set W5200_FIRMWARE to the external original image')
    config=load_config();config['nvram'].update(path=None,fresh=True,read_only=False)
    trace=Trace(tmp_path,'at,assertion');machine=Machine(firmware,config,trace)
    try:
        def exchange(fragments, expected):
            for fragment in fragments:assert machine.at.receive(fragment)==len(fragment)
            response=bytearray()
            for _ in range(30):
                machine.run(20);response.extend(machine.at.drain_tx(65536))
                if expected in response and not machine.at.active:return bytes(response)
            pytest.fail(f'Native raw response absent: {response!r}')
        assert b'\r\nOK\r\n' in exchange([b'A',b'T\r'],b'\r\nOK\r\n')
        assert b'LG Electronics' in exchange([b'AT',b'I\r'],b'Revision:')
        exchange([b'ATS3=10\r'],b'OK')
        assert machine.read(machine.at.TERMINATOR,1)==b'\n'
        assert b'OK' in exchange([b'AT',b'\n'],b'OK')
        assert machine.at.completed==0 and machine.at.waiting is None
        assert all(row['origin']=='firmware' for row in machine.at.records if row['direction']=='tx')
    finally:
        machine.audio.close();trace.close()
