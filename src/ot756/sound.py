"""Best-effort external sound processor; firmware supplies every payload byte.

The native command/upload/IRQ transport is separate from optional host audio.
Buffer addresses and consumption latency are declared virtual processor policy.
No host mixer return supplies a guest status, memory word or native callback.
"""
from copy import deepcopy
from hashlib import sha256
import math
from pathlib import Path
from weakref import WeakKeyDictionary

from phoneemu.errors import Trap
from .sound_formats import MAX_BYTES,decode,render

POLICY='ot756-external-sound-native-stream-best-effort-v1'
RATE=32768  # Relative raw-counter unit used by the original millisecond helper.
LAYOUT={0x3F04:0x2800,0x3F05:0x2A00,0x3F06:0x2C00,0x3F07:128}
BUFFERS={1:0x2C00,2:0x2800,3:0x2A00}
COMMANDS={0x40:(5,1),0x44:(1,1)}
CODE=((0x3B25BB2,0x382),(0x3B2560A,0xF8),(0x3B29344,0xE4),(0x3BBA48A,0x1A8))
FIELDS={'machine','firmware','last_ticks','last_epoch','channels','history'}
CHANNEL_FIELDS={'generation','phase','expected','data','staged','next_sequence','pending',
                'arguments','format','duration_us','due','reason','started_ticks','started_epoch','chunks'}
PENDING_FIELDS={'sequence','data','ticks','epoch','entries','notified'}
_HOST=WeakKeyDictionary()


def link_inactive(link):
    """No unfinished native sound work may hide behind an empty controller."""
    if link is None:return True
    transfer=getattr(link,'transfer',None)
    if transfer is not None and(type(transfer)is not dict or transfer.get('kind')=='sound'):return False
    for name,codes in (('reply',(0x40,0x44)),('event',(0x46,))):
        packet=getattr(link,name,None)
        if packet is not None and(type(packet)is not dict or packet.get('code')in codes):return False
    pending=getattr(link,'pending',None)
    if type(pending)is not list:return False
    for packet in pending:
        if type(packet)is not dict:return False
        if packet.get('kind')=='event' and packet.get('code')==0x46:return False
        if packet.get('kind')=='reply' and packet.get('code')in(0x40,0x44):return False
    return getattr(link,'response_code',None)!=0x46


def _host_state(machine):
    entry=_HOST.get(machine)
    if entry is None:
        entry={'audio':None,'config':{},'generations':{},'errors':[],'notices':[]};_HOST[machine]=entry
    return entry


def _host_error(machine,stage,error):
    entry=_host_state(machine);text=f'{stage}: {error}'
    entry['errors'].append(text);entry['errors'][:]=entry['errors'][-16:]
    entry['notices'].append(text);entry['notices'][:]=entry['notices'][-16:]
    try:machine.trace('sound','host_output_unavailable',stage=stage,reason=str(error))
    except Exception as trace_error:
        entry['errors'].append(f'trace: {trace_error}');entry['errors'][:]=entry['errors'][-16:]


def _backend_errors(output):
    counts=getattr(output,'counts',None)
    value=counts.get('errors',0) if counts is not None else 0
    return value if type(value)is int and value>=0 else 0


def _backend_notice(machine,output,before,stage):
    if _backend_errors(output)<=before:return
    errors=getattr(output,'errors',None)
    last=errors[-1] if errors else 'Host backend reported an output error'
    reason=last.get('reason',str(last)) if type(last)is dict else str(last)
    _host_error(machine,stage,reason)


def take_host_error(machine):
    entry=_HOST.get(machine)
    return entry['notices'].pop(0) if entry is not None and entry['notices'] else None


def empty_channel():
    return dict(generation=0,phase='idle',expected=0,data=b'',staged=b'',next_sequence=0,pending=None,
                arguments=(),format=None,duration_us=0,due=None,reason=0,started_ticks=0,started_epoch=0,chunks=0)


def host_output(machine,*,create=False):
    entry=_HOST.get(machine)
    if entry is None:
        if not create:return None
        entry=_host_state(machine)
    if entry['audio'] is None and create:
        config=entry['config'].get('audio',entry['config'])
        if type(config)is not dict:raise ValueError('Audio configuration must be a dictionary')
        if config.get('wav_dump',True):
            target=Path(machine.output)/'audio.wav'
            for value in(getattr(machine.firmware,'path',None),getattr(machine.flash,'path',None)):
                if value is None:continue
                protected=Path(value)
                if (target.resolve()==protected.resolve() or target.exists() and protected.exists()
                        and target.samefile(protected)):
                    raise ValueError('Audio WAV output aliases protected firmware or NVRAM input')
        from phoneemu.audio import HostAudio
        entry['audio']=HostAudio({'keyclick_fallback':False,'buffer_frames':256,**entry['config']},
                                 machine.trace,machine.output)
    return entry['audio']


def configure_host(machine,config=None):
    if config is not None and type(config)is not dict:raise ValueError('Audio configuration must be a dictionary')
    previous=_HOST.get(machine);error=None
    if previous is not None and previous['audio'] is not None:
        before=_backend_errors(previous['audio'])
        try:
            previous['audio'].close()
            if _backend_errors(previous['audio'])>before:
                failures=previous['audio'].errors
                error=failures[-1].get('reason',str(failures[-1])) if failures else 'Host backend close error'
        except Exception as failure:error=failure
    _HOST[machine]={'audio':None,'config':dict(config or {}),'generations':{},'errors':[],'notices':[]}
    if error is not None:_host_error(machine,'reconfigure',error)


def close_host(machine):
    entry=_HOST.pop(machine,None)
    if entry is not None and entry['audio'] is not None:
        before=_backend_errors(entry['audio'])
        try:
            entry['audio'].close()
            _backend_notice(machine,entry['audio'],before,'close')
        except Exception as error:_host_error(machine,'close',error)


def stop_host(machine):
    """Stop presentation at a stopped handset boundary, retaining host settings."""
    entry=_HOST.get(machine)
    if entry is None:return
    if entry['audio']is not None:
        before=_backend_errors(entry['audio'])
        for channel in(1,2,3):
            try:entry['audio'].stop(('ot756',channel))
            except Exception as error:_host_error(machine,'stop',error)
        _backend_notice(machine,entry['audio'],before,'stop')
    entry['generations'].clear()


def host_settings(machine):
    entry=_HOST.get(machine)
    if entry is None:return {}
    return dict(entry['audio'].config if entry['audio'] is not None else entry['config'])


def set_volume(machine,value):
    if type(value)not in(int,float) or not math.isfinite(value) or not 0<=value<=1:
        raise ValueError('Host audio volume must be finite from zero through one')
    entry=_host_state(machine);entry['config']['volume']=float(value)
    output=host_output(machine)
    if output is not None:
        before=_backend_errors(output)
        output.config['volume']=float(value)
        for channel in (1,2,3):
            try:output.stop(('ot756',channel))
            except Exception as error:_host_error(machine,'volume',error)
        _backend_notice(machine,output,before,'volume')
    entry['generations'].clear()


def set_muted(machine,muted):
    if type(muted)is not bool:raise ValueError('Host audio mute must be an exact boolean')
    entry=_host_state(machine);entry['config']['enabled']=not muted
    output=host_output(machine)
    if output is not None:
        before=_backend_errors(output)
        output.config['enabled']=not muted
        for channel in (1,2,3):
            try:output.stop(('ot756',channel))
            except Exception as error:_host_error(machine,'mute',error)
        _backend_notice(machine,output,before,'mute')
    entry['generations'].clear()


class SoundChip:
    def __init__(self,machine):
        self.machine=machine;self.firmware=None
        self.last_ticks=self.last_epoch=0
        self.channels=tuple(empty_channel() for _ in range(3));self.history=[]

    def enabled(self):
        value=getattr(self.machine.profile,'virtual_sound',True)
        if type(value)is not bool:raise ValueError('virtual_sound must be an exact boolean')
        return value

    def _fail(self,reason):raise Trap(f'OT756 virtual sound: {reason}; {self.machine.context()}')

    def _owned(self,*,require_link=True):
        from .board import Board
        from .interrupts import InterruptController
        m=self.machine;b=getattr(m,'board',None)
        if (type(b)is not Board or b.machine is not m or getattr(b,'sound',None)is not self
                or type(b.interrupts)is not InterruptController):
            self._fail('foreign sound/controller lifetime')
        link=getattr(b,'external_link',None)
        if require_link:
            from .external_link import ExternalLink
            if (type(link)is not ExternalLink or link.machine is not m
                    or getattr(m.profile,'virtual_external_port',False)is not True
                    or b.interrupts.owners.get(10)!='external-link'
                    or bool(b.interrupts.causes&(1<<10))!=link.irq_asserted):
                self._fail('sound lacks its original external-bus/IRQ owner')

    def _code(self):
        m=self.machine;m.rom_library._image()
        data=m.firmware.data
        for address,size in CODE:
            if m.read(address,size)!=data[address-0x3000000:address-0x3000000+size]:
                self._fail('original sound request/upload/completion code changed')

    def _row(self,channel):
        if type(channel)is not int or channel not in (1,2,3):self._fail('channel must be1..3')
        return self.channels[channel-1]

    def _journal(self,event,channel):
        self.history.append(dict(event=event,channel=channel,generation=self._row(channel)['generation'],
                                 ticks=self.last_ticks,epoch=self.last_epoch))
        self.history=self.history[-32:]
        try:self.machine.trace('sound',event,channel=channel,policy=POLICY,ticks=self.last_ticks,epoch=self.last_epoch)
        except Exception as error:_host_error(self.machine,'trace',error)

    def _admission_clock(self):
        t=self.machine.board.timers;ticks,epoch=t.elapsed_ticks,t.epochs
        if (type(ticks)is not int or type(epoch)is not int or not 0<=epoch<=ticks
                or ticks<self.last_ticks or epoch<self.last_epoch or (epoch==0)!=(ticks==0)):
            self._fail('sound clock origin changed')
        if self.pristine():
            if not link_inactive(getattr(self.machine.board,'external_link',None)):
                self._fail('empty sound cannot adopt an origin with unfinished native sound work')
            self.last_ticks,self.last_epoch=ticks,epoch
        elif (ticks,epoch)!=(self.last_ticks,self.last_epoch):self._fail('active sound missed an existing device epoch')

    def request(self,opcode,arguments):
        self._owned();self.validate_state();self._code()
        if not self.enabled():self._fail('sound policy disabled')
        if type(opcode)is not int or type(arguments)is not list or any(type(v)is not int or not 0<=v<=65535 for v in arguments):
            self._fail('native request halfwords required')
        self._admission_clock()
        if opcode==0x44:
            if len(arguments)!=1 or arguments[0]not in(1,2,3):return 1
            self.cancel(arguments[0]);return 0
        if opcode!=0x40 or len(arguments)!=5 or arguments[0]not in(1,2,3):return 1
        channel=arguments[0];r=self._row(channel);expected=(arguments[1]<<16)|arguments[2]
        if not 0<expected<=MAX_BYTES or r['phase']in('open','playing') or self.completion_pending(channel):return 1
        generation=r['generation']+1;r.clear();r.update(empty_channel(),generation=generation,phase='open',
            expected=expected,arguments=tuple(arguments),started_ticks=self.last_ticks,started_epoch=self.last_epoch)
        self._journal('native_open',channel);return 0

    def owns_completion(self,words):
        if (type(words)is not list or len(words)!=2 or any(type(v)is not int for v in words)
                or words[0]not in(1,2,3) or words[1]not in(0,2)):return False
        r=self.channels[words[0]-1]
        return (r['phase']in('complete','closed') and r['format']is not None
                and r['expected']>0 and len(r['data'])==r['expected'] and r['reason']==words[1])

    def completion_pending(self,channel):
        link=self.machine.board.external_link
        return (any(p['kind']=='event' and p['code']==0x46 and p['words'][0]==channel for p in link.pending)
                or link.event is not None and link.event['code']==0x46 and link.event['words'][0]==channel
                or link.response_code==0x46)

    def begin_transfer(self,selector,source,count):
        self._owned();self.validate_state();self._code()
        channel=next((k for k,v in BUFFERS.items() if v-1==selector),None)
        if channel is None:self._fail('unknown sound buffer selector')
        r=self._row(channel)
        if (r['phase']!='open' or r['pending']is not None or r['staged']
                or type(count)is not int or not 0<count<=min(128,(r['expected']-len(r['data'])+1)//2)
                or type(source)is not int or source&1
                or not any(d.base<=source<source+count*2<=d.base+d.size and 'r'in d.permissions
                           for d in self.machine.memory.descriptors)):
            self._fail('sound upload lacks its bounded live request/source')
        return dict(kind='sound',source=source,count=count,cursor=0,index=selector)

    def transfer_channel(self,transfer):
        return next((k for k,v in BUFFERS.items() if v-1==transfer['index']),None)

    def _transfer_owned(self,transfer):
        self._owned()
        if type(transfer)is not dict or self.machine.board.external_link.transfer is not transfer:
            self._fail('foreign sound upload lifetime')
        try:self.validate_transfer(transfer)
        except ValueError as error:self._fail(str(error))

    def upload(self,transfer,value,width):
        self._transfer_owned(transfer)
        channel=self.transfer_channel(transfer);r=self._row(channel)
        if (type(width)is not int or width not in(2,4) or type(value)is not int or not 0<=value<1<<(8*width)
                or transfer['cursor']+width//2>transfer['count'] or r['pending']is not None):
            self._fail('sound upload exceeds its original native halfwords')
        actual=self.machine.read(transfer['source']+2*transfer['cursor'],width)
        if actual!=value.to_bytes(width,'little'):self._fail('sound bytes differ from the original native source load')
        r['staged']+=actual;transfer['cursor']+=width//2

    def sequence(self,transfer,value):
        self._transfer_owned(transfer);self._code()
        channel=self.transfer_channel(transfer);r=self._row(channel)
        if (transfer['cursor']!=transfer['count'] or len(r['staged'])!=2*transfer['count']
                or r['pending']is not None or type(value)is not int or value!=r['next_sequence']):
            self._fail('sound buffer sequence precedes complete ordered native bytes')
        r['pending']=dict(sequence=value,data=r['staged'],ticks=self.last_ticks,epoch=self.last_epoch,
                          entries=self.machine.instruction_entries,notified=False)
        r['staged']=b''

    def notify(self,transfer):
        self._transfer_owned(transfer);self._code()
        channel=self.transfer_channel(transfer);pending=self._row(channel)['pending']
        if pending is None or pending['notified']:self._fail('sound notification lacks native payload and sequence')
        pending['notified']=True;self._journal('native_chunk_commit',channel)

    def buffer_value(self,index):
        self._owned()
        channel=next((k for k,v in BUFFERS.items() if v-1==index),None)
        if channel is None:self._fail('sound buffer status selector')
        p=self._row(channel)['pending']
        return 0xFFFF if p is None else 0  # Virtual busy; FFFF is the native-only ready sentinel.

    def cancel(self,channel):
        self._owned()
        r=self._row(channel);link=self.machine.board.external_link
        # A delivered packet remains owned by the original native consumer.
        link.pending[:]=[p for p in link.pending if not(p['kind']=='event' and p['code']==0x46 and p['words'][0]==channel)]
        r.update(phase='closed',staged=b'',pending=None,due=None)
        output=host_output(self.machine)
        if output is not None:
            before=_backend_errors(output)
            try:
                output.stop(('ot756',channel))
                _backend_notice(self.machine,output,before,'stop')
            except Exception as error:_host_error(self.machine,'stop',error)
        self._journal('native_close',channel)

    def reset_native(self):
        """Declared processor-reset policy: cancel streams, retain delivered receipts."""
        self._owned();self.validate_state();self._admission_clock()
        link=self.machine.board.external_link
        if type(link.transfer)is dict and link.transfer.get('kind')=='sound':link.transfer=None
        for channel,r in enumerate(self.channels,1):
            if r['phase']in('open','playing') or r['pending']is not None:self.cancel(channel)

    def observe_epoch(self):
        self._owned(require_link=False);self.validate_state();m=self.machine;t=m.board.timers;ticks,epoch=t.elapsed_ticks,t.epochs
        if (ticks,epoch)==(self.last_ticks,self.last_epoch):return
        if self.pristine() and ticks>self.last_ticks and epoch>self.last_epoch:
            if not link_inactive(getattr(m.board,'external_link',None)):
                self._fail('empty sound cannot skip an unfinished native request')
            self.last_ticks,self.last_epoch=ticks,epoch
            return  # No request, byte, deadline or work exists to replay.
        if ticks<=self.last_ticks or epoch!=self.last_epoch+1:self._fail('sound requires each actual positive epoch')
        self.last_ticks,self.last_epoch=ticks,epoch
        if not self.enabled():return
        link=getattr(m.board,'external_link',None)
        if link is None:return
        for channel,r in enumerate(self.channels,1):
            p=r['pending']
            if (p is not None and p['notified'] and ticks>p['ticks'] and epoch>p['epoch']
                    and m.instruction_entries>p['entries']):
                remaining=r['expected']-len(r['data']);r['data']+=p['data'][:remaining]
                r['pending']=None;r['next_sequence']=(r['next_sequence']+1)&0xFFFF;r['chunks']+=1
                link.irq_asserted=True;m.board.interrupts.set_source(10,True,owner='external-link')
                self._journal('buffer_consumed',channel)
                if len(r['data'])==r['expected']:
                    try:
                        audio=decode(r['data']);r.update(format=audio.format,duration_us=audio.duration_us,reason=0)
                    except Exception as error:
                        r.update(format='unsupported',duration_us=0,reason=2)
                        _host_error(m,'decode',error)
                    r.update(phase='playing',started_ticks=ticks,started_epoch=epoch,
                             due=ticks+max(1,(r['duration_us']*RATE+999999)//1_000_000))
            if r['phase']=='playing' and ticks>=r['due'] and len(link.pending)<8:
                link._schedule('event',0x46,(channel,r['reason']));r.update(phase='complete',due=None)
                self._journal('completion_enqueued',channel)
        self.service_host()

    def service_host(self):
        """Only normal execution resumes host presentation; load itself is silent."""
        for channel,r in enumerate(self.channels,1):
            if r['phase']!='playing' or r['format']=='unsupported':continue
            try:
                entry=_host_state(self.machine)
                if entry['generations'].get(channel)==r['generation']:continue
                output=host_output(self.machine,create=True)
                audio=decode(r['data']);pcm,rate=render(audio,output.sample_rate)
                skip=max(0,(self.last_ticks-r['started_ticks'])*rate//RATE)*2
                prior_errors=output.counts['errors']
                if pcm[skip:]:output.firmware_pcm_clip(pcm[skip:],rate,channel=('ot756',channel),transition_ms=8)
                if output.counts['errors']>prior_errors and output.errors:
                    _host_error(self.machine,'output',output.errors[-1]['reason'])
                entry['generations'][channel]=r['generation']
            except Exception as error:
                entry=_HOST.get(self.machine)
                if entry is not None:
                    entry['generations'][channel]=r['generation']
                _host_error(self.machine,'render',error)
        output=host_output(self.machine)
        if output is not None:
            before=_backend_errors(output)
            try:
                output.service()
                _backend_notice(self.machine,output,before,'service')
            except Exception as error:_host_error(self.machine,'service',error)

    def pristine(self):
        return self.channels==tuple(empty_channel() for _ in range(3)) and self.history==[]

    def adopt_empty_origin(self,ticks,epoch):
        if not self.pristine() or type(ticks)is not int or type(epoch)is not int or not 0<=epoch<=ticks:
            raise ValueError('Only pristine sound may adopt a restored clock origin')
        self.last_ticks,self.last_epoch=ticks,epoch

    def validate_state(self):
        if (set(vars(self))!=FIELDS or type(self.last_ticks)is not int or type(self.last_epoch)is not int
                or not 0<=self.last_epoch<=self.last_ticks or (self.last_epoch==0)!=(self.last_ticks==0)
                or type(self.channels)is not tuple or len(self.channels)!=3
                or len({id(r) for r in self.channels})!=3 or type(self.history)is not list or len(self.history)>32):
            raise ValueError('Invalid OT756 sound structure')
        for channel,r in enumerate(self.channels,1):
            if (type(r)is not dict or set(r)!=CHANNEL_FIELDS or type(r['phase'])is not str
                    or r['phase']not in('idle','open','playing','complete','closed')
                    or any(type(r[k])is not int or r[k]<0 for k in('generation','expected','next_sequence','duration_us',
                            'reason','started_ticks','started_epoch','chunks'))
                    or not 0<=r['next_sequence']<=65535 or r['expected']>MAX_BYTES
                    or r['duration_us']>60_000_000 or r['reason']not in(0,2)
                    or type(r['data'])is not bytes or type(r['staged'])is not bytes
                    or len(r['data'])>r['expected'] or len(r['staged'])>256
                    or type(r['arguments'])is not tuple or len(r['arguments'])not in(0,5)
                    or any(type(v)is not int or not 0<=v<=65535 for v in r['arguments'])
                    or r['format']is not None and(type(r['format'])is not str
                        or r['format']not in('Standard MIDI','WAVE PCM','OT IAL','OT SEQ','unsupported'))
                    or r['started_ticks']>self.last_ticks or r['started_epoch']>self.last_epoch
                    or r['started_epoch']>r['started_ticks']
                    or r['due']is not None and(type(r['due'])is not int
                        or r['due']!=r['started_ticks']+max(1,(r['duration_us']*RATE+999999)//1_000_000))
                    or (r['phase']=='playing')!=(r['due']is not None)
                    or r['phase']=='open' and len(r['data'])==r['expected']
                    or r['phase']in('playing','complete') and(len(r['data'])!=r['expected'] or r['format']is None)
                    or r['phase']in('open','playing','complete') and(not r['expected'] or not r['generation'] or len(r['arguments'])!=5)
                    or r['arguments'] and(r['arguments'][0]!=channel or (r['arguments'][1]<<16)|r['arguments'][2]!=r['expected'])
                    or r['next_sequence']!=r['chunks']&0xFFFF
                    or (r['chunks']==0)!=(len(r['data'])==0)
                    or r['chunks'] and not 2*r['chunks']-1<=len(r['data'])<=256*r['chunks']
                    or len(r['data'])+len(r['staged'])>r['expected']+1
                    or r['staged'] and(r['phase']!='open' or r['pending']is not None)):
                raise ValueError('Invalid OT756 sound channel')
            p=r['pending']
            if p is not None and(type(p)is not dict or set(p)!=PENDING_FIELDS
                    or any(type(p[k])is not int or p[k]<0 for k in('sequence','ticks','epoch','entries'))
                    or type(p['notified'])is not bool or type(p['data'])is not bytes or not 0<len(p['data'])<=256 or len(p['data'])&1
                    or p['sequence']!=r['next_sequence'] or p['ticks']>self.last_ticks or p['epoch']>self.last_epoch
                    or p['epoch']>p['ticks']
                    or len(r['data'])+len(p['data'])>r['expected']+1 or r['phase']!='open'):
                raise ValueError('Invalid OT756 sound pending buffer')
        pending=[r['pending'] for r in self.channels if r['pending']is not None]
        if len({id(p) for p in pending})!=len(pending) or len({id(r) for r in self.history})!=len(self.history):
            raise ValueError('Aliased OT756 sound records')
        for r in self.channels:
            if r['phase']=='idle' and r!=empty_channel():raise ValueError('Nonempty idle OT756 sound channel')
            if r['format']is None and (r['duration_us'] or r['reason']):
                raise ValueError('Undecoded OT756 sound cannot carry a result')
        previous=None
        for row in self.history:
            if (type(row)is not dict or set(row)!={'event','channel','generation','ticks','epoch'}
                    or type(row['event'])is not str
                    or row['event']not in('native_open','native_close','native_chunk_commit','buffer_consumed','completion_enqueued')
                    or any(type(row[k])is not int or row[k]<0 for k in('channel','generation','ticks','epoch'))
                    or row['channel']not in(1,2,3) or row['ticks']>self.last_ticks or row['epoch']>self.last_epoch
                    or row['epoch']>row['ticks'] or row['generation']>self.channels[row['channel']-1]['generation']
                    or previous is not None and(row['ticks']<previous['ticks'] or row['epoch']<previous['epoch'])):
                raise ValueError('Invalid OT756 sound history')
            previous=row
        if not self.enabled() and not self.pristine():raise ValueError('Disabled sound cannot retain a native request')

    def validate_transfer(self,transfer):
        """Pure join to the existing indexed bus; never reread expired source RAM."""
        selected=None
        if type(transfer)is dict and transfer.get('kind')=='sound':
            if (set(transfer)!={'kind','source','count','cursor','index'}
                    or any(type(transfer[k])is not int for k in('source','count','cursor','index'))
                    or not 0<transfer['count']<=128 or not 0<=transfer['cursor']<=transfer['count']
                    or not 0<=transfer['source']<=0xFFFFFFFF-2*transfer['count'] or transfer['source']&1):
                raise ValueError('Invalid OT756 sound bus transfer')
            selected=self.transfer_channel(transfer)
            if selected is None:raise ValueError('Unknown OT756 sound buffer')
        for channel,r in enumerate(self.channels,1):
            p=r['pending']
            if selected==channel:
                if (r['phase']!='open' or len(r['data'])+2*transfer['count']>r['expected']+1):
                    raise ValueError('Sound bus lacks its bounded open request')
                if p is None:
                    if len(r['staged'])!=2*transfer['cursor']:raise ValueError('Sound stream cursor differs from native bytes')
                elif (p['notified'] or transfer['cursor']!=transfer['count']
                        or len(p['data'])!=2*transfer['count'] or r['staged']):
                    raise ValueError('Unpublished sound buffer lost its native transfer')
            elif r['staged'] or p is not None and not p['notified']:
                raise ValueError('Sound bytes lack their original bus owner')

    def validate_archive_payloads(self):
        """Semantic data proof only at archive boundaries, without presentation."""
        self.validate_state()
        for r in self.channels:
            if r['format']is None:continue
            if not r['expected'] or len(r['data'])!=r['expected']:
                raise ValueError('Saved decoded sound lacks its complete native payload')
            try:
                audio=decode(r['data']);expected=(audio.format,audio.duration_us,0)
            except Exception:expected=('unsupported',0,2)
            if (r['format'],r['duration_us'],r['reason'])!=expected:
                raise ValueError('Saved sound payload differs from its decoded format/time/result')

    def summary(self):
        entry=_HOST.get(self.machine)
        def described(value):
            if type(value)is bytes:return dict(bytes=len(value),sha256=sha256(value).hexdigest())
            if type(value)is dict:return {k:described(v) for k,v in value.items()}
            if type(value)in(tuple,list):return [described(v) for v in value]
            return value
        return dict(policy=POLICY,enabled=self.enabled(),last_ticks=self.last_ticks,last_epoch=self.last_epoch,
                    channels=[described(r) for r in self.channels],history=deepcopy(self.history),
                    errors=list(entry['errors']) if entry is not None else [],
                    rendering='best-effort generic voices; physical chip/timbres and unknown codecs not established')
