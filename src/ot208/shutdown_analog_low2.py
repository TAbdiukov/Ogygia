"""Resource99 native analog low2 clear; every reserved upper lane stays unknown."""
from copy import deepcopy
from hashlib import sha256
import struct
from phoneemu.errors import Trap
from .opaque_analog_audio_power_low2_clear import (
    OpaqueAnalogAudioPowerLow2Clear,ADDRESS,READ_PC,STORE_PC,FRAME_SP,PATH,_digest,_guard)
from .virtual_shutdown_wt_stop import matches
from .variant import UNLOCKED_IMAGE_SHA256


def checked_publication(analog,word,request):
    _guard(type(request)is dict and set(request)=={'address','width','value','pc','proof'}
        and matches(request,dict(address=ADDRESS,width=2,value=28,pc=STORE_PC)),
        'authority requires this exact resource99 same-word native low2 clear')
    p=request['proof'];hashes={'stop_request_sha256','nonzero_read_sha256','source_analog_sha256',
        'shutdown_ff_sha256','native_frame_sha256','native_queue_sha256'}
    ff=analog.get('captured_shutdown_audio_ff') if type(analog)is dict else None
    program=ff.get('proof') if type(ff)is dict else None
    _guard(type(p)is dict and set(p)==hashes|{'program_serial','resource_id'}
        and type(p.get('program_serial'))is int and p['program_serial']>=5
        and matches(program,dict(program_serial=p['program_serial'],resource_id=0x99))
        and matches(p,dict(resource_id=0x99))
        and all(type(p.get(k))is str and len(p[k])==64
            and all(c in '0123456789abcdef'for c in p[k])for k in hashes),
        'authority requires typed actual source/request/frame identities')
    _guard(type(analog)is dict and 'captured_shutdown_audio_low2'not in analog
        and matches(analog,dict(authored_configuration_word=255,mcu_shutdown_audio_ff_requests=1))
        and type(word)is int and word==255
        and analog.get('partial_control_word')==dict(representative=31,known_mask=31,unknown_mask=0xFFE0)
        and type(analog.get('captured_shutdown_audio_ff'))is dict
        and p['source_analog_sha256']==_digest(analog)
        and p['shutdown_ff_sha256']==_digest(analog['captured_shutdown_audio_ff']),
        'authority cannot replace an unknown bus or fabricate a Wood output/earlier FF history')
    return deepcopy(request)


def retained_ff_view(analog,word,receipt):
    """Validate one later MCU partial output before deriving an old FF view."""
    if receipt is None:return analog,word
    _guard(type(receipt)is dict and set(receipt)in({'source_analog','captured_output'},
        {'source_analog','captured_output','successor_zero'}),
        'past FF source requires its separate actual later partial publication')
    if 'successor_zero'in receipt:
        from .shutdown_final_zero import retained_low2_view
        analog,word=retained_low2_view(analog,word,receipt['successor_zero'])
    source,output=receipt['source_analog'],receipt['captured_output']
    checked_publication(source,255,output)
    expected=deepcopy(source);expected.update(authored_configuration_word=28,
        mcu_shutdown_audio_low2_clears=1,captured_shutdown_audio_low2=output,
        partial_control_word=dict(representative=28,known_mask=31,unknown_mask=0xFFE0))
    _guard(analog==expected and type(word)is int and word==28,
        'later partial output changed old records or promoted unknown reserved lanes')
    return deepcopy(source),255


class OpaqueShutdownAnalogLow2Clear(OpaqueAnalogAudioPowerLow2Clear):
    def __init__(self,image,*,memory_read,registers,analog_power_snapshot,authored_power_word,
                 first_read_snapshot,afe_start_snapshot,shutdown_stop_snapshot,shutdown_off_snapshot,
                 shutdown_power_snapshot,stop_register_queue,record_partial,enabled=False):
        callbacks=(shutdown_off_snapshot,shutdown_power_snapshot,stop_register_queue,record_partial)
        if any(not callable(fn)for fn in callbacks):raise ValueError('Resource99 low2 requires its actual independent receipts')
        self._off,self._power,self._queue,self._publisher=callbacks
        self._publication=None
        self._zero_successor=None
        self._final_afe=None
        super().__init__(image,memory_read=memory_read,registers=registers,
            analog_power_snapshot=analog_power_snapshot,authored_power_word=authored_power_word,
            first_read_snapshot=first_read_snapshot,afe_start_snapshot=afe_start_snapshot,
            wt_stop_snapshot=shutdown_stop_snapshot,record_partial_clear=self._publish,enabled=enabled)

    def configure_native_zero_successor(self,callback):
        if not callable(callback)or self._zero_successor is not None:
            raise ValueError('Resource99 low2 requires one distinct actual later zero')
        self._zero_successor=callback

    def configure_final_afe_successor(self,callback):
        if not callable(callback)or self._final_afe is not None:raise ValueError('Final AFE successor must be independently bound once')
        self._final_afe=callback

    def _context(self):
        stop=self._wt();cursor=stop['native_shutdown_dequeue']['cursor'];slot=stop['shutdown_slot']
        player=stop['request']['address']-1
        ff_queue=self._power()['captured_request']['proof']['native_register_queue_after']
        _guard(self._ordinary(0x45BAC,16)==struct.pack('<4I',0,0,cursor,cursor)
            and self._ordinary(slot,8)==struct.pack('<2I',0x080D97F5,0)
            and self._ordinary(0x45B74,8)==bytes.fromhex('0000000001000000')
            and self._ordinary(player,2)==b'\x02\0'and self._ordinary(0x6B63C,2)==b'\x04\x04'
            and self._queue()==struct.pack('<10I',*ff_queue)
            and self._ordinary(0x45B7C,40)==self._queue(),
            'resource99 consumed native callback, ring, flags or retained register queue changed')
        _guard(all(self._u32(FRAME_SP+o)==v for o,v in((0x20,0x45B74),(0x34,0x080E9673),
            (0x54,0x081D79E1),(0x5C,0x08101AE3))), 'actual L1AUDIO configuration/caller frame changed')

    def _metadata(self):
        analog,first,afe,stop,off,ff=(fn()for fn in(self._analog,self._first,self._afe,self._wt,self._off,self._power))
        if self._final_afe is not None:
            from .shutdown_final_cleanup import retained_afe_view
            afe,_=retained_afe_view(afe,afe.get('shared_operation_bus_word'),self._final_afe())
        word=self._word()
        if self._zero_successor is not None:
            from .shutdown_final_zero import retained_low2_view
            analog,word=retained_low2_view(analog,word,self._zero_successor())
        source=self._source_analog if self._source_analog is not None else analog
        serial=stop.get('cycle_serial')
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        _guard(type(serial)is int and serial>=5
            and matches(first,common|dict(scope=f'actual-native-feeling-off-stop{serial}',program_serial=serial,resource_id=0x99,
                issued=True,completed=True,known_mask=31,unknown_mask=0xFFE0))
            and matches(stop,common|dict(program_serial=serial,resource_id=0x99,
                issued_notifications=7,completed_native_tick_events=7,event_stage=7,native_state2_observed=True,
                invalidating_stop_write=None))
            and matches(off,common|dict(cycle_serial=serial,completed=True,known_mask=3,unknown_mask=0xFFFC,
                stop_request_sha256=_digest(stop.get('request'))))
            and matches(ff,common|dict(mcu_shutdown_audio_ff_requests=1,known_mask=31,unknown_mask=0xFFE0))
            and matches(afe,common|dict(mcu_start_requests=1,pending_engine_request=True,shared_operation_bus_word=1))
            and source.get('captured_shutdown_audio_ff')==ff.get('captured_request'),
            'actual completed resource99 nonzero/stop/clear/FF/AFE receipts changed')
        expected=deepcopy(source)
        if self._global_store:
            expected.update(authored_configuration_word=28,mcu_shutdown_audio_low2_clears=1,
                captured_shutdown_audio_low2=self._publication,
                partial_control_word=dict(representative=28,known_mask=31,unknown_mask=0xFFE0))
        _guard(analog==expected and type(word)is int and word==(28 if self._global_store else 255)
            and source.get('partial_control_word')==dict(representative=31,known_mask=31,unknown_mask=0xFFE0),
            'same-word publication changed earlier records, controls or reserved uncertainty')
        _guard(self._fixed_parents is None or self._fixed_parents==_digest((first,afe,stop)),
            'the completed nonzero/native stop histories changed during confinement')
        return _digest((analog,first,afe,stop,off,ff))

    def read_override(self,*args,**kwargs):
        result=super().read_override(*args,**kwargs)
        if result is not None:
            self._publication=dict(address=ADDRESS,width=2,value=28,pc=STORE_PC,proof=dict(
                program_serial=self._wt()['cycle_serial'],resource_id=0x99,stop_request_sha256=_digest(self._wt()['request']),
                nonzero_read_sha256=_digest(self._first()),source_analog_sha256=_digest(self._source_analog),
                shutdown_ff_sha256=_digest(self._source_analog['captured_shutdown_audio_ff']),
                native_frame_sha256=sha256(self._frame).hexdigest(),native_queue_sha256=_digest(list(struct.unpack('<10I',self._queue())))))
        return result

    def _publish(self,*,value,pc):
        _guard(type(value)is int and value==28 and type(pc)is int and pc==STORE_PC
            and self._publication is not None,'only the actual same-word native output may publish')
        self._publisher(request=deepcopy(self._publication))

    def historical_ff_authority(self):
        if not self._completed:return None
        self.validate_state()
        result=dict(source_analog=deepcopy(self._source_analog),captured_output=deepcopy(self._publication))
        later=self._zero_successor()if self._zero_successor is not None else None
        if later is not None:result['successor_zero']=later
        return result

    def validate_state(self):
        if not all(type(v)is bool for v in(self.enabled,self._issued,self._completed,self._board_store,self._global_store)):
            raise ValueError('Resource99 low2 archive has untyped history flags')
        if not self._issued:
            if (self._completed or self._board_store or self._global_store
                    or any(v is not None for v in(self._publication,self._source_analog,self._step,
                        self._entry,self._frame,self._parents,self._last_pc,self._fixed_parents))):
                raise ValueError('Unissued resource99 low2 owner contains publication history')
            return
        if not(self.enabled and self._completed and self._step is None and self._board_store and self._global_store
            and type(self._entry)is tuple and len(self._entry)==15
            and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in self._entry)
            and type(self._publication)is dict and type(self._publication.get('proof'))is dict
            and type(self._frame)is bytes and len(self._frame)==0x60
            and self._publication['proof'].get('native_frame_sha256')==sha256(self._frame).hexdigest()
            and self._last_pc==PATH[-1]):
            raise ValueError('Resource99 low2 archive requires completed native dual-store/clobber proof')
        try:
            checked_publication(self._source_analog,255,self._publication)
            if self._parents!=self._metadata():raise ValueError('Resource99 low2 source/publication identity changed')
        except Trap as error:raise ValueError('Invalid resource99 partial source: '+str(error))from error

    def snapshot(self):
        result=super().snapshot();result.update(program_serial=self._wt()['cycle_serial'],resource_id=0x99,
            policy='CPU OUTPUT CONFINEMENT: resource99 native low2 clear; upper11 remain unknown',
            captured_partial_output=deepcopy(self._publication)if self._global_store else None)
        return result
