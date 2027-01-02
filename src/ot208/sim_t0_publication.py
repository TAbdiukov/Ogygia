"""Prospective receipts for existing local-card SELECT response publication.

This observer supplies no byte, status, deadline or interrupt.  A receipt needs
both sides of the actual controller publication, including its ordinary IRQ
synchronization.  A paused, already-published response cannot be adopted.
"""
from copy import deepcopy
from hashlib import sha256
import json

from .completed_sim_dma_fence import _image
from .sim_dma_quiescence import publication_engine_source, select_send_serial
from .variant import UNLOCKED_IMAGE_SHA256


LIMIT = 512
TAG = 'prospectively-observed-local-sim-select-publication-v1'
_CHANGING = frozenset(('card', 't0_commands', 'next_deadline', 'pending_kind',
    'irq_asserted', 'tx', 'registers'))
_EVENT_KEYS = frozenset(('command_serial', 'deadline', 'publication_tick',
    'payload_hex', 'status', 'planned_backend'))
_HASH_KEYS = frozenset(('before_card_sha256', 'after_card_sha256',
    'before_backend_sha256', 'after_backend_sha256', 'native_request_sha256',
    'stable_controller_sha256'))
_ROW_KEYS = _HASH_KEYS | {'tag', 'ordinal', 'command_serial', 'deadline',
    'publication_tick', 'instruction_clock', 'response_payload_hex',
    'response_status', 'completed_engine_source'}


def _int(value, lo=0, hi=0xFFFFFFFFFFFFFFFF):
    return type(value) is int and lo <= value <= hi


def _hash(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _need(ok, detail):
    if not ok:
        raise ValueError(detail)


def _stable(card):
    return _hash({key: value for key, value in card.items() if key not in _CHANGING})


def _source_valid(source, serial, deadline):
    hashes = {'dma_idle_sha256', 'sim_dma_sha256', 'card_sha256',
        'last_transfer_sha256', 'last_request_sha256'}
    return (type(source) is dict and set(source) == hashes | {'tag', 'command_serial',
        'completed_payload_transfers', 'native_cleaned_transfers', 'retained_start_word',
        'pending_card_response_deadline'}
        and source.get('tag') == 'completed-local-sim-select-before-response-v1'
        and all(type(source.get(k)) is int and source[k] == v for k, v in dict(
            command_serial=serial, completed_payload_transfers=serial,
            native_cleaned_transfers=serial-1, retained_start_word=0x8000,
            pending_card_response_deadline=deadline).items())
        and all(_sha(source[k]) for k in hashes))


def publication_receipt_valid(row):
    """Closed, typed saved-row shape; eligibility still requires a live join."""
    return (type(row) is dict and set(row) == _ROW_KEYS and row.get('tag') == TAG
        and _int(row.get('ordinal'), 1) and select_send_serial(row.get('command_serial'))
        and _int(row.get('deadline'), 1) and _int(row.get('publication_tick'), row['deadline'])
        and _int(row.get('instruction_clock'), 1) and row.get('response_payload_hex') == ''
        and type(row.get('response_status')) is list and len(row['response_status']) == 2
        and all(_int(v, 0, 255) for v in row['response_status'])
        and all(_sha(row[k]) for k in _HASH_KEYS)
        and row['before_card_sha256'] != row['after_card_sha256']
        and _source_valid(row['completed_engine_source'], row['command_serial'], row['deadline'])
        and row['completed_engine_source']['card_sha256'] == row['before_card_sha256'])


class NativeSIMT0PublicationReceipt:
    """Passive bounded history, separate from every existing card snapshot."""
    def __init__(self, firmware_data, *, dma_snapshot, sim_dma_snapshot, card_snapshot,
                 instruction_clock, device_clock, enabled=False):
        if type(enabled) is not bool or any(not callable(fn) for fn in (
                dma_snapshot, sim_dma_snapshot, card_snapshot, instruction_clock, device_clock)):
            raise ValueError('SIM publication receipt requires explicit host callbacks and boolean enable')
        self._image = _image(firmware_data)
        self._dma, self._sim, self._card = dma_snapshot, sim_dma_snapshot, card_snapshot
        self._instruction, self._clock = instruction_clock, device_clock
        self.enabled = enabled
        self._observed = 0
        self._completed = 0
        self._records = []
        self._pending = self._eligible_ordinal = self._last_observation = self._invalidated = None

    @property
    def sequence_pending(self):
        return self._pending is not None

    def _unavailable(self, reason):
        self._pending = self._eligible_ordinal = None
        self._invalidated = str(reason)[:512] or 'publication observation unavailable'

    def observe_publication(self, phase, *, observation):
        """Callback return is deliberately None; failures never change a publication."""
        if not self.enabled:
            return
        try:
            if phase == 'begin':
                self.begin_publication(observation)
            elif phase == 'finish':
                self.finish_publication(observation)
            elif phase == 'unavailable':
                self._unavailable('controller callback: ' + str(observation.get('reason', 'unavailable')))
            else:
                self._unavailable('unidentified publication phase')
        except Exception as error:
            self._unavailable(type(error).__name__ + ': ' + str(error))

    def begin_publication(self, observation):
        if not self.enabled:
            return
        # Invalidate before consulting any potentially failing host callback.
        prior_pending = self._pending
        self._pending = self._eligible_ordinal = None
        self._observed += 1
        self._last_observation = dict(command_serial=None, deadline=None, publication_tick=None)
        try:
            _need(prior_pending is None, 'a prior publication never completed')
            _need(len(self._records) < LIMIT, 'finite publication receipt bound exceeded')
            _need(type(observation) is dict and set(observation) == _EVENT_KEYS,
                'publication event metadata is missing or foreign')
            for key in self._last_observation:
                if _int(observation.get(key), 1):
                    self._last_observation[key] = observation[key]
            serial, deadline, tick = (observation[k] for k in ('command_serial', 'deadline', 'publication_tick'))
            cpu = self._instruction()
            _need(select_send_serial(serial) and _int(deadline, 1) and _int(tick, deadline)
                and _int(cpu, 1) and self._clock() == tick and type(self._clock()) is int,
                'publication must use its actual due deadline and current typed clocks')
            _need(not self._records or (serial > self._records[-1]['command_serial']
                and tick > self._records[-1]['publication_tick']
                and cpu > self._records[-1]['instruction_clock']), 'publication serial or clock replay')
            _need(observation['payload_hex'] == '' and type(observation['payload_hex']) is str
                and type(observation['status']) is list and len(observation['status']) == 2
                and all(_int(v, 0, 255) for v in observation['status']),
                'only an existing completed SELECT status with no response payload qualifies')
            before, dma, engine = self._card(), self._dma(), self._sim()
            source = publication_engine_source(dma=dma, sim_dma=engine, card=before,
                actual_device_tick=tick)
            _need(source['command_serial'] == serial and source['pending_card_response_deadline'] == deadline,
                'publication belongs to a different native command/deadline')
            planned = observation['planned_backend']
            _need(type(planned) is dict and type(planned.get('transactions')) is int
                and planned['transactions'] == serial and type(planned.get('resets')) is int
                and planned['resets'] == before['card']['resets'], 'planned backend lost its native command')
            registers = deepcopy(before['registers'])
            # The IRQ is raised only by the existing T0END latch and IRQ mask.
            from .virtual_sim_card import SW1, SW2, P3, IRQEN, T0END
            _need(type(registers.get(hex(IRQEN))) is int and registers[hex(IRQEN)] & T0END,
                'native controller did not enable its existing T0END notification')
            registers.update({hex(SW1): observation['status'][0], hex(SW2): observation['status'][1], hex(P3): 0})
            token = before['dma_request']
            if serial != 1:
                token = token['later_requests'][-1]
            self._pending = dict(event_sha256=_hash(observation), expected_registers=registers,
                planned_backend_sha256=_hash(planned), row=dict(tag=TAG, ordinal=self._observed,
                    command_serial=serial, deadline=deadline, publication_tick=tick, instruction_clock=cpu,
                    before_card_sha256=_hash(before), before_backend_sha256=_hash(before['card']),
                    after_backend_sha256=_hash(planned), native_request_sha256=_hash(token),
                    stable_controller_sha256=_stable(before), response_payload_hex='',
                    response_status=deepcopy(observation['status']), completed_engine_source=deepcopy(source)))
            self._invalidated = None
        except Exception as error:
            self._unavailable(type(error).__name__ + ': ' + str(error))

    def finish_publication(self, observation):
        if not self.enabled:
            return
        try:
            pending = self._pending
            _need(type(pending) is dict, 'no continuously observed publication begin')
            row = pending['row']
            _need(type(observation) is dict and _hash(observation) == pending['event_sha256']
                and type(self._clock()) is int and self._clock() == row['publication_tick']
                and type(self._instruction()) is int and self._instruction() == row['instruction_clock'],
                'publication event or clocks changed between begin and IRQ synchronization')
            after = self._card()
            _need(type(after) is dict and all(type(after.get(k)) is type(v) and after[k] == v
                for k, v in dict(t0_commands=row['command_serial'], next_deadline=None,
                    pending_kind=None, irq_asserted=True, tx=[], rx=[], wire_remaining=0).items())
                and _hash(after['registers']) == _hash(pending['expected_registers'])
                and _hash(after['card']) == pending['planned_backend_sha256']
                and _stable(after) == row['stable_controller_sha256'],
                'actual post-IRQ controller/backend differs from the scheduled publication')
            # The observer must not hide an intervening DMA operation.
            source = row['completed_engine_source']
            _need(_hash(self._dma()) == source['dma_idle_sha256']
                and _hash(self._sim()) == source['sim_dma_sha256'], 'DMA history changed during publication')
            row = dict(row, after_card_sha256=_hash(after))
            _need(publication_receipt_valid(row), 'publication receipt is malformed')
            self._records.append(row)
            self._completed += 1
            self._eligible_ordinal = row['ordinal']
            self._pending = self._invalidated = None
        except Exception as error:
            self._unavailable(type(error).__name__ + ': ' + str(error))

    def snapshot(self):
        return dict(policy='PASSIVE prospective local TEST SIM T0 publication; no supplied response or IRQ',
            enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            sequence_pending=self.sequence_pending, observed_publications=self._observed,
            completed_publications=self._completed, records=deepcopy(self._records),
            eligible_receipt=deepcopy(self._records[-1]) if self._eligible_ordinal is not None else None,
            last_observation=deepcopy(self._last_observation), unavailable_reason=self._invalidated)

    def trace_snapshot(self):
        return dict(policy='PASSIVE prospective local TEST SIM T0 publication; no supplied response or IRQ',
            enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            sequence_pending=self.sequence_pending, observed_publications=self._observed,
            completed_publications=self._completed,
            eligible_receipt=deepcopy(self._records[-1]) if self._eligible_ordinal is not None else None,
            last_record=deepcopy(self._records[-1]) if self._records else None,
            last_observation=deepcopy(self._last_observation), unavailable_reason=self._invalidated)

    def retained_snapshot(self, ordinal):
        """Detached hash-only view of an actually retained successful prefix.

        Never replace current counters, eligibility or controller state with
        this view. A missing old receipt cannot be synthesized by this method.
        """
        _need(_int(ordinal, 1), 'retained publication ordinal is untyped')
        rows = [row for row in self._records if row['ordinal'] <= ordinal]
        _need(rows and rows[-1]['ordinal'] == ordinal, 'actual retained publication receipt is absent')
        state = self.snapshot()
        row = rows[-1]
        state.update(sequence_pending=False, observed_publications=ordinal,
            completed_publications=len(rows), records=deepcopy(rows), eligible_receipt=deepcopy(row),
            last_observation={key: row[key] for key in ('command_serial', 'deadline', 'publication_tick')},
            unavailable_reason=None)
        return state

    def validate_state(self):
        _image(self._image)
        _need(type(self.enabled) is bool and _int(self._observed)
            and type(self._records) is list and _int(self._completed, 0, LIMIT)
            and len(self._records) == self._completed <= self._observed,
            'invalid passive publication counters/history')
        _need(self._pending is None, 'partial publication is not a resumable archive boundary')
        previous = None
        for row in self._records:
            _need(publication_receipt_valid(row), 'invalid saved publication receipt')
            _need(row['ordinal'] <= self._observed and (previous is None or all(row[k] > previous[k]
                for k in ('ordinal', 'command_serial', 'publication_tick', 'instruction_clock'))),
                'saved publication history is replayed or unordered')
            previous = row
        if self._observed == 0:
            _need(not self._records and all(v is None for v in (
                self._eligible_ordinal, self._last_observation))
                and (self._invalidated is None or type(self._invalidated) is str
                    and 1 <= len(self._invalidated) <= 512),
                'unissued observer contains reconstructed publication history')
            return
        _need(type(self._last_observation) is dict and set(self._last_observation) == {
            'command_serial', 'deadline', 'publication_tick'}
            and all(v is None or _int(v, 1) for v in self._last_observation.values()),
            'latest publication observation is missing')
        if self._eligible_ordinal is None:
            _need(type(self._invalidated) is str and 1 <= len(self._invalidated) <= 512,
                'unavailable publication lost its diagnostic')
        else:
            _need(type(self._eligible_ordinal) is int and previous is not None
                and self._eligible_ordinal == previous['ordinal'] == self._observed
                and self._invalidated is None and all(self._last_observation[k] == previous[k]
                    for k in self._last_observation), 'eligible publication no longer joins its latest real event')
