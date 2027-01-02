"""Read-only cleanup proof for the SIM startup and subsequent status polls."""
from copy import deepcopy
from hashlib import sha256
import json

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .sim_dma import MAX_NATIVE_COMMANDS

TAG = 'fully-retired-local-sim139-card-idle-v1'
STATUS_TAG = 'fully-retired-local-sim-status-card-idle-v1'
LEGACY_OFF_TAG = 'fully-retired-first-sim-get-response-before-deactivation-v1'
LEGACY_RESET_TAG = 'fully-retired-first-sim-get-response-before-second-atr-v1'
LEGACY_READY_TAG = 'fully-retired-first-sim-get-response-after-second-atr-v1'
COMMANDS = 139
STATUS_HEADER = 'a0f2000016'
STATUS_ADDRESS, STATUS_PC, FENCE_PC = 0x80030000, 0x40000E9A, 0x40000ED0
START, STOP_PC, ACK_PC = 0x80030518, 0x08187C48, 0x08187C4E
READ_DISTANCE = 27
SOURCE_KEYS = {'tag','command_serial','dma_idle_sha256','sim_dma_sha256','card_sha256',
    'last_transfer_sha256','last_request_sha256','completed_payload_transfers',
    'native_cleaned_transfers','retained_start_word','pending_card_response_deadline'}


def guard(ok, detail):
    if not ok:
        raise Trap('Unsupported OT208 fully retired SIM DMA fence: '+detail)


def integer(value, low=0, high=0xFFFFFFFFFFFFFFFF):
    return type(value) is int and low <= value <= high


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def startup_card_identity(card, tag):
    changing = {'powered', 'deactivations', 'pending_kind', 'next_deadline', 'irq_asserted'}
    stable = {key: value for key, value in card.items() if key not in changing}
    if tag == LEGACY_RESET_TAG:
        # The original controller event updates the reset receipt and ATR lanes.
        backend = stable.get('card')
        request = stable.get('dma_request')
        token = request.get('legacy_activation') if type(request) is dict else None
        guard(type(backend) is dict and type(token) is dict and {'rx', 'atr_events'} <= set(stable),
            'second ATR lost its actual reactivation and backend')
        stable['card'] = {key: value for key, value in backend.items() if key not in {'resets', 'selected'}}
        stable.pop('rx')
        stable.pop('atr_events')
        request = dict(request)
        request['legacy_activation'] = {key: value for key, value in token.items() if key not in {'phase', 'atr_tick'}}
        stable['dma_request'] = request
    return digest(stable)


def same(row, fields):
    return type(row) is dict and all(type(row.get(k)) is type(v) and row[k] == v for k,v in fields.items())


def sha(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def payload(value, count):
    if type(value) is not str or len(value) != 2*count:
        return False
    try:
        data=bytes.fromhex(value)
    except ValueError:
        return False
    return len(data) == count and data.hex() == value


def retired_engine_source(*, dma, sim_dma, card, device_tick):
    guard(integer(device_tick,1) and all(type(s) is dict for s in (dma,sim_dma,card)),
        'actual source metadata/clock must be available')
    n=sim_dma.get('accepted_starts')
    startup = integer(n, 2, 2)
    reset = startup and card.get('pending_kind') == 'reset'
    ready = startup and card.get('pending_kind') is None
    transitioning = startup and not ready
    guard((startup or integer(n,COMMANDS,MAX_NATIVE_COMMANDS)) and same(sim_dma,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        sequence_pending=False,configured=True,captured_configuration_writes=3*n,
        accepted_starts=n,active_transfer=None,next_deadline=None)),
        'the startup and later actual status transfers must be finished with no engine work')
    guard(same(dma,dict(global_status_address=STATUS_ADDRESS,global_status_access_width=4,
        accepted_dma_starts=n,known_quiet=False,global_status=None,
        quiet_stop_pending=False,quiet_stop_writes=4,quiet_ack_writes=4))
        and integer(dma.get('global_status_reads'), 1 if startup else 188, 0xFFFFFFFF if startup else 188),
        'the retired reset owner must retain its actual start/quiet history and uncertainty')
    rows,writes=sim_dma.get('completed_transfers'),sim_dma.get('captured_writes')
    guard(type(rows) is list and len(rows) == n and type(writes) is list and len(writes) == 3*n,
        'every payload and three native programming stores must remain present')
    last=rows[-1]
    count=176 if n==COMMANDS else 22
    guard(same(last,dict(transfer_kind='receive',control=0x40018,byte_count=count))
        and (same(last, dict(legacy_reset_stop_pc=STOP_PC, legacy_reset_ack_pc=ACK_PC)) if startup
            else same(last, dict(command_serial=n)))
        and 'next_command_setup' not in last
        and same(sim_dma.get('registers'),{'0x80030518':0,'0x80030514':0x40018,
            '0x80030510':count,'0x8003052c':last.get('destination_address')}),
        'the final received payload must retain its actual native STOP0 and exact descriptor')
    previous_completion=0
    for index,row in enumerate(rows):
        serial=index+1
        guard(same(row,dict(address=START,width=4,value=0x8000,pc=0x080DC5E2,
            stop_pc=STOP_PC,ack_pc=ACK_PC)) and (serial<3 or same(row,dict(command_serial=serial)))
            and integer(row.get('start_tick'),previous_completion)
            and integer(row.get('completion_tick'),row['start_tick']+1,device_tick)
            and integer(row.get('byte_count'),1,255)
            and integer(row.get('frame_sp'),1,0xFFFFF)
            and type(row.get('control')) is int and row['control'] in (0x14,0x40018)
            and payload(row.get('payload'),row['byte_count']) and sha(row.get('card_request_sha256')),
            'a transfer lost its real START/completion/STOP/ACK, byte geometry or request identity')
        previous_completion=row['completion_tick']
        receive=row['control'] == 0x40018
        address=row.get('destination_address') if receive else row.get('source_address')
        guard(integer(address,1,0xFFFFF) and address+row['byte_count'] <= 0x100000
            and same(writes[3*index],dict(address=0x8003052C,width=4,value=address,
                pc=0x080DC24C if receive else 0x080DC22A))
            and same(writes[3*index+1],dict(address=0x80030514,width=4,value=row['control'],pc=0x080DC3BC))
            and same(writes[3*index+2],dict(address=0x80030510,width=4,value=row['byte_count'],pc=0x080DC3C0)),
            'native source/destination/control/count programming changed')
        if 2 <= serial < n:
            setup=row.get('next_command_setup');before=dict(row);before.pop('next_command_setup',None)
            guard(same(setup,dict(command_serial=serial+1,previous_transfer_sha256=digest(before),
                setup_stop_pc=STOP_PC,setup_ack_pc=ACK_PC,configure_stop_pc=STOP_PC,
                configure_ack_pc=ACK_PC,run_stop_pc=STOP_PC,run_ack_pc=ACK_PC))
                and setup.get('run_request_sha256') == rows[index+1]['card_request_sha256'],
                'a later command lost its continuous previous-transfer/setup/run cleanup join')
    deadline = card.get('next_deadline')
    guard(same(card,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False,
        powered=not reset,atr_events=1 if transitioning else 2,deactivations=0 if transitioning and not reset else 1,t0_commands=n,
        pending_kind=('reset' if reset else 'off') if transitioning else None,irq_asserted=False,wire_remaining=0))
        and (integer(deadline, device_tick+1) if transitioning else deadline is None)
        and card.get('rx') == [] and card.get('tx') == [],
        'the local card must have no pending response, wire byte or interrupt outside the observed deactivation wait')
    backend=card.get('card')
    selected = '0x3f00' if ready else '0x7f20' if transitioning else '0x6f3c'
    guard(same(backend,dict(inserted=True,transactions=n,resets=1 if transitioning else 2,
        selected=selected,pending_data=0,tx_header=''))
        and backend.get('rx') == [], 'all local backend responses must already be consumed')
    request=card.get('dma_request');later=request.get('later_requests') if type(request) is dict else None
    guard(type(request) is dict and (later is None if startup else type(later) is list and len(later) == n-2),
        'continuous native INS history is missing')
    first=dict(request)
    for key in ('receive_request','legacy_activation','later_requests'):
        first.pop(key,None)
    first.update(phase='awaiting-payload',transferred_payload=None)
    second=deepcopy(request.get('receive_request'))
    guard(same(rows[0],dict(frame_sp=0x245CC,source_address=0x2476D,byte_count=2,control=0x14,payload='7f20'))
        and same(request,dict(phase='payload-transferred',transferred_payload='7f20'))
        and digest(first) == rows[0]['card_request_sha256']
        and same(rows[1],dict(frame_sp=0x245CC,transfer_kind='receive',destination_address=0x247A8,
            byte_count=22,control=0x40018))
        and same(second,dict(phase='data-transferred',transferred_bytes=22))
        and second.get('transferred_payload') == rows[1]['payload'],
        'the first actual SELECT and GET RESPONSE histories changed')
    # Detached hash-only views recover each *recorded* pre-transfer digest;
    # stored requests, elapsed time and payload histories are never rewritten.
    second.update(phase='awaiting-start',transferred_bytes=0,transferred_payload='',native_dma_start_tick=None)
    guard(digest(second) == rows[1]['card_request_sha256'], 'original receive INS digest changed')
    recent=dma.get('recent')
    if startup:
        start = dict(operation='external_sim_channel5_start', address=START, width=4, value=0x8000)
        guard(type(recent) is list and recent[-2:] == [start, start]
            and same(card, dict(data_reads=26 if ready else 24, data_writes=10))
            and same(card.get('registers'), {'0x80140000': int(reset or ready),
                '0x80140024': int(reset or ready), '0x80140064': 0}),
            'original completed SELECT/GET RESPONSE must retain its native power transition')
        if reset or ready:
            token = request.get('legacy_activation')
            guard(same(token, dict(phase='atr-published' if ready else 'issued', board_store=True, global_store=True, next_pc=None))
                and integer(token.get('post_tick'), 1, device_tick)
                and (integer(token.get('atr_tick'), token['post_tick']+1, device_tick) if ready else token.get('atr_tick') is None)
                and same(token.get('source_dma_history'), dict(accepted_starts=2, completed_transfers=rows)),
                'the second ATR must follow the actual native reactivation and cleaned receive')
        else:
            guard('legacy_activation' not in request, 'unexpected activation before deactivation')
    else:
        _validate_retired_commands(rows, later, recent)
    if startup:
        tag = LEGACY_READY_TAG if ready else LEGACY_RESET_TAG if reset else LEGACY_OFF_TAG
    else:
        tag = TAG if n == COMMANDS else STATUS_TAG
    source = dict(tag=tag,
        command_serial=n,dma_idle_sha256=digest(dma),sim_dma_sha256=digest(sim_dma),
        card_sha256=digest(card),last_transfer_sha256=digest(last),last_request_sha256=last['card_request_sha256'],
        completed_payload_transfers=n,native_cleaned_transfers=n,retained_start_word=0,
        pending_card_response_deadline=deadline)
    if transitioning:
        source['legacy_card_stable_sha256'] = startup_card_identity(card, tag)
    return source


def _validate_retired_commands(rows, later, recent):
    n = len(rows)
    for index,token in enumerate(later):
        row=rows[index+2]
        guard(type(token) is dict, 'a native INS token is not a mapping')
        before=dict(token)
        if row['control'] == 0x40018:
            guard(same(token,dict(phase='data-transferred',transferred_bytes=row['byte_count']))
                and token.get('transferred_payload') == row['payload'], 'received bytes lost their actual native token')
            before.update(phase='awaiting-start',transferred_bytes=0,transferred_payload='',native_dma_start_tick=None)
        else:
            guard(same(token,dict(phase='payload-transferred'))
                and token.get('source_payload') == row['payload'] == token.get('transferred_payload'),
                'sent bytes lost their actual native token')
            before.update(phase='awaiting-payload',transferred_payload=None)
        guard(same(token,dict(command_serial=index+3,data_length=row['byte_count'],frame_sp=row['frame_sp']+8))
            and digest(before) == row['card_request_sha256'], 'native INS/header/caller/start digest changed')
    guard(same(later[COMMANDS-3],dict(command_serial=COMMANDS,header='a0b20504b0',
        data_length=176,phase='data-transferred')),
        'the startup scan must have actually consumed its final SMS record')
    for token,row in zip(later[COMMANDS-2:], rows[COMMANDS:]):
        guard(same(token,dict(header=STATUS_HEADER,value=0xF2,data_length=22,phase='data-transferred'))
            and same(row,dict(transfer_kind='receive',control=0x40018,byte_count=22))
            and token.get('planned_response') == row['payload'],
            'later fully cleaned transfers must belong to actual native STATUS work')
    guard(type(recent) is list and len(recent) == 32, 'retained cumulative DMA ledger is missing')
    for serial,item in enumerate(recent,n-len(recent)+1):
        guard(same(item,dict(operation='external_sim_channel5_start',address=START,width=4,value=0x8000,
            command_serial=serial,native_request_sha256=rows[serial-1]['card_request_sha256'],
            native_configuration_writes=3*serial)), 'recent external-start continuity changed')


def valid_source(source):
    n=source.get('command_serial') if type(source) is dict else None
    startup = integer(n, 2, 2)
    transitioning = startup and source.get('tag') in (LEGACY_OFF_TAG, LEGACY_RESET_TAG)
    keys = SOURCE_KEYS | {'legacy_card_stable_sha256'} if transitioning else SOURCE_KEYS
    tags = (LEGACY_OFF_TAG, LEGACY_RESET_TAG, LEGACY_READY_TAG) if startup else (TAG if n == COMMANDS else STATUS_TAG,)
    return ((startup or integer(n,COMMANDS,MAX_NATIVE_COMMANDS)) and set(source) == keys
        and source['tag'] in tags
        and same(source,dict(command_serial=n,completed_payload_transfers=n,native_cleaned_transfers=n,retained_start_word=0))
        and (integer(source['pending_card_response_deadline'],1) and sha(source['legacy_card_stable_sha256']) if transitioning
            else source['pending_card_response_deadline'] is None)
        and all(sha(source.get(k)) for k in ('dma_idle_sha256','sim_dma_sha256','card_sha256',
            'last_transfer_sha256','last_request_sha256')))
