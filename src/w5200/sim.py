"""Local test SIM with a stateful GSM 11.11 T=0 command interface.

The profile contains synthetic subscriber data. It does not authenticate to a
radio network. Unsupported commands/files return explicit card status words.
"""
from collections import deque


def bcd_digits(digits):
    padded=digits + ('F' if len(digits)%2 else '')
    return bytes(int(padded[i+1]+padded[i],16) for i in range(0,len(padded),2))


class SimCard:
    def __init__(self,config,trace=None):
        self.config=dict(config)
        self.trace=trace or (lambda *a,**k:None)
        self.inserted=bool(config.get('inserted',False))
        self.operator_name=config.get('operator_name','Kaleidoscope')
        if not self.operator_name or len(self.operator_name.encode('ascii'))>16:
            raise ValueError('sim.operator_name must be 1 to 16 ASCII characters')
        imsi=config.get('imsi','001010123456789')
        iccid=config.get('iccid','89010000000000000001')
        if len(imsi)!=15 or not imsi.isdigit(): raise ValueError('sim.imsi must have 15 digits')
        if len(iccid)!=20 or not iccid.isdigit(): raise ValueError('sim.iccid must have 20 digits')
        self.pin=config.get('pin','1234')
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


class NativeSimTransport:
    """Run original SIM UART and physical-presence handlers on a safe task stack.

    Host transitions use original sub_4BB00. Its compiled constant presence
    predicate is replaced only for that scoped callback. Native code allocates
    removal messages and changes driver state; the host creates no GUI event.
    """
    def __init__(self,machine,card):
        from unicorn import UC_HOOK_CODE
        self.machine,self.cpu,self.card=machine,machine.cpu,card
        self.sentinel=machine.config['memory']['hle_base']+machine.config['memory']['hle_size']-12
        self.active=None;self.saved=None;self.pending_tx=0;self.pending_presence=None
        self.completed=0
        self.firmware_ready=False
        self.detector=machine.code_base+0x4BB00
        self.presence_address=machine.code_base+0x530C0
        machine.uc.hook_add(UC_HOOK_CODE,self.return_hook,begin=self.sentinel,end=self.sentinel)
        machine.uc.hook_add(UC_HOOK_CODE,self.presence_hook,begin=self.presence_address,end=self.presence_address)
        reset=machine.code_base+0x531CC
        machine.uc.hook_add(UC_HOOK_CODE,self.reset_hook,begin=reset,end=reset)

    def reset_hook(self,uc,address,size,user):
        if self.cpu.reg(0)==1:
            self.card.reset()
        else:
            self.card.rx.clear();self.card.header.clear();self.card.data.clear();self.card.pending_data=0
        self.pending_tx=0
        self.machine.trace('sim','reset_line',released=self.cpu.reg(0)==1,inserted=self.card.inserted,**self.machine.context())

    def presence_hook(self,uc,address,size,user):
        work=self.active
        if not work or work['kind']!='presence' or work['presence_sampled']:
            return
        info=self.machine.native.current()
        if not info or info['tcb']!=work['tcb']:
            return
        from unicorn import UcError
        try:
            matched=(address==self.presence_address and self.cpu.reg(15)==address
                     and self.cpu.cpsr&0x20 and self.cpu.reg(14)==self.machine.code_base+0x4BB11
                     and self.cpu.reg(13)==work['sp']-12
                     and self.machine.read(address,4)==bytes.fromhex('01207047'))
        except UcError:
            matched=False
        if not matched:
            self.machine.pending=('trap','Scoped SIM presence predicate changed opcode, caller, state or stack')
            uc.emu_stop()
            return
        work['presence_sampled']=True
        self.machine.trace('sim','physical_presence_sample',inserted=work['presence'],
                           pc=address,lr=self.cpu.reg(14),confidence='TENTATIVE host card-detect boundary')
        # A code-hook PC change skips the compiled MOV/BX pair; regression tests
        # execute this through the real CPU backend and verify native continuation.
        self.cpu.return_call(int(work['presence']))

    def read(self,address,size,fallback):
        if address==0x80100008:return (fallback&~0x40)|(0x40 if self.card.rx else 0)
        if address==0x8010000a:return self.card.rx.popleft() if self.card.rx else 0
        return fallback

    def write(self,address,size,value):
        if address==0x80100006:
            self.card.transmit(value&255)
            self.pending_tx+=1
            self.machine.trace('sim','uart_tx',value=value&255,pending_tx=self.pending_tx,**self.machine.context())

    def set_inserted(self,value):
        value=bool(value)
        if self.card.inserted==value:return
        self.card.set_inserted(value)
        self.pending_tx=0
        self.pending_presence=value if self.card.config.get('presence_detection',True) else None
        self.machine.trace('sim','host_transition',inserted=value,quanta=self.machine.quanta,
                           native_detection=self.pending_presence is not None)

    def maybe_start(self):
        m=self.machine
        if self.active:return False
        kind=None
        if self.pending_presence is not None:kind='presence'
        elif self.pending_tx:kind='tx'
        elif self.card.rx:kind='rx'
        if kind is None:return False
        info=m.callbacks._safe_context()
        if info is None:return False
        state=m.read(0x08007C68,1)[0]
        if kind=='rx' and state not in (1,2,4,5,7):return False
        if kind=='tx' and state not in (5,7):return False
        target=m.code_base+{'rx':0x4AE40,'tx':0x4B038,'presence':0x4BB00}[kind]
        self.saved=self.cpu.save()
        self.active=dict(kind=kind,tcb=info['tcb'],task=info['logical_id'],sp=self.cpu.reg(13),
                         cpu=self.cpu.snapshot(),target=target|1,state=state)
        if kind=='tx':self.pending_tx-=1
        if kind=='presence':
            self.active.update(presence=self.pending_presence,presence_sampled=False)
            self.pending_presence=None
        self.cpu.set_reg(14,self.sentinel|1);self.cpu.branch(target|1)
        m.trace('sim','native_service_start',**{k:v for k,v in self.active.items() if k!='cpu'})
        return True

    def return_hook(self,uc,address,size,user):
        self.machine.pending=('sim_return',None) if self.active else ('trap','Unexpected SIM service return')
        uc.emu_stop()

    def on_return(self):
        from .trace import Trap
        work=self.active;info=self.machine.native.current()
        if (not work or not info or info['tcb']!=work['tcb'] or self.cpu.reg(13)!=work['sp']
                or self.cpu.reg(15)!=self.sentinel):
            raise Trap('SIM service returned on a different task, stack or sentinel')
        if work['kind']=='presence' and not work['presence_sampled']:
            raise Trap('Original SIM detector returned without its scoped presence sample')
        self.cpu.restore(self.saved)
        if self.cpu.snapshot()!=work['cpu']:raise Trap('SIM service CPU restoration failed')
        self.active=None;self.saved=None;self.completed+=1
        self.machine.trace('sim','native_service_complete',kind=work['kind'],completed=self.completed,
                           state=self.machine.read(0x08007C68,1)[0],rx=list(self.card.rx))

    def snapshot(self):return dict(card=self.card.snapshot(),active=self.active,pending_tx=self.pending_tx,
                                   pending_presence=self.pending_presence,completed=self.completed,
                                   presence_detection=self.card.config.get('presence_detection',True),
                                   firmware_ready=self.firmware_ready)
