"""Read-only first Wood enqueue ancestry; the existing receive owner owns data."""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest
from .cold_first_tone_request import source_snapshot, validate as validate_descriptor
from .receive_pending_audio_off import _fields, _int, _prefix, _code_hashes
from .receive_stopped_audio import _stopped_source, _observation, validate_stopped
from .variant import UNLOCKED_IMAGE_SHA256

TAG = 'job2-pending-first-wood-tone-v1'
SOURCE_TAG = 'actual-first-tone-program-source-v1'
SOURCE_KEYS = {'tag', 'stop', 'fir', 'med', 'operation', 'vbi', 'pending_parent_validation'}
FLAGS = struct.pack('<HHII', 2, 2, 5000, 256)
QUEUE = (0, 0, 3, 2, 0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040)
KEYS = {'tag', 'job_serial', 'logical_serial', 'captured_device_tick', 'first_sp',
    'first_serial', 'first_device_tick', 'first_marker_observation', 'source', 'source_sha256',
    'source_prefix_sha256', 'native_code_sha256', 'stopped_triplet', 'stopped_latest', 'captured_request_count'}


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 pending first-tone receive join: ' + detail)


def _typed_equal(left, right):
    return left == right and digest(left) == digest(right)


def _sources(view, source):
    _guard(type(source) is dict and set(source) == SOURCE_KEYS and source.get('tag') == SOURCE_TAG,
        'actual first-tone programming source is missing or malformed')
    stop, fir, med, operation, vbi = (source[k] for k in ('stop', 'fir', 'med', 'operation', 'vbi'))
    _guard(type(stop) is dict and type(stop.get('service')) is dict,
        'the actual first-WT source is required')
    historical = deepcopy(stop)
    historical['service']['invalidating_stop_write'] = None
    handle, last_tick = _stopped_source(historical)
    _guard(_typed_equal(stop['service'].get('invalidating_stop_write'),
        dict(address=handle + 1, width=1, value=0, pc=0x080E8F50)),
        'only the real new-open append may follow the first native state2')
    for state in (fir, med, operation, vbi):
        _guard(type(state) is dict and state.get('enabled') is True
            and state.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
            and state.get('sequence_pending') is False, 'a real independent programming owner is unavailable')
    descriptor = fir.get('cold_first_tone_request')
    validate_descriptor(view, descriptor, stop['service'])
    _guard(type(descriptor) is dict and _typed_equal(descriptor, med.get('cold_first_tone_request')),
        'completed FIR and MED must retain the same actually sealed request')
    source_bytes = view._image[0x23707E:0x23709E]
    writes = [dict(index=i, address=0x681073B4 + 2*i, width=2,
        value=int.from_bytes(source_bytes[2*i:2*i+2], 'little'), pc=0x080D97C4) for i in range(16)]
    _guard(_fields(fir, dict(captured_halfwords=16, mcu_copy_stores_complete=True,
        source_address=0x0823707E, destination_start=0x681073B4, copy_store_pc=0x080D97C4))
        and fir.get('source_sha256') == sha256(source_bytes).hexdigest()
        and _typed_equal(fir.get('captured_writes'), writes), 'the second ROM-derived sixteen stores changed')
    accesses = [dict(direction=direction, address=0x80400024, width=2, value=value, pc=pc)
        for direction, value, pc in (('read',0x900,0x080D8FDE),('write',0x100,0x080D8FE6),
            ('read',0x100,0x080D8FE8),('write',0x900,0x080D8FF0))]
    _guard(_fields(med, dict(completed=True, mcu_configuration_reads=2, mcu_configuration_writes=2,
        shared_configuration_word=0x900, shared_pending_operation_word=1))
        and _typed_equal(med.get('captured_accesses'), accesses), 'the original four configuration accesses changed')
    for state, name in ((fir,'first_copy_and_predecessor_history_sha256'), (med,'predecessor_history_sha256')):
        value = state.get(name)
        _guard(type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value),
            'the admitted programming predecessor digest is missing')
    validation = source.get('pending_parent_validation')
    _guard(type(validation) is dict and set(validation) == {'fir_parent_sha256','med_parent_sha256'}
        and validation.get('fir_parent_sha256') == fir['first_copy_and_predecessor_history_sha256']
        and validation.get('med_parent_sha256') == med['predecessor_history_sha256'],
        'the actual factory must freshly validate both private parent histories before this phase')
    _guard(_fields(operation, dict(issued=False, completed=False, operation_board_store_validated=False,
        operation_global_store_observed=False, configuration_read_verified=False,
        configuration_board_store_validated=False, configuration_global_store_observed=False,
        known_mask=0, unknown_mask=0xFFFF)) and operation.get('operation_partial_word') is None
        and operation.get('representative') is None
        and _fields(vbi, dict(mcu_notification_requests=0, pending_notification=False))
        and vbi.get('captured_request') is None,
        'the pending enqueue cannot claim a later operation, VBI or engine completion')
    return handle, descriptor, last_tick


def _code(view, live):
    hashes = _code_hashes(view, live=live)
    address, size = 0x080D97CC, 0x2C
    code = view._image[address-0x08000000:address-0x08000000+size]
    _guard(not live or view._ordinary(address,size) == code, 'native START enqueue/caller code changed')
    return [*hashes, sha256(code).hexdigest()]


def _retained_sources(view, source):
    """Freshly join immutable records; never rewrite a stored source or age."""
    callback = getattr(view.owner, '_audio_program', None)
    _guard(callable(callback), 'actual programming owner binding is missing')
    current = callback()
    _guard(type(current) is dict and current.get('tag') == SOURCE_TAG
        and type(current.get('fir')) is dict and type(current.get('med')) is dict
        and type(current.get('stop')) is dict,
        'actual retained programming records are unavailable')
    # Only the previous MED owner's two explicitly shared backing projections
    # can evolve. Its admitted records, descriptor and parent digest cannot.
    med_prefix = lambda row: {k:v for k,v in row.items()
        if k not in ('shared_configuration_word','shared_pending_operation_word')}
    _guard(_typed_equal(current['fir'], source['fir'])
        and _typed_equal(med_prefix(current['med']), med_prefix(source['med']))
        and _typed_equal(_prefix(current['stop']), _prefix(source['stop'])),
        'stored pending proof cannot replace the real immutable programming/first-stop records')


def _live(view, source):
    handle, descriptor, last_tick = _sources(view, source)
    _guard(view._ordinary(0xBB544,12) == FLAGS and view._ordinary(0x45BAC,40) == struct.pack('<10I',*QUEUE)
        and view._ordinary(0x45B74,8) == bytes.fromhex('0001000001000000')
        and view._ordinary(0xBB4C0,1) == b'\0'
        and view._ordinary(0x6B624,4) == struct.pack('<I',handle)
        and view._ordinary(handle,4) == b'\x03\0\x01\x64'
        and view._ordinary(handle+0x14,12) == struct.pack('<3I',0x1C54C,0x081B58D9,0x1C9EC)
        and view._ordinary(0x1C9EC,12) == struct.pack('<3I',0x082929AC,0x84,1)
        and view._ordinary(descriptor['med_request_address'],36) == struct.pack('<9I',*descriptor['request_words'])
        and view._ordinary(descriptor['ilm_address'],16) == struct.pack('<4I',*descriptor['ilm_words']),
        'the actual queued first Wood request, player or native OR2 state changed')
    _guard(_int(view.owner._clock(),last_tick+1), 'receive predates the first native stop')
    _code(view,True)
    producer, consumer = view._words_at(0xB9E3C,2)
    immediate = (view._serial-1)%4 < 3
    expected = ((0x08197419,0),(0,0),(0x08183655,3)) if immediate else ((0x08183581,6),(0x08197419,0),(0,0))
    row = lambda i: view._words_at(0xB9E44+8*(i%16),2)
    _guard(0 < consumer < producer and producer-consumer == 3
        and row(consumer-1) == ((0x08183581,6) if immediate else (0x08183655,3))
        and tuple(row(consumer+i) for i in range(3)) == expected,
        'the current callback ring must retain its normal actual marker and NULL tail')


def capture_pending_first_tone(view, source):
    owner = view.owner
    _guard(type(owner.job_serial) is int and owner.job_serial == 2 and _int(view._serial,5,2739)
        and _int(view._stage,0,2) and type(owner._input_words) is int
        and owner._input_words == 3*(view._serial-1)+view._stage,
        'the ordered existing job2 triplet is required')
    _live(view,source)
    previous = view._triplet.get('pending_audio_proof') if type(view._triplet) is dict else None
    now, slot = owner._clock(), (view._serial-1)%4
    first_sp = view._regs(13) if not view._stage else view._triplet.get('first_sp')
    _guard(first_sp == (0x40005C38 if slot==3 else 0x40005C1C)
        and view._regs(13) == first_sp-(0x14 if slot==3 and view._stage else 0), 'native result caller changed')
    if slot == 3 and not view._stage:
        stopped, latest = deepcopy(view._triplet), deepcopy(owner._input_latest)
        old = stopped.get('stopped_audio_proof') if type(stopped) is dict else None
        _guard(type(old) is dict and old.get('marker_omitted') is True,
            'first tone enqueue requires the actually completed stopped omission')
        validate_stopped(view,old)
        origin = dict(first_serial=view._serial,first_device_tick=now,
            first_marker_observation=_observation(view),stopped_triplet=stopped,stopped_latest=latest)
    else:
        _guard(type(previous) is dict and previous.get('tag') == TAG,
            'a later pending word cannot reconstruct the first deferred receipt')
        prior = previous.get('deferred_origin',previous)
        validate_pending_first_tone(view,prior)
        origin = {k:deepcopy(prior[k]) for k in ('first_serial','first_device_tick','first_marker_observation',
            'stopped_triplet','stopped_latest')}
        _guard(owner._input_latest.get('job_logical_serial') == view._serial-(0 if view._stage else 1)
            and (view._stage or owner._input_latest.get('stage') == 2), 'the preceding actual pending publication is missing')
    _guard(len(owner._requests) == origin['first_serial']+4,
        'the pending phase must retain its actual next four captured native commands')
    proof = dict(tag=TAG,job_serial=2,logical_serial=view._serial,captured_device_tick=now,first_sp=first_sp,
        captured_request_count=len(owner._requests),
        **origin,source=deepcopy(source),source_sha256=digest(source),source_prefix_sha256=digest(_prefix(source['stop'])),
        native_code_sha256=_code(view,False))
    if slot < 3:
        proof['deferred_origin'] = deepcopy(previous.get('deferred_origin',previous))
    if view._stage:
        proof['captured_device_tick'] = previous['captured_device_tick']
        _guard(_typed_equal(proof,previous), 'one triplet changed its first pending-tone receipt')
    _guard(_observation(view) == proof['first_marker_observation'], 'pending words lost their current unconsumed marker')
    validate_pending_first_tone(view,proof)
    return proof


def validate_pending_first_tone(view, proof):
    _guard(type(proof) is dict and proof.get('tag') == TAG and type(proof.get('job_serial')) is int
        and proof['job_serial'] == 2 and _int(proof.get('logical_serial'),5,2739), 'stored pending-tone shape changed')
    serial, first = proof['logical_serial'], proof.get('first_serial')
    slot = (serial-1)%4
    _guard(set(proof) == (KEYS if slot==3 else KEYS|{'deferred_origin'})
        and _int(first,8,serial) and first%4 == 0 and first <= serial <= first+3
        and _int(proof.get('first_device_tick'),1,view.owner._clock())
        and _int(proof.get('captured_device_tick'),proof['first_device_tick'],view.owner._clock())
        and type(proof.get('captured_request_count')) is int
        and proof['captured_request_count'] == first+4 <= len(view.owner._requests)
        and type(proof.get('first_sp')) is int and proof['first_sp'] == (0x40005C38 if slot==3 else 0x40005C1C),
        'stored pending phase lost its one actually observed deferred epoch')
    source = proof.get('source'); _sources(view,source); _retained_sources(view,source)
    _guard(proof.get('source_sha256') == digest(source)
        and proof.get('source_prefix_sha256') == digest(_prefix(source['stop']))
        and proof.get('native_code_sha256') == _code(view,False), 'stored programming source or code changed')
    stopped, latest = proof.get('stopped_triplet'), proof.get('stopped_latest')
    old = stopped.get('stopped_audio_proof') if type(stopped) is dict else None
    _guard(type(old) is dict and type(latest) is dict and latest.get('job_logical_serial') == first-1
        and latest.get('stage') == 2 and latest.get('coexisting_native_stopped_audio') is True
        and old.get('logical_serial') == first-1 and old.get('marker_omitted') is True
        and old['transition']['first_serial']+4 == first,
        'the actual immediately preceding stopped publication is missing')
    validate_stopped(view,old)
    _guard(proof['source_prefix_sha256'] == old['transition']['source_prefix_sha256'],
        'new open cannot replace the first-WT/stopped source prefix')
    before, marker = old['transition']['first_marker_observation'], proof['first_marker_observation']
    names = {'marker_count','request_serial','owner_write_count','accepted_barrier','superseded'}
    _guard(type(marker) is dict and set(marker) == names and all(_int(marker[k]) for k in names)
        and marker['marker_count'] == before['marker_count']
        and marker['request_serial'] > before['request_serial']
        and marker['request_serial']-before['request_serial'] == marker['superseded']-before['superseded']
        and marker['accepted_barrier'] == before['accepted_barrier']
        and marker['owner_write_count'] > before['owner_write_count']
        and proof['first_device_tick']//160000 > old['transition']['first_device_tick']//160000,
        'normal pending scheduling must preserve the one unconsumed stopped-marker gap')
    if slot < 3:
        prior = proof['deferred_origin']
        _guard(type(prior) is dict and set(prior) == KEYS and prior.get('logical_serial') == first,
            'same-epoch immediate input must name the one closed deferred origin')
        validate_pending_first_tone(view,prior)
        _guard(prior['logical_serial'] == first and prior['first_sp'] == 0x40005C38
            and all(_typed_equal(proof[k],prior[k]) for k in KEYS-
                {'logical_serial','captured_device_tick','first_sp'})
            and proof['captured_device_tick']//160000 == prior['captured_device_tick']//160000,
            'same-epoch pending immediate input changed its deferred source')
