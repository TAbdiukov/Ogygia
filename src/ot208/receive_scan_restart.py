"""Validate a new native receive scan's command and result stream.

Absolute cursors remain those written by the firmware. The descriptor uses
relative indices, including when the final cancelled result is still queued.
"""
import struct

from phoneemu.errors import Trap
from .dsp_runtime_request import BPI_CREDIT_GAP, JOB, JOB_CALLBACKS, JOB_TARGET, JOB_WINDOWS, JOB_WRAP
from .native_receive_job_cancellation import digest, validated_cancellation

QUEUE = 0x45850
OUTPUT_RING = 0xBB620


def require(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 completed-scan refresh: ' + detail)


def words(owner, address, size):
    return struct.unpack(f'<{size}I', owner._ordinary(address, 4 * size))


def source(owner):
    original = owner._original_requests()
    inputs = owner._original_receive()
    cancel = owner._cancel()
    requests = original.get('requests') or ()
    last = requests[-1] if requests else None
    latest = inputs.get('latest_input') or {}
    require(callable(owner._input_timing)
        and original.get('request_count') == original.get('pending_request_count') == JOB_TARGET
        and isinstance(last, dict) and last.get('logical_serial') == JOB_TARGET
        and last.get('native_job', {}).get('scheduling_retired') is True
        and inputs.get('enabled') is True and inputs.get('issued_test_words') == 3 * (JOB_TARGET - 4)
        and inputs.get('next_logical_serial') == JOB_TARGET + 1 and inputs.get('next_word_index') == 0
        and latest.get('logical_serial') == JOB_TARGET and latest.get('stage') == 2
        and cancel.get('phase') == 'unissued' and cancel.get('native_entry') is None,
        'the earlier native scan has not spent its actual full command and input prefixes')
    return dict(original_request_sha256=digest(last), original_final_input_sha256=digest(latest),
        original_final_input_tick=latest['device_tick'], original_bpi_data_writes=last['bpi_prefix_proof']['data_writes'])



def observe_rollover(owner):
    cancelled = owner._extended_cancelled_tail()
    previous_scan = owner._normal_restart or cancelled
    if previous_scan and len(owner._requests) != JOB_TARGET:
        return
    base = owner._output_base() + JOB_TARGET if previous_scan else JOB_TARGET
    if words(owner, OUTPUT_RING, 2) != (base+4, base+1):
        return

    previous_address = owner._job_address() if previous_scan else JOB
    address, timer = words(owner, 0x6AE5C, 2)
    require(0 < address <= 0x100000-44 and not address & 3 and address != previous_address
        and timer == 0x1583D0 and words(owner, QUEUE+16, 1) == (address,)
        and words(owner, previous_address, 11) == (*JOB_CALLBACKS, JOB_WRAP, JOB_TARGET,
            JOB_TARGET, JOB_TARGET, JOB_TARGET, 0, 0, 0),
        'the new descriptor does not follow a normally consumed native job')
    if previous_scan:
        require(len(owner._requests) == len(owner._commits) == JOB_TARGET
            and (not cancelled or owner._input_enabled)
            and owner._input_words == 3*JOB_TARGET and owner._input_serial == JOB_TARGET+1
            and owner._input_stage == 0
            and owner._requests[-1]['native_job']['scheduling_retired'] is True
            and owner._input_latest['native_command_sha256'] == owner._commits[-1]['request_sha256'],
            'the previous refresh still has unspent native inputs or outstanding commits')
        summary = dict(address=previous_address, target=JOB_TARGET, absolute_end=base,
            input_words=owner._input_words, last_input_tick=owner._input_last_tick,
            last_bpi_data_writes=owner._requests[-1]['bpi_prefix_proof']['data_writes'],
            final_request_sha256=owner._commits[-1]['request_sha256'],
            final_input_sha256=digest(owner._input_latest),
            command_history_sha256=digest((owner._requests, owner._pre_stores, owner._commits)),
            predecessor_sha256=digest(owner._parents))
        if cancelled:
            handoff = owner.initial_output_snapshot()
            summary['cancelled_handoff_sha256'] = digest(handoff)
            # Keep the four original receipts with the retired scan. Only the
            # digest follows the active request and its per-command trace.
            owner._scan_history.append(dict(summary, cancelled_handoff=handoff))
        else:
            owner._scan_history.append(summary)
        owner._parents = summary
        owner._requests.clear()
        owner._pre_stores.clear()
        owner._commits.clear()
        owner._input_words = owner._input_stage = 0
        owner._input_serial = 1
        owner._input_triplet = owner._input_latest = owner._sp = owner._job_state = None
        owner._input_first_tick = owner._input_last_tick = None
    else:
        owner._parents = source(owner)
    owner._scan_address = address
    owner._normal_restart = True


def anchor_tick(record):
    return record.get('last_input_tick', record.get('original_final_input_tick', record.get('original_input_prefix_tick')))


def anchor_bpi(record):
    return record.get('last_bpi_data_writes', record.get('original_bpi_data_writes'))


def validate_ancestry(owner):
    from .dsp_runtime_request_epoch import CANCELLED_TAIL_END, validated_output_batch

    require(type(owner._scan_history) is list, 'saved refresh history is invalid')
    cancelled = owner.global_output_base == CANCELLED_TAIL_END
    if cancelled:
        require(bool(owner._scan_history), 'saved refresh is missing its completed replacement scan')
        first = owner._scan_history[0]['cancelled_handoff']
        parent = first['predecessor_history']
        validate_cancelled_ancestry(owner, parent, complete=True)
        validated_output_batch(first, original_request_history_sha256=parent['original_request_history_sha256'],
            last_original_request_sha256=parent['last_original_request_sha256'], cancellation_snapshot=owner._cancel())
    else:
        parent = source(owner)
    for number, item in enumerate(owner._scan_history, 2):
        following_cancellation = cancelled and number == 2
        end = (CANCELLED_TAIL_END + (number-1)*JOB_TARGET) if cancelled else number*JOB_TARGET
        require(type(item) is dict and item.get('predecessor_sha256') == digest(parent)
            and item.get('target') == JOB_TARGET and item.get('absolute_end') == end
            and item.get('input_words') == 3*JOB_TARGET
            and ('cancelled_handoff' in item) is following_cancellation
            and (not following_cancellation or item.get('address') == owner.job_address
                and item.get('cancelled_handoff_sha256') == digest(first))
            and type(item.get('address')) is int and 0 < item['address'] <= 0x100000-44 and not item['address'] & 3
            and type(item.get('last_input_tick')) is int
            and anchor_tick(parent) < item['last_input_tick'] <= owner._clock()
            and type(item.get('last_bpi_data_writes')) is int
            and item['last_bpi_data_writes'] - anchor_bpi(parent) == 5*JOB_TARGET + JOB_TARGET//JOB_WRAP - int(following_cancellation)
            and all(type(item.get(k)) is str and len(item[k]) == 64 and all(x in '0123456789abcdef' for x in item[k])
                for k in ('command_history_sha256', 'final_request_sha256', 'final_input_sha256')),
            'saved refresh predecessor lost its completed command or input extent')
        parent = item
        if following_cancellation:
            parent = {key: value for key, value in item.items() if key != 'cancelled_handoff'}
    address = owner._job_address()
    require(owner._parents == parent and type(address) is int and 0 < address <= 0x100000-44 and not address & 3
        and address != parent.get('address', JOB),
        'active refresh lost its actual terminal predecessor or new descriptor')


def validate_cancelled_ancestry(owner, parents, *, complete):
    base = owner.global_output_base
    original, cancel, inputs = owner._original_requests(), owner._cancel(), owner._original_receive()
    records = original['requests']
    pre = validated_cancellation(cancel, records)
    start = 3*(base-5)
    spent = inputs['issued_test_words']
    latest = inputs['latest_input']
    require(type(base) is int and type(owner.job_serial) is int and owner.job_serial == 2 and owner.job_address == 0x44590
        and pre is not None and pre['source_request_count'] == base-4 and pre['effective_target'] == base
        and original['request_count'] == original['pending_request_count'] == len(records) == base
        and parents['job_serial'] == 2 and parents['job_address'] == 0x44590
        and parents['native_cancellation_sha256'] == digest(cancel)
        and parents['original_request_history_sha256'] == digest(records)
        and parents['last_original_request_sha256'] == digest(records[-1])
        and parents['original_global_output_end'] == parents['source_old_next_logical_serial'] == base
        and parents['source_old_input_words'] == start
        and parents['original_bpi_data_writes'] == records[-1]['bpi_prefix_proof']['data_writes'] == 4+5*base
        and start <= spent <= start+3 and (not (owner._input_words or complete) or spent == start+3)
        and pre['device_tick'] <= anchor_tick(parents) <= latest['device_tick'] <= owner._clock()
        and (spent != start or parents['original_receive_history_sha256'] == digest(inputs)),
        'saved replacement lost its actual cancelled command and input prefixes')


def job(owner, serial, producer):
    """Match the real descriptor, contiguous job FIFO and output ring."""
    base, address = owner._output_base(), owner._job_address()
    for pc, size in JOB_WINDOWS:
        owner._code(pc, size)
    require(words(owner, 0xB9F20, 2) == (0x0819A761, 0x080EF275)
        and words(owner, 0x6AE5C, 2) == (address, 0x1583D0),
        'the native work producer, result callback or timer owner changed')
    header = words(owner, address, 11)
    issued, consumed, limit, issue_index, consume_index = header[5:10]
    queue = words(owner, QUEUE, 25)
    pending = queue[6] - base
    result = queue[23] - base
    cancelled = owner._extended_cancelled_tail()
    require(header[:5] == (*JOB_CALLBACKS, JOB_WRAP, JOB_TARGET) and header[10] & 0xFF == 0
        and (-1 if cancelled else 0) <= pending <= result <= serial - base < issued <= JOB_TARGET
        and consumed == max(0, pending)
        and limit in range(JOB_WRAP, JOB_TARGET + 1, JOB_WRAP) and issued <= limit
        and (issue_index, consume_index) == (issued % JOB_WRAP, consumed % JOB_WRAP)
        and 1 <= issued - pending <= 16 and result - pending <= 4
        and queue[:5] == (0, 0, 0, 0, 0 if issued == JOB_TARGET else address)
        and producer == queue[5] == base + issued and queue[6] == queue[24]
        and (pending >= 0 or queue[7+(base-1)%16] == JOB)
        and all(queue[7 + (base + i) % 16] == address for i in range(consumed, issued)),
        'the descriptor and absolute native pending/result counters changed')
    if not owner._requests:
        mode = owner._ordinary(0x6ACBC, 1)
        idle_mode = (mode == b'\x01' and owner._scan_history
            and 'cancelled_handoff_sha256' in owner._scan_history[0]
            and words(owner, 0xBB544, 3) == (0x10000000, 5000, 0))
        require((issued, consumed, result, limit) == (4, 0, 0, JOB_WRAP)
            and (mode == b'\0' or idle_mode),
            'the actual normal terminal handoff is absent')
    return dict(address=address, job_serial=owner._job_serial(), issued=issued, consumed=consumed,
        issue_limit=limit, issue_index=issue_index, consume_index=consume_index, pending_job_producer=queue[5],
        pending_job_consumer=queue[6], result_fifo_producer=queue[23], result_fifo_consumer=queue[24],
        scheduling_retired=issued == JOB_TARGET, predecessor_history_sha256=digest(owner._parents))


def bpi_prefix(owner, bpi, data, serial, native_job):
    # Each command is preceded by the same five H16 parameter stores. Native
    # credit boundaries and the initial restart have one distinct extra store.
    previous = owner._requests[-1]['bpi_prefix_proof']['data_writes'] if owner._requests else anchor_bpi(owner._parents)
    actual = bpi.get('data_writes')
    stores = owner._bpi_store_rows(data)
    require(type(actual) is int and actual - previous in (5, 6) and bpi.get('active_slots') == {},
        'the next command requires its own exclusive BPI stores')
    gap = actual - previous - 5
    relative = serial - owner._output_base()
    require(gap == credit_gap(owner, relative), 'unexpected native BPI store between refresh commands')
    prefix = [dict(address=a, width=w, value=v) for a, w, v in BPI_CREDIT_GAP] if gap else []
    owner._bpi_recent_suffix(bpi, prefix + stores)
    return dict(logical_serial=serial+1, previous_data_writes=previous, data_writes=actual,
        receive_prefix_data_writes=5, intervening_data_writes=gap,
        native_job_sha256=digest(native_job), prefix_sha256=digest(stores))


def credit_gap(owner, index):
    return int(index % JOB_WRAP == 0 and (index != 0 or not owner._extended_cancelled_tail()))


def read(owner, address, width, *, pc, sp, r2=None):
    """Supply virtual underflow only to the corresponding native receive reader."""
    if not 0x500000B0 <= address <= 0x50000118:
        return None
    from .receive_job_epoch_deferred import _View
    from .virtual_receive_job_underflow import DEFERRED_PCS, IMMEDIATE_PCS, RESULT_ADDRESSES, channel_for
    from .virtual_receive_underflow import READ_OFFSETS

    if pc not in (*IMMEDIATE_PCS, *DEFERRED_PCS) or address not in RESULT_ADDRESSES:
        return None

    cancelled = owner._extended_cancelled_tail()
    base, job_address = owner._output_base(), owner._job_address()
    queue = words(owner, QUEUE, 25)
    if cancelled and queue[23] < base:
        # The final original triplet still owns its native result slot.
        require(queue[23] == base-1 and owner._input_words == 0,
            'the cancelled result slot regressed or overlapped replacement input')
        return None
    serial, stage = owner._input_serial, owner._input_stage
    index = serial - 1
    slot = index % 4
    immediate = slot < 3
    port = 0x500000A0 + 32 * slot
    ready = len(owner._commits)
    require(1 <= serial <= JOB_TARGET and 0 <= stage <= 2 and owner._input_words == 3*index + stage
        and owner._invalid is None and len(owner._requests) == ready
        and serial <= ready <= min(JOB_TARGET, 4 * (index//4 + (1 if immediate else 2))),
        'the next input lacks its committed native command and bounded batch')
    request, commit = owner._requests[index], owner._commits[index]
    request_hash = digest(request)
    require(request['address'] == 0x5000008A + 4*slot
        and request['logical_serial'] == base + serial
        and request['native_job']['address'] == job_address
        and commit['request_sha256'] == request_hash
        and commit['device_tick'] < owner._clock(),
        'the next test word lacks its own native command commit')

    prior = owner._input_triplet
    first_sp = prior['first_sp'] if stage else sp
    require(width == 2 and address == port + READ_OFFSETS[stage]
        and pc == (IMMEDIATE_PCS if immediate else DEFERRED_PCS)[stage]
        and type(sp) is int and 0x40000000 <= sp <= 0x40009F80 and not sp & 3,
        'the native receive port, width, operand order or stack changed')
    registers = {0: port, 3: READ_OFFSETS[stage], 13: sp, 15: pc}
    if immediate:
        registers.update({1: 0xBB544, 2: 0 if stage else 0x500000A0, 4: slot, 5: 3})
        if stage == 2:
            registers[6] = 0
        saved = ((0x14, 0xB9F28), (0x18, 0xB9EE8), (0x2C, 0x400018D1))
    else:
        registers[1] = 0 if stage else 0x60
        if stage:
            registers[2] = 1
        if stage == 2:
            registers[5] = 0
        saved = ((0x10, 0x400018D1),)
    require(sp == first_sp - (0x14 if stage and not immediate else 0)
        and all(owner._regs(n) == v for n, v in registers.items())
        and all(words(owner, first_sp+offset, 1) == (v,) for offset, v in saved),
        'the actual immediate/deferred reader or prior test-word dependency changed')

    view = _View(owner)
    view._code()
    gain_port = 0x80220068 + 0x10 * slot
    bsi = request['bsi_data_words']
    gain_code = bsi[gain_port] if gain_port in bsi else bsi[str(gain_port)]
    gain, gain_table_digest = view._gain_proof(gain_code)
    channel = channel_for(serial)
    if immediate:
        channels = struct.unpack('<4H', owner._ordinary(0xBB5F4, 8))
        gains = struct.unpack('<4h', owner._ordinary(0xBB600, 8))
        require(channels == tuple(channel_for(index//4*4+i+1) for i in range(4))
            and (channel, gain) == (channels[slot], gains[slot])
            and owner._ordinary(0xBB61C, 4) == struct.pack('<Hh', channels[3], gains[3]),
            'native channel/gain batch changed')
    else:
        require(owner._ordinary(0xBB61C, 4) == struct.pack('<Hh', channel, gain),
            'native deferred channel/gain changed')

    issued, consumed = queue[5]-base, queue[6]-base
    result = queue[23]-base
    header = words(owner, job_address, 11)
    require(header[:5] == (*JOB_CALLBACKS, JOB_WRAP, JOB_TARGET)
        and header[5:7] == (issued, max(0, consumed)) and queue[24] == queue[6]
        and (-1 if cancelled else 0) <= consumed <= result == index < serial <= ready <= issued <= JOB_TARGET
        and (consumed >= 0 or queue[7+(base-1)%16] == JOB)
        and issued-consumed <= 16 and result-consumed < 4
        and queue[7 + (base + index)%16] == job_address
        and words(owner, OUTPUT_RING, 2) == (base+issued, base+ready),
        'native result queue lost the next new-job result slot')
    if index or cancelled:
        require(owner._ordinary(0x458B4 + 6*((base+index-1)%4), 6) == struct.pack('<3H', 0, 0, 2),
            'the preceding native converter did not publish its underflow')

    active, flags, interval, bias = struct.unpack('<HHII', owner._ordinary(0xBB544, 12))
    callbacks, cursor = words(owner, 0xB9E3C, 2)
    empty = owner._ordinary(0xBB5F2, 1) == b'\0'
    rows = callbacks-cursor
    require((interval, bias) == (5000, 256)
        and (active == 0 and flags in ((0, 0x1000) if empty else (2, 0x1002))
            or not empty and active == 2 and flags in (2, 0x1002))
        and owner._ordinary(0xBB5FC, 4) == bytes(range(4))
        and words(owner, 0xB9F20, 2) == (0x0819A761, 0x080EF275)
        and words(owner, 0xB9F3C, 1) == (0x080EE571,)
        and 0 < cursor <= callbacks
        and (empty and not immediate and rows == 1 and serial % JOB_WRAP == 0
            or not empty and rows in (2, 3)),
        'native callback mode or result scheduling changed')
    marker, delimiter = (0x08197419, 0), (0, 0)
    current = (0x08183581, 6) if immediate else (0x08183655, 3)
    other = (0x08183655, 3) if immediate else (0x08183581, 6)
    if empty:
        tail = (delimiter,)
    elif immediate:
        tail = (marker, delimiter, other) if rows == 3 else (delimiter, other)
    else:
        tail = (other, marker, delimiter) if rows == 3 else (other, delimiter)
    require(words(owner, 0xB9E44+8*((cursor-1)%16), 2) == current
        and all(words(owner, 0xB9E44+8*((cursor+i)%16), 2) == row for i, row in enumerate(tail)),
        'native callback FIFO does not own the expected result reader')
    from . import receive_menu_audio
    pending_off = voice = runtime_stop = None
    if (active, flags) == (2, 0x1002):
        am = words(owner, 0x45BAC, 12)
        if am[:4] == receive_menu_audio.SECOND_QUEUED_OFF and am[10:12] == receive_menu_audio.OFF:
            runtime_stop = receive_menu_audio.second_stop(owner, owner._audio_stop(second=True))
            if stage:
                require(prior.get(receive_menu_audio.STOP_KEY) == runtime_stop,
                    'the second queued OFF changed during its receive triplet')
        elif am[:4] == (0x10, 0, 4, 3) and am[10:12] == (0x08184E05, 0):
            voice = pending_voice(owner, am)
        elif am[3] >= 4:
            source = owner._audio_stop(current=True)
            require(source is not None, 'the queued menu OFF lacks its current audio owner')
            runtime_stop = receive_menu_audio.stop(owner, source)
        else:
            pending_off = view._audio_pending_off_proof()
    stopped = pending_start = None
    if (active, flags) == (0, 2) and (rows == 2 or prior is not None and (
            'refresh_stopped_audio' in prior or receive_menu_audio.STOP_KEY in prior)):
        if words(owner, receive_menu_audio.QUEUE, 4) == receive_menu_audio.SECOND_CONSUMED_OFF:
            runtime_stop = receive_menu_audio.second_stop(owner, owner._audio_stop(second=True), consumed=True)
        else:
            source = owner._audio_stop(current=True)
            if source is not None:
                runtime_stop = receive_menu_audio.stop(owner, source, consumed=True)
            else:
                stopped = stopped_audio(view, prior)
        if runtime_stop is not None and prior is not None and receive_menu_audio.STOP_KEY in prior:
            require(prior[receive_menu_audio.STOP_KEY] == runtime_stop,
                'the current menu OFF changed during its receive overlap')
    if (active, flags) == (2, 2):
        from .receive_job_epoch_audio import WORDS as INITIAL_PLAY, capture_pending

        source = owner._audio_stop(current=True)
        if source is not None:
            pending_start = receive_menu_audio.pending_play(owner, source)
        elif cancelled and words(owner, receive_menu_audio.QUEUE, 6) == INITIAL_PLAY:
            pending_start = digest(capture_pending(owner, True))
        elif words(owner, receive_menu_audio.QUEUE, 4) == receive_menu_audio.THIRD_PENDING_PLAY:
            pending_start = receive_menu_audio.pending_third_play(view, prior)
        else:
            pending_start = pending_audio_start(view, prior)
    now = owner._clock()
    timing = owner._input_timing()
    frame = now // 32 // 5000
    require(timing['last_instruction'] == now and timing['timed_events']['total_qbits'] == now//32
        and timing['timed_events']['validation_count'] == frame+1
        and (prior is None or now >= prior['device_tick'])
        and (not stage or frame == prior['tdma_frame'] and cursor == prior['fifo_consumer']),
        'native TDMA event or the active triplet changed')

    owner._input_triplet = dict(first_sp=first_sp, tdma_frame=frame, fifo_consumer=cursor,
        device_tick=now, gain_table_digest=gain_table_digest,
        coexisting_active_audio_state=bool(flags & 0x1000), audio_marker_omitted=rows == 2)
    owner._input_latest = dict(job_logical_serial=serial, stage=stage, address=address, width=2, pc=pc,
        value=0, device_tick=now, channel=channel, gain=gain, native_command_sha256=request_hash)
    for proof, proof_field, latest_field in (
        (pending_off, 'pending_audio_off_proof', 'coexisting_pending_native_audio_off'),
        (stopped, 'refresh_stopped_audio', 'coexisting_native_stopped_audio'),
        (pending_start, 'refresh_pending_audio', 'coexisting_pending_mcu_audio_request'),
        (voice, 'refresh_pending_voice', 'coexisting_pending_native_voice_on'),
        (runtime_stop, receive_menu_audio.STOP_KEY, 'coexisting_native_menu_stop'),
    ):
        if proof is not None:
            owner._input_triplet[proof_field] = proof
            owner._input_latest[latest_field] = True
    if owner._input_first_tick is None:
        owner._input_first_tick = now
    owner._input_last_tick = now
    owner._input_words += 1
    owner._input_serial, owner._input_stage = divmod(owner._input_words, 3)
    owner._input_serial += 1
    return 0


def stopped_audio(view, prior):
    from .receive_pending_audio_off import _prefix
    from .receive_stopped_audio import _live

    source = view.owner._audio_stop()
    _live(view, source)
    prefix = digest(_prefix(source))
    pending = prior.get('pending_audio_off_proof') if isinstance(prior, dict) else None
    stopped = prior.get('refresh_stopped_audio') if isinstance(prior, dict) else None
    require(stopped == prefix or isinstance(pending, dict) and pending['source_prefix_sha256'] == prefix,
        'the completed native stop lost its queued-off refresh callback')
    return prefix


def pending_audio_start(view, prior):
    from .receive_pending_audio_off import _prefix
    from .receive_pending_first_tone import _live

    source = view.owner._audio_program()
    _live(view, source)
    prefix = digest(_prefix(source['stop']))
    require(isinstance(prior, dict) and (
        prior.get('refresh_pending_audio') == prefix
        or prior.get('refresh_stopped_audio') == prefix and prior.get('audio_marker_omitted') is True),
        'the new native playback enqueue lost its preceding stopped refresh callback')
    return prefix


def pending_voice(owner, am):
    from .wt_pending_tone import WINDOWS

    for address, size in WINDOWS:
        owner._code(address, size)
    source = owner._audio_program()
    tone = source.get('keytone_start') or {}
    ff = source.get('queued_ff') or {}
    require(am[4:10] == (0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040)
        and owner._ordinary(0x45B74, 8) == bytes.fromhex('0001000000000000')
        and words(owner, 0x45B7C, 8) == (3, 3, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF)
        and tone.get('issued_start_replies') == 1 and tone.get('invalidating_native_write') is None
        and tone['start_reply']['request_write_ordinal'] == tone['request']['write_ordinal']
        and ff.get('mcu_ff_requests') == 1,
        'pending VoiceOn lost its previously completed native playback and exact queued callback')
    return digest((tone['request'], tone['start_reply'], ff['captured_request']))


def validate(owner):
    """Check a retained refresh against its already completed original scan."""
    from .dsp_runtime_request import COMMAND_SLOTS, REQUEST_PC
    from .dsp_runtime_request_epoch import COMMIT_PC

    if owner._extended_cancelled_tail():
        validate_cancelled_ancestry(owner, owner._parents, complete=False)
    else:
        validate_ancestry(owner)
    base, address = owner._output_base(), owner._job_address()
    count, committed = len(owner._requests), len(owner._commits)
    require(owner.enabled is True and owner._invalid is None and type(owner._normal_restart) is bool
        and 1 <= count <= owner._request_limit()-base and 0 <= committed <= count <= committed+1
        and count == len(owner._pre_stores)
        and owner._pending_commit == (committed if committed < count else None)
        and all(type(n) is int for n in (owner._input_words, owner._input_serial, owner._input_stage))
        and 0 <= owner._input_words <= 3*committed
        and (owner._normal_restart or owner._input_enabled or not owner._input_words)
        and owner._input_words == 3*(owner._input_serial-1) + owner._input_stage
        and 0 <= owner._input_stage < 3,
        'saved refresh does not match its original scan, command commits or word budget')

    previous = anchor_tick(owner._parents)
    bpi = anchor_bpi(owner._parents)
    for index, (record, pre) in enumerate(zip(owner._requests, owner._pre_stores)):
        absolute, slot = base+index+1, index%4
        job = record['native_job']
        prefix = record['bpi_prefix_proof']
        tick, registers = pre['device_tick'], pre['registers']
        require(type(tick) is int and previous <= tick <= owner._clock()
            and type(registers) is list and len(registers) == 16 and registers[15] == REQUEST_PC
            and registers[0] == 3 and registers[13] == record['frame_sp'] == owner._sp
            and record['accepted_device_tick'] == tick
            and (record['address'], record['command'], record['width'], record['pc'], record['slot'],
                record['job_serial'], record['job_logical_serial'], record['logical_serial'],
                record['queue_producer'], record['queue_consumer']) ==
                (COMMAND_SLOTS[slot], 3, 2, REQUEST_PC, slot, owner._job_serial(), index+1, absolute,
                    base + 4*(index//4+1), absolute)
            and job['address'] == address and job['predecessor_history_sha256'] == digest(owner._parents)
            and prefix['logical_serial'] == absolute and prefix['native_job_sha256'] == digest(job)
            and prefix['previous_data_writes'] == bpi
            and prefix['data_writes'] == bpi + 5 + prefix['intervening_data_writes']
            and prefix['intervening_data_writes'] == credit_gap(owner, index)
            and pre['request_sha256'] == digest(record) and pre['predecessor_history_sha256'] == digest(owner._parents),
            'saved refresh command lost its unique native slot or pre-store receipt')
        bpi, previous = prefix['data_writes'], tick
        if index < committed:
            commit = owner._commits[index]
            require(commit['pc'] == COMMIT_PC and type(commit['device_tick']) is int
                and tick <= commit['device_tick'] <= owner._clock()
                and commit['request_sha256'] == pre['request_sha256']
                and commit['pre_store_sha256'] == digest(pre),
                'saved refresh lost its actual following instruction')
            previous = commit['device_tick']
    require(owner._job_state == owner._requests[-1]['native_job'], 'saved job counters differ from the last actual command')
    if owner._input_words == 0:
        require(all(x is None for x in (owner._input_triplet, owner._input_latest,
            owner._input_first_tick, owner._input_last_tick)), 'saved zero input cursor imported spent test words')
        return
    from .virtual_receive_job_underflow import DEFERRED_PCS, IMMEDIATE_PCS
    from .virtual_receive_underflow import READ_OFFSETS
    index, stage = divmod(owner._input_words-1, 3)
    latest, slot = owner._input_latest, index%4
    require(latest['job_logical_serial'] == index+1 and latest['stage'] == stage and latest['value'] == 0
        and latest['width'] == 2 and latest['address'] == 0x500000A0+32*slot+READ_OFFSETS[stage]
        and latest['pc'] == (IMMEDIATE_PCS if slot < 3 else DEFERRED_PCS)[stage]
        and latest['native_command_sha256'] == owner._commits[index]['request_sha256']
        and anchor_tick(owner._parents) < owner._input_first_tick
        <= owner._input_last_tick == latest['device_tick'] == owner._input_triplet['device_tick'] <= owner._clock()
        and owner._commits[index]['device_tick'] < owner._input_last_tick,
        'saved refresh input lost its original command, width or proven sequence')
