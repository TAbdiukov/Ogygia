"""Bounded payload codecs and approximate voices for the virtual sound device.

MIDI/WAVE metadata owns pitch, timing, rate and samples. Header-identified
OT sequence/IAL payloads reuse the pure decoders, never OT715 image/driver ABI.
Timbres and an absent SEQ tick duration are explicitly provisional host policy.
No decoder starts playback or creates a guest completion.
"""
from array import array
from collections import defaultdict,deque
from dataclasses import dataclass
import io
import math
import struct
import sys
import wave

MAX_BYTES=1<<20
MAX_EVENTS=32768
MAX_NOTES=4096
MAX_DURATION_US=60_000_000


@dataclass(frozen=True)
class Note:
    channel:int
    pitch:int
    program:int
    velocity:int
    volume:int
    start_us:int
    duration_us:int


@dataclass(frozen=True)
class Audio:
    format:str
    duration_us:int
    notes:tuple[Note,...]=()
    pcm:bytes|None=None
    sample_rate:int|None=None
    timing:str='payload metadata'


def _vlq(data,position):
    value=0
    for _ in range(4):
        if position>=len(data):raise ValueError('Truncated MIDI variable-length quantity')
        part=data[position];position+=1;value=(value<<7)|(part&127)
        if not part&128:return value,position
    raise ValueError('MIDI variable-length quantity exceeds four bytes')


def midi(data):
    return _midi(data,16,MAX_EVENTS,MAX_NOTES,MAX_DURATION_US)


def midi_offline(data,*,max_tracks=64,max_events=262144,max_notes=32768,max_duration_us=600_000_000):
    """Explicit offline score limits; the phone decoder retains its defaults."""
    if any(type(v)is not int or not 1<=v<=cap for v,cap in
           ((max_tracks,64),(max_events,262144),(max_notes,32768),(max_duration_us,600_000_000))):
        raise ValueError('Offline MIDI limits exceed bounded export policy')
    return _midi(data,max_tracks,max_events,max_notes,max_duration_us)


def _midi(data,max_tracks,max_events,max_notes,max_duration_us):
    if (type(data)is not bytes or not 14<=len(data)<=MAX_BYTES or data[:4]!=b'MThd'
            or int.from_bytes(data[4:8],'big')!=6):
        raise ValueError('Bounded complete Standard MIDI header required')
    kind,tracks,division=struct.unpack('>HHH',data[8:14])
    if kind not in (0,1) or not 1<=tracks<=max_tracks or kind==0 and tracks!=1 or not 0<division<0x8000:
        raise ValueError('MIDI requires synchronous format0/1 and a positive TPQ division')
    position=14;events=[];last_tick=0;event_count=0
    for track in range(tracks):
        if data[position:position+4]!=b'MTrk' or position+8>len(data):raise ValueError('Missing MIDI track')
        size=int.from_bytes(data[position+4:position+8],'big');position+=8
        if position+size>len(data):raise ValueError('Truncated MIDI track extent')
        chunk=data[position:position+size];position+=size;at=tick=0;running=None;ended=False
        while at<len(chunk):
            event_count+=1
            if event_count>max_events:raise ValueError('MIDI event bound exceeded')
            delta,at=_vlq(chunk,at);tick+=delta
            if at==len(chunk):raise ValueError('MIDI event lacks its status/data')
            status=chunk[at]
            if status&128:at+=1
            elif running is not None:status=running
            else:raise ValueError('MIDI running status has no channel status')
            if status==0xFF:
                if at==len(chunk):raise ValueError('Truncated MIDI meta event')
                meta=chunk[at];length,at=_vlq(chunk,at+1)
                if at+length>len(chunk):raise ValueError('Truncated MIDI meta payload')
                payload=chunk[at:at+length];at+=length
                if meta==0x51:
                    if length!=3 or int.from_bytes(payload,'big')==0:raise ValueError('Invalid MIDI tempo')
                    events.append((tick,track,len(events),status,meta,int.from_bytes(payload,'big')))
                if meta==0x2F:
                    if length or at!=len(chunk):raise ValueError('MIDI ending must terminate its track')
                    ended=True;break
            elif status in (0xF0,0xF7):
                length,at=_vlq(chunk,at)
                if at+length>len(chunk):raise ValueError('Truncated MIDI system-exclusive event')
                at+=length;running=None
            elif 0x80<=status<0xF0:
                running=status;count=1 if status&0xE0==0xC0 else 2
                if at+count>len(chunk) or any(v&128 for v in chunk[at:at+count]):
                    raise ValueError('Invalid MIDI channel data')
                a=chunk[at];b=chunk[at+1] if count==2 else 0;at+=count
                events.append((tick,track,len(events),status,a,b))
            else:raise ValueError('Unsupported MIDI system status')
            if len(events)>max_events:raise ValueError('MIDI event bound exceeded')
        if not ended:raise ValueError('MIDI track lacks End Of Track')
        last_tick=max(last_tick,tick)
    if position!=len(data):raise ValueError('Data follows the complete MIDI container')
    events.sort();program=[0]*16;volume=[100]*16;expression=[127]*16;sustain=[False]*16
    active=defaultdict(deque);held=defaultdict(list);notes=[];tempo=500000;previous=elapsed=0
    def finish(start,end):
        channel,pitch,patch,velocity,level,begin=start
        if end>begin:notes.append(Note(channel,pitch,patch,velocity,level,begin,end-begin))
        if len(notes)>max_notes:raise ValueError('MIDI note bound exceeded')
    for tick,track,order,status,a,b in events:
        elapsed+=(tick-previous)*tempo;previous=tick;now=elapsed//division
        if now>max_duration_us:raise ValueError('MIDI exceeds sixty seconds' if max_duration_us==MAX_DURATION_US else 'MIDI exceeds configured duration bound')
        if status==0xFF:tempo=b;continue
        channel=status&15;op=status>>4
        if op==9 and b:
            active[channel,a].append((channel,a,program[channel],b,
                                     volume[channel]*expression[channel]//127,now))
        elif op==8 or op==9 and not b:
            if active[channel,a]:
                start=active[channel,a].popleft()
                if sustain[channel]:held[channel].append(start)
                else:finish(start,now)
        elif op==0xC:program[channel]=a
        elif op==0xB:
            if a==7:volume[channel]=b
            elif a==11:expression[channel]=b
            elif a==64:
                sustain[channel]=b>=64
                if not sustain[channel]:
                    for start in held.pop(channel,[]):finish(start,now)
            elif a in (120,123):
                for key,starts in list(active.items()):
                    if key[0]==channel:
                        while starts:finish(starts.popleft(),now)
                for start in held.pop(channel,[]):finish(start,now)
    duration=(elapsed+(last_tick-previous)*tempo)//division
    if duration>max_duration_us:raise ValueError('MIDI exceeds sixty seconds' if max_duration_us==MAX_DURATION_US else 'MIDI exceeds configured duration bound')
    for starts in active.values():
        while starts:finish(starts.popleft(),duration)
    for starts in held.values():
        for start in starts:finish(start,duration)
    return Audio('Standard MIDI',duration,tuple(notes))


def decode(data,*,seq_tick_us=10000):
    if type(data)is not bytes or not 0<len(data)<=MAX_BYTES:raise ValueError('Bounded native sound bytes required')
    if data.startswith(b'MThd'):return midi(data)
    if data.startswith(b'RIFF') and data[8:12]==b'WAVE':
        with wave.open(io.BytesIO(data),'rb') as stream:
            channels,width,rate,count=stream.getnchannels(),stream.getsampwidth(),stream.getframerate(),stream.getnframes()
            if (stream.getcomptype()!='NONE' or channels not in (1,2) or width not in (1,2)
                    or not 8000<=rate<=96000 or count>rate*60):raise ValueError('Unsupported bounded WAVE PCM format')
            raw=stream.readframes(count)
        if len(raw)!=count*channels*width:raise ValueError('Truncated WAVE samples')
        values=[(v-128)*256 for v in raw] if width==1 else list(struct.unpack('<'+'h'*(len(raw)//2),raw))
        if channels==2:values=[(values[i]+values[i+1])//2 for i in range(0,len(values),2)]
        pcm=struct.pack('<'+'h'*len(values),*values)
        return Audio('WAVE PCM',count*1_000_000//rate,pcm=pcm,sample_rate=rate)
    if data.startswith(b'.IAL'):
        from ot715.ial import decode_ial
        score=decode_ial(data);notes=[];volume=score.initial_volume
        for event in score.events:
            volume=max(0,min(15,volume+(1 if event.volume_change==1 else -1 if event.volume_change==2 else 0)))
            if event.kind=='note':notes.append(Note(0,event.midi_pitch,0,127,volume*127//15,event.start_us,event.duration_us))
        return _bounded(Audio('OT IAL',score.duration_us,tuple(notes),timing='header tempo; provisional voice/gate'))
    if data.startswith(b'.SEQ'):
        from ot715.sequence import decode_sequence
        # Recognize complete type1 sections, never arbitrary compressed bytes.
        for at in range(4,min(64,len(data)-7)):
            size=int.from_bytes(data[at+3:at+6],'little')*2-8
            if data[at]&63==30 and data[at+2]&63==1 and 0<size<=len(data)-at-8:
                score=decode_sequence(data[at+8:at+8+size],tick_microseconds=seq_tick_us)
                notes=tuple(Note(n.channel,n.pitch,n.program,n.velocity*127//63,n.volume,
                                 n.start_tick*seq_tick_us,n.duration_ticks*seq_tick_us) for n in score.notes)
                return _bounded(Audio('OT SEQ',score.duration_us,notes,timing='supplied SEQ tick; provisional default if absent'))
        raise ValueError('Unsupported OT SEQ section/header')
    raise ValueError('Native payload format is not decoded; no guessed PCM interpretation')


def _bounded(audio):
    if (type(audio)is not Audio or type(audio.duration_us)is not int
            or not 0<=audio.duration_us<=MAX_DURATION_US or type(audio.notes)is not tuple
            or len(audio.notes)>MAX_NOTES):raise ValueError('Bounded decoded OT756 sound required')
    for n in audio.notes:
        if (type(n)is not Note or any(type(v)is not int for v in
                (n.channel,n.pitch,n.program,n.velocity,n.volume,n.start_us,n.duration_us))
                or not 0<=n.channel<16 or any(not 0<=v<=127 for v in(n.pitch,n.program,n.velocity,n.volume))
                or n.start_us<0 or n.duration_us<0 or n.start_us+n.duration_us>audio.duration_us):
            raise ValueError('Invalid decoded OT756 note metadata')
    if audio.pcm is not None and(type(audio.pcm)is not bytes or len(audio.pcm)&1
            or type(audio.sample_rate)is not int or not 8000<=audio.sample_rate<=96000
            or len(audio.pcm)>audio.sample_rate*120 or audio.notes
            or audio.duration_us!=(len(audio.pcm)//2)*1_000_000//audio.sample_rate):
        raise ValueError('Invalid decoded OT756 PCM metadata')
    return audio


def render(audio,rate=22050):
    """Approximate host voices; original payload timing/pitch always wins."""
    _bounded(audio)
    if audio.pcm is not None:return audio.pcm,audio.sample_rate
    if type(rate)is not int or not 8000<=rate<=96000:raise ValueError('Bounded host sample rate required')
    duration=max(1,audio.duration_us)
    if duration>MAX_DURATION_US:raise ValueError('Sound exceeds sixty-second host clip')
    from phoneemu.audio.additive import Partial,Voice,render_additive
    while True:
        voices=voices_for_notes(audio.notes,rate)
        try:
            pcm=render_additive(tuple(voices),rate,duration)
            break
        except ValueError as error:
            # The shared renderer refuses this exact workload before allocating
            # or synthesizing samples. Retry only that preflight refusal at a
            # lower host rate, rebuilding Nyquist-limited partials each time.
            # No native score, deadline or shared work bound changes. At most
            # five attempts follow from the existing 8000..96000 rate range.
            if (type(error)is not ValueError
                    or str(error)!='Additive rendering exceeds bounded oscillator work'
                    or rate==8000):raise
            rate=max(8000,rate//2)
    if pcm is None:
        frames=round(duration*rate/1e6);mixed=[0.0]*frames;work=0
        for voice in voices:
            first=max(0,round(voice.start*rate));end=min(frames,round((voice.start+voice.gate+.1)*rate))
            work+=(end-first)*len(voice.partials)
            if work>4_000_000:raise ValueError('Python sound rendering work bound exceeded')
            for i in range(first,end):
                t=i/rate-voice.start;envelope=min(1,max(0,t/voice.attack))*math.exp(-max(0,t-voice.gate)/voice.release)
                mixed[i]+=voice.gain*envelope*sum(p.amplitude*math.sin(math.tau*p.frequency*t)*
                    (p.sustain+(1-p.sustain)*math.exp(-t/p.decay)) for p in voice.partials)
        values=array('h',(max(-32768,min(32767,round(v))) for v in mixed))
        if sys.byteorder!='little':values.byteswap()
        pcm=values.tobytes()
    from phoneemu.audio.codecs import fade_pcm_edges
    return fade_pcm_edges(pcm,rate),rate


def voices_for_notes(notes,rate):
    """The model's approximate voice mapping, shared by live/offline rendering."""
    from phoneemu.audio.additive import Partial,Voice
    voices=[]
    for n in notes:
        frequency=440*2**((n.pitch-69)/12)
        if not n.velocity or not n.volume or n.duration_us<=0 or frequency>=rate/2:continue
        family=n.program>>3
        harmonics=((1,.8),(2,.25),(3,.1)) if family not in (4,5,6) else ((1,.65),(2,.3),(3,.2),(4,.1))
        partials=tuple(Partial(frequency*k,level,1.2,0,.65 if family in (4,5,6) else .1)
                       for k,level in harmonics if frequency*k<rate/2)
        voices.append(Voice(n.start_us/1e6,n.duration_us/1e6,.004,.025,
                            5000*(n.velocity/127)*(n.volume/127),partials))
    return voices
