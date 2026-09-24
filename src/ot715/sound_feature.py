"""Provisional mode-eleven feature mask; only its native inactive branch is known.

The missing factory word is not recovered calibration. Only bit11 is exposed
to the observed consumer, with its cached feature already inactive. Original
instructions perform the test and return; no DSP result or callback is supplied.
"""
from types import MappingProxyType

from phoneemu.errors import Trap


SOUND_FEATURE_FIELDS = MappingProxyType({0x0E: bytes(4)})
LOAD_PC, BRANCH_PC = 0x03C03824, 0x03C0382A
WRAPPER_RETURN, CONSUMER_RETURN, OUTER_RETURN = 0x03C21847, 0x03C03823, 0x03C054DB
SOUND_BASE = 0x0307EB84


class SoundFeatureGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x10)
        table = record['index_table']
        offset = int.from_bytes(self.machine.read(table + 2 * 0x0E, 2), 'little')
        end = int.from_bytes(self.machine.read(table + 2 * 0x0F, 2), 'little')
        self.pointer = record['node'] + 4 + offset
        if offset != 868 or end - offset != 4 or self.pointer % 4:
            raise Trap('OT715 sound feature100E requires its original aligned word layout')
        self.record = (record['node'], self.machine.read(record['node'], record['size']))
        self.code = [(pc, fallback._original(pc, length)) for pc, length in (
            (0x03C03808, 0xA0), (0x03C054D0, 0x12),
            (0x03C21838, 0x12), (0x03C218EC, 4),
            (0x03C4662B, 12), (0x03F0BFB8, 46),
        )]
        self.active = False
        self.loads = self.branches = 0
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, LOAD_PC), (self.branch, BRANCH_PC))]

    def validate(self):
        if self.machine.read(self.pointer, 4) != SOUND_FEATURE_FIELDS[0x0E]:
            raise Trap('OT715 sound feature100E supports only its provisional zero bit11')
        address, expected = self.record
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 sound feature100E synthetic record changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 sound feature100E native code or metadata changed at {address:#010x}')

    def _mode_context(self):
        self.validate()
        cpu = self.machine.cpu
        if (cpu.cpsr & 31 != 0x13 or not cpu.cpsr & 0x20
                or (cpu.reg(4), cpu.reg(5), cpu.reg(6), cpu.reg(7)) != (5, 1, 11, SOUND_BASE)
                or self.machine.read(SOUND_BASE + 0x14, 1) != b'\x0b'
                or self.machine.read(SOUND_BASE + 0x10, 1) != b'\0'):
            raise Trap('OT715 sound feature100E requires its exact native sound caller: observed inactive mode-eleven consumer')

    def field(self, index, *, length):
        self.validate()
        if index != 0x0E:
            raise Trap('OT715 sound feature has no other typed field')
        if length:
            return
        self._mode_context()
        cpu = self.machine.cpu
        if (cpu.reg(14) != WRAPPER_RETURN or cpu.reg(2) != cpu.reg(13)
                or self.machine.u32(cpu.reg(13) + 4) != CONSUMER_RETURN
                or self.machine.u32(cpu.reg(13) + 28) != OUTER_RETURN):
            raise Trap('OT715 sound feature100E requires its exact native sound caller')
        self.active = True

    def _consumer(self, address):
        self.fallback._context_guard(address)
        self._mode_context()
        if self.machine.u32(self.machine.cpu.reg(13) + 20) != OUTER_RETURN:
            raise Trap('OT715 sound feature100E consumer return changed')

    def load(self, uc, address, size, data):
        if not self.active:
            return
        self._consumer(address)
        cpu = self.machine.cpu
        if cpu.reg(0) != self.pointer or cpu.reg(1) != 1:
            raise Trap('OT715 sound feature100E native word pointer changed')
        self.loads += 1

    def branch(self, uc, address, size, data):
        if not self.active:
            return
        self._consumer(address)
        cpu = self.machine.cpu
        if cpu.reg(0) != 0 or cpu.reg(1) != 1 << 11 or not cpu.cpsr & (1 << 30):
            raise Trap('OT715 sound feature100E original zero-bit branch changed')
        self.branches += 1
        self.active = False
        self.machine.trace('hle', 'sound_feature_disabled', resource=0x100E, sound_mode=11,
                           bit=11, value=0, confidence='PROVISIONAL already-inactive feature',
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x100E, bytes=4, active=self.active, loads=self.loads,
                    branches=self.branches, sound_mode=11, bit=11, value=0,
                    limitation='provisional bit11 only, exact caller with cached feature inactive')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
