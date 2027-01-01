"""Apply selected startup defaults through the original OT-715 record APIs."""
from contextlib import nullcontext

from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.startup_settings import apply_setting, validate_mode
from .display import GUI_IMAGE_SHA256
from .resources import FLASH_BASE


BOUNDARY = 0x03DE0D28
BOOT_CALLER = 0x03DAD699
READ, WRITE = 0x03C127C6, 0x03C12968
READ_PART, WRITE_PART = 0x03C127D0, 0x03C12990
SET_INPUT_FLAG = 0x03DD99A6
CURRENT_TASK, UI_ENTRY = 0x25D4, 0x03DF07DD
SCRATCH_SIZE = 104
INPUT_MODE_RECORDS = (0x62C5, 0x62C6, 0x62C7)
ORIGINAL_GAME_KEYS = bytes((15, 13, 11, 17, 14))
OPTIMIZED_GAME_KEYS = bytes((11, 17, 13, 15, 14))

# Selector, original bytes, optimized bytes. Game directions are in the order
# used by the native Keypad editor, and digits are its translated action codes.
SETTINGS = (
    (0x622B, b'\x01', b'\x01'),  # Explicit language selection
    (0x6205, b'\x90', b'\x04'),  # Chinese S / English
    (0x62C5, b'\x00', b'\x01'),  # Native input selector uses 62C6 / 62C7
    (0x62C6, b'\x01', b'\x00'),  # PinYin / cleared by Latin
    (0x62C7, b'\x00', b'\x00'),  # Latin on the alternate input selector
    (0x6277, b'\x01', b'\x00'),  # Automatic / Manual keypad lock
    (0xB100, ORIGINAL_GAME_KEYS, OPTIMIZED_GAME_KEYS),
)
SETTING_CAPTIONS = {
    0x622B: ('Language selection', {b'\x00': 'Automatic', b'\x01': 'Explicit'}),
    0x6205: ('Language', {b'\x90': 'Simplified Chinese', b'\x04': 'English'}),
    0x6277: ('Keypad lock', {b'\x01': 'Automatic', b'\x00': 'Manual'}),
    0xB100: ('Games keypad (Up / Down / Left / Right / Action)',
             {ORIGINAL_GAME_KEYS: '6 / 4 / 2 / 8 / 5', OPTIMIZED_GAME_KEYS: '2 / 8 / 4 / 6 / 5'}),
}
INPUT_MODE_CAPTIONS = {b'\x00\x01\x00': 'PinYin', b'\x01\x00\x00': 'Latin'}

# Native profile slots use 100-byte homepages, 0x1ef-byte bearer records
# and 13-byte gateway rows. Manage only Profile 1, retaining the other slots.
FACTORY_HOMEPAGE = b'http://wap.monternet.com'.ljust(100, b'\0')
WAP_HOMEPAGE = b'http://gtrxac.fi/'.ljust(100, b'\0')
FACTORY_GATEWAY = bytes.fromhex('02 23f1 0a0000ac 23f1 0a0000ac')
WAP_GATEWAY = bytes.fromhex('02 23f1 7f000001 23f1 7f000001')
WAP_SETTINGS = (
    (0x910A, 0, 'WAP active profile', b'\0', b'\0'),
    (0x910E, 1, 'WAP Profile 1 GSM bearer', b'\1', b'\0'),
    (0x910E, 0x13F, 'WAP Profile 1 GPRS bearer', b'\1', b'\1'),
    (0x9108, 0, 'WAP Profile 1 homepage', FACTORY_HOMEPAGE, WAP_HOMEPAGE),
    (0x910F, 0, 'WAP Profile 1 gateway', FACTORY_GATEWAY, WAP_GATEWAY),
)


def wap_target(selector, current, original, optimized, restore):
    if restore:
        return original
    if selector == 0x9108:
        # Keep a user's homepage, replacing only the carrier default or an
        # empty native narrow/wide URL field. Wide strings start with 0x80.
        empty = {bytes(100), b'\x80'.ljust(100, b'\0'), b'http://'.ljust(100, b'\0'),
                 (b'\x80' + 'http://'.encode('utf-16-be')).ljust(100, b'\0'),
                 (b'\x80' + 'http://wap.monternet.com'.encode('utf-16-be')).ljust(100, b'\0')}
        return optimized if current == original or current in empty else current
    if selector == 0x910F:
        # Configured endpoints remain guest settings. The Internet gateway
        # chooser independently supplies the actual host UDP destination.
        if current != original and current[0] and any(current[3:7]):
            return current
    return optimized


def arm(machine, mode):
    """Choose the startup operation before the original reset is executed."""
    validate_mode(mode)
    if (mode != 'no-action'
            and (mode != 'optimized-first' or machine.flash.data == machine.flash._baseline)):
        if machine.flash.read_only:
            print('[OT715] Startup settings skipped because NVRAM is read-only.', flush=True)
        elif machine.firmware.sha256 != GUI_IMAGE_SHA256:
            if mode != 'optimized-first':
                raise ValueError('OT715 startup optimizations require the supported KK188451 firmware')
            print('[OT715] First-startup settings skipped for this firmware image.', flush=True)
        else:
            machine._startup_settings = StartupSettings(machine, mode == 'original-always')
    machine.startup_optimization_mode = mode


class StartupSettings:
    def __init__(self, machine, original):
        self.machine, self.original = machine, original
        self.work = None
        self.hook = machine._code_hook(self.boundary, BOUNDARY)

    def close(self):
        self.machine.uc.hook_del(self.hook)
        self.machine._startup_settings = None

    def boundary(self, uc, address, width, _):
        m, cpu = self.machine, self.machine.cpu
        if m.pending is not None:
            return
        tcb, sp, lr = m.u32(CURRENT_TASK), cpu.reg(13), cpu.reg(14)
        if self.work is None and lr != BOOT_CALLER:
            return
        offset = address - FLASH_BASE
        if (width != 2 or cpu.cpsr & 0x3F != 0x33 or m.irq.gate_depth
                or m.read(address, 8) != m.firmware.data[offset:offset + 8]):
            raise Trap(f'Unexpected OT715 startup context at {address:#010x}, '
                       f'width={width}, CPSR={cpu.cpsr:#x}, IRQ depth={m.irq.gate_depth}, LR={lr:#010x}')
        if self.work is None:
            task = next((entry for entry in m.tasks
                         if entry['tcb'] == tcb and entry['entry'] == UI_ENTRY
                         and entry['handle'] == 7), None)
            self.scratch = (sp - SCRATCH_SIZE) & ~7
            if (task is None or sp % 4
                    or not task['stack_base'] + 0x400 <= self.scratch < sp
                    < task['stack_base'] + task['stack_size']):
                raise Trap('Startup settings require the original OT715 UI stack')
            self.tcb, self.cpsr = tcb, cpu.cpsr
            self.registers = tuple(cpu.reg(i) for i in range(15))
            self.backup = m.read(self.scratch, sp - self.scratch)
            self.work = self.apply()
            operation = next(self.work)
        else:
            if tcb != self.tcb or sp != self.scratch:
                raise Trap('Startup settings returned on a foreign OT715 stack')
            try:
                operation = self.work.send(cpu.reg(0))
            except StopIteration:
                m.write(self.scratch, self.backup)
                for i, value in enumerate(self.registers):
                    cpu.set_reg(i, value)
                uc.reg_write(UC_ARM_REG_CPSR, self.cpsr)
                self.close()
                return
        pc, args = operation
        for i, value in enumerate(args):
            cpu.set_reg(i, value)
        cpu.set_reg(13, self.scratch)
        cpu.set_reg(14, BOUNDARY | 1)
        cpu.branch(pc | 1)

    def apply(self):
        m = self.machine
        # Resolve every record before queueing any changes. Original NOR
        # completion and ordinary firmware reads still own the stored values.
        values = {}
        for selector, original, optimized in SETTINGS:
            target = original if self.original else optimized
            status = yield READ, (selector, self.scratch, len(target))
            if status:
                raise Trap(f'OT715 startup record {selector:#06x} read returned {status:#x}')
            values[selector] = m.read(self.scratch, len(target)), target
        previous_input = b''.join(values[selector][0] for selector in INPUT_MODE_RECORDS)
        target_input = b''.join(values[selector][1] for selector in INPUT_MODE_RECORDS)
        with apply_setting('OT715', 'Input mode (0x62c5-0x62c7)', previous_input, target_input,
                           original=self.original, captions=INPUT_MODE_CAPTIONS):
            for selector, (current, target) in values.items():
                if selector in INPUT_MODE_RECORDS:
                    scope = nullcontext(current != target)  # Report these records together.
                else:
                    name, captions = SETTING_CAPTIONS[selector]
                    scope = apply_setting('OT715', f'{name} ({selector:#06x})', current, target,
                                          original=self.original, captions=captions)
                with scope as changed:
                    if not changed:
                        continue
                    m.write(self.scratch, target)
                    status = yield WRITE, (selector, self.scratch, len(target))
                    if status:
                        raise Trap(f'OT715 startup record {selector:#06x} write returned {status:#x}')
                    m.trace('host', 'startup_setting_queued', selector=selector,
                            previous=current.hex(), value=target.hex())
            # Refresh the flag through the native Input mode menu setter.
            yield SET_INPUT_FLAG, (int(self.original),)
        yield from self.apply_wap()

    def apply_wap(self):
        m = self.machine
        values = []
        for selector, offset, name, original, optimized in WAP_SETTINGS:
            status = yield READ_PART, (selector, self.scratch, len(original), offset)
            if status:
                raise Trap(f'OT715 startup WAP record {selector:#06x}+{offset:#x} '
                           f'read returned {status:#x}')
            current = m.read(self.scratch, len(original))
            target = wap_target(selector, current, original, optimized, self.original)
            values.append((selector, offset, name, current, target))
        for selector, offset, name, current, target in values:
            previous, value = current, target
            captions = None
            if selector == 0x9108:
                previous, value = current.rstrip(b'\0'), target.rstrip(b'\0')
                captions = {value: value.decode('ascii', errors='replace'),
                            previous: previous.decode('ascii', errors='replace')}
            elif selector == 0x910A:
                captions = {bytes([i]): f'Profile {i + 1}' for i in range(5)}
            elif selector == 0x910E:
                captions = {b'\0': 'Off', b'\1': 'On'}
            elif selector == 0x910F:
                captions = {FACTORY_GATEWAY: 'Carrier 10.0.0.172:9201',
                            WAP_GATEWAY: 'Virtual gateway 127.0.0.1:9201'}
            with apply_setting('OT715', name, previous, value,
                               original=self.original, captions=captions) as changed:
                if not changed:
                    continue
                m.write(self.scratch, target)
                status = yield WRITE_PART, (selector, self.scratch, len(target), offset)
                if status:
                    raise Trap(f'OT715 startup WAP record {selector:#06x}+{offset:#x} '
                               f'write returned {status:#x}')
                m.trace('host', 'startup_setting_queued', selector=selector, offset=offset,
                        previous=current.hex(), value=target.hex())
