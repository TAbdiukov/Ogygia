"""Explicit virtual wired connection through the original OT756 AT producer.

Only D37380(1,0) is called. Its allocator, 5400 queue, AT task, UART driver,
line assembler, parser and replies remain native. The host never fabricates a
successful connection, echo, OK, command result, software ring or GUI flag.
"""
from collections import deque
from hashlib import sha256
from weakref import WeakKeyDictionary, ref

from unicorn import UC_HOOK_CODE
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from phoneemu.savestates import export_context, CP15
from unicorn.arm_const import UC_ARM_REG_CP_REG
from .firmware import IMAGE_SHA256

BOUNDARY, OPEN = 0x1B930, 0x03D37380
TABLE, ENGINE, ENGINE_USED = 0x033BDFA4, 0x033A9E68, 0x033A9E64
RESERVE = 0x400
CODE = ((0x03D3731C,0x9A4),(0x03C19B4E,0x284),
        (0x03C199B6,0x86),(0x03B23812,0xA6),(0x03B241B6,0xD8),
        (0x03AEEEF0,0x28),(0x03B848A8,0x10),
        (0x03B80F0C,0x24),(0x03B69FC0,0x18))
COPIED = ((0x1B838,0xFDAD94,0x128),)
_owners, _borrowed, _unfinished = WeakKeyDictionary(), WeakKeyDictionary(), WeakKeyDictionary()


def borrowed(machine):
    try:return machine in _borrowed
    except TypeError:return False  # Host-only fixture objects cannot own a borrow.


def service_for(machine):
    """Return the manager's existing host adapter; never create a second owner."""
    owner = _owners.get(machine)
    return owner() if owner is not None else None


def before_save(machine):
    if machine in _unfinished or machine in _borrowed:
        raise ValueError('Finish the native AT connection request before saving, or reboot the phone.')
    owner = _owners.get(machine)
    owner = owner() if owner is not None else None
    if owner is not None:
        owner.requested = False  # Unconsumed host choices are never phone state.


def architecture(cpu, saved=None):
    result = export_context(cpu.save() if saved is None else saved)
    result['cp15'] = {name:cpu.uc.reg_read(UC_ARM_REG_CP_REG,register)
                     for name,register in CP15.items()}
    return result


class NativeATService:
    """One outstanding native producer, driven only by ordinary Machine.run."""
    MAX_OPPORTUNITIES = 4096

    def __init__(self,machine):
        previous = _owners.get(machine)
        if previous is not None and previous() is not None:
            raise ValueError('This machine already owns a native AT service adapter')
        self.machine = machine
        self.requested = False
        self.active = self.hook = self.guard_hook = None
        self._handoff = None
        self._begin_token,self._return_token = object(),object()
        self.recent = deque(maxlen=8)
        self.last_error = None
        self.connection = None
        self.firmware = None
        _owners[machine] = ref(self)

    def _read(self,address,size):
        m = self.machine
        if type(address) is not int or type(size) is not int or not 0<size<=0x100000:
            raise ValueError('Native AT requires integer bounded RAM coordinates')
        ordinary = ((address,size)==(0x660,12) or
                    0x1000<=address<address+size<=0x60000 or
                    0x03000000<=address<address+size<=0x033CEBB8)
        if (not ordinary or not any(r.base<=address<address+size<=r.base+r.size
                    and 'r' in r.permissions and 'w' in r.permissions for r in m.memory.descriptors)):
            raise ValueError('Native AT requires bounded ordinary writable RAM')
        value = m.read(address,size)
        if len(value)!=size: raise ValueError('Short native AT RAM read')
        return value

    def _word(self,address): return int.from_bytes(self._read(address,4),'little')

    def _code(self):
        from .rom_library import RomLibrary
        from .board import Board
        m = self.machine;image = m.firmware
        if (type(m.board) is not Board or m.board.machine is not m
                or type(m.rom_library) is not RomLibrary or m.rom_library.machine is not m):
            raise ValueError('Native AT requires its own original library and Board')
        if (type(image) is not FirmwareImage or type(image.data) is not bytes
                or image.data is not image.file_data or image.sha256!=IMAGE_SHA256):
            raise ValueError('Native AT requires the supported immutable OT756 image')
        if self.firmware is None:
            if sha256(image.data).hexdigest()!=IMAGE_SHA256:
                raise ValueError('Native AT original image bytes differ')
            self.firmware = image
        elif self.firmware is not image:
            raise ValueError('Native AT original image owner changed')
        for address,count in CODE:
            m.rom_library._original(address,count)
        for address,offset,count in COPIED:
            if m.read(address,count)!=image.data[offset:offset+count]:
                raise ValueError('Native AT copied receive code differs')

    def ready(self):
        """Observe an actual wired UART0/AT binding, never create one."""
        m = self.machine
        try:
            from .uart import UartChannels
            uart=m.board.uart
            if type(uart) is not UartChannels or uart.machine is not m:return None
            for i in range(3):
                address = TABLE+24*i;row = self._read(address,24)
                if (int.from_bytes(row[:4],'little')!=i+1
                        or int.from_bytes(row[4:8],'little')!=1
                        or not row[8] or row[9]!=1 or row[13]!=0):
                    continue
                engine = self._word(ENGINE)
                if self._word(ENGINE_USED)!=1 or not engine:
                    continue
                self._read(engine,32)
                uart.validate_state()
                if (self._word(0x031645E8)==0x0600A000 and uart.ports[0]['armed']
                        and uart.ports[0]['line'] is not None and uart._enabled(0)):
                    return dict(connection=i+1,transport=row[8],engine=engine)
        except (ValueError,AttributeError,OverflowError):
            return None
        return None

    def request(self):
        if (self.ready() is not None or self.requested or self.active
                or self.connection is not None or self.last_error):
            return
        # Startup may not yet have copied its receive helper. Install only a
        # passive boundary hook now; original code is required before borrowing.
        self.machine.board.uart._image()
        self.requested = True
        if self.hook is None:
            self.hook = self.machine.uc.hook_add(UC_HOOK_CODE,self._boundary,
                                                begin=BOUNDARY,end=BOUNDARY)

    def _owner(self):
        m,c = self.machine,self.machine.cpu
        from .text_input import _borrowed as typing_borrowed
        from .file_transfer import borrowed as file_borrowed
        if (file_borrowed(m) or m in typing_borrowed or m.remapped is not True or m.halted is not None
                or m.pending is not None or m.device_transaction is not None
                or c.cpsr&0x3F!=0x33 or c.reg(15)!=BOUNDARY
                or self._read(0x2D34,2)!=b'\0\0' or m.board.interrupts.depth):
            return None
        pool,count,stride = (int.from_bytes(self._read(0x660,12)[i:i+4],'little') for i in (0,4,8))
        tcb,sp = self._word(0x2D30),c.reg(13)
        if ((pool,count,stride)!=(0x1A3C,50,0x40)
                or not pool<=tcb<pool+count*stride or (tcb-pool)%stride or sp&3):
            return None
        row = self._read(tcb,64)
        base,size = (int.from_bytes(row[i:i+4],'little') for i in (0x18,0x1C))
        if not base+RESERVE<=sp<sp+32<=base+size:
            return None
        self._read(base,size)
        if self._word(base+size-12)!=0x03B80EF3:
            return None
        entry=self._word(base)
        if not entry or not entry&1 and entry&3:return None
        m.rom_library._original(entry&~1,2 if entry&1 else 4)
        from .machine import COPY_RANGES
        if any(sp-RESERVE<a+n and a<sp+32 for a,_,n in COPY_RANGES):
            return None
        frame = self._read(sp,32);output,channel = c.reg(7),c.reg(4)
        descriptor = m.read(0x03B848A8,16)
        limit,first = int.from_bytes(descriptor[:2],'little'),int.from_bytes(descriptor[8:12],'little')
        if (channel<first or (channel-first)%0x28 or (channel-first)//0x28>limit
                or int.from_bytes(frame[:4],'little')!=output
                or int.from_bytes(frame[8:12],'little')!=channel+12
                or not (output+12<=sp-RESERVE or output>=sp+32)):
            return None
        self._read(channel,0x28)
        native_output = self._read(output,12)
        if native_output[0] not in (0,1,2):return None
        return dict(tcb=tcb,sp=sp,base=base,size=size,entry=entry,frame=frame,
                    output=output,native_output=native_output)

    def _boundary(self,uc,address,width,data):
        if width!=2 or self.machine.pending is not None:return
        if self.active is not None:
            owner = self.active['owner'];c = self.machine.cpu
            if self._word(0x2D30)!=owner['tcb'] or c.reg(13)!=owner['sp']:
                return
            if self._read(0x2D34,2)!=b'\0\0' or self.machine.board.interrupts.depth or c.cpsr&0x3F!=0x33:
                self._fail('Native AT producer returned in a foreign mode/gate')
            self._handoff='return';self.machine.pending=('stop',self._return_token);uc.emu_stop()
        elif self.requested:
            try:owner = self._owner()
            except (ValueError,OverflowError):return
            if owner is not None:
                self._handoff='begin';self.machine.pending=('stop',self._begin_token);uc.emu_stop()

    def _fail(self,reason):
        _unfinished[self.machine] = reason
        self.machine.halted = reason
        raise Trap(reason)

    def _guard(self,uc,address,width,data):
        work = self.active
        if work is None:return
        owner=work['owner'];m=self.machine
        switching = 0x03B80F14<=address<0x03B80F26 or 0x03B69FC0<=address<0x03B69FD0
        if (self._word(0x2D30)==owner['tcb'] and m.cpu.cpsr&31==0x13
                and self._read(0x2D35,1)==b'\0' and not switching
                and not owner['sp']-RESERVE<=m.cpu.reg(13)<=owner['sp']):
            self._fail('Native AT producer exceeded its owned native stack reserve')

    def after_run(self,result):
        m=self.machine;c=m.cpu
        if result is self._begin_token:
            if self._handoff!='begin' or m.pending is not None:
                self._fail('Native AT start handoff changed')
            self._handoff=None;self._code();owner=self._owner()
            if owner is None:return 'budget_exhausted'
            saved=c.save()
            self.active=dict(owner=owner,saved=saved,origin=architecture(c,saved),
                             started=m.quanta,irqs=m.irq_entries)
            _borrowed[m]=True
            self.guard_hook=m.uc.hook_add(UC_HOOK_CODE,self._guard)
            c.set_reg(0,1);c.set_reg(1,0);c.set_reg(14,BOUNDARY|1);c.branch(OPEN|1)
            return 'budget_exhausted'
        if result is self._return_token:
            if self._handoff!='return' or m.pending is not None or self.active is None:
                self._fail('Native AT return handoff changed')
            work=self.active;owner=work['owner'];self._handoff=None
            self._code()
            if (self._word(owner['tcb']+0x18)!=owner['base'] or self._word(owner['tcb']+0x1C)!=owner['size']
                    or self._word(owner['base'])!=owner['entry']
                    or self._word(owner['base']+owner['size']-12)!=0x03B80EF3
                    or self._read(owner['sp'],32)!=owner['frame']
                    or self._read(owner['output'],12)!=owner['native_output']):
                self._fail('Native AT retained receive frame/output owner changed')
            native_result=c.reg(0)
            if native_result not in (1,2,3):
                self.last_error='Original native wired connection request rejected: '+hex(native_result)
            else:
                self.connection=native_result
            m.uc.hook_del(self.guard_hook);self.guard_hook=None
            c.restore(work['saved'])
            if architecture(c)!=work['origin']:
                self._fail('Native AT full CPU/banks/CP15 restoration differs')
            self.recent.append(dict(native_result=native_result,full_cpu_restored=True,
                receive_frame_preserved=True,receive_output_preserved=True,
                native_call_opportunities=m.quanta-work['started'],native_irq_entries=m.irq_entries-work['irqs']))
            self.active=None;self.requested=False;del _borrowed[m]
            return 'budget_exhausted'
        if self.active is not None and m.quanta-self.active['started']>=self.MAX_OPPORTUNITIES:
            self._fail('Native AT producer exceeded its bounded host opportunities; reboot required')
        return result

    def close(self):
        if self.active is not None:
            _unfinished[self.machine]='Native AT producer disposed before its real return'
            if self.machine.halted is None:
                self.machine.halted='Native AT request interrupted before restoration; reboot required'
        for hook in (self.hook,self.guard_hook):
            if hook is not None:self.machine.uc.hook_del(hook)
        self.hook=self.guard_hook=None;self.requested=False
        previous=_owners.get(self.machine)
        if previous is not None and previous() is self:del _owners[self.machine]

    def snapshot(self):
        return dict(requested=self.requested,active=self.active is not None,
                    ready=self.ready(),last_error=self.last_error,recent=list(self.recent))
