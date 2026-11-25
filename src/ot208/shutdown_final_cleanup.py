"""Separate bounded resource99 final test input and native AFE clear proof."""
from copy import deepcopy
from hashlib import sha256
import struct
from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_shutdown_wt_stop import matches
from .virtual_commanded_off import (VirtualCommandedOffInput,ADDRESS,READ_PC,FRAME_SP,digest,guard)
from .opaque_afe_shutdown_clear import OpaqueAFEShutdownClear


def _retained_program(current,source):
    """Retain a completed request while its passive accepted-write cursor advances."""
    result=deepcopy(current)
    before=source.get('observed_absolute_writes')if type(source)is dict else None
    after=result.get('observed_absolute_writes')if type(result)is dict else None
    guard(type(before)is int and type(after)is int and after>=before,
        'completed program lost its monotonic accepted-SHERIF cursor')
    result['observed_absolute_writes']=before
    guard(result==source,'completed program changed more than its passive write cursor')
    return result


class VirtualShutdownFinalOffInput:
    _ordinary=VirtualCommandedOffInput._ordinary
    preflight_native_power_output=VirtualCommandedOffInput.preflight_native_power_output
    observe_native_power_output=VirtualCommandedOffInput.observe_native_power_output

    def __init__(self,image,*,memory_read,registers,final_zero_snapshot,zero_registers,
                 stop_snapshot,off_snapshot,low2_snapshot,operation_snapshot,analog_power_snapshot,
                 authored_power_word,afe_start_snapshot,power_snapshot,device_clock,enabled=False):
        if type(enabled)is not bool:raise ValueError('Final shutdown input policy must be boolean')
        self._image=bytes(image)
        if len(self._image)!=0x400000 or sha256(self._image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Final shutdown input requires the external unlocked image')
        callbacks=(memory_read,registers,final_zero_snapshot,zero_registers,stop_snapshot,off_snapshot,
            low2_snapshot,operation_snapshot,analog_power_snapshot,authored_power_word,afe_start_snapshot,power_snapshot,device_clock)
        if any(not callable(fn)for fn in callbacks):raise ValueError('Final shutdown input requires actual native output/cleanup records')
        self._read,self._regs,self._zero,self._zero_regs,self._stop,self._off,self._low2,self._operation,self._analog,self._word,self._afe,self._power,self._clock=callbacks
        self.enabled=enabled;self._input=self._sources=self._power_output=None

    @property
    def sequence_pending(self):return False

    def _code_context(self):
        request=self._stop()['request']
        VirtualCommandedOffInput._code_context(self,stopped_player=request['address']-1)

    def _metadata(self):
        s=dict(zero=self._zero(),stop=self._stop(),off=self._off(),low2=self._low2(),
            operation=self._operation(),analog=self._analog(),afe=self._afe(),power=self._power())
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        record=s['zero'].get('captured_request');p=record.get('proof')if type(record)is dict else None
        serial=s['zero'].get('program_serial')
        guard(type(serial)is int and serial>=5
            and matches(s['zero'],common|dict(resource_id=0x99,mcu_final_zero_requests=1,
                representative=0,known_mask=31,unknown_mask=0xFFE0))
            and matches(record,dict(address=ADDRESS,width=2,value=0,pc=0x080D8EAA))
            and matches(p,dict(program_serial=serial,resource_id=0x99))
            and s['analog'].get('captured_shutdown_audio_final_zero')==record
            and matches(s['analog'],common|dict(authored_configuration_word=0,mcu_shutdown_audio_final_zero_requests=1))
            and s['analog'].get('partial_control_word')==dict(representative=0,known_mask=31,unknown_mask=0xFFE0)
            and type(self._word())is int and self._word()==0,
            'one actual resource99 queued zero must precede this distinct input')
        cursor=s['stop'].get('native_shutdown_dequeue',{}).get('cursor')
        guard(type(cursor)is int and matches(s['stop'],common|dict(cycle_serial=serial,resource_id=0x99,issued_notifications=7,
                completed_native_tick_events=7,native_state2_observed=True,invalidating_stop_write=None))
            and p['stop_request_sha256']==digest(s['stop'].get('request'))
            and matches(s['off'],common|dict(cycle_serial=serial,completed=True,known_mask=3,unknown_mask=0xFFFC))
            and matches(s['low2'],common|dict(program_serial=serial,resource_id=0x99,completed=True,
                representative=28,known_mask=31,unknown_mask=0xFFE0))
            and matches(s['operation'],common|dict(cycle_serial=serial,completed=True,phase='complete'))
            and s['operation'].get('operation',{}).get('operation_partial_word')==dict(representative=1,known_mask=1,unknown_mask=0xFFFE)
            and matches(s['afe'],common|dict(pending_engine_request=True,shared_operation_bus_word=1))
            and self._ordinary(0x45BAC,16)==struct.pack('<4I',0,0,cursor,cursor)
            and self._ordinary(0x45B7C,40)==struct.pack('<10I',*p['native_queue_after']),
            'fresh resource99 stop/partial cleanup/operation1 or consumed final-zero queue changed')
        return s

    def read_override(self,address,width,*,pc,sp=None,r2=None):
        if not self.enabled or address!=ADDRESS or self._input is not None:return None
        if self._zero().get('mcu_final_zero_requests')!=1:return None
        guard(all(type(v)is int for v in(address,width,pc,sp))
            and(address,width,pc,sp)==(ADDRESS,2,READ_PC,FRAME_SP),'only the exact final H16 consumer is selected')
        s=self._metadata();before=self._zero_regs()
        self._code_context()
        guard(type(before)is tuple and len(before)==16 and all(type(v)is int for v in before),
            'the actual observed CPUzero lost its native register frame')
        expected=list(before)
        for n,v in((0,0x80000300),(1,0x80500200),(4,0x45B74),(15,READ_PC)):expected[n]=v
        entry=tuple(self._regs(n)for n in range(16))
        guard(entry==tuple(expected)and(r2 is None or type(r2)is int and r2==0)
            and sha256(self._ordinary(FRAME_SP,0x48)).hexdigest()==s['zero']['captured_request']['proof']['native_frame_sha256'],
            'the new read does not follow the actual final-zero helper/frame')
        tick=self._clock();guard(type(tick)is int and tick>=s['zero']['captured_request']['proof']['device_tick'],
            'input predates its actual native output')
        self._sources=deepcopy(s)
        serial=s['zero']['program_serial']
        self._input=dict(address=ADDRESS,width=2,value=0,pc=READ_PC,device_tick=tick,cycle_serial=serial,
            program_serial=serial,resource_id=0x99,entry_registers=list(entry),source_history_sha256=digest(s),
            zero_request_sha256=digest(s['zero']['captured_request']))
        return 0  # Explicit single virtual test; authority remains low5 known only.

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False,
            policy='EXPLICIT VIRTUAL INPUT: one post-resource99-final-zero test0; no physical completion',
            program_serial=self._zero()['program_serial'],resource_id=0x99,issued_test_inputs=int(self._input is not None),
            input=deepcopy(self._input),captured_native_power_output=deepcopy(self._power_output),
            source_history_sha256=digest(self._sources)if self._sources is not None else None,
            retained_control_known_mask=31,retained_control_unknown_mask=0xFFE0)

    def validate_state(self):
        if type(self.enabled)is not bool:raise ValueError('Invalid final shutdown input policy')
        if self._input is None:
            if self._sources is not None or self._power_output is not None:raise ValueError('Unissued final input has history')
            return
        i=self._input;s=self._sources
        serial=self._zero()['program_serial']
        if not(self.enabled and type(s)is dict and set(s)=={'zero','stop','off','low2','operation','analog','afe','power'}
            and all(type(v)is dict for v in s.values())and matches(i,dict(address=ADDRESS,width=2,value=0,pc=READ_PC,
            cycle_serial=serial,program_serial=serial,resource_id=0x99))and i.get('source_history_sha256')==digest(s)
            and i.get('zero_request_sha256')==digest(s['zero']['captured_request'])
            and type(i.get('entry_registers'))is list and len(i['entry_registers'])==16
            and all(type(v)is int for v in i['entry_registers'])
            and type(i.get('device_tick'))is int
            and i['device_tick']>=s['zero']['captured_request']['proof']['device_tick']
            and all(current()==s[key]for key,current in(
                ('zero',self._zero),('stop',self._stop),('off',self._off),
                ('low2',self._low2),('analog',self._analog)))
            and self._analog().get('captured_shutdown_audio_final_zero')==s['zero']['captured_request']
            and type(self._word())is int and self._word()==0):
            raise ValueError('Final single input lost its actual queued-zero/source records')
        try:_retained_program(self._operation(),s['operation'])
        except Trap as error:raise ValueError('Final single input lost its completed program history')from error
        if self._power_output is not None:
            expected=deepcopy(s['power'])
            expected['canonical_registers'][0x80000308]|=0x1000
            expected['con4_echo']['pending_con2_value']=None
            expected['con4_clear_echo']['pending_set2_zero']=False
            expected['con4_clear_echo']['pending_clr2_request']=None
            p=self._power_output
            if not(type(p)is dict and matches(p,dict(address=0x80000318,width=2,value=0x1000,pc=0x080D8EF2))
                and p.get('virtual_input_sha256')==digest(i)
                and p.get('before_power_sha256')==digest(s['power'])
                and p.get('after_power_sha256')==digest(expected)
                and type(p.get('device_tick'))is int and p['device_tick']>=i['device_tick']):
                raise ValueError('Final W1S output lost the exact selected input')


class OpaqueAFEFinalShutdownClear(OpaqueAFEShutdownClear):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self._source_afe=None

    def _context(self):
        flags=bytes(8)if self._flag_store else bytes.fromhex('0000000001000000')
        cursor=self._operation()['captured_am_dequeue']['consumer_after']+1
        queue=self._analog()['captured_shutdown_audio_final_zero']['proof']['native_queue_after']
        guard(self._ordinary(0x45B74,8)==flags and self._ordinary(0x45BAC,16)==struct.pack('<4I',0,0,cursor,cursor)
            and self._ordinary(0x45B7C,40)==struct.pack('<10I',*queue)
            and self._ordinary(FRAME_SP+0x10,24)==struct.pack('<6I',ADDRESS,0,0x45BAC,1,0x580002A4,0x080D9785)
            and self._ordinary(FRAME_SP+0x44,4)==struct.pack('<I',0x40003255),
            'actual final resource99 queue/flag/caller changed')

    def _metadata(self):
        off,operation,analog,afe=self._off(),deepcopy(self._operation()),self._analog(),deepcopy(self._afe())
        request,power=off.get('input'),off.get('captured_native_power_output')
        serial=off.get('program_serial')
        expected=0 if self._board_store and self._global_store else 1
        guard(type(serial)is int and serial>=5 and matches(off,dict(enabled=True,resource_id=0x99,issued_test_inputs=1))
            and matches(request,dict(address=ADDRESS,width=2,value=0,pc=READ_PC,cycle_serial=serial,resource_id=0x99))
            and matches(power,dict(address=0x80000318,width=2,value=0x1000,pc=0x080D8EF2))
            and power.get('virtual_input_sha256')==digest(request)
            and request.get('zero_request_sha256')==digest(analog.get('captured_shutdown_audio_final_zero'))
            and matches(operation,dict(cycle_serial=serial,completed=True,phase='complete'))
            and operation.get('operation',{}).get('operation_partial_word')==dict(representative=1,known_mask=1,unknown_mask=0xFFFE)
            and matches(analog,dict(authored_configuration_word=0,mcu_shutdown_audio_final_zero_requests=1))
            and analog.get('partial_control_word')==dict(representative=0,known_mask=31,unknown_mask=0xFFE0)
            and type(self.backing.get(0x80400020))is int and self.backing[0x80400020]==expected
            and matches(afe,dict(pending_engine_request=True,shared_operation_bus_word=expected)),
            'final selected input/W1S/resource99 operation/known bit0 provenance changed')
        afe['shared_operation_bus_word']=1
        if type(operation.get('med'))is dict:operation['med']['shared_pending_operation_word']=1
        if self._completed and self._source_afe is not None:
            operation=_retained_program(operation,self._source_afe['sources'][1])
        return off,operation,analog,afe

    def read_override(self,*args,**kwargs):
        result=super().read_override(*args,**kwargs)
        if result is not None:self._source_afe=dict(afe=deepcopy(self._afe()),sources=deepcopy(self._metadata()))
        return result

    def retirement_receipt(self):
        if not self._completed:return None
        # This leaf is used by the older program's validation. Do not call its
        # live snapshot here, which itself derives this qualified past view.
        from .opaque_afe_shutdown_clear import GATE_PC
        saved=self._source_afe
        guard(all(type(v)is bool and v for v in(self.enabled,self._issued,self._completed,
                self._board_store,self._global_store,self._flag_store))and self._step is None
            and self._last_pc==GATE_PC and type(self._frame)is bytes and len(self._frame)==0x48
            and type(saved)is dict and set(saved)=={'afe','sources'}
            and type(saved['sources'])is tuple and len(saved['sources'])==4
            and saved['afe']==saved['sources'][3]and digest(saved['sources'])==self._parents
            and self._off()==saved['sources'][0]
            and matches(saved['sources'][1],dict(cycle_serial=saved['sources'][0]['program_serial'],
                completed=True,phase='complete')),
            'final retirement lacks its actual completed source/store/flag/clobber history')
        expected=deepcopy(saved['afe']);expected['shared_operation_bus_word']=0
        guard(self._afe()==expected and type(self.backing.get(0x80400020))is int and self.backing[0x80400020]==0,
            'final retirement cannot qualify another change to the pending-start source')
        return dict(source_afe=deepcopy(saved['afe']),captured_clear=self.snapshot())

    def snapshot(self):
        result=super().snapshot();result.update(program_serial=self._off()['program_serial'],resource_id=0x99,
            phase='native-resource99-final-afe-clear')
        return result

    def validate_state(self):
        super().validate_state()
        if self._issued and not(type(self._source_afe)is dict
            and matches(self._source_afe.get('afe'),dict(shared_operation_bus_word=1,pending_engine_request=True))):
            raise ValueError('Final AFE clear lost its actual prior pending-start source')


def retained_afe_view(afe,word,receipt):
    if receipt is None:return afe,word
    guard(type(receipt)is dict and set(receipt)=={'source_afe','captured_clear'},'invalid final AFE retirement receipt')
    old,clear=receipt['source_afe'],receipt['captured_clear']
    guard(type(clear)is dict and type(clear.get('program_serial'))is int and clear['program_serial']>=5
        and matches(clear,dict(enabled=True,issued=True,completed=True,operation_board_store_validated=True,
            operation_global_store_observed=True,ordinary_flag_store_observed=True,known_mask=1,unknown_mask=0xFFFE,
            resource_id=0x99,phase='native-resource99-final-afe-clear'))
        and clear.get('operation_partial_word')==dict(representative=0,known_mask=1,unknown_mask=0xFFFE)
        and matches(old,dict(shared_operation_bus_word=1))and type(word)is int and word==0,
        'a past operation1 needs the separate actual final bit0-clear proof')
    expected=deepcopy(old);expected['shared_operation_bus_word']=0
    guard(afe==expected,'final AFE output changed unrelated pending-start history')
    return deepcopy(old),1
