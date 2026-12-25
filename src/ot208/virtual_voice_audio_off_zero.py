"""One labelled virtual full-zero input after the real voice cleanup outputs."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .voice_dac_route_requests import checked_analog_record,_digest,_matches,_uint,_sha
from .opaque_voice_dac_shutdown import checked_zero_record,KEY as ZERO_KEY
from .opaque_vapdn_route_update import QUEUED_TAG
from .opaque_analog_audio_power_read import WINDOWS,COPIES
from . import sim_call_audio_idle

ADDRESS,READ_PC,FRAME_SP=0x80500208,0x080D8EE8,0x40005C14
NEXT_AFE_READ_PC=0x080D8EF8
TAG='virtual-post-voice-audio-off-zero-v1'
REQUEST_KEYS={'tag','address','width','value','pc','device_tick','kernel_clock','registers','cpsr','native_frame',
    'queued_output_sha256','post_analog_sha256','zero_request_sha256','voice13_request_sha256','code_sha256'}


def _guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 virtual post-voice audio-off zero: '+detail)


class VirtualVoiceAudioOffZero:
    def __init__(self,image,*,memory_read,registers,cpsr,source_snapshot,authored_word,device_clock,enabled=False):
        if type(image)is not bytes or len(image)!=0x400000 or sha256(image).hexdigest()!=UNLOCKED_IMAGE_SHA256:
            raise ValueError('Virtual post-voice zero requires the verified external unlocked image')
        if type(enabled)is not bool or any(not callable(c)for c in
                (memory_read,registers,cpsr,source_snapshot,authored_word,device_clock)):
            raise ValueError('Virtual post-voice zero requires boolean selection and actual native source callbacks')
        self._image,self.enabled=image,enabled
        self._read,self._regs,self._cpsr,self._source=memory_read,registers,cpsr,source_snapshot
        self._word,self._clock=authored_word,device_clock
        self._request=None

    @property
    def sequence_pending(self):return False  # The selected value is explicit virtual input, not an opaque CPU value.

    def _ordinary(self,address,size):
        _guard(_uint(address)and type(size)is int and size>0 and any(a<=address<address+size<=b for a,b in
            ((0,0x100000),(0x08000000,0x08400000),(0x40000000,0x4000A000))),
            'source is outside ordinary memory; no additional peripheral read is allowed')
        data=self._read(address,size)
        _guard(type(data)in(bytes,bytearray,memoryview)and len(data)==size,'native source bytes are incomplete')
        return bytes(data)

    def _code(self,live=False):
        hashes=[]
        for address,size in WINDOWS:
            raw=self._image[address-0x08000000:address-0x08000000+size]
            _guard(not live or self._ordinary(address,size)==raw,'native zero-branch/caller code changed')
            hashes.append(sha256(raw).hexdigest())
        for address,source,size in COPIES:
            raw=self._image[source-0x08000000:source-0x08000000+size]
            _guard(not live or self._ordinary(address,size)==raw,'copied native caller/thunk changed')
            hashes.append(sha256(raw).hexdigest())
        return hashes

    def _get_source(self):
        try:return self._source()
        except ValueError as exc:raise Trap('Virtual post-voice input lost its validated primary output owner')from exc

    def _records(self, s=None):
        if s is None:s=self._get_source()
        _guard(type(s)is dict and set(s)=={'queued_output','post_analog_sha256','vapdn_word','analog'},
            'the compact actual queued25/zero source is absent')
        row=s['queued_output']
        if row is None:
            _guard(s['post_analog_sha256']is None,'an earlier context cannot import a missing future output hash')
            return s,None,None,None
        _guard(type(row)is dict and set(row)=={'address','width','value','pc','proof'}
            and _matches(row,dict(address=0x8050010C,width=2,value=0x25,pc=0x080D8EAA))
            and type(row.get('proof'))is dict and row['proof'].get('tag')==QUEUED_TAG
            and _sha(s['post_analog_sha256']),'the actual canonical queued25 output is missing or malformed')
        p=row['proof']
        _guard(_uint(p.get('device_tick'),0xFFFFFFFFFFFFFFFF)and _sha(p.get('producer_sha256'))
            and type(p.get('registers'))is tuple and len(p['registers'])==16 and all(_uint(v)for v in p['registers'])
            and type(p.get('native_frame'))is tuple and len(p['native_frame'])==18 and all(_uint(v)for v in p['native_frame'])
            and type(p.get('register_queue'))is tuple and len(p['register_queue'])==10 and all(_uint(v)for v in p['register_queue'])
            and type(p.get('am_queue'))is tuple and len(p['am_queue'])==20 and all(_uint(v)for v in p['am_queue'])
            and p['am_queue'][:2]==(2,0)and p['register_queue'][0]==p['register_queue'][1]>0
            and p['am_queue'][2]==p['am_queue'][3]>0 and p.get('flags_hex')=='0000000001000000'
            and type(p.get('task'))is dict,'queued25 lost its typed copied-frame/queue/task source')
        analog=s['analog'];zero=checked_zero_record(analog.get(ZERO_KEY))if type(analog)is dict else None
        voice=checked_analog_record(analog.get('captured_voice_dac_route_request'))if type(analog)is dict else None
        _guard(zero is not None and voice is not None
            and _matches(analog,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,documented_rw_control_mask=31))
            and _matches(analog.get('partial_control_word'),dict(known_mask=31,unknown_mask=65504))
            and zero['proof']['voice_analog_request_sha256']==_digest(voice),
            'the genuine native13/zero receipts or physical uncertainty changed')
        return s,p,zero,voice

    @staticmethod
    def _entry_valid(regs,flags,parent):
        return(type(regs)is tuple and len(regs)==16 and all(_uint(v)for v in regs)
            and regs[:3]==(0x80000300,0x80500200,0)and regs[3:8]==(FRAME_SP,0x45B74,0x45B64,0,0)
            and regs[8:13]==parent['registers'][8:13]and regs[13:16]==(FRAME_SP,0x080D9785,READ_PC)
            and type(flags)is int and flags==0x20000033)

    def read_override(self,address,width,*,pc=None,sp=None,r2=None):
        if not self.enabled or address!=ADDRESS or pc!=READ_PC:return None
        _guard(self._request is None,'this one virtual full-zero input is already spent')
        source=self._get_source()
        if type(source) is dict and 'call_idle' in source:
            if source['call_idle'] is None:return None
            self._request=sim_call_audio_idle.capture(self,address,width,pc,sp,r2,source)
            return 0
        s,parent,zero,voice=self._records(source)
        if parent is None:return None  # Earlier requests keep their existing strict/known owners.
        word=self._word();vapdn=s['vapdn_word'];regs=tuple(self._regs(n)for n in range(16));flags=self._cpsr();tick=self._clock()
        _guard(type(width)is int and width==2 and type(address)is int and type(pc)is int
            and self._entry_valid(regs,flags,parent)
            and(sp is None or type(sp)is int and sp==FRAME_SP)and(r2 is None or type(r2)is int and r2==0)
            and type(word)is tuple and len(word)==2 and all(type(v)is int for v in word)and word==(0,31)
            and type(vapdn)is tuple and len(vapdn)==2 and all(type(v)is int for v in vapdn)and vapdn==(0x25,0x3F)
            and _uint(tick,0xFFFFFFFFFFFFFFFF)and tick>parent['device_tick']
            and _matches(s['analog'],dict(authored_configuration_word=0))
            and _matches(s['analog']['partial_control_word'],dict(representative=0))
            and _digest(s['analog'])==s['post_analog_sha256'],
            'the selected input requires this actual fresh zero/queued25 native cleanup read')
        frame=struct.unpack('<18I',self._ordinary(FRAME_SP,0x48));task=parent['task'];tcb=task.get('tcb')
        _guard(frame==parent['native_frame']
            and self._ordinary(0x45B7C,40)==struct.pack('<10I',*parent['register_queue'])
            and self._ordinary(0x45BAC,80)==struct.pack('<20I',*parent['am_queue'])
            and self._ordinary(0x45B74,8).hex()==parent['flags_hex']
            and _uint(tcb)and 4<=tcb<tcb+0x84<=0x100000 and not tcb&3
            and self._ordinary(0x40006594,4)==tcb.to_bytes(4,'little')
            and self._ordinary(tcb+12,12).hex()==task.get('header_hex')
            and int.from_bytes(self._ordinary(tcb+0x5C,4),'little')==task.get('entry')
            and int.from_bytes(self._ordinary(tcb+0x80,4),'little')==tcb,
            'the real queued25 frame/task/AM/flags no longer own the fresh read')
        code=self._code(True)
        self._request=dict(tag=TAG,address=address,width=width,value=0,pc=pc,device_tick=tick,
            kernel_clock=int.from_bytes(self._ordinary(0x40005ED8,4),'little'),registers=regs,cpsr=flags,native_frame=frame,
            queued_output_sha256=_digest(s['queued_output']),post_analog_sha256=s['post_analog_sha256'],
            zero_request_sha256=_digest(zero),voice13_request_sha256=_digest(voice),code_sha256=code)
        return 0  # Explicit virtual all-zero sample; physical upper11/readback remain UNKNOWN.

    def snapshot(self):
        classification='DELIBERATE VIRTUAL single post-voice full-zero sample; physical readback UNKNOWN'
        if self._request is not None and self._request.get('tag') == sim_call_audio_idle.TAG:
            classification='DELIBERATE VIRTUAL single SIM call idle sample; physical readback UNKNOWN'
        if self._request is not None and self._request.get('tag') == sim_call_audio_idle.GAME_TAG:
            classification='DELIBERATE VIRTUAL single game-start idle sample; physical readback UNKNOWN'
        if self._request is not None and self._request.get('tag') == sim_call_audio_idle.PREVIEW_TAG:
            classification='DELIBERATE VIRTUAL single preview-end idle sample; physical readback UNKNOWN'
        if self._request is not None and self._request.get('tag') == sim_call_audio_idle.GAME_EXIT_TAG:
            classification='DELIBERATE VIRTUAL single F1 exit idle sample; physical readback UNKNOWN'
        return dict(enabled=self.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            classification=classification,
            supplied_virtual_inputs=int(self._request is not None),captured_input=deepcopy(self._request),sequence_pending=False,
            authority_known_mask=31,authority_unknown_mask=65504,
            effects='one selected input only; no authority mutation, IRQ, acknowledgement, engine completion or sound')

    def validate_state(self):
        def valid(ok):
            if not ok:raise ValueError('Invalid virtual post-voice audio-off zero input history')
        valid(type(self.enabled)is bool)
        if self._request is None:return
        row=self._request
        if type(row) is dict and row.get('tag') in sim_call_audio_idle.IDLE_TAGS:
            try:
                source=self._get_source()
                sim_call_audio_idle.guard(type(source) is dict, 'retained source must be a record')
                sim_call_audio_idle.retained(row,source.get('call_idle'),
                    tag=source.get('idle_tag', sim_call_audio_idle.TAG))
            except Trap as exc:
                raise ValueError('Invalid SIM call audio idle input history') from exc
            valid(self.enabled and row['device_tick'] <= self._clock() and row['code_sha256'] == self._code(False))
            return
        valid(self.enabled and type(row)is dict and set(row)==REQUEST_KEYS
            and _matches(row,dict(tag=TAG,address=ADDRESS,width=2,value=0,pc=READ_PC))
            and _uint(row['device_tick'],0xFFFFFFFFFFFFFFFF)and row['device_tick']<=self._clock()
            and _uint(row['kernel_clock'])and all(_sha(row[k])for k in
                ('queued_output_sha256','post_analog_sha256','zero_request_sha256','voice13_request_sha256')))
        try:s,parent,zero,voice=self._records()
        except Trap as exc:raise ValueError('Virtual post-voice input lost its actual retained output ancestry')from exc
        valid(parent is not None and row['device_tick']>parent['device_tick']
            and self._entry_valid(row['registers'],row['cpsr'],parent)
            and type(row['native_frame'])is tuple and row['native_frame']==parent['native_frame']
            and all(_uint(v)for v in row['native_frame'])
            and row['queued_output_sha256']==_digest(s['queued_output'])and row['post_analog_sha256']==s['post_analog_sha256']
            and row['zero_request_sha256']==_digest(zero)and row['voice13_request_sha256']==_digest(voice)
            and type(row['code_sha256'])is list and row['code_sha256']==self._code(False))
