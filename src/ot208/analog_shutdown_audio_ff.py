"""One actual queued FF during the Feeling_Off first native Sleep2.

This owner captures a CPU output only. Low5 controls are authored; upper11
readback, physical power, DSP execution and start replies remain unknown.
"""
from copy import deepcopy
from hashlib import sha256
import json,struct
from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .keytone_power_output_epoch import KeytonePowerOutputEpoch
from .analog_shutdown_queued_zero import shutdown_asset_player
from .virtual_keytone_start import ADDRESS,FRAME_SP as MED_SP,MED_TCB,SLEEP_CALL,SETUP_WRITES

PORT,STORE_PC,FRAME_SP=0x80500208,0x080D8EAA,0x40005C14


def digest(value):return sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 Feeling_Off queued FF: '+detail)


def matches(value,expected):
    return type(value) is dict and all(type(value.get(k))is type(v)and value[k]==v for k,v in expected.items())


def is_sha(value):
    return type(value)is str and len(value)==64 and all(c in '0123456789abcdef'for c in value)


class AnalogShutdownAudioFF:
    def __init__(self,image,*,memory_read,registers,start_snapshot,programming_snapshot,
                 analog_power_snapshot,shutdown_zero_snapshot,afe_start_snapshot,
                 authored_power_word,record_output,device_clock,enabled=False):
        if type(enabled)is not bool:raise ValueError('Feeling_Off FF enable must be boolean')
        self._image=bytes(image)
        if len(self._image)!=0x400000 or sha256(self._image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Feeling_Off FF requires the external unlocked image')
        callbacks=(memory_read,registers,start_snapshot,programming_snapshot,analog_power_snapshot,
            shutdown_zero_snapshot,afe_start_snapshot,authored_power_word,record_output,device_clock)
        if any(not callable(fn)for fn in callbacks):raise ValueError('Feeling_Off FF requires actual independent owners')
        (self._read,self._regs,self._start,self._program,self._analog,self._zero,self._afe,
            self._word,self._record,self._clock)=callbacks
        self.enabled=enabled
        self._request=self._sources=None
        self._low2_successor=None

    def configure_native_low2_successor(self,callback):
        if not callable(callback) or self._low2_successor is not None:
            raise ValueError('Feeling_Off FF requires one independent actual later low2 owner')
        self._low2_successor=callback

    def _current_authority(self):
        from .shutdown_analog_low2 import retained_ff_view
        receipt=self._low2_successor()if self._low2_successor is not None else None
        return retained_ff_view(self._analog(),self._word(),receipt)

    @property
    def sequence_pending(self):return False

    def read_override(self,*args,**kwargs):return None

    def _ordinary(self,a,n):
        guard(type(a)is int and type(n)is int and n>0 and any(lo<=a<a+n<=hi for lo,hi in
            ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),'unbounded ordinary source')
        b=self._read(a,n);guard(isinstance(b,(bytes,bytearray,memoryview))and len(b)==n,'incomplete source bytes')
        return bytes(b)

    def _u32(self,a):return struct.unpack('<I',self._ordinary(a,4))[0]

    # Exactly the already verified native queue/helper/timer proof. The source
    # descriptor and authority proof below are independent of Wood keytones.
    _context=KeytonePowerOutputEpoch._context

    def _proof(self,sp):
        sources=deepcopy(dict(start=self._start(),programming=self._program(),analog=self._analog(),
                     zero=self._zero(),afe=self._afe()))
        start,program,analog,zero,afe=(sources[k]for k in ('start','programming','analog','zero','afe'))
        serial = program.get('cycle_serial')
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        guard(type(serial) is int and serial >= 5 and matches(start,common|dict(program_serial=serial,resource_id=0x99,issued_idle_inputs=1,
                issued_start_replies=0,issued_test_inputs=1,recorded_native_requests=1,initial_authored_polls=1))
            and start.get('native_sleep_return')is None and start.get('start_reply')is None
            and start.get('invalidating_native_write')is None,
            'distinct real resource99 request must remain in its actual first native Sleep2')
        idle,pre,request,commit,poll,sleep=(start.get(k)for k in ('idle_input','native_request_pre','request',
            'native_request_commit','initial_authored_poll','native_sleep_call'))
        guard(matches(idle,dict(address=ADDRESS,width=2,value=0,pc=0x081880E6))
            and matches(pre,dict(pc=0x08188108))
            and matches(request,dict(source='continuously-observed-native-feeling-off-start-store',
                address=ADDRESS,width=2,value=1,pc=0x08188108,program_serial=serial,resource_id=0x99))
            and start.get('accepted_native_store')==request
            and matches(commit,dict(pc=0x0818810A))and matches(poll,dict(pc=0x08188112,value=1))
            and matches(sleep,dict(pc=SLEEP_CALL))
            and type(idle.get('write_baseline'))is int and idle['write_baseline']>=1
            and type(request.get('write_ordinal'))is int
            and request.get('write_ordinal')==idle.get('write_baseline')+1
            and pre.get('write_baseline')==idle['write_baseline']
            and all(row.get('frame_sha256')==request.get('frame_sha256')for row in (pre,commit,sleep))
            and pre.get('predecessor_history_sha256')==request.get('predecessor_history_sha256')
            and is_sha(request.get('predecessor_history_sha256'))
            and sha256(self._ordinary(MED_SP,0x60)).hexdigest()==request.get('frame_sha256')
            and matches(program,common|dict(phase='complete',completed=True))
            and matches(program.get('shutdown_asset'),dict(resource_id=0x99,resource_name='Feeling_Off_mid',
                asset_address=0x0828AC8E,asset_size=0x355,smf_track_count=7))
            and program['shutdown_asset'].get('asset_sha256')=='dea0e9c22911f809a9415acd58e4802853338239b8c7b4c3c3b9481b46f099f7'
            and type(start.get('observed_absolute_writes'))is int
            and program.get('observed_absolute_writes')==start.get('observed_absolute_writes'),
            'real catalog99/store/commit/poll/frame/programming/cursor provenance missing')
        prefix=program.get('captured_notification',{}).get('proof')
        baseline=program.get('native_queue_baseline')
        guard(type(prefix)is dict and type(prefix.get('native_prefix_final_write_count'))is int
            and type(baseline)is dict and type(baseline.get('am_cursor'))is int
            and type(baseline.get('queue_function'))is int
            and all(type(baseline.get(k))is list and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in baseline[k])
                for k in ('am_words','register_queue_words')),
            'actual accepted programming/queue prefix fields are incomplete')
        stages=(idle,pre,request,commit,poll,sleep)
        guard(all(type(row.get('device_tick'))is int and type(row.get('kernel_clock'))is int for row in stages)
            and [row['device_tick']for row in stages]==sorted(row['device_tick']for row in stages)
            and all(row['kernel_clock']==sleep['kernel_clock']for row in stages)
            and type(sleep.get('registers'))in(list,tuple)and len(sleep['registers'])==15
            and all(type(v)is int for v in sleep['registers'])
            and all(sleep['registers'][n]==v for n,v in ((0,2),(4,0x2BD),(5,0),(6,0x08247F90),
                (7,0),(10,0x274B0),(11,MED_TCB-8),(13,MED_SP)))
            and idle['write_baseline']>=prefix['native_prefix_final_write_count']+len(SETUP_WRITES),
            'native first-wait arguments/chronology/programming prefix changed')
        timer=self._context('ff',sp,sources)
        guard(self._ordinary(0x96A38,8)==bytes.fromhex('0000010100010000')
            and self._ordinary(0x712C6,4)==bytes(4)
            and self._ordinary(shutdown_asset_player(zero),4)==b'\x03\0\x01\x64'
            and self._ordinary(0x1C9EC,12)==struct.pack('<3I',0x0828AC8E,0x355,1)
            and self._u32(0x1C54C+8)==0x0828ACED
            and matches(zero,common|dict(mcu_shutdown_zero_requests=1,representative=0,known_mask=31,unknown_mask=0xFFE0))
            and analog.get('captured_shutdown_zero')==zero.get('captured_request')
            and analog.get('partial_control_word')==dict(representative=0,known_mask=31,unknown_mask=0xFFE0)
            and type(analog.get('authored_configuration_word'))is int and type(self._word())is int
            and analog.get('authored_configuration_word')==self._word()==0
            and matches(afe,common|dict(mcu_start_requests=1,pending_engine_request=True,shared_operation_bus_word=1)),
            'actual shutdown flags/resource/old zero/partial authority changed')
        tick,kernel=self._clock(),self._u32(0x40005ED8)
        guard(type(tick)is int and tick>sleep['device_tick']and kernel==sleep['kernel_clock']+1,
              'FF must follow the actual first native wait, one kernel tick later')
        before=list(program['native_queue_baseline']['register_queue_words'])
        after=list(struct.unpack('<10I',self._ordinary(0x45B7C,40)))
        proof=dict(program_serial=serial,resource_id=0x99,start_request_sha256=digest(request),
            native_sleep_call_sha256=digest(sleep),source_analog_history_sha256=digest(analog),
            programming_history_sha256=digest(program),shutdown_zero_history_sha256=digest(zero),
            predecessor_history_sha256=digest(sources),native_register_queue_before=before,
            native_register_queue_after=after,native_timer_entry=timer,
            start_request_write_ordinal=request['write_ordinal'],observed_write_count=start['observed_absolute_writes'],
            device_tick=tick,kernel_clock=kernel)
        return sources,proof

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.enabled or address!=PORT or self._request is not None:return False
        if not matches(self._start(),dict(issued_idle_inputs=1,issued_start_replies=0)):
            return False
        guard(all(type(v)is int for v in (address,width,value,pc,sp))
            and(address,width,value,pc,sp)==(PORT,2,0xFF,STORE_PC,FRAME_SP),'only the actual one native H16 FF output is proved')
        sources,proof=self._proof(sp)
        request=dict(address=address,width=width,value=value,pc=pc,proof=proof)
        self._record(request=deepcopy(request))
        expected=deepcopy(sources['analog']);expected.update(authored_configuration_word=0xFF,
            mcu_shutdown_audio_ff_requests=1,captured_shutdown_audio_ff=request,
            partial_control_word=dict(representative=31,known_mask=31,unknown_mask=0xFFE0))
        guard(self._analog()==expected and self._word()==0xFF,'authoritative FF publication changed unrelated history or uncertainty')
        self._request,self._sources=deepcopy(request),deepcopy(sources)
        return True

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            policy='CPU OUTPUT ONLY: actual Feeling_Off queued FF; upper11 readback remain UNKNOWN',
            mcu_shutdown_audio_ff_requests=int(self._request is not None),captured_request=deepcopy(self._request),
            representative=31 if self._request else None,known_mask=31 if self._request else 0,
            unknown_mask=0xFFE0 if self._request else 0xFFFF,sequence_pending=False,
            physical_power_dsp_reply_samples_irq='UNKNOWN; none supplied')

    trace_snapshot=snapshot

    def retained_zero_authority(self):
        """Return an immutable historical source only after checked publication.

        This is a model-validation receipt, never a functional register read.
        Earlier controllers can retain their own zero history while this
        distinct later CPU store becomes the current low5 authority.
        """
        if self._request is None:return None
        self.validate_state()
        result=dict(captured_output=deepcopy(self._request),source_analog=deepcopy(self._sources['analog']))
        later=self._low2_successor()if self._low2_successor is not None else None
        if later is not None:result['successor_low2']=later
        return result

    def start_consumer_receipt(self):
        return dict(output=self.snapshot(),retained_zero=self.retained_zero_authority())

    def validate_state(self):
        def check(ok,why):
            if not ok:raise ValueError('Invalid OT208 Feeling_Off FF: '+why)
        analog,word=self._current_authority();published=analog.get('captured_shutdown_audio_ff')
        check(type(self.enabled)is bool,'policy type changed')
        if self._request is None:
            check(self._sources is None and published is None,'unissued owner contains output history')
            return
        check(self.enabled and type(self._sources)is dict and set(self._sources)=={'start','programming','analog','zero','afe'}
            and self._request==published,'separate owner/source/authority record changed')
        request=self._request;p=request.get('proof',{});s=self._sources
        try:checked_publication(s['analog'],0,request)
        except Trap as error:raise ValueError(str(error))from error
        check(matches(request,dict(address=PORT,width=2,value=0xFF,pc=STORE_PC))
            and matches(p,dict(program_serial=s['programming'].get('cycle_serial'),resource_id=0x99))
            and p.get('predecessor_history_sha256')==digest(s)
            and p.get('start_request_sha256')==digest(s['start'].get('request'))
            and p.get('native_sleep_call_sha256')==digest(s['start'].get('native_sleep_call'))
            and p.get('source_analog_history_sha256')==digest(s['analog'])
            and p.get('programming_history_sha256')==digest(s['programming'])
            and p.get('shutdown_zero_history_sha256')==digest(s['zero']),
            'actual output/source/prospective request/wait identities changed')
        before=p.get('native_register_queue_before');after=p.get('native_register_queue_after')
        check(type(before)is list and type(after)is list and len(before)==len(after)==10
            and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in before+after)
            and before==s['programming'].get('native_queue_baseline',{}).get('register_queue_words')
            and before[0] == before[1] < 0xFFFFFFFF, 'native queue source/counter fields changed')
        expected_queue = append_ff(before)
        sleep=s['start'].get('native_sleep_call',{});token=s['start'].get('request',{})
        check(after==expected_queue and type(p.get('native_timer_entry'))is int
            and 0<p['native_timer_entry']<0x100000 and p['native_timer_entry']&3==0
            and type(p.get('device_tick'))is int and p['device_tick']>sleep.get('device_tick',0)
            and type(p.get('kernel_clock'))is int and p['kernel_clock']==sleep.get('kernel_clock',-2)+1
            and p.get('start_request_write_ordinal')==token.get('write_ordinal')
            and p.get('observed_write_count')==s['start'].get('observed_absolute_writes'),
            'actual queue increment/native first-wait phase changed')
        expected=deepcopy(s['analog']);expected.update(authored_configuration_word=0xFF,
            mcu_shutdown_audio_ff_requests=1,captured_shutdown_audio_ff=request,
            partial_control_word=dict(representative=31,known_mask=31,unknown_mask=0xFFE0))
        check(analog==expected and word==0xFF,'known low5/unknown upper11 or old histories changed')


def retained_zero_view(analog,word,successor):
    """Validate the one later FF before comparing an earlier immutable zero."""
    actual_word=word
    if successor is None:
        guard(type(analog.get('authored_configuration_word'))is int and type(word)is int
            and analog.get('authored_configuration_word')==word==0,
              'zero authority changed without the actual subsequent FF receipt')
        return analog,0
    guard(type(successor)is dict and set(successor)in({'captured_output','source_analog'},
        {'captured_output','source_analog','successor_low2'}),
          'historical source requires the independent accepted FF owner')
    if 'successor_low2'in successor:
        from .shutdown_analog_low2 import retained_ff_view
        analog,word=retained_ff_view(analog,word,successor['successor_low2'])
    output,source=successor['captured_output'],successor['source_analog']
    guard(matches(output,dict(address=PORT,width=2,value=0xFF,pc=STORE_PC))
        and type(output.get('proof'))is dict and type(source)is dict
        and output['proof'].get('source_analog_history_sha256')==digest(source)
        and type(source.get('captured_shutdown_zero')) is dict
        and matches(output['proof'],dict(program_serial=source['captured_shutdown_zero']['proof']['cycle_serial']+1,resource_id=0x99))
        and type(source.get('authored_configuration_word'))is int and source.get('authored_configuration_word')==0
        and source.get('partial_control_word')==dict(representative=0,known_mask=31,unknown_mask=0xFFE0),
          'later output lost its immutable actual zero source')
    expected=deepcopy(source);expected.update(authored_configuration_word=0xFF,
        mcu_shutdown_audio_ff_requests=1,captured_shutdown_audio_ff=output,
        partial_control_word=dict(representative=31,known_mask=31,unknown_mask=0xFFE0))
    guard(analog==expected and type(word)is int and word==0xFF,
          'later FF changed unrelated old histories or promoted reserved lanes')
    return deepcopy(source),actual_word


def append_ff(before):
    cursor = before[0]
    expected = before[:]
    expected[:2] = [cursor+1, cursor+1]
    slot = 2+2*(cursor&3)
    expected[slot:slot+2] = [PORT, 0xFF]
    return expected


def checked_publication(analog,word,request):
    """Validate an additive authority receipt before changing its shared bus."""
    hashes={'start_request_sha256','native_sleep_call_sha256','source_analog_history_sha256',
        'programming_history_sha256','shutdown_zero_history_sha256','predecessor_history_sha256'}
    scalars={'program_serial','resource_id','native_timer_entry','start_request_write_ordinal',
        'observed_write_count','device_tick','kernel_clock'}
    queues={'native_register_queue_before','native_register_queue_after'}
    guard(type(request)is dict and set(request)=={'address','width','value','pc','proof'}
        and matches(request,dict(address=PORT,width=2,value=0xFF,pc=STORE_PC)),
        'authority accepts only this one native queued H16 FF')
    p=request['proof']
    guard(type(p)is dict and set(p)==hashes|scalars|queues and all(is_sha(p.get(k))for k in hashes)
        and all(type(p.get(k))is int and 0<=p[k]<=0xFFFFFFFF for k in scalars)
        and p['program_serial']>=5 and p['resource_id']==0x99
        and 0<p['native_timer_entry']<0x100000 and p['native_timer_entry']&3==0
        and 0<p['start_request_write_ordinal']<=p['observed_write_count'],
        'authority receipt has malformed resource/request/wait provenance')
    guard(type(analog)is dict and 'captured_shutdown_audio_ff'not in analog
        and type(word)is int and word==0 and type(analog.get('authored_configuration_word'))is int
        and analog['authored_configuration_word']==0
        and analog.get('partial_control_word')==dict(representative=0,known_mask=31,unknown_mask=0xFFE0)
        and p['source_analog_history_sha256']==digest(analog)
        and type(analog.get('captured_shutdown_zero'))is dict
        and matches(analog['captured_shutdown_zero'].get('proof'), dict(cycle_serial=p['program_serial']-1)),
        'authority cannot replace an unknown bus, a missing delayed zero or an earlier FF')
    before,after=(p[k]for k in ('native_register_queue_before','native_register_queue_after'))
    guard(type(before)is list and type(after)is list and len(before)==len(after)==10
        and all(type(v)is int and 0<=v<=0xFFFFFFFF for v in before+after)
        and before==analog['captured_shutdown_zero'].get('proof',{}).get('native_register_queue_after')
        and before[0] == before[1] < 0xFFFFFFFF, 'authority lost the actual prior delayed-zero queue')
    guard(after==append_ff(before),'authority cannot account for another/missing native queue item')
    return deepcopy(request)
