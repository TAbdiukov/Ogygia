"""Discard upper11 at native no-output cleanup, then retain the CPU zero."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .voice_dac_route_requests import checked_analog_record,_digest,_matches,_uint,_sha

ADDRESS,READ_PC,STORE_PC,GATE_PC=0x80500208,0x08183F62,0x08183FD6,0x08183FDC
PATH=(0x08183F64,0x08183F66,0x08183F6A,0x08183F6C,0x08183F6E,0x08183F70,
    0x08183FBC,STORE_PC,0x08183FD8,0x08183FDA,GATE_PC)
WINDOW=(0x08183F56,0x90)
KNOWN_MASK,UNKNOWN_MASK=0x1F,0xFFE0
TAG='native-voice-dac-no-output-zero-v1'
KEY='captured_voice_dac_shutdown_zero_request'


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 opaque voice-DAC shutdown: '+detail)


def _context_valid(context,entry):
    if not(type(context)is dict and set(context)=={'task','am_queue','register_queue','flags_hex'}):return False
    task=context['task'];am=context['am_queue'];queue=context['register_queue'];sp=entry[13]
    return(type(task)is dict and set(task)=={'tcb','header','stack_base','stack_size','entry','self_link'}
        and all(_uint(v)for k,v in task.items()if k!='header')and task['header']==b'KSATL1AUDIO\0'.hex()
        and 0<task['tcb']<task['tcb']+0x84<=0x100000 and not task['tcb']&3
        and task['entry']==0x081D79C9 and task['self_link']==task['tcb']
        and task['stack_base']==entry[10]and 0x40000000<=task['stack_base']<=sp<sp+80
            <=task['stack_base']+task['stack_size']<=0x4000A000
        and type(am)is tuple and len(am)==20 and all(_uint(v)for v in am)
        and am[:2]==(2,0)and am[2]==am[3]>0
        and am[4+2*((am[3]-1)&7):6+2*((am[3]-1)&7)]==(0x080D97F5,0)
        and type(queue)is tuple and len(queue)==10 and all(_uint(v)for v in queue)
        and queue[0]==queue[1]>0 and all(queue[2+2*n:4+2*n]==(ADDRESS,0x13)for n in range(4))
        and context['flags_hex']=='0000000001000000')


def checked_zero_record(request):
    _guard(type(request)is dict and set(request)=={'address','width','value','pc','proof'}
        and _matches(request,dict(address=ADDRESS,width=2,value=0,pc=STORE_PC)),
        'only the actual native halfword zero command may be retained')
    p=request['proof'];keys={'tag','source_sha256','source_analog_history_sha256','voice_route_request_sha256',
        'voice_analog_request_sha256','read_device_tick','device_tick','entry_registers','entry_cpsr',
        'native_frame','native_context','native_code_sha256'}
    _guard(type(p)is dict and set(p)==keys and p.get('tag')==TAG
        and all(_sha(p.get(k))for k in('source_sha256','source_analog_history_sha256',
            'voice_route_request_sha256','voice_analog_request_sha256','native_code_sha256'))
        and _uint(p.get('read_device_tick'),0xFFFFFFFFFFFFFFFF)and _uint(p.get('device_tick'),0xFFFFFFFFFFFFFFFF)
        and p['read_device_tick']<=p['device_tick']and _uint(p.get('entry_cpsr'))
        and p['entry_cpsr']&0x1FFFFFFF==0x33
        and type(p.get('entry_registers'))is tuple and len(p['entry_registers'])==15
        and all(_uint(v)for v in p['entry_registers'])
        and p['entry_registers'][:3]==(0xFFFFFFFF,0x80500200,1)
        and p['entry_registers'][3]==p['entry_registers'][13]
        and p['entry_registers'][4:7]==(0x45BA4,0x80500100,0)
        and type(p.get('native_frame'))is tuple and len(p['native_frame'])==20
        and all(_uint(v)for v in p['native_frame'])and p['native_frame'][4]&0xFFFF==0xFFFF
        and p['native_frame'][13]==0x080E9673 and _context_valid(p.get('native_context'),p['entry_registers']),
        'the actual zero lost its typed native no-output/code/frame ancestry')
    return deepcopy(request)


def checked_zero_publication(current,word,request):
    record=checked_zero_record(request)
    _guard(_matches(current,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        authored_configuration_word=0x13,documented_rw_control_mask=KNOWN_MASK,mcu_voice_dac_route_requests=1))
        and _matches(current.get('partial_control_word'),dict(representative=0x13,known_mask=KNOWN_MASK,
            unknown_mask=UNKNOWN_MASK))and type(word)is int and word==0x13 and KEY not in current,
        'zero publication requires its unchanged actual13 source and unknown upper11')
    checked_analog_record(current.get('captured_voice_dac_route_request'))
    _guard(record['proof']['source_analog_history_sha256']==_digest(current),
        'the actual CPU zero is detached from its pre-output analog source')
    return record


def _retains(current,source):
    """Retain owned old records as other separately validated outputs append."""
    if type(current)is not dict or type(source)is not dict:return False
    growing={'mcu_shutdown_cycle_low2_clears','mcu_keytone_cycle_outputs'}
    for key,value in source.items():
        if key in('authored_configuration_word','partial_control_word'):continue
        if key not in current:return False
        now=current.get(key)
        if type(value)is list:
            if type(now)is not list or len(now)<len(value)or now[:len(value)]!=value:return False
        elif key in growing:
            if not(type(value)is int and type(now)is int and now>=value):return False
        elif type(now)is not type(value)or now!=value:return False
    return(_uint(current.get('authored_configuration_word'),0xFFFF)
        and _matches(current.get('partial_control_word'),dict(known_mask=KNOWN_MASK,unknown_mask=UNKNOWN_MASK))
        and _uint(current['partial_control_word'].get('representative'),KNOWN_MASK))


class OpaqueVoiceDACShutdown:
    hook_pcs=PATH

    def __init__(self,image,*,memory_read,registers,cpsr,source_snapshot,authored_word,record_zero,
                 device_clock,enabled=False):
        if type(image)is not bytes or len(image)!=0x400000 or sha256(image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Voice-DAC shutdown confinement requires the verified external unlocked image')
        if type(enabled)is not bool or any(not callable(c)for c in
            (memory_read,registers,cpsr,source_snapshot,authored_word,record_zero,device_clock)):
            raise ValueError('Voice-DAC shutdown requires boolean selection and explicit native/source callbacks')
        self._image,self.enabled=image,enabled
        self._read,self._regs,self._cpsr,self._sources=memory_read,registers,cpsr,source_snapshot
        self._authored,self._record,self._clock=authored_word,record_zero,device_clock
        self._issued=self._completed=self._board_store=self._global_store=self._published=False
        self._step=self._entry=self._flags=self._frame=self._source=self._receipt=self._last_pc=self._read_tick=None

    @property
    def sequence_pending(self):return self._step is not None

    @property
    def pending(self):return self.sequence_pending

    def _ordinary(self,address,size):
        _guard(_uint(address)and type(size)is int and size>0 and any(a<=address<address+size<=b for a,b in
            ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'proof sources must be bounded ordinary bytes')
        raw=self._read(address,size)
        _guard(type(raw)in(bytes,bytearray,memoryview)and len(raw)==size,'ordinary source is incomplete')
        return bytes(raw)

    def _code(self,live=True):
        address,size=WINDOW;raw=self._image[address-0x08000000:address-0x08000000+size]
        _guard(not live or self._ordinary(address,size)==raw,'native masked branches/zero/clobber code changed')
        return sha256(raw).hexdigest()

    def _word(self,expected):
        word=self._authored()
        return type(word)is tuple and len(word)==2 and all(type(v)is int for v in word)and word==(expected,KNOWN_MASK)

    def _source_records(self):
        s=self._sources()
        _guard(type(s)is dict and set(s)=={'route','analog'}and all(type(v)is dict for v in s.values()),
            'actual route/analog owners are absent')
        route,analog=s['route'],s['analog'];record=checked_analog_record(analog.get('captured_voice_dac_route_request'))
        _guard(_matches(route,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,mcu_vapdn_requests=1,
            mcu_analog_requests=1,known_mask=KNOWN_MASK,unknown_mask=UNKNOWN_MASK,sequence_pending=False))
            and route.get('captured_analog_request')==record and type(route.get('captured_route'))is dict
            and record['proof']['route_request_sha256']==_digest(route['captured_route'])
            and _matches(analog,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
                documented_rw_control_mask=KNOWN_MASK,mcu_voice_dac_route_requests=1))
            and _matches(analog.get('partial_control_word'),dict(known_mask=KNOWN_MASK,unknown_mask=UNKNOWN_MASK)),
            'the actual first13/route ownership or reserved uncertainty changed')
        return s

    def _context(self,sp):
        _guard(_uint(sp)and not sp&3 and 0x40000000<=sp<sp+80<=0x4000A000,'invalid ordinary native frame')
        tcb=int.from_bytes(self._ordinary(0x40006594,4),'little')
        _guard(0<tcb<tcb+0x84<=0x100000 and not tcb&3,'invalid native task pointer')
        raw=self._ordinary(tcb,0x84)
        task=dict(tcb=tcb,header=raw[12:24].hex(),stack_base=int.from_bytes(raw[0x24:0x28],'little'),
            stack_size=int.from_bytes(raw[0x30:0x34],'little'),entry=int.from_bytes(raw[0x5C:0x60],'little'),
            self_link=int.from_bytes(raw[0x80:0x84],'little'))
        am=tuple(struct.unpack('<20I',self._ordinary(0x45BAC,80)))
        queue=tuple(struct.unpack('<10I',self._ordinary(0x45B7C,40)));flags=self._ordinary(0x45B74,8).hex()
        context=dict(task=task,am_queue=am,register_queue=queue,flags_hex=flags)
        _guard(_context_valid(context,self._entry),'actual no-output task/drained13 queue/remaining-tone state changed')
        return context

    def _live(self):
        current=self._source_records()
        _guard(current['route']==self._source['route']and self._ordinary(self._entry[13],80)==self._frame
            and self._context(self._entry[13])==self._source['native_context'],
            'the actual native frame/queue/route changed during unknown-lane confinement')
        if self._published:
            _guard(current['analog'].get(KEY)==self._receipt and _retains(current['analog'],self._source['analog'])
                and self._word(0),'actual zero publication/unknown upper11 changed')
        else:
            _guard(current['analog']==self._source['analog']and self._word(0x13),
                'actual13 source changed before the native zero output')

    def read_override(self,address,width,*,pc=None,sp=None,r2=None):
        if self.sequence_pending:_guard(False,'no additional device read belongs to this unknown-lane sequence')
        if not self.enabled or address!=ADDRESS or pc!=READ_PC or self._issued:return None
        _guard(type(width)is int and width==2 and type(pc)is int,'only the original H16 discarded-lane consumer is proved')
        s=self._source_records();entry=tuple(self._regs(n)for n in range(15));flags=self._cpsr();tick=self._clock()
        _guard(all(_uint(v)for v in entry)and self._regs(15)==READ_PC and entry[:3]==(0xFFFFFFFF,0x80500200,1)
            and entry[3]==entry[13]and entry[4:7]==(0x45BA4,0x80500100,0)
            and(sp is None or type(sp)is int and sp==entry[13])and(r2 is None or type(r2)is int and r2==entry[2])
            and _uint(flags)and flags&0x1FFFFFFF==0x33 and _uint(tick,0xFFFFFFFFFFFFFFFF)
            and self._word(0x13)
            and _matches(s['analog'],dict(authored_configuration_word=0x13))
            and _matches(s['analog']['partial_control_word'],dict(representative=0x13))and KEY not in s['analog'],
            'actual no-output operands, known13 source or entry flags changed')
        frame=self._ordinary(entry[13],80)
        _guard(int.from_bytes(frame[0x10:0x12],'little')==0xFFFF
            and int.from_bytes(frame[0x34:0x38],'little')==0x080E9673,'native signed no-output local/return changed')
        # Only host proof storage is tentative; no CPU, RAM, clock or IRQ change.
        self._entry=entry
        try:context=self._context(entry[13]);self._code()
        except BaseException:self._entry=None;raise
        self._frame,self._flags,self._read_tick=frame,flags,tick
        self._source=dict(deepcopy(s),native_context=context)
        self._issued,self._step=True,0
        return 0x13  # Representative only: all2048 upper11 patterns take the same path.

    def observe_instruction(self,pc,*,r0=None,r1=None,r2=None,cpsr=None,sp=None):
        if not self.sequence_pending:return
        step=self._step;expected=list(self._entry);expected[0]=0x14 if step==10 else 0x13
        expected[2]=(self._entry[2]if step==0 else 0xC0000000 if step<=3 else 0x30000000 if step==4 else 0)
        flags=self._flags if step==0 else 0x80000033 if step<=3 else 0x20000033 if step in(4,10)else 0x60000033
        _guard(all(type(v)is int for v in(pc,r0,r1,r2,cpsr,sp))and pc==PATH[step]and self._regs(15)==pc
            and tuple(self._regs(n)for n in range(15))==tuple(expected)
            and(r0,r1,r2,sp)==(expected[0],expected[1],expected[2],expected[13])and cpsr==flags,
            'unknown upper11 escaped the native masks/zero/clobber sequence')
        self._code();self._live()
        if step>=8:_guard(self._board_store and self._global_store and self._published,'actual native zero lacks both store observations')
        self._last_pc=pc
        if step==len(PATH)-1:self._completed,self._step=True,None
        else:self._step+=1

    def _store(self,kind,address,width,value,pc):
        _guard(self.sequence_pending and self._step==8 and all(type(v)is int for v in(address,width,value,pc))
            and(address,width,value,pc)==(ADDRESS,2,0,STORE_PC)and self._regs(15)==pc,
            'only the actual H16 zero store belongs to this native read')
        expected=list(self._entry);expected[0]=0x13;expected[2]=0
        _guard(tuple(self._regs(n)for n in range(15))==tuple(expected)and self._cpsr()==0x60000033,
            'native zero store registers/flags changed after the instruction observation')
        self._live();field='_board_store'if kind=='board'else'_global_store'
        _guard(getattr(self,field)is False,'a store observer replayed the same native zero')
        setattr(self,field,True)
        if self._board_store and self._global_store:
            route=self._source['route'];proof=dict(tag=TAG,source_sha256=_digest(self._source),
                source_analog_history_sha256=_digest(self._source['analog']),
                voice_route_request_sha256=_digest(route['captured_route']),
                voice_analog_request_sha256=_digest(route['captured_analog_request']),
                read_device_tick=self._read_tick,device_tick=self._clock(),entry_registers=self._entry,
                entry_cpsr=self._flags,native_frame=struct.unpack('<20I',self._frame),
                native_context=deepcopy(self._source['native_context']),native_code_sha256=self._code())
            record=dict(address=ADDRESS,width=2,value=0,pc=STORE_PC,proof=proof)
            _guard(self._record(request=record)is True,'the dedicated native-zero authority rejected the actual output')
            self._receipt,self._published=record,True

    def write_override(self,address,width,value,*,pc,sp=None):
        if not self.sequence_pending:return False
        self._store('board',address,width,value,pc);return True

    def observe_guest_write(self,address,width,value,*,pc):
        if self.sequence_pending:self._store('global',address,width,value,pc)

    def snapshot(self):
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,address=ADDRESS,read_pc=READ_PC,
            store_pc=STORE_PC,clobber_gate=GATE_PC,issued=self._issued,completed=self._completed,
            sequence_pending=self.sequence_pending,board_store_validated=self._board_store,
            global_store_observed=self._global_store,published=self._published,
            captured_source=deepcopy(self._source),captured_zero_request=deepcopy(self._receipt),
            known_mask=KNOWN_MASK if self._published else 0,unknown_mask=UNKNOWN_MASK if self._published else 0xFFFF,
            representative=0 if self._published else None,
            effects='native masked branch and CPUzero only; no physical power/status/IRQ/sample/completion')

    trace_snapshot=snapshot

    def validate_state(self):
        def valid(ok):
            if not ok:raise ValueError('Invalid native voice-DAC shutdown confinement history')
        valid(all(type(v)is bool for v in(self.enabled,self._issued,self._completed,self._board_store,self._global_store,self._published)))
        if not self._issued:
            valid(not any((self._completed,self._board_store,self._global_store,self._published))and all(v is None for v in
                (self._step,self._entry,self._flags,self._frame,self._source,self._receipt,self._last_pc,self._read_tick)));return
        valid(self.enabled and self._completed and self._step is None and self._last_pc==GATE_PC
            and self._board_store and self._global_store and self._published
            and type(self._source)is dict and set(self._source)=={'route','analog','native_context'}
            and type(self._frame)is bytes and len(self._frame)==80)
        try:
            record=checked_zero_record(self._receipt);p=record['proof'];s=self._source_records()
            checked_zero_publication(self._source['analog'],0x13,record)
        except Trap as exc:raise ValueError('Voice-DAC zero lost its owned native source')from exc
        valid(s['route']==self._source['route']and _retains(s['analog'],self._source['analog'])
            and s['analog'].get(KEY)==record and p['source_sha256']==_digest(self._source)
            and p['voice_route_request_sha256']==_digest(s['route']['captured_route'])
            and p['voice_analog_request_sha256']==_digest(s['route']['captured_analog_request'])
            and p['entry_registers']==self._entry and p['entry_cpsr']==self._flags
            and p['native_frame']==struct.unpack('<20I',self._frame)
            and p['native_context']==self._source['native_context']and p['read_device_tick']==self._read_tick
            and p['device_tick']<=self._clock()and p['native_code_sha256']==self._code(False))
