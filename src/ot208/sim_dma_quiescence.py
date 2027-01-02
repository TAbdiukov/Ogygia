"""Read-only proof of a completed SIM send before its later native cleanup.

RUN=0 and STR=1 can coexist.  This helper neither supplies status nor changes
either owner: its receipt must follow the existing SIMDMA status read.  Native
STOP/ACK remains required for every earlier transfer and is explicitly absent
for the last completed send.  The pending card response is preserved.
"""
from copy import deepcopy
from hashlib import sha256
import json

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


TAG = 'completed-local-sim-select-before-response-v1'
STATUS_ADDRESS, STATUS_PC, FENCE_PC = 0x80030000, 0x40000E9A, 0x40000ED0
START, STOP_PC, ACK_PC = 0x80030518, 0x08187C48, 0x08187C4E
STATUS_READ_TO_FENCE_READ_ADMISSIONS = 27
_SOURCE_KEYS = ('tag', 'command_serial', 'dma_idle_sha256', 'sim_dma_sha256',
    'card_sha256', 'last_transfer_sha256', 'last_request_sha256',
    'completed_payload_transfers', 'native_cleaned_transfers',
    'retained_start_word', 'pending_card_response_deadline')
_RECEIPT_KEYS = frozenset(('address', 'width', 'value', 'pc', 'instruction_clock',
    'device_tick', 'ordinal', 'source'))


def _guard(ok, message):
    if not ok:
        raise Trap('Unsupported OT208 completed SIM DMA fence proof: ' + message)


def _int(value, lo=0, hi=0xFFFFFFFFFFFFFFFF):
    return type(value) is int and lo <= value <= hi


def select_send_serial(serial):
    """A completed SELECT send, with command 2 reserved for GET RESPONSE."""
    return _int(serial, 1, 512) and serial != 2


def _typed_equal(actual, expected):
    if type(actual) is not type(expected):
        return False
    if type(expected) is list:
        return len(actual) == len(expected) and all(_typed_equal(a, b) for a, b in zip(actual, expected))
    return actual == expected


def _same(actual, expected):
    return type(actual) is dict and all(_typed_equal(actual.get(k), v) for k, v in expected.items())


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _completed_engine_source(*, dma, sim_dma, card, completion_bound, deadline_floor):
    """Shared structural checks; a bound is not an observed device clock."""
    _guard(_int(completion_bound, 1) and _int(deadline_floor, 1)
        and all(type(s) is dict for s in (dma, sim_dma, card)),
           'source metadata or current device clock is untyped')
    n = sim_dma.get('accepted_starts')
    _guard(select_send_serial(n) and _same(sim_dma, dict(enabled=True,
        firmware_sha256=UNLOCKED_IMAGE_SHA256, sequence_pending=False, configured=True,
        captured_configuration_writes=3*n, active_transfer=None, next_deadline=None)),
        'all accepted SIM transfers must have completed with no pending DMA work')
    _guard(_same(dma, dict(global_status_address=STATUS_ADDRESS,
        global_status_access_width=4, accepted_dma_starts=n, known_quiet=False,
        global_status=None, quiet_stop_pending=False))
        and _int(dma.get('quiet_stop_writes'), 1)
        and type(dma.get('quiet_ack_writes')) is int
        and dma['quiet_stop_writes'] == dma['quiet_ack_writes'],
        'retired reset-idle owner or actual cumulative start/quiet-pair history changed')
    rows, writes = sim_dma.get('completed_transfers'), sim_dma.get('captured_writes')
    _guard(type(rows) is list and len(rows) == n and type(writes) is list and len(writes) == 3*n,
           'complete native transfer and three-store programming histories are required')
    # Standby keeps polling after the final payload has been cleaned up. Reject
    # this other owner's phase before rewalking the whole transfer ledger.
    last = rows[-1]
    _guard(type(last) is dict and 'stop_pc' not in last and 'ack_pc' not in last,
           'this contract is only the completed last send before its native cleanup')
    previous_completion = 0
    for index, row in enumerate(rows):
        serial = index + 1
        _guard(_same(row, dict(address=START, width=4, value=0x8000, pc=0x080DC5E2))
            and (serial < 3 or _same(row, dict(command_serial=serial)))
            and _int(row.get('start_tick'), previous_completion)
            and _int(row.get('completion_tick'), row['start_tick']+1, completion_bound)
            and _int(row.get('byte_count'), 1, 255)
            and _int(row.get('frame_sp'), 1, 0xFFFFF)
            and type(row.get('control')) is int and row['control'] in (0x14, 0x40018),
            'native transfer serial, completion time, count or noninterrupting control changed')
        previous_completion = row['completion_tick']
        if serial < n:
            _guard(_same(row, dict(stop_pc=STOP_PC, ack_pc=ACK_PC)),
                   'each earlier transfer requires its real native cleanup STOP/ACK')
        receive = row['control'] == 0x40018
        address = row.get('destination_address') if receive else row.get('source_address')
        _guard(_int(address, 1, 0xFFFFF)
            and _same(writes[3*index], dict(address=0x8003052C, width=4,
                value=address, pc=0x080DC24C if receive else 0x080DC22A))
            and _same(writes[3*index+1], dict(address=0x80030514, width=4,
                value=row['control'], pc=0x080DC3BC))
            and _same(writes[3*index+2], dict(address=0x80030510, width=4,
                value=row['byte_count'], pc=0x080DC3C0)),
            'a completed transfer lost its actual native address/control/count stores')
        if serial < n and serial >= 2:
            setup = row.get('next_command_setup')
            previous = dict(row); previous.pop('next_command_setup', None)
            _guard(_same(setup, dict(command_serial=serial+1,
                previous_transfer_sha256=_digest(previous), setup_stop_pc=STOP_PC,
                setup_ack_pc=ACK_PC, configure_stop_pc=STOP_PC, configure_ack_pc=ACK_PC,
                run_stop_pc=STOP_PC, run_ack_pc=ACK_PC))
                and setup.get('run_request_sha256') == rows[index+1].get('card_request_sha256'),
                'next command lost its exact previous transfer and native setup/configure/run pairs')
    _guard(_same(last, dict(control=0x14, byte_count=2))
        and 'transfer_kind' not in last and 'next_command_setup' not in last
        and _same(sim_dma.get('registers'), {'0x80030518': 0x8000,
            '0x80030514': 0x14, '0x80030510': 2, '0x8003052c': last['source_address']}),
        'last completed send must retain its authored STR, source and exact CON14/COUNT2')
    first_select = n == 1
    _guard(_same(card, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
        sequence_pending=False, powered=True, atr_events=1 if first_select else 2,
        deactivations=0 if first_select else 1,
        t0_commands=n-1, pending_kind='t0', irq_asserted=False, wire_remaining=0,
        rx=[], tx=[0xA0, 0xA4, 0, 0, 2]))
        and _same(card.get('card'), dict(transactions=n-1))
        and _int(card.get('next_deadline'), deadline_floor),
        'the separate pending local-card response must remain pending and unconsumed')
    request = card.get('dma_request')
    _guard(type(request) is dict, 'the original SELECT needs its continuously observed INS token')
    first = dict(request)
    for key in ('receive_request', 'legacy_activation', 'later_requests'):
        first.pop(key, None)
    first.update(phase='awaiting-payload', transferred_payload=None)
    _guard(_same(rows[0], dict(frame_sp=0x245CC, source_address=0x2476D,
        byte_count=2, control=0x14, payload='7f20'))
        and request.get('phase') == 'payload-transferred'
        and request.get('transferred_payload') == '7f20'
        and _digest(first) == rows[0].get('card_request_sha256'),
        'the first native SELECT and complete payload must remain intact')
    recent = dma.get('recent')
    _guard(type(recent) is list and 1 <= len(recent) <= 32,
           'actual retired-idle start ledger is absent')
    if first_select:
        _guard(set(request) == set(first) and _same(card['card'], dict(resets=1, inserted=True))
            and _same(recent[-1], dict(operation='external_sim_channel5_start', address=START, width=4, value=0x8000)),
            'the first SELECT must retain its original card activation and start receipt')
    else:
        _check_later_sends(n, rows, request, recent)
    return dict(tag=TAG, command_serial=n, dma_idle_sha256=_digest(dma),
        sim_dma_sha256=_digest(sim_dma), card_sha256=_digest(card),
        last_transfer_sha256=_digest(last), last_request_sha256=last['card_request_sha256'],
        completed_payload_transfers=n, native_cleaned_transfers=n-1,
        retained_start_word=0x8000, pending_card_response_deadline=card['next_deadline'])


def _check_later_sends(n, rows, request, recent):
    later = request.get('later_requests')
    _guard(type(later) is list and len(later) == n-2,
           'every later transfer needs its continuously observed INS token')
    second = deepcopy(request.get('receive_request'))
    _guard(_same(rows[1], dict(frame_sp=0x245CC, transfer_kind='receive',
            destination_address=0x247A8, byte_count=22, control=0x40018))
        and _same(second, dict(phase='data-transferred', transferred_bytes=22))
        and type(rows[1].get('payload')) is str and len(rows[1]['payload']) == 44
        and second.get('transferred_payload') == rows[1]['payload'],
        'the original native GET RESPONSE and complete byte history must remain intact')
    second.update(phase='awaiting-start', transferred_bytes=0,
                  transferred_payload='', native_dma_start_tick=None)
    _guard(_digest(second) == rows[1].get('card_request_sha256'),
           'the original GET RESPONSE INS/caller/time history changed')
    for index, token in enumerate(later):
        row = rows[index+2]
        _guard(type(token) is dict, 'native INS token is not a mapping')
        original = dict(token)
        receive = row['control'] == 0x40018
        if receive:
            _guard(token.get('phase') == 'data-transferred'
                and type(token.get('transferred_bytes')) is int
                and token['transferred_bytes'] == row['byte_count']
                and token.get('transferred_payload') == row.get('payload'),
                'received byte history does not match its completed DMA')
            original.update(phase='awaiting-start', transferred_bytes=0,
                            transferred_payload='', native_dma_start_tick=None)
        else:
            _guard(token.get('phase') == 'payload-transferred'
                and token.get('source_payload') == row.get('payload') == token.get('transferred_payload'),
                'transmitted byte history does not match its completed DMA')
            original.update(phase='awaiting-payload', transferred_payload=None)
        _guard(_same(token, dict(command_serial=index+3, data_length=row['byte_count'],
            frame_sp=row['frame_sp']+8)) and _digest(original) == row.get('card_request_sha256'),
            'completed DMA lost the exact original INS/caller/time/request digest')
    _guard(_same(later[-1], dict(header='a0a4000002', data_length=2,
        source_address=rows[-1]['source_address'])),
        'latest pending SELECT lost its actual native request')
    extended = min(n-2, len(recent))
    startup = recent[:-extended]
    if startup:
        first_starts = min(2, len(startup))
        _guard(all(_same(item, dict(operation='external_sim_channel5_start',
            address=START, width=4, value=0x8000)) and 'command_serial' not in item
            for item in startup[-first_starts:]), 'original legacy start ledger changed')
        # The bounded ledger can still include reset-idle observations before
        # the first two legacy starts have aged out of its window.
        boot = {
            'global_idle_read': (STATUS_ADDRESS, 0),
            'quiet_channel5_stop': (START, 0),
            'quiet_channel5_ack': (START+8, 0x8000),
        }
        for item in startup[:-first_starts]:
            operation = item.get('operation') if type(item) is dict else None
            _guard(type(operation) is str and operation in boot
                and _same(item, dict(address=boot[operation][0], width=4, value=boot[operation][1])),
                'reset-idle prefix was not an accepted read or quiet pair')
    for serial, item in enumerate(recent[-extended:], n-extended+1):
        _guard(_same(item, dict(operation='external_sim_channel5_start',
            address=START, width=4, value=0x8000, command_serial=serial,
            native_request_sha256=rows[serial-1]['card_request_sha256'],
            native_configuration_writes=3*serial)),
            'retired idle ledger lost its actual recent start continuity')


def completed_engine_source(*, dma, sim_dma, card, device_tick):
    """Existing strict FUTURE-response contract; no input credit occurs."""
    _guard(_int(device_tick, 1), 'current device clock is untyped')
    return _completed_engine_source(dma=dma, sim_dma=sim_dma, card=card,
        completion_bound=device_tick, deadline_floor=device_tick+1)


def publication_engine_source(*, dma, sim_dma, card, actual_device_tick):
    """Actual due-but-unpublished event, with all payload DMA before its deadline.

    The returned source hashes are identical to the earlier future-phase source
    for the same snapshots.  No historical observation or clock is invented:
    deadline-1 is only the strict upper bound on existing completion receipts.
    """
    deadline = card.get('next_deadline') if type(card) is dict else None
    _guard(_int(actual_device_tick, 1) and _int(deadline, 2, actual_device_tick),
        'publication needs its actual current due response deadline')
    return _completed_engine_source(dma=dma, sim_dma=sim_dma, card=card,
        completion_bound=deadline-1, deadline_floor=deadline)


def capture_status_read(*, dma, sim_dma, card, address, width, value, pc,
                        instruction_clock, device_tick, ordinal):
    """Seal a receipt AFTER the existing SIMDMA owner accepts its native read."""
    _guard(all(type(x) is int for x in (address, width, value, pc))
        and (address, width, value, pc) == (STATUS_ADDRESS, 4, 0, STATUS_PC)
        and _int(instruction_clock, 1) and _int(ordinal, 1),
        'only an actual accepted native W32 global-status zero may create a receipt')
    source = completed_engine_source(dma=dma, sim_dma=sim_dma, card=card, device_tick=device_tick)
    return dict(address=address, width=width, value=value, pc=pc,
        instruction_clock=instruction_clock, device_tick=device_tick, ordinal=ordinal, source=source)


def fence_proof(receipt, *, dma, sim_dma, card, instruction_clock, device_tick, pc,
                previous_ordinal=0):
    """Check the exact native27-admission read-to-read join without consuming any history."""
    _guard(type(receipt) is dict and set(receipt) == _RECEIPT_KEYS
        and _same(receipt, dict(address=STATUS_ADDRESS, width=4, value=0, pc=STATUS_PC))
        and _int(previous_ordinal) and _int(receipt.get('ordinal'), previous_ordinal+1)
        and _int(receipt.get('instruction_clock'), 1) and _int(receipt.get('device_tick'), 1)
        and type(pc) is int and pc == FENCE_PC
        and _int(instruction_clock, 1) and _int(device_tick, 1)
        and instruction_clock-receipt['instruction_clock'] == STATUS_READ_TO_FENCE_READ_ADMISSIONS
        and device_tick-receipt['device_tick'] == STATUS_READ_TO_FENCE_READ_ADMISSIONS,
        'fresh status receipt and exact uninterrupted native IDLE path are required')
    source = completed_engine_source(dma=dma, sim_dma=sim_dma, card=card, device_tick=device_tick)
    _guard(type(receipt.get('source')) is dict and set(receipt['source']) == set(_SOURCE_KEYS)
        and _digest(receipt['source']) == _digest(source),
        'DMA/card/retired-idle source changed after the real native status read')
    return dict(source, native_status_read_ordinal=receipt['ordinal'],
        native_status_read_cpu=receipt['instruction_clock'],
        native_status_read_tick=receipt['device_tick'])
