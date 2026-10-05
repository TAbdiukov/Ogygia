"""End an OT CPU slice after a proved native busy NOR load commits.

The original load, its value and the subsequent status-loop instructions remain
guest work. This observer only offers the board a scheduling boundary while a
known program/erase deadline is pending; it neither advances time nor completes
the transaction. The board advances its independent device clock at this known
wait boundary in either pacing mode; no CPU work is credited for that advance.
"""
from types import MappingProxyType

from .factory_resources import EXPECTED_SHA256, EXPECTED_SIZE


# PC, original raw poll range, destination/base registers, operation, r6 guard.
# Canonical, physical and copied entrypoints share original instruction bytes.
# The copied main filesystem helper uses a different routine from 035FD0AE:
# raw5FC402 -> low41E1A, raw5FC3A6 -> low41DBE, delta5BA5E8.
_SITES = {}
for _addresses, _begin, _end, _raw_pc, _destination, _base, _operation, _r6 in (
    ((0x035FD14E, 0x03FFD14E), 0x5FD130, 0x5FD188, 0x5FD14E, 0, 1, 'program', 0x40),
    ((0x035FD070, 0x03FFD070), 0x5FD060, 0x5FD09E, 0x5FD070, 7, 0, 'erase', None),
    ((0x035FC402, 0x03FFC402, 0x00041E1A), 0x5FC3E2, 0x5FC450, 0x5FC402, 2, 5, 'program', 1),
    ((0x035FC3A6, 0x03FFC3A6, 0x00041DBE), 0x5FC38E, 0x5FC3E2, 0x5FC3A6, 2, 5, 'erase', 0),
    ((0x035FC512, 0x03FFC512, 0x00041F2A), 0x5FC4F2, 0x5FC55E, 0x5FC512, 2, 5, 'program', 1),
    ((0x035FC4B2, 0x03FFC4B2, 0x00041ECA), 0x5FC49A, 0x5FC4F2, 0x5FC4B2, 2, 5, 'erase', 0),
    # A pending native IRQ selects this normal blocking program completion.
    # Include its original branch, poll and IRQ-base literal in the proof.
    ((0x035FC680, 0x03FFC680, 0x00042098), 0x5FC560, 0x5FC6B8, 0x5FC680, 3, 5, 'program', 1),
):
    for _pc in _addresses:
        _SITES[_pc] = (_begin, _end, _raw_pc, _destination, _base, _operation, _r6)
SITES = MappingProxyType(_SITES)


class NorPollWait:
    def __init__(self, machine):
        self.machine = machine
        self.supported = (len(machine.firmware.data) == EXPECTED_SIZE
                          and machine.firmware.sha256 == EXPECTED_SHA256)
        self.enabled = self.supported
        self.cooperative = False
        self._waiting = None
        self.cooperative_yields = 0
        # Installed before translation; an inactive native gate avoids Python.
        self._wait_gate = machine.cpu.native_hooks.pending_code_hook(
            machine.uc, self._committed_wait)

    def begin_slice(self, *, cooperative=False):
        if type(cooperative) is not bool:
            raise ValueError('OT715 cooperative NOR wait selection must be boolean')
        self.flush()
        self.cooperative = cooperative

    def flush(self):
        self._waiting = None
        self._wait_gate.disarm()

    def _code_matches(self, pc, site):
        begin, end, raw_pc, *_ = site
        ranges = [(begin, end)]
        if raw_pc == 0x5FC680:
            # The blocking prelude's external-memory controller and saved
            # timing pointer literals are outside its instruction range.
            ranges += [(0x5FC7D4, 0x5FC7D8), (0x5FC7E0, 0x5FC7E4)]
        for start, stop in ranges:
            expected = self.machine.firmware.data[start:stop]
            live_start = pc - (raw_pc - start)
            if (self.machine.read(live_start, len(expected)) != expected
                    or self.machine.read(0x03A00000 + start, len(expected)) != expected):
                return False
        return True

    def observe(self, guest_address, physical_address, width, value):
        """Observe one real status bus read before its load commits.

        FlashBus supplies both addresses after its strict mapping translation.
        An unsupported consumer simply retains the normal native polling path.
        """
        machine, flash = self.machine, self.machine.flash
        operation = flash.pending
        if (not self.enabled or not self.cooperative or flash.busy_reads is not None
                or width != 2 or guest_address & 1 or physical_address & 1
                or operation is None or operation.finished
                or operation.ready_at <= flash.time or machine.pending is not None):
            return
        cpu = machine.cpu
        pc = cpu.reg(15)
        site = SITES.get(pc)
        if site is None or not cpu.cpsr & 0x20:
            return
        _, _, _, destination, base, kind, r6 = site
        if (operation.kind != kind or cpu.reg(base) != guest_address
                or not operation.address <= physical_address < operation.end
                or r6 is not None and cpu.reg(6) != r6
                or not self._code_matches(pc, site)):
            return
        if kind == 'program':
            # The second native DQ6 load must still differ from the first.
            if site[2] == 0x5FC680:
                if cpu.reg(7) != 0x40:
                    return
                first = cpu.reg(2)
            else:
                first = cpu.reg(5 if base == 1 else 1)
            if physical_address != operation.address or not (first ^ value) & 0x40:
                return
        elif value & 0x80:
            return  # Native DQ7 already selects the erase-complete branch.
        registers = tuple(cpu.reg(n) for n in range(15))
        self._waiting = dict(pc=pc, site=site, destination=destination, value=value,
                             registers=registers, cpsr=cpu.cpsr,
                             operation=operation, time=flash.time, due=operation.ready_at)
        self._wait_gate.arm()

    def _committed_wait(self, uc, address, size, data):
        proof, self._waiting = self._waiting, None
        self._wait_gate.disarm()
        machine, flash = self.machine, self.machine.flash
        if (proof is None or not self.enabled or not self.cooperative
                or machine.pending is not None or size != 2
                or address != proof['pc'] + 2 or machine.cpu.reg(15) != address
                or machine.cpu.cpsr != proof['cpsr']
                or flash.busy_reads is not None or flash.pending is not proof['operation']
                or flash.pending.finished or flash.time != proof['time']
                or flash.pending.ready_at != proof['due'] or proof['due'] <= flash.time
                or not self._code_matches(proof['pc'], proof['site'])):
            return
        registers = list(proof['registers'])
        registers[proof['destination']] = proof['value']
        if tuple(machine.cpu.reg(n) for n in range(15)) != tuple(registers):
            return
        self.cooperative_yields += 1
        machine.pending = ('device_wait', dict(source='nor', pc=address,
            poll_pc=proof['pc'], due=proof['due'],
            remaining_ticks=proof['due'] - flash.time,
            operation=flash.pending.kind, address=flash.pending.address))
        uc.emu_stop()

    def snapshot(self):
        return dict(enabled=self.enabled, cooperative=self.cooperative,
                    cooperative_yields=self.cooperative_yields,
                    policy='independent board-event boundary after committed original NOR busy load')

    def close(self):
        self.flush()
        self.enabled = self.cooperative = False
        self._wait_gate.close()
