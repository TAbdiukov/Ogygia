"""Console observation of the original JBlend exception exits."""
from hashlib import sha256
from struct import unpack, unpack_from
import sys
from weakref import WeakKeyDictionary, ref

from unicorn import UC_HOOK_CODE, UcError

from phoneemu.memory import MemoryRegion

from .firmware import IMAGE_SHA256
from .flash import BASE as NOR_BASE, FACTORY_START, VOLUME_END
from .machine import LOW_RAM_END, MAIN_RAM_END, OT756Machine


EXIT_JUMP = 0x02F05744
# Thumb BL return addresses at the three terminal branches of the original
# throw routine. Normal VM stops and Runtime.exit share the jump veneer.
UNCAUGHT = {0x02F37955: 127, 0x02F3779F: 127, 0x02F377B3: -1}
FATAL_RETURN = 0x02F27BA1
HEAP_OOM_RETURN = 0x02F2D419
JUMP_BUFFER = 0x032A4C60
EXIT_STATUS = 0x032A4C64
PUBLISHED_IP = 0x00030A04
INTERN_TABLE = 0x0329C0E4
CODE = (
    (EXIT_JUMP, 8, 'fc0a85a37682569b6284591b1529ff474d5dad438261ea614bf0512728043621'),
    (0x02F37758, 0x228, '0f36cf62369336b0ad68e65ef72b49d5b400f70ab6ca60bb84244a873e768bbe'),
    (0x02F27B88, 0x28, '0da045fdfc916875f98be42059aeb09e1437de2c01874be5aeeadbb889506d8e'),
    (0x02F2D410, 0x14, '92daf4b52a66a01c93fb4bb727f46e28987d8061920e0305403e8c3b2831645f'),
)
_RAM = ((0x1000, LOW_RAM_END), (0x03000000, MAIN_RAM_END))
_READABLE = (*_RAM, (VOLUME_END, FACTORY_START))
_OBSERVERS = WeakKeyDictionary()
_BAD_METADATA = (ValueError, OSError, UcError)


def _read(machine, address, size, *, ram=False):
    # Inspect only bounded mapped RAM or the protected ROM metadata. A guest
    # pointer must never cause a diagnostic to invoke an MMIO read.
    ranges = _RAM if ram else _READABLE
    if (not 0 < size <= 128 or not any(a <= address < address + size <= b for a, b in ranges)
            or not any(type(r) is MemoryRegion and r.base <= address and address + size <= r.base + r.size
                       and 'r' in r.permissions for r in machine.memory.descriptors)):
        raise ValueError('JBlend diagnostic pointer is outside readable memory')
    return machine.memory.read(address, size)


def _word(machine, address, *, ram=False):
    if address & 3:
        raise ValueError('Unaligned JBlend diagnostic word')
    return unpack('<I', _read(machine, address, 4, ram=ram))[0]


def _text(machine, pointer):
    if pointer == 0:
        return ''
    if pointer & 3:
        raise ValueError('Unaligned JBlend name node')
    length = unpack('<H', _read(machine, pointer + 4, 2))[0]
    if not length:
        return ''
    name = _read(machine, pointer + 8, length).decode('utf-8', 'replace')
    if not name.isprintable():
        raise ValueError('Non-printable JBlend name')
    return name


def _class_name(machine, pointer):
    if not pointer or pointer & 3:
        raise ValueError('Invalid JBlend class pointer')
    package, simple = unpack('<II', _read(machine, pointer + 8, 8))
    name = _text(machine, simple)
    if not name:
        raise ValueError('Missing JBlend class name')
    package_name = _text(machine, package)
    return f'{package_name}/{name}' if package_name else name


def _method_name(machine, identifier):
    table = _word(machine, INTERN_TABLE, ram=True)
    node = _word(machine, table + 8 + 4 * (identifier % 256))
    # Check a single bucket with a hard cap, including on a corrupt list.
    for _ in range(32):
        if not node or node & 3:
            break
        next_node, _, key = unpack('<IHH', _read(machine, node, 8))
        if key == identifier:
            return _text(machine, node)
        node = next_node
    return ''


def _published_method(machine):
    ip = _word(machine, PUBLISHED_IP, ram=True)
    frame = _word(machine, PUBLISHED_IP + 0x10, ram=True)
    if not frame:
        return ''
    method = _word(machine, frame + 0xC, ram=True)
    if not method or method & 3:
        return ''
    record = _read(machine, method, 28)
    code = unpack_from('<I', record, 4)[0]
    length = unpack_from('<H', record, 16)[0]
    if not code or not 0 <= ip - code < length:
        return ''
    cls = _class_name(machine, unpack_from('<I', record, 24)[0])
    identifier = unpack_from('<H', record)[0]
    try:
        name = _method_name(machine, identifier)
    except _BAD_METADATA:
        name = ''
    label = f'{cls}.{name}' if name else f'{cls} (method 0x{method:08X})'
    return f'{label}+0x{ip-code:X}'


def _stderr(message):
    print(message, file=sys.stderr, flush=True)


class JavaExceptionReporter:
    def __init__(self, machine, emit):
        self.machine = ref(machine)
        self.image = machine.firmware
        self.emit = emit
        self.hook = None

    def install(self, machine):
        for address, size, digest in CODE:
            start = address - NOR_BASE
            original = self.image.data[start:start + size]
            if sha256(original).hexdigest() != digest or machine.memory.read(address, size) != original:
                raise ValueError('Original JBlend exit code differs')
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self._observe, begin=EXIT_JUMP, end=EXIT_JUMP)

    def _observe(self, uc, address, width, data):
        machine = self.machine()
        if (self.hook is None or machine is None or machine.firmware is not self.image
                or machine.pending is not None or address != EXIT_JUMP or width != 2):
            return
        cpu = machine.cpu
        try:
            origin = cpu.reg(14)
            status = UNCAUGHT.get(origin)
            if status is None and origin != FATAL_RETURN:
                return
            if cpu.cpsr & 0x3F != 0x33 or cpu.reg(15) != EXIT_JUMP:
                return
            fatal_heap = origin == FATAL_RETURN
            if fatal_heap:
                if _word(machine, cpu.reg(13) + 4, ram=True) != HEAP_OOM_RETURN:
                    return
                status = 127
            if (cpu.reg(1) != status & 0xFFFFFFFF
                    or cpu.reg(0) != _word(machine, JUMP_BUFFER, ram=True)
                    or not cpu.reg(0)
                    or _word(machine, _word(machine, EXIT_STATUS, ram=True), ram=True) != cpu.reg(1)):
                return
            # This fatal path supplies an original "OutOfMemoryError" message,
            # rather than a Java object from which to read a class name.
            exception = 'OutOfMemoryError' if fatal_heap else 'unknown Java exception'
            if not fatal_heap:
                try:
                    obj = _word(machine, cpu.reg(5), ram=True)
                    exception = _class_name(machine, _word(machine, obj, ram=True)).replace('/', '.')
                except _BAD_METADATA:
                    pass
            try:
                method = _published_method(machine)
            except _BAD_METADATA:
                method = ''
            reason = 'fatal VM allocation' if fatal_heap else 'uncaught exception'
            site = (origin & ~1) - 4
            context = f', published Java frame {method}' if method else ''
            self.emit(f'[OT756] JBlend stopped: {exception} ({reason}, VM status {status}, '
                      f'native PC 0x{site:08X}, quantum {machine.quanta}{context})')
        except Exception:
            # Host diagnostics must not alter the guest's exit or stop the phone
            # if memory metadata or the console is unavailable.
            return

    def close(self):
        hook, self.hook = self.hook, None
        machine = self.machine()
        if hook is not None and machine is not None:
            try:
                machine.uc.hook_del(hook)
            except UcError:
                pass


def attach(machine, emit=None):
    if type(machine) is not OT756Machine:
        return None
    detach(machine)
    if machine.firmware.sha256 != IMAGE_SHA256:
        return None
    reporter = JavaExceptionReporter(machine, emit or _stderr)
    try:
        reporter.install(machine)
    except Exception:
        reporter.close()
        return None
    _OBSERVERS[machine] = reporter
    return reporter


def detach(machine):
    if type(machine) is not OT756Machine:
        return
    reporter = _OBSERVERS.pop(machine, None)
    if reporter is not None:
        reporter.close()


def rebind(previous, replacement):
    if type(previous) is not OT756Machine or previous is replacement:
        return
    reporter = _OBSERVERS.get(previous)
    if reporter is not None:
        detach(previous)
        attach(replacement, reporter.emit)
