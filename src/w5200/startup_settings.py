"""Native V309 startup presets for WAP Profile 1 and UI language."""

from unicorn import UC_HOOK_CODE, UcError

from phoneemu.startup_settings import apply_setting, validate_mode
from .models.lg_w5200.machine import W5200_V309_SHA256
from .trace import Trap


PROFILES_LOADED = 0x011C8BE8  # Epilogue after task 64 copies all five WAP profiles.
PHONE_SETTINGS_LOADED = 0x01134CC6  # Task 64 has installed the saved language record.
COMMIT_PROFILE_SELECTION = 0x011C8E50
SAVE_PROFILES = 0x011C8EB0   # Send the settings to the native storage task.
SET_LANGUAGE = 0x0113AEB4
LANGUAGE = 0x081325BA
ACTIVE_PROFILE = 0x08142C6C
PENDING_PROFILE = ACTIVE_PROFILE + 1
DEFAULT_PROFILE = 0  # Native indices are zero-based. The handset displays Profile 1.
PROFILE_BASE = 0x0814366C
PROFILE_SIZE = 0x1C4
PROFILE_COUNT = 5
HOME = 0x18
IP = 0xBD
DIAL = 0x110
FACTORY_HOME = b'\x07http://\0'
OPTIMIZED_HOME = b'http://gtrxac.fi/'
OPTIMIZED_IP = b'\x7f\x00\x00\x01'
FACTORY_DIAL = b'\0\0\x01\0\0'
OPTIMIZED_DIAL = b'\x02\0\x01\x12\x3f'  # Native packed representation of 123.


def available(machine):
    return (machine.firmware.sha256 == W5200_V309_SHA256 and machine.code_base == 0x00FFFFF8
            and machine.config['memory']['ram_base'] == 0x08000000
            and machine.config['memory']['ram_size'] >= PROFILE_BASE + PROFILE_COUNT * PROFILE_SIZE - 0x08000000)


def arm(machine, mode):
    validate_mode(mode)
    if mode == 'no-action' or machine.flash.read_only or not available(machine):
        return
    if mode == 'optimized-first' and machine.flash.data.count(0xff) != machine.flash.size:
        return
    machine._startup_settings = StartupSettings(machine, original=mode == 'original-always')


class StartupSettings:
    def __init__(self, machine, *, original):
        self.machine = machine
        self.original = original
        self.saved = None
        self.hooks = {address: machine.uc.hook_add(UC_HOOK_CODE, self.step, begin=address, end=address)
                      for address in (PROFILES_LOADED, PHONE_SETTINGS_LOADED)}

    def step(self, uc, address, size, _data):
        m, cpu = self.machine, self.machine.cpu
        try:
            task = m.native.current()
            expected_size = 2 if address == PROFILES_LOADED else 4
            if size != expected_size or not cpu.cpsr & 0x20 or not task or task['logical_id'] != 64:
                raise Trap(f'W5200 startup settings expected the native UI task at {address:#010x}, '
                           f'instruction width {size}, task {task["logical_id"] if task else None}')
            if self.saved is None:
                self.sp, self.tcb = cpu.reg(13), task['tcb']
                self.boundary = address
                self.saved = cpu.save()
                self.operations = self.apply_profile() if address == PROFILES_LOADED else self.apply_language()
            elif address != self.boundary or cpu.reg(13) != self.sp or task['tcb'] != self.tcb:
                raise Trap('W5200 startup settings returned on a foreign stack')
            operation = next(self.operations, None)
            if operation is None:
                uc.hook_del(self.hooks.pop(address))
                cpu.restore(self.saved)
                self.saved = None
                if not self.hooks:
                    m._startup_settings = None
                return
            function, args = operation
            for reg, value in enumerate(args):
                cpu.set_reg(reg, value)
            cpu.set_reg(14, address | 1)
            cpu.branch(function | 1)
        except (Trap, UcError) as error:
            m.pending = ('trap', str(error))
            uc.emu_stop()

    def apply_profile(self):
        m = self.machine
        index = m.read(ACTIVE_PROFILE, 1)[0]
        if index >= PROFILE_COUNT:
            raise Trap(f'Invalid W5200 active WAP profile {index}')
        base = PROFILE_BASE + DEFAULT_PROFILE * PROFILE_SIZE
        changes = []
        for name, offset, factory, optimized in (
            ('homepage', HOME, FACTORY_HOME, bytes([len(OPTIMIZED_HOME)]) + OPTIMIZED_HOME + b'\0'),
            ('IP address', IP, bytes(4), OPTIMIZED_IP),
            ('dial number', DIAL, FACTORY_DIAL, OPTIMIZED_DIAL),
        ):
            if self.original:
                current = m.read(base + offset, len(optimized))
                target = factory.ljust(len(optimized), b'\0')
            else:
                current = m.read(base + offset, len(factory))
                empty = offset in (HOME, DIAL) and current[0] == 0
                if current != factory and not empty:
                    continue
                target = optimized
            if current != target:
                m.write(base + offset, target)
                changes.append(name)
        captions = {number: str(number + 1) for number in range(PROFILE_COUNT)}
        with apply_setting('W5200', 'WAP profile ID', index, DEFAULT_PROFILE,
                           original=self.original, captions=captions) as selected:
            if selected:
                # Supply the native confirmation input without opening the profile editor.
                m.write(PENDING_PROFILE, bytes([DEFAULT_PROFILE]))
                yield COMMIT_PROFILE_SELECTION, ()
            if selected or changes:
                yield SAVE_PROFILES, ()
                m.trace('host', 'startup_wap_profile_queued', previous_profile=index + 1,
                        profile=DEFAULT_PROFILE + 1, fields=changes)
        if changes:
            print(f'[W5200] Startup settings applied to WAP profile {DEFAULT_PROFILE + 1}: {", ".join(changes)}',
                  flush=True)

    def apply_language(self):
        m = self.machine
        current = m.read(LANGUAGE, 1)[0]
        target = 0 if self.original else 1
        with apply_setting('W5200', 'Language', current, target,
                           original=self.original, captions={0: 'Russian', 1: 'English'}) as changed:
            if changed:
                yield SET_LANGUAGE, (target,)
