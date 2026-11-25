"""Separate finite WT stop for the observed Feeling_Off resource99 caller.

The default is passive. An enabled actor still requires a fresh native
pre/store/commit and unchanged ISR/HISR/task/ring progress for each test event.
"""
import struct
from hashlib import sha256
from .virtual_wt_stop_service import STOP_PC,STOP_COMMIT_PC,STOP_BYTE,MED_TCB,CONTROL,_digest
from .virtual_wt_stop_cycle import VirtualWTStopCycle,AM_BASE,PRODUCER,CONSUMER
from .wt_cycle_object import admit_preview_stop, stop_byte
from .wt_stop_object import object_address
from .variant import UNLOCKED_IMAGE_SHA256
from phoneemu.errors import Trap

FRAME_SP=0x27FF4


def guard(ok,why):
    if not ok:raise Trap('Unsupported OT208 Feeling_Off WT stop: '+why)


def matches(row,expected):
    return type(row)is dict and all(type(row.get(k))is type(v)and row[k]==v for k,v in expected.items())


class VirtualShutdownWTStop(VirtualWTStopCycle):
    def __init__(self,image,*,shutdown_power_snapshot,**kwargs):
        stops=kwargs.get('completed_stop_snapshots');starts=kwargs.get('completed_start_snapshots')
        if type(stops)is not tuple or type(starts)is not tuple or len(stops)!=12 or len(starts)!=12:
            raise ValueError('Feeling_Off stop retains exactly twelve separate preceding stops and completed starts')
        if not callable(shutdown_power_snapshot):raise ValueError('Feeling_Off stop requires its actual FF producer')
        super().__init__(image,**kwargs)
        self._ff=shutdown_power_snapshot
        self._shutdown_start=starts[-1]
        self._source_start_request_hash=self._source_programming_request_hash=None

    def _source_hashes(self):
        return(_digest(self._shutdown_start().get('request')),
               _digest(self._programming().get('captured_native_request')))

    def observe_native_instruction(self,pc):
        if pc == STOP_PC:
            if not self.claims_native_stop(pc):
                return False
            self.cycle_serial = self._shutdown_start()['program_serial']
        accepted=super().observe_native_instruction(pc)
        if accepted and pc==STOP_PC:
            current=self._source_hashes()
            if self._source_start_request_hash is None:
                self._source_start_request_hash,self._source_programming_request_hash=current
            else:guard(current==(self._source_start_request_hash,self._source_programming_request_hash),
                       'a repeated pre-instruction cannot rebase source identities')
        if accepted and pc==STOP_COMMIT_PC:
            guard(self._source_hashes()==(self._source_start_request_hash,self._source_programming_request_hash),
                  'actual store/commit source identities changed')
        return accepted

    @property
    def sequence_pending(self):
        return self._pre is not None and self._request is None

    def _ready(self):
        start=self._shutdown_start()
        return(super()._ready()and matches(start,dict(program_serial=self.cycle_serial,resource_id=0x99,
            issued_test_inputs=2,issued_start_replies=1,recorded_native_requests=1)))

    def claims_native_stop(self, pc):
        if pc not in (STOP_PC, STOP_COMMIT_PC) or self._regs(13) != FRAME_SP:
            return False
        start = self._shutdown_start()
        serial = start.get('program_serial')
        if (type(serial) is not int or not 5 <= serial <= len(self._previous_stops) + 1
                or not matches(start, dict(resource_id=0x99, issued_start_replies=1, recorded_native_requests=1))):
            return False
        return True

    def _history(self):
        return (self._previous_stops[:self.cycle_serial-1],
                (*self._previous_starts[:self.cycle_serial-2], self._shutdown_start))

    def _prior_stop_byte(self, stop, *, captured):
        return STOP_BYTE if stop['request'].get('address') == STOP_BYTE else stop_byte(stop)

    def _object_address(self):
        return object_address(self)

    def _code(self):
        super()._code()
        for a,n in((0x0810BD80,0x4C),(0x0810BEA0,0x30)):
            guard(self._ordinary(a,n)==self._image[a-0x08000000:a-0x08000000+n],
                  'actual stop-by-id/common unfinished-playback caller code changed')

    def _registered(self):
        self._registered_player()
        guard(self._ordinary(0x1C9EC,12)==struct.pack('<3I',0x0828AC8E,0x355,1)
            and self._u32(0x1C54C+8)==0x0828ACED and self._ordinary(0x1C54C+0x234,64)==bytes(64)
            and sha256(self._ordinary(0x0828AC8E,0x355)).hexdigest()==
                'dea0e9c22911f809a9415acd58e4802853338239b8c7b4c3c3b9481b46f099f7',
            'playing asset is not the actual resource99 parser with sixteen NULL channels')

    def _parents(self):
        parents=super()._parents();start=self._shutdown_start();ff=self._ff();program=self._programming()
        request=ff.get('captured_request');p=request.get('proof')if type(request)is dict else None
        guard(matches(start,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
                program_serial=self.cycle_serial,resource_id=0x99,issued_idle_inputs=1,issued_start_replies=1,issued_test_inputs=2))
            and matches(start.get('request'),dict(source='continuously-observed-native-feeling-off-start-store',
                program_serial=self.cycle_serial,resource_id=0x99))
            and matches(ff,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False,
                mcu_shutdown_audio_ff_requests=1,representative=31,known_mask=31,unknown_mask=0xFFE0))
            and matches(request,dict(address=0x80500208,width=2,value=255,pc=0x080D8EAA))
            and type(p)is dict and p.get('start_request_sha256')==_digest(start['request'])
            and p.get('native_sleep_call_sha256')==_digest(start.get('native_sleep_call'))
            and matches(program.get('shutdown_asset'),dict(resource_id=0x99,asset_address=0x0828AC8E,
                asset_size=0x355,resource_name='Feeling_Off_mid')),
            'new native stop lacks the actual separate resource99 start/first wait/FF/programming source')
        return parents

    def _first_context(self,*,committed):
        player=self._object_address()
        packet=admit_preview_stop(self)
        guard(packet is not None and bytes.fromhex(packet['parameter'])[4]==0x99,
              'the native stop packet does not own resource99')
        expected={0:1,1:1,2:0,3:6,4:player,5:0x1C54C,6:0,7:0x082482D8,
            10:0x274B0,11:MED_TCB-8,13:FRAME_SP,14:0x081B5EA9,
            15:STOP_COMMIT_PC if committed else STOP_PC}
        guard(all(type(self._regs(n))is int and self._regs(n)==v for n,v in expected.items())
            and self._u32(0x40006594)==MED_TCB
            and self._ordinary(MED_TCB+0xC,8)==struct.pack('<I',0x5441534B)+b'MED\0'
            and self._ordinary(player,2)==(b'\x03\x01'if committed else b'\x03\0')
            and self._ordinary(0x6B63C,2)==bytes(2)
            and self._ordinary(0x6B578,8)==struct.pack('<4H',1,0,6,0)
            and all(self._u32(FRAME_SP+o)==v for o,v in((0x24,0x081B5EA9),(0x4C,0x0810BEC9),(0x64,0x0810BDBB)))
            and self._ordinary(0x96A38,8)==bytes.fromhex('0000000000010000')
            and self._ordinary(0x712C6,4)==bytes(4),
            'actual resource99 playing-stop/caller/frame/ring/shutdown context changed')
        self._registered();self._code();self._known_control(1)
        program=self._programming();dequeue=program.get('captured_am_dequeue')
        cursor=dequeue.get('consumer_after') if type(dequeue)is dict else None
        guard(type(cursor)is int and self._u32(PRODUCER)==self._u32(CONSUMER)==cursor
            and matches(dequeue,dict(producer=cursor,consumer_after=cursor,callback=0x08184AF9,
                argument=0x20040,commit_pc=0x080D977C))
            and self._ordinary(0x45B74,8)==bytes(8)and self._u16(AM_BASE)==0x10,
            'actual drained resource99 playback AM queue changed')
        am,queue=self._ordinary(AM_BASE,80),self._ordinary(0x45B7C,40)
        ff=self._ff().get('captured_request')
        proof=ff.get('proof') if type(ff)is dict else None
        written=proof.get('native_register_queue_after') if type(proof)is dict else None
        guard(type(written)is list and len(written)==10
              and all(type(word)is int and 0<=word<=0xFFFFFFFF for word in written)
              and written[0]==written[1] and queue==struct.pack('<10I',*written),
              'actual register queue must have consumed the resource99 FF')
        slot=AM_BASE+16+8*(cursor&7)
        guard(self._ordinary(slot,8)==struct.pack('<2I',0x080D97F5,0),
              'wrapped native shutdown slot no longer retains its actual old callback')
        if self._am_before is None:
            self._am_before,self._register_queue_before,self._am_cursor,self._am_slot=am,queue,cursor,slot
        else:
            guard((am,queue,cursor,slot)==(self._am_before,self._register_queue_before,self._am_cursor,self._am_slot),
                  'native source baseline changed between fresh pre/store/commit')
        return self._parents()

    def observe_native_store(self,address,width,value,*,pc,sp=None):
        if self._request is None and self._pre is not None and address<=self._object_address()+1<address+width:
            player_byte=self._object_address()+1
            guard(all(type(v)is int for v in(address,width,value,pc,sp))
                and(address,width,value,pc,sp)==(player_byte,1,1,STOP_PC,FRAME_SP)
                and self._ordinary(player_byte,1)==b'\0'and not self._saw_store,
                'only the real resource99 one-byte native stop producer is supported')
            guard(self._source_hashes()==(self._source_start_request_hash,self._source_programming_request_hash),
                  'source identities changed between actual pre-instruction and store')
            self._saw_store=True;return True
        return super().observe_native_store(address,width,value,pc=pc,sp=sp)

    def snapshot(self):
        state=super().snapshot()
        state.update(policy='EXPLICIT VIRTUAL POLICY: separate resource99 seven-event stop; every old budget retained',
            phase='native-feeling-off-stop',program_serial=self.cycle_serial,resource_id=0x99)
        return state

    def validate_state(self):
        def check(ok,why):
            if not ok:raise ValueError('Invalid OT208 Feeling_Off WT stop: '+why)
        check(type(self.enabled)is bool and type(self.cycle_serial)is int and 5<=self.cycle_serial<=len(self._previous_stops)+1
            and type(self._saw_store)is bool and all(type(v)is int for v in(self._event,self._completed,self._stage))
            and 0<=self._completed<=self._event<=7 and 0<=self._stage<=7
            and type(self._inputs)is list and len(self._inputs)==self._event,
            'typed independent finite budget changed')
        if self._request is None:
            check(self.cycle_serial==len(self._previous_stops)+1
                and self._pre is None and not self._saw_store and self._event==self._completed==self._stage==0
                and self._am_before is self._register_queue_before is self._am_cursor is self._am_slot is None
                and self._source_start_request_hash is self._source_programming_request_hash is None,
                'a full archive cannot reconstruct or interrupt a fresh native producer')
            return
        p=self._pre;r=self._request
        program=self._programming()
        check(matches(program,dict(cycle_serial=self.cycle_serial))
            and matches(program.get('captured_am_dequeue'),dict(consumer_after=self._am_cursor)),
            'actual resource99 programming epoch or queue receipt changed')
        player_byte=self._object_address()+1
        check(self._source_hashes()==(self._source_start_request_hash,self._source_programming_request_hash)
            and all(type(v)is str and len(v)==64 for v in(self._source_start_request_hash,self._source_programming_request_hash)),
            'sealed native claim-time start/program source identity changed')
        check(type(p)is dict and self._saw_store and matches(r,dict(source='continuously-observed-native-stop-cycle',
                address=player_byte,width=1,value=1,pc=STOP_PC,cycle_serial=self.cycle_serial,frame_sp=FRAME_SP,
                am_cursor_before=self._am_cursor,shutdown_slot=self._am_slot))
            and type(p.get('registers'))is tuple and len(p['registers'])==16
            and p['registers'][13]==FRAME_SP and p['registers'][15]==STOP_PC
            and r.get('parents')==p.get('parents')and type(r.get('parents'))is dict
            and set(r['parents'])=={'completed_stops','completed_starts','initial_reply','afe','vbi','analog','programming'}
            and all(type(v)is str and len(v)==64 and all(c in '0123456789abcdef'for c in v)for v in r['parents'].values())
            and type(r.get('store_device_tick'))is int and type(r.get('commit_device_tick'))is int
            and p.get('device_tick')==r['store_device_tick']<=r['commit_device_tick'],
            'actual pre/store/commit caller or parent identity changed')
        check(type(self._am_before)is bytes and len(self._am_before)==80
            and type(self._register_queue_before)is bytes and len(self._register_queue_before)==40
            and type(self._am_cursor)is int and self._am_slot==AM_BASE+16+8*(self._am_cursor&7),
            'actual native queue baseline changed')
        for n,row in enumerate(self._inputs,1):
            check(matches(row,dict(ordinal=n,logical_source=31,mailbox=0x58000008,notification=19,
                control=2 if n<7 else 0))and type(row.get('device_tick'))is int
                and row['device_tick']>(r['commit_device_tick']if n==1 else self._inputs[n-2]['device_tick']),
                'ordered virtual event record changed')
        if self._native_clear is not None:
            check(matches(self._native_clear,dict(address=player_byte,width=1,value=0,pc=0x0813D390))
                and self._event>=1,'new native producer clear lacks its actual request')
        if self._control_stop is not None:
            check(matches(self._control_stop,dict(address=CONTROL,width=2,value=3,pc=0x080DCCA8))
                and self._event>=6 and self._native_clear is not None,'new control3 lacks native prior progress')
        if self._native_state2:
            check(self._event==self._completed==self._stage==7 and self._end_store
                and self._vbi_stop is not None and self._shutdown_dequeue is not None,
                'native state2 has no real finite protocol and shutdown dequeue')

    def retirement_receipt(self):
        """Recorded later MCU producers, used only by older validation views."""
        if self._request is None:return None
        self.validate_state()
        return dict(scope=f'actual-native-feeling-off-stop{self.cycle_serial}',request=self.snapshot()['request'],
            native_stop_clear=self.snapshot()['captured_native_stop_clear'],
            native_control3=self.snapshot()['captured_native_control3'],
            source_start_request_sha256=self._source_start_request_hash,
            source_programming_request_sha256=self._source_programming_request_hash)


def checked_retirement(receipt):
    request=receipt.get('request') if type(receipt)is dict else None
    serial=request.get('cycle_serial') if type(request)is dict else None
    address=request.get('address') if type(request)is dict else None
    guard(type(receipt)is dict and set(receipt)=={'scope','request','native_stop_clear','native_control3',
        'source_start_request_sha256','source_programming_request_sha256'}
        and type(serial)is int and serial>=5 and receipt['scope']==f'actual-native-feeling-off-stop{serial}'
        and all(type(receipt[k])is str and len(receipt[k])==64
            and all(c in '0123456789abcdef'for c in receipt[k])for k in
                ('source_start_request_sha256','source_programming_request_sha256'))
        and type(address)is int and 0<address-1<=0x100000-0x34 and not (address-1)&3
        and matches(request,dict(source='continuously-observed-native-stop-cycle',
            width=1,value=1,pc=STOP_PC,frame_sp=FRAME_SP))
        and (receipt['native_stop_clear']is None or matches(receipt['native_stop_clear'],
            dict(address=address,width=1,value=0,pc=0x0813D390)))
        and (receipt['native_control3']is None or matches(receipt['native_control3'],
            dict(address=CONTROL,width=2,value=3,pc=0x080DCCA8))),
        'older source view lacks the distinct continuously observed resource99 stop')
    return receipt


def retained_stop_view(snapshot,receipt):
    from copy import deepcopy
    result=deepcopy(snapshot)
    current=result.get('invalidating_stop_write')
    if receipt is None:return result
    r=checked_retirement(receipt)
    address=r['request']['address']
    request=result.get('request')
    if type(request)is not dict or request.get('address')!=address:return result
    opened=dict(address=address,width=1,value=0,pc=0x080E8F50)
    if matches(current,opened):return result
    native=dict(address=address,width=1,value=1,pc=STOP_PC)
    clear=dict(address=address,width=1,value=0,pc=0x0813D390)
    guard(matches(current,native)or matches(current,clear)and matches(r['native_stop_clear'],clear),
          'older stop metadata is not this later observed byte1/producer-clear0')
    result['invalidating_stop_write']=opened
    return result


def retained_start_view(snapshot,receipt):
    from copy import deepcopy
    result=deepcopy(snapshot);current=result.get('invalidating_native_write')
    new=dict(address=CONTROL,width=2,value=3,pc=0x080DCCA8)
    if receipt is None or not matches(current,new):return result
    r=checked_retirement(receipt)
    guard(matches(r['native_control3'],new),'older start rewrite lacks actual new native control3')
    result['invalidating_native_write']=dict(address=CONTROL,width=2,value=1,pc=0x08188108)
    return result
