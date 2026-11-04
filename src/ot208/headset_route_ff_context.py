"""Actual post-cycle3 queued headset FF, without changing analog knowledge."""
from hashlib import sha256
import json

from .analog_audio_power_request import PORT, STORE_PC
from .variant import UNLOCKED_IMAGE_SHA256

TAG = 'post-cycle3-queued-headset-ff-v1'
REG_QUEUE = (7,7,PORT,0,PORT,0xFF,PORT,0xFF,PORT,0xFF)
FOLLOWUP_QUEUE = (8,8,*REG_QUEUE[2:])
ACCESSORY_STATE, ACCESSORY_WINDOW = 0x2A424, (0x081B720C,0xF8)
AM_QUEUE = (0x10,0,7,7,0x08184AF9,0x20040,0x080D97F5,0,
    0x08184AF9,0x20040,0x080D97F5,0,0x08184AF9,0x20040,0x080D97F5,0,
    0x08184AF9,0x20040,0,0)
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


def analog_source(source):
    """Validate retained real prefix hashes; never create a missing record/age."""
    try:
        first=dict(address=PORT,width=2,value=0xFF,pc=STORE_PC);zero=dict(first,value=0)
        clear=dict(address=PORT,width=2,value=0x1C,pc=0x081842BC,source_known_value=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)
        partial=dict(representative=0x1F,known_mask=0x1F,unknown_mask=0xFFE0)
        if not(type(source)is dict and set(source)==SOURCE_KEYS and source['enabled']is True
            and source['firmware_sha256']==UNLOCKED_IMAGE_SHA256 and source['pending_analog_power_request']is True
            and source['sequence_pending']is False and type(source['authored_configuration_word'])is int
            and source['authored_configuration_word']==0xFF and type(source['documented_rw_control_mask'])is int
            and source['documented_rw_control_mask']==0x1F and type(source['requested_undocumented_reserved_lanes'])is int
            and source['requested_undocumented_reserved_lanes']==0xE0
            and all(type(source[k])is str for k in TEXT_KEYS)
            and all(type(source[k])is int and source[k]==v for k,v in COUNTS.items())
            and _exact(source['partial_control_word'],partial)
            and all(_exact(source[k],v)for k,v in (
                ('captured_request',first),('captured_pending_ff_restart',first),
                ('captured_second_shutdown_low2_clear',clear),('captured_second_keytone_zero',zero),
                ('captured_second_keytone_ff',first)))
            and type(source['captured_shutdown_cycle_low2'])is list and len(source['captured_shutdown_cycle_low2'])==1
            and _exact(source['captured_shutdown_cycle_low2'][0],dict(cycle_serial=3,**clear))):return False
        rows=source['captured_keytone_cycle_outputs']
        if not(type(rows)is list and len(rows)==2):return False
        for n,(row,value)in enumerate(zip(rows,(0,0xFF))):
            if not(type(row)is dict and set(row)=={'address','width','value','pc','proof'}
                and all(type(row.get(k))is int and row[k]==v for k,v in dict(address=PORT,width=2,value=value,pc=STORE_PC).items())):return False
            p=row['proof'];keys=HASH_KEYS|SCALAR_KEYS|({'zero_request_sha256','known_gain_word'}if n else set())
            if not(type(p)is dict and set(p)==keys and all(_sha(p[k])for k in HASH_KEYS)
                and all(type(p[k])is int for k in SCALAR_KEYS)and p['cycle_serial']==3
                and p['keytone_request_write_ordinal']>0 and p['keytone_observed_write_count']>=p['keytone_request_write_ordinal']
                and p['device_tick']>=0 and 0<=p['kernel_clock']<=0xFFFFFFFF):return False
        z,f=(row['proof']for row in rows)
        if not(_sha(f['zero_request_sha256'])and f['zero_request_sha256']==digest(rows[0])
            and type(f['known_gain_word'])is int and f['known_gain_word']==0x44
            and all(z[k]==f[k]for k in ('cycle_serial','keytone_request_sha256','keytone_sleep_call_sha256','keytone_request_write_ordinal'))
            and z['device_tick']<f['device_tick'] and z['kernel_clock']<=f['kernel_clock']):return False
        # Hash-only historical views of retained data, never installed or rebased.
        prior=dict(source);prior.pop('captured_keytone_cycle_outputs');prior.pop('mcu_keytone_cycle_outputs')
        prior['authored_configuration_word']=0x1C;prior['partial_control_word']=dict(partial,representative=0x1C)
        if z['source_analog_history_sha256']!=digest(prior):return False
        before_ff=dict(source,authored_configuration_word=0,mcu_keytone_cycle_outputs=1,
            captured_keytone_cycle_outputs=rows[:1],partial_control_word=dict(partial,representative=0))
        return f['source_analog_history_sha256']==digest(before_ff)
    except (KeyError,TypeError,IndexError,ValueError):return False


def queue_proof(p):
    return (type(p)is dict and type(p.get('native_queue_protocol'))is str and p['native_queue_protocol']==TAG
        and type(p.get('native_register_queue'))is tuple and p['native_register_queue']==REG_QUEUE
        and all(type(v)is int for v in p['native_register_queue'])
        and type(p.get('native_am_queue'))is tuple and p['native_am_queue']==AM_QUEUE
        and all(type(v)is int for v in p['native_am_queue']))


def followup_queue_proof(p,image):
    a,n=ACCESSORY_WINDOW
    return (type(p)is dict and type(p.get('native_queue_protocol'))is str and p['native_queue_protocol']==TAG
        and type(p.get('native_register_queue'))is tuple and p['native_register_queue']==FOLLOWUP_QUEUE
        and all(type(v)is int for v in p['native_register_queue'])
        and type(p.get('native_am_queue'))is tuple and p['native_am_queue']==AM_QUEUE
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
