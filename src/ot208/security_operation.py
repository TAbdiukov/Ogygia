"""Read-only native SE call evidence; never reads an output/device register."""
import hashlib

from phoneemu.errors import Trap


WRAPPERS = {
    'original': (0xD69CC, 'f79ca6af7f734fd14d89631314f8e740ad8a40cc023a67e9674cf94180dbd6c4'),
    'alnl1-unlocked': (0xD685C, '90ec74730888c904c8b36c6f1200c7e9de4ddec40a8c5280ed1742245cbf026f'),
}
WRAPPER_SIZE = 0x9C
MAX_SOURCE_BYTES = 4 * 1024 * 1024


def _ordinary_error(machine, address, size, permission='r'):
    if (type(address) is not int or type(size) is not int or address < 0
            or size < 0 or address + size > 0x100000000):
        return 'invalid_or_wrapping_extent'
    if not any(permission in region.permissions and region.base <= address
               and address + size <= region.base + region.size
               for region in machine.memory.descriptors):
        return 'outside_readable_ordinary_memory' if permission == 'r' else 'outside_writable_ordinary_memory'
    return None


def _ordinary_bytes(machine, address, size):
    error = _ordinary_error(machine, address, size)
    if error:
        return None, error
    return machine.read(address, size), None


def capture_native_security_call(machine, address):
    """Capture the pre-prologue ABI, with source hashes rather than payload.

    Original/raw wrappers agree on r0=direction, r1=source, r2=byte count,
    r3=seed pointer, stack0=mode and stack4=destination. Raw code forces DIS0
    clear and can append two source-only flush writes for an odd word count.
    A captured call is an attempt, not successful decryption/authentication.
    """
    offset, fingerprint = WRAPPERS[machine.profile.variant]
    if address != machine.profile.image_base + offset:
        raise Trap('Native SE observer entry disagrees with the selected variant')
    wrapper, error = _ordinary_bytes(machine, address, WRAPPER_SIZE)
    if error or hashlib.sha256(wrapper).hexdigest() != fingerprint:
        raise Trap('Native SE wrapper fingerprint disproves this image profile')
    registers = [machine.cpu.reg(index) for index in range(4)]
    direction, source, length, seed_pointer = registers
    stack = machine.cpu.reg(13)
    result = dict(pc=address, lr=machine.cpu.reg(14), sp=stack,
                  arguments=registers, direction_selector=direction,
                  operation='encrypt' if direction == 1 else 'decrypt',
                  source=source, length=length, seed_pointer=seed_pointer,
                  control_before=machine.security.control,
                  engine_counts_at_entry={name: getattr(machine.security, name) for name in
                                          ('seed_writes', 'source_writes', 'output_reads')},
                  source_digest_scope='declared live memory at call entry; not observed BSRC stream',
                  classification='CONFIRMED native call inputs; output UNKNOWN',
                  status='attempted', errors=[])
    words, error = _ordinary_bytes(machine, stack, 8)
    if error:
        result['errors'].append('stack:' + error)
    else:
        mode = int.from_bytes(words[:4], 'little')
        result.update(mode_word=mode, mode=mode & 0xE,
                      destination=int.from_bytes(words[4:], 'little'),
                      predicted_control=(machine.security.control & ~15) | (mode & 0xE))
        destination = result['destination']
        result['source_destination_overlap'] = source < destination + length and destination < source + length
        error = _ordinary_error(machine, destination, length, permission='w')
        if error:
            result['errors'].append('destination:' + error)
    seed, error = _ordinary_bytes(machine, seed_pointer, 4)
    if error:
        result['errors'].append('seed:' + error)
    else:
        result['seed'] = int.from_bytes(seed, 'little')
    result['word_aligned'] = (not ((source | length | seed_pointer | stack | result['destination']) & 3)
                              if 'destination' in result else None)
    if not length & 3:
        count = length // 4
        result.update(expected_output_words=count, trailing_source_only_zeros=(-2 * count) & 3)
    if length > MAX_SOURCE_BYTES:
        result['errors'].append('source:hash_bound_exceeded')
    else:
        payload, error = _ordinary_bytes(machine, source, length)
        if error:
            result['errors'].append('source:' + error)
        else:
            result['live_source_sha256'] = hashlib.sha256(payload).hexdigest()
    offset = source - machine.profile.image_base
    if 0 <= offset <= offset + length <= len(machine.firmware.data):
        result['source_file_offset'] = offset
        result['image_source_sha256'] = hashlib.sha256(machine.firmware.data[offset:offset + length]).hexdigest()
    return result
