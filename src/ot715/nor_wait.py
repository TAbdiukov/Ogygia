"""End an OT CPU slice after a proved native busy NOR load commits.

The original load, its value and the subsequent status-loop instructions remain
guest work. This observer only offers the board a scheduling boundary while a
known program/erase deadline is pending; it neither advances time nor completes
the transaction. The board advances its independent device clock at this known
wait boundary in either pacing mode; no CPU work is credited for that advance.
"""
from types import MappingProxyType

from phoneemu.cpu import UnicornCPU
from phoneemu.firmware import FirmwareImage
from phoneemu.machine import CoreMachine
from phoneemu.memory import AddressSpace

from .factory_resources import EXPECTED_SHA256, EXPECTED_SIZE
from .machine import OT715Machine


_REGISTER_READ, _REGISTER_METHOD = UnicornCPU._read_register, UnicornCPU.reg
_CPSR, _SNAPSHOT = UnicornCPU.cpsr, UnicornCPU.snapshot
_MACHINE_READ, _MEMORY_READ = CoreMachine.read, AddressSpace.read
_FIRST_MISMATCH = AddressSpace.first_mismatch


def _code_backing(machine):
    # Admit the ordinary field/method shape before touching any instance
    # getters. Custom properties retain the original per-span callback order.
    owner = type(machine)
    if (owner not in (CoreMachine, OT715Machine)
            or owner.__getattribute__ is not object.__getattribute__
            or getattr(owner, 'read', None) is not _MACHINE_READ
            or any('firmware' in vars(cls) or 'memory' in vars(cls)
                   for cls in owner.__mro__)):
        return None
    fields = vars(machine)
    image, memory = fields.get('firmware'), fields.get('memory')
    if (type(memory) is not AddressSpace
            or AddressSpace.__getattribute__ is not object.__getattribute__
            or AddressSpace.read is not _MEMORY_READ
            or AddressSpace.first_mismatch is not _FIRST_MISMATCH
            or type(image) is not FirmwareImage
            or FirmwareImage.__getattribute__ is not object.__getattribute__
            or 'data' in vars(FirmwareImage)):
        return None
    data = vars(image).get('data')
    if type(data) is not bytes:
        return None
    read, memory_read, compare = machine.read, memory.read, memory.first_mismatch
    if (getattr(read, '__func__', None) is not _MACHINE_READ
            or getattr(read, '__self__', None) is not machine
            or getattr(memory_read, '__func__', None) is not _MEMORY_READ
            or getattr(memory_read, '__self__', None) is not memory
            or getattr(compare, '__func__', None) is not _FIRST_MISMATCH
            or getattr(compare, '__self__', None) is not memory):
        return None
    return memory, data


def _registers(cpu):
    # Only the stock readers are interchangeable with a backend batch. Keep
    # replaced accessors' original fifteen calls and their observation order.
    if (type(cpu) is UnicornCPU
            and UnicornCPU.__getattribute__ is object.__getattribute__
            and UnicornCPU.reg is _REGISTER_METHOD
            and UnicornCPU._read_register is _REGISTER_READ
            and UnicornCPU.cpsr is _CPSR and UnicornCPU.snapshot is _SNAPSHOT
            and 'reg' not in vars(cpu) and '_read_register' not in vars(cpu)
            and 'snapshot' not in vars(cpu)):
        return tuple(_SNAPSHOT(cpu)['registers'][:15])
    return tuple(cpu.reg(n) for n in range(15))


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
        self._proof_data = None
        self._code_proofs = {}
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
        ranges = ((begin, end),)
        if raw_pc == 0x5FC680:
            # The blocking prelude's external-memory controller and saved
            # timing pointer literals are outside its instruction range.
            ranges += ((0x5FC7D4, 0x5FC7D8), (0x5FC7E0, 0x5FC7E4))
        machine = self.machine
        backing = _code_backing(machine)
        if backing is not None:
            memory, data = backing
            # Retain immutable expected bytes/geometry, never a successful
            # comparison. Every entry and retirement checks every live byte;
            # AddressSpace retires pointer geometry on mapping replacement.
            if self._proof_data is not data:
                self._proof_data = data
                self._code_proofs.clear()
            key = (pc, site)
            proofs = self._code_proofs.get(key)
            if proofs is None:
                proofs = tuple(proof for start, stop in ranges
                    for proof in ((pc - (raw_pc - start), data[start:stop]),
                                  (0x03A00000 + start, data[start:stop])))
                # A replaced/truncated image retains the ordinary read path,
                # including its handling of an empty expected byte string.
                if all(expected for _, expected in proofs):
                    self._code_proofs[key] = proofs
                else:
                    proofs = None
            if proofs is not None:
                return memory.first_mismatch(proofs) is None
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
        registers = _registers(cpu)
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
        if _registers(machine.cpu) != tuple(registers):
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
