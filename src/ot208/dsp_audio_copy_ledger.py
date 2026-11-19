"""Append native profile outputs after the retained first profile pair."""
from copy import deepcopy
from hashlib import sha256
import json
import struct

from . import dsp_audio_profile_copy as first
from .dsp_runtime_audio_copy import DESTINATIONS, SAVED_RETURNS, _guard

KEYS = (first.KEYS - {'legacy_history_sha256'}) | {'ordinal', 'predecessor_sha256'}


def _seal(value):
    if type(value) is bytes:
        return ['bytes', len(value), sha256(value).hexdigest()]
    if type(value) in (tuple, list):
        return [type(value).__name__, [_seal(v) for v in value]]
    if type(value) is dict:
        return ['dict', [[_seal(k), _seal(v)] for k, v in value.items()]]
    if value is None or type(value) in (str, int, bool):
        return [type(value).__name__, value]
    raise ValueError('Unsupported coefficient receipt value type')


def receipt_sha256(record):
    """Seal full owned data and container types, never a mutable live frame."""
    return sha256(json.dumps(_seal(record), separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _frame(frame):
    return (type(frame) is bytes and len(frame) == 0x50 and frame[:12] == bytes(12)
        and int.from_bytes(frame[0x10:0x14], 'little') == 0x8330
        and all(int.from_bytes(frame[o:o+4], 'little') == v for o, v in SAVED_RETURNS[:-1])
        and int.from_bytes(frame[0x4C:0x50], 'little') == 0x081B5437)


def _selection(frame):
    selection = first._selection(frame)
    if first._frame(frame, selection):
        return selection
    return 0 if _frame(frame) else None


def _map(value):
    return (type(value) is dict and len(value) == 90
        and set(value) == {a+2*n for a in DESTINATIONS for n in range(45)}
        and all(type(k) is int and first._uint(v, 0xFFFF) for k, v in value.items()))


def _bridge(value):
    return (type(value) is dict and set(value) == {'initial_total', 'runtime12_copies', 'runtime12_writes'}
        and all(type(v) is int for v in value.values()) and value['initial_total'] == 300
        and value['runtime12_copies'] > 0 and value['runtime12_writes'] == 12*value['runtime12_copies'])


def validate(owner, current):
    """Apply every typed retained record to the already validated first map."""
    records = owner._profile_copies
    if records is None:
        return current
    _guard(owner._profile_copy is not None and len(owner._profile_copy['stores']) == 90
        and type(records) is list and bool(records),
        'later coefficient ledger requires the complete retained first profile pair')
    previous = owner._profile_copy
    for n, record in enumerate(records):
        selection = _selection(record.get('frame')) if type(record) is dict else None
        _guard(type(record) is dict and set(record) == KEYS
            and type(record['ordinal']) is int and record['ordinal'] == n+3
            and type(record['predecessor_sha256']) is str
            and record['predecessor_sha256'] == receipt_sha256(previous)
            and _map(record['initial_registers']) and record['initial_registers'] == current
            and selection in (0, 1, 2) and type(record['source_addresses']) is tuple
            and record['source_addresses'] == first._sources(selection)
            and type(record['sources']) is tuple and len(record['sources']) == 2
            and all(type(b) is bytes and len(b) == 90 for b in record['sources'])
            and first._uint(record['frame_sp']) and not record['frame_sp'] & 3
            and first._task(record['native_task'], record['frame_sp'])
            and _bridge(record['bridge_proof']) and type(record['native_code_sha256']) is list
            and record['native_code_sha256'] == first._hashes(owner),
            'later coefficient source/frame/ordinal/predecessor or prior current map changed')
        rows = record['stores']
        _guard(type(rows) is list and 1 <= len(rows) <= 90
            and (n == len(records)-1 or len(rows) == 90),
            'later coefficient requests are empty, overspent or interleaved')
        current = dict(current)
        for position, row in enumerate(rows):
            stage, index = divmod(position, 45)
            value = int.from_bytes(record['sources'][stage][2*index:2*index+2], 'little')
            _guard(type(row) is dict and set(row) == first.ROW_KEYS
                and all(type(v) is int for v in row.values())
                and row == first._row(stage, index, value, record['frame_sp'], selection),
                'later coefficient store differs from its actual selected ordered output')
            current[row['address']] = row['value']
        previous = record
    return current


def write(owner, address, width, value, *, pc, sp, r0, r1, r2, r3):
    # The profile dispatcher validates the retained ledger before every store.
    records = owner._profile_copies
    previous = owner._profile_copy if records is None else records[-1]
    start = records is None or len(previous['stores']) == 90
    record = None if start else previous
    count = 0 if start else len(record['stores'])
    stage, index = divmod(count, 45)
    _guard(all(type(v) is int for v in (address, width, value, pc, sp, r0, r1, r2, r3))
        and 0 <= value <= 0xFFFF and not sp & 3 and 0 < sp < sp+0x50 <= 0x100000,
        'later MED stack/operands are not bounded ordinary data')
    frame = owner._ordinary(sp, 0x50)
    selection = _selection(frame)
    _guard(selection in (0, 1, 2), 'later coefficient selection/caller is outside the evidenced profiles')
    source_addresses = first._sources(selection)
    expected = first._row(stage, index, value, sp, selection)
    _guard(dict(stage=stage,index=index,address=address,width=width,value=value,pc=pc,sp=sp,
        r0=r0,r1=r1,r2=r2,r3=r3) == expected,
        'later profile source/count/destination/width/store operands changed')
    _guard(owner._ordinary(0x8330, 4) == struct.pack('<I', 0x62374)
        and owner._ordinary(0x45BA8, 1) == b'\1' and owner._ordinary(0x45C00, 1) == b'\0',
        'later native coefficient table/admission flags changed')
    hashes = first._hashes(owner, live=True)
    bridge = owner._prior_bridge()
    tcb = int.from_bytes(owner._ordinary(0x40006594, 4), 'little')
    _guard(0 < tcb < tcb+0x60 <= 0x100000 and not tcb & 3,
        'later native coefficient TCB is outside ordinary RAM')
    data = owner._ordinary(tcb, 0x60)
    task = dict(tcb=tcb, header=data[0x0C:0x18], stack_base=int.from_bytes(data[0x24:0x28], 'little'),
        stack_size=int.from_bytes(data[0x30:0x34], 'little'), entry=int.from_bytes(data[0x5C:0x60], 'little'))
    _guard(first._task(task, sp), 'later native coefficients are outside the actual MED stack/entry')
    if start:
        sources = tuple(owner._ordinary(a, 90) for a in source_addresses)
        proposed = dict(ordinal=3 if records is None else len(records)+3,
            predecessor_sha256=receipt_sha256(previous), initial_registers=dict(owner.registers),
            source_addresses=source_addresses, sources=sources, frame_sp=sp, frame=frame, bridge_proof=bridge,
            native_task=task, native_code_sha256=hashes, stores=[])
    else:
        _guard(record['frame_sp'] == sp and record['frame'] == frame and record['native_task'] == task
            and record['bridge_proof'] == bridge and record['native_code_sha256'] == hashes,
            'later native coefficient source changed during the pair')
        proposed = record; sources = record['sources']
    observed = sources[stage][2*index:2*index+2]
    _guard(owner._ordinary(source_addresses[stage]+2*index, 2) == observed
        and value == int.from_bytes(observed, 'little'),
        'later coefficient source changed or bus value differs')
    proposed['stores'].append(expected)
    owner.registers[address] = value
    if start:
        if records is None:
            owner._profile_copies = [proposed]
        else:
            records.append(proposed)
    return True


def snapshots(owner):
    result = []
    for record in owner._profile_copies:
        rows = record['stores']
        selection = _selection(record['frame'])
        result.append(dict(classification=f'CONFIRMED fresh native profile{selection} MCU outputs; physical DSP output UNKNOWN',
            ordinal=record['ordinal'], predecessor_sha256=record['predecessor_sha256'],
            receipt_sha256=receipt_sha256(record), native_selection=selection, source_indices=[selection, selection],
            sources=list(record['source_addresses']), destinations=list(DESTINATIONS),
            frame_sp=record['frame_sp'], native_frame_sha256=sha256(record['frame']).hexdigest(),
            captured_sha256_le16=[sha256(b).hexdigest() for b in record['sources']],
            writes=len(rows), expected_writes=90, complete=len(rows)==90,
            accepted_stores=deepcopy(rows)))
    return result
