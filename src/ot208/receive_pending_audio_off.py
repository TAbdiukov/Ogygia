"""Read-only provenance for a queued first WT shutdown during job2 receive.

No input, notification, timing credit or guest write is produced here. The
existing receive owner retains its own request, gain, FIFO, epoch and budget.
"""
from copy import deepcopy
from hashlib import sha256
import json
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


TAG = 'job2-first-wt-pending-off-v1'
SOURCE_TAG = 'actual-first-wt-pending-off-source-v1'
SECOND_SOURCE_TAG = 'actual-second-wt-off-source-v1'
SOURCE_KEYS = {'tag', 'service', 'pre', 'authored_control'}
PROOF_KEYS = {'tag', 'job_serial', 'logical_serial', 'captured_device_tick', 'first_sp',
    'object_address', 'source', 'source_sha256', 'source_prefix_sha256', 'flags_hex',
    'queue_words', 'native_code_sha256'}
FLAGS = struct.pack('<HHII', 2, 0x1002, 5000, 256)
QUEUE = (0x10, 0, 2, 1, 0x08184AF9, 0x20040, 0x080D97F5, 0)
WINDOWS = ((0x080EAA64, 0x080EAA64, 0x1C),
           (0x080D9F48, 0x080D9F48, 0x54),
           (0x080D97F4, 0x080D97F4, 0x84),
           (0x40001820, 0x0827DDB0, 0x48),
           (0x40003200, 0x0827F790, 0xE4),
           (0x400036D8, 0x0827FC68, 0x30))


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 receive pending-WT-off join: ' + detail)


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _int(value, lo=0, hi=0xFFFFFFFFFFFFFFFF):
    return type(value) is int and lo <= value <= hi


def _fields(row, expected):
    return type(row) is dict and all(type(row.get(k)) is type(v) and row[k] == v for k, v in expected.items())


def source_snapshot(service, *, second=False):
    """Copy the selected fixed WT owner's real source and authoritative MCU word."""
    from .virtual_wt_stop_service import VirtualWTStopService, CONTROL
    if service is None:
        return None
    owner = VirtualWTStopService
    if second:
        from .virtual_second_wt_stop_service import VirtualSecondWTStopService
        owner = VirtualSecondWTStopService
    _guard(type(service) is owner, 'source is not the selected independent WT owner')
    pre = deepcopy(service._pre)
    if pre is not None:
        pre['registers'] = list(pre['registers'])
    word = service._word(CONTROL)
    _guard(type(word) in (tuple, list) and len(word) == 2 and all(type(n) is int for n in word),
        'authoritative MCU control metadata is unavailable')
    return dict(tag=SECOND_SOURCE_TAG if second else SOURCE_TAG, service=service.snapshot(),
        pre=pre, authored_control=list(word))


def _source(source, *, live, second=False, consumed=False, reopened=False):
    tag = SECOND_SOURCE_TAG if second else SOURCE_TAG
    _guard(type(source) is dict and set(source) == SOURCE_KEYS and source.get('tag') == tag,
        'actual fixed-stop source is missing or malformed')
    state, pre, control = (source[k] for k in ('service', 'pre', 'authored_control'))
    _guard(_fields(state, dict(enabled=True, firmware_sha256=UNLOCKED_IMAGE_SHA256,
        recorded_native_stop_requests=1, issued_notifications=7, completed_native_tick_events=7,
        event_stage=7, sequence_pending=False)) and state.get('next_deadline') is None,
        'the seven continuously observed stop notifications must be complete')
    request = state.get('request')
    _guard(type(pre) is dict and type(pre.get('registers')) is list and len(pre['registers']) == 16
        and all(_int(n, 0, 0xFFFFFFFF) for n in pre['registers'])
        and _int(pre.get('device_tick')) and _int(pre.get('kernel_tick'), 0, 0xFFFFFFFF),
        'the native pre-store registers and clock receipt are missing')
    registers = pre['registers']; address = registers[4]
    request_source = ('continuously-observed-second-native-store' if second
                      else 'continuously-observed-native-store')
    _guard(_int(address, 4, 0x100000 - 0x34) and not address & 3
        and all(registers[n] == value for n, value in ((0, 1), (5, 0x1C54C), (6, 0),
            (7, 0x082482D8), (13, 0x27FE4), (15, 0x080E90CE)))
        and _fields(request, dict(source=request_source, address=address + 1,
            width=1, value=1, pc=0x080E90CE, frame_sp=0x27FE4))
        and request.get('parents') == pre.get('parents') and type(pre.get('parents')) is dict
        and _int(request.get('store_device_tick')) and _int(request.get('commit_device_tick'))
        and request['store_device_tick'] == pre['device_tick'] <= request['commit_device_tick'],
        'native stop request lost its actual pre-store object/caller/parent source')
    parents = pre['parents']
    required_parents = ({'first_stop', 'first_keytone', 'initial_reply', 'afe', 'vbi', 'analog'} if second
                        else {'initial_ack_request', 'initial_ack_input', 'afe', 'vbi', 'analog'})
    _guard(set(parents) == required_parents
        and all(type(value) is str and len(value) == 64
            and all(c in '0123456789abcdef' for c in value) for value in parents.values()),
        'actual initial reply and CPU-output predecessor digests are incomplete')
    _guard(_fields(state.get('captured_native_stop_clear'),
        dict(address=address + 1, width=1, value=0, pc=0x0813D390))
        and _fields(state.get('captured_native_control3'),
        dict(address=0x5800041C, width=2, value=3, pc=0x080DCCA8)),
        'real native stop-flag clear and control3 output are required')
    events = state.get('virtual_inputs')
    _guard(type(events) is list and len(events) == 7, 'the spent seven-input notification history was lost')
    previous = request['commit_device_tick']
    for ordinal, event in enumerate(events, 1):
        _guard(_fields(event, dict(ordinal=ordinal, logical_source=31, mailbox=0x58000008,
            notification=19, control=0 if ordinal == 7 else 2))
            and set(event) == {'ordinal', 'logical_source', 'mailbox', 'notification', 'control', 'device_tick'}
            and _int(event.get('device_tick'), previous + 1),
            'the exact seven state-gated virtual notifications were reset or changed')
        previous = event['device_tick']
    _guard(type(control) is list and len(control) == 2 and all(type(n) is int for n in control),
        'authoritative control metadata is untyped')
    vbi = state.get('captured_pending_vbi839')
    invalidation = state.get('invalidating_stop_write')
    _guard(control == [3, 0xFFFF]
        and (_fields(invalidation, dict(address=address + 1, width=1, value=0, pc=0x080E8F50))
             if reopened else invalidation is None)
        and state.get('native_state2_observed') is consumed
        and (_fields(vbi, dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844))
             if consumed else vbi is None),
        'the captured stop must match the native OFF phase and retain authored control3')
    return address, previous


def _prefix(source):
    state = deepcopy(source['service'])
    for name in ('invalidating_stop_write', 'captured_pending_vbi839', 'native_state2_observed'):
        state.pop(name, None)
    return dict(service=state, pre=source['pre'])


def _code_hashes(view, *, live):
    result = []
    for target, source, size in WINDOWS:
        expected = view._image[source - 0x08000000:source - 0x08000000 + size]
        _guard(len(expected) == size and (not live or view._ordinary(target, size) == expected),
            'native queue/OR2/copy/reset/off callback code changed')
        result.append(sha256(expected).hexdigest())
    return result


def capture_pending_off(view, source):
    """Pure live guard; the pipeline commits the returned proof after all guards."""
    owner = view.owner
    _guard(owner.job_serial == 2 and type(owner.job_serial) is int
        and _int(view._serial, 5, 2740)
        and _int(view._stage, 0, 2) and owner._input_words == 3 * (view._serial - 1) + view._stage,
        'only an actual ordered job2 triplet owns this queued-off join')
    slot = (view._serial - 1) % 4
    address, last_event = _source(source, live=True)
    now = owner._clock()
    _guard(_int(now, last_event + 1), 'receive cannot precede its real final native WT service')
    _guard(view._ordinary(0xBB544, 12) == FLAGS
        and view._ordinary(0x45BAC, 32) == struct.pack('<8I', *QUEUE)
        and view._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
        and view._ordinary(0xBB4C0, 1) == b'\0'
        and int.from_bytes(view._ordinary(0x6B624, 4), 'little') == address
        and view._ordinary(address, 4) == b'\x05\0\x01\x64'
        and view._ordinary(address + 8, 0x20) == struct.pack('<8I', 0, 0, 0x7FFFFFFF,
            0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
        and view._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x0828AFE4, 0x3A6, 1),
        'queued first OFF, prior START, state10, source object or flag provenance changed')
    first_sp = view._regs(13) if view._stage == 0 else view._triplet.get('first_sp')
    _guard(first_sp == (0x40005C38 if slot == 3 else 0x40005C1C)
        and view._regs(13) == first_sp - (0x14 if slot == 3 and view._stage else 0),
        'the queued-off result is not this observed native callback frame')
    proof = dict(tag=TAG, job_serial=2, logical_serial=view._serial, captured_device_tick=now,
        first_sp=first_sp, object_address=address, source=deepcopy(source), source_sha256=_digest(source),
        source_prefix_sha256=_digest(_prefix(source)), flags_hex=FLAGS.hex(), queue_words=list(QUEUE),
        native_code_sha256=_code_hashes(view, live=True))
    if slot < 3:
        previous = view._triplet.get('pending_audio_off_proof') if type(view._triplet) is dict else None
        origin = (previous.get('deferred_origin') if type(previous) is dict
            and 'deferred_origin' in previous else previous)
        _guard(type(origin) is dict and set(origin) == PROOF_KEYS
            and origin.get('logical_serial') == view._serial - slot - 1
            and origin.get('source_sha256') == proof['source_sha256']
            and origin.get('source_prefix_sha256') == proof['source_prefix_sha256'],
            'same-frame immediate inputs require their actually completed queued-off deferred origin')
        validate_pending_off(view, origin)
        if view._stage == 0:
            latest = owner._input_latest
            _guard(type(latest) is dict and latest.get('job_logical_serial') == view._serial - 1
                and latest.get('stage') == 2 and latest.get('value') == 0
                and latest.get('coexisting_pending_native_audio_off') is True
                and _int(latest.get('device_tick'), origin['captured_device_tick'], now - 1),
                'next immediate callback lost its actual preceding published off-overlap word')
        proof['deferred_origin'] = deepcopy(origin)
    if view._stage:
        retained = view._triplet.get('pending_audio_off_proof')
        _guard(type(retained) is dict and _int(retained.get('captured_device_tick'), last_event + 1, now),
            'a later word cannot invent the first queued-off input receipt')
        proof['captured_device_tick'] = retained['captured_device_tick']
        _guard(proof == retained, 'one triplet changed its first queued-off source')
    return proof


def validate_pending_off(view, proof):
    """Validate an immutable receipt after native OFF/state2/retirement append."""
    if proof is None:
        return
    _guard(type(proof) is dict and _int(proof.get('logical_serial'), 5, 2740),
        'stored queued-off proof has no typed logical input')
    slot = (proof['logical_serial'] - 1) % 4
    _guard(set(proof) == (PROOF_KEYS if slot == 3 else PROOF_KEYS | {'deferred_origin'}) and proof.get('tag') == TAG
        and proof.get('job_serial') == 2 and type(proof.get('job_serial')) is int
        and proof.get('first_sp') == (0x40005C38 if slot == 3 else 0x40005C1C) and type(proof.get('first_sp')) is int
        and proof.get('flags_hex') == FLAGS.hex() and proof.get('queue_words') == list(QUEUE)
        and all(type(n) is int for n in proof['queue_words']), 'stored queued-off proof has an unsupported shape')
    address, last_event = _source(proof.get('source'), live=False)
    _guard(proof.get('object_address') == address and type(proof.get('object_address')) is int
        and proof.get('source_sha256') == _digest(proof['source'])
        and proof.get('source_prefix_sha256') == _digest(_prefix(proof['source']))
        and proof.get('native_code_sha256') == _code_hashes(view, live=False)
        and _int(proof.get('captured_device_tick'), last_event + 1, view.owner._clock()),
        'stored queued-off source, code, object or native chronology changed')
    if slot < 3:
        origin = proof['deferred_origin']
        _guard(type(origin) is dict and set(origin) == PROOF_KEYS
            and origin.get('logical_serial') == proof['logical_serial'] - slot - 1
            and origin.get('source_sha256') == proof['source_sha256']
            and origin.get('source_prefix_sha256') == proof['source_prefix_sha256']
            and _int(origin.get('captured_device_tick'), last_event + 1, proof['captured_device_tick']),
            'stored immediate input lost its one actual same-phase deferred ancestor')
        validate_pending_off(view, origin)
    callback = getattr(view.owner, '_audio_stop', None)
    _guard(callable(callback), 'stored queued-off proof lost its real first-WT source binding')
    current = callback()
    _guard(type(current) is dict and set(current) == SOURCE_KEYS and current.get('tag') == SOURCE_TAG
        and type(current.get('service')) is dict and type(current.get('pre')) is dict
        and type(current.get('authored_control')) is list and len(current['authored_control']) == 2
        and all(type(n) is int for n in current['authored_control'])
        and _digest(_prefix(current)) == proof['source_prefix_sha256'],
        'the immutable pre-store/request/seven-event history was replaced or rebased')
    state = current['service']; vbi = state.get('captured_pending_vbi839'); invalid = state.get('invalidating_stop_write')
    _guard(type(state.get('native_state2_observed')) is bool
        and (vbi is None or _fields(vbi, dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)))
        and (not state['native_state2_observed'] or vbi is not None)
        and (invalid is None or _fields(invalid, dict(address=address + 1, width=1))
            and _int(invalid.get('value'), 0, 0xFF) and _int(invalid.get('pc'), 0x08000000, 0x083FFFFF)
            or invalid == dict(pc=0x080E90CE, reason='repeated playing stop')),
        'later native output/state2/retirement may append evidence, not replace the spent source')
