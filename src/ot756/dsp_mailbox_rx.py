"""Two known A8 replies, isolated from generic mailbox transport.

Replies are explicit virtual policy for exact published 027C/FF06 commands.
No application callback, guest flag, parser, task or software-ring write is
supplied. Unknown commands, including013A, do not acquire a response here.
"""
from .time_grid import frames_since, ticks_for_frame
from collections import deque

HEADER,WINDOW,CONTROL=0x06003800,0x06003804,0x06004000
RX_PACKET,RX_CONTROL=(0x02A8,0x0006),0x0201
REQUEST_KEYS={'publication','header','control','packet','command_index',
              'published_ticks','published_epoch','format'}
HANDLER_KEYS=('tcb','stack_base','interrupted_sp','frame_number','frame_count','first_ticks','first_epoch')
TRIGGER_KEYS={'generation','ticks','epoch','arm_ticks','arm_epoch','instruction_entries',
              'publication_sequence','sequence','selector','registration','callback','publication'}
EVENT_KEYS={'generation','due_frame','due_ticks','observed_ticks','observed_epoch'}
OWNER_KEYS=set(HANDLER_KEYS)|{'generation','header','output','sequence','header_reads','control_reads','ack_ticks','ack_epoch'}
HISTORY_KEYS=set(HANDLER_KEYS)|{'generation','trigger_ticks','trigger_epoch','ack_ticks','ack_epoch',
               'retired_ticks','retired_epoch','header','output','sequence','packet','hardware_header'}
RECEIPT_KEYS={'format','generation','operation','address','width','value','ticks','epoch','instruction_entries'}
LEGACY_RECEIPT_KEYS={'generation','pc','post','sp','lr','stack_base','address','value','register',
                     'index','instruction_entries','ticks','epoch'}


def integer(value,low=0,high=0xFFFFFFFFFFFFFFFF):
    return type(value) is int and low<=value<=high


def request_from_publication(record,*,publication=None,format=None):
    """Return one uniquely recognized request, without changing either owner.

    A malformed command stream or unknown semantics simply has no known reply.
    Invalid publication/proof scalar types remain an archive/host error.
    """
    if type(record) is not dict:raise ValueError('Invalid A8 publication snapshot')
    publication=record.get('publication') if publication is None else publication
    format=record.get('format') if format is None else format
    if (not integer(publication,1) or type(format) is not str or format not in ('bus-v4','legacy-v3')
            or 'publication' in record and (not integer(record['publication'],1) or record['publication']!=publication)
            or 'format' in record and (type(record['format']) is not str or record['format']!=format)
            or any(not integer(record.get(k),high=0xFFFF) for k in ('header','control'))
            or any(not integer(record.get(k)) for k in ('published_ticks','published_epoch'))
            or record['published_epoch']>record['published_ticks']
            or type(record.get('packet')) is not tuple or not 1<=len(record['packet'])<=127
            or any(not integer(v,high=0xFFFF) for v in record['packet'])):
        raise ValueError('Invalid A8 publication snapshot scalars')
    packet=record['packet'];cursor=commands=0;matches=[]
    while cursor<len(packet):
        count=packet[cursor]>>8
        if not count or cursor+count>len(packet):return None
        if packet[cursor:cursor+count]==(0x027C,0xFF06):matches.append(cursor)
        cursor+=count;commands+=1
    if (len(matches)!=1 or record['header']>>8!=len(packet)
            or record['control']&0xFF00!=0x100 or record['control']&0xFF!=commands):return None
    return dict(publication=publication,header=record['header'],control=record['control'],
                packet=tuple(v for v in packet),command_index=matches[0],
                published_ticks=record['published_ticks'],published_epoch=record['published_epoch'],format=format)


class RxMixin:
    """Uses the mailbox's nine RX fields plus its two retained request proofs."""

    def _rx_requests_proof(self):
        requests=self.rx_requests
        if type(requests) is not tuple or len(requests)>2:raise ValueError('Invalid bounded A8 request proofs')
        previous=None;ticks,epoch=self._time()
        for proof in requests:
            if (type(proof) is not dict or set(proof)!=REQUEST_KEYS
                    or not integer(proof.get('command_index'),high=126) or request_from_publication(proof)!=proof):
                raise ValueError('Invalid immutable A8 request proof')
            if (proof['publication']>self.published or proof['published_ticks']>ticks or proof['published_epoch']>epoch
                    or previous is not None and (
                    proof['publication']<=previous['publication']
                    or proof['published_ticks']<previous['published_ticks']
                    or proof['published_epoch']<previous['published_epoch'])):
                raise ValueError('Invalid A8 publication proof chronology')
            # Rejoin retained publications, but never require an aged TX deque
            # entry or reopen its expired caller/software buffer.
            first=self.published-len(self.history)+1
            for index,row in enumerate(self.history,first):
                identity=row.get('publication',index)
                if identity==proof['publication']:
                    if request_from_publication(row,publication=identity,format=proof['format'])!=proof:
                        raise ValueError('A8 proof differs from retained publication')
            previous=proof

    def _rx_request(self,generation=None):
        self._rx_requests_proof()
        generation=self.rx_generation if generation is None else generation
        if not integer(generation,1,len(self.rx_requests)):self._fail('known A8 request proof required')
        return self.rx_requests[generation-1]

    def _observe_rx_epoch(self):
        if getattr(self.machine.profile,'virtual_dsp_mailbox',False) is not True or self.rx_serviced==2:return
        self._attachment();self._structure()
        c=self._clock()
        if c.arm is None:return
        ticks,epoch=self._time()
        if self.rx_generation==self.rx_serviced:
            generation=self.rx_serviced+1
            if generation>len(self.rx_requests):return
            p=self._rx_request(generation);sequence=((p['header']&255)+1)&255
            if ticks<p['published_ticks'] or epoch<p['published_epoch']:self._fail('A8 request precedes its publication')
            self.rx_trigger=dict(generation=generation,ticks=ticks,epoch=epoch,
                arm_ticks=c.arm['ticks'],arm_epoch=c.arm['epoch'],instruction_entries=self.machine.instruction_entries,
                publication_sequence=sequence,sequence=sequence,selector=6,registration=0,callback=0,
                publication=p['publication'])
            self.rx_generation=generation;self.rx_phase='armed';self.rx_cursor=0;self.rx_receipt=None
            self._trace('virtual_a8_response_armed',generation=generation)
            return
        if self.rx_phase!='armed':return
        t=self.rx_trigger
        if ticks<=t['ticks'] or epoch<=t['epoch']:return
        due=t['ticks']+1
        self.rx_event=dict(generation=self.rx_generation,due_frame=frames_since(c,due,t['arm_ticks']),
                           due_ticks=due,observed_ticks=ticks,observed_epoch=epoch)
        self.rx_phase='due';self._trace('virtual_a8_response_due',generation=self.rx_generation)

    def _rx_event_proof(self,event=None):
        self._attachment();self._structure()
        event=self.rx_event if event is None else event
        if type(event) is not dict or event!=self.rx_event:self._fail('exact independent A8 event required')
        return True

    def _rx_first_proof(self):
        self._rx_event_proof()
        if self.rx_phase!='due' or self.rx_owner is not None:self._fail('unconsumed A8 event required')
        return True

    def _rx_selected(self):
        s=self.machine.board.source0_timer
        return (s.kind=='mailbox-rx' and s.phase in ('ack-pending','ack-ready')
                and s.rx_generation==self.rx_generation and type(self.rx_event) is dict
                and s.event==self.rx_event)

    def _rx_service(self,address=None):
        self._lease(address)
        if not self._rx_selected():self._fail('selected A8 receive owner required')
        s=self.machine.board.source0_timer;c=self._clock()
        s._structure();s._code();s._event();s._handler(c)
        return s,c

    def _rx_owner_plan(self,s):
        if self.rx_owner is not None:return self.rx_owner
        if type(s.handler) is not dict or any(not integer(s.handler.get(k)) for k in HANDLER_KEYS):
            self._fail('actual Source0 receive handler required')
        owner={k:s.handler[k] for k in HANDLER_KEYS}
        owner.update(generation=self.rx_generation,header=0,output=0,sequence=self.rx_trigger['sequence'],
                     header_reads=0,control_reads=0,ack_ticks=0,ack_epoch=0)
        return owner

    def _rx_receipt_plan(self,address,value,operation):
        ticks,epoch=self._time()
        return dict(format='bus-v4',generation=self.rx_generation,operation=operation,
            address=address,width=2,value=value,ticks=ticks,epoch=epoch,instruction_entries=self.machine.instruction_entries)

    def _read_rx(self,address,width):
        self._guard(address,width);self._structure();s,c=self._rx_service()
        if self.rx_phase=='acknowledged' and address==CONTROL:return 1
        if self.rx_phase not in ('due','receiving','copied'):self._fail('A8 receive was already acknowledged')
        if address==CONTROL:value=RX_CONTROL
        elif address==HEADER:value=0x200|self.rx_trigger['sequence']
        elif address in (WINDOW,WINDOW+4):value=RX_PACKET[(address-WINDOW)//4]
        else:self._fail('outside the known two-word A8 payload')
        owner=self._rx_owner_plan(s);receipt=self._rx_receipt_plan(address,value,'read')
        self.rx_owner=owner
        if address==CONTROL:owner['control_reads']=min(2,owner['control_reads']+1)
        elif address==HEADER:owner['header_reads']=min(2,owner['header_reads']+1)
        else:self.rx_cursor|=1<<((address-WINDOW)//4)
        self.rx_phase='copied' if self.rx_cursor==3 else 'receiving'
        self.rx_receipt=receipt
        return value

    def _write_rx(self,address,width,value):
        self._guard(address,width,write=True,value=value);self._structure();s,c=self._rx_service(address)
        if address!=CONTROL or value!=1 or self.rx_phase not in ('due','receiving','copied'):
            self._fail('known pending RX CONTROL acknowledgement required')
        owner=self._rx_owner_plan(s)
        other=s._rx_control_ack_proof(self.rx_generation,self.rx_event)
        receipt=self._rx_receipt_plan(address,value,'write')
        # Only scalar publication/actual device-owner proofs precede effects.
        owner['ack_ticks']=receipt['ticks'];owner['ack_epoch']=receipt['epoch'];self.rx_owner=owner
        self.rx_phase='acknowledged';self.rx_receipt=receipt
        s._set_rx_cause_after_ack(other)
        self._trace('a8_rx_control_ack',generation=self.rx_generation)

    def _rx_copied_proof(self,generation):
        """Historical API name: now a scalar real hardware-ACK receipt."""
        self._attachment();self._structure()
        r=self.rx_receipt
        if (type(generation) is not int or generation!=self.rx_generation or self.rx_phase!='acknowledged'
                or self.rx_owner is None or type(r) is not dict or r.get('format')!='bus-v4'
                or (r.get('operation'),r.get('address'),r.get('value'))!=('write',CONTROL,1)):
            self._fail('actual A8 hardware ACK required before final poll')
        return True

    def acknowledge_rx(self,generation):
        self._rx_event_proof();self._rx_copied_proof(generation)
        s=self.machine.board.source0_timer
        if s._ack_rx_proof(generation,self.rx_event) is not True:self._fail('unowned final A8 poll')
        ticks,epoch=self._time();o=self.rx_owner;t=self.rx_trigger
        record={k:o[k] for k in HANDLER_KEYS}
        record.update(generation=generation,trigger_ticks=t['ticks'],trigger_epoch=t['epoch'],
            ack_ticks=o['ack_ticks'],ack_epoch=o['ack_epoch'],retired_ticks=ticks,retired_epoch=epoch,
            header=0,output=0,sequence=o['sequence'],packet=RX_PACKET,hardware_header=0x200|o['sequence'],
            publication=t['publication'])
        self.rx_history.append(record);self.rx_serviced=generation;self.rx_phase='retired'
        self.rx_event=self.rx_trigger=self.rx_owner=None

    def _rx_tail_receipt(self,receipt,service):
        self._attachment();self._structure()
        if type(receipt) is not dict or type(service) is not dict:return False
        generation=receipt.get('generation')
        if receipt.get('kind')!='mailbox-rx' or not integer(generation,1,2):return False
        active=self.rx_owner is not None and self.rx_owner['generation']==generation
        owner=self.rx_owner if active else next(
            (row for row in self.rx_history if row['generation']==generation),None)
        if (owner is None or service.get('kind')!='mailbox-rx'
                or any(type(service.get(k)) is not int or service[k]!=owner[k]
                       for k in ('generation','tcb','frame_count','frame_number'))
                or any(not integer(receipt.get(k)) for k in ('pc','sp','lr','register','value','ticks','epoch'))
                or receipt['lr']>0xFFFFFFFF or receipt['ticks']<owner['ack_ticks']
                or receipt['epoch']<owner['ack_epoch']):return False
        source=self.machine.board.source0_timer
        limit=(source.last_ticks,source.last_epoch) if active else (owner['retired_ticks'],owner['retired_epoch'])
        if (any(not integer(value) for value in limit)
                or receipt['ticks']>limit[0] or receipt['epoch']>limit[1]):return False
        frame=self._tail_service(service)
        if frame is None:return False
        if receipt['pc']==0x16DE2:
            return (receipt['sp'],receipt['register'],receipt['value'])==(
                source._frame_sp(0x3C2C8,frame),0,owner['frame_number']//1326)
        return (receipt['pc'],receipt['sp'],receipt['register'])==(
            0x16BEE,source._frame_sp(0x3C2E8,frame),0) and receipt['value']==(2 if active else 0x8000)

    def _rx_tail(self,pc,sp):
        # This is the active Source0 counter/POLL ABI, not admission to the
        # generic mailbox bank. Its genuine IRQ owner and final poll stay strict.
        if not self._rx_selected() or self.rx_phase!='acknowledged':return False
        s=self.machine.board.source0_timer
        canonical={0x16DE2:0x3C2C8,0x16BEE:0x3C2E8}.get(pc)
        if canonical is None or type(sp) is not int or sp!=s._frame_sp(canonical):return False
        self._rx_copied_proof(self.rx_generation)
        c=self._clock()
        s._structure();s._code();s._event();s._handler(c);s._context(pc,canonical)
        if s.inputs['header']!=3:return False
        service=dict(kind='mailbox-rx',generation=self.rx_generation,
                     **{k:s.handler[k] for k in ('tcb','frame_count','frame_number')})
        if pc==0x16BEE:
            return s.inputs['last30'] and self._rx_tail_receipt(s.receipt,service)
        return not s.inputs['last30']

    def _rx_structure(self):
        """Pure scalar grammar; no Source0 validation or retired RAM reads."""
        self._rx_requests_proof()
        phases=('idle','armed','due','receiving','copied','acknowledged','retired')
        if (not integer(self.rx_generation,high=2) or not integer(self.rx_serviced,high=self.rx_generation)
                or self.rx_generation-self.rx_serviced>1 or self.rx_generation>len(self.rx_requests)
                or type(self.rx_phase) is not str or self.rx_phase not in phases
                or type(self.rx_history) is not deque or self.rx_history.maxlen!=32
                or len(self.rx_history)!=self.rx_serviced or not integer(self.rx_cursor,high=3)
                or (self.rx_phase=='idle')!=(self.rx_generation==0)
                or (self.rx_phase=='retired')!=(self.rx_generation>0 and self.rx_serviced==self.rx_generation)
                or (self.rx_trigger is not None)!=(self.rx_generation>self.rx_serviced)
                or (self.rx_event is not None)!=(self.rx_phase in ('due','receiving','copied','acknowledged'))
                or (self.rx_owner is not None)!=(self.rx_phase in ('receiving','copied','acknowledged'))
                or self.rx_phase in ('idle','armed','due') and (self.rx_cursor or self.rx_receipt is not None)
                or self.rx_phase=='receiving' and self.rx_cursor==3
                or self.rx_phase=='copied' and self.rx_cursor!=3):
            raise ValueError('Invalid independent A8 lifecycle')
        if not self.rx_generation:return
        c=self.machine.board.frame_clock;ticks,epoch=self._time()
        p=self.rx_requests[self.rx_generation-1];wire=((p['header']&255)+1)&255
        if self.rx_trigger is not None:
            t=self.rx_trigger
            if (type(t) is not dict or set(t)!=TRIGGER_KEYS or any(not integer(v) for v in t.values())
                    or (t['generation'],t['publication'],t['publication_sequence'],t['sequence'],t['selector'],t['registration'],t['callback'])
                       !=(self.rx_generation,p['publication'],wire,wire,6,0,0)
                    or c.arm is None or (t['arm_ticks'],t['arm_epoch'])!=(c.arm['ticks'],c.arm['epoch'])
                    or t['arm_ticks']>t['ticks'] or t['arm_epoch']>t['epoch']
                    or not p['published_ticks']<=t['ticks']<=ticks or not p['published_epoch']<=t['epoch']<=epoch
                    or t['epoch']>t['ticks'] or t['instruction_entries']>self.machine.instruction_entries):
                raise ValueError('Invalid publication-owned A8 trigger')
        if self.rx_event is not None:
            e=self.rx_event;t=self.rx_trigger
            if (type(e) is not dict or set(e)!=EVENT_KEYS or any(not integer(v) for v in e.values())
                    or e['generation']!=self.rx_generation or e['due_ticks']!=t['ticks']+1
                    or e['due_frame']!=frames_since(c,e['due_ticks'],t['arm_ticks'])
                    or not e['due_ticks']<=e['observed_ticks']<=ticks
                    or not t['epoch']<e['observed_epoch']<=epoch or e['observed_epoch']>e['observed_ticks']):
                raise ValueError('Invalid positive-epoch A8 event')
        if self.rx_owner is not None:
            o=self.rx_owner;e=self.rx_event
            if (type(o) is not dict or set(o)!=OWNER_KEYS or any(not integer(v) for v in o.values())
                    or (o['generation'],o['sequence'],o['header'],o['output'])!=(self.rx_generation,wire,0,0)
                    or o['header_reads']>2 or o['control_reads']>2
                    or not e['observed_ticks']<=o['first_ticks']<=ticks
                    or not e['observed_epoch']<=o['first_epoch']<=epoch
                    or o['first_epoch']>o['first_ticks']
                    or self.rx_phase!='acknowledged' and (o['ack_ticks'] or o['ack_epoch'])
                    or self.rx_phase=='acknowledged' and (not o['first_ticks']<=o['ack_ticks']<=ticks
                        or not o['first_epoch']<=o['ack_epoch']<=epoch or o['ack_epoch']>o['ack_ticks'])):
                raise ValueError('Invalid selected A8 owner')
        previous=None
        for index,row in enumerate(self.rx_history,1):
            retired_request=self.rx_requests[index-1]
            retired_wire=((retired_request['header']&255)+1)&255
            legacy='publication' not in row if type(row) is dict else False
            fields=HISTORY_KEYS if legacy else HISTORY_KEYS|{'publication'}
            if (type(row) is not dict or set(row)!=fields
                    or any(not integer(v) for k,v in row.items() if k!='packet')
                    or type(row['packet']) is not tuple or any(type(v) is not int for v in row['packet'])
                    or (row['generation'],row['sequence'],row['packet'],row['hardware_header'])!=(index,retired_wire,RX_PACKET,0x200|retired_wire)
                    or not legacy and (row['publication']!=retired_request['publication'] or row['header'] or row['output'])
                    or legacy and (retired_request['format']!='legacy-v3' or row['header']&1 or row['output']!=row['header']+14
                        or not 0x03166E88<=row['header']<row['output']<row['output']+18<0x03167AC6
                        or not 0x1A3C<=row['tcb']<0x26BC or (row['tcb']-0x1A3C)%0x40
                        or row['stack_base']&3 or row['interrupted_sp']&3)
                    or c.arm is None or row['frame_number']!=row['frame_count']%0x297000
                    or row['frame_count']!=frames_since(c,row['first_ticks'],c.arm['ticks'])
                    or not retired_request['published_ticks']<=row['trigger_ticks']<row['first_ticks']<=row['ack_ticks']<=row['retired_ticks']<=ticks
                    or not retired_request['published_epoch']<=row['trigger_epoch']<row['first_epoch']<=row['ack_epoch']<=row['retired_epoch']<=epoch
                    or previous is not None and (row['trigger_ticks']<previous['retired_ticks'] or row['trigger_epoch']<previous['retired_epoch'])):
                raise ValueError('Invalid retired A8 scalar proof')
            previous=row
        r=self.rx_receipt
        if self.rx_phase in ('receiving','copied','acknowledged','retired'):
            legacy=self.rx_phase=='retired' and 'publication' not in self.rx_history[-1]
            if legacy:
                if (type(r) is not dict or set(r)!=LEGACY_RECEIPT_KEYS or any(not integer(v) for v in r.values())
                        or (r['generation'],r['pc'],r['post'],r['sp'],r['lr'],r['address'],r['value'],r['register'],r['index'])
                           !=(self.rx_generation,0x16C94,0x16C96,0x3C2C8,0x154BF,CONTROL,1,0,0)
                        or self.rx_cursor!=2):raise ValueError('Invalid legacy retired A8 ACK receipt')
            elif (type(r) is not dict or set(r)!=RECEIPT_KEYS or r.get('format')!='bus-v4'
                    or type(r.get('operation')) is not str or r.get('operation') not in ('read','write') or any(not integer(v) for k,v in r.items() if k not in ('format','operation'))
                    or (r['generation'],r['width'])!=(self.rx_generation,2) or r['address'] not in (CONTROL,HEADER,WINDOW,WINDOW+4)
                    or r['operation']=='write' and (r['address'],r['value'])!=(CONTROL,1)
                    or self.rx_phase in ('acknowledged','retired') and r['operation']!='write'):
                raise ValueError('Invalid A8 bus receipt')
            owner=self.rx_owner if self.rx_owner is not None else self.rx_history[-1]
            if legacy and r['stack_base']!=owner['stack_base']:
                raise ValueError('Legacy A8 ACK receipt owner differs')
            if not legacy and r['operation']=='read':
                expected={CONTROL:RX_CONTROL,HEADER:0x200|wire,WINDOW:RX_PACKET[0],WINDOW+4:RX_PACKET[1]}
                if r['value']!=expected[r['address']]:raise ValueError('A8 read receipt value differs')
            if self.rx_phase in ('acknowledged','retired') and (r['ticks'],r['epoch'])!=(owner['ack_ticks'],owner['ack_epoch']):
                raise ValueError('A8 ACK receipt chronology differs')
            if (not owner['first_ticks']<=r['ticks']<=ticks or not owner['first_epoch']<=r['epoch']<=epoch
                    or r['epoch']>r['ticks'] or r['instruction_entries']>self.machine.instruction_entries):
                raise ValueError('Invalid A8 receipt chronology')

    def _validate_rx(self):
        # Current RX ownership is device scalar state. Old active RX imports
        # are rejected by compatibility before adoption, not repaired here.
        self._rx_structure()


# Stable exported name used by the transport integration.
KnownA8Receive=RxMixin
