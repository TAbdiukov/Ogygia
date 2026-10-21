"""Guarded native BC88 stored configuration; physical channel identity unknown."""
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY='ot756-native-bc88-sparse-stored-config-v1'
C0,C4,D0=0x060068C0,0x060068C4,0x060068D0
PIN,E808,CONTROL=0x060080C4,0x0600E808,0x0600E800
REGISTERS=(C0,C4,D0,PIN,E808)
# address, original read/store, volatile LR, address base/register, store source
STEPS=((C0,0x03B2BC78,0x03B2BC82,0x03B2BCA7,2,C0,0),
       (D0,0x03B2BC64,0x03B2BC70,0x03B2BCAD,2,C0,0),
       (D0,0x03B2BCAE,0x03B2BCB8,0x03B2BCAD,4,C0,0),
       (C4,0x03B2BC4C,0x03B2BC56,0x03B2BCC1,2,C0,1),
       (C4,0x03B2BCC0,0x03B2BCC8,0x03B2BCC1,4,C0,0),
       (C0,0x03B2BC38,0x03B2BC3E,0x03B2BCCF,0,C0,1),
       (PIN,0x03B2BCD2,0x03B2BCDE,0x03B2BCCF,0,0x060080C0,1),
       (E808,0x03B2BCE2,0x03B2BCEC,0x03B2BCCF,0,CONTROL,1),
       (CONTROL,0x03B2BCEE,0x03B2BCF4,0x03B2BCCF,0,CONTROL,1))
CODE_SPANS=((0x03B2BC36,0xEA),(0x03B2BD20,0xC),(0x03B2BFAC,4),
            (0x03B2BFC8,0x20),(0x03B48D88,0x10))


class ChannelConfig:
    def __init__(self,machine):
        self.machine=machine
        self.firmware=None
        # Explicit virtual reset backing, not recovered factory register values.
        self.configuration={address:0 for address in REGISTERS}
        self.step=0
        self.pending=None
        self.owner=None
        self.retired_sp=None

    def owns_site(self,address):
        return address in REGISTERS or (address==CONTROL and
            0x03B2BC36<=self.machine.context()['pc']<0x03B2BD20)

    def _fail(self,reason):
        raise Trap(f'OT756 channel configuration: {reason}; {self.machine.context()}')

    def _ram(self,sp):
        from .machine import COPY_RANGES,LOW_RAM_END,MAIN_RAM_END
        return (type(sp) is int and sp&3==0
            and any(start<=sp and sp+16<=end for start,end in ((0,LOW_RAM_END),(0x03000000,MAIN_RAM_END)))
            and any(r.base<=sp and sp+16<=r.base+r.size and 'r' in r.permissions and 'w' in r.permissions
                    for r in self.machine.memory.descriptors)
            and not any(sp<start+length and start<sp+16 for start,_,length in COPY_RANGES))

    def _code(self):
        image=getattr(self.machine,'firmware',None)
        data,raw=getattr(image,'data',None),getattr(image,'file_data',None)
        immutable=type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        cached=self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached)!=4
                or image is not cached[0] or data is not cached[1] or raw is not cached[2] or immutable is not cached[3]):
            self._fail('image/raw backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes,bytearray) or type(raw) not in (bytes,bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest()!=IMAGE_SHA256 or data is not raw and data!=raw
                    or not immutable and getattr(image,'sha256',None)!=IMAGE_SHA256):
                self._fail('unsupported actual image identity')
            self.firmware=(image,data,raw,immutable)
        for address,size in CODE_SPANS:
            offset=address-0x03000000
            original=data[offset:offset+size]
            if len(original)!=size or self.machine.read(address,size)!=original:
                self._fail(f'original initializer/helper/caller/literal identity at {address:#x}')

    def _frame(self,sp):
        if not self._ram(sp):self._fail('ordinary RAM initializer frame extent')
        frame=self.machine.read(sp,16)
        if (int.from_bytes(frame[4:8],'little')!=0x03B2BD27
                or int.from_bytes(frame[12:16],'little')!=0x03B48D91):
            self._fail('original public initializer/platform returns')
        if self.owner is not None and self.owner!={'sp':sp,'frame':frame}:
            self._fail('live initializer stack ownership changed')
        return frame

    @staticmethod
    def transform(step,old):
        if type(step) is not int or not 0<=step<9 or type(old) is not int or not 0<=old<=0xFFFF:
            raise ValueError('Invalid OT756 channel configuration RMW input')
        if step==0:return old&0xFF00
        if step==1:return (old&0xFFF8)|2
        if step==2:return (old&0xFFF7)+8
        if step==3:return old&0xFFFC
        if step==4:return old&0xFFFB
        if step==5:return old&0xFEFF
        if step==6:return None if old&7==4 else 7
        if step==7:return (old&0xFFC7)+8
        return old&0xDFFF

    def _context(self,address,width,*,write=False):
        c=self.machine.context()
        board=getattr(self.machine,'board',None)
        if type(self.step) is not int or not 0<=self.step<9:self._fail('extra/repeated initialization access')
        a,read,store,lr,register,base,_=STEPS[self.step]
        if (address!=a or width!=2 or c['pc']!=(store if write else read) or c['lr']!=lr
                or c['state']!='Thumb' or c['mode']!=0x13 or board is None
                or getattr(board,'channel_config',None) is not self or board.machine is not self.machine
                or not board.requested_clock_mask&0x200 or board.interrupts.depth!=0
                or self.machine.cpu.reg(register)!=base
                or (self.pending is None)==write):
            self._fail(f'unsupported original configuration access {address:#x} width={width}')
        self._code()
        self._port_idle()
        frame=self._frame(c['sp'])
        if (self.machine.cpu.reg(4)!=(int.from_bytes(frame[:4],'little') if self.step<2 else C0)
                or not write and self.step in (0,1,2,3,4)
                   and self.machine.cpu.reg(0)!={0:0,1:0x40000000,2:1,3:0,4:1}[self.step]):
            self._fail('native register/base/argument ownership')
        return c,frame

    def _port_idle(self):
        from .external_port import ExternalPort,FIELD
        port=getattr(self.machine.board,'external_port',None)
        if (type(port) is not ExternalPort or port.machine is not self.machine
                or port.stage not in ('reset','unavailable','available')
                or type(port.configuration) is not dict
                or any(type(v) is not int for v in port.configuration.values())
                or port.configuration!=({FIELD:0,CONTROL:0} if port.stage=='reset' else {FIELD:0x2000,CONTROL:0x80})
                or type(port.probe_count) is not int or not 0<=port.probe_count<=0xFFFFFFFF
                or port.stage=='reset' and (port.owner_sp is not None or port.probe_count!=0)
                or port.stage in ('unavailable','available') and (port.probe_count==0 or not port._ram_frame(port.owner_sp))
                or port.stage == 'available' and (
                    not getattr(self.machine.profile,'virtual_external_port',False)
                    or self.machine.u32(0x3C330) != 0x03B24CE7)):
            self._fail('shared external-port configuration has an active/foreign lease')
        return port

    def _shared_control_guard(self,port,*,write=False):
        from .external_port import ExternalPort
        if (type(port) is not ExternalPort or self.machine.board.external_port is not port
                or port.machine is not self.machine or self.step!=8 or self.owner is None):
            self._fail('foreign shared E800 backing/consumer')
        self._context(CONTROL,2,write=write)

    def _old(self,address):
        if address==CONTROL:
            return self.machine.board.external_port.channel_control(self)
        if address in (C0,C4,D0):
            backing=getattr(self.machine.board,'configuration',None)
            if type(backing) is not dict:self._fail('invalid current register storage')
            for register in (C0,C4,D0):
                current=backing.get(register,self.configuration[register])
                if type(current) is not int or current!=self.configuration[register]:
                    self._fail('pre-initializer current storage differs from the modeled reset snapshot')
        return self.configuration[address]

    def read(self,address,width):
        c,frame=self._context(address,width)
        old=self._old(address)
        if type(old) is not int or not 0<=old<=0xFFFF:self._fail('invalid stored halfword backing')
        if self.owner is None:self.owner={'sp':c['sp'],'frame':frame}
        if self.transform(self.step,old) is None:
            self.step+=1
        else:self.pending={'step':self.step,'address':address,'old':old}
        return old

    def write(self,address,width,value):
        self._context(address,width,write=True)
        pending=self.pending
        if (type(pending) is not dict or set(pending)!={'step','address','old'}
                or any(type(v) is not int for v in pending.values())
                or pending['step']!=self.step or pending['address']!=address
                or not 0<=pending['old']<=0xFFFF
                or type(value) is not int or not 0<=value<=0xFFFF
                or value!=self.transform(self.step,pending['old'])
                or self.machine.cpu.reg(STEPS[self.step][6])!=value):
            self._fail('store does not match its owned native RMW/read/source')
        if address==CONTROL:
            self.machine.board.external_port.channel_control(self,value=value)
        elif type(self.configuration[address]) is not int or self._old(address)!=pending['old']:
            self._fail('stored configuration changed during native RMW')
        else:
            self.configuration[address]=value
            # A prior generic current value must not shadow this accepted store.
            # The actual store alone changes this transaction's backing.
            if address in (C0,C4,D0):self.machine.board.configuration.pop(address,None)
        self.pending=None
        self.step+=1
        if self.step==9:
            self.retired_sp=self.owner['sp']
            self.owner=None

    def validate_state(self):
        if set(vars(self))!={'machine','firmware','configuration','step','pending','owner','retired_sp'}:
            raise ValueError('Invalid OT756 channel configuration saved fields')
        if (type(self.step) is not int or not 0<=self.step<=9 or type(self.configuration) is not dict
                or set(self.configuration)!=set(REGISTERS)
                or any(type(a) is not int or type(v) is not int or not 0<=v<=0xFFFF
                       for a,v in self.configuration.items())):
            raise ValueError('Invalid OT756 sparse channel configuration')
        expected={address:0 for address in REGISTERS}
        for index in range(min(self.step,8)):
            address=STEPS[index][0]
            result=self.transform(index,expected[address])
            if result is not None:expected[address]=result
        if self.configuration!=expected:raise ValueError('Invalid OT756 stage-specific channel backing')
        if self.pending is not None:
            p=self.pending
            if (type(p) is not dict or set(p)!={'step','address','old'}
                    or any(type(v) is not int for v in p.values()) or p['step']!=self.step or not 0<=self.step<9
                    or p['address']!=STEPS[self.step][0] or not 0<=p['old']<=0xFFFF
                    or p['old']!=(self.machine.board.external_port.configuration[CONTROL] if self.step==8 else expected[p['address']])):
                raise ValueError('Invalid OT756 pending channel RMW')
        if self.step==9:
            if self.owner is not None or self.pending is not None or not self._ram(self.retired_sp):
                raise ValueError('Invalid OT756 retired channel configuration lease')
            return
        if self.retired_sp is not None:raise ValueError('Unfinished OT756 configuration has retired owner')
        if self.owner is not None and any(
                type(self.machine.board.configuration.get(a,self.configuration[a])) is not int
                or self.machine.board.configuration.get(a,self.configuration[a])!=self.configuration[a]
                for a in (C0,C4,D0)):
            raise ValueError('Invalid OT756 active initializer/current-storage ownership')
        if self.owner is None:
            if self.step!=0 or self.pending is not None:raise ValueError('Missing OT756 configuration owner')
            return
        if (type(self.owner) is not dict or set(self.owner)!={'sp','frame'}
                or not self._ram(self.owner['sp']) or type(self.owner['frame']) is not bytes or len(self.owner['frame'])!=16
                or self.step==0 and self.pending is None):
            raise ValueError('Invalid OT756 channel configuration frame')
        try:
            self._code();self._frame(self.owner['sp']);self._port_idle()
            if not self.machine.board.requested_clock_mask&0x200:
                self._fail('live native channel configuration clock')
        except Trap as error:raise ValueError('Invalid OT756 live channel configuration ownership') from error

    def summary(self):
        owner=None if self.owner is None else dict(sp=self.owner['sp'],frame_hex=self.owner['frame'].hex())
        return dict(policy=POLICY,step=self.step,pending=self.pending,owner=owner,retired_sp=self.retired_sp,
            configuration=dict(self.configuration),shared_control=self.machine.board.external_port.configuration[CONTROL],
            coverage='native initialization stored configuration only; physical purpose, signal, IRQ and transfer behavior UNKNOWN')
