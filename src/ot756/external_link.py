"""Opt-in virtual external processor service for the original indexed bus.

Original instructions upload, install IRQ10, dispatch replies and signal waits.
The processor identity, physical timing and wire replies are UNKNOWN. Readiness,
zero-status replies, requested-mode completion63 and reset63/mode1 are virtual policy;
this component never writes guest RAM or invokes a firmware callback.
"""
from copy import deepcopy
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256
from . import camera as camera_policy

POLICY = 'ot756-external-link-available-service-v3'
SOURCE, OWNER = 10, 'external-link'
STATUS, STREAM, INDEX, DATA = 0x02000000, 0x02080000, 0x02100000, 0x02180000
BOOT_DESCRIPTOR, FIRMWARE_SOURCE, FIRMWARE_WORDS = 0x03BBC10C, 0x03BBD84C, 0x16651
# (source, number of halfwords, native destination index).
BOOT_SEGMENTS = ((0x03BBC116,128,128),(0x03BBC21C,112,256),
    (0x03BBC302,47,368),(0x03BBC366,275,415),(0x03BBC592,33,690),
    (0x03BBC5DA,2221,768),(0x03BBD73A,10,16240),
    (0x03BBD754,16,2989),(0x03BBD77A,104,10128))
# Virtual double-buffer allocation. These are processor-local indices, not ARM
# addresses or recovered hardware values. A completed native chunk is reusable.
BUFFER_BASES, BUFFER_WORDS = (0x1000, 0x2000), 0x100
LAYOUT = {0x3F00:BUFFER_BASES[0],0x3F01:BUFFER_BASES[1],
          0x3F02:BUFFER_WORDS,0x3F03:BUFFER_WORDS}
# Remaining native mode/shadow words have declared virtual reset zero. They
# are stored configuration inputs, not presence, readiness or transfer flags.
CONFIG_INDICES = tuple(range(0x3F04,0x3F12))
CONFIG_WRITES = frozenset((0x3F08,0x3F09,0x3F0A,0x3F0B,0x3F0C,0x3F10))
# Native BBA394 request arguments and BBA55E reply lengths are separate.
COMMANDS = {0x02:(2,0),0x62:(1,1),0x66:(0,1),0x67:(2,1)}
REPLY_RECLEARS = {0x03B251E8:0x62,0x03B2502A:0x66,0x03B25F5E:0x67}
CODE = ((0x03B24BC0,0x340),(0x03B25000,0x9E),
        (0x03B251BE,0x402),(0x03B25F34,0x2F4),(0x03B2647E,0x1EA),
        (0x03BBA09A,0x5A0),(0x03BBAB48,0x38))
FIELDS = {'machine','firmware','phase','index','boot_segment','boot_words',
    'firmware_words','transfer','metadata','arguments','reply','event',
    'pending','irq_asserted','reset_low','probes','commands','resets',
    'notifications','acknowledgements','event_responses','response_code','configuration','history','camera'}


class ExternalLink:
    def __init__(self, machine):
        self.machine = machine
        self.camera = camera_policy.VirtualCamera(machine)
        self.firmware = None  # Excluded immutable original-image identity cache.
        self.phase = 'reset'
        self.index = None
        self.boot_segment = self.boot_words = self.firmware_words = 0
        self.transfer = None
        self.metadata = None
        self.arguments = []
        self.reply = self.event = None
        self.pending = []
        self.irq_asserted = False
        self.reset_low = False
        self.probes = self.commands = self.resets = 0
        self.notifications = self.acknowledgements = self.event_responses = 0
        self.response_code = None
        self.configuration = {index:0 for index in CONFIG_INDICES}
        self.history = []

    @staticmethod
    def handles(address):
        return type(address) is int and (address in (STATUS,INDEX,DATA)
            or STREAM <= address < STREAM+0x20)

    def _fail(self, reason):
        raise Trap(f'OT756 external link: {reason}; {self.machine.context()}')

    def _clock(self):
        t = self.machine.board.timers
        return t.elapsed_ticks, t.epochs

    def _sound(self):
        from .sound import SoundChip
        value=getattr(self.machine.profile,'virtual_sound',True)
        if type(value)is not bool:self._fail('virtual_sound must be an exact boolean')
        if not value:return None
        sound=getattr(self.machine.board,'sound',None)
        if type(sound)is not SoundChip or sound.machine is not self.machine:
            self._fail('foreign sound processor owner')
        return sound

    def _arguments_valid(self,code,arguments):
        spec=self._spec(code)
        if spec is None:return False
        if code==0x21:return camera_policy.command_spec(code,arguments) is not None
        return type(arguments)is list and len(arguments)==spec[0]

    def _spec(self,code):
        if code in camera_policy.COMMANDS:return camera_policy.COMMANDS[code]
        if code in COMMANDS:return COMMANDS[code]
        from .sound import COMMANDS as SOUND_COMMANDS
        return SOUND_COMMANDS.get(code) if self._sound() is not None else None

    def _reply_words(self,code,words):
        spec=self._spec(code)
        if spec is None:return False
        if code in (0x40,0x44):return len(words)==1 and words[0] in (0,1)
        return words==[0]*spec[1]

    def _code(self, pc):
        m = self.machine
        image = m.firmware
        data, raw = getattr(image,'data',None), getattr(image,'file_data',None)
        immutable = type(image) is FirmwareImage and type(data) is bytes and data is raw
        if self.firmware is not None and (type(self.firmware) is not tuple
                or len(self.firmware)!=3 or image is not self.firmware[0]
                or data is not self.firmware[1] or raw is not self.firmware[2]):
            self._fail('original image backing changed')
        if self.firmware is None or not immutable:
            if (type(data) not in (bytes,bytearray) or type(raw) not in (bytes,bytearray)
                    or data != raw or sha256(raw).hexdigest()!=IMAGE_SHA256):
                self._fail('unsupported actual original image bytes')
            self.firmware = (image,data,raw)
        from .sound import CODE as SOUND_CODE
        spans=CODE+camera_policy.CODE+(SOUND_CODE if self._sound() is not None else ())
        span = next(((a,n) for a,n in spans if a<=pc<a+n),None)
        if span is None:self._fail('unowned original bus instruction')
        a,n = span
        if m.read(a,n) != data[a-0x03000000:a-0x03000000+n]:
            self._fail('original indexed driver/helper code changed')

    def _guard(self,address,width,*,write=False,value=None):
        m=self.machine;b=m.board;c=m.cpu
        if (getattr(b,'external_link',None) is not self or b.machine is not m
                or getattr(m.profile,'virtual_external_port',False) is not True
                or b.interrupts.owners.get(SOURCE)!=OWNER
                or bool(b.interrupts.causes&(1<<SOURCE))!=self.irq_asserted
                or m.pending is not None or c.cpsr&31!=0x13
                or type(width) is not int or width not in (2,4)
                or not self.handles(address)):
            self._fail('typed opt-in owner, SVC mode or width')
        lease=m.device_transaction
        if lease is not None and (not write or type(lease) is not tuple
                or len(lease)!=3 or lease[0] is not b
                or (lease[1],lease[2])!=(address,address+width)):
            self._fail('foreign hardware transaction')
        pc,sp=c.reg(15),c.reg(13)
        self._code(pc)
        from .machine import COPY_RANGES,LOW_RAM_END,MAIN_RAM_END
        if (type(sp) is not int or sp&3
                or not any(a<=sp<sp+4<=z for a,z in ((0,LOW_RAM_END),(0x03000000,MAIN_RAM_END)))
                or any(sp<a+n and a<sp+4 for a,_,n in COPY_RANGES)
                or not any(r.base<=sp and sp+4<=r.base+r.size
                    and 'r' in r.permissions and 'w' in r.permissions for r in m.memory.descriptors)):
            self._fail('ordinary aligned native stack extent')
        if c.cpsr&32:
            instruction=int.from_bytes(m.read(pc,2),'little')
            if instruction&0xF000!=0x8000 or bool(instruction&0x800)==write or width!=2:
                self._fail('original halfword instruction direction/width')
            register=instruction&7
            effective=(c.reg((instruction>>3)&7)+2*((instruction>>6)&31))&0xFFFFFFFF
            if effective!=address or write and value!=c.reg(register)&0xFFFF:
                self._fail('original instruction address/source operand')
        else:
            upload=(pc==0x03BBAB50 and write and width==4 and c.reg(1)==STREAM
                    and not address&3 and STREAM<=address<STREAM+0x20
                    and value==c.reg(3+(address-STREAM)//4))
            camera_read=(pc==0x03BBAB68 and not write and width==4 and c.reg(1)==STREAM
                    and not address&3 and STREAM<=address<STREAM+0x20
                    and self.camera.read_cursor is not None)
            if not(upload or camera_read):
                self._fail('original ARM eight-word stream instruction')
        if write and (type(value) is not int or not 0<=value<1<<(8*width)):
            self._fail('store value exceeds original width')
        self._structure()
        return pc

    def _journal(self,kind,**fields):
        ticks,epoch=self._clock()
        self.history.append(dict(kind=kind,ticks=ticks,epoch=epoch,**fields))
        self.history=self.history[-32:]
        trace_fields={('firmware_event' if key=='event' else key):value
                      for key,value in fields.items()}
        self.machine.trace('external_link',kind,policy=POLICY,ticks=ticks,epoch=epoch,**trace_fields)

    def _schedule(self,kind,code,words):
        if len(self.pending)>=8:self._fail('bounded completion queue full')
        ticks,epoch=self._clock()
        self.pending.append(dict(kind=kind,code=code,words=list(words),
            ticks=ticks,epoch=epoch,entries=self.machine.instruction_entries,
            pc=self.machine.cpu.reg(15)))

    def _camera_shadow_zero(self,pc,value):
        """Acknowledge the original camera shadow reset, without storage.

        The native B26FB2 setter has already changed its own cached byte.
        Reads of the overlapping3F03 upload descriptor retain LAYOUT semantics.
        """
        camera=self.camera
        pending_preview = (len(self.pending)==1 and self.pending[0]['kind']=='event'
                           and self.pending[0]['code']==0x23
                           and camera.owns_event(self.pending[0]['code'],self.pending[0]['words']))
        if (pc!=0x03B26FD2 or value!=0 or self.phase!='started'
                or camera.mode!=1 or camera.phase=='closed'
                or self.transfer is not None or self.metadata is not None or self.arguments
                or self.reply is not None or self.event is not None or self.pending and not pending_preview
                or self.response_code is not None or self.irq_asserted or self.reset_low
                or camera.read_cursor is not None or camera.read_limit is not None
                or camera.chunk_read_bytes or camera.pending_ack
                or camera.cancel_mask is not None or camera.response_words
                or camera.frame_kind is not None and camera.frame_offset!=camera.frame_size and not pending_preview):
            self._fail('camera shadow3F03 reset requires original mode1 zero store without active read')

    @staticmethod
    def _event_words(code,words,*,sound=False):
        return (camera_policy.event_words(code,words) or (code,words)==(1,[0]) or code==0x63 and len(words)==2
                and words[0]==0 and words[1] in (1,2,3)
                or sound and code==0x46 and len(words)==2 and words[0] in(1,2,3) and words[1] in(0,2))

    def available_probe(self,port):
        if (port is not self.machine.board.external_port or port.machine is not self.machine
                or self.phase!='reset' or port.stage!='configured'):
            self._fail('first available probe lacks its native configuration owner')
        self._code(self.machine.cpu.reg(15))
        self._structure()
        self.phase='probe';self.probes+=1
        self._journal('available_probe',value=8)
        return 8

    def observe_epoch(self):
        self._structure()
        ticks,epoch=self._clock()
        if (self.phase=='started' and not self.pending and self.reply is None and self.event is None
                and self.response_code is None and self.metadata is None and not self.arguments
                and self.transfer is None and not self.reset_low and not self.irq_asserted
                and self.camera.preview_due(ticks)):
            # The previous frame's real0505 completed before this saved virtual
            # deadline. Reuse its scalar generator, then publish on a later
            # positive device epoch through the ordinary metadata/IRQ path.
            self._schedule('event',*self.camera.advance_preview(ticks))
        if not self.pending or self.reply is not None or self.event is not None:return
        p=self.pending[0]
        if ticks<=p['ticks'] or epoch<=p['epoch'] or self.machine.instruction_entries<=p['entries']:return
        # Every fallible check precedes publication and the IRQ effect.
        if self.machine.board.interrupts.owners.get(SOURCE)!=OWNER:
            self._fail('source10 does not belong to the external link')
        packet=dict(code=p['code'],words=list(p['words']),cursor=0,
                    ticks=ticks,epoch=epoch)
        self.pending.pop(0)
        if p['kind']=='event':self.event=packet
        else:self.reply=packet
        self.notifications+=1;self.irq_asserted=True
        self.machine.board.interrupts.set_source(SOURCE,True,owner=OWNER)
        self._journal('notification',channel=p['kind'],code=p['code'],words=p['words'])

    def observe_pin_write(self,address,width,value):
        if address!=0x06008028:return
        pc=self.machine.cpu.reg(15)
        if pc not in (0x03B25490,0x03B2549E):return
        self._code(pc);self._structure()
        m=self.machine;c=m.cpu;b=m.board
        lease=m.device_transaction
        if (getattr(b,'external_link',None) is not self
                or getattr(m.profile,'virtual_external_port',False) is not True
                or c.cpsr&0x3F!=0x33 or m.pending is not None
                or lease is not None and (type(lease) is not tuple or len(lease)!=3
                    or lease[0] is not b or (lease[1],lease[2])!=(address,address+width))
                or c.reg(4)+8!=address or c.reg(0)!=value
                or m.read(0x0315F6E4,1)!=b'\x01'
                or width!=2 or value!=(3 if pc==0x03B25490 else 0x8003)):
            self._fail('native reset pin instruction/value')
        if self.phase!='started':self._fail('reset request before original processor launch')
        if pc==0x03B25490:
            if self.reset_low:self._fail('reset low phase repeated')
            self.reset_low=True
        else:
            if not self.reset_low:self._fail('reset rising phase without native low write')
            if self._sound() is not None:self._sound().reset_native()
            self.camera.reset_native()
            self._schedule('event',0x63,(0,1))
            self.reset_low=False;self.resets+=1
            self._journal('reset_request',event=0x63,words=[0,1])

    def _start_transfer(self,selector):
        from .sound import BUFFERS as SOUND_BUFFERS
        c=self.machine.cpu
        source,count=c.reg(4),c.reg(5)
        if self.transfer is not None:self._fail('previous native upload is unfinished')
        if self.phase=='upload':
            if self.boot_segment>=len(BOOT_SEGMENTS):self._fail('extra bootstrap upload')
            start,limit,index=BOOT_SEGMENTS[self.boot_segment]
            if (source,count,selector)!=(start,limit,index-1):
                self._fail('bootstrap descriptor source/count/index')
            kind='boot'
        elif (self.phase=='started' and self.firmware_words==FIRMWARE_WORDS
                and self._sound() is not None
                and selector in tuple(v-1 for v in SOUND_BUFFERS.values())):
            if self.reply is not None or self.event is not None or self.pending:
                self._fail('sound upload before its native command reply/previous notification')
            self.transfer=self._sound().begin_transfer(selector,source,count)
            return
        elif self.phase=='started':
            if (self.commands==0 or self.event is not None or self.reply is not None or self.pending
                    or selector not in tuple(v-1 for v in BUFFER_BASES)
                    or count!=min(BUFFER_WORDS,FIRMWARE_WORDS-self.firmware_words) or count<=0
                    or source!=FIRMWARE_SOURCE+2*self.firmware_words
                    or self.firmware_words+count>FIRMWARE_WORDS):
                self._fail('bounded native second-image upload source/count/index')
            kind='firmware'
        else:self._fail('stream upload before available probe')
        self.transfer=dict(kind=kind,source=source,count=count,cursor=0,index=selector)

    def _upload(self,value,width):
        t=self.transfer
        if t is not None and t['kind']=='sound':
            self._sound().upload(t,value,width);return
        if t is None or t['cursor']+width//2>t['count']:
            self._fail('stream write exceeds native upload extent')
        start=t['source']-0x03000000+2*t['cursor']
        if value.to_bytes(width,'little')!=self.machine.firmware.data[start:start+width]:
            self._fail('stream bytes differ from original native upload')
        t['cursor']+=width//2
        if t['cursor']==t['count']:
            if t['kind']=='boot':
                self.boot_words+=t['count'];self.boot_segment+=1;self.transfer=None
            else:self.firmware_words+=t['count']

    def read(self,address,width):
        self._guard(address,width)
        if address==STATUS:
            if width!=2:self._fail('status requires original halfword')
            return 8 if self.irq_asserted else 0
        if address==DATA:
            if width!=2 or self.index is None:self._fail('indexed read without native selector')
            from .sound import LAYOUT as SOUND_LAYOUT,BUFFERS as SOUND_BUFFERS
            sound=self._sound()
            if sound is not None and self.index in SOUND_LAYOUT:return SOUND_LAYOUT[self.index]
            if sound is not None and self.index in tuple(v-1 for v in SOUND_BUFFERS.values()):
                return sound.buffer_value(self.index)
            if self.index in LAYOUT:return LAYOUT[self.index]
            if self.index in self.configuration:return self.configuration[self.index]
            if self.index in tuple(v-1 for v in BUFFER_BASES):
                return self.camera.buffer_value(self.index) if self.camera.mode==1 else 0xFFFF
            if self.index==0x3F80:return 0  # Native command transport is idle until commit.
            if self.index==0x3FC0:return 0 if self.event is None else self.event['code']
            if self.index==0x3FA0:return 0 if self.reply is None else self.reply['code']
            self._fail(f'unsupported indexed input {self.index:#x}')
        if address==STREAM and width==2 and self.index in (0x3FA2,0x3FC2):
            packet=self.reply if self.index==0x3FA2 else self.event
            if packet is None or packet['cursor']>=len(packet['words']):
                self._fail('incoming stream lacks an owned unconsumed halfword')
            value=packet['words'][packet['cursor']];packet['cursor']+=1
            return value
        if (STREAM<=address<STREAM+0x20 and self.camera.read_cursor is not None
                and BUFFER_BASES[0]<=self.index<BUFFER_BASES[0]+BUFFER_WORDS):
            return self.camera.read_stream(width)
        self._fail('no other external-link read semantics')

    def write(self,address,width,value):
        pc=self._guard(address,width,write=True,value=value)
        if address==STATUS:
            if value==0x0909 and pc in (0x03B24E72,0x03B24CEE,0x03B24D00,0x03B24EDC):
                if pc==0x03B24E72:
                    if self.phase!='probe':self._fail('initial ACK outside native available probe')
                    self.phase='upload'
                elif not self.irq_asserted:
                    self._fail('native IRQ/query ACK has no asserted notification')
                self.irq_asserted=False;self.acknowledgements+=1
                self.machine.board.interrupts.set_source(SOURCE,False,owner=OWNER)
                self._journal('interrupt_ack',command=value)
                return
            if value==0x0505 and pc==0x03B273C2:
                self.camera.notify(self._clock()[0]);return
            if value==0x0505 and pc==0x03B256F4 and self._sound() is not None:
                if self.transfer is None or self.transfer['kind']!='sound':
                    self._fail('sound notification lacks its native chunk')
                self._sound().notify(self.transfer);self.transfer=None;return
            if value==0x0505 and pc in (0x03BBA2C0,0x03BBA31A):
                if self.transfer is None or self.transfer['kind']!='firmware' or self.transfer['cursor']!=self.transfer['count']:
                    self._fail('chunk notification before native second-image payload')
                self.transfer=None
                return
            self._fail('unsupported external command word/site')
        if address==INDEX:
            if width!=2:self._fail('selector requires halfword')
            if self.phase in ('reset','probe'):
                self._fail('indexed bus before original available-probe acknowledgement')
            if pc==0x03BBA200:self._start_transfer(value)
            if pc==0x03BBA340:
                self.camera.begin_read(value,self.machine.cpu.reg(2))
                self.index=value;return
            allowed={0x007F,0x3F12,0x3F80,0x3F81,0x3FA0,0x3FA2,0x3FC0,0x3FC2,0x3FE0,0x3FE1,*LAYOUT,*CONFIG_INDICES,*[v-1 for v in BUFFER_BASES]}
            if self._sound() is not None:
                from .sound import BUFFERS as SOUND_BUFFERS
                allowed.update(v-1 for v in SOUND_BUFFERS.values())
            if value not in allowed and not (self.transfer is not None and value==self.transfer['index']):
                self._fail(f'unimplemented native index {value:#06x}')
            self.index=value
            if value==0x3F81 and pc==0x03BBA39C:
                self.metadata=None;self.arguments=[]
            return
        if STREAM<=address<STREAM+0x20:
            if self.transfer is not None:
                self._upload(value,width);return
            if address!=STREAM or width!=2:self._fail('stream width/address outside owned upload')
            if self.index==0x3F81:
                if self.metadata is None or len(self.arguments)>=30:self._fail('request argument stream lacks native metadata or exceeds30')
                self.arguments.append(value);return
            if self.index==0x3FE1:
                if self.response_code in camera_policy.EVENTS:
                    self.camera.response_word(self.response_code,value);return
                self._fail('supported events have zero native response payload words')
            self._fail('unowned outgoing stream')
        if address!=DATA or width!=2 or self.index is None:self._fail('native indexed data requires selector/halfword')
        if self.index==0x3F03:
            self._camera_shadow_zero(pc,value)
            return
        if self.index==0x3F12:
            if self.phase not in ('upload','started'):self._fail('boot resource value before upload')
            return
        if self.index in CONFIG_WRITES:
            if not 0x03B25FD6<=pc<0x03B26228 or self.phase!='started':
                self._fail('stored shadow configuration outside original gain/flag helpers')
            self.configuration[self.index]=value
            return
        if self.index==0x007F:
            if (self.phase!='upload' or self.boot_segment!=len(BOOT_SEGMENTS)
                    or self.boot_words!=2946 or self.transfer is not None or value!=0x300):
                self._fail('processor launch before complete original descriptor upload')
            self._schedule('event',1,(0,))
            self.phase='started';self._journal('processor_start',words=self.boot_words)
            return
        from .sound import BUFFERS as SOUND_BUFFERS
        if self._sound() is not None and self.index in tuple(v-1 for v in SOUND_BUFFERS.values()):
            if self.transfer is None or self.transfer['kind']!='sound' or self.transfer['index']!=self.index:
                self._fail('sound buffer sequence without its actual native upload')
            self._sound().sequence(self.transfer,value);return
        if self.index in tuple(v-1 for v in BUFFER_BASES):
            if pc in(0x03B27516,0x03B2751E):
                if self.camera.cancel_mask in(1,2) and len(self.pending)>=8:
                    self._fail('camera retry cannot exceed the bounded completion queue')
                retry=self.camera.cancel_buffer(self.index,value)
                if retry is not None:self._schedule('event',*retry)
                return
            if pc==0x03B273B6:
                self.camera.acknowledge(self.index,value);return
            if self.transfer is None or self.transfer['kind']!='firmware' or self.transfer['cursor']!=self.transfer['count']:
                self._fail('buffer sequence before native chunk payload')
            return
        if self.index==0x3F81:
            if self.metadata is not None:self._fail('repeated command metadata without native selector reset')
            self.metadata=value;return
        if self.index==0x3F80:
            spec=self._spec(value)
            if (self.phase!='started' or spec is None or self.metadata!=0
                    or not self._arguments_valid(value,self.arguments) or self.reply is not None):
                self._fail(f'unsupported native command grammar opcode={value:#04x} metadata={self.metadata!r} arguments={self.arguments!r}')
            if value==2 and self.arguments!=[1,0x6651]:self._fail('initial second-image command arguments')
            if value==2 and (self.commands or self.firmware_words):self._fail('second-image command replay')
            if value!=2 and self.firmware_words!=FIRMWARE_WORDS:self._fail('application command before complete second-image upload')
            if value==0x62 and self.arguments[0] not in (1,2,3):self._fail('unsupported processor mode')
            if value==0x62 and (self.response_code==0x63
                    or self.event is not None and self.event['code']==0x63
                    or any(p['code']==0x62 and p['kind']=='reply'
                           or p['code']==0x63 and p['kind']=='event' for p in self.pending)):
                self._fail('previous mode completion is unfinished')
            if (value in camera_policy.COMMANDS or value==0x62) and (self.response_code in camera_policy.EVENTS
                    or self.event is not None and self.event['code'] in camera_policy.EVENTS
                    or any(p['code']in camera_policy.EVENTS and p['kind']=='event' for p in self.pending)):
                self._fail('previous camera metadata has not completed its native response')
            # Reserve the complete causal batch before either queue append.
            camera_restart = value == 0x20 and self.camera.configuration_emits_frame(self.arguments)
            if len(self.pending)+(2 if value in(0x62,0x22,0x25) or camera_restart else 1)>8:
                self._fail('bounded completion queue cannot hold the whole command batch')
            mode=self.arguments[0] if value==0x62 else None
            camera_event=None
            if value in camera_policy.COMMANDS:
                words,camera_event=self.camera.request(value,self.arguments)
            else:
                status=self._sound().request(value,self.arguments) if value in (0x40,0x44) else 0
                words=[status]*spec[1]
            if mode is not None:self.camera.select_mode(mode)
            self._schedule('reply',value,words)
            if mode is not None:self._schedule('event',0x63,(0,mode))
            if camera_event is not None:self._schedule('event',*camera_event)
            self.commands+=1;self._journal('command',opcode=value,arguments=list(self.arguments))
            if mode is not None:self._journal('mode_request',mode=mode)
            self.metadata=None;self.arguments=[]
            return
        if self.index in (0x3FA0,0x3FC0):
            packet=self.reply if self.index==0x3FA0 else self.event
            # Original B26580/BBA3D8 clears the consumed reply at BBA414.
            # These original parents repeat that zero store. Only their
            # matching consumed packet frames admit the redundant no-op.
            c=self.machine.cpu
            if (packet is None and self.index==0x3FA0 and value==0
                    and c.reg(14)==0x03B2659D and self.phase=='started'
                    and self.transfer is None):
                sp=c.reg(13)
                extent=0x4C if pc==0x03B2534C else 0x44
                from .machine import COPY_RANGES,LOW_RAM_END,MAIN_RAM_END
                if (not any(a<=sp<sp+extent<=z for a,z in ((0,LOW_RAM_END),(0x03000000,MAIN_RAM_END)))
                        or any(sp<a+n and a<sp+extent for a,_,n in COPY_RANGES)
                        or not any(r.base<=sp and sp+extent<=r.base+r.size
                            and 'r' in r.permissions and 'w' in r.permissions for r in self.machine.memory.descriptors)):
                    self._fail('redundant reply clear lacks its complete ordinary native frame')
                last=next((h['opcode'] for h in reversed(self.history) if h['kind']=='command'),None)
                receipt=next((h for h in reversed(self.history) if h['kind']=='reply_consumed'),None)
                halfword=lambda offset:int.from_bytes(self.machine.read(sp+offset,2),'little')
                if (pc==0x03B2534C and c.reg(4)==0x3FA0 and c.reg(7)==FIRMWARE_WORDS
                        and self.commands==1 and last==2 and self.firmware_words==0
                        and (receipt is None or receipt['code']==2 and receipt['words']==[])
                        and halfword(4)==halfword(0x48)==2
                        and halfword(0x44)==0):
                    return
                reclears={**REPLY_RECLEARS,**{
                    0x03B26842:0x29,0x03B26946:0x20,0x03B269FA:0x21,
                    0x03B26B06:0x21,0x03B26C26:0x21,0x03B26D86:0x21,
                    0x03B26D2A:0x22,0x03B26EFC:0x27,0x03B27014:0x24,
                    0x03B27100:0x25,0x03B27160:0x21,0x03B275B4:0x21,0x03B27660:0x28},**({0x03B25BDC:0x40,0x03B25D8E:0x44} if self._sound() is not None else {})}
                opcode=reclears.get(pc)
                if (opcode is not None and c.reg(5)==0x3FA0
                        and self.commands>=2 and self.firmware_words==FIRMWARE_WORDS
                        and receipt is not None and receipt['code']==opcode
                        and self._reply_words(opcode,receipt['words'])
                        and halfword(0)==opcode
                        and all(halfword(4+2*i)==word for i,word in enumerate(receipt['words']))
                        and halfword(0x40)==len(receipt['words'])):
                    return
            if value!=0 or packet is None or packet['cursor']!=len(packet['words']):
                self._fail('indexed acknowledgement before complete incoming payload')
            if self.index==0x3FA0:
                completion=None
                if packet['code']in(0x22,0x25):
                    code=0x23 if packet['code']==0x22 else 0x26
                    matches=[p for p in self.pending if p['kind']=='event' and p['code']==code
                             and self.camera.owns_event(code,p['words'])]
                    if len(matches)!=1:self._fail('consumed camera reply lacks its unique causal metadata')
                    completion=matches[0]
                if packet['code']==0x62:
                    request=next((r for r in reversed(self.history) if r['kind']=='mode_request'),None)
                    matches=[] if request is None else [p for p in self.pending
                        if p['kind']=='event' and p['code']==0x63 and p['words']==[0,request['mode']]
                        and p['pc']==0x03BBA3D4
                        and (p['ticks'],p['epoch'])==(request['ticks'],request['epoch'])]
                    if len(matches)!=1:self._fail('consumed mode reply lacks its unique causal completion')
                    completion=matches[0]
                # The completion cannot publish in this same epoch or before
                # the original reply-ACK instruction has retired.
                if completion is not None:
                    ticks,epoch=self._clock()
                    completion.update(ticks=ticks,epoch=epoch,
                        entries=self.machine.instruction_entries,pc=c.reg(15))
                self.reply=None
                self._journal('reply_consumed',code=packet['code'],words=list(packet['words']))
            else:
                if self.response_code is not None:self._fail('previous native event response is unfinished')
                self.response_code=self.event['code'];self.event=None
            return
        if self.index==0x3FE0:
            if (value not in ((1,0x63,*camera_policy.EVENTS,0x46) if self._sound() is not None else (1,0x63,*camera_policy.EVENTS))
                    or value!=self.response_code):self._fail('unsupported native event-response opcode/owner')
            if value in camera_policy.EVENTS:self.camera.finish_event(value)
            if value==0x63:self._finish_reset_mode()
            self.event_responses+=1;self.response_code=None;return
        self._fail('unsupported indexed store')

    def _finish_reset_mode(self):
        """Retire the reset's declared mode1 only with its native response.

        Firmware caches completion63's mode and can skip command62 entirely.
        No load, status read, notification or reset request establishes this
        readiness. An explicit62 already selected its mode and is unchanged.
        """
        if self.camera.mode is not None:return
        request=next((r for r in reversed(self.history)
                      if r['kind'] in ('reset_request','mode_request')),None)
        notice=next((r for r in reversed(self.history) if r['kind']=='notification'
                     and r['channel']=='event' and r['code']==0x63),None)
        if (request is None or request['kind']!='reset_request' or notice is None
                or notice['words']!=[0,1]):return
        # An older mode1 completion can precede a still-queued reset63. Its
        # response cannot retire that later reset's readiness.
        if any(p['kind']=='event' and p['code']==0x63 and p['pc']==0x03B2549E
               and (p['ticks'],p['epoch'])==(request['ticks'],request['epoch'])
               for p in self.pending):return
        ticks,epoch=self._clock()
        if not (request['ticks']<notice['ticks']<=ticks
                and request['epoch']<notice['epoch']<=epoch):
            self._fail('reset mode completion lacks a later native notification')
        self.camera.select_mode(1)

    def _structure(self):
        if set(vars(self))!=FIELDS:self._fail('serialized field grammar')
        sound=self._sound()
        if type(self.camera)is not camera_policy.VirtualCamera or self.camera.machine is not self.machine:
            self._fail('foreign native camera owner')
        try:self.camera.validate_state()
        except ValueError as error:self._fail(str(error))
        if sound is not None:
            try:sound.validate_state();sound.validate_transfer(self.transfer)
            except ValueError as error:self._fail(str(error))
        if (self.phase not in ('reset','probe','upload','started')
                or self.index is not None and (type(self.index) is not int or not 0<=self.index<=0xFFFF)
                or any(type(getattr(self,k)) is not int or not 0<=getattr(self,k)<=0xFFFFFFFF
                    for k in ('boot_segment','boot_words','firmware_words','probes','commands','resets',
                        'notifications','acknowledgements','event_responses'))
                or type(self.irq_asserted) is not bool or type(self.reset_low) is not bool
                or self.boot_segment>len(BOOT_SEGMENTS)
                or self.boot_words!=sum(s[1] for s in BOOT_SEGMENTS[:self.boot_segment])
                or self.firmware_words>FIRMWARE_WORDS
                or self.phase=='started' and self.boot_segment!=len(BOOT_SEGMENTS)
                or self.phase=='reset' and (self.probes or self.boot_words or self.index is not None)
                or self.phase!='reset' and self.probes==0
                or type(self.arguments) is not list or len(self.arguments)>30
                or any(type(v) is not int or not 0<=v<=0xFFFF for v in self.arguments)
                or self.metadata is not None and (type(self.metadata) is not int or not 0<=self.metadata<=0xFFFF)):
            self._fail('bounded typed protocol scalars')
        if (type(self.configuration) is not dict or set(self.configuration)!=set(CONFIG_INDICES)
                or any(type(v) is not int or not 0<=v<=0xFFFF for v in self.configuration.values())
                or any(self.configuration[k]!=0 for k in CONFIG_INDICES if k not in CONFIG_WRITES)
                or self.phase!='started' and any(self.configuration.values())):
            self._fail('finite stored indexed configuration grammar')
        if (self.phase=='reset' and (self.boot_segment or self.firmware_words
                    or self.transfer is not None or self.metadata is not None or self.arguments
                    or self.reply is not None or self.event is not None or self.pending
                    or self.irq_asserted or self.reset_low or self.commands or self.resets
                    or self.notifications or self.acknowledgements or self.event_responses
                    or self.response_code is not None or self.history)
                or self.phase in ('probe','upload') and (self.firmware_words or self.commands
                    or self.resets or self.notifications or self.event_responses
                    or self.reply is not None or self.event is not None or self.pending
                    or self.irq_asserted or self.reset_low or self.response_code is not None)
                or self.phase=='probe' and (self.boot_segment or self.transfer is not None or self.acknowledgements)
                or self.phase=='upload' and self.acknowledgements!=1):
            self._fail('phase-specific inactive/live protocol grammar')
        if self.transfer is not None:
            t=self.transfer
            if (type(t) is not dict or set(t)!={'kind','source','count','cursor','index'}
                    or t['kind'] not in (('boot','firmware','sound') if self._sound() is not None else ('boot','firmware'))
                    or any(type(t[k]) is not int for k in ('source','count','cursor','index'))
                    or not 0<=t['cursor']<=t['count'] or t['count']<=0):
                self._fail('native upload scalar extent')
            if t['kind']=='boot':
                if (self.phase!='upload' or self.boot_segment>=len(BOOT_SEGMENTS)
                        or t['cursor']>=t['count']
                        or (t['source'],t['count'],t['index']+1)!=BOOT_SEGMENTS[self.boot_segment]):
                    self._fail('bootstrap transfer descriptor')
            elif t['kind']=='sound':
                sound=self._sound()
                if sound is None or self.phase!='started' or self.firmware_words!=FIRMWARE_WORDS:
                    self._fail('sound transfer before native processor upload')
                try:sound.validate_transfer(t)
                except ValueError as error:self._fail(str(error))
            elif (self.phase!='started' or self.commands==0
                    or t['count']>BUFFER_WORDS or t['index'] not in tuple(v-1 for v in BUFFER_BASES)
                    or t['source']!=FIRMWARE_SOURCE+2*(self.firmware_words
                        -(t['count'] if t['cursor']==t['count'] else 0))):
                self._fail('second-image transfer bounds')
        if (self.response_code is not None and (type(self.response_code) is not int
                or self.response_code not in ((1,0x63,*camera_policy.EVENTS,0x46) if self._sound() is not None else (1,0x63,*camera_policy.EVENTS))) or self.reply is not None and self.event is not None):
            self._fail('independent receive/event response ownership')
        for packet in (self.reply,self.event):
            if packet is None:continue
            if (type(packet) is not dict or set(packet)!={'code','words','cursor','ticks','epoch'}
                    or any(type(packet[k]) is not int or packet[k]<0 for k in ('code','cursor','ticks','epoch'))
                    or type(packet['words']) is not list or len(packet['words'])>30
                    or not 0<=packet['cursor']<=len(packet['words'])
                    or any(type(v) is not int or not 0<=v<=0xFFFF for v in packet['words'])):
                self._fail('owned incoming packet grammar')
            if packet is self.reply:
                if not self._reply_words(packet['code'],packet['words']):
                    self._fail('supported virtual command response grammar')
            elif not self._event_words(packet['code'],packet['words'],sound=self._sound() is not None):
                self._fail('supported virtual async event grammar')
            elif packet['code']in camera_policy.EVENTS and not self.camera.owns_event(packet['code'],packet['words']):
                self._fail('camera event lacks its bounded native frame owner')
            elif packet['code']==0x46 and not sound.owns_completion(packet['words']):
                self._fail('sound event lacks its completed native payload owner')
        if type(self.pending) is not list or len(self.pending)>8:self._fail('bounded completion queue')
        for p in self.pending:
            if (type(p) is not dict or set(p)!={'kind','code','words','ticks','epoch','entries','pc'}
                    or p['kind'] not in ('event','reply')
                    or any(type(p[k]) is not int or p[k]<0 for k in ('code','ticks','epoch','entries','pc'))
                    or type(p['words']) is not list or len(p['words'])>30
                    or any(type(v) is not int or not 0<=v<=0xFFFF for v in p['words'])):
                self._fail('pending completion grammar')
            if p['kind']=='reply':
                if not self._reply_words(p['code'],p['words']):
                    self._fail('pending virtual command response grammar')
            elif not self._event_words(p['code'],p['words'],sound=self._sound() is not None):
                self._fail('pending virtual event grammar')
            elif p['code']in camera_policy.EVENTS and not self.camera.owns_event(p['code'],p['words']):
                self._fail('pending camera event lacks its bounded native frame owner')
            elif p['code']==0x46 and not sound.owns_completion(p['words']):
                self._fail('pending sound event lacks its completed payload owner')
        if (self.camera.frame_kind is not None and not self.camera.frame_ready
                and self.camera.cancel_mask is None
                and self.response_code not in camera_policy.EVENTS
                and not(self.event is not None and self.event['code']in camera_policy.EVENTS)
                and not any(p['kind']=='event' and p['code']in camera_policy.EVENTS for p in self.pending)):
            self._fail('camera frame lacks its unconsumed native metadata owner')
        if type(self.history) is not list or len(self.history)>32:
            self._fail('bounded protocol history')
        containers=[self.arguments,self.pending,self.history,self.configuration,self.camera.response_words]
        if self.transfer is not None:containers.append(self.transfer)
        for packet in (self.reply,self.event):
            if packet is not None:containers.extend((packet,packet['words']))
        for p in self.pending:containers.extend((p,p['words']))
        for r in self.history:
            if type(r) is dict:
                containers.append(r)
                containers.extend(v for k,v in r.items() if k in ('words','arguments') and type(v) is list)
        if len({id(v) for v in containers})!=len(containers):
            self._fail('independent protocol containers must not alias')
        if type(self.history) is not list or len(self.history)>32:
            self._fail('bounded protocol history')
        keys={'available_probe':{'value'},'interrupt_ack':{'command'},
              'notification':{'channel','code','words'},'reset_request':{'event','words'},
              'processor_start':{'words'},'command':{'opcode','arguments'},
              'mode_request':{'mode'},'reply_consumed':{'code','words'}}
        previous=(0,0)
        for r in self.history:
            if (type(r) is not dict or type(r.get('kind')) is not str or r['kind'] not in keys
                    or set(r)!={'kind','ticks','epoch'}|keys[r['kind']]
                    or any(type(r[k]) is not int or r[k]<0 for k in ('ticks','epoch'))
                    or r['ticks']<previous[0] or r['epoch']<previous[1]):
                self._fail('bounded typed chronological protocol history')
            previous=(r['ticks'],r['epoch'])
            kind=r['kind']
            if kind in ('reset_request','notification','reply_consumed') and (
                    type(r['words']) is not list
                    or any(type(v) is not int or not 0<=v<=0xFFFF for v in r['words'])):
                self._fail('historical exact halfword payload list')
            if (kind=='available_probe' and (type(r['value']) is not int or r['value']!=8)
                    or kind=='interrupt_ack' and (type(r['command']) is not int or r['command']!=0x0909)
                    or kind=='processor_start' and (type(r['words']) is not int or r['words']!=2946)
                    or kind=='mode_request' and (type(r['mode']) is not int or r['mode'] not in (1,2,3))
                    or kind=='reset_request' and (type(r['event']) is not int or r['event']!=0x63 or r['words']!=[0,1])):
                self._fail('historical native command grammar')
            if kind=='reply_consumed' and (type(r['code']) is not int or self._spec(r['code']) is None
                    or not self._reply_words(r['code'],r['words'])):
                self._fail('historical consumed reply receipt')
            if kind=='command':
                spec=self._spec(r['opcode']) if type(r['opcode']) is int else None
                if (spec is None or type(r['arguments']) is not list or not self._arguments_valid(r['opcode'],r['arguments'])
                        or any(type(v) is not int or not 0<=v<=0xFFFF for v in r['arguments'])
                        or r['opcode']==2 and r['arguments']!=[1,0x6651]
                        or r['opcode']==0x62 and r['arguments'][0] not in (1,2,3)):
                    self._fail('historical request opcode/arguments')
            if kind=='notification':
                if type(r['channel']) is not str or r['channel'] not in ('event','reply') or type(r['code']) is not int:
                    self._fail('historical notification channel/code')
                if r['channel']=='reply':
                    if self._spec(r['code']) is None or not self._reply_words(r['code'],r['words']):
                        self._fail('historical virtual reply grammar')
                elif not self._event_words(r['code'],r['words'],sound=self._sound() is not None):
                    self._fail('historical virtual event grammar')
        if self.response_code in camera_policy.EVENTS:
            receipt=next((r for r in reversed(self.history) if r['kind']=='notification'
                          and r['channel']=='event' and r['code']==self.response_code),None)
            if receipt is None or not self.camera.owns_event(self.response_code,receipt['words']):
                self._fail('camera response lost its delivered metadata owner')
        if self.response_code==0x46:
            receipt=next((r for r in reversed(self.history) if r['kind']=='notification'
                          and r['channel']=='event' and r['code']==0x46),None)
            if sound is None or receipt is None or not sound.owns_completion(receipt['words']):
                self._fail('sound response lost its delivered completion owner')
        # Known old post62 archives lack the causal event. Reject that history
        # rather than creating a completion while loading or observing it.
        for i,r in enumerate(self.history):
            if r['kind']!='command' or r['opcode']!=0x62:continue
            mode=r['arguments'][0]
            request=self.history[i+1] if i+1<len(self.history) else None
            if (request is None or request['kind']!='mode_request' or request['mode']!=mode
                    or (request['ticks'],request['epoch'])!=(r['ticks'],r['epoch'])):
                self._fail('mode command lacks its causal request receipt')
            pending=any(p['kind']=='event' and p['code']==0x63 and p['words']==[0,mode] for p in self.pending)
            active=self.event is not None and self.event['code']==0x63 and self.event['words']==[0,mode]
            delivered=any(h['kind']=='notification' and h['channel']=='event'
                and h['code']==0x63 and h['words']==[0,mode] for h in self.history[i+2:])
            if not (pending or active or delivered):self._fail('mode command lost its causal completion')

    def validate_state(self):
        try:
            self._structure()
            b=self.machine.board
            if (getattr(b,'external_link',None) is not self or b.machine is not self.machine
                    or getattr(self.machine.profile,'virtual_external_port',False) is not True
                    or b.interrupts.owners.get(SOURCE)!=OWNER
                    or bool(b.interrupts.causes&(1<<SOURCE))!=self.irq_asserted):
                self._fail('saved typed owner or independent IRQ10 contribution')
            port=b.external_port
            if ((self.phase=='reset' and port.stage=='available')
                    or self.phase!='reset' and (port.stage!='available' or port.probe_count!=self.probes)):
                self._fail('native external port/link phase and probe ownership')
            ticks,epoch=self._clock()
            if any(r['ticks']>ticks or r['epoch']>epoch for r in self.history):
                self._fail('historical operation exceeds current epoch')
            for packet in (self.reply,self.event):
                if packet is not None and (packet['ticks']>ticks or packet['epoch']>epoch):
                    self._fail('delivered packet exceeds current epoch')
            for p in self.pending:
                if (p['ticks']>ticks or p['epoch']>epoch or p['entries']>self.machine.instruction_entries
                        or p['entries']==self.machine.instruction_entries and self.machine.cpu.reg(15)==p['pc']):
                    self._fail('pending completion precedes native trigger retirement')
        except Trap as error:
            raise ValueError('Invalid OT756 external-link state') from error

    def summary(self):
        return dict(policy=POLICY,phase=self.phase,index=self.index,
            boot_segment=self.boot_segment,boot_words=self.boot_words,firmware_words=self.firmware_words,
            transfer=deepcopy(self.transfer),reply=deepcopy(self.reply),event=deepcopy(self.event),
            pending=deepcopy(self.pending),irq_asserted=self.irq_asserted,
            configuration=dict(self.configuration),
            probes=self.probes,commands=self.commands,resets=self.resets,
            notifications=self.notifications,acknowledgements=self.acknowledgements,
            history=deepcopy(self.history),camera=self.camera.summary(),
            scope='virtual readiness/02/62/66/67, optional sound40/44/upload/46, blank camera20..29/23/26, requested-mode63 and reset63; original IRQ/dispatcher/waits; physical identity/timing UNKNOWN')
