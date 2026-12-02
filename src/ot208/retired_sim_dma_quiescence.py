"""Read-only cleanup proof for the SIM startup and subsequent status polls."""
from copy import deepcopy
from hashlib import sha256
import json

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .sim_dma import MAX_NATIVE_COMMANDS

TAG = 'fully-retired-local-sim139-card-idle-v1'
STATUS_TAG = 'fully-retired-local-sim-status-card-idle-v1'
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
    guard(integer(n,COMMANDS,MAX_NATIVE_COMMANDS) and same(sim_dma,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,
        sequence_pending=False,configured=True,captured_configuration_writes=3*n,
        accepted_starts=n,active_transfer=None,next_deadline=None)),
        'the startup and later actual status transfers must be finished with no engine work')
    guard(same(dma,dict(global_status_address=STATUS_ADDRESS,global_status_access_width=4,
        accepted_dma_starts=n,known_quiet=False,global_status=None,global_status_reads=188,
        quiet_stop_pending=False,quiet_stop_writes=4,quiet_ack_writes=4)),
        'the retired reset owner must retain its actual start/quiet history and uncertainty')
    rows,writes=sim_dma.get('completed_transfers'),sim_dma.get('captured_writes')
    guard(type(rows) is list and len(rows) == n and type(writes) is list and len(writes) == 3*n,
        'every payload and three native programming stores must remain present')
    last=rows[-1]
    count=176 if n==COMMANDS else 22
    guard(same(last,dict(command_serial=n,transfer_kind='receive',control=0x40018,byte_count=count))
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
    guard(same(card,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False,
        powered=True,atr_events=2,deactivations=1,t0_commands=n,pending_kind=None,
        next_deadline=None,irq_asserted=False,wire_remaining=0))
        and card.get('rx') == [] and card.get('tx') == [],
        'the local card must have no pending response, wire byte or interrupt')
    backend=card.get('card')
    guard(same(backend,dict(inserted=True,transactions=n,resets=2,selected='0x6f3c',pending_data=0,tx_header=''))
        and backend.get('rx') == [], 'all local backend responses must already be consumed')
    request=card.get('dma_request');later=request.get('later_requests') if type(request) is dict else None
    guard(type(later) is list and len(later) == n-2, 'continuous native INS history is missing')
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
    recent=dma.get('recent')
    guard(type(recent) is list and len(recent) == 32, 'retained cumulative DMA ledger is missing')
    for serial,item in enumerate(recent,n-len(recent)+1):
        guard(same(item,dict(operation='external_sim_channel5_start',address=START,width=4,value=0x8000,
            command_serial=serial,native_request_sha256=rows[serial-1]['card_request_sha256'],
            native_configuration_writes=3*serial)), 'recent external-start continuity changed')
    return dict(tag=TAG if n==COMMANDS else STATUS_TAG,command_serial=n,dma_idle_sha256=digest(dma),sim_dma_sha256=digest(sim_dma),
        card_sha256=digest(card),last_transfer_sha256=digest(last),last_request_sha256=last['card_request_sha256'],
        completed_payload_transfers=n,native_cleaned_transfers=n,retained_start_word=0,
        pending_card_response_deadline=None)


def valid_source(source):
    n=source.get('command_serial') if type(source) is dict else None
    return (integer(n,COMMANDS,MAX_NATIVE_COMMANDS) and set(source) == SOURCE_KEYS
        and same(source,dict(tag=TAG if n==COMMANDS else STATUS_TAG,command_serial=n,
            completed_payload_transfers=n,native_cleaned_transfers=n,retained_start_word=0,
            pending_card_response_deadline=None))
        and all(sha(source.get(k)) for k in ('dma_idle_sha256','sim_dma_sha256','card_sha256',
            'last_transfer_sha256','last_request_sha256')))
