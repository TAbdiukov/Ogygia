"""Retained native ToneOn evidence for the same-word MIDI-off clear."""
from hashlib import sha256
import struct

from .opaque_second_audio_off_control import _digest, _matches
from .wt_pending_tone import TAG, WINDOWS, AM, CONSUMER, CALLBACK, DEQUEUE, DEQUEUE_RETURN, STATE_STORE, STATE_RETURN
from phoneemu.errors import Trap


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 audio-off with native tone: ' + detail)


def completed(stop, image):
    """Validate recorded CPU work; never derive a new receipt from current RAM."""
    proof = stop.get('pending_native_tone_on')
    if proof is None:
        return False
    _guard(type(proof) is dict and set(proof) == {
        'admission', 'consumer_store', 'consumer_commit', 'state_store', 'state_commit'},
        'pending tone receipt is incomplete')
    admission, request = proof['admission'], stop.get('request')
    cursor = stop.get('am_cursor_before')
    _guard(type(admission) is dict and type(request) is dict and type(cursor) is int
        and 0 < cursor < 0xFFFFFFFF, 'actual pending tone request/cursor is missing')
    expected_keys = {'tag', 'am_before_hex', 'flags_before_hex', 'callback', 'argument', 'producer',
        'consumer_before', 'playback_dequeue_sha256', 'configuration_word', 'native_code_sha256',
        'programming_parent_sha256', 'evidence_sha256'}
    _guard(set(admission) == expected_keys and type(admission['am_before_hex']) is str,
        'pending tone admission fields changed')
    try:
        baseline = bytes.fromhex(admission['am_before_hex'])
    except ValueError as exc:
        raise Trap('Unsupported OT208 audio-off with native tone: malformed AM baseline') from exc
    _guard(len(baseline) == 80 and struct.unpack_from('<4I', baseline) == (0x10, 0, cursor, cursor - 1)
        and baseline[16 + 8 * ((cursor - 1) & 7):24 + 8 * ((cursor - 1) & 7)] == struct.pack('<2I', CALLBACK, 0),
        'the original single pending ToneOn packet changed')
    _guard(_matches(admission, dict(tag=TAG, flags_before_hex='0001000000000000', callback=CALLBACK,
        argument=0, producer=cursor, consumer_before=cursor - 1, configuration_word=0x93C))
        and admission['programming_parent_sha256'] == request.get('parents', {}).get('programming')
        and admission['native_code_sha256'] == [sha256(image[a-0x08000000:a-0x08000000+n]).hexdigest()
            for a, n in WINDOWS]
        and all(type(admission[k]) is str and len(admission[k]) == 64
            and all(c in '0123456789abcdef' for c in admission[k])
            for k in ('programming_parent_sha256', 'playback_dequeue_sha256', 'evidence_sha256')),
        'the original tone identity/code/programming source changed')
    unsigned = {k: v for k, v in admission.items() if k != 'evidence_sha256'}
    identity = _digest(admission)
    _guard(admission['evidence_sha256'] == _digest(unsigned)
        and request.get('pending_tone_on_admission_sha256') == identity,
        'the WT request lost its original tone admission')
    previous = request.get('commit_device_tick')
    _guard(type(previous) is int, 'actual WT commit timestamp is missing')
    for key, address, width, value, pc in (
        ('consumer_store', CONSUMER, 4, cursor, DEQUEUE),
        ('consumer_commit', CONSUMER, 4, cursor, DEQUEUE_RETURN),
        ('state_store', AM, 2, 0x12, STATE_STORE),
        ('state_commit', AM, 2, 0x12, STATE_RETURN)):
        row = proof[key]
        _guard(type(row) is dict and set(row) == {'address', 'width', 'value', 'pc', 'sp', 'device_tick', 'admission_sha256'}
            and _matches(row, dict(address=address, width=width, value=value, pc=pc, admission_sha256=identity))
            and type(row.get('sp')) is int and 0x400054B0 <= row['sp'] < 0x40005CB0 and not row['sp'] & 3
            and type(row.get('device_tick')) is int and previous <= row['device_tick'],
            'native tone dequeue/state stores or their actual commits are missing or changed')
        previous = row['device_tick']
    _guard(proof['consumer_store']['sp'] == proof['consumer_commit']['sp']
        == proof['state_store']['sp'] + 24 == proof['state_commit']['sp'] + 24
        and type(stop.get('native_shutdown_dequeue')) is dict
        and type(stop['native_shutdown_dequeue'].get('device_tick')) is int
        and previous <= stop['native_shutdown_dequeue']['device_tick']
        and stop.get('captured_pending_vbi839') is None,
        'the observed ToneOn must precede the distinct MIDI-off dequeue without a fabricated839')
    return True
