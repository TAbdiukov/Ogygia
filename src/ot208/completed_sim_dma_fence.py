"""Separate passive SIM status receipt and exact discarded IDLE fence.

Neither class supplies DMA status, transfers, card responses, timing or IRQs.
The recorder is called only after the existing DMA owner accepts a native
read.  The fence retains the original instruction/store/discard proof.
"""
from copy import deepcopy
from hashlib import sha256
import json

from phoneemu.errors import Trap
from .opaque_idle_emi_fence import (OpaqueIdleEMIFenceRead, FLASH_POLICIES,
    ADDRESS, READ_PC, CLOBBER_PC)
from .sim_dma import live_dma_snapshot
from .sim_dma_quiescence import (capture_status_read, completed_engine_source,
    fence_proof, select_send_serial, TAG, STATUS_ADDRESS, STATUS_PC)
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_sim_card import live_card_snapshot


def _guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 completed SIM DMA fence: ' + detail)


def _int(value, lo=0, hi=0xFFFFFFFFFFFFFFFF):
    return type(value) is int and lo <= value <= hi


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _image(data):
    if (not isinstance(data, (bytes, bytearray, memoryview)) or len(data) != 0x400000
            or sha256(data).hexdigest() != UNLOCKED_IMAGE_SHA256):
        raise ValueError('Completed SIM DMA fence requires the exact external unlocked image')
    return bytes(data)


def _receipt_valid(receipt):
    if type(receipt) is not dict or set(receipt) != {
            'address', 'width', 'value', 'pc', 'instruction_clock', 'device_tick', 'ordinal', 'source'}:
        return False
    fixed = dict(address=STATUS_ADDRESS, width=4, value=0, pc=STATUS_PC)
    if (any(type(receipt.get(k)) is not int or receipt[k] != v for k, v in fixed.items())
            or any(not _int(receipt.get(k), 1) for k in ('instruction_clock', 'device_tick', 'ordinal'))):
        return False
    source = receipt.get('source')
    keys = {'tag', 'command_serial', 'dma_idle_sha256', 'sim_dma_sha256', 'card_sha256',
        'last_transfer_sha256', 'last_request_sha256', 'completed_payload_transfers',
        'native_cleaned_transfers', 'retained_start_word', 'pending_card_response_deadline'}
    if type(source) is not dict or set(source) != keys:
        return False
    n = source.get('command_serial')
    return (source.get('tag') == TAG and select_send_serial(n)
        and type(source.get('completed_payload_transfers')) is int and source['completed_payload_transfers'] == n
        and type(source.get('native_cleaned_transfers')) is int and source['native_cleaned_transfers'] == n-1
        and type(source.get('retained_start_word')) is int and source['retained_start_word'] == 0x8000
        and _int(source.get('pending_card_response_deadline'), receipt['device_tick']+1)
        and all(type(source.get(k)) is str and len(source[k]) == 64
            and all(c in '0123456789abcdef' for c in source[k]) for k in keys if k.endswith('_sha256')))


class NativeSIMDMAStatusReceipt:
    def __init__(self, firmware_data, *, dma_snapshot, sim_dma_snapshot, card_snapshot,
                 registers, instruction_clock, device_clock, enabled=False):
        if type(enabled) is not bool or any(not callable(fn) for fn in (
                dma_snapshot, sim_dma_snapshot, card_snapshot, registers, instruction_clock, device_clock)):
            raise ValueError('SIM status receipt requires boolean enable and explicit host metadata callbacks')
        self._image = _image(firmware_data)
        self._dma, self._sim, self._card = dma_snapshot, sim_dma_snapshot, card_snapshot
        self._regs, self._instruction, self._clock = registers, instruction_clock, device_clock
        self.enabled = enabled
        self._observed = 0
        self._receipt = self._last_read = self._invalidated = None

    @property
    def sequence_pending(self):
        return False

    def observe_native_read(self, address, width, value, *, pc, sp=None):
        """Observe an accepted read; never reject or replace its return value."""
        if not self.enabled or type(address) is not int or address != STATUS_ADDRESS:
            return False
        self._observed += 1
        self._receipt = None
        self._last_read = dict(address=address, width=width, value=value, pc=pc,
            instruction_clock=None, device_tick=None, ordinal=self._observed)
        try:
            cpu, tick = self._instruction(), self._clock()
            self._last_read.update(instruction_clock=cpu, device_tick=tick)
            _guard(type(width) is int and width == 4 and type(value) is int and value == 0
                and type(pc) is int and pc == self._regs(15) == STATUS_PC
                and self._regs(0) == STATUS_ADDRESS and type(self._regs(0)) is int
                and _int(self._regs(13), 0x40000000, 0x40009FD8)
                and self._regs(13) & 3 == 0
                and (sp is None or type(sp) is int and sp == self._regs(13))
                and self._regs(7) == 0x4000612C and type(self._regs(7)) is int
                and self._regs(14) == 0x40000E93 and type(self._regs(14)) is int,
                'accepted read is not the exact native IDLE status consumer')
            self._receipt = capture_status_read(dma=self._dma(),
                sim_dma=live_dma_snapshot(self._sim), card=live_card_snapshot(self._card),
                address=address, width=width, value=value, pc=pc,
                instruction_clock=cpu, device_tick=tick, ordinal=self._observed)
            self._invalidated = None
            return True
        except Exception as error:
            # Status already came from the ordinary strict owner. Unavailable
            # proof must not turn that accepted read into a new device trap.
            self._invalidated = type(error).__name__ + ': ' + str(error)[:384]
            return False

    def snapshot(self):
        return dict(policy='PASSIVE native SIM DMA status read receipt; no supplied status or completion',
            enabled=self.enabled, firmware_sha256=UNLOCKED_IMAGE_SHA256,
            observed_native_global_reads=self._observed, eligible_receipt=deepcopy(self._receipt),
            last_native_read=deepcopy(self._last_read), unavailable_reason=self._invalidated)

    trace_snapshot = snapshot

    def validate_state(self):
        _image(self._image)
        if type(self.enabled) is not bool or not _int(self._observed):
            raise ValueError('Invalid passive SIM status receipt counters')
        if self._observed == 0:
            if any(v is not None for v in (self._receipt, self._last_read, self._invalidated)):
                raise ValueError('Unobserved SIM status receipt contains invented history')
            return
        row = self._last_read
        if (type(row) is not dict or set(row) != {'address', 'width', 'value', 'pc',
                'instruction_clock', 'device_tick', 'ordinal'}
                or type(row.get('address')) is not int or row['address'] != STATUS_ADDRESS
                or type(row.get('ordinal')) is not int or row['ordinal'] != self._observed
                or any(not _int(row.get(k)) for k in ('width', 'value', 'pc'))
                or row['width'] != 4 or not _int(row['value'], 0, 0xFFFFFFFF)
                or any(row.get(k) is not None and not _int(row[k], 1)
                    for k in ('instruction_clock', 'device_tick'))):
            raise ValueError('Passive SIM status receipt lost its latest accepted read')
        if self._receipt is None:
            if type(self._invalidated) is not str or not 1 <= len(self._invalidated) <= 512:
                raise ValueError('Unavailable SIM status receipt lost its diagnostic reason')
        elif (not _receipt_valid(self._receipt) or self._invalidated is not None
                or any(self._receipt[k] != v or type(self._receipt[k]) is not type(v) for k, v in row.items())):
            raise ValueError('Eligible SIM status receipt no longer joins its actual accepted read')


class OpaqueCompletedSIMDMAEMIFence(OpaqueIdleEMIFenceRead):
    def __init__(self, firmware_data, *, memory_read, registers, bus_snapshot,
                 dma_snapshot, sim_dma_snapshot, card_snapshot, status_snapshot,
                 instruction_clock, device_clock, enabled=False):
        callbacks = (dma_snapshot, sim_dma_snapshot, card_snapshot, status_snapshot,
                     instruction_clock, device_clock)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Completed SIM DMA fence requires explicit current owner/clock callbacks')
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
                         bus_snapshot=bus_snapshot, enabled=enabled)
        self._dma, self._sim, self._card, self._status = callbacks[:4]
        self._instruction, self._clock = callbacks[4:]

    def read_override(self, address, width, *, pc, sp, r2=None):
        if not self.enabled or address != ADDRESS or pc != READ_PC:
            return None
        engine = live_dma_snapshot(self._sim)
        if type(engine) is dict and type(engine.get('accepted_starts')) is int and engine['accepted_starts'] == 0:
            return None  # The separate boot-only fence keeps its actual reset history.
        return super().read_override(address, width, pc=pc, sp=sp, r2=r2)

    def _metadata(self):
        bus = self._bus()
        _guard(self._matches(bus, dict(coherent_memory=True, pending_flash_restores=0)),
               'ordinary coherent memory must have no pending mapped NOR restoration')
        dma, engine, card = self._dma(), live_dma_snapshot(self._sim), live_card_snapshot(self._card)
        _guard(type(bus.get('dma')) is dict and _digest(bus['dma']) == _digest(dma),
               'bus metadata must refer to the same actual retired reset-idle owner')
        flash = bus.get('flash')
        _guard(type(flash) is dict and flash.get('state') == 'ARRAY'
            and type(flash.get('policy')) is str and flash['policy'] in FLASH_POLICIES,
            'NOR must remain in its ordinary bounded synchronous array mode')
        counts = {key: flash.get(key) for key in (
            'program_requests', 'programmed_halfwords', 'erase_requests', 'erased_sectors')}
        _guard(all(_int(v) for v in counts.values())
            and counts['program_requests'] == counts['programmed_halfwords']
            and counts['erase_requests'] == counts['erased_sectors'],
            'all accepted bounded NOR operations must already be committed')
        status = self._status()
        _guard(type(status) is dict and status.get('enabled') is True
            and status.get('firmware_sha256') == UNLOCKED_IMAGE_SHA256
            and status.get('unavailable_reason') is None,
            'prospectively observed native SIM DMA status receipt is unavailable')
        receipt = status.get('eligible_receipt')
        _guard(_receipt_valid(receipt)
            and type(status.get('observed_native_global_reads')) is int
            and status['observed_native_global_reads'] == receipt['ordinal'],
            'latest accepted native status read must still be this exact eligible receipt')
        if not self.sequence_pending:
            source = fence_proof(receipt, dma=dma, sim_dma=engine, card=card,
                instruction_clock=self._instruction(), device_tick=self._clock(), pc=self._regs(15),
                previous_ordinal=self._last_dma_reads)
        else:
            saved = self._bus_proof
            _guard(type(saved) is dict and _digest(receipt) == _digest(saved.get('native_status_receipt')),
                   'status receipt changed during the original native discard tail')
            current = completed_engine_source(dma=dma, sim_dma=engine, card=card, device_tick=self._clock())
            _guard(_digest(current) == _digest(receipt['source']),
                   'completed engine/card source changed before the native clobber')
            source = dict(current, native_status_read_ordinal=receipt['ordinal'],
                native_status_read_cpu=receipt['instruction_clock'], native_status_read_tick=receipt['device_tick'])
        return dict(dma_reads=receipt['ordinal'], flash_policy=flash['policy'], **counts,
            completed_sim_dma_source=source, native_status_receipt=deepcopy(receipt))

    def snapshot(self):
        state = super().snapshot()
        state.update(policy='OPAQUE exact IDLE discard after observed completed local-SIM DMA; STR remains authored',
            dma_scope='all payloads complete; earlier native cleanup retained; latest send awaits native cleanup',
            last_bus_proof=deepcopy(self._bus_proof))
        return state

    trace_snapshot = snapshot

    def validate_state(self):
        _image(self._image)
        if (type(self.enabled) is not bool or self.sequence_pending
                or any(not _int(v) for v in (self.admitted_reads, self.completed_discards,
                    self.native_known_stores, self._last_dma_reads))
                or self.admitted_reads != self.completed_discards
                or self.native_known_stores != self.completed_discards):
            raise ValueError('Completed SIM DMA fence archives require a finished exact discard')
        if self.completed_discards == 0:
            if (any(v is not None for v in (self._entry, self._sp, self._flags, self._bus_proof,
                    self._first_sp, self._last_pc)) or self._store_seen is not False or self._last_dma_reads != 0):
                raise ValueError('Unissued completed SIM DMA fence contains invented history')
            return
        saved = self._bus_proof
        if (type(saved) is not dict or set(saved) != {'dma_reads', 'flash_policy', 'program_requests',
                'programmed_halfwords', 'erase_requests', 'erased_sectors', 'completed_sim_dma_source',
                'native_status_receipt'} or not _receipt_valid(saved.get('native_status_receipt'))
                or type(saved.get('dma_reads')) is not int or saved['dma_reads'] != self._last_dma_reads
                or self._last_dma_reads != saved['native_status_receipt']['ordinal']
                or type(self._entry) is not tuple or len(self._entry) != 15
                or not all(_int(v, 0, 0xFFFFFFFF) for v in self._entry)
                or self._entry[13] != self._sp or not _int(self._sp, 0x40000000, 0x40009FD8)
                or self._sp & 3 or not _int(self._first_sp, 0x40000000, 0x40009FD8)
                or not _int(self._flags, 0, 0xFFFFFFFF) or self._flags & 0xF00000FF != 0xF3
                or self._last_pc != CLOBBER_PC or self._store_seen is not True):
            raise ValueError('Completed SIM DMA fence lost its actual source/receipt/finished native tail')
        receipt = saved['native_status_receipt']
        expected = dict(receipt['source'], native_status_read_ordinal=receipt['ordinal'],
            native_status_read_cpu=receipt['instruction_clock'], native_status_read_tick=receipt['device_tick'])
        if (_digest(saved['completed_sim_dma_source']) != _digest(expected)
                or saved.get('flash_policy') not in FLASH_POLICIES
                or any(not _int(saved.get(k)) for k in ('program_requests', 'programmed_halfwords',
                    'erase_requests', 'erased_sectors'))
                or saved['program_requests'] != saved['programmed_halfwords']
                or saved['erase_requests'] != saved['erased_sectors']):
            raise ValueError('Completed SIM DMA fence source or synchronous NOR receipt changed')
        status = self._status()
        if (type(status) is not dict or not _int(status.get('observed_native_global_reads'), self._last_dma_reads)
                or status['observed_native_global_reads'] == self._last_dma_reads
                and _digest(status.get('eligible_receipt')) != _digest(receipt)):
            raise ValueError('Completed fence no longer joins its separate passive status observer')
