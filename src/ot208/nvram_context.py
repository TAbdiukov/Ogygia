"""Read-only provenance guard for the unlocked image's native NVRAM codec.

The hardware cipher is unknown. These checks identify ordinary firmware-created
record I/O; they do not authorize decoding imported flash or arbitrary SE calls.
"""
import hashlib
import re

from phoneemu.errors import Trap

from .security_operation import MAX_SOURCE_BYTES, WRAPPERS, WRAPPER_SIZE, _ordinary_error


# Addresses and hashes describe external native code, never replacement code.
CODE_SPANS = {
    'mode_wrapper': (0x080D6900, 0x24,
                     '07eab78db750f99a1e44e35f752f76cc2c5d36684025da2f28eec67469df9194'),
    'write': (0x081F60D0, 0x32A,
              '1dc60fdc8bf43f72dd6f2a75efdb384ec0d8d25d5f3bf4adfd25a52a4f27b077'),
    'read': (0x081F5E5C, 0x25E,
             '7a346d13c2fcbac7c89ca478329b02b5ea552a45540bd920e7da7ea610178d14'),
}
CALLERS = {0x081F6229: 'create', 0x081F6387: 'update', 0x081F5FBF: 'read'}
OUTER_CALLERS = {
    'write': frozenset(address + 5 for address in (
        0x0814799A, 0x08147A3C, 0x08147A60, 0x08147DDE, 0x081485E0,
        0x08148624, 0x081489CA, 0x08148A02, 0x08148AA8, 0x08148B36,
        0x08148B5E, 0x08148B7A, 0x081C999A, 0x081F6870, 0x081F688A,
        0x081F6D86)),
    'read': frozenset((0x081F5E51, 0x081F74DD)),
}
PATH_PREFIX = 'Z:\\NVRAM\\NVD_DATA\\'
_BASENAME = re.compile(r'[A-Z0-9_]{8}\Z', re.ASCII)


def _fail(reason):
    raise Trap('Unsupported OT208 native NVRAM context: ' + reason)


def _bytes(machine, address, size, *, writable=False):
    for permission in ('r', 'w') if writable else ('r',):
        error = _ordinary_error(machine, address, size, permission)
        if error:
            _fail(error)
    return machine.read(address, size)


def _word(machine, address):
    if type(address) is not int or address & 3:
        _fail('unaligned native word pointer')
    return int.from_bytes(_bytes(machine, address, 4), 'little')


def _code(machine, name):
    address, size, digest = CODE_SPANS[name]
    if hashlib.sha256(_bytes(machine, address, size)).hexdigest() != digest:
        _fail(name + ' native code fingerprint mismatch')


def _path(machine, address):
    # Native writer owns a 32-code-unit local pathname buffer. Never follow
    # unbounded strings, including when the read routine receives a caller path.
    raw = _bytes(machine, address, 64)
    terminator = next((index for index in range(0, 64, 2)
                       if raw[index:index + 2] == b'\0\0'), None)
    if terminator is None:
        _fail('unterminated native pathname')
    try:
        path = raw[:terminator].decode('utf-16-le', errors='strict')
    except UnicodeError:
        _fail('invalid native pathname encoding')
    basename = path.removeprefix(PATH_PREFIX)
    if not path.startswith(PATH_PREFIX) or not _BASENAME.fullmatch(basename):
        _fail('pathname outside supported native NVRAM directory')
    return path, basename


def capture_native_nvram_context(machine, fields):
    """Return current source bytes and validated native record provenance.

    Called synchronously at the SE wrapper's pre-prologue observer. This helper
    reads ordinary memory only and never writes guest state or accesses MMIO.
    The codec registry must separately authorize update/read paths and outputs.
    """
    if machine.profile.variant != 'alnl1-unlocked':
        _fail('only the selected unlocked native ABI is supported')
    offset, fingerprint = WRAPPERS['alnl1-unlocked']
    entry = machine.profile.image_base + offset
    if hashlib.sha256(_bytes(machine, entry, WRAPPER_SIZE)).hexdigest() != fingerprint:
        _fail('SE native code fingerprint mismatch')
    _code(machine, 'mode_wrapper')
    registers = [machine.cpu.reg(index) for index in range(4)]
    stack = machine.cpu.reg(13)
    if (fields.get('errors') or fields.get('pc') != entry
            or fields.get('lr') != 0x080D691F or machine.cpu.reg(14) != 0x080D691F
            or fields.get('sp') != stack or stack & 3
            or fields.get('arguments') != registers
            or fields.get('mode') != 14 or fields.get('mode_word') != 14
            or fields.get('direction_selector') not in (0, 1)):
        _fail('SE entry ABI mismatch')
    direction, source, length, seed_pointer = registers
    destination = fields.get('destination')
    if (fields.get('source') != source or fields.get('length') != length
            or fields.get('seed_pointer') != seed_pointer
            or direction != fields['direction_selector']
            or fields.get('operation') != ('encrypt' if direction else 'decrypt')
            or _word(machine, stack) != 14 or _word(machine, stack + 4) != destination
            or source != destination or (source | length | seed_pointer) & 3
            or not 0 < length <= MAX_SOURCE_BYTES):
        _fail('in-place aligned SE extent mismatch')
    caller = _word(machine, stack + 0x14)
    action = CALLERS.get(caller)
    if action is None or direction != (action != 'read'):
        _fail('unexpected native SE caller or direction')
    function = 'read' if action == 'read' else 'write'
    _code(machine, function)
    frame = stack + 0x18
    key_object = _word(machine, 0x6704)
    if seed_pointer != _word(machine, key_object + 0x14):
        _fail('native NVRAM seed pointer mismatch')
    if fields.get('seed') != _word(machine, seed_pointer):
        _fail('native NVRAM seed changed since observation')
    payload = _bytes(machine, source, length, writable=True)
    if hashlib.sha256(payload).hexdigest() != fields.get('live_source_sha256'):
        _fail('native source changed since observation')

    if action == 'read':
        path, basename = _path(machine, _word(machine, frame + 0x2C))
        first_record = _word(machine, frame + 0x30)
        index_or_count = _word(machine, frame + 0x34)
        size = _word(machine, frame + 0x38)
        encrypted = _word(machine, frame + 0x58)
        outer_caller = _word(machine, frame + 0x4C)
    else:
        path, basename = _path(machine, frame + 0x24)
        name = _bytes(machine, _word(machine, frame + 0x80), 9)
        if name != basename.encode('ascii') + b'\0':
            _fail('native basename and prepared pathname disagree')
        index_or_count = _word(machine, frame + 0x84)
        size = _word(machine, frame + 0x88)
        encrypted = _word(machine, frame + 0xA0)
        create_flag = _word(machine, frame + 0xA4)
        outer_caller = _word(machine, frame + 0x9C)
        if (create_flag == 1) != (action == 'create'):
            _fail('native create/update flag mismatch')
    if (outer_caller not in OUTER_CALLERS[function] or encrypted != 0x40
            or not 0 < size <= 0xFFFF or not 0 < index_or_count <= 0xFFFF):
        _fail('native record arguments or outer caller mismatch')
    # Preserve the unusual formula proved by the native instructions.
    padding = (size + 2) & 3
    stride = size + 2 + padding
    if stride & 3:
        _fail('native record stride does not fit the SE word ABI')
    if action == 'read':
        if (not 0 < first_record <= 0xFFFF or length != index_or_count * stride
                or _word(machine, frame + 0x24) != stride
                or _word(machine, frame + 0x10) != padding
                or _word(machine, frame + 0x1C) != length):
            _fail('native read extent or record layout mismatch')
    else:
        if length != stride or _word(machine, frame + 0x1C) != padding:
            _fail('native write extent or record layout mismatch')
        if action == 'create':
            if (_word(machine, frame + 0x6C) != source
                    or _word(machine, frame + 0x74) != stride):
                _fail('native create buffer mismatch')
        elif (_word(machine, stack + 0x10) != source
              or _word(machine, stack + 0x0C) != length):
            _fail('native update buffer mismatch')
        original = _bytes(machine, _word(machine, frame + 0x7C), size)
        checksum = bytes((sum(payload[:size:2]) & 255, sum(payload[1:size:2]) & 255))
        if (payload[:size] != original or payload[size:size + 2] != checksum
                or payload[size + 2:] != bytes(padding)):
            _fail('native prepared payload/checksum/padding mismatch')

    provenance = dict(kind='native-nvram', validated=True, action=action,
                      path=path, basename=basename, caller_lr=caller,
                      outer_caller_lr=outer_caller, frame_sp=frame,
                      record_size=size, packed_record_size=stride,
                      record_index_or_count=index_or_count, encrypted=True,
                      native_function=CODE_SPANS[function][0], seed_pointer=seed_pointer)
    if action == 'create':
        provenance['created_in_runtime'] = True
    if action == 'read':
        provenance['first_record'] = first_record
    return payload, provenance
