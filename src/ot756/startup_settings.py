"""OT-756 startup preferences written through the original settings APIs."""
import json
import os
from pathlib import Path
import tempfile

from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from .flash import replace_storage_file


MODES = ('original-always', 'no-action', 'optimized-first', 'optimized-always')
DEFAULT_MODE = 'optimized-first'
MODE_LABELS = ('Original firmware defaults every startup', 'No action',
               'Optimized defaults on first startup only', 'Optimized defaults every startup')
BOUNDARY = 0x03DF6248  # GUI startup, before its first language and skin loads.
GUI_RETURN = 0x03DF4351
READ, WRITE = 0x03B35E70, 0x03B36050
OPEN_IMAGE, READ_IMAGE, CLOSE_IMAGE = 0x03C4398E, 0x03C44512, 0x03C439BE
STATIC_IMAGE, ELECTRIC_BLUE = 0x90A2A208, 0x90A4A402
TCB_CURRENT = 0x2D30
BUFFER_SIZE = 512
MAX_GIF_BYTES = 1 << 20

# Active kind-14 records from the supported original NOR, using the widths of
# the corresponding native getter/setter pairs. Only this feature's settings
# are restored by Original defaults.
SETTINGS = {
    0x602F: ('Language selection mode', 1, 1),
    0x6073: ('Language', 1, 0x99),
    0x607E: ('Input selection mode', 1, 0),
    0x607F: ('Input method', 1, 9),
    0x6080: ('Alternate input mode', 1, 0),
    0x603D: ('Home background', 4, 0x800004D2),
    0x6036: ('Home background mode', 1, 1),
    0x6037: ('Power-on screen mode', 1, 0),
    0x603A: ('Power-on image', 4, 0x90A2A206),
    0x6038: ('Power-off screen mode', 1, 0),
    0x603B: ('Power-off image', 4, 0x90A2A206),
    0x6115: ('Screen saver image or video', 4, 0x90AFAF01),
    0x6114: ('Screen saver', 1, 1),
    0x608E: ('Theme', 4, 0x90A4A417),
    0x608C: ('Individual display settings', 1, 2),
}
VALUE_LABELS = {
    0x6073: {5: 'English', 0x99: 'Russian'},
    0x607F: {0: 'Latin', 9: 'Cyrillic'},
    0x603A: {0x90A2A206: 'Red_Video.GIF', STATIC_IMAGE: 'Urban_Bridge.GIF'},
    0x603B: {0x90A2A206: 'Red_Video.GIF', STATIC_IMAGE: 'Urban_Bridge.GIF'},
    0x603D: {0x800004D2: 'Original Home photo', STATIC_IMAGE: 'Urban_Bridge.GIF'},
    0x6115: {0x90AFAF01: 'Blind.3GP', STATIC_IMAGE: 'Urban_Bridge.GIF'},
    0x6114: {1: 'Media', 2: 'Off'},
    0x608E: {ELECTRIC_BLUE: 'Electric Blue', 0x90A4A417: 'Scarlet'},
}


def preference_path():
    root = Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.config')
    return root / 'w5200emu' / 'ot756' / 'startup-settings.json'


def validate_mode(mode):
    if type(mode) is not str or mode not in MODES:
        raise ValueError('Invalid OT756 optimization mode')
    return mode


def restarts_now(mode):
    return mode in (MODES[0], MODES[3])


def load_preferences(path):
    try:
        settings = json.loads(path.read_text(encoding='utf8'))
    except FileNotFoundError:
        return DEFAULT_MODE
    if type(settings) is dict and set(settings) == {'mode'}:
        return validate_mode(settings['mode'])
    legacy = {'english', 'latin', 'static_images', 'light_grey', 'no_screensaver'}
    if (type(settings) is dict and settings and settings.keys() <= legacy
            and all(type(value) is bool for value in settings.values())):
        # A subset of former options cannot opt the user into the whole pack.
        return DEFAULT_MODE
    raise ValueError('Invalid OT756 startup settings preferences')


def save_preferences(path, mode):
    validate_mode(mode)
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump({'mode': mode}, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        replace_storage_file(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def arm(machine, mode):
    """Choose first-run defaults from the committed array before executing reset."""
    validate_mode(mode)
    startup = {'original-always': 'original', 'optimized-always': 'optimized'}.get(mode)
    if mode == DEFAULT_MODE and not machine.flash.sectors:
        startup = 'optimized'
    if machine.flash.read_only:
        if startup is not None:
            print('[OT756] Startup settings skipped because NVRAM is read-only.', flush=True)
        startup = None
    machine.startup_settings_mode = startup
    attach(machine)


def attach(machine):
    if machine.startup_settings_mode not in (None, 'original', 'optimized'):
        raise ValueError('Invalid saved OT756 startup settings mode')
    if machine.startup_settings_mode is not None:
        if machine.flash.read_only:
            raise ValueError('OT756 startup settings require writable NVRAM')
        machine._startup_settings = StartupSettings(machine)


def _gif_animated(data):
    # Skip encoded blocks without expanding the raster. None asks for more data.
    if len(data) < 13:
        return None
    offset = 13 + (3 << ((data[10] & 7) + 1) if data[10] & 0x80 else 0)
    frames = 0
    while offset < len(data):
        block = data[offset]
        offset += 1
        if block == 0x3B:
            return False
        if block == 0x2C:
            if len(data) < offset + 9:
                return None
            frames += 1
            if frames == 2:
                return True
            packed = data[offset + 8]
            offset += 10 + (3 << ((packed & 7) + 1) if packed & 0x80 else 0)
        elif block == 0x21:
            offset += 1
        else:
            return False
        while offset < len(data):
            size = data[offset]
            offset += 1 + size
            if size == 0:
                break
    return None


class StartupSettings:
    def __init__(self, machine):
        self.machine = machine
        self.work = None
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self.boundary, begin=BOUNDARY, end=BOUNDARY)

    def close(self):
        self.machine.uc.hook_del(self.hook)
        self.machine._startup_settings = None

    def boundary(self, uc, address, width, _):
        m, cpu = self.machine, self.machine.cpu
        if m.pending is not None:
            return
        if (width != 2 or cpu.cpsr & 0x3F != 0x33 or m.board.interrupts.depth
                or m.read(0x03161610, 1) != b'\1' or m.read(0x03161598, 1) != b'\1'
                or m.read(BOUNDARY, 0x2E) != m.firmware.data[0xDF6248:0xDF6276]):
            raise Trap('OT756 startup settings reached an unexpected native context')
        tcb, sp = m.u32(TCB_CURRENT), cpu.reg(13)
        if self.work is None:
            from .gui_wake import GUI_ENTRY
            if (not 0x1A3C <= tcb < 0x26BC or (tcb - 0x1A3C) % 0x40
                    or cpu.reg(14) != GUI_RETURN or cpu.reg(4) != (BOUNDARY | 1)):
                raise Trap('OT756 startup settings require the original GUI callback')
            base, size = m.u32(tcb + 0x18), m.u32(tcb + 0x1C)
            self.scratch = (sp - BUFFER_SIZE - 8) & ~7
            if (cpu.reg(10) != base or sp & 3
                    or not 0x1000 <= base < base + size <= 0x60000
                    or not base + 0x800 <= self.scratch < sp < base + size
                    or m.u32(base) != GUI_ENTRY):
                raise Trap('OT756 startup settings require the original GUI stack')
            self.tcb, self.sp, self.cpsr = tcb, sp, cpu.cpsr
            self.registers = tuple(cpu.reg(i) for i in range(15))
            self.original = m.read(self.scratch, sp - self.scratch)
            self.work = self.apply(m.startup_settings_mode)
            operation = next(self.work)
        else:
            if tcb != self.tcb or sp != self.scratch:
                raise Trap('OT756 startup settings returned on a foreign native stack')
            try:
                operation = self.work.send(cpu.reg(0))
            except StopIteration:
                m.write(self.scratch, self.original)
                for i, value in enumerate(self.registers):
                    cpu.set_reg(i, value)
                uc.reg_write(UC_ARM_REG_CPSR, self.cpsr)
                m.startup_settings_mode = None
                self.close()
                return
        pc, args = operation
        for i, value in enumerate(args):
            cpu.set_reg(i, value)
        cpu.set_reg(13, self.scratch)
        cpu.set_reg(14, BOUNDARY | 1)
        cpu.branch(pc | 1)

    def read(self, selector, size):
        status = yield READ, (selector, self.scratch, size)
        if status:
            raise Trap(f'OT756 startup settings read {selector:#06x} returned {status:#x}')
        return int.from_bytes(self.machine.read(self.scratch, size), 'little')

    def set(self, selector, size, target, current=None):
        if current is None:
            current = yield from self.read(selector, size)
        if current == target:
            return False
        self.machine.write(self.scratch, target.to_bytes(size, 'little'))
        status = yield WRITE, (selector, self.scratch, size)
        if status:
            raise Trap(f'OT756 startup settings write {selector:#06x} returned {status:#x}')
        names = VALUE_LABELS.get(selector, {})
        name = SETTINGS[selector][0]
        def formatted(value):
            code = f'{value:#0{2 + size * 2}x}'
            return f'{names[value]} ({code})' if value in names else code
        mode = self.machine.startup_settings_mode
        print(f'[OT756] Startup {mode} defaults | {name} ({selector:#06x}): '
              f'{formatted(current)} -> {formatted(target)}', flush=True)
        self.machine.trace('host', 'startup_setting_queued', mode=mode, selector=selector,
                           previous=current, value=target)
        return True

    def animated(self, file_id):
        if not file_id:
            return False
        if 0x90A2A201 <= file_id <= 0x90A2A208:
            return file_id == 0x90A2A201  # Only multi-frame file in the pinned factory image group.
        if file_id == 0x90AFAF01:
            return True  # Factory Blind.3GP.
        status = yield OPEN_IMAGE, (file_id, self.scratch, 1)
        if status:
            return False  # Preserve an unresolved or stale handset selection.
        handle = self.machine.read(self.scratch, 1)[0]
        data = bytearray()
        animated = False
        scan_at = BUFFER_SIZE
        count_ptr = self.scratch + BUFFER_SIZE
        while len(data) < MAX_GIF_BYTES:
            status = yield READ_IMAGE, (handle, self.scratch, BUFFER_SIZE, count_ptr)
            if status:
                break
            count = self.machine.u32(count_ptr)
            if not 0 < count <= BUFFER_SIZE:
                break
            data.extend(self.machine.read(self.scratch, count))
            if data[4:8] == b'ftyp':
                animated = True
                break
            if data[:6] not in (b'GIF87a', b'GIF89a'):
                break
            if len(data) >= scan_at or count < BUFFER_SIZE:
                result = _gif_animated(data)
                if result is not None:
                    animated = result
                    break
                scan_at *= 2
            if count < BUFFER_SIZE:
                break
        if not animated and data[:6] in (b'GIF87a', b'GIF89a'):
            animated = _gif_animated(data) is True
        status = yield CLOSE_IMAGE, (handle,)
        if status:
            raise Trap(f'OT756 startup image close returned {status:#x}')
        return animated

    def apply(self, mode):
        if mode == 'original':
            for selector, (_, width, original) in SETTINGS.items():
                yield from self.set(selector, width, original)
            return
        optimized = {0x602F: 1, 0x6073: 5, 0x607E: 1, 0x607F: 0, 0x6080: 0,
                     0x603D: STATIC_IMAGE, 0x6036: 1, 0x608E: ELECTRIC_BLUE,
                     0x608C: 2}
        for selector, value in optimized.items():
            yield from self.set(selector, SETTINGS[selector][1], value)
        # The firmware's static power screens and non-media modes keep their
        # current selections. Only a demonstrated animation needs replacing.
        for selector, mode_selector in ((0x603A, 0x6037), (0x603B, 0x6038)):
            if (yield from self.read(mode_selector, 1)) == 0:
                file_id = yield from self.read(selector, 4)
                if (yield from self.animated(file_id)):
                    yield from self.set(selector, 4, STATIC_IMAGE, current=file_id)
        screen_saver = yield from self.read(0x6114, 1)
        if screen_saver == 1:
            file_id = yield from self.read(0x6115, 4)
            if (yield from self.animated(file_id)):
                yield from self.set(0x6115, 4, STATIC_IMAGE, current=file_id)
        yield from self.set(0x6114, 1, 2, current=screen_saver)
