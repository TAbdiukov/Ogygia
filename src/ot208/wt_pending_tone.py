"""Passive native AM_ToneOn queue receipts alongside a fresh WT stop.

The independent tone receives no status, notification or completion here.
Only its already queued CPU callback and actual ordinary-memory stores are
observed. The WT request keeps its separate seven-event input budget.
"""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .virtual_wt_stop_service import _digest

TAG='native-pending-am-tone-on-v1'
AM,PRODUCER,CONSUMER=0x45BAC,0x45BB4,0x45BB8
CALLBACK=0x08184E05
DEQUEUE,DEQUEUE_RETURN,STATE_STORE,STATE_RETURN=0x080D977A,0x080D977C,0x08184E58,0x08184E5A
CALLBACK_RETURN=0x080D977F  # Thumb LR after the BLX R1 at DEQUEUE_RETURN.
WINDOWS=((0x0817CB20,0x70),(0x0818466C,0x3C),(0x08184E04,0x58),
    (0x080D9740,0x40),(0x080D9F48,0x50))


def guard(ok,detail):
    if not ok:raise Trap('Unsupported OT208 WT/pending native tone: '+detail)


def code(owner,live=True):
    result=[]
    for address,size in WINDOWS:
        data=owner._image[address-0x08000000:address-0x08000000+size]
        guard(len(data)==size and (not live or owner._ordinary(address,size)==data),'native tone/queue code changed')
        result.append(sha256(data).hexdigest())
    return result


def pending(am):
    return (type(am)is bytes and len(am)==80
        and struct.unpack_from('<4I',am)==(0x10,0,
            (struct.unpack_from('<I',am,12)[0]+1)&0xFFFFFFFF,struct.unpack_from('<I',am,12)[0]))


def admission(owner,am,flags,dequeue):
    producer,consumer=struct.unpack_from('<2I',am,8)
    if producer==consumer:return None
    guard(pending(am) and flags==bytes.fromhex('0001000000000000')
        and am[16+8*(consumer&7):24+8*(consumer&7)]==struct.pack('<2I',CALLBACK,0)
        and type(dequeue)is dict and dequeue.get('producer')==consumer
        and dequeue.get('consumer_after')==consumer and dequeue.get('callback')==0x08184AF9
        and dequeue.get('argument')==0x20040 and dequeue.get('commit_pc')==DEQUEUE_RETURN,
        'pending queue does not retain exactly one native ToneOn after the consumed playback')
    program=owner._programming()
    guard(type(program.get('med'))is dict and type(program['med'].get('shared_configuration_word'))is int
        and program['med']['shared_configuration_word']==0x93C,
        'pending native tone lacks its actual mute/ramp configuration')
    return dict(tag=TAG,am_before_hex=am.hex(),flags_before_hex=flags.hex(),
        callback=CALLBACK,argument=0,producer=producer,consumer_before=consumer,
        playback_dequeue_sha256=_digest(dequeue),configuration_word=0x93C,native_code_sha256=code(owner))


def seal(owner):
    if not pending(owner._am_before):return
    proof=owner._pre.get('pending_tone_on')
    if proof is not None:
        validate(owner);return
    row=admission(owner,owner._am_before,owner._ordinary(0x45B74,8),
        owner._programming().get('captured_am_dequeue'))
    row['programming_parent_sha256']=owner._pre['parents']['programming']
    row['evidence_sha256']=_digest(row)
    owner._pre['pending_tone_on']=dict(admission=row,consumer_store=None,consumer_commit=None,
        state_store=None,state_commit=None)


def proof(owner):
    return owner._pre.get('pending_tone_on')if type(owner._pre)is dict else None


def validate(owner):
    row=proof(owner)
    if not pending(owner._am_before):
        guard(row is None and (owner._request is None or 'pending_tone_on_admission_sha256'not in owner._request),
            'an ordinary drained queue imported or lost pending-tone history');return
    guard(type(row)is dict and set(row)=={'admission','consumer_store','consumer_commit','state_store','state_commit'},
        'pending ToneOn lost its independently observed receipt')
    a=row['admission'];consumer=struct.unpack_from('<I',owner._am_before,12)[0];cursor=owner._am_cursor
    expected=dict(tag=TAG,am_before_hex=owner._am_before.hex(),flags_before_hex='0001000000000000',
        callback=CALLBACK,argument=0,producer=cursor,consumer_before=consumer,
        playback_dequeue_sha256=_digest(owner._programming().get('captured_am_dequeue')),
        configuration_word=0x93C,native_code_sha256=code(owner,False),
        programming_parent_sha256=owner._pre['parents']['programming'])
    expected['evidence_sha256']=_digest(expected)
    guard(type(a)is dict and a==expected and all(type(a[k])is type(v)for k,v in expected.items())
        and all(type(v)is int for v in (cursor,consumer)) and cursor==(consumer+1)&0xFFFFFFFF,
        'pending ToneOn admission/source or sealed queue baseline changed')
    if owner._request is not None:
        guard(owner._request.get('pending_tone_on_admission_sha256')==_digest(a),
            'fresh WT request lost its separate tone admission join')
    previous=owner._pre['device_tick']
    stages=(
        ('consumer_store',CONSUMER,4,cursor,DEQUEUE),
        ('consumer_commit',CONSUMER,4,cursor,DEQUEUE_RETURN),
        ('state_store',AM,2,0x12,STATE_STORE),('state_commit',AM,2,0x12,STATE_RETURN))
    for index,(key,address,width,value,pc) in enumerate(stages):
        item=row[key]
        if item is None:
            guard(all(row[later[0]]is None for later in stages[index+1:]),
                'native tone receipts were reordered or partially removed');break
        guard(type(item)is dict and set(item)=={'address','width','value','pc','sp','device_tick','admission_sha256'}
            and all(type(item.get(k))is int and item[k]==v for k,v in
                dict(address=address,width=width,value=value,pc=pc).items())
            and type(item.get('sp'))is int and 0<=item['sp']<=0xFFFFFFFF and not item['sp']&3
            and type(item.get('device_tick'))is int and item['device_tick']>=previous
            and item.get('admission_sha256')==_digest(a),'native tone store/commit evidence changed')
        previous=item['device_tick']
    if owner._request is not None and owner._invalid is None:
        if row['consumer_store']is None:
            guard(owner._u32(CONSUMER)==consumer,'native tone consumer advanced without its observed store')
        elif row['consumer_commit']is None:
            guard(owner._regs(15)==DEQUEUE_RETURN,'native tone dequeue commit was dropped after its real return')
        if row['state_store']is not None and row['state_commit']is None:
            guard(owner._regs(15)==STATE_RETURN,'native tone state commit was dropped after its real return')
    if owner._native_state2 or owner._shutdown_dequeue is not None:
        guard(row['state_commit']is not None,'completed MIDI shutdown lost the preceding native ToneOn callback')


def _record(owner,key,address,width,value,pc,sp):
    p=proof(owner);guard(p[key]is None,'native tone receipt replayed')
    p[key]=dict(address=address,width=width,value=value,pc=pc,sp=sp,
        device_tick=owner._tick(),admission_sha256=_digest(p['admission']))


def observe_store(owner,address,width,value,pc,sp):
    p=proof(owner)
    if p is None or owner._invalid is not None:return False
    if (address,pc)not in((CONSUMER,DEQUEUE),(AM,STATE_STORE)):return False
    if address==CONSUMER and p['consumer_store']is not None:return False
    validate(owner);code(owner)
    guard(all(type(v)is int for v in(address,width,value,pc,sp))
        and owner._regs(15)==pc and owner._regs(13)==sp and owner._request is not None,
        'native tone store operands disagree with actual CPU')
    if address==CONSUMER:
        guard(width==4 and value==owner._am_cursor and owner._u32(CONSUMER)==p['admission']['consumer_before']
            and owner._u32(PRODUCER)in(owner._am_cursor,(owner._am_cursor+1)&0xFFFFFFFF)
            and owner._regs(0)==0 and owner._regs(1)==CALLBACK and owner._regs(4)==AM,
            'only the actual independently queued ToneOn dequeue is observed')
        _record(owner,'consumer_store',address,width,value,pc,sp)
    else:
        guard(width==2 and value==0x12 and owner._u16(AM)==0x10 and p['consumer_commit']is not None
            and owner._regs(0)==0x12 and owner._regs(1)==2 and owner._regs(4)==AM
            and owner._ordinary(sp+16,8)==struct.pack('<2I',AM,CALLBACK_RETURN),
            'native ToneOn state change lacks its real dequeued callback/caller')
        _record(owner,'state_store',address,width,value,pc,sp)
    return True


def observe_instruction(owner,pc):
    p=proof(owner)
    if p is None:return False
    if pc==DEQUEUE_RETURN and p['consumer_store']is not None and p['consumer_commit']is None:
        validate(owner)
        guard(owner._u32(CONSUMER)==owner._am_cursor and owner._regs(0)==0
            and owner._regs(1)==CALLBACK,'actual ToneOn dequeue did not commit')
        _record(owner,'consumer_commit',CONSUMER,4,owner._am_cursor,pc,owner._regs(13));return True
    if pc==STATE_RETURN and p['state_store']is not None:
        validate(owner)
        guard(owner._u16(AM)==0x12,'native ToneOn state store did not commit')
        if p['state_commit']is None:_record(owner,'state_commit',AM,2,0x12,pc,owner._regs(13))
        else:guard(owner._tick()==p['state_commit']['device_tick'],'later duplicate ToneOn return')
        return True
    return False


def consumer_allowed(owner,value):
    p=proof(owner)
    return (value==owner._am_cursor or p is not None and p['consumer_store']is None
        and value==p['admission']['consumer_before'])


def snapshot(owner, *, copy_record=deepcopy):
    row=proof(owner)
    return copy_record(row) if row is not None else None
