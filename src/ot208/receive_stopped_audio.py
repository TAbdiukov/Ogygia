"""Read-only first-WT OFF/state2 and native omitted-marker provenance.

The existing job2 owner still owns every virtual receive word. This module
adds no sample, notification, clock credit, guest write or audio completion.
"""
from copy import deepcopy
import struct

from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest
from .receive_pending_audio_off import (_source, _prefix, _fields, _int,
    _code_hashes, validate_pending_off)

TAG = 'job2-first-wt-native-stopped-v1'
FLAGS = struct.pack('<HHII', 0, 2, 5000, 256)
QUEUE = (0, 0, 2, 2, 0x08184AF9, 0x20040, 0x080D97F5, 0)
KEYS = {'tag', 'job_serial', 'logical_serial', 'captured_device_tick', 'first_sp',
    'transition', 'transition_sha256', 'marker_omitted', 'normal_after_omission'}
TRANSITION_KEYS = {'first_serial', 'first_device_tick', 'source', 'source_sha256',
    'source_prefix_sha256', 'pending_triplet', 'pending_latest', 'native_code_sha256',
    'first_marker_observation'}


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 stopped-audio receive join: ' + detail)


def _stopped_source(source):
    _guard(type(source) is dict and type(source.get('service')) is dict,
        'the continuously observed first WT source is missing')
    state = source['service']
    _guard(state.get('native_state2_observed') is True
        and state.get('invalidating_stop_write') is None
        and _fields(state.get('captured_pending_vbi839'),
            dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)),
        'actual native OFF dequeue, VBI839 and end-handler state2 must precede this input')
    # Validate the common immutable first-stop prefix with its two now-appended
    # native receipts removed from this local view, never from stored history.
    prefix = deepcopy(source)
    prefix['service']['captured_pending_vbi839'] = None
    prefix['service']['native_state2_observed'] = False
    address, last_event = _source(prefix, live=False)
    return address, last_event


def _observation(view):
    from .virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs
    callback = getattr(view.owner, '_input_marker', None)
    _guard(callable(callback), 'the actual frame-marker owner is not bound')
    return VirtualReceiveJobUnderflowInputs._marker_observation(view, callback())


def _live(view, source):
    address, last_event = _stopped_source(source)
    _guard(view._ordinary(0xBB544, 12) == FLAGS
        and view._ordinary(0x45BAC, 32) == struct.pack('<8I', *QUEUE)
        and view._ordinary(0x45B74, 8) == bytes.fromhex('0001000101000000')
        and view._ordinary(0xBB4C0, 1) == b'\1'
        and view._ordinary(0x6B624, 4) == struct.pack('<I', address)
        and view._ordinary(address, 4) == b'\x02\0\x01\x64'
        and view._ordinary(address + 8, 32) == struct.pack('<8I', 0, 0, 0x7FFFFFFF,
            0x1C54C, 0x081B58D9, 0x1C9EC, 0x0813D2F9, 0x0813D36D)
        and view._ordinary(0x1C9EC, 12) == struct.pack('<3I', 0x0828AFE4, 0x3A6, 1),
        'the real stopped player, consumed first OFF, flags or startup asset changed')
    _code_hashes(view, live=True)
    _guard(_int(view.owner._clock(), last_event + 1), 'receive predates the actual WT stop')


def capture_stopped(view, source):
    """Pure guard; the normal pipeline commits only after its other guards."""
    owner = view.owner
    _guard(type(owner.job_serial) is int and owner.job_serial == 2
        and _int(view._serial, 5, 2739) and _int(view._stage, 0, 2)
        and owner._input_words == 3 * (view._serial - 1) + view._stage,
        'the ordered finite job2 input is required')
    _live(view, source)
    now = owner._clock(); slot = (view._serial - 1) % 4
    first_sp = view._regs(13) if not view._stage else view._triplet.get('first_sp')
    _guard(first_sp == (0x40005C38 if slot == 3 else 0x40005C1C)
        and view._regs(13) == first_sp - (0x14 if slot == 3 and view._stage else 0),
        'the stopped result caller frame changed')
    old = view._triplet; latest = owner._input_latest
    previous = old.get('stopped_audio_proof') if type(old) is dict else None
    fifo = view._words_at(0xB9E3C, 2); omitted = fifo[0] - fifo[1] == 2
    observation = _observation(view)
    if previous is None:
        _guard(view._stage == 0 and slot == 3 and omitted and type(old) is dict
            and old.get('coexisting_active_audio_state') is True
            and old.get('audio_marker_omitted') is False
            and type(old.get('pending_audio_off_proof')) is dict
            and type(latest) is dict and latest.get('job_logical_serial') == view._serial - 1
            and latest.get('stage') == 2 and latest.get('coexisting_pending_native_audio_off') is True,
            'first stopped callback requires its actually completed queued-OFF receive predecessor')
        validate_pending_off(view, old['pending_audio_off_proof'])
        _guard(digest(_prefix(source)) == old['pending_audio_off_proof']['source_prefix_sha256'],
            'the stopped source cannot replace the actual pending-OFF first-WT prefix')
        transition = dict(first_serial=view._serial, first_device_tick=now, source=deepcopy(source),
            source_sha256=digest(source), source_prefix_sha256=digest(_prefix(source)),
            pending_triplet=deepcopy(old), pending_latest=deepcopy(latest),
            native_code_sha256=_code_hashes(view, live=False), first_marker_observation=observation)
        normal = None
    else:
        validate_stopped(view, previous)
        transition = deepcopy(previous['transition']); normal = deepcopy(previous['normal_after_omission'])
        _guard(digest(source) == transition['source_sha256'], 'one stopped phase changed its actual first-WT source')
        if not view._stage:
            _guard(type(latest) is dict and latest.get('stage') == 2
                and latest.get('job_logical_serial') == view._serial - 1
                and latest.get('coexisting_native_stopped_audio') is True,
                'stopped inputs require their actual immediately preceding publication')
        first_frame = transition['first_device_tick'] // 160000
        if omitted:
            _guard(now // 160000 == first_frame and view._serial <= transition['first_serial'] + 3,
                'a repeated native marker omission cannot borrow the first stopped epoch')
        elif normal is None:
            _guard(not view._stage and slot == 3 and view._serial == transition['first_serial'] + 4
                and previous['marker_omitted'] is True and stopped_marker_join(owner, observation),
                'normal scheduling requires the full actual one-omission stopped epoch')
            normal = dict(first_normal_serial=view._serial, first_device_tick=now,
                native_marker_observation=observation, completed_latest=deepcopy(latest))
    proof = dict(tag=TAG, job_serial=2, logical_serial=view._serial, captured_device_tick=now,
        first_sp=first_sp, transition=transition, transition_sha256=digest(transition),
        marker_omitted=omitted, normal_after_omission=normal)
    if view._stage:
        proof['captured_device_tick'] = previous['captured_device_tick']
        _guard(proof == previous, 'one stopped triplet changed its first-word receipt')
    validate_stopped(view, proof)
    return proof


def stopped_marker_join(owner, observation):
    previous = owner._input_triplet
    proof = previous.get('stopped_audio_proof') if type(previous) is dict else None
    if type(proof) is not dict or proof.get('marker_omitted') is not True:
        return False
    transition = proof['transition']; latest = owner._input_latest
    old = transition['first_marker_observation']
    _guard(type(latest) is dict and latest.get('stage') == 2
        and latest.get('job_logical_serial') == transition['first_serial'] + 3
        and owner._input_serial == transition['first_serial'] + 4
        and observation['marker_count'] == old['marker_count']
        and observation['request_serial'] > old['request_serial']
        and observation['request_serial'] - old['request_serial'] == observation['superseded'] - old['superseded']
        and observation['accepted_barrier'] == old['accepted_barrier']
        and observation['owner_write_count'] > old['owner_write_count'],
        'one stopped marker omission lost its actual fresh producer/replacement accounting')
    return True


def validate_stopped(view, proof):
    _guard(type(proof) is dict and set(proof) == KEYS and proof.get('tag') == TAG
        and type(proof.get('job_serial')) is int and proof['job_serial'] == 2
        and _int(proof.get('logical_serial'), 5, 2739) and type(proof.get('marker_omitted')) is bool,
        'stored stopped-audio proof shape or classification changed')
    serial = proof['logical_serial']; slot = (serial - 1) % 4; transition = proof['transition']
    _guard(type(transition) is dict and set(transition) == TRANSITION_KEYS
        and proof['transition_sha256'] == digest(transition)
        and _int(transition.get('first_serial'), 8, serial) and transition['first_serial'] % 4 == 0
        and _int(transition.get('first_device_tick'), 1, view.owner._clock())
        and _int(proof.get('captured_device_tick'), transition['first_device_tick'], view.owner._clock())
        and type(proof.get('first_sp')) is int
        and proof['first_sp'] == (0x40005C38 if slot == 3 else 0x40005C1C),
        'stored stopped phase lost its actual first deferred caller/chronology')
    source = transition['source']; _stopped_source(source)
    _guard(transition['source_sha256'] == digest(source)
        and transition['source_prefix_sha256'] == digest(_prefix(source))
        and transition['native_code_sha256'] == _code_hashes(view, live=False),
        'stored native OFF/state2 source or code changed')
    prior, latest = transition['pending_triplet'], transition['pending_latest']
    _guard(type(prior) is dict and type(latest) is dict
        and prior.get('coexisting_active_audio_state') is True and prior.get('audio_marker_omitted') is False
        and latest.get('job_logical_serial') == transition['first_serial'] - 1
        and latest.get('stage') == 2 and latest.get('coexisting_pending_native_audio_off') is True
        and _int(latest.get('device_tick'), 1, transition['first_device_tick'] - 1),
        'stored stopped transition lost its actually published pending-OFF predecessor')
    observed = transition['first_marker_observation']; before = prior.get('native_marker_observation')
    names = {'marker_count', 'request_serial', 'owner_write_count', 'accepted_barrier', 'superseded'}
    _guard(type(observed) is dict and set(observed) == names
        and type(before) is dict and set(before) == names
        and all(_int(row.get(name)) for row in (observed, before) for name in names)
        and observed['marker_count'] == before['marker_count'] + 1
        and observed['request_serial'] == before['request_serial'] + 1
        and observed['superseded'] == before['superseded']
        and before['owner_write_count'] < observed['accepted_barrier']
        and observed['owner_write_count'] > observed['accepted_barrier']
        and type(prior.get('epoch')) is tuple and len(prior['epoch']) == 3
        and transition['first_device_tick'] // 160000 == prior['epoch'][0] + 1,
        'first stopped callback must retain the old marker consumption and fresh unconsumed next request')
    off = prior.get('pending_audio_off_proof')
    _guard(type(off) is dict and off.get('logical_serial') == latest['job_logical_serial']
        and off.get('source_prefix_sha256') == transition['source_prefix_sha256'],
        'stored queued-OFF and stopped sources do not share the same immutable first-WT history')
    validate_pending_off(view, off)
    from .receive_job_epoch_audio import validate_active, validate_transition
    validate_active(view.owner, prior.get('active_audio_proof'), True)
    validate_transition(view.owner, prior.get('audio_transition'), prior, latest, True)
    for callback, name in ((view._afe_start, 'afe'), (view._vbi_notification, 'vbi')):
        _guard(callable(callback) and digest(callback()) == prior['active_audio_proof'][name + '_sha256'],
            'native stopped audio cannot replace the real pending AFE/VBI output history')
    if proof['marker_omitted']:
        _guard(serial <= transition['first_serial'] + 3 and proof['normal_after_omission'] is None
            and proof['captured_device_tick'] // 160000 == transition['first_device_tick'] // 160000,
            'stored omitted-marker mode escaped its one actual stopped epoch')
    else:
        normal = proof['normal_after_omission']; first = transition['first_marker_observation']
        _guard(type(normal) is dict and set(normal) == {'first_normal_serial', 'first_device_tick',
            'native_marker_observation', 'completed_latest'}
            and normal.get('first_normal_serial') == transition['first_serial'] + 4
            and _int(normal.get('first_device_tick'), transition['first_device_tick'] + 1, proof['captured_device_tick'])
            and normal['first_device_tick'] // 160000 > transition['first_device_tick'] // 160000
            and normal.get('completed_latest', {}).get('job_logical_serial') == transition['first_serial'] + 3
            and normal['completed_latest'].get('stage') == 2
            and normal['completed_latest'].get('coexisting_native_stopped_audio') is True,
            'stored return to normal scheduling lost the actual omitted stopped epoch')
        marker = normal['native_marker_observation']
        _guard(marker['marker_count'] == first['marker_count']
            and marker['request_serial'] > first['request_serial']
            and marker['request_serial'] - first['request_serial'] == marker['superseded'] - first['superseded']
            and marker['accepted_barrier'] == first['accepted_barrier']
            and marker['owner_write_count'] > first['owner_write_count'],
            'stored stopped marker gap lost its one-omission accounting')
