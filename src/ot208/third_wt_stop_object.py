"""Third playing-stop identity and original-cleanup source, without UI gates."""
import copy

from phoneemu.errors import Trap
from .wt_stop_object import object_address as captured_object, LEGACY_OBJECT
from . import third_tone_native_request as native_request
from .native_receive_job_cancellation import digest
from .opaque_second_analog_audio_power_read import _source_history as analog_history


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 third WT registered source: ' + detail)


def descriptor(owner):
    tone = owner._second_keytone()
    return tone.get('initial_followup_request') if isinstance(tone, dict) else None


def object_address(owner):
    """Current registration before pre; only captured pre.R4 thereafter."""
    address = captured_object(owner)
    proof = descriptor(owner)
    if proof is None:
        _guard(address == LEGACY_OBJECT, 'legacy third stop lost its original player')
    else:
        native_request.validate(owner, proof, owner._second_wt())
        _guard(address == proof['handle_address'],
            'third stop registration differs from its actual completed second Wood request')
    return address


def validate_initial_history(owner, analog, second):
    """Join exact existing publications to the sealed second-stop source hash.

    The detached inverses compare old hashes only. No live field, source or
    request age is rewritten, and freed local_para bytes are never inspected.
    """
    proof = descriptor(owner)
    _guard(proof is not None, 'original-cleanup route lacks its owned Wood descriptor')
    native_request.validate(owner, proof, second)

    def exact(row, expected):
        return type(row) is dict and set(row) == set(expected) and all(
            type(row[k]) is type(v) and row[k] == v for k, v in expected.items())

    first = dict(address=0x80500208, width=2, value=255, pc=0x080D8EAA)
    zero = dict(first, value=0)
    partial = dict(address=0x80500208, width=2, value=28, pc=0x081842BC,
        source_known_value=31, known_mask=31, unknown_mask=0xFFE0)
    records = (('captured_request', first), ('captured_partial_low2_clear', partial),
        ('captured_second_queued_zero', zero), ('captured_third_queued_ff', first),
        ('captured_second_shutdown_low2_clear', partial),
        ('captured_second_keytone_zero', zero), ('captured_second_keytone_ff', first))
    _guard(all(exact(analog.get(k), v) for k, v in records)
        and all(type(analog.get(k)) is int and analog[k] == 1 for k in
            ('mcu_partial_low2_clears', 'mcu_second_queued_zero_requests', 'mcu_third_queued_ff_requests',
             'mcu_second_shutdown_low2_clears', 'mcu_second_keytone_zero_requests', 'mcu_second_keytone_ff_requests'))
        and 'mcu_pending_ff_restart_requests' not in analog and 'captured_pending_ff_restart' not in analog
        and exact(analog.get('partial_control_word'), dict(representative=31, known_mask=31, unknown_mask=0xFFE0)),
        'actual original FF/1C/zero/FF/second1C/zero/FF records or unknown upper11 changed')
    before = copy.deepcopy(analog)
    for key in ('mcu_second_keytone_zero_requests', 'captured_second_keytone_zero',
                'mcu_second_keytone_ff_requests', 'captured_second_keytone_ff',
                'mcu_second_shutdown_low2_clears', 'captured_second_shutdown_low2_clear'):
        del before[key]
    # Before the second native low2 store, the actual same-word FF controls
    # already had known low5=1F, with the same unknown upper11.
    analog_history(before, True)
    request = second.get('request') if type(second) is dict else None
    _guard(type(request) is dict and type(request.get('parents')) is dict
        and request['parents'].get('analog') == digest(before),
        'original analog prefix differs from the actual second-stop sealed source')
