"""Controlled original transport and exact external-image payload interruptions.

The post-upload processor/queue prerequisites are inherited from the existing
fixture. No phone UI, full player task, callback execution or physical timbre is
claimed. All bytes below are read from the external firmware, never embedded.
"""
from copy import deepcopy
from hashlib import sha256

import pytest

from ot756 import sound
from ot756.sound_inspection import inspect_image
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link import link_machine,start,until,RETURN  # noqa:F401
from test_ot756_external_link_mode_completion import request
from test_ot756_sound import sound_machine,open_channel,upload,epoch,PAYLOAD  # noqa:F401


def payload(m,format,index=0):
    # Follow the original active allocation chains. Contiguous RIFF carves can
    # cross unrelated storage records despite having a valid-looking header.
    members={'mid':((0x80000140,'1a355317bacffb385eeb012222857337cc36bd74b5751f15b3bfac6d2b4bc635'),
                    (0x8000013F,'6a5ffba0779d46dbe4d9c17d9c4525024c44b94f9ea189bc4953fe7df557244d')),
             'wav':((0x80000612,'1c5aa84d5a875d86ee6a921169f4bd408763d3b633a330ab49ed588a987e4b89'),
                    (0x80000616,'301314798817b4ba91f4c1be22906a4bfbeb35c1aeac8994856f5a4ee3b83f4b'))}
    file_id,digest=members[format][index]
    row=next(r for r in inspect_image(m.firmware.file_data)if r['file_id']==file_id)
    assert row['issue']is None
    data=row['payload'];assert len(data)==row['size']and sha256(data).hexdigest()==digest
    decoded=sound.decode(data)
    assert decoded.format=={'mid':'Standard MIDI','wav':'WAVE PCM'}[format]
    return data


def ack(m):
    start(m,0x03B24CE6);until(m,0x03B24D16)


def instruction(m):
    start(m,RETURN);m.cpu.run(1)


def play(m,data):
    # The original higher-level caller B25C8E executes B25C68 before40.
    start(m,0x03B25C68,((0,1),));until(m,RETURN)
    assert m.cpu.reg(0)==0
    open_channel(m,data)
    for offset in range(0,len(data),256):
        upload(m,data[offset:offset+256]);epoch(m);ack(m)
        assert m.board.sound.channels[0]['data']==data[:offset+256]
    row=m.board.sound.channels[0]
    assert row['phase']=='playing' and row['reason']==0 and row['data']==data
    assert row['pending']is None and m.board.external_link.transfer is None
    m.board.sound.validate_archive_payloads()
    return row


def close(m):
    request(m,0x44,[1]);epoch(m)
    assert m.board.external_link.reply['words']==[0]
    ack(m);start(m,0x03B25D64);until(m,0x03B25D90)
    assert m.board.external_link.reply is None
    assert m.board.sound.channels[0]['phase']=='closed'


def ready_completion(m,minimum_tick=0):
    row=m.board.sound.channels[0];instruction(m)
    epoch(m,max(row['due'],minimum_tick)-m.board.timers.elapsed_ticks)
    assert row['phase']=='complete'
    assert [(p['code'],p['words'])for p in m.board.external_link.pending]==[(0x46,[1,0])]


def deliver_completion(m):
    instruction(m);epoch(m)
    assert m.board.external_link.event['code']==0x46
    assert m.board.external_link.event['words']==[1,0]


def consume_completion(m):
    ack(m)
    m.write(0x0315F720,(RETURN|1).to_bytes(4,'little'))
    start(m,0x03B25E62);until(m,0x03B6AD82)
    assert (m.cpu.reg(0),m.cpu.reg(1))==(0,RETURN|1)
    link=m.board.external_link
    assert link.event is None and link.response_code is None
    link.validate_state();m.board.sound.validate_archive_payloads()


@pytest.mark.parametrize('first,second',(('mid','wav'),('wav','mid'),('wav','wav'),('mid','mid')))
def test_actual_native_formats_interrupt_without_old_completion_or_generation_replay(sound_machine,first,second):
    m=sound_machine
    # frames_written counts actual WAV capture, not headless mixer submissions.
    # The retained base deliberately disables dumps; this test requires one.
    sound.configure_host(m,dict(playback=False,wav_dump=True))
    data=payload(m,first);replacement=payload(m,second,1)
    old=deepcopy(play(m,data));output=m.host_audio
    assert output.counts['firmware_pcm']==1 and output.frames_written>0
    instruction(m);epoch(m,min(3276,(old['due']-m.board.timers.elapsed_ticks)//2))
    assert m.board.sound.channels[0]['phase']=='playing'
    close(m)
    assert not m.board.external_link.pending
    current=play(m,replacement)
    assert current['generation']==old['generation']+1
    assert output.counts['firmware_pcm']==2
    before=output.frames_written
    m.board.sound.service_host();m.board.sound.service_host()
    assert output.frames_written==before and output.counts['firmware_pcm']==2
    ready_completion(m,old['due'])
    rows=[r for r in m.board.sound.history if r['event']=='completion_enqueued']
    assert len(rows)==1 and rows[0]['generation']==current['generation']
    deliver_completion(m);consume_completion(m)
    assert current['data']==replacement
    close(m);assert not m.board.external_link.pending


def test_native_reopen_while_playing_returns_failure_without_replacing_payload(sound_machine):
    m=sound_machine;data=payload(m,'mid');before=deepcopy(play(m,data))
    frames=m.host_audio.frames_written
    request(m,0x40,[1,0,len(data),1,2])
    assert m.board.external_link.pending[-1]['words']==[1]
    epoch(m);ack(m);start(m,0x03B25BB2);until(m,0x03B25BDE)
    assert m.board.external_link.reply is None and m.board.sound.channels[0]==before
    assert m.host_audio.frames_written==frames


def test_native_close_cancels_queued_completion_before_reopening_new_generation(sound_machine):
    m=sound_machine;old=deepcopy(play(m,payload(m,'mid')))
    ready_completion(m)
    assert m.board.external_link.event is None
    close(m)
    assert not m.board.external_link.pending and m.board.external_link.event is None
    row=play(m,payload(m,'wav'))
    assert row['generation']==old['generation']+1
    assert not m.board.external_link.pending


@pytest.mark.parametrize('stage',('delivered','response-pending'))
def test_original_delivered_completion_owns_channel_until_native_response_retires(sound_machine,stage):
    m=sound_machine;data=payload(m,'mid');play(m,data);ready_completion(m);deliver_completion(m)
    if stage=='response-pending':
        ack(m);start(m,0x03B25E62);until(m,0x03B25E88)
        assert m.board.external_link.event is None and m.board.external_link.response_code==0x46
    before=deepcopy(m.board.sound.channels[0]);frames=m.host_audio.frames_written
    request(m,0x40,[1,0,len(data),1,2])
    assert m.board.external_link.pending[-1]['code']==0x40
    assert m.board.external_link.pending[-1]['words']==[1]
    assert m.board.sound.channels[0]==before and m.host_audio.frames_written==frames


def test_native_close_cannot_overtake_a_half_written_indexed_upload(sound_machine):
    m=sound_machine;data=payload(m,'mid')
    open_channel(m,data);m.write(PAYLOAD,data[:8])
    start(m,0x03B2560A,((0,1),(1,PAYLOAD),(2,4)))
    until(m,0x03BBA236)
    link=m.board.external_link;transfer=deepcopy(link.transfer);row=deepcopy(m.board.sound.channels[0])
    assert transfer['cursor']==1 and len(row['staged'])==2 and row['pending']is None
    # The shared stream still belongs to its actual source load. Command44's
    # argument cannot become a command while the upload lease owns that bus.
    with pytest.raises(AssertionError):request(m,0x44,[1])
    assert m.pending is not None and m.pending[0]=='trap'
    assert 'bytes differ' in m.pending[1]
    assert link.transfer==transfer and m.board.sound.channels[0]==row
    assert not any(r['event']=='native_close'for r in m.board.sound.history)
