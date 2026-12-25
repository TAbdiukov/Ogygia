"""One native delayed shutdown zero; physical upper11 remain unknown."""
from copy import deepcopy
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .wt_cycle_object import has_preview_stop, stop_byte

PORT,STORE_PC,FRAME_SP=0x80500208,0x080D8EAA,0x40005C14
GAME_START = 'native-game-start'
GAME_EXIT = 'native-f1-exit'
PREVIEW_END = 'native-preview-end'
RELEASED_SHUTDOWN = 'native-shutdown-released-player'


def digest(value):return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 delayed shutdown zero: '+detail)


def released_shutdown_player(stop):
    request = stop.get('request')
    if (type(request) is not dict or request.get('frame_sp') != 0x27FEC
            or 'owned_stop_by_string_sha256' not in request):
        return None
    player = stop_byte(stop) - 1
    if stop.get('invalidating_stop_write') == dict(address=player, width=4, value=0, pc=0x080D4D94):
        return player
    return None


def live_released_shutdown_player(read, image, player):
    copy_start = 0x080D4D84
    offset = copy_start - 0x08000000
    return (read(player, 4) == bytes(4) and read(0x6B624, 8) == bytes(8)
        and read(0x28078, 6) == bytes.fromhex('252441007c15')
        and read(copy_start, 0x40) == image[offset:offset+0x40])


def shutdown_asset_player(zero):
    record = zero.get('captured_request')
    proof = record.get('proof') if type(record) is dict else None
    return 0x127D8 if type(proof) is dict and proof.get('purpose') == RELEASED_SHUTDOWN else 0x12748


class AnalogShutdownQueuedZero:
    def __init__(self,image,*,memory_read,registers,stop_snapshot,off_snapshot,shutdown_snapshot,
                 program_snapshot,tone_snapshot,analog_power_snapshot,afe_start_snapshot,
                 stop_register_queue,authored_power_word,record_output,device_clock,enabled=False,
                 game_exit=False):
        if type(enabled) is not bool:raise ValueError('Shutdown zero enable must be boolean')
        self._image=bytes(image)
        if len(self._image)!=0x400000 or sha256(self._image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Shutdown zero needs the external unlocked image')
        callbacks=(memory_read,registers,stop_snapshot,off_snapshot,shutdown_snapshot,program_snapshot,
            tone_snapshot,analog_power_snapshot,afe_start_snapshot,stop_register_queue,authored_power_word,record_output,device_clock)
        if any(not callable(fn) for fn in callbacks):raise ValueError('Shutdown zero requires actual owner callbacks')
        self.enabled=enabled
        (self._read,self._regs,self._stop,self._off,self._shutdown,self._program,self._tone,
            self._analog,self._afe,self._queue,self._word,self._record,self._clock)=callbacks
        self._request=self._sources=None
        self._successor_power=None
        if game_exit:
            self._game_exit = True

    def configure_native_power_successor(self,callback):
        if not callable(callback) or self._successor_power is not None:
            raise ValueError('Shutdown-zero successor requires one independent actual output owner')
        self._successor_power=callback

    @property
    def sequence_pending(self):return False

    def read_override(self,*args,**kwargs):return None

    def _ordinary(self,a,n):
        guard(type(a) is int and type(n) is int and n>0 and any(begin<=a<a+n<=end
            for begin,end in ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'source is not bounded ordinary memory')
        data=self._read(a,n);guard(isinstance(data,(bytes,bytearray,memoryview)) and len(data)==n,'incomplete source bytes')
        return bytes(data)

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.enabled or address!=PORT or value!=0 or self._request is not None:return False
        stop,shutdown,program,tone=self._stop(),self._shutdown(),self._program(),self._tone()
        from .game_midi_request import is_exit_stop
        game_exit = getattr(self, '_game_exit', False)
        if game_exit != is_exit_stop(stop):
            return False
        if not (stop.get('native_state2_observed') is True and shutdown.get('low2_clear',{}).get('completed') is True
                and program.get('phase')=='unissued' and tone.get('native_sleep_call') is None
                and tone.get('issued_test_inputs')==0):return False
        guard(all(type(v) is int for v in (address,width,value,pc,sp))
            and (address,width,value,pc,sp)==(PORT,2,0,STORE_PC,FRAME_SP)
            and all(self._regs(n)==v for n,v in ((0,0),(1,PORT),(2,0),(3,FRAME_SP),(4,0x45B24),
                (5,0x45B64),(6,0),(7,0),(12,0x080D9651),(13,FRAME_SP),(14,0x080D9785),(15,STORE_PC))),
            'only the actual native halfword queued-zero writer is established')
        for start,size in ((0x080D8E20,0x104),(0x080D9650,0x164),(0x08184290,0x90)):
            guard(self._ordinary(start,size)==self._image[start-0x08000000:start-0x08000000+size],
                'native queue writer or delayed shutdown producer changed')
        for destination,source,size in ((0x40003200,0x0827F790,0xE4),(0x40004A2C,0x08280FBC,0xC)):
            guard(self._ordinary(destination,size)==self._image[source-0x08000000:source-0x08000000+size],
                'copied native dispatch/IRQ caller changed')
        serial=stop.get('cycle_serial');request=stop.get('request');off=self._off();analog=self._analog();afe=self._afe()
        game_start = False
        preview_end = has_preview_stop(stop)
        released = released_shutdown_player(stop)
        if preview_end:
            player = stop_byte(stop) - 1
            output_context = (self._ordinary(0x96A38, 8) == bytes(8)
                and self._ordinary(0x712C6, 4) in (b'\x95\x56\x95\x56', b'\x94\x56\x94\x56'))
        elif type(request) is dict and 'owned_stop_by_string_sha256' in request:
            player = stop_byte(stop) - 1
            screen = self._ordinary(0x712C6, 4)
            game_start = screen == b'\xc3\xb0\xc3\xb0'
            output_context = (self._ordinary(0x96A38,8) == bytes(8)
                and (game_start or screen == b'\x22\x27\x22\x27' and serial == 7
                     or game_exit and screen in (b'\xc3\xb0\xc2\xb0', b'\xc2\xb0\xc2\xb0')))
            if released is not None:
                output_context = (screen == bytes(4)
                    and self._ordinary(0x96A38,8) == bytes.fromhex('0000000000010000')
                    and live_released_shutdown_player(self._ordinary, self._image, released))
        else:
            player = 0x12748
            output_context = (self._ordinary(0x96A38,8) == bytes.fromhex('0000000000010000')
                and self._ordinary(0x712C6,4) == bytes(4))
        guard(output_context and (released is not None or self._ordinary(player,2)==b'\x02\0')
            and self._ordinary(0x45B74,8)==bytes.fromhex('0000000001000000'),
            'actual audio-off flags, native context or stopped object changed')
        guard(type(serial) is int and serial>=4 and stop.get('issued_notifications')==7
            and stop.get('completed_native_tick_events')==7
            and (stop.get('invalidating_stop_write') is None or released is not None)
            and type(request) is dict and (request.get('frame_sp')==0x27FEC or preview_end)
            and request.get('source')=='continuously-observed-native-stop-cycle'
            and off.get('completed') is True and off.get('stop_request_sha256')==digest(request)
            and shutdown.get('cycle_serial')==serial and shutdown.get('representative')==0x1C
            and shutdown.get('known_mask')==0x1F and shutdown.get('unknown_mask')==0xFFE0
            and analog.get('authored_configuration_word')==self._word()==0x1C
            and afe.get('pending_engine_request') is True,
            'fresh completed shutdown/opaque control history or current low1C authority changed')
        queue=self._queue();guard(isinstance(queue,(bytes,bytearray)) and len(queue)==40,'actual stop-time queue baseline missing')
        before=list(struct.unpack('<10I',queue));current=list(struct.unpack('<10I',self._ordinary(0x45B7C,40)))
        guard(before[0]==before[1] and 0<=before[0]<0xFFFFFFFF,'stop-time register queue was not drained')
        expected=before[:];expected[0]=expected[1]=before[0]+1
        index=2+2*(before[0]&3);expected[index:index+2]=[PORT,0]
        guard(current==expected,'the actual one fresh zero enqueue/dequeue differs from the captured native baseline')
        cursor=stop.get('am_cursor_before')
        guard(type(cursor) is int and self._ordinary(0x45BAC,16)==struct.pack('<4I',0,0,cursor+1,cursor+1),
            'native shutdown AM callback was not actually consumed')
        sources=dict(stop=stop,off=off,shutdown=shutdown,program=program,tone=tone,analog=analog,afe=afe)
        tick=self._clock();guard(type(tick) is int and tick>=request['commit_device_tick'],'device clock predates the real request')
        proof=dict(cycle_serial=serial,stop_request_sha256=digest(request),stop_history_sha256=digest(stop),
            shutdown_history_sha256=digest(shutdown),source_analog_history_sha256=digest(analog),
            predecessor_history_sha256=digest(sources),native_register_queue_before=before,native_register_queue_after=current,
            device_tick=tick)
        if game_exit:
            proof.update(purpose=GAME_EXIT, native_am_cursor_after=cursor+1)
        elif released is not None:
            proof.update(purpose=RELEASED_SHUTDOWN, native_am_cursor_after=cursor+1)
        elif game_start or preview_end:
            proof.update(purpose=GAME_START if game_start else PREVIEW_END, native_am_cursor_after=cursor+1)
        record=dict(address=address,width=width,value=value,pc=pc,proof=proof)
        self._record(request=deepcopy(record))
        expected_analog = self._after_store(analog, record)
        guard(self._analog()==expected_analog and self._word()==0,'authoritative publication changed beyond this exact CPU store')
        self._sources,self._request=deepcopy(sources),deepcopy(record)
        return True

    def _after_store(self, analog, record):
        expected = deepcopy(analog)
        expected.update(authored_configuration_word=0,
            partial_control_word=dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0))
        if getattr(self, '_game_exit', False):
            expected['captured_game_exit_zero'] = record
        else:
            expected.update(mcu_shutdown_zero_requests=1, captured_shutdown_zero=record)
        return expected

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='CPU OUTPUT ONLY: one delayed native shutdown zero; physical upper11 remain UNKNOWN',
            mcu_shutdown_zero_requests=int(self._request is not None),captured_request=deepcopy(self._request),
            known_mask=0x1F if self._request else 0,unknown_mask=0xFFE0 if self._request else 0xFFFF,
            representative=0 if self._request else None,sequence_pending=False,
            physical_power_completion_dsp_reply_irq='UNKNOWN; none supplied')

    def validate_state(self):
        def check(condition,detail):
            if not condition:raise ValueError('Invalid OT208 delayed shutdown zero: '+detail)
        from .game_midi_request import is_exit_stop, zero_view
        game_exit = getattr(self, '_game_exit', False)
        analog=self._analog();published=analog.get('captured_game_exit_zero' if game_exit else 'captured_shutdown_zero')
        check(type(self.enabled) is bool,'policy type changed')
        if self._request is None:
            check(self._sources is None and published is None,'unissued owner has published authority')
            return
        from .analog_shutdown_audio_ff import retained_zero_view
        try:
            source=analog if game_exit else zero_view(analog)
            if source is not analog:
                exit_clear = analog['mcu_shutdown_cycle_low2_clears'] > source['mcu_shutdown_cycle_low2_clears']
                physical_word = 0 if 'captured_game_exit_zero' in analog else 0x1C if exit_clear else 0xFF
                analog = source
            else:
                analog,physical_word=retained_zero_view(analog,self._word(),
                    self._successor_power() if self._successor_power is not None else None)
        except Trap as error:raise ValueError(str(error))from error
        check(type(self._request) is dict and self._request==published
            and type(self._sources) is dict and set(self._sources)=={'stop','off','shutdown','program','tone','analog','afe'},
            'separate record/source/authority binding changed')
        request=self._request;proof=request.get('proof',{});sources=self._sources
        check(all(type(request.get(k)) is int and request[k]==v for k,v in
            dict(address=PORT,width=2,value=0,pc=STORE_PC).items())
            and type(proof) is dict and type(proof.get('cycle_serial')) is int and proof['cycle_serial']>=4
            and proof.get('predecessor_history_sha256')==digest(sources)
            and proof.get('source_analog_history_sha256')==digest(sources['analog'])
            and proof.get('stop_request_sha256')==digest(sources['stop'].get('request'))
            and proof.get('stop_history_sha256')==digest(sources['stop'])
            and proof.get('shutdown_history_sha256')==digest(sources['shutdown']),
            'native output lost its actual retained request/source provenance')
        check(sources['stop'].get('cycle_serial')==proof['cycle_serial']
            and sources['stop'].get('native_state2_observed') is True
            and (sources['stop'].get('request',{}).get('frame_sp')==0x27FEC
                 or proof.get('purpose') == PREVIEW_END and has_preview_stop(sources['stop']))
            and sources['shutdown'].get('low2_clear',{}).get('completed') is True
            and sources['program'].get('phase')=='unissued' and sources['tone'].get('issued_test_inputs')==0,
            'shutdown output borrowed an unproved stop or keypad-start context')
        if 'purpose' in proof:
            stop = sources['stop']
            cursor = stop.get('am_cursor_before')
            check((proof['purpose'] == GAME_START and 'owned_stop_by_string_sha256' in stop['request']
                 or proof['purpose'] == GAME_EXIT and game_exit and is_exit_stop(stop)
                 or proof['purpose'] == PREVIEW_END and has_preview_stop(stop)
                 or proof['purpose'] == RELEASED_SHUTDOWN and released_shutdown_player(stop) is not None)
                and type(cursor) is int and type(proof.get('native_am_cursor_after')) is int
                and proof['native_am_cursor_after'] == cursor+1,
                'queued zero lost its actual MED stop and AM consumer')
        expected=self._after_store(sources['analog'], request)
        check(analog==expected and self._word()==physical_word,'zero authority changed beyond its one actual authored store')

    trace_snapshot=snapshot
