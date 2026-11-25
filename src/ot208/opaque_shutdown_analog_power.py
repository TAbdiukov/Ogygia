"""Resource99 known-nonzero analog control confinement; no power result."""
import struct
from phoneemu.errors import Trap
from .opaque_analog_audio_power_read import OpaqueAnalogAudioPowerRead,ADDRESS,FRAME_SP,_digest,_guard
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_shutdown_wt_stop import checked_retirement,matches


class OpaqueShutdownAnalogPowerRead(OpaqueAnalogAudioPowerRead):
    def __init__(self,image,*,memory_read,registers,analog_power_snapshot,authored_power_word,
                 afe_start_snapshot,shutdown_stop_snapshot,shutdown_off_snapshot,
                 shutdown_power_snapshot,retirement_receipt,stop_register_queue,enabled=False):
        callbacks=(shutdown_off_snapshot,shutdown_power_snapshot,retirement_receipt,stop_register_queue)
        if any(not callable(callback)for callback in callbacks):
            raise ValueError('Shutdown analog proof requires the separate actual resource99 stop/FF/clear receipts')
        super().__init__(image,memory_read=memory_read,registers=registers,
            analog_power_snapshot=analog_power_snapshot,authored_power_word=authored_power_word,
            afe_start_snapshot=afe_start_snapshot,wt_stop_snapshot=shutdown_stop_snapshot,enabled=enabled)
        self._off,self._power,self._retirement,self._queue=callbacks
        self._low2_successor=None
        self._final_afe=None

    def configure_final_afe_successor(self,callback):
        if not callable(callback)or self._final_afe is not None:raise ValueError('Final AFE successor must be independently bound once')
        self._final_afe=callback

    def configure_native_low2_successor(self,callback):
        if not callable(callback)or self._low2_successor is not None:
            raise ValueError('Shutdown nonzero proof requires one actual later low2 owner')
        self._low2_successor=callback

    def _context(self):
        stop=self._wt();request=stop.get('request');cursor=stop.get('am_cursor_before');slot=stop.get('shutdown_slot')
        serial=stop.get('cycle_serial')
        player=checked_retirement(self._retirement())['request']['address']-1
        _guard(type(cursor)is int and 0<=cursor<0xFFFFFFFF and slot==0x45BAC+16+8*(cursor&7)
            and matches(request,dict(cycle_serial=serial,frame_sp=0x27FF4,am_cursor_before=cursor,shutdown_slot=slot))
            and matches(stop.get('native_shutdown_dequeue'),dict(cycle_serial=serial,cursor=cursor+1))
            and self._ordinary(0x45BAC,16)==struct.pack('<4I',0,0,cursor+1,cursor+1)
            and self._ordinary(slot,8)==struct.pack('<2I',0x080D97F5,0)
            and self._ordinary(0x45B74,8)==bytes.fromhex('0000000001000000')
            and self._ordinary(player,2)==b'\x02\0'and self._ordinary(0x6B63C,2)==b'\x04\x04',
            'resource99 actual consumed shutdown callback, native state2 or flag/ring history changed')
        queue=self._queue()
        ff_queue=self._power()['captured_request']['proof']['native_register_queue_after']
        _guard(type(queue)is bytes and queue==struct.pack('<10I',*ff_queue)
            and self._ordinary(0x45B7C,40)==queue,
            'resource99 drained register queue differs from its observed pre-stop baseline')
        _guard(self._ordinary(FRAME_SP+0x18,16)==struct.pack('<4I',0x45BAC,1,0x580002A4,0x080D9785)
            and self._u32(FRAME_SP+0x44)==0x40003255,
            'actual manager/copied-frame caller changed')

    def _metadata(self):
        stop,off,ff,analog,afe=(callback()for callback in(self._wt,self._off,self._power,self._analog,self._afe))
        if self._final_afe is not None:
            from .shutdown_final_cleanup import retained_afe_view
            afe,_=retained_afe_view(afe,afe.get('shared_operation_bus_word'),self._final_afe())
        word=self._word()
        if self._low2_successor is not None:
            from .shutdown_analog_low2 import retained_ff_view
            analog,word=retained_ff_view(analog,word,self._low2_successor())
        receipt=checked_retirement(self._retirement())
        serial=receipt['request']['cycle_serial']
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        _guard(matches(stop,common|dict(cycle_serial=serial,program_serial=serial,resource_id=0x99,
                phase='native-feeling-off-stop',recorded_native_stop_requests=1,issued_notifications=7,
                completed_native_tick_events=7,event_stage=7,native_state2_observed=True,
                invalidating_stop_write=None,next_deadline=None))
            and receipt['request']==stop.get('request')
            and matches(off,common|dict(cycle_serial=serial,issued=True,completed=True,
                board_store_validated=True,global_store_observed=True,representative=0,
                known_mask=3,unknown_mask=0xFFFC,stop_request_sha256=_digest(stop.get('request')))),
            'new resource99 finite stop or native same-word clear is incomplete or changed')
        request=ff.get('captured_request');proof=request.get('proof')if type(request)is dict else None
        _guard(matches(ff,common|dict(mcu_shutdown_audio_ff_requests=1,representative=31,
                known_mask=31,unknown_mask=0xFFE0))
            and matches(request,dict(address=ADDRESS,width=2,value=255,pc=0x080D8EAA))
            and matches(proof,dict(program_serial=serial,resource_id=0x99))
            and proof.get('start_request_sha256')==receipt['source_start_request_sha256']
            and matches(analog,common|dict(mcu_power_requests=1,pending_analog_power_request=True,
                authored_configuration_word=255,documented_rw_control_mask=31,mcu_shutdown_audio_ff_requests=1))
            and analog.get('captured_shutdown_audio_ff')==request
            and matches(analog.get('partial_control_word'),dict(representative=31,known_mask=31,unknown_mask=0xFFE0))
            and matches(afe,common|dict(mcu_start_requests=1,pending_engine_request=True,
                mcu_configuration_reads=1,mcu_configuration_reasserts=1,shared_operation_bus_word=1))
            and type(word)is int and word==255,
            'only actual CPU-authored FF/known low1F is supported; no zero or physical readback inferred')
        return _digest((stop,off,ff,analog,afe,receipt))

    def snapshot(self):
        result=super().snapshot()
        serial=self._wt()['cycle_serial']
        result.update(scope=f'actual-native-feeling-off-stop{serial}',program_serial=serial,resource_id=0x99,
            policy='CPU CONTROL CONFINEMENT: low1F proves nonzero; upper11 remain unknown')
        return result

    def validate_state(self):
        def check(ok,why):
            if not ok:raise ValueError('Invalid OT208 resource99 analog confinement: '+why)
        check(all(type(v)is bool for v in(self.enabled,self._issued,self._completed)),
            'untyped history flags')
        if not self._issued:
            check(not self._completed and all(v is None for v in(self._step,self._entry,self._frame,self._parents)),
                'unissued owner contains history')
            return
        check(self.enabled and self._completed and self._step is None
            and type(self._entry)is tuple and len(self._entry)==15
            and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in self._entry)
            and type(self._frame)is bytes and len(self._frame)==0x48
            and type(self._parents)is str and len(self._parents)==64,
            'native read/clobber history is incomplete')
        try:check(self._parents==self._metadata(),'actual request/known-control source changed')
        except Trap as error:
            raise ValueError('Invalid OT208 resource99 analog source: '+str(error))from error
