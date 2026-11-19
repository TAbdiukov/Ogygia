"""Actual post-cycle3 queued headset FF, without changing analog knowledge."""
from hashlib import sha256
import json

from .analog_audio_power_request import PORT, STORE_PC
from .variant import UNLOCKED_IMAGE_SHA256

TAG = 'post-cycle3-queued-headset-ff-v1'
SIM_EDITOR_TAG = 'post-sim-editor-queued-headset-ff-v1'
REG_QUEUE = (7,7,PORT,0,PORT,0xFF,PORT,0xFF,PORT,0xFF)
FOLLOWUP_QUEUE = (8,8,*REG_QUEUE[2:])
ACCESSORY_STATE, ACCESSORY_WINDOW = 0x2A424, (0x081B720C,0xF8)
AM_QUEUE = (0x10,0,7,7,0x08184AF9,0x20040,0x080D97F5,0,
    0x08184AF9,0x20040,0x080D97F5,0,0x08184AF9,0x20040,0x080D97F5,0,
    0x08184AF9,0x20040,0,0)
SIM_EDITOR_REGISTER_QUEUE = (12, 12, PORT, 0xFF, PORT, 0, PORT, 0xFF, PORT, 0xFF)
SIM_EDITOR_FOLLOWUP_QUEUE = (13, 13, *SIM_EDITOR_REGISTER_QUEUE[2:])
SIM_EDITOR_AM_QUEUE = (0x10, 0, 11, 11, 0x08184AF9, 0x20040, 0x080D97F5, 0,
    0x08184AF9, 0x20040, 0x080D97F5, 0, 0x08184AF9, 0x20040, 0x080D97F5, 0,
    0x08184AF9, 0x20040, 0x080D97F5, 0)
HASH_KEYS = {'keytone_request_sha256','keytone_sleep_call_sha256','programming_history_sha256',
    'shutdown_history_sha256','stop_history_sha256','source_analog_history_sha256','predecessor_history_sha256'}
SCALAR_KEYS = {'cycle_serial','keytone_request_write_ordinal','keytone_observed_write_count','device_tick','kernel_clock'}
TEXT_KEYS = {'classification','physical_readback_power_stabilization',
    'audio_samples_dsp_results_interrupts_acknowledgements','future_stop_retry_reconfiguration'}
COUNTS = {'mcu_power_requests':1,'mcu_pending_ff_restart_requests':1,'mcu_second_shutdown_low2_clears':1,
    'mcu_second_keytone_zero_requests':1,'mcu_second_keytone_ff_requests':1,
    'mcu_shutdown_cycle_low2_clears':1,'mcu_keytone_cycle_outputs':2}
SOURCE_KEYS = TEXT_KEYS | set(COUNTS) | {'enabled','firmware_sha256','pending_analog_power_request',
    'captured_request','authored_configuration_word','documented_rw_control_mask',
    'requested_undocumented_reserved_lanes','sequence_pending','captured_pending_ff_restart',
    'partial_control_word','captured_second_shutdown_low2_clear','captured_second_keytone_zero',
    'captured_second_keytone_ff','captured_shutdown_cycle_low2','captured_keytone_cycle_outputs'}


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def _sha(value):
    return type(value)is str and len(value)==64 and all(c in '0123456789abcdef'for c in value)


def _exact(value,expected):
    return type(value)is dict and set(value)==set(expected)and all(type(value[k])is type(v)and value[k]==v for k,v in expected.items())


def analog_source(source, *, sim_editor=False):
    """Validate retained real prefix hashes; never create a missing record/age."""
    try:
        first=dict(address=PORT,width=2,value=0xFF,pc=STORE_PC);zero=dict(first,value=0)
        clear=dict(address=PORT,width=2,value=0x1C,pc=0x081842BC,source_known_value=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)
        partial=dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)
        cycles = 3 if sim_editor else 1
        counts = dict(COUNTS, mcu_shutdown_cycle_low2_clears=cycles, mcu_keytone_cycle_outputs=2 * cycles)
        fields = SOURCE_KEYS
        earlier_outputs = dict(captured_request=first, captured_second_shutdown_low2_clear=clear,
            captured_second_keytone_zero=zero, captured_second_keytone_ff=first)
        if sim_editor:
            counts.pop('mcu_pending_ff_restart_requests')
            extra = dict(mcu_second_queued_zero_requests=1, mcu_partial_low2_clears=1, mcu_third_queued_ff_requests=1)
            counts.update(extra)
            earlier_outputs.update(captured_second_queued_zero=zero, captured_partial_low2_clear=clear,
                captured_third_queued_ff=first)
            fields = (fields - {'captured_pending_ff_restart', 'mcu_pending_ff_restart_requests'}) | extra.keys() | earlier_outputs.keys()
        else:
            earlier_outputs['captured_pending_ff_restart'] = first
        if not(type(source)is dict and set(source)==fields and source['enabled']is True
            and source['firmware_sha256']==UNLOCKED_IMAGE_SHA256 and source['pending_analog_power_request']is True
            and source['sequence_pending']is False and type(source['authored_configuration_word'])is int
            and source['authored_configuration_word']==0xFF and type(source['documented_rw_control_mask'])is int
            and source['documented_rw_control_mask']==0x1F and type(source['requested_undocumented_reserved_lanes'])is int
            and source['requested_undocumented_reserved_lanes']==0xE0
            and all(type(source[k])is str for k in TEXT_KEYS)
            and all(type(source[k])is int and source[k]==v for k,v in counts.items())
            and _exact(source['partial_control_word'],partial)
            and all(_exact(source[k], v) for k, v in earlier_outputs.items())
            and type(source['captured_shutdown_cycle_low2'])is list
            and len(source['captured_shutdown_cycle_low2']) == cycles
            and all(_exact(row, dict(cycle_serial=index+3, **clear))
                for index, row in enumerate(source['captured_shutdown_cycle_low2']))):return False
        rows=source['captured_keytone_cycle_outputs']
        if not(type(rows)is list and len(rows)==2*cycles):return False
        for n,row in enumerate(rows):
            value = 0xFF if n & 1 else 0
            if not(type(row)is dict and set(row)=={'address','width','value','pc','proof'}
                and all(type(row.get(k))is int and row[k]==v for k,v in dict(address=PORT,width=2,value=value,pc=STORE_PC).items())):return False
            p=row['proof'];keys=HASH_KEYS|SCALAR_KEYS|({'zero_request_sha256','known_gain_word'}if n & 1 else set())
            if n >= 2:
                keys.add('native_timer_entry')
            if not(type(p)is dict and set(p)==keys and all(_sha(p[k])for k in HASH_KEYS)
                and all(type(p[k])is int for k in SCALAR_KEYS)and p['cycle_serial']==3+n//2
                and p['keytone_request_write_ordinal']>0 and p['keytone_observed_write_count']>=p['keytone_request_write_ordinal']
                and p['device_tick']>=0 and 0<=p['kernel_clock']<=0xFFFFFFFF
                and (n < 2 or type(p.get('native_timer_entry')) is int
                     and 0 < p['native_timer_entry'] < 0x100000 and not p['native_timer_entry'] & 3)):return False
        for n in range(0, len(rows), 2):
            z, f = (row['proof'] for row in rows[n:n+2])
            if not(_sha(f['zero_request_sha256'])and f['zero_request_sha256']==digest(rows[n])
                and type(f['known_gain_word'])is int and f['known_gain_word']==0x44
                and all(z[k]==f[k]for k in ('cycle_serial','keytone_request_sha256','keytone_sleep_call_sha256','keytone_request_write_ordinal'))
                and z.get('native_timer_entry') == f.get('native_timer_entry')
                and z['device_tick']<f['device_tick'] and z['kernel_clock']<=f['kernel_clock']
                and (not n or rows[n-1]['proof']['device_tick'] < z['device_tick'])):return False
            # Historical views are compared by their actually captured seals.
            count = n // 2 + 1
            prior = dict(source, mcu_shutdown_cycle_low2_clears=count,
                captured_shutdown_cycle_low2=source['captured_shutdown_cycle_low2'][:count],
                authored_configuration_word=0x1C, partial_control_word=dict(partial, representative=0x1C))
            if n:
                prior.update(captured_keytone_cycle_outputs=rows[:n], mcu_keytone_cycle_outputs=n)
            else:
                prior.pop('captured_keytone_cycle_outputs');prior.pop('mcu_keytone_cycle_outputs')
            if z['source_analog_history_sha256'] != digest(prior):return False
            before_ff = dict(prior, authored_configuration_word=0, mcu_keytone_cycle_outputs=n+1,
                captured_keytone_cycle_outputs=rows[:n+1], partial_control_word=dict(partial, representative=0))
            if f['source_analog_history_sha256'] != digest(before_ff):return False
        return True
    except (KeyError,TypeError,IndexError,ValueError):return False


def queue_proof(p):
    tag = p.get('native_queue_protocol') if type(p) is dict else None
    if tag not in (TAG, SIM_EDITOR_TAG):
        return False
    register_queue, am_queue = (SIM_EDITOR_REGISTER_QUEUE, SIM_EDITOR_AM_QUEUE) if tag == SIM_EDITOR_TAG else (REG_QUEUE, AM_QUEUE)
    return (type(p.get('native_register_queue'))is tuple and p['native_register_queue']==register_queue
        and all(type(v)is int for v in p['native_register_queue'])
        and type(p.get('native_am_queue'))is tuple and p['native_am_queue']==am_queue
        and all(type(v)is int for v in p['native_am_queue']))


def followup_queue_proof(p,image):
    a,n=ACCESSORY_WINDOW
    tag = p.get('native_queue_protocol') if type(p) is dict else None
    if tag not in (TAG, SIM_EDITOR_TAG):
        return False
    queue, am = (SIM_EDITOR_FOLLOWUP_QUEUE, SIM_EDITOR_AM_QUEUE) if tag == SIM_EDITOR_TAG else (FOLLOWUP_QUEUE, AM_QUEUE)
    return (type(p.get('native_register_queue'))is tuple and p['native_register_queue']==queue
        and all(type(v)is int for v in p['native_register_queue'])
        and type(p.get('native_am_queue'))is tuple and p['native_am_queue']==am
        and all(type(v)is int for v in p['native_am_queue'])
        and type(p.get('native_accessory_id'))is int and p['native_accessory_id']==2
        and type(p.get('native_accessory_code_sha256'))is str
        and p['native_accessory_code_sha256']==sha256(image[a-0x08000000:a-0x08000000+n]).hexdigest())


def before_headset(source,bias,headset,tick):
    try:
        old=source['captured_keytone_cycle_outputs'][-1]['proof']['device_tick']
        queued=headset['events'][0]['queued_tick']
        first,second=(row['device_tick']for row in bias['captured_requests'])
        return (all(type(v)is int for v in(old,queued,first,second,tick))
            and 0<=old<queued<=first<second<tick)
    except (KeyError,TypeError,IndexError,ValueError):return False
