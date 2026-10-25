"""Offline, complete-file ringtone export; never a guest codec or clock policy.

MIDI uses the emulator's voice mapping and native segmented oscillator helper.
AMR/MP3 decoding and rate conversion are explicitly external ffmpeg operations.
Only the final PCM stream is losslessly encoded; this cannot undo source loss.
"""
from array import array
from collections import deque
import ctypes
from decimal import Decimal
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

from .sound_formats import Audio,Note,midi_offline,decode,voices_for_notes
from .sound_inspection import inspect_library

REPAIRS={
    0x80000143:('27d51a3775cf57efd46555549555018d70f6f064dd2e2dadfd678a8932299a64',
                0x475,b'\x00\xFF\x2F\x00','duplicate End Of Track after the first ending'),
    0x90A1A11D:('f2088f7e6dd0e9ebc08630fa0c51b31c02a60ea494f54f83546453a27fa51986',
                0x2F,b'\x00\xFF\x54\x05','SMPTE-offset header declares five absent payload bytes'),
    0x90A1A122:('731d2aaebc74dbcf8af03223f0a1769cd15e5e1dd4238e1f3b238b9c61edf512',
                0x2F,b'\x00\xFF\x54\x05','SMPTE-offset header declares five absent payload bytes'),
}


def export_score(file_id,data):
    """Apply only three sealed offline repairs, returning an explicit audit row.

    Native EOT stopping supports the duplicate-EOT removal. The two malformed
    SMPTE headers are an export interpretation, not a native-reader equivalence
    claim. They carry no usable timing value; actual tempo events stay intact.
    """
    repair=REPAIRS.get(file_id)
    if repair is None:return midi_offline(data),None
    digest,at,old,reason=repair
    if sha256(data).hexdigest()!=digest or data[at:at+4]!=old or data[14:18]!=b'MTrk':
        raise ValueError('Offline repair identity/span does not match the original file')
    extent=int.from_bytes(data[18:22],'big')
    if 22+extent!=len(data) or not 22<=at<=len(data)-4:
        raise ValueError('Offline repair requires the exact single complete track')
    normalized=data[:18]+(extent-4).to_bytes(4,'big')+data[22:at]+data[at+4:]
    return midi_offline(normalized),dict(offset=at,removed_hex=old.hex(),reason=reason,
        original_sha256=digest,render_input_sha256=sha256(normalized).hexdigest(),
        native_equivalent=file_id==0x80000143)


def render_score(audio,rate=22050,*,chunk_frames=44100,stats=None):
    """Render bounded offline windows with absolute note phase/envelope age.

    Every oscillator segment starts at exactly the original full-render cut.
    A segment crossing an output window is evaluated in a small scratch buffer
    and intersected, preserving the full-render arithmetic and addition order.
    No sustained note restarts at a window edge. At most 50M oscillator samples
    per window, 32K notes and ten minutes per score; runtime caps are untouched.
    """
    if (type(audio)is not Audio or audio.pcm is not None or type(audio.notes)is not tuple
            or type(audio.duration_us)is not int or not 0<audio.duration_us<=600_000_000
            or len(audio.notes)>32768 or type(rate)is not int or not 8000<=rate<=96000
            or type(chunk_frames)is not int or not 1<=chunk_frames<=rate*2
            or stats is not None and type(stats)is not dict):
        raise ValueError('Bounded offline MIDI score/rate/window required')
    for n in audio.notes:
        if (type(n)is not Note or any(type(v)is not int for v in vars(n).values())
                or not 0<=n.channel<16 or any(not 0<=v<=127 for v in
                    (n.pitch,n.program,n.velocity,n.volume)) or n.start_us<0 or n.duration_us<0
                or n.start_us+n.duration_us>audio.duration_us):
            raise ValueError('Invalid offline note metadata')
    from phoneemu.audio.additive import _library,_Oscillator,_extent,SEGMENT_FRAMES,MAX_WORK
    library=_library()
    if library is None:raise ValueError('Offline MIDI export requires the emulator native additive helper')
    frames=round(audio.duration_us*rate/1e6);step=1/rate
    plans=[]
    for voice in voices_for_notes(audio.notes,rate):
        first,last=_extent(voice,rate,frames)
        if last<=first:continue
        cuts={first,last}
        for event in (voice.attack,voice.gate,*(p.hold for p in voice.partials)):
            boundary=math.ceil((voice.start+event)*rate)
            while boundary<last and boundary/rate-voice.start<event:boundary+=1
            if first<boundary<last:cuts.add(boundary)
        plans.append((voice,sorted(cuts)))
    def segments(window,stop):
        for voice,cuts in plans:
            if cuts[-1]<=window or cuts[0]>=stop:continue
            for left,right in zip(cuts,cuts[1:]):
                if right<=window or left>=stop:continue
                first=max(0,(window-left)//SEGMENT_FRAMES)
                for origin in range(left+first*SEGMENT_FRAMES,min(right,stop),SEGMENT_FRAMES):
                    count=min(SEGMENT_FRAMES,right-origin)
                    if origin+count<=window:continue
                    yield voice,origin,count
    result=bytearray();splits=windows=largest_work=0
    pending=deque((start,min(frames,start+chunk_frames))for start in range(0,frames,chunk_frames))
    while pending:
        window,stop=pending.popleft();size=stop-window
        pieces=list(segments(window,stop));work=sum(count*len(v.partials)for v,_,count in pieces)
        if work>MAX_WORK:
            if size==1:raise ValueError('Offline single-sample window exceeds bounded oscillator work')
            middle=window+size//2
            pending.appendleft((middle,stop));pending.appendleft((window,middle));splits+=1
            continue
        # Preflight above completes before any native computation for this window.
        mixed=(ctypes.c_double*size)();windows+=1;largest_work=max(largest_work,work)
        for voice,origin,count in pieces:
            time=origin/rate-voice.start
            records=[]
            for p in voice.partials:
                angle=math.tau*p.frequency*time;rotation=math.tau*p.frequency*step
                records.append(_Oscillator(math.sin(angle),math.cos(angle),
                    math.sin(rotation),math.cos(rotation),math.exp(-max(0.,time-p.hold)/p.decay),
                    math.exp(-step/p.decay) if time>=p.hold else 1,p.sustain,p.amplitude))
            record_array=(_Oscillator*len(records))(*records)
            direct=window<=origin and origin+count<=stop
            scratch=None if direct else (ctypes.c_double*count)()
            target=(ctypes.cast(ctypes.byref(mixed,(origin-window)*8),ctypes.POINTER(ctypes.c_double))
                    if direct else scratch)
            error=library.phoneemu_audio_mix_segment(target,count,record_array,len(records),voice.gain,
                min(1.,time/voice.attack),step/voice.attack if time<voice.attack else 0,
                math.exp(-(time-voice.gate)/voice.release) if time>voice.gate else 1,
                math.exp(-step/voice.release) if time>=voice.gate else 1)
            if error:raise ValueError(f'Emulator oscillator rejected offline segment: {error}')
            if not direct:
                for i in range(max(origin,window),min(origin+count,stop)):
                    mixed[i-window]+=scratch[i-origin]
        output=(ctypes.c_short*size)()
        if library.phoneemu_audio_quantize(mixed,output,size):
            raise ValueError('Emulator quantizer rejected offline window')
        result.extend(bytes(output))
    if stats is not None:stats.update(windows=windows,splits=splits,largest_window_work=largest_work,
                                    max_window_work=MAX_WORK)
    # Same 3ms model presentation fade, applied only at complete score edges.
    fade=max(1,min(round(rate*.003),frames//2))
    values=array('h');values.frombytes(result)
    if sys.byteorder!='little':values.byteswap()
    for i in set(range(min(frames,fade)))|set(range(max(0,frames-1-fade),frames)):
        edge=min(1.,i/fade,(frames-1-i)/fade)
        values[i]=round(values[i]*(.5-.5*math.cos(math.pi*edge)))
    if sys.byteorder!='little':values.byteswap()
    return values.tobytes()


def _run(command,*,input=None,timeout=180):
    result=subprocess.run([str(x)for x in command],input=input,capture_output=True,timeout=timeout)
    if result.returncode:
        raise ValueError('Media tool failed: '+result.stderr.decode('utf-8','replace')[-3000:])
    return result.stdout


def media_pcm(data,ffmpeg,rate,*,input_rate=None):
    """Bounded external codec/resampler; never an emulated phone codec."""
    command=[ffmpeg,'-nostdin','-v','error','-xerror']
    if input_rate is not None:command+=['-f','s16le','-ar',input_rate,'-ac','1']
    command+=['-i','pipe:0','-map','0:a:0','-vn','-ac','1','-ar',rate,
              '-f','s16le','-fs',rate*2*600+2,'pipe:1']
    pcm=_run(command,input=data)
    if not pcm or len(pcm)&1 or len(pcm)>=rate*2*600:
        raise ValueError('External decoded audio exceeds export duration/sample bounds')
    return pcm


def metadata_escape(value):
    return str(value).replace('\\','\\\\').replace('=','\\=').replace(';','\\;').replace('#','\\#').replace('\r','').replace('\n','\\\n')


def chapter_text(rows,rate):
    lines=[';FFMETADATA1','title=OT756 ringtone anthology']
    for row in rows:
        lines.extend(('[CHAPTER]',f'TIMEBASE=1/{rate}',f'START={row["start_sample"]}',
            f'END={row["end_sample"]}','title='+metadata_escape(row['title'])))
    return '\n'.join(lines)+'\n'


def mux_verify(pcm_path,chapters_path,output,rows,rate,ffmpeg,ffprobe):
    """Mux FLAC-in-Matroska and verify actual chapters and bit-exact PCM."""
    if output.exists():raise ValueError('Anthology output already exists')
    _run([ffmpeg,'-nostdin','-v','error','-n','-f','s16le','-ar',rate,'-ac','1',
        '-i',pcm_path,'-f','ffmetadata','-i',chapters_path,'-map','0:a:0',
        '-map_metadata','1','-map_chapters','1','-c:a','flac','-sample_fmt','s16','-f','matroska',output])
    probe=json.loads(_run([ffprobe,'-v','error','-show_streams','-show_chapters','-show_format','-of','json',output]))
    streams=probe.get('streams',[]);chapters=probe.get('chapters',[])
    if (len(streams)!=1 or streams[0]['codec_name']!='flac'
            or int(streams[0]['sample_rate'])!=rate or streams[0]['channels']!=1
            or len(chapters)!=len(rows)):
        raise ValueError('Encoded audio/chapter structure differs from export plan')
    for expected,actual in zip(rows,chapters):
        num,den=map(int,actual['time_base'].split('/'))
        for key in ('start','end'):
            actual_samples=Decimal(actual[key])*num*rate/den
            if abs(actual_samples-expected[key+'_sample'])>Decimal('0.01'):
                raise ValueError('Muxed chapter position differs from cumulative PCM samples')
        if actual.get('tags',{}).get('title')!=expected['title']:
            raise ValueError('Muxed chapter title did not round-trip')
    decoded=_run([ffmpeg,'-nostdin','-v','error','-i',output,'-map','0:a:0','-f','s16le','pipe:1'])
    original=pcm_path.read_bytes()
    if decoded!=original:raise ValueError('Lossless container does not reproduce the exact assembled PCM')
    return dict(pcm_sha256=sha256(decoded).hexdigest(),samples=len(decoded)//2,
                output_sha256=sha256(output.read_bytes()).hexdigest(),probe=probe)


def build_anthology(raw,directory,ffmpeg,ffprobe,*,rate=22050,progress=None):
    """Create a NEW artifact directory; every one of the 78 files must succeed."""
    if type(rate)is not int or not 8000<=rate<=96000:raise ValueError('Invalid export sample rate')
    files=inspect_library(raw)  # Exact external-image gate before creating output.
    directory=Path(directory)
    if directory.exists():raise ValueError('Anthology requires a new output directory')
    ffmpeg=Path(ffmpeg).resolve(strict=True);ffprobe=Path(ffprobe).resolve(strict=True)
    versions={name:_run([path,'-version']).decode('utf-8','replace').splitlines()[0]
              for name,path in (('ffmpeg',ffmpeg),('ffprobe',ffprobe))}
    from phoneemu.audio.additive import _library
    helper=_library()
    if helper is None:raise ValueError('Offline MIDI export requires the emulator native additive helper')
    helper_path=Path(helper._name).resolve(strict=True)
    provenance=dict(helper_path=str(helper_path),helper_sha256=sha256(helper_path.read_bytes()).hexdigest(),
        modules={name:sha256(Path(sys.modules[name].__file__).read_bytes()).hexdigest() for name in
            (__name__,'ot756.sound_formats','ot756.sound_inspection','phoneemu.audio.additive','phoneemu.native_hooks')})
    directory.mkdir(parents=True,exist_ok=False)
    clips=directory/'clips';clips.mkdir()
    manifest=dict(status='INCOMPLETE',scope='Offline library export; no runtime AMR/MP3 or menu acceptance',
        image_sha256=sha256(raw).hexdigest(),rate=rate,channels=1,sample_format='signed16le',
        gap_samples=rate,versions=versions,renderer_provenance=provenance,files=[],errors=[])
    report=directory/'manifest.json';rows=[];position=0
    def save():report.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    save()
    try:
        with (directory/'anthology.s16le').open('xb') as assembled:
            for index,row in enumerate(files):
                data=row['payload'];repair=None;render_details=None
                try:
                    if data.startswith(b'MThd'):
                        score,repair=export_score(row['file_id'],data)
                        render_details={};pcm=render_score(score,rate,stats=render_details)
                        backend='OT756 emulator voices/native segmented additive arithmetic (offline score limits)'
                    elif data.startswith(b'RIFF') and data[8:12]==b'WAVE':
                        score=decode(data);pcm=score.pcm
                        if score.sample_rate!=rate:pcm=media_pcm(pcm,ffmpeg,rate,input_rate=score.sample_rate)
                        backend='OT756 WAVE decoder; ffmpeg rate conversion'
                    else:
                        pcm=media_pcm(data,ffmpeg,rate)
                        backend='ffmpeg offline compressed decoder; unsupported by runtime Sound codec'
                    if not pcm or len(pcm)&1:raise ValueError('Clip produced no complete audio samples')
                    title=row['library_name'];samples=len(pcm)//2
                    chapter=dict(title=title,start_sample=position,content_end_sample=position+samples,
                                 end_sample=position+samples+(rate if index<len(files)-1 else 0))
                    if chapter['end_sample']>rate*7200:
                        raise ValueError('Library export exceeds the two-hour total sample bound')
                    clip=clips/f'{row["file_id"]:08x}.s16le';clip.write_bytes(pcm)
                    item=dict(file_id=f'{row["file_id"]:08x}',source=row['source'],
                        source_bytes=len(data),source_sha256=sha256(data).hexdigest(),backend=backend,
                        repair=repair,render_details=render_details,pcm_sha256=sha256(pcm).hexdigest(),samples=samples,**chapter)
                    manifest['files'].append(item);rows.append(chapter)
                    assembled.write(pcm)
                    if index<len(files)-1:assembled.write(bytes(rate*2))
                    position=chapter['end_sample'];save()
                    if progress:progress(index+1,len(files),item)
                except Exception as error:
                    manifest['errors'].append(dict(file_id=f'{row["file_id"]:08x}',error=str(error)))
                    save();raise
        (directory/'chapters.ffmetadata').write_text(chapter_text(rows,rate),encoding='utf-8',newline='\n')
        (directory/'chapters.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        verified=mux_verify(directory/'anthology.s16le',directory/'chapters.ffmetadata',directory/'anthology.mka',
                            rows,rate,ffmpeg,ffprobe)
        if verified['samples']!=position:raise ValueError('Final sample count differs')
        manifest.update(status='PASS',verification=verified)
        save()
        return manifest
    except Exception:
        save();raise
