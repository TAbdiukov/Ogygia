"""Local test SIM with a stateful GSM 11.11 T=0 command interface.

The profile contains synthetic subscriber data. It does not authenticate to a
radio network. Unsupported commands/files return explicit card status words.
"""
from collections import deque
from dataclasses import dataclass, fields

DEFAULT_OPERATOR_NAME = 'NTS'
DEFAULT_IMSI = '001010123456789'
DEFAULT_ICCID = '89010000000000000001'
DEFAULT_SIM_PIN = '1234'


@dataclass(frozen=True)
class LocalSIMProfile:
    """Configurable synthetic subscriber data shared by local card models."""

    inserted: bool = False
    operator_name: str = DEFAULT_OPERATOR_NAME
    imsi: str = DEFAULT_IMSI
    iccid: str = DEFAULT_ICCID
    pin: str = DEFAULT_SIM_PIN
    pin_required: bool = False

    def __post_init__(self):
        if type(self.inserted) is not bool or type(self.pin_required) is not bool:
            raise ValueError('sim.inserted and sim.pin_required must be boolean')
        name = self.operator_name
        if (type(name) is not str or not 1 <= len(name) <= 16
                or any(not ' ' <= char <= '~' or char == '%' for char in name)):
            raise ValueError('sim.operator_name must be 1 to 16 printable ASCII characters without a percent sign')
        for key, length in (('imsi', 15), ('iccid', 20), ('pin', None)):
            value = getattr(self, key)
            if (type(value) is not str or not value.isascii() or not value.isdigit()
                    or not (len(value) == length if length else 4 <= len(value) <= 8)):
                expected = f'{length} digits' if length else '4 to 8 digits'
                raise ValueError(f'sim.{key} must be a string of {expected}')

    @classmethod
    def from_settings(cls, settings):
        if type(settings) is cls:
            return settings
        if type(settings) is not dict:
            raise ValueError('sim settings must be an object')
        unknown = set(settings) - {field.name for field in fields(cls)}
        if unknown:
            raise ValueError(f'Unknown local SIM settings: {", ".join(sorted(map(str, unknown)))}')
        return cls(**settings)


def bcd_digits(digits):
    padded=digits + ('F' if len(digits)%2 else '')
    return bytes(int(padded[i+1]+padded[i],16) for i in range(0,len(padded),2))


class SimCard:
    def __init__(self,config,trace=None):
        self.config=dict(config)
        self.trace=trace or (lambda *a,**k:None)
        self.inserted=bool(config.get('inserted',False))
        self.operator_name=config.get('operator_name',DEFAULT_OPERATOR_NAME)
        if not self.operator_name or len(self.operator_name.encode('ascii'))>16:
            raise ValueError('sim.operator_name must be 1 to 16 ASCII characters')
        imsi=config.get('imsi',DEFAULT_IMSI)
        iccid=config.get('iccid',DEFAULT_ICCID)
        if len(imsi)!=15 or not imsi.isdigit(): raise ValueError('sim.imsi must have 15 digits')
        if len(iccid)!=20 or not iccid.isdigit(): raise ValueError('sim.iccid must have 20 digits')
        self.pin=config.get('pin',DEFAULT_SIM_PIN)
        if not 4<=len(self.pin)<=8 or not self.pin.isdigit(): raise ValueError('sim.pin must have 4 to 8 digits')
        self.pin_required=bool(config.get('pin_required',False))
        self.pin_verified=not self.pin_required
        self.retries=3
        self.files={
            0x2FE2: bcd_digits(iccid),
            0x2F05: b'en',
            0x6F05: b'\x01\x00',
            0x6F07: bytes([8,int(imsi[0],16)<<4|9])+bcd_digits(imsi[1:]),
            0x6F20: bytes([0xff])*9,
            0x6F30: bytes([0xff])*24,
            0x6F31: bytes([1]),
            0x6F38: bytes([0xcf,0,0,0,0x03,0,0,0,0,0]),
            0x6F3E: bytes([0]),
            0x6F46: bytes([0])+self.operator_name.encode('ascii').ljust(16,b'\xff'),
            0x6F74: bytes([0,0,0]),
            0x6F78: bytes([0,0]),
            0x6F7B: bytes([0xff])*12,
            0x6F7E: bytes([0xff])*9+bytes([0,1]),
            0x6FAD: bytes([0,0,0,2]),
            0x6FAE: bytes([0]),
        }
        self.records={0x6F3A:28,0x6F3B:28,0x6F3C:176,0x6F40:28,0x6F42:40,0x6F44:3,0x6F4A:14}
        for fid,length in self.records.items():self.files[fid]=bytes([0xff])*(length*5)
        self.files[0x6f3c]=(b'\x00'+b'\xff'*175)*5
        self.invalidated=set()
        self.terminal_profile=b''
        self.directory=0x3f00
        self.selected=0x3f00
        self.response=b''
        self.header=bytearray()
        self.data=bytearray()
        self.rx=deque()
        self.pending_data=0
        self.transactions=0
        self.read_files={}
        self.resets=0

    def set_inserted(self,value):
        self.inserted=bool(value)
        self.header.clear();self.data.clear();self.rx.clear();self.pending_data=0
        self.trace('sim','inserted' if value else 'removed',operator_name=self.operator_name)

    def reset(self):
        self.header.clear();self.data.clear();self.rx.clear();self.pending_data=0
        self.directory=self.selected=0x3f00
        self.pin_verified=not self.pin_required
        if self.inserted:
            self.rx.extend(bytes([0x3b,0]))
            self.resets+=1
            self.trace('sim','atr',data='3b00',resets=self.resets)

    def file_status(self,fid):
        if fid in (0x3f00,0x7f10,0x7f20):
            status=bytearray(22)
            status[2:4]=(0x4000).to_bytes(2,'big')
            status[4:6]=fid.to_bytes(2,'big');status[6]=1 if fid==0x3f00 else 2
            status[12]=9;status[13]=0x10|(0 if self.pin_required else 0x80)
            status[14]=2;status[15]=len(self.files);status[16]=4
            status[18]=0x80|self.retries;status[19]=0x8a;status[20]=0x83;status[21]=0x8a
            return bytes(status)
        content=self.files[fid]
        status=bytearray(15)
        status[2:4]=len(content).to_bytes(2,'big');status[4:6]=fid.to_bytes(2,'big');status[6]=4
        status[8:11]=bytes([0,0,0]);status[11]=int(fid not in self.invalidated);status[12]=2
        status[13]=1 if fid in self.records else 0;status[14]=self.records.get(fid,0)
        return bytes(status)

    def command(self,header,data=b''):
        result=self._command(header,data)
        if len(header)==5 and header[1] in (0xb0,0xb2) and result[-2:]==b'\x90\x00':
            self.read_files[self.selected]=self.read_files.get(self.selected,0)+1
        self.trace('sim','response',header=bytes(header).hex(),selected=hex(self.selected),
                   data=result.hex(),status=result[-2:].hex())
        return result

    def _command(self,header,data=b''):
        if len(header)!=5:return b'\x67\x00'
        cla,ins,p1,p2,p3=header
        self.transactions+=1
        self.trace('sim','command',header=bytes(header).hex(),data=bytes(data).hex(),selected=hex(self.selected))
        if not self.inserted:return b'\x93\x00'
        if cla!=0xa0:return b'\x6e\x00'
        if ins==0xfa:
            # GSM 11.11 legacy SLEEP. ETSI TS 101 086 V8.0.0, 6.5.17
            # requires immediate normal completion, including Phase 2 cards.
            # This local card has no electrical power state to change.
            if p1 or p2:return b'\x6b\x00'
            if p3 or data:return b'\x67\x00'
            return b'\x90\x00'
        if ins==0xa4:
            if p1 or p2 or p3!=2 or len(data)!=2:return b'\x67\x00'
            fid=int.from_bytes(data,'big')
            if fid not in self.files and fid not in (0x3f00,0x7f10,0x7f20):return b'\x94\x04'
            self.selected=fid
            if fid in (0x3f00,0x7f10,0x7f20):self.directory=fid
            self.response=self.file_status(fid)
            return bytes([0x9f,len(self.response)])
        if ins==0xc0:
            return self.response[:p3 or 256]+b'\x90\x00'
        if ins==0xf2:return self.file_status(self.directory)[:p3 or 256]+b'\x90\x00'
        if ins in (0x20,0x26,0x28):
            if len(data)!=8 or p1 or p2!=1:return b'\x67\x00'
            if not self.retries:return b'\x98\x40'
            if data.rstrip(b'\xff')!=self.pin.encode('ascii'):
                self.retries-=1;return b'\x98\x04'
            self.pin_verified=True;self.retries=3
            if ins==0x26:self.pin_required=False
            if ins==0x28:self.pin_required=True
            return b'\x90\x00'
        if ins in (0xb0,0xb2,0xd6,0xdc):
            if self.selected not in self.files:return b'\x94\x00'
            if self.pin_required and not self.pin_verified and self.selected!=0x2fe2:return b'\x98\x04'
            if self.selected in self.invalidated:return b'\x98\x10'
            content=self.files[self.selected]
            length=p3 or 256
            if ins in (0xb2,0xdc):
                record=self.records.get(self.selected)
                if not record or p2&7!=4:return b'\x94\x08'
                if not p1:return b'\x94\x02'
                offset=(p1-1)*record
                if length!=record:return b'\x67\x00'
            else:offset=p1*256+p2
            if offset+length>len(content):return b'\x94\x02'
            if ins in (0xb0,0xb2):return content[offset:offset+length]+b'\x90\x00'
            if len(data)!=length:return b'\x67\x00'
            self.files[self.selected]=content[:offset]+bytes(data)+content[offset+length:]
            return b'\x90\x00'
        if ins==0x10:
            self.terminal_profile=bytes(data)
            return b'\x90\x00'
        if ins in (0x04,0x44):
            if self.selected not in self.files:return b'\x94\x00'
            if ins==0x04:self.invalidated.add(self.selected)
            else:self.invalidated.discard(self.selected)
            return b'\x90\x00'
        # Authentication and arbitrary instructions have no invented success.
        return b'\x6d\x00'

    def transmit(self,value):
        if not self.inserted:return
        if len(self.header)<5:
            self.header.append(value&255)
            if len(self.header)<5:return
            ins=self.header[1]
            self.pending_data=self.header[4] if ins in (0xa4,0xd6,0xdc,0x20,0x26,0x28,0x10,0x88,0xc2) else 0
            if self.pending_data:
                self.rx.append(ins)
                return
            response=self.command(self.header)
            if len(response)>2:self.rx.append(ins)
            self.rx.extend(response);self.header.clear()
        else:
            self.data.append(value&255)
            if len(self.data)==self.pending_data:
                self.rx.extend(self.command(self.header,self.data))
                self.header.clear();self.data.clear();self.pending_data=0

    def snapshot(self):
        return dict(inserted=self.inserted,operator_name=self.operator_name,selected=hex(self.selected),
                    pin_required=self.pin_required,pin_verified=self.pin_verified,retries=self.retries,
                    transactions=self.transactions,resets=self.resets,read_files={hex(k):v for k,v in self.read_files.items()},rx=list(self.rx),tx_header=self.header.hex(),
                    pending_data=self.pending_data,semantics='synthetic local test SIM; no network authentication')
