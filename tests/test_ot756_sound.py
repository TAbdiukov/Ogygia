"""Real indexed request/upload/consumer fragments, under declared boot prerequisites.

The retained link fixture executes startup transport, then declares the second
image already uploaded. Queueing/waits between producer and dispatcher fragments
are omitted. No guest callback, status, memory result or time passage is forged.
"""
from copy import deepcopy
from collections import Counter

import pytest

from ot756 import sound
from ot756.external_link import DATA,INDEX,STATUS
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link import (link_machine,command_boundary,start,until,
    advance_epoch,half,architecture,RETURN,PACKET)
from test_ot756_external_link_mode_completion import request
from test_ot756_sound_formats import score

PAYLOAD=0x53000


def epoch(m,ticks=1):
    advance_epoch(m,ticks);m.board.sound.observe_epoch()


@pytest.fixture
def sound_machine(link_machine):
    m=command_boundary(link_machine,0x66)
    start(m,0x03B25000);until(m,0x03B2502C)
    sound.configure_host(m,dict(playback=False,wav_dump=False))
    assert m.board.external_link.reply is None
    # Original descriptor initializer and mode reader consume actual indexed
    # allocation words. The native high-level descriptor publication is a
    # declared post-initialization prerequisite, not a supplied helper return.
    start(m,0x03BBA09A);until(m,RETURN)
    descriptor=m.cpu.reg(0);assert descriptor==0x0315F688
    m.write(0x0315F6B8,descriptor.to_bytes(4,'little'))
    start(m,0x03BBA0D2,((0,2),));until(m,RETURN)
    assert int.from_bytes(m.read(descriptor+12,2),'little')==sound.BUFFERS[1]
    return m


def open_channel(m,data,channel=1):
    request(m,0x40,[channel,len(data)>>16,len(data)&65535,1,2])
    assert m.board.sound.channels[channel-1]['expected']==len(data)
    assert m.board.external_link.reply is None
    epoch(m)
    assert m.board.external_link.reply['words']==[0]
    start(m,0x03B24CE6);until(m,0x03B24D16)
    start(m,0x03B25BB2);until(m,0x03B25BDE)
    assert m.board.external_link.reply is None


def upload(m,data,channel=1):
    raw=data+b'\0'*(len(data)&1);m.write(PAYLOAD,raw)
    # The original uploader performs ready polling, the actual native source
    # loads/ARM stores, sequence write and STATUS0505 notification itself.
    start(m,0x03B2560A,((0,channel),(1,PAYLOAD),(2,len(raw)//2)))
    until(m,RETURN,budget=100,quantum=100)
    assert m.cpu.reg(0)==0


def state(m):
    return (architecture(m),deepcopy(m.board.sound.summary()),deepcopy(m.board.external_link.summary()),
            deepcopy(m.board.interrupts.snapshot()),m.instruction_entries,
            (m.board.timers.elapsed_ticks,m.board.timers.epochs),m.read(PAYLOAD,512))


def test_original_high_level_open_builds_native40_packet(sound_machine):
    m=sound_machine;data=score()
    m.write(0x0315F6E0,(1).to_bytes(4,'little'))  # Declared already-enabled native driver.
    start(m,0x03B25C18,((0,1),(1,len(data)),(2,1),(3,2)))
    until(m,0x03B26506)
    pointer=m.cpu.reg(0)
    packet=m.read(pointer,0x42)
    assert [int.from_bytes(packet[i:i+2],'little') for i in range(0,14,2)]==[0x40,0,1,0,len(data),1,2]
    assert int.from_bytes(packet[0x40:0x42],'little')==5
    assert m.board.sound.pristine()  # Original queue call has not executed.


@pytest.mark.parametrize('channel,mode',((1,2),(2,2),(3,3)))
def test_actual_native_stream_bytes_then_later_buffer_irq_and_event46(sound_machine,channel,mode):
    m=sound_machine;data=score()
    start(m,0x03BBA0D2,((0,mode),));until(m,RETURN)
    open_channel(m,data,channel);upload(m,data,channel)
    r=m.board.sound.channels[channel-1];link=m.board.external_link
    assert r['data']==b'' and r['pending']['notified'] and link.transfer is None
    import json
    report=m.board.sound.summary();json.dumps(report,allow_nan=False)
    assert report['channels'][channel-1]['pending']['data']['bytes']==2*((len(data)+1)//2)
    before=state(m);m.board.sound.observe_epoch();assert state(m)==before
    epoch(m)
    assert r['data']==data and r['format']=='Standard MIDI' and r['duration_us']==500000
    assert r['phase']=='playing' and link.irq_asserted and link.event is None
    assert m.board.sound.buffer_value(sound.BUFFERS[channel]-1)==0xFFFF
    assert m.host_audio.counts['firmware_pcm']==1
    # Original IRQ ACK, then real instruction work and a positive device epoch.
    start(m,0x03B24CE6);until(m,0x03B24D16)
    epoch(m,r['due']-m.board.timers.elapsed_ticks)
    assert link.event is None and link.pending[0]['code']==0x46
    start(m,RETURN);m.cpu.run(1);epoch(m)
    assert link.event['words']==[channel,0]
    # Original completion handler consumes/ACKs46 and maps the real reason.
    # Stop before the declared application callback; no callback is fabricated.
    m.write(0x0315F704+0x1C+4*(channel-1),(RETURN|1).to_bytes(4,'little'))
    start(m,0x03B24CE6);until(m,0x03B24D16)
    start(m,0x03B25E62);until(m,0x03B6AD82)
    assert m.cpu.reg(0)==0 and m.cpu.reg(1)==RETURN|1
    assert link.event is None and link.response_code is None
    assert r['phase']=='complete' and link.event_responses>=2
    link.validate_state();m.board.sound.validate_archive_payloads()


def test_unknown_uploaded_bytes_produce_error2_never_pcm_success(sound_machine):
    m=sound_machine;data=b'unknown-codec!'
    open_channel(m,data);upload(m,data);epoch(m)
    r=m.board.sound.channels[0]
    assert (r['format'],r['reason'],r['duration_us'])==('unsupported',2,0)
    assert m.host_audio is None
    assert 'decode:' in sound.take_host_error(m)
    start(m,RETURN);m.cpu.run(1);epoch(m)
    assert m.board.external_link.pending[0]['words']==[1,2]
    m.board.sound.validate_archive_payloads()


def test_native_close44_cancels_playback_without_supplying_a_callback(sound_machine):
    m=sound_machine;data=score();open_channel(m,data);upload(m,data);epoch(m)
    start(m,0x03B24CE6);until(m,0x03B24D16)
    request(m,0x44,[1]);epoch(m)
    assert m.board.external_link.reply['code']==0x44
    start(m,0x03B24CE6);until(m,0x03B24D16)
    start(m,0x03B25D64);until(m,0x03B25D90)
    assert m.board.external_link.reply is None
    r=m.board.sound.channels[0]
    assert r['phase']=='closed' and r['due'] is None and not m.board.external_link.pending
    m.board.sound.validate_state()


@pytest.mark.parametrize('changed',('opcode-type','channel','extent','source-bytes','sequence','code','width','foreign-transfer'))
def test_invalid_native_sound_admission_is_atomic(sound_machine,changed):
    m=sound_machine;chip=m.board.sound;data=score()
    if changed in ('source-bytes','sequence','width','foreign-transfer'):
        open_channel(m,data);m.write(PAYLOAD,data+b'\0'*(len(data)&1))
        transfer=chip.begin_transfer(sound.BUFFERS[1]-1,PAYLOAD,(len(data)+1)//2)
        if changed!='foreign-transfer':m.board.external_link.transfer=transfer
    if changed=='code':m.memory.write_code(sound.CODE[0][0],bytes(2))
    before=state(m)
    if changed=='opcode-type':operation=lambda:chip.request(64.0,[1,0,len(data),1,2])
    elif changed=='channel':operation=lambda:chip.begin_transfer(0x1111,PAYLOAD,1)
    elif changed=='extent':operation=lambda:chip.begin_transfer(sound.BUFFERS[1]-1,PAYLOAD,129)
    elif changed=='source-bytes':operation=lambda:chip.upload(transfer,0,2)
    elif changed=='sequence':operation=lambda:chip.sequence(transfer,1)
    elif changed=='width':operation=lambda:chip.upload(transfer,0,True)
    elif changed=='foreign-transfer':operation=lambda:chip.upload(transfer,int.from_bytes(data[:2],'little'),2)
    else:operation=lambda:chip.request(0x40,[1,0,len(data),1,2])
    with pytest.raises(Trap):operation()
    assert state(m)==before


def test_pristine_only_clock_catchup_requires_no_staged_link_sound(sound_machine):
    m=sound_machine;chip=m.board.sound
    assert chip.pristine();epoch(m,7)
    assert (chip.last_ticks,chip.last_epoch)==(m.board.timers.elapsed_ticks,m.board.timers.epochs)
    # A plausible hidden native reply defeats the pristine origin shortcut.
    m.board.external_link.reply=dict(code=0x40,words=[0],cursor=0,ticks=0,epoch=0)
    m.board.timers.advance(1);before=(chip.last_ticks,chip.last_epoch,deepcopy(chip.channels),deepcopy(chip.history))
    with pytest.raises(Trap,match='unfinished'):chip.observe_epoch()
    assert (chip.last_ticks,chip.last_epoch,chip.channels,chip.history)==before


def test_saved_decoded_bytes_must_reprove_format_duration_and_result(sound_machine):
    m=sound_machine;data=score();open_channel(m,data);upload(m,data);epoch(m)
    r=m.board.sound.channels[0];m.board.sound.validate_archive_payloads()
    # Valid alternative payload has a different tempo/duration. Shape is still
    # valid, but archive semantic proof must reject a stale successful result.
    r['data']=score(duration=240)
    with pytest.raises(ValueError,match='decoded'):m.board.sound.validate_archive_payloads()


@pytest.mark.parametrize('corrupt',('idle','aliased-history','duration','due','pending-owner'))
def test_saved_sound_structures_reject_impossible_or_detached_records(sound_machine,corrupt):
    m=sound_machine;chip=m.board.sound
    if corrupt=='idle':chip.channels[0]['generation']=1
    elif corrupt=='aliased-history':
        row=dict(event='native_close',channel=1,generation=0,ticks=0,epoch=0);chip.history=[row,row]
    elif corrupt=='duration':chip.channels[0]['duration_us']=1
    elif corrupt=='due':chip.channels[0]['due']=1
    else:chip.channels[0]['staged']=b'12'
    with pytest.raises(ValueError):
        chip.validate_state();chip.validate_transfer(None)


class Output:
    def __init__(self):
        self.config={'volume':.25,'enabled':True};self.sample_rate=8000
        self.counts=Counter();self.errors=[];self.clips=[];self.closed=False
    def firmware_pcm_clip(self,pcm,rate,**options):self.clips.append((pcm,rate,options));return True
    def stop(self,channel):self.counts['stop']+=1
    def service(self):pass
    def close(self):self.closed=True


def playing(m,monkeypatch):
    output=Output();entry=sound._HOST[m];entry['audio']=output
    data=score();open_channel(m,data);upload(m,data);epoch(m)
    assert output.clips and any(output.clips[0][0])
    return output


def test_host_mute_volume_and_reconfigure_do_not_change_native_sound(sound_machine,monkeypatch):
    m=sound_machine;output=playing(m,monkeypatch)
    before=state(m)
    sound.set_muted(m,True);sound.set_volume(m,.1)
    assert not output.config['enabled'] and output.config['volume']==.1 and state(m)==before
    sound.configure_host(m,{'playback':False})
    assert output.closed and sound.host_output(m)is None and state(m)==before


def test_render_backend_failure_is_persistent_advisory_not_guest_failure(sound_machine,monkeypatch):
    m=sound_machine
    def failed(*args,**options):raise RuntimeError('controlled backend failure')
    monkeypatch.setattr(sound,'render',failed)
    data=score();open_channel(m,data);upload(m,data);epoch(m)
    r=m.board.sound.channels[0]
    assert r['reason']==0 and r['phase']=='playing' and r['due']>m.board.sound.last_ticks
    assert 'controlled backend failure' in sound.take_host_error(m)
    assert sound.take_host_error(m)is None and m.board.sound.summary()['errors']


def test_cpu_reset_discards_native_sound_and_closes_only_host_backend(sound_machine,monkeypatch):
    m=sound_machine;output=playing(m,monkeypatch);before=deepcopy(m.board.sound.summary())
    replacement=m.reset()
    assert replacement is not m and replacement.board.sound.pristine() and output.closed
    assert m.board.sound.summary()==before
    assert replacement.cpu.reg(15)==0 and replacement.board.timers.epochs==0


def test_original_reset_pin_cancels_active_audio_before_native_reset63(sound_machine):
    m=sound_machine;data=score();open_channel(m,data);upload(m,data);epoch(m)
    start(m,0x03B24CE6);until(m,0x03B24D16)
    start(m,0x03B25476,((5,0x0315F6B0),));until(m,0x03B2547C)
    start(m,0x03B2548A);until(m,0x03B25492)
    start(m,0x03B2549C);until(m,0x03B254A0)
    assert m.board.sound.channels[0]['phase']=='closed'
    assert [(p['code'],p['words']) for p in m.board.external_link.pending]==[(0x63,[0,1])]
    assert m.board.sound.history[-1]['event']=='native_close'
    m.board.external_link.validate_state()


def test_original_game_midi_containers_are_decoded_from_external_image_only(firmware):
    from io import BytesIO
    from zipfile import ZipFile
    from hashlib import sha256
    from ot756.sound_formats import decode
    raw=firmware.read_bytes()
    with ZipFile(BytesIO(raw[0x9EDFBE:0xA08973])) as archive:
        resource=archive.read('res/sound.bin')
    assert sha256(resource).hexdigest()=='99ecfe7da21359ba6b650beaa7e9ccc03517a61bc9ce4cfa7b0e5dd16ea1ece9'
    offset=0;scores=[]
    while offset<len(resource):
        prefix=resource[offset:offset+8];digits=prefix.split(b'\0',1)[0]
        assert digits.isdigit() and prefix[len(digits):]==bytes(8-len(digits))
        size=int(digits);body=resource[offset+8:offset+8+size]
        assert len(body)==size
        audio=decode(body);assert audio.format=='Standard MIDI' and audio.duration_us>0
        scores.append(audio);offset+=8+size
    assert offset==len(resource) and len(scores)==22 and all(s.notes for s in scores)
    # Decoding these assets neither starts their Java players nor submits them
    # to any device or host output; the missing native start join stays explicit.


def test_existing_power_off_boundary_stops_host_audio_without_native_work(sound_machine,monkeypatch):
    m=sound_machine;output=playing(m,monkeypatch)
    # Declared stopped handset boundary; original power sequencing is covered by
    # its dedicated native tests. This check isolates presentation cleanup.
    m.milestones['POWER_OFF']=True;m.board.power.phase='off'
    before=state(m);config=sound.host_settings(m)
    assert m.run(1)=='POWER_OFF' and output.counts['stop']==3
    assert state(m)==before and sound.host_settings(m)==config


def test_nonraising_backend_stop_and_close_errors_are_visible_without_guest_effects(sound_machine,monkeypatch):
    m=sound_machine;output=playing(m,monkeypatch)
    before=architecture(m),deepcopy(m.board.sound.channels),deepcopy(m.board.external_link.summary()),m.instruction_entries
    def failed_stop(channel):
        output.counts['errors']+=1;output.errors.append(dict(reason='backend stop failed without raising'))
    def failed_close():
        output.counts['errors']+=1;output.errors.append(dict(reason='backend close failed without raising'))
    output.stop=failed_stop;output.close=failed_close
    sound.stop_host(m)
    assert 'backend stop failed without raising' in sound.take_host_error(m)
    sound.close_host(m)
    assert 'backend close failed without raising' in sound.take_host_error(m)
    assert (architecture(m),m.board.sound.channels,m.board.external_link.summary(),m.instruction_entries)==before


@pytest.mark.parametrize('protected,alias',(('firmware','resolved'),('nvram','resolved'),('firmware','hardlink'),('nvram','hardlink')))
def test_wav_output_cannot_overwrite_direct_api_inputs_or_open_backend(sound_machine,tmp_path,monkeypatch,protected,alias):
    from dataclasses import replace
    import os
    import phoneemu.audio
    m=sound_machine;target=m.output/'audio.wav';target.parent.mkdir(parents=True,exist_ok=True)
    original=target if alias=='resolved' else tmp_path/'protected-input'
    original.write_bytes(b'protected input bytes')
    if alias=='hardlink':os.link(original,target)
    # Only host path metadata changes. Original image data/copied code and all
    # native channel/CPU state remain exact; no external firmware is linked.
    if protected=='firmware':m.firmware=replace(m.firmware,path=original)
    else:m.flash.path=original
    sound.configure_host(m,{'audio':{'wav_dump':True}})  # Same nested form as shared HostAudio.
    before=architecture(m),deepcopy(m.board.sound.channels),deepcopy(m.board.external_link.summary()),m.instruction_entries
    opened=[]
    def forbidden(*a,**kw):opened.append(True);pytest.fail('protected output reached backend construction')
    monkeypatch.setattr(phoneemu.audio,'HostAudio',forbidden)
    with pytest.raises(ValueError,match='aliases protected'):sound.host_output(m,create=True)
    assert not opened and original.read_bytes()==target.read_bytes()==b'protected input bytes'
    assert (architecture(m),m.board.sound.channels,m.board.external_link.summary(),m.instruction_entries)==before
    assert sound.host_output(m)is None


def test_disabled_wav_dump_does_not_forbid_a_path_that_is_never_written(sound_machine,monkeypatch):
    import phoneemu.audio
    m=sound_machine;m.flash.path=m.output/'audio.wav';sound.configure_host(m,{'wav_dump':False})
    opened=[];output=Output()
    def constructed(config,trace,path):opened.append((config,path));return output
    monkeypatch.setattr(phoneemu.audio,'HostAudio',constructed)
    assert sound.host_output(m,create=True)is output and opened[0][0]['wav_dump']is False
    assert not m.flash.path.exists()
