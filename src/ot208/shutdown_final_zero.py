"""One observed resource99 final queued zero; no physical readback or result."""
from copy import deepcopy
from hashlib import sha256
import json,struct
from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_shutdown_wt_stop import matches
from .analog_shutdown_queued_zero import AnalogShutdownQueuedZero

PORT,STORE_PC,FRAME_SP=0x80500208,0x080D8EAA,0x40005C14


def digest(value):return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def guard(ok,why):
    if not ok:raise Trap('Unsupported OT208 resource99 final zero: '+why)


def checked_publication(source,word,request):
    guard(type(request)is dict and set(request)=={'address','width','value','pc','proof'}
        and matches(request,dict(address=PORT,width=2,value=0,pc=STORE_PC)),
        'only this actual queued H16 zero is supported')
    p=request['proof'];hashes={'source_analog_sha256','low2_history_sha256','source_low2_output_sha256',
        'stop_request_sha256','off_history_sha256','afe_history_sha256','native_frame_sha256'}
    guard(type(p)is dict and set(p)==hashes|{'program_serial','resource_id','device_tick','kernel_clock',
        'native_queue_before','native_queue_after'}and matches(p,dict(resource_id=0x99))
        and type(p.get('program_serial'))is int and p['program_serial']>=5
        and all(type(p.get(k))is str and len(p[k])==64 and all(c in '0123456789abcdef'for c in p[k])for k in hashes)
        and all(type(p.get(k))is int and p[k]>=0 for k in('device_tick','kernel_clock')),
        'actual resource99 request/source/clock identities are incomplete')
    guard(type(source)is dict and 'captured_shutdown_audio_final_zero'not in source
        and matches(source,dict(authored_configuration_word=28,mcu_shutdown_audio_low2_clears=1))
        and type(word)is int and word==28
        and source.get('partial_control_word')==dict(representative=28,known_mask=31,unknown_mask=0xFFE0)
        and type(source.get('captured_shutdown_audio_low2'))is dict
        and matches(source['captured_shutdown_audio_low2'].get('proof'),
            dict(program_serial=p['program_serial'],resource_id=0x99))
        and p['source_analog_sha256']==digest(source)
        and p['source_low2_output_sha256']==digest(source['captured_shutdown_audio_low2']),
        'the new zero lacks its actual prior resource99 partial output')
    before,after=p['native_queue_before'],p['native_queue_after']
    ff=source.get('captured_shutdown_audio_ff')
    ff_proof=ff.get('proof') if type(ff)is dict else None
    ff_queue=ff_proof.get('native_register_queue_after') if type(ff_proof)is dict else None
    guard(type(before)is list and type(after)is list and len(before)==len(after)==10
        and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in before+after)
        and before==ff_queue and before[0]==before[1]<0xFFFFFFFF,
        'the genuine drained native stop queue baseline changed')
    expected=before[:];expected[:2]=[before[0]+1,before[0]+1]
    slot=2+2*(before[0]&3)
    expected[slot:slot+2]=[PORT,0]
    guard(after==expected,'exactly one subsequent native enqueue/dequeue is required')
    return deepcopy(request)


def retained_low2_view(analog,word,receipt):
    if receipt is None:return analog,word
    guard(type(receipt)is dict and set(receipt)=={'source_analog','captured_output'},
        'historical partial output requires its independent accepted later zero')
    source,output=receipt['source_analog'],receipt['captured_output'];checked_publication(source,28,output)
    expected=deepcopy(source);expected.update(authored_configuration_word=0,mcu_shutdown_audio_final_zero_requests=1,
        captured_shutdown_audio_final_zero=output,partial_control_word=dict(representative=0,known_mask=31,unknown_mask=0xFFE0))
    guard(analog==expected and type(word)is int and word==0,'later zero changed older data or unknown lanes')
    return deepcopy(source),28


class AnalogShutdownFinalZero:
    _ordinary=AnalogShutdownQueuedZero._ordinary

    def __init__(self,image,*,memory_read,registers,stop_snapshot,off_snapshot,low2_snapshot,
                 analog_power_snapshot,afe_start_snapshot,stop_register_queue,authored_power_word,
                 record_output,device_clock,enabled=False):
        if type(enabled)is not bool:raise ValueError('Resource99 final zero enable must be boolean')
        self._image=bytes(image)
        if len(self._image)!=0x400000 or sha256(self._image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Resource99 final zero requires the external unlocked image')
        callbacks=(memory_read,registers,stop_snapshot,off_snapshot,low2_snapshot,
            analog_power_snapshot,afe_start_snapshot,stop_register_queue,authored_power_word,record_output,device_clock)
        if any(not callable(fn)for fn in callbacks):raise ValueError('Resource99 final zero requires actual owner callbacks')
        self._read,self._regs,self._stop,self._off,self._low2,self._analog,self._afe,self._queue,self._word,self._record,self._clock=callbacks
        self.enabled=enabled;self._request=self._sources=self._frame=self._entry=None

    @property
    def sequence_pending(self):return False

    def read_override(self,*args,**kwargs):return None

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.enabled or address!=PORT or self._request is not None:return False
        stop,low2=self._stop(),self._low2()
        serial=stop.get('cycle_serial')
        if not(matches(stop,dict(resource_id=0x99,native_state2_observed=True))
            and matches(low2,dict(program_serial=serial,resource_id=0x99,completed=True))):return False
        player=stop['request']['address']-1
        cursor=stop['native_shutdown_dequeue']['cursor']
        guard(all(type(v)is int for v in(address,width,value,pc,sp))
            and(address,width,value,pc,sp)==(PORT,2,0,STORE_PC,FRAME_SP)
            and all(type(self._regs(n))is int and self._regs(n)==v for n,v in
                ((0,0),(1,PORT),(2,0),(3,FRAME_SP),(4,0x45B24),(5,0x45B64),(6,0),(7,0),
                 (12,0x080D9651),(13,FRAME_SP),(14,0x080D9785),(15,STORE_PC))),
            'only the actual native resource99 final-zero store/caller is supported')
        for a,n in((0x080D8E20,0x104),(0x080D9650,0x164),(0x08184290,0x90)):
            guard(self._ordinary(a,n)==self._image[a-0x08000000:a-0x08000000+n],'native queue/output code changed')
        for dest,source,n in((0x40003200,0x0827F790,0xE4),(0x40004A2C,0x08280FBC,0xC)):
            guard(self._ordinary(dest,n)==self._image[source-0x08000000:source-0x08000000+n],
                'copied dispatch code changed')
        guard(self._ordinary(0x96A38,8)==bytes.fromhex('0000000000010000')and self._ordinary(0x712C6,4)==bytes(4)
            and self._ordinary(player,2)==b'\x02\0'
            and self._ordinary(0x45B74,8)==bytes.fromhex('0000000001000000')
            and self._ordinary(0x45BAC,16)==struct.pack('<4I',0,0,cursor,cursor)
            and self._ordinary(FRAME_SP+0x10,24)==struct.pack('<6I',PORT,0,0x45BAC,1,0x580002A4,0x080D9785)
            and self._ordinary(FRAME_SP+0x44,4)==struct.pack('<I',0x40003255),
            'native final shutdown queue, state2, flags or copied caller frame changed')
        sources=deepcopy(dict(stop=stop,off=self._off(),low2=low2,analog=self._analog(),afe=self._afe()))
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        guard(matches(stop,common|dict(phase='native-feeling-off-stop',program_serial=serial,issued_notifications=7,
                completed_native_tick_events=7,event_stage=7,invalidating_stop_write=None))
            and matches(sources['off'],common|dict(cycle_serial=serial,completed=True,known_mask=3,unknown_mask=0xFFFC,
                stop_request_sha256=digest(stop.get('request'))))
            and matches(low2,common|dict(known_mask=31,unknown_mask=0xFFE0,representative=28,
                board_store_validated=True,global_store_observed=True))
            and sources['analog'].get('captured_shutdown_audio_low2')==low2.get('captured_partial_output')
            and matches(sources['afe'],common|dict(pending_engine_request=True)),
            'the separate resource99 stop/clear/partial/AFE records changed')
        queue=self._queue();guard(type(queue)is bytes and len(queue)==40,'actual stop-time queue baseline missing')
        tick=self._clock();guard(type(tick)is int and tick>=stop['request']['commit_device_tick'],'clock predates actual native stop')
        frame=self._ordinary(FRAME_SP,0x48)
        p=dict(program_serial=serial,resource_id=0x99,source_analog_sha256=digest(sources['analog']),
            low2_history_sha256=digest(low2),source_low2_output_sha256=digest(sources['analog']['captured_shutdown_audio_low2']),
            stop_request_sha256=digest(stop['request']),off_history_sha256=digest(sources['off']),
            afe_history_sha256=digest(sources['afe']),native_frame_sha256=sha256(frame).hexdigest(),
            native_queue_before=list(struct.unpack('<10I',queue)),
            native_queue_after=list(struct.unpack('<10I',self._ordinary(0x45B7C,40))),device_tick=tick,
            kernel_clock=int.from_bytes(self._ordinary(0x40005ED8,4),'little'))
        request=dict(address=PORT,width=2,value=0,pc=STORE_PC,proof=p)
        checked_publication(sources['analog'],self._word(),request)
        self._record(request=deepcopy(request))
        expected=deepcopy(sources['analog']);expected.update(authored_configuration_word=0,
            mcu_shutdown_audio_final_zero_requests=1,captured_shutdown_audio_final_zero=request,
            partial_control_word=dict(representative=0,known_mask=31,unknown_mask=0xFFE0))
        guard(self._analog()==expected and self._word()==0,'actual zero publication changed prior data or uncertainty')
        self._request,self._sources,self._frame,self._entry=deepcopy(request),deepcopy(sources),frame,tuple(self._regs(n)for n in range(16))
        return True

    def validate_state(self):
        def check(ok,why):
            if not ok:raise ValueError('Invalid resource99 final zero: '+why)
        check(type(self.enabled)is bool,'untyped policy')
        if self._request is None:
            check(self._sources is self._frame is self._entry is None
                and self._analog().get('captured_shutdown_audio_final_zero')is None,
                'unissued owner has output history')
            return
        check(self.enabled and type(self._sources)is dict
            and set(self._sources)=={'stop','off','low2','analog','afe'}
            and type(self._frame)is bytes and len(self._frame)==0x48
            and type(self._entry)is tuple and len(self._entry)==16
            and all(type(v)is int for v in self._entry),'missing actual output source/frame')
        s=self._sources;p=self._request.get('proof',{})
        try:checked_publication(s['analog'],28,self._request)
        except Trap as error:raise ValueError(str(error))from error
        check(p.get('native_frame_sha256')==sha256(self._frame).hexdigest()
            and p.get('stop_request_sha256')==digest(s['stop'].get('request'))
            and p.get('low2_history_sha256')==digest(s['low2'])
            and p.get('off_history_sha256')==digest(s['off'])and p.get('afe_history_sha256')==digest(s['afe']),
            'stored source/request/frame identities changed')
        expected=deepcopy(s['analog']);expected.update(authored_configuration_word=0,
            mcu_shutdown_audio_final_zero_requests=1,captured_shutdown_audio_final_zero=self._request,
            partial_control_word=dict(representative=0,known_mask=31,unknown_mask=0xFFE0))
        check(self._analog()==expected and type(self._word())is int and self._word()==0,
            'current authority changed beyond this one actual native output')

    def historical_low2_authority(self):
        if self._request is None:return None
        self.validate_state()
        return dict(source_analog=deepcopy(self._sources['analog']),captured_output=deepcopy(self._request))

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False,
            policy='CPU OUTPUT ONLY: one actual resource99 final queued zero; upper11 remain UNKNOWN',
            program_serial=self._stop()['cycle_serial'],resource_id=0x99,mcu_final_zero_requests=int(self._request is not None),
            captured_request=deepcopy(self._request),representative=0 if self._request else None,
            known_mask=31 if self._request else 0,unknown_mask=0xFFE0 if self._request else 0xFFFF)
