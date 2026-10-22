"""OT756 free counter, keyed service and virtual clock-gated bank0 timer.

The original reload routine at runtime 0x03B477A0 masks its argument to eleven
bits, sets 0xA800 and performs one STRH to 0x0600D01C. Its purpose resembles a
watchdog service, but the reload units, expiry and reset effect are unknown.
Accepting this write records the command; it creates no completion or ready
status, interrupt, or power event. The independent 48-bit counter advances only
when the board supplies explicit raw ticks. Reset counter zero and this epoch
interface are virtual policy, not recovered physical frequency or reset values.
Bank0 counts down at the explicit diagnostic ratio3/32 of requested-clock raw
ticks. Compare A/B latch independently; native compare rewrite or channel disable
acknowledges only that channel. Reload and other active bank modes stay unknown.
"""
from phoneemu.errors import Trap


POLICY = 'ot756-gated-bank0-downcounter-compare-v2'
BANK0, BANK_SOURCE, BANK_OWNER = 0x06009000, 21, 'bank0-comparator'
BANK_FIELDS = {'bank_ticks','bank_status','bank_programs'}
BANK_PROGRAM_FIELDS = {'target','start','deadline','ticks','epoch','entry'}


class Timers:
    COUNTER_BASE = 0x0600D000
    COUNTER_MASK = (1 << 48) - 1
    COUNTER_POLICY = 'ot756-explicit-epoch-48bit-v1'
    SERVICE = 0x0600D01C
    BANKS = (0x06009000, 0x06009100, 0x06009200)
    CONFIG_OFFSETS = (0, 8, 0x10, 0x14)

    def __init__(self, trace=None, *, machine=None):
        self.trace = trace
        self.service_word = None
        self.service_payload = None
        self.service_writes = 0
        self.counter = 0
        self.elapsed_ticks = 0
        self.epochs = 0
        self.configuration = {}
        self._machine = machine  # Fresh host attachment, excluded from archives.
        self.bank_ticks = 0
        self.bank_status = 0
        self.bank_programs = {}

    @classmethod
    def handles(cls, address):
        return (address in (cls.COUNTER_BASE, cls.COUNTER_BASE + 4,
                            cls.COUNTER_BASE + 8, cls.SERVICE)
                or any(address == base + offset for base in cls.BANKS
                       for offset in (0, 4, 8, 0xC, 0x10, 0x14)))

    def read(self, address, width):
        if address in (BANK0+4,BANK0+0xC):
            if type(address)is not int or type(width)is not int or width!=2:
                raise Trap('OT756 bank0 requires an aligned halfword read')
            self.validate_state()
            if self._machine is not None:self._bank_environment(address=address)
            return self.bank_status if address==BANK0+4 else (-self._bank_count())&0xFFFF
        if width == 2 and address in (self.COUNTER_BASE, self.COUNTER_BASE + 4,
                                      self.COUNTER_BASE + 8):
            # Original 03B5E5EC..F6 reads low/mid/high/low and retries unless
            # the two low halves match. Every read within this epoch sees the
            # same counter; reads themselves never create time progression.
            return self.counter >> (4 * (address - self.COUNTER_BASE)) & 0xFFFF
        if width == 2 and address in self.configuration:
            return self.configuration[address]
        raise Trap(f'OT756 timebase read semantics unimplemented {address:#010x} width={width}')

    def advance(self, ticks):
        """Advance one virtual epoch by explicit raw counter ticks.

        The caller owns the relationship to CPU work and board time. This API
        supplies no default rate and has no dependency on host elapsed time.
        """
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT756 counter advance requires nonnegative integer ticks')
        bank_ticks,bank_status=self.bank_ticks,self.bank_status
        env=None
        machine=self._machine
        if ticks and machine is not None:
            board=getattr(machine,'board',None)
            requested=getattr(board,'requested_clock_mask',0)
            self._validate_bank_clock(requested)
            if requested&(1<<5) and BANK0 in self.configuration:
                self.validate_state();env=self._bank_environment()
                bank_ticks+=ticks
                count=3*bank_ticks//32
                for offset,program in self.bank_programs.items():
                    if (count>=program['deadline'] and env[2]>program['entry']
                            and self.epochs+1>program['epoch'] and self.elapsed_ticks+ticks>program['ticks']):
                        bank_status|=2 if offset==0x10 else 4
        if ticks:
            self.counter = (self.counter + ticks) & self.COUNTER_MASK
            self.elapsed_ticks += ticks
            self.epochs += 1
            self.bank_ticks,self.bank_status=bank_ticks,bank_status
            if env is not None:self._sync_bank_irq(env)

    def validate_state(self):
        """Reject malformed saved device data without changing live state."""
        if (type(self.counter) is not int or not 0 <= self.counter <= self.COUNTER_MASK
                or type(self.elapsed_ticks) is not int or self.elapsed_ticks < 0
                or type(self.epochs) is not int or not 0 <= self.epochs <= self.elapsed_ticks
                or self.counter != self.elapsed_ticks & self.COUNTER_MASK
                or (self.epochs == 0) != (self.elapsed_ticks == 0)):
            raise ValueError('OT756 saved counter epoch is invalid')
        if type(self.service_writes) is not int or self.service_writes < 0:
            raise ValueError('OT756 saved reload service count is invalid')
        if self.service_writes == 0:
            if self.service_word is not None or self.service_payload is not None:
                raise ValueError('OT756 saved reload service has no owning command')
        elif (type(self.service_word) is not int or not 0 <= self.service_word <= 0xFFFF
              or self.service_word & 0xF800 != 0xA800
              or type(self.service_payload) is not int
              or self.service_payload != self.service_word & 0x7FF):
            raise ValueError('OT756 saved reload service command is invalid')
        allowed = {base + offset for base in self.BANKS for offset in self.CONFIG_OFFSETS}
        if (type(self.configuration) is not dict
                or any(type(address) is not int or address not in allowed
                       or type(value) is not int or not 0 <= value <= 0xFFFF
                       for address, value in self.configuration.items())):
            raise ValueError('OT756 saved timer configuration is invalid')
        if (type(self.bank_ticks)is not int or not 0<=self.bank_ticks<=self.elapsed_ticks
                or type(self.bank_status)is not int or self.bank_status&~6
                or type(self.bank_programs)is not dict or self.bank_programs is self.configuration
                or any(type(k)is not int or k not in (0x10,0x14) for k in self.bank_programs)):
            raise ValueError('OT756 saved bank0 counter/status is invalid')
        control=self.configuration.get(BANK0,0);count=self._bank_count()
        enabled={o for o,bit in ((0x10,0x800),(0x14,0x4000)) if control&bit}
        if set(self.bank_programs)!=enabled:
            raise ValueError('OT756 saved bank0 enable/program ownership differs')
        for offset,program in self.bank_programs.items():
            if (type(program)is not dict or set(program)!=BANK_PROGRAM_FIELDS
                    or any(type(v)is not int or v<0 for v in program.values())
                    or program['target']>0xFFFF or program['start']>count
                    or not 1<=program['deadline']-program['start']<=65536
                    or (-program['deadline'])&0xFFFF!=program['target']
                    or program['target']!=self.configuration.get(BANK0+offset)
                    or program['ticks']>self.elapsed_ticks or program['epoch']>self.epochs
                    or program['epoch']>program['ticks']
                    or (program['epoch']==0)!=(program['ticks']==0)
                    or self.elapsed_ticks-program['ticks']<self.epochs-program['epoch']
                    or not self._program_phase_feasible(program)
                    or self.bank_status&(2 if offset==0x10 else 4) and
                       (program['deadline']>count or self.epochs<=program['epoch']
                        or self.elapsed_ticks<=program['ticks'])):
                raise ValueError('OT756 saved bank0 program receipt is invalid')
        if (self.bank_status&2 and 0x10 not in enabled or self.bank_status&4 and 0x14 not in enabled
                or enabled and (control&0xFF!=0x83 or BANK0+8 in self.configuration
                    or control&0x800 and control&0x700!=0x400
                    or control&0x4000 and control&0x3000!=0x3000)
                or len({id(v) for v in self.bank_programs.values()})!=len(self.bank_programs)):
            raise ValueError('OT756 saved bank0 mode/latched ownership is invalid')

    def _program_phase_feasible(self,program):
        # At arm time b gated raw ticks produced floor(3*b/32)==start.
        # Intersect that exact integer interval with elapsed/gated time bounds;
        # stopped-clock time cannot manufacture a different arm fraction.
        lower=(32*program['start']+2)//3
        upper=(32*(program['start']+1)+2)//3-1
        return max(lower,0,self.bank_ticks-(self.elapsed_ticks-program['ticks']))<=min(
            upper,program['ticks'],self.bank_ticks)

    def _bank_count(self):
        # Explicit virtual ratio, not a recovered prescaler or physical rate.
        return 3*self.bank_ticks//32

    def _bank_environment(self,*,address=None,write=False,need_entry=False):
        from .board import Board
        from .rom_library import RomLibrary
        from .interrupts import InterruptController
        m=self._machine;b=getattr(m,'board',None);lib=getattr(m,'rom_library',None)
        if (type(b)is not Board or b.machine is not m or b.timers is not self
                or type(lib)is not RomLibrary or lib.machine is not m
                or type(b.interrupts)is not InterruptController):
            raise Trap('OT756 bank0 typed image/Board ownership changed')
        lib._image()
        entry=getattr(m,'instruction_entries',None)
        if (need_entry or self.bank_programs or self.bank_status) and (type(entry)is not int or entry<0):
            raise Trap('OT756 active bank0 needs an actual instruction entry')
        if address is not None:
            if m.pending is not None:raise Trap('OT756 bank0 has foreign pending work')
            lease=m.device_transaction
            if lease is not None and (not write or type(lease)is not tuple or len(lease)!=3
                    or lease[0]is not b or any(type(v)is not int for v in lease[1:])
                    or lease[1:]!=(address,address+2)):
                raise Trap('OT756 bank0 has a foreign bus transaction')
        irq=b.interrupts;owner=irq.owners.get(BANK_SOURCE)
        if (owner not in (None,BANK_OWNER) or owner is None and (irq.causes&(1<<BANK_SOURCE) or self.bank_programs or self.bank_status)
                or owner==BANK_OWNER and bool(irq.causes&(1<<BANK_SOURCE))!=bool(self.bank_status)):
            raise Trap('OT756 bank0 source21 is foreign or incoherent')
        if self.bank_programs or self.bank_status:
            if (m.u32(0x3C35C)!=0x03B420B1 or type(irq.configuration[BANK_SOURCE])is not int
                    or not 0<=irq.configuration[BANK_SOURCE]<=0x3F
                    or irq.initialization_control!=0 or irq.fiq_selection!=0):
                raise Trap('OT756 bank0 original source21 installation is incomplete')
        return b,irq,entry

    def _sync_bank_irq(self,env):
        irq=env[1]
        if irq.owners.get(BANK_SOURCE) is None:
            if not self.bank_programs and not self.bank_status:return
            irq.register_source(BANK_SOURCE,BANK_OWNER)
        irq.set_source(BANK_SOURCE,bool(self.bank_status),owner=BANK_OWNER)

    def _validate_bank_clock(self,requested):
        if type(requested)is not int or not 0<=requested<=0xFFFF:
            raise ValueError('Invalid OT756 bank clock request')
        if requested&(1<<5):
            if any(self.configuration.get(base,0)&0x4800 for base in self.BANKS[1:]):
                raise Trap('OT756 active bank1/bank2 timer semantics unimplemented')
            if BANK0 in self.configuration and (self.configuration[BANK0]&0xFF!=0x83
                    or BANK0+8 in self.configuration):
                raise Trap('OT756 bank0 clock mode/reload semantics unimplemented')

    def validate_live(self):
        self.validate_state()
        if self._machine is None:
            if self.bank_programs or self.bank_status:raise ValueError('OT756 bank0 needs an attached owner')
            return
        env=self._bank_environment();irq=env[1]
        self._validate_bank_clock(env[0].requested_clock_mask)
        if ((self.bank_programs or self.bank_status) and irq.owners.get(BANK_SOURCE)!=BANK_OWNER
                or bool(irq.causes&(1<<BANK_SOURCE))!=bool(self.bank_status)
                or any(p['entry']>env[2] or self.bank_status&(2 if offset==0x10 else 4)
                       and p['entry']>=env[2] for offset,p in self.bank_programs.items())):
            raise ValueError('OT756 bank0 live receipt/cause ownership is invalid')

    def _bank_write(self,address,width,value):
        if type(width)is not int or width!=2 or type(value)is not int or not 0<=value<=0xFFFF:
            raise Trap('OT756 bank0 requires a typed halfword store')
        self.validate_state()
        control=self.configuration.get(BANK0,0)
        proposed=value if address==BANK0 else control
        enabled={o for o,bit in ((0x10,0x800),(0x14,0x4000)) if proposed&bit}
        if enabled and (self._machine is None or proposed&0xFF!=0x83
                or BANK0+8 in self.configuration or address==BANK0+8
                or proposed&0x800 and proposed&0x700!=0x400
                or proposed&0x4000 and proposed&0x3000!=0x3000):
            raise Trap('OT756 active bank0 mode/reload semantics unimplemented')
        env=None
        if self._machine is not None:
            env=self._bank_environment(address=address,write=True,need_entry=bool(enabled))
            irq=env[1]
            if enabled and (self._machine.u32(0x3C35C)!=0x03B420B1 or type(irq.configuration[BANK_SOURCE])is not int
                    or not 0<=irq.configuration[BANK_SOURCE]<=0x3F
                    or irq.initialization_control!=0 or irq.fiq_selection!=0):
                raise Trap('OT756 bank0 original source21 installation is incomplete')
        programs=dict(self.bank_programs);status=self.bank_status;count=self._bank_count()
        for offset in (0x10,0x14):
            bit=2 if offset==0x10 else 4
            if offset not in enabled:
                programs.pop(offset,None);status&=~bit
            elif offset not in programs or address==BANK0+offset:
                target=value if address==BANK0+offset else self.configuration.get(BANK0+offset)
                if type(target)is not int:raise Trap('OT756 bank0 comparator has no declared target')
                distance=(((-count)&0xFFFF)-target)&0xFFFF
                programs[offset]=dict(target=target,start=count,deadline=count+(distance or 65536),
                    ticks=self.elapsed_ticks,epoch=self.epochs,entry=env[2])
                status&=~bit
        self.configuration[address]=value
        self.bank_programs,self.bank_status=programs,status
        if env is not None:self._sync_bank_irq(env)

    def write(self, address, width, value):
        if address in (BANK0,BANK0+8,BANK0+0x10,BANK0+0x14):
            if type(address)is not int:
                raise Trap('OT756 bank0 requires a typed register address')
            return self._bank_write(address,width,value)
        if (width == 2 and type(value) is int and 0 <= value <= 0xFFFF
                and any(address == base + offset for base in self.BANKS
                        for offset in self.CONFIG_OFFSETS)):
            # Original 03B41D3C..64 initializes these bank registers with
            # STRH. Native 03B41DA6 reads control; 03B42188 reads and adjusts
            # reload/compare. Counter/status accesses remain unimplemented:
            # accepted configuration is not proof of a running comparator.
            self.configuration[address] = value
            return
        if (address != self.SERVICE or width != 2 or type(value) is not int
                or not 0 <= value <= 0xFFFF or value & 0xF800 != 0xA800):
            raise Trap(f'OT756 unsupported timebase command {address:#010x} '
                       f'width={width} value={value:#x}')
        self.service_word = value
        self.service_payload = value & 0x7FF
        self.service_writes += 1
        if self.trace:
            self.trace('timer', 'reload_service', value=value,
                       payload=self.service_payload, writes=self.service_writes,
                       timing_effect='UNKNOWN; command recorded without expiry or completion')
