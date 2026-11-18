"""Confine a native same-word microphone-bias reassertion until R1 is overwritten."""

from phoneemu.errors import Trap

from .voice_analog_bias_request import ADDRESS, STORE_PC
from .voice_dac_standalone import KEY as STANDALONE_VOICE


READ_PC = 0x0818462E
TIMER_PC, GATE_PC = 0x40001B80, 0x40001B82
TIMER_ADDRESS = 0x80200000
WORD = 0x24
PATH = (0x08184630, 0x08184632, STORE_PC, 0x08184636, 0x080D896C,
        0x080D8970, 0x40001B74, 0x40001B76, 0x40001B78, 0x40001B7A,
        0x40001B7C, 0x40001B7E, TIMER_PC, GATE_PC)
# The last two windows are from the unlocked native 0827C590 SRAM copy.
WINDOWS = ((READ_PC, READ_PC, 0xC), (0x080D896C, 0x080D896C, 12),
           (0x40001B74, 0x0827E104, 16), (0x40001BD4, 0x0827E164, 4))


def require(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 opaque wired bias reassertion: ' + detail)


class OpaqueVoiceBiasReassert:
    """Transient proof. The original route and reserved-bit masks stay authoritative."""

    representative = WORD

    @classmethod
    def admit(cls, machine, width):
        route = machine.voice_dac_route_requests
        if route is None or not route.enabled or machine.vapdn_authored_word() != (WORD, 0x3F):
            return None
        record = route._analog_request
        if type(record) is not dict or STANDALONE_VOICE not in record['proof']:
            return None
        route.validate_state()
        require(type(width) is int and width == 2, 'the native bias read is a halfword')
        return cls(machine)

    def __init__(self, machine):
        self.machine = machine
        self.entry = tuple(machine.cpu.reg(n) for n in range(16))
        sp = self.entry[13]
        require(self.entry[15] == READ_PC and machine.cpu.cpsr & 0xFF == 0xF3
            and self.entry[0] == self.entry[1] and self.entry[0] != 0xFFFFFFFF
            and self.entry[3:6] == (ADDRESS, 1, 0x45B24)
            and machine.read(0x45B2D, 1) == b'\x01'
            and not sp & 3 and 0x40 <= sp < 0x100000,
            'the masked native bias frame and existing active route changed')
        image = machine.firmware.data
        for live, original, length in WINDOWS:
            offset = original - 0x08000000
            require(machine.read(live, length) == image[offset:offset+length],
                'the live OR20, copied timer overwrite or veneer differs from the external image')
        self.step = 0
        self.board_store = self.global_store = self.timer_read = False
        self.stack_stores = 0

    @property
    def sequence_pending(self):
        return self.step < len(PATH)

    def observe_instruction(self, pc, *, r0, r1, r2, cpsr, sp):
        machine = self.machine
        require(self.sequence_pending and pc == PATH[self.step] and cpsr & 0xDF == 0xD3
            and machine.vapdn_authored_word() == (WORD, 0x3F),
            'instruction order, interrupt mask or known control lanes changed')
        if pc != GATE_PC:
            require(r1 == WORD, 'opaque lanes left the original R1 representative')
        if pc == 0x08184636:
            require(self.board_store and self.global_store, 'the actual halfword echo was not observed twice')
        if pc == GATE_PC:
            require(self.stack_stores == 4 and self.timer_read and sp == self.entry[13] - 0x38,
                'the native timer overwrite did not retire the opaque register')
        self.step += 1

    def write_override(self, address, width, value, *, pc, sp):
        require((address, width, value, pc, sp) == (ADDRESS, 2, WORD, STORE_PC, self.entry[13])
            and not self.board_store, 'only the same-word native bias echo is supported')
        self.board_store = True
        return True

    def preflight_read(self, address, width, pc):
        require((address, width, pc) == (TIMER_ADDRESS, 2, TIMER_PC)
            and self.stack_stores == 4 and not self.timer_read,
            'only the original timer clobber read can follow the bias echo')
        self.timer_read = True

    def observe_guest_write(self, address, width, value, *, pc):
        if pc == STORE_PC:
            require((address, width, value) == (ADDRESS, 2, WORD) and not self.global_store,
                'the global observer lost the same-word halfword echo')
            self.global_store = True
            return
        stack_values = (self.entry[4], self.entry[5], self.entry[7], 0x0818463B)
        index = self.stack_stores
        require(pc == 0x40001B74 and index < len(stack_values)
            and (address, width, value) == (self.entry[13] - 16 + 4 * index, 4, stack_values[index]),
            'a native store outside the untainted timer frame was attempted')
        self.stack_stores += 1

    def snapshot(self):
        return dict(read_pc=READ_PC, clobber_gate=GATE_PC, representative=WORD,
            known_mask=0x003F, unknown_mask=0xFFC0, sequence_pending=self.sequence_pending,
            board_store=self.board_store, global_store=self.global_store, timer_read=self.timer_read)
