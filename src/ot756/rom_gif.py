"""Virtual GIF import service; native stream, heap and drawing stay guest-owned.

No internal ROM bytes are supplied. Import entries are image-checked and the
only guest calls made here are the actual allocator/free and InputFunc. Their
continuations run in the ordinary CPU loop, with normal IRQs and device time.
"""
from collections import deque
import struct

from unicorn.arm_const import UC_ARM_REG_CPSR
from phoneemu.errors import Trap
from . import gif_abi as abi

POLICY = 'ot756-gif-native-stream-library-v1'
ARENA_SIZE, READ_BUFFER, BLOCK_BUFFER = 0xA00, 0x800, 0x680
FRAME_SIZE = 0x10
MAX_STREAM, MAX_PIXELS = 1024*1024, 4*1024*1024
SESSION_FIELDS = {'pointer','user_data','callback','error_pointer','data','position',
                  'phase','descriptor','descriptor_offset','raster','raster_cursor','header','freed_maps'}


class _Need(Exception):
    def __init__(self, end): self.end = end


class _GifError(Exception):
    def __init__(self, code): self.code = code


class GifLibrary:
    def __init__(self, machine):
        self.machine = machine
        self.calls = self.bytes_read = 0
        self.sessions = {}
        self.active = None
        self.history = deque(maxlen=32)

    def _fail(self, why):
        raise Trap(f'OT756 GIF HLE guard: {why}; {self.machine.context()}')

    def recognizes(self, address):
        return address in abi.ARM_IMPORT_SITES or (self.active is not None
            and address == self.active['gate'])

    def _ram(self, address, size, purpose):
        if type(address) is not int or type(size) is not int or size < 1:
            self._fail('invalid '+purpose+' extent')
        self.machine.rom_library._ram(address, size, 'GIF '+purpose)
        from .machine import COPY_RANGES
        from .copied_data import COPY_RANGE
        if any(address < a+n and a < address+size for a,raw,n in COPY_RANGES if (a,raw,n)!=COPY_RANGE):
            self._fail(purpose+' overlaps original copied backing')

    def _code(self, address):
        size = 2 if address&1 else 4
        if not address or (address&~1)%size: self._fail('invalid callback/return alignment')
        library=self.machine.rom_library;pc=address&~1
        library._mapped(pc,size,'x','GIF callback/return')
        from .machine import COPY_RANGES,ROM_BASE,ROM_SIZE
        if (ROM_BASE<=pc<ROM_BASE+ROM_SIZE or 0x02EC0000<=pc<0x03000000
                or any(a<=pc<pc+size<=a+n for a,_,n in COPY_RANGES)):
            library._original(pc,size)
        else:library._ram_source(pc,size)

    def _span(self, span):
        address, raw, size = span
        if self.machine.read(address,size) != self.machine.firmware.data[raw:raw+size]:
            self._fail('original import/heap code identity')

    def _heap(self,pointer):
        """The guest allocator's live tag and doubly linked used-list lease."""
        m=self.machine;header=pointer-0x14
        self._ram(header,ARENA_SIZE+0x14,'native allocation header/payload')
        raw=m.read(header,0x14)
        if (pointer&3 or int.from_bytes(raw[:2],'little')!=0x3CBC
                or int.from_bytes(raw[2:4],'little')!=ARENA_SIZE):
            self._fail('native GIF allocation live tag/size')
        page=header&~0xFFF
        self._ram(page,0x10,'native allocation page')
        if m.read(page,2)!=b'\xAA\x3B':self._fail('native GIF allocation page tag')
        cls=m.u32(page+0xC)
        self._ram(cls,0x28,'native allocation class')
        capacity=m.u32(cls+0x20);kind=m.read(cls+0x26,1)[0]
        if capacity<ARENA_SIZE:self._fail('native GIF allocation class capacity')
        if capacity>=ARENA_SIZE+2 or kind==1:
            self._ram(pointer+ARENA_SIZE,2,'native allocation trailer')
            if m.read(pointer+ARENA_SIZE,2)!=b'\xBC\x3C':self._fail('native GIF allocation trailer tag')
        following,previous=struct.unpack_from('<II',raw,4)
        self._ram(previous,8,'native used-list predecessor')
        if m.u32(previous+4)!=header:self._fail('native GIF used-list predecessor backlink')
        if following:
            self._ram(following,12,'native used-list successor')
            if m.u32(following+8)!=header:self._fail('native GIF used-list successor backlink')

    @staticmethod
    def _frame(sp):
        # The original GIF caller can enter with SP aligned to four bytes.
        # Align the stack independently for the native calls made by the HLE.
        return (sp - FRAME_SIZE) & ~7

    def prepare(self, address, width):
        m, cpu = self.machine, self.machine.cpu
        if not self.recognizes(address) or not m.profile.rom_library_hle: return None
        if (type(self) is not GifLibrary or getattr(m,'gif_library',None) is not self
                or m.pending is not None or m.device_transaction is not None):
            self._fail('foreign owner or pending bus work')
        m.rom_library._image()
        self._span(abi.IMPORT_CODE_SPAN)
        returning = self.active is not None and address == self.active['gate']
        if returning:
            a=self.active; origin=a['origin']; regs=origin['registers']
            if (width != 2 or cpu.cpsr&0x3F != (origin['cpsr']&0x1F)|0x20
                    or cpu.cpsr&0xC0 != origin['cpsr']&0xC0
                    or cpu.reg(13)!=a['frame']
                    or [cpu.reg(i) for i in range(4,12)]!=regs[4:12]
                    or a['stage'] not in ('allocate','read','free')):
                self._fail('native continuation stack/mode/callee-saved ownership')
        else:
            if self.active is not None: self._fail('concurrent or recursive GIF continuation')
            target=abi.ARM_IMPORT_SITES[address]
            if (width!=4 or cpu.cpsr&0x20 or cpu.reg(15)!=address
                    or cpu.reg(12)!=target or m.remapped is not True):
                self._fail('original ARM import state/target/lifetime')
            if abi.ROM_APIS[target] is None: self._fail(f'unidentified GIF operation {target:#x}')
            self._code(cpu.reg(14))
            sp=cpu.reg(13)
            if sp & 3: self._fail('native call stack alignment')
            frame = self._frame(sp)
            self._ram(frame,sp-frame,'continuation frame')
            if abi.ROM_APIS[target]=='DGifOpen':
                self._code(cpu.reg(1))
                if cpu.reg(2): self._ram(cpu.reg(2),4,'error output')
            elif abi.ROM_APIS[target]!='FreeMapObject':
                self._session(cpu.reg(0))
            operation=abi.ROM_APIS[target]
            outputs=[]
            if operation in ('DGifGetRecordType','DGifGetExtensionNext','DGifGetCodeNext'):
                outputs=[(cpu.reg(1),4,True)]
            elif operation in ('DGifGetExtension','DGifGetCode'):
                if cpu.reg(1)==cpu.reg(2):self._fail('overlapping subblock outputs')
                outputs=[(cpu.reg(1),4,True),(cpu.reg(2),4,True)]
            elif operation=='DGifGetLine':
                s=self._session(cpu.reg(0));desc=s['descriptor']
                if desc is None:self._fail('line output without an image descriptor')
                count=cpu.reg(2) or desc['width']
                if not 0<count<=desc['width']*desc['height']-s['raster_cursor']:
                    self._fail('decoded line extent exceeds the image')
                outputs=[(cpu.reg(1),count,False)]
            elif operation=='DGifOpen' and cpu.reg(2):outputs=[(cpu.reg(2),4,True)]
            elif operation=='FreeMapObject' and cpu.reg(0):self._map_owner(cpu.reg(0))
            for out,size,word in outputs:
                self._output(out,size,word)
                if out < sp and frame < out + size:
                    self._fail('output overlaps continuation frame')
        return dict(cpu=cpu.snapshot(),address=address,returning=returning)

    def apply(self, ticket):
        if (type(ticket) is not dict or set(ticket)!={'cpu','address','returning'}
                or self.machine.cpu.snapshot()!=ticket['cpu']
                or self.prepare(ticket['address'],2 if ticket['returning'] else 4)!=ticket):
            self._fail('import changed before completion')
        m,cpu=self.machine,self.machine.cpu
        if ticket['returning']:
            a=self.active; result=cpu.reg(0)
            if a['stage']=='allocate':
                pointer=m.u32(a['frame'])
                if result or not pointer:
                    return self._finish(0,109)
                self._ram(pointer,ARENA_SIZE,'native allocation')
                self._heap(pointer)
                if pointer&3 or any(pointer < p+ARENA_SIZE and p < pointer+ARENA_SIZE for p in self.sessions):
                    self._fail('allocator returned overlapping GIF ownership')
                if a['frame'] < pointer+ARENA_SIZE and pointer < a['origin']['registers'][13]:
                    self._fail('allocator returned the continuation frame')
                m.memory.write_code(pointer,bytes(ARENA_SIZE))
                r=a['origin']['registers']
                s=dict(pointer=pointer,user_data=r[0],callback=r[1],error_pointer=r[2],
                       data=b'',position=0,phase='header',descriptor=None,raster=b'',
                       raster_cursor=0,header=None,freed_maps=[],descriptor_offset=None)
                self.sessions[pointer]=s;a['pointer']=pointer
                self._word(pointer+abi.GIF_FILE['user_data'],r[0])
            elif a['stage']=='read':
                s=self._session(a['pointer']); requested=a['requested']
                if result>requested: self._fail('native InputFunc returned more than requested')
                data=m.read(s['pointer']+READ_BUFFER,result)
                s['data']+=data;self.bytes_read+=result
                a['eof']=result<requested
            elif a['stage']=='free':
                del self.sessions[a['pointer']]
                return self._finish(0 if a.get('failure') else 1,a.get('failure',0))
        else:
            target=abi.ARM_IMPORT_SITES[ticket['address']]
            op=abi.ROM_APIS[target];origin=ticket['cpu'];sp=origin['registers'][13]
            frame = self._frame(sp)
            self.active=dict(operation=op,origin=origin,gate=ticket['address']-12,
                             frame=frame,old_frame=m.read(frame,FRAME_SIZE),stage='start',
                             pointer=0 if op=='DGifOpen' else cpu.reg(0),requested=0,eof=False)
            if op=='DGifOpen':
                self._span(abi.ALLOCATE_CODE_SPAN)
                self._word(frame,0)
                return self._guest(abi.NATIVE_ALLOCATE,
                    (m.u32(abi.POOL_WORD),0,ARENA_SIZE,frame),'allocate')
        self._drive()

    def _guest(self, function, args, stage):
        a=self.active;cpu=self.machine.cpu
        self._code(function)
        a['stage']=stage
        for n,value in enumerate(args): cpu.set_reg(n,value)
        cpu.set_reg(13,a['frame']);cpu.set_reg(14,a['gate']|1)
        cpu.branch(function)

    def _session(self, pointer):
        s=self.sessions.get(pointer)
        if type(s) is not dict or set(s)!=SESSION_FIELDS or s['pointer']!=pointer:
            self._fail('unknown/closed GIF handle')
        self._ram(pointer,ARENA_SIZE,'live native GIF lease')
        self._heap(pointer)
        if self.machine.u32(pointer+abi.GIF_FILE['user_data'])!=s['user_data']:
            self._fail('GIF UserData ownership changed')
        return s

    def _word(self, address, value):
        self._ram(address,4,'word output')
        if address&3: self._fail('unaligned word output')
        self.machine.memory.write_code(address,struct.pack('<I',value))

    def _output(self,address,size,word=False):
        self._ram(address,size,'external output')
        if word and address&3:self._fail('unaligned external word output')
        if any(address<p+ARENA_SIZE and p<address+size for p in self.sessions):
            self._fail('external output overlaps a live GIF allocation')
        a=self.active
        if a is not None and address<a['origin']['registers'][13] and a['frame']<address+size:
            self._fail('external output overlaps continuation frame')

    @staticmethod
    def _take(s,start,n):
        if start+n>MAX_STREAM: raise _GifError(108)
        if len(s['data'])<start+n: raise _Need(start+n)
        return s['data'][start:start+n]

    def _palette(self, s, local, colors):
        if not colors: return 0
        pointer=s['pointer']+(0x350 if local else 0x40)
        if pointer in s['freed_maps']:s['freed_maps'].remove(pointer)
        self.machine.memory.write_code(pointer,struct.pack('<III',len(colors)//3,
            (len(colors)//3-1).bit_length(),pointer+12)+colors)
        return pointer

    def _map_owner(self,pointer):
        for base,s in self.sessions.items():
            if pointer in (base+0x40,base+0x350):
                self._session(base)
                local=pointer==base+0x350
                colors=(s['descriptor']['colors'] if s['descriptor'] is not None else b'') if local else s['header']['colors']
                if colors and pointer not in s['freed_maps']:return s
        self._fail('unknown/already freed GIF color-map suballocation')

    def _chunk(self,s,offset):
        n=self._take(s,offset,1)[0]
        block=self._take(s,offset+1,n)
        pointer=s['pointer']+BLOCK_BUFFER if n else 0
        return n,block,pointer,offset+1+n

    def _drive(self):
        a=self.active;r=a['origin']['registers'];op=a['operation']
        if op=='FreeMapObject':
            if r[0]:self._map_owner(r[0])['freed_maps'].append(r[0])
            # These bounded suballocations share the real native arena. The
            # native wrapper clears its pointer; Close frees the arena once.
            return self._finish(0)
        s=self._session(a['pointer']);p=s['position'];base=s['pointer']
        try:
            if op=='DGifOpen':
                raw=self._take(s,0,13)
                if raw[:6] not in (b'GIF87a',b'GIF89a'): raise _GifError(103)
                w,h=struct.unpack_from('<HH',raw,6);packed=raw[10]
                if not w or not h or w*h>MAX_PIXELS: raise _GifError(108)
                n=(1<<((packed&7)+1)) if packed&128 else 0
                colors=self._take(s,13,n*3)
                palette=self._palette(s,False,colors)
                words=(w,h,((packed>>4)&7)+1,raw[11],palette)
                self.machine.memory.write_code(base,struct.pack('<5I',*words))
                s['header']=dict(width=w,height=h,packed=packed,background=raw[11],
                                 aspect=raw[12],colors=colors)
                s['position']=13+n*3;s['phase']='record'
                return self._finish(base)
            if op=='DGifCloseFile':
                self._span(abi.FREE_CODE_SPAN)
                return self._guest(abi.NATIVE_FREE,(base,),'free')
            if op=='DGifGetRecordType':
                if s['phase']!='record': raise _GifError(107)
                marker=self._take(s,p,1)[0]
                kind={0x2C:2,0x21:3,0x3B:4}.get(marker)
                if kind is None: raise _GifError(107)
                self._output(r[1],4,True)
                self._word(r[1],kind);s['position']=p+1
                s['phase']={2:'descriptor',3:'extension',4:'trailer'}[kind]
                return self._finish(1)
            if op=='DGifGetImageDesc':
                if s['phase']!='descriptor': raise _GifError(105)
                raw=self._take(s,p,9);x,y,w,h,packed=struct.unpack('<HHHHB',raw)
                if not w or not h or w*h>MAX_PIXELS: raise _GifError(108)
                n=(1<<((packed&7)+1)) if packed&128 else 0
                colors=self._take(s,p+9,n*3)
                minimum=self._take(s,p+9+n*3,1)[0]
                if not 2<=minimum<=8:raise _GifError(112)
                palette=self._palette(s,True,colors)
                if not palette and not self.machine.u32(base+0x10): raise _GifError(106)
                self.machine.memory.write_code(base+0x18,struct.pack('<6I',x,y,w,h,
                    int(bool(packed&64)),palette))
                s['descriptor']=dict(left=x,top=y,width=w,height=h,packed=packed,colors=colors,minimum=minimum)
                s['descriptor_offset']=p
                s['position']=p+10+n*3;s['phase']='image';s['raster']=b'';s['raster_cursor']=0
                self._word(base+0x14,self.machine.u32(base+0x14)+1)
                return self._finish(1)
            if op in ('DGifGetExtension','DGifGetExtensionNext','DGifGetCode','DGifGetCodeNext'):
                extension=op.startswith('DGifGetExtension');first=op in ('DGifGetExtension','DGifGetCode')
                phase=('extension' if extension else 'image') if first else ('extension-next' if extension else 'code')
                if s['phase']!=phase: raise _GifError(107)
                prefix=(self._take(s,p,1)[0] if extension else s['descriptor']['minimum']) if first else None
                n,block,pointer,end=self._chunk(s,p+int(first and extension))
                # Check every external output before publishing a block/cursor.
                output=r[2] if first else r[1]
                self._output(output,4,True)
                if first:
                    self._output(r[1],4,True)
                    if r[1]==output:self._fail('overlapping subblock outputs')
                if n:self.machine.memory.write_code(pointer,bytes((n,))+block)
                if first:self._word(r[1],prefix)
                self._word(output,pointer);s['position']=end
                s['phase']=('extension-next' if extension else 'code') if n else 'record'
                return self._finish(1)
            if op=='DGifGetLine':
                if s['phase'] not in ('image','line'): raise _GifError(105)
                desc=s['descriptor'];count=r[2] or desc['width']
                if base+0x350 in s['freed_maps'] and desc['colors']:
                    self._fail('decoded line uses a freed local color map')
                if not 0<count<=desc['width']*desc['height']-s['raster_cursor']: raise _GifError(108)
                self._output(r[1],count)
                if s['phase']=='image':
                    from .gif_codec import decode_image_data,GifImageDescriptor,NeedMoreData,GifCodecError
                    d=GifImageDescriptor(desc['left'],desc['top'],desc['width'],desc['height'],
                                      bool(desc['packed']&64),bool(desc['packed']&32),
                                      tuple(tuple(desc['colors'][i:i+3]) for i in range(0,len(desc['colors']),3)))
                    try: decoded,end=decode_image_data(s['data'],p-1,d)
                    except NeedMoreData as need: raise _Need(need.required_offset) from need
                    except GifCodecError as error: raise _GifError(error.code) from error
                    s['raster']=decoded.pixels
                    s['position']=end;s['phase']='line'
                at=s['raster_cursor'];pixels=s['raster'][at:at+count]
                self.machine.memory.write_code(r[1],pixels);s['raster_cursor']+=count
                if s['raster_cursor']==len(s['raster']):s['phase']='record'
                return self._finish(1)
            self._fail('unimplemented understood GIF operation '+str(op))
        except _Need as need:
            if a['eof']: return self._finish(0,102)
            requested=min(256,need.end-len(s['data']))
            if not 0<requested<=256:self._fail('invalid incremental input requirement')
            a['requested']=requested
            return self._guest(s['callback'],(base,base+READ_BUFFER,requested),'read')
        except _GifError as error:
            return self._finish(0,error.code)

    def _finish(self, result, error=0):
        a=self.active;m=self.machine;cpu=m.cpu;r=a['origin']['registers']
        if error:
            ep=r[2] if a['operation']=='DGifOpen' else self.sessions[a['pointer']]['error_pointer']
            if ep:self._word(ep,error)
            # Failed construction owns an allocation until native free retires.
            # Keep the failure diagnostic rather than leak it behind NULL.
            if a['operation']=='DGifOpen' and a['pointer'] in self.sessions:
                a['failure']=error
                self._span(abi.FREE_CODE_SPAN)
                return self._guest(abi.NATIVE_FREE,(a['pointer'],),'free')
        m.memory.write_code(a['frame'],a['old_frame'])
        for i in range(1,15):cpu.set_reg(i,r[i])
        cpu.uc.reg_write(UC_ARM_REG_CPSR,a['origin']['cpsr'])
        cpu.return_call(result)
        self.calls+=1
        record=dict(operation=a['operation'],result=result,error=error,pointer=a['pointer'])
        self.history.append(record);self.active=None
        m.trace('rom_gif','library_return',policy=POLICY,**record)

    def validate_state(self):
        if (set(vars(self))!={'machine','calls','bytes_read','sessions','active','history'}
                or type(self.calls) is not int or self.calls<0
                or type(self.bytes_read) is not int or self.bytes_read<0
                or type(self.sessions) is not dict or self.active is not None
                or type(self.history) is not deque or self.history.maxlen!=32
                or len(self.history)!=min(self.calls,32)):
            raise ValueError('Invalid OT756 GIF library state or active native continuation')
        self.machine.rom_library._image()
        total=0;previous=[]
        for pointer in self.sessions:
            s=self._session(pointer)
            if (any(type(s[k]) is not int or not 0<=s[k]<1<<32 for k in
                    ('pointer','user_data','callback','error_pointer','position','raster_cursor'))
                    or type(s['data']) is not bytes or len(s['data'])>MAX_STREAM
                    or not 0<=s['position']<=len(s['data']) or type(s['raster']) is not bytes
                    or len(s['raster'])>MAX_PIXELS or s['raster_cursor']>len(s['raster'])
                    or s['phase'] not in ('record','descriptor','extension','extension-next','image','code','line','trailer')
                    or type(s['header']) is not dict or type(s['freed_maps']) is not list
                    or len(s['freed_maps'])>2 or len(set(s['freed_maps']))!=len(s['freed_maps'])
                    or any(type(p) is not int or p not in (pointer+0x40,pointer+0x350) for p in s['freed_maps'])):
                raise ValueError('Invalid OT756 GIF stream/decoder session')
            if any(pointer<other+ARENA_SIZE and other<pointer+ARENA_SIZE for other in previous):
                raise ValueError('Overlapping OT756 GIF allocations')
            previous.append(pointer);total+=len(s['data'])
            h=s['header'];raw=s['data']
            if (set(h)!={'width','height','packed','background','aspect','colors'}
                    or len(raw)<13 or raw[:6] not in (b'GIF87a',b'GIF89a')
                    or any(type(h[k]) is not int for k in h if k!='colors')
                    or type(h['colors']) is not bytes
                    or (h['width'],h['height'])!=struct.unpack_from('<HH',raw,6)
                    or (h['packed'],h['background'],h['aspect'])!=tuple(raw[10:13])
                    or not 0<h['width']*h['height']<=MAX_PIXELS
                    or len(h['colors'])!=(3*(1<<((h['packed']&7)+1)) if h['packed']&128 else 0)
                    or raw[13:13+len(h['colors'])]!=h['colors']
                    or self.machine.read(pointer,20)!=struct.pack('<5I',h['width'],h['height'],
                        ((h['packed']>>4)&7)+1,h['background'],pointer+0x40 if h['colors'] else 0)):
                raise ValueError('Invalid OT756 GIF header/backing')
            desc=s['descriptor'];at=s['descriptor_offset']
            if desc is None:
                if at is not None or s['raster'] or s['raster_cursor'] or s['phase'] in ('image','code','line'):
                    raise ValueError('Missing OT756 GIF image descriptor')
            else:
                if (type(desc) is not dict or set(desc)!={'left','top','width','height','packed','colors','minimum'}
                        or type(at) is not int or at<13+len(h['colors']) or at+10>len(raw)
                        or any(type(desc[k]) is not int for k in desc if k!='colors')
                        or type(desc['colors']) is not bytes
                        or tuple(desc[k] for k in ('left','top','width','height','packed'))!=struct.unpack_from('<HHHHB',raw,at)
                        or len(desc['colors'])!=(3*(1<<((desc['packed']&7)+1)) if desc['packed']&128 else 0)
                        or raw[at+9:at+9+len(desc['colors'])]!=desc['colors']
                        or at+10+len(desc['colors'])>len(raw)
                        or raw[at+9+len(desc['colors'])]!=desc['minimum'] or not 2<=desc['minimum']<=8
                        or not 0<desc['width']*desc['height']<=MAX_PIXELS
                        or len(s['raster']) not in (0,desc['width']*desc['height'])):
                    raise ValueError('Invalid OT756 GIF image geometry/backing')
                expected=struct.pack('<6I',desc['left'],desc['top'],desc['width'],desc['height'],
                    int(bool(desc['packed']&64)),pointer+0x350 if desc['colors'] else 0)
                actual=self.machine.read(pointer+0x18,24)
                if (actual!=expected and not (pointer+0x350 in s['freed_maps']
                        and actual==expected[:20]+bytes(4))):
                    raise ValueError('Invalid OT756 GIF native image descriptor')
                if s['raster']:
                    from .gif_codec import parse_image_descriptor,decode_image_data
                    parsed,end=parse_image_descriptor(raw,at)
                    decoded,_=decode_image_data(raw,end,parsed,final=True)
                    if s['raster']!=decoded.pixels:raise ValueError('Invalid OT756 GIF saved pixel indices')
            for local,colors in ((False,h['colors']),(True,b'' if desc is None else desc['colors'])):
                if colors:
                    p=pointer+(0x350 if local else 0x40)
                    expected=struct.pack('<III',len(colors)//3,(len(colors)//3-1).bit_length(),p+12)+colors
                    if self.machine.read(p,len(expected))!=expected:
                        raise ValueError('Invalid OT756 GIF native palette')
            self._code(s['callback'])
            if s['error_pointer']:self._ram(s['error_pointer'],4,'saved error word')
        if total>self.bytes_read:raise ValueError('Invalid OT756 GIF input accounting')
        for record in self.history:
            if (type(record) is not dict or set(record)!={'operation','result','error','pointer'}
                    or record['operation'] not in abi.API_TARGETS
                    or any(type(record[k]) is not int or not 0<=record[k]<1<<32 for k in ('result','error','pointer'))
                    or record['error'] not in (0,*abi.ERROR_CODES)):
                raise ValueError('Invalid OT756 GIF history')

    def summary(self):
        return dict(policy=POLICY,calls=self.calls,bytes_read=self.bytes_read,
                    sessions=len(self.sessions),active=None if self.active is None else self.active['stage'],
                    history=list(self.history),scope='virtual GIF algorithm; native file/heap/rendering; no ROM mapping')
