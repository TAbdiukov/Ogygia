"""Width-preserving peripheral shadows and evidence-supported state transitions."""
from collections import deque
from .trace import Trap

class Devices:
    def __init__(self, config, trace, context):
        self.config, self.trace, self.context = config, trace, context
        self.shadow, self.seen, self.polls = {}, set(), {}
        self.writes = deque(maxlen=32)
        self.clock_pending = {}
        self.index, self.index_values, self.index_response = 0, {}, False
        self.rx = deque()
        self.sim = None
        self.last_poll_key = None
        self.rtc_pending = 0
        self.rtc_control = 0
        self.lcd_commands = {0x10000000:[], 0x18000000:[]}
        self.lcd_bytes = {0x10000001:0, 0x18000001:0}

    def get(self, address, size):
        return sum(self.shadow.get(address+i,0) << (8*i) for i in range(size))
    def put(self, address, size, value):
        for i in range(size): self.shadow[address+i] = (value >> (8*i)) & 255
    @staticmethod
    def _check_width(size):
        if size not in (1, 2, 4):
            raise ValueError(f"Unsupported MMIO access width: {size} bytes")

    def _gpio_alias_write(self, address, size, value):
        """Original 4F560/4F698 configure 16-bit GPIO banks through aliases.

        +10/+20 set/clear the +00 data latch; +90/+A0 set/clear +80
        direction. 53170 selects the data latch for an output pin, otherwise
        the separate +40 sampled input. No external input is invented here.
        Banks 0, 1, 2, 4 and 5 are evidenced by those generic pin helpers.
        """
        if (not self.config.get("gpio_latches", True)
                or address >= 0x800400B0 or address + size <= 0x80040000):
            return
        aliases = {0x10: (0x00, True), 0x20: (0x00, False),
                   0x90: (0x80, True), 0xA0: (0x80, False)}
        changes = []
        for lane in range(size):
            offset = address + lane - 0x80040000
            if not 0 <= offset < 0xB0:
                continue
            region, bank_byte = offset & 0xF0, offset & 0x0F
            if region not in aliases or bank_byte not in (0, 1, 2, 3, 4, 5, 8, 9, 10, 11):
                continue
            target_region, setting = aliases[region]
            target = 0x80040000 + target_region + bank_byte
            mask = (value >> (8 * lane)) & 0xFF
            previous = self.get(target, 1)
            result = previous | mask if setting else previous & ~mask
            self.put(target, 1, result)
            changes.append(dict(address=target, previous=previous, value=result, mask=mask))
        if changes:
            self.trace("mmio", "gpio_alias_write", address=address, width=size,
                       value=value, changes=changes, **self.context())

    def write(self, address, size, value):
        self._check_width(size)
        self.polls.clear()
        self.last_poll_key=None
        previous = self.get(address, size) if address == 0x8018000E else None
        value &= (1 << (8*size))-1
        self.put(address,size,value)
        self._gpio_alias_write(address, size, value)
        if self.sim: self.sim.write(address,size,value)
        key = ("write",address,size)
        record = dict(address=address, width=size, value=value)
        if (size == 1 and address in self.lcd_bytes and key in self.seen
                and not self.config.get("lcd_data_context", False)):
            # Retain every byte in recent-write order without traversing the
            # mutable native TCB for every LCD pixel byte. Omitted context is
            # explicit: neither the previous task nor its PC is reused. First
            # accesses, LCD commands and other access widths remain complete.
            record["context_sampled"] = False
        else:
            record.update(self.context())
        self.writes.append(record)
        if key not in self.seen:
            self.seen.add(key)
            self.trace("mmio","first_write",**record)
        if address == 0xC0000000:
            self.clock_pending[address] = [self.config["clock_delay_reads"], 0x10]
        if address == 0x80040304:
            self.clock_pending[0xC0000084] = [self.config["clock_delay_reads"], 0x10 if value & 1 else 0]
        if address == 0x8018000C:
            self.rtc_control=value
            self.rtc_pending = 2
            self.put(0x8018000E,2,self.get(0x8018000E,2) & ~0x42)
        if address == 0x8018000E:
            # W1C status policy; completion is created by RTC control writes.
            self.put(address, size, previous & ~value)
        if address == 0x80280002:
            if value & 0x3F == 0x1F:
                self.index = (value >> 6) & 0x3F
                self.index_response = True
        if address in self.lcd_commands:
            self.lcd_commands[address].append(value)
            self.lcd_commands[address] = self.lcd_commands[address][-32:]
        if address in self.lcd_bytes: self.lcd_bytes[address] += 1

    def read(self, address, size):
        self._check_width(size)
        mask=(1<<(size*8))-1
        default=self.config["defaults"].get(hex(address), self.config["default"])
        if isinstance(default,str): default=int(default,0)
        value = self.get(address,size) if any(address+i in self.shadow for i in range(size)) else default
        if address in self.clock_pending:
            pending=self.clock_pending[address]
            pending[0]-=1
            if pending[0]<=0:
                value=(value & ~0x10)|pending[1]
                self.put(address,size,value)
                del self.clock_pending[address]
        if address == 0x80040502: value = 0xFFFF # Active-low scanner: no physical key.
        if address == 0x8018000E:
            if self.rtc_pending:
                self.rtc_pending -= 1
                if not self.rtc_pending:
                    value=(value & ~2)|0x40|(self.rtc_control&2)
                    self.put(address,size,value)
            if not self.rtc_control&2: value &= ~2
        if address == 0x80280008: value=4 | (8 if self.index_response else 0)
        if address == 0x80280006:
            value=self.index | (self.index_values.get(self.index,0)<<6)
            self.index_response=False
        if address == 0x8040000C: value=(value & ~9)|8|int(bool(self.rx))
        if address == 0x80400005: value=self.rx.popleft() if self.rx else 0
        if self.sim: value=self.sim.read(address,size,value)
        value &= mask
        context=self.context()
        key=("read",address,size)
        if key not in self.seen:
            self.seen.add(key)
            self.trace("mmio","first_read",address=address,width=size,value=value,**context)
        pollkey=(context.get("task"),context.get("pc"),address,size)
        if pollkey!=self.last_poll_key: self.polls.clear()
        self.last_poll_key=pollkey
        prev,count=self.polls.get(pollkey,(None,0))
        count=count+1 if prev==value else 1
        self.polls[pollkey]=(value,count)
        if count==self.config["poll_limit"]:
            self.trace("poll","stall",address=address,width=size,values=[value],iterations=count,
                       expected={0x40000C48:"== 0x110",0xC0000000:"bit 0x10 set",
                                 0x8018000E:"bit 0x40 set"}.get(address),recent_writes=list(self.writes),**context)
            raise Trap(f"MMIO poll stall at {address:#010x} pc={context.get('pc',0):#x}")
        return value
