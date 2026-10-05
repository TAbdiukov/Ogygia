"""Explicit test-only shortening of the original armed Infrared RTOS timer.

The native timer worker, expiry message, UI dispatch and serial close run
unchanged. This helper never appears in the emulator's production path.
"""
from hashlib import sha256
import struct


IMAGE_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
MANAGER, TABLE, COUNT, STRIDE = 0x0309330C, 0x030008DC, 43, 32
HANDLE_GLOBAL, IR_FLAGS = 0x030AAE2C, 0x030AB150
SETTINGS_KEY = 0x60E1
CODE_RANGES = ((0x03D820A6, 0x03D82146),
               (0x03D8232C, 0x03D8234C),
               (0x03DED3C8, 0x03DED408), (0x03DF0A74, 0x03DF0A9C),
               (0x03DB0F76, 0x03DB0F9E), (0x03DF1944, 0x03DF1998),
               (0x03DF874C, 0x03DF8750))
LOW_RANGES = ((0xAF30, 0xB01C), (0xB310, 0xB338), (0xB584, 0xB734),
              (0xB760, 0xB85A), (0xB946, 0xB958), (0xBB6C, 0xBB94))


def _u16(machine, address):
    return int.from_bytes(machine.read(address, 2), 'little')


def _u32(machine, address):
    return int.from_bytes(machine.read(address, 4), 'little')


def _node(address):
    return (type(address) is int and TABLE <= address < TABLE + COUNT * STRIDE
            and (address - TABLE) % STRIDE == 0)


def _queue(machine, *, remaining=None):
    """Return the original delta list with native cached head time accounted."""
    rows, seen, deadline = [], set(), 0
    address = _u32(machine, MANAGER + 4)
    while address:
        if not _node(address) or address in seen or len(rows) >= COUNT:
            raise ValueError('Infrared expiry test requires a bounded acyclic original timer list')
        seen.add(address)
        data = machine.read(address, STRIDE)
        period, delta, following, packet, callback = struct.unpack_from('<5I', data)
        handle = struct.unpack_from('<H', data, 0x14)[0]
        if (data[0x18] != 0 or handle & 255 != (address - TABLE) // STRIDE
                or data[0x1B] not in (0, 1) or data[0x1C] not in (0, 1) or period == 0
                or (following and not _node(following))):
            raise ValueError('Infrared expiry test found an unexpected active timer structure')
        effective = remaining if not rows and remaining is not None else delta
        deadline += effective
        rows.append(dict(address=address, handle=handle, period=period,
                         stored_delta=delta, delta=effective, deadline=deadline,
                         following=following, packet=packet, callback=callback,
                         repeat=data[0x19], paired=data[0x1B], resume=data[0x1C]))
        address = following
    return rows


def shorten_infrared_expiry(machine, *, native_delay, delay_ticks=1):
    """Shorten only the existing native Infrared timer; retain all other deadlines.

    ``native_delay`` must be the original R0 observed at03DED3C8 for the
    SETTINGS60E1 / unit4 / event62 arm. It is recorded, not guessed or replaced.
    Queue units are native timer counts and do not establish physical seconds.
    """
    if (type(native_delay) is not int or not 1 <= native_delay <= 255 or
            type(delay_ticks) is not int or delay_ticks < 1):
        raise ValueError('Infrared expiry test needs the observed native byte delay and positive shortening')
    data = machine.firmware.data
    if len(data) != 0x600000 or sha256(data).hexdigest() != IMAGE_SHA256:
        raise ValueError('Infrared expiry test supports only the investigated original firmware')
    if (getattr(machine, 'device_transaction', None) is not None or
            getattr(getattr(machine, 'irq_boundary', None), 'running', False) or
            getattr(getattr(machine, 'irq_boundary', None), 'replaying', False)):
        raise ValueError('Infrared expiry test requires a completed instruction/device boundary')
    for start, end in CODE_RANGES + LOW_RANGES:
        offset = start - 0x03A00000 if start >= 0x03A00000 else 0x507188 + start
        if machine.read(start, end - start) != data[offset:offset + end - start]:
            raise ValueError(f'Infrared expiry test original code/table changed at{start:#x}')
    if (machine.read(IR_FLAGS, 4) != b'\1\1\0\0' or
            machine.read(MANAGER, 4) != bytes(4)):
        raise ValueError('Infrared expiry test requires idle timer bookkeeping and enabled native Infrared')
    handle = _u16(machine, HANDLE_GLOBAL)
    if handle == 0 or handle == 0xFFFF or handle & 255 >= COUNT:
        raise ValueError('Infrared expiry test has no active native Infrared timer handle')
    address = TABLE + (handle & 255) * STRIDE
    remaining = _u32(machine, MANAGER + 0x14)
    if remaining <= delay_ticks:
        raise ValueError('Infrared expiry test must run before the next timer is due')
    before = _queue(machine, remaining=remaining)
    matches = [row for row in before if row['address'] == address]
    if len(matches) != 1 or matches[0] is before[0]:
        raise ValueError('Infrared expiry test target must be a later original delta-list timer')
    timer = matches[0]
    packet = timer['packet']
    expected_period = native_delay * 650 // 3 + 1  # Original AF6E/AF7A, unit4.
    if (timer['handle'] != handle or timer['period'] != expected_period or
            timer['callback'] != 0 or timer['repeat'] != 0 or timer['paired'] or
            timer['resume'] or packet & 3 or
            not 0x03000000 <= packet <= 0x031FFFE8):
        raise ValueError('Infrared expiry test timer differs from its observed native arm')
    payload = machine.read(packet, 24)
    if (int.from_bytes(payload[12:16], 'little') != 0x6000 or
            payload[20:22] != b'\0\x3e' or
            int.from_bytes(payload[8:10], 'little') != 0xFFFE or
            int.from_bytes(payload[10:12], 'little') != 0x56 or
            int.from_bytes(payload[16:18], 'little') != handle or
            payload[5] & 0x80 == 0):
        raise ValueError('Infrared expiry test requires the original waiting UI expiry packet')
    head = before[0]
    previous = before[before.index(timer) - 1]
    updates = {
        previous['address'] + 8: timer['following'],
        address + 4: delay_ticks,
        address + 8: head['address'],
        head['address'] + 4: remaining - delay_ticks,
        MANAGER + 4: address,
    }
    if timer['following']:
        following = next(row for row in before if row['address'] == timer['following'])
        delta = following['stored_delta'] + timer['stored_delta']
        if delta > 0xFFFFFFFF:
            raise ValueError('Infrared expiry test delta adjustment would overflow')
        updates[following['address'] + 4] = delta
    # All signatures, ownership, packet and arithmetic checks precede mutation.
    for target, value in updates.items():
        machine.write(target, struct.pack('<I', value))
    machine.write(MANAGER + 2, b'\1')  # Original B6D6 marks its new head for native rearm.
    after = _queue(machine)
    other_before = {row['handle']: row['deadline'] for row in before if row is not timer}
    other_after = {row['handle']: row['deadline'] for row in after if row['handle'] != handle}
    if other_before != other_after:
        raise RuntimeError('Infrared expiry test failed to retain unrelated timer deadlines')
    return dict(test_only=True, settings_key=SETTINGS_KEY, native_delay=native_delay,
                native_unit=4, original_period=timer['period'],
                original_remaining=timer['deadline'], shortened_remaining=delay_ticks,
                handle=handle, timer=address, packet=packet,
                packet_hex=payload.hex(), guest_time=machine.time,
                unrelated_deadlines_preserved=True, before=before, after=after)
