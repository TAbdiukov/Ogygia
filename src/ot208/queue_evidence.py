"""Read-only, exact-image evidence of native MMI queue transfers.

Guest Nucleus code owns all queue operations. Only matching successful native
send/receive returns can establish a transfer. The observer supplies no payload,
return value, scheduler action or guest write, and never reads a device.
"""
from collections import deque
import hashlib

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256, UNLOCKED_VARIANT


SEND_ENTRY, SEND_EXIT = 0x40003E30, 0x40003F92
RECEIVE_ENTRY, RECEIVE_EXIT = 0x40004E08, 0x4000501A
FRONT_ENTRY, FRONT_EXIT = 0x080FC05C, 0x080FC1CE
TASK_TABLE = 0xE6EC
CURRENT_TCB = 0x40006594
MMI_INDEX, TASK_RECORD_SIZE = 17, 0x34
MMI_NAME_POINTER, MMI_TASK_ENTRY = 0x0822E4EA, 0x08031D99
MAX_PENDING, MAX_TOKENS = 64, 128
FINGERPRINTS = {
    'send': (SEND_ENTRY, 0x2803C0, 0x170,
             '0393004d394bb47ae1df9741cbca9c5eb91aeee2670f6788f58332500f92a195'),
    'receive': (RECEIVE_ENTRY, 0x281398, 0x220,
                '2c45f3f41d87ef1c8848908626fde5979a8d7a9459c7445707087a4df42812f1'),
    'front': (FRONT_ENTRY, 0xFC05C, 0x180,
              '9d761664008cc89b206f8d20319f87fd83d4811a2bdd1725d04a47137e77ff53'),
}


class NativeQueueEvidence:
    """Observe ``hook_pcs`` from actual code hooks; metadata and hashes only.

    Unsupported overlap/order scenarios lose their evidence anchor. A new anchor
    requires a validated empty FIFO with no in-flight calls or native waiters.
    Unknown-origin sends occupy FIFO positions but cannot prove task exchange.
    """
    hook_pcs = (SEND_ENTRY, SEND_EXIT, RECEIVE_ENTRY, RECEIVE_EXIT, FRONT_ENTRY, FRONT_EXIT)

    def __init__(self, machine):
        self.machine = machine
        if (machine.profile.variant != UNLOCKED_VARIANT
                or machine.profile.image_base != 0x08000000
                or hashlib.sha256(machine.firmware.data).hexdigest() != UNLOCKED_IMAGE_SHA256):
            raise Trap('Native queue observer requires the exact unlocked image')
        for name, (_, offset, size, digest) in FINGERPRINTS.items():
            if hashlib.sha256(machine.firmware.data[offset:offset + size]).hexdigest() != digest:
                raise Trap(f'Native queue immutable {name} fingerprint mismatch')
        self.pending = {}
        self.tokens = deque()
        self.recent = deque(maxlen=96)
        self.exchanges = deque(maxlen=32)
        self.queue_identity = None
        self.anchored = False
        self.epoch = 0
        self.sequence = 0
        self.permanent_gap = False
        self.counts = dict(send_attempts=0, send_returns=0, receive_attempts=0,
                           receive_returns=0, unsupported_mutations=0,
                           initial_empty_anchors=0, empty_reanchors=0,
                           evidence_gaps=0, matched_payloads=0, task_exchanges=0)

    @staticmethod
    def _word(data, offset=0):
        return int.from_bytes(data[offset:offset + 4], 'little')

    def _error(self, address, size, *, ram=True, executable=False):
        if (type(address) is not int or type(size) is not int or address < 0
                or size <= 0 or address + size > 0x100000000):
            return 'invalid_or_wrapping_extent'
        p = self.machine.profile
        if ram and not (0 <= address < address + size <= p.low_ram_size
                        or p.ram_base <= address < address + size <= p.ram_base + p.ram_size):
            return 'outside_configured_ram'
        permissions = 'rx' if executable else 'rw' if ram else 'r'
        if not any(all(letter in region.permissions for letter in permissions)
                   and region.base <= address < address + size <= region.base + region.size
                   for region in self.machine.memory.descriptors):
            return 'outside_ordinary_memory'
        return None

    def _read(self, address, size, *, ram=True):
        error = self._error(address, size, ram=ram)
        return (None, error) if error else (self.machine.read(address, size), None)

    def _guard(self, operation):
        address, _, size, digest = FINGERPRINTS[operation]
        code, error = self._read(address, size, ram=False)
        if error or hashlib.sha256(code).hexdigest() != digest:
            raise Trap(f'Native queue live {operation} fingerprint mismatch')

    def _current(self):
        data, error = self._read(CURRENT_TCB, 4)
        return (None, error) if error else (self._word(data), None)

    def _task(self, pointer, sp):
        if pointer is None or pointer & 3:
            return None
        data, error = self._read(pointer, 0xB0)
        if error or self._word(data, 0xC) != 0x5441534B:
            return None
        name = data[0x10:0x18].split(b'\0', 1)[0]
        if not name or any(value < 32 or value > 126 for value in name):
            return None
        base, size, entry = self._word(data, 0x24), self._word(data, 0x30), self._word(data, 0x5C)
        if (self._error(base, size) or not base <= sp <= base + size
                or self._error(entry & ~1, 2, ram=False, executable=True)):
            return None
        return dict(tcb=pointer, name=name.decode('ascii'), entry=entry)

    def _queue(self):
        table, error = self._read(TASK_TABLE, 4)
        if error:
            return None, 'task_table:' + error
        pointer = self._word(table) + MMI_INDEX * TASK_RECORD_SIZE
        record, error = self._read(pointer, TASK_RECORD_SIZE)
        if error:
            return None, 'mmi_record:' + error
        if (self._word(record) != MMI_NAME_POINTER
                or self._word(record, 0x1C) != MMI_TASK_ENTRY):
            return None, 'mmi_record_identity_mismatch'
        queue = self._word(record, 0x14)
        if not queue or queue & 3:
            return None, 'mmi_queue_not_initialized_or_unaligned'
        data, error = self._read(queue, 0x48)
        if error:
            return None, 'mmi_queue:' + error
        name = data[0x10:0x18].split(b'\0', 1)[0]
        if (self._word(data, 0xC) != 0x51554555 or name != b'MMI Q'
                or data[0x18] != 1 or data[0x19] != 1 or self._word(data, 0x24) != 4):
            return None, 'mmi_queue_contract_mismatch'
        start, end = self._word(data, 0x2C), self._word(data, 0x30)
        words = (end - start) // 4
        count, free = self._word(data, 0x20), self._word(data, 0x28)
        if (start & 3 or end & 3 or end <= start or words > 4096
                or self._error(start, end - start) or words % 4
                or count * 4 + free != words):
            return None, 'mmi_queue_extent_or_occupancy_mismatch'
        for offset in (0x34, 0x38):
            cursor = self._word(data, offset)
            if cursor & 3 or not start <= cursor < end:
                return None, 'mmi_queue_cursor_outside_buffer'
        result = dict(address=queue, buffer_start=start, buffer_end=end,
                      pending_messages=count, free_words=free,
                      native_waiters=self._word(data, 0x3C),
                      urgent_wait_list=self._word(data, 0x40),
                      ordinary_wait_list=self._word(data, 0x44))
        return result, None

    def _gap(self, reason, *, invalidate=True, **metadata):
        self.counts['evidence_gaps'] += 1
        self.recent.append(dict(kind='evidence_gap', reason=reason, **metadata))
        if invalidate:
            self.anchored = False
            self.epoch += 1
            self.tokens.clear()

    def _anchor(self, queue):
        identity = tuple(queue[key] for key in ('address', 'buffer_start', 'buffer_end'))
        first = self.queue_identity is None
        if self.queue_identity != identity:
            if not first:
                self._gap('native_queue_identity_changed')
            self.queue_identity = identity
        if self.pending or self.permanent_gap:
            return
        if self.anchored and queue['pending_messages'] != len(self.tokens):
            self._gap('unobserved_queue_occupancy_change')
        if self.anchored and (queue['native_waiters'] or queue['urgent_wait_list']
                              or queue['ordinary_wait_list']):
            self._gap('native_waiter_without_observed_operation')
        empty = (not queue['pending_messages'] and not queue['native_waiters']
                 and not queue['urgent_wait_list'] and not queue['ordinary_wait_list'])
        if not self.anchored and empty:
            self.anchored = True
            self.epoch += 1
            self.tokens.clear()
            key = 'initial_empty_anchors' if first else 'empty_reanchors'
            self.counts[key] += 1
            self.recent.append(dict(kind='empty_fifo_anchor', queue=queue['address'], epoch=self.epoch))
        elif first:
            self._gap('initial_queue_nonempty_or_waiting')

    def _match(self, token):
        receive = token.get('receive')
        if (token.get('counted') or token.get('status') is None or receive is None
                or not self.anchored or token['epoch'] != self.epoch):
            return
        token['counted'] = True
        if token['status'] != 0 or receive['status'] != 0:
            self._gap('paired_operation_failed', invalidate=True)
            return
        if token.get('sha256') is None or receive.get('sha256') != token['sha256']:
            self._gap('fifo_payload_digest_mismatch')
            return
        if token['words'] != receive.get('actual_words'):
            self._gap('fifo_payload_length_mismatch')
            return
        self.counts['matched_payloads'] += 1
        sender, receiver = token['task'], receive['task']
        summary = dict(queue=token['queue'], send_sequence=token['sequence'],
                       receive_sequence=receive['sequence'], words=token['words'],
                       sha256=token['sha256'], sender=sender, receiver=receiver)
        if sender is not None and receiver is not None and sender['tcb'] != receiver['tcb']:
            self.counts['task_exchanges'] += 1
            summary.update(kind='native_two_task_message_exchange',
                           classification='CONFIRMED native FIFO transfer between distinct TASK contexts')
            self.exchanges.append(summary)
        else:
            summary.update(kind='native_payload_match_without_two_task_proof')
        self.recent.append(summary)

    def observe(self, address):
        entries = {SEND_ENTRY: 'send', RECEIVE_ENTRY: 'receive', FRONT_ENTRY: 'front'}
        exits = {SEND_EXIT: 'send', RECEIVE_EXIT: 'receive', FRONT_EXIT: 'front'}
        if address not in self.hook_pcs:
            raise Trap('Native queue observer called outside its exact boundaries')
        reg = self.machine.cpu.reg
        if address in entries:
            operation = entries[address]
            queue, error = self._queue()
            if error:
                if self.queue_identity and reg(0) == self.queue_identity[0]:
                    self._gap(error)
                return None
            if reg(0) != queue['address']:
                return None
            self._guard(operation)
            self._anchor(queue)
            current, _ = self._current()
            self.sequence += 1
            record = dict(operation=operation, sequence=self.sequence, pc=address,
                          queue=queue['address'], sp=reg(13), lr=reg(14), current_tcb=current,
                          task=self._task(current, reg(13)), pointer=reg(1), words=reg(2),
                          epoch=self.epoch, status=None, errors=[])
            if operation != 'receive':
                record['suspend'] = reg(3)
            if len(self.pending) >= MAX_PENDING:
                self.permanent_gap = True
                self._gap('pending_operation_bound_exceeded')
                return None
            key = operation, current, record['sp'], record['lr']
            if key in self.pending:
                self.permanent_gap = True
                self._gap('duplicate_pending_call_frame')
                return None
            if any(item['operation'] == operation for item in self.pending.values()):
                self._gap('overlapping_' + operation + '_operations')
            if operation == 'front':
                self.counts['unsupported_mutations'] += 1
                self._gap('send_to_front_not_modeled_by_evidence_observer')
            else:
                self.counts[operation + '_attempts'] += 1
                if record['words'] != 4:
                    record['errors'].append('mmi_message_word_count_not_four')
                if (record['pointer'] | record['sp']) & 3:
                    record['errors'].append('unaligned_message_or_stack')
                if record['task'] is None:
                    self._gap('unknown_' + operation + '_task_origin', invalidate=False,
                              sequence=record['sequence'])
                if operation == 'send':
                    payload, error = self._read(record['pointer'], 16)
                    record['sha256'] = None if error else hashlib.sha256(payload).hexdigest()
                    if error:
                        record['errors'].append('source:' + error)
                    if self.anchored and not record['errors']:
                        if len(self.tokens) >= MAX_TOKENS:
                            self.permanent_gap = True
                            self._gap('fifo_token_bound_exceeded')
                        else:
                            self.tokens.append(record)
                else:
                    record['actual_pointer'] = reg(3)
                    if record['actual_pointer'] & 3:
                        record['errors'].append('unaligned_actual_count_pointer')
                    record['suspend'], error = self._read(record['sp'], 4)
                    if error:
                        record['errors'].append('stack:' + error)
                    record['suspend'] = None if error else self._word(record['suspend'])
                    for label, pointer, size in [('destination', record['pointer'], 16),
                                                 ('actual_count', record['actual_pointer'], 4)]:
                        error = self._error(pointer, size)
                        if error:
                            record['errors'].append(label + ':' + error)
                if record['errors']:
                    self._gap('operation_arguments_unreadable_or_unsupported',
                              sequence=record['sequence'], errors=list(record['errors']))
            self.pending[key] = record
            event = {key: record[key] for key in ('operation', 'sequence', 'pc', 'queue', 'sp', 'lr', 'task')}
            event['kind'] = 'native_mmi_queue_attempt'
            self.recent.append(event)
            return event

        operation = exits[address]
        if not any(item['operation'] == operation for item in self.pending.values()):
            return None
        current, _ = self._current()
        stack, error = self._read(reg(13), 20)
        if error:
            self._gap('return_frame:' + error)
            return None
        key = operation, current, reg(13) + 20, self._word(stack, 16)
        record = self.pending.pop(key, None)
        if record is None:
            candidates = [key for key, item in self.pending.items()
                          if item['operation'] == operation
                          and item['sp'] == reg(13) + 20
                          and (item['current_tcb'] == current
                               or item['lr'] == self._word(stack, 16))]
            if candidates:
                for key in candidates:
                    self.pending.pop(key)
                self._gap('native_return_frame_or_current_task_mismatch')
            return None  # A different native queue's return is outside this scope.
        self._guard(operation)
        record['status'] = reg(0)
        returned_task = self._task(current, reg(13))
        if returned_task != record['task']:
            record['task'] = None
            self._gap('task_identity_changed_during_operation', invalidate=False,
                      sequence=record['sequence'])
        if operation != 'front':
            self.counts[operation + '_returns'] += 1
        candidate = None
        if operation == 'send':
            if record['status'] != 0:
                if record.get('receive') is not None:
                    self._gap('receive_completed_for_failed_send')
                else:
                    self.tokens = deque(token for token in self.tokens if token is not record)
            else:
                candidate = record
        elif operation == 'receive' and record['status'] == 0:
            actual, error = self._read(record['actual_pointer'], 4)
            record['actual_words'] = None if error else self._word(actual)
            payload, error = self._read(record['pointer'], 16)
            record['sha256'] = None if error else hashlib.sha256(payload).hexdigest()
            if self.anchored and record['epoch'] == self.epoch:
                if not self.tokens:
                    self._gap('successful_receive_without_observed_send')
                else:
                    token = self.tokens.popleft()
                    token['receive'] = record
                    candidate = token
        event = dict(kind='native_mmi_queue_return', operation=operation,
                     sequence=record['sequence'], pc=address, queue=record['queue'],
                     status=record['status'], task=record['task'])
        self.recent.append(event)
        queue, error = self._queue()
        if error:
            self._gap(error)
        else:
            self._anchor(queue)
        if candidate is not None:
            self._match(candidate)
        return event

    def snapshot(self):
        return dict(counts=dict(self.counts), queue=self.queue_identity[0] if self.queue_identity else None,
                    fifo_anchored=self.anchored, epoch=self.epoch,
                    pending_operation_count=len(self.pending), unmatched_send_count=len(self.tokens),
                    permanent_evidence_gap=self.permanent_gap, recent=list(self.recent),
                    exchanges=list(self.exchanges),
                    two_task_message_exchange_confirmed=bool(self.counts['task_exchanges']),
                    gui_key_transition='NOT ESTABLISHED',
                    policy='read-only exact-image MMI fixed FIFO observation; payload digests only')
