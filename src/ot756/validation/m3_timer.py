"""Finite native timer-event/source19/waiter joins for model-owned validation.

No hooks are installed here. Call observe only from an existing passive code
observer. A route is evidence, never a guest-state repair or an automatic M3 pass.
"""

TIMER_JOIN_EVENT = 0x03169D70
TIMER_JOIN_CONTROL = 0x03169D40
TIMER_JOIN_BUFFER_POINTER = 0x03166AD0
TIMER_JOIN_BUFFERS = (0x031667C8, 0x0316694C)
TIMER_JOIN_ENTRY = 0x03B7E249
TIMER_JOIN_STACK = (0x0314B64C, 0x5DC)
TIMER_JOIN_CALLBACK = 0x03CD66CB
TIMER_JOIN_POINTS = {
    0x03B7DCF4: ('native_event1_producer_call', 4, (0x03B7DCF2, 2)),
    0x03B76AB4: ('native_type2_enqueue_entry', 2, (0x03B7DCF4, 4)),
    0x03B76AC4: ('native_type2_old_count_loaded', 2, (0x03B76AC2, 2)),
    0x03B76AD6: ('native_type2_record_complete', 4, (0x03B76AD4, 2)),
    0x03B76ADC: ('native_source19_request_candidate', 2, (0x03B76ADA, 2)),
    0x03B76ADE: ('native_source19_request_retired', 2, (0x03B76ADC, 2)),
    0x13924: ('native_source19_handler_entry', 2, None),
    0x1392C: ('native_source19_request_clear_retired', 2, (0x1392A, 2)),
    0x1398A: ('native_source19_drain_buffer_selected', 2, (0x13988, 2)),
    0x13994: ('native_source19_drain_count_clear_retired', 2, (0x13992, 2)),
    0x139A8: ('native_type2_event1_dispatch_call', 4, (0x139A6, 2)),
    0x1B088: ('native_event1_wrapper_entry', 2, (0x139A8, 4)),
    0x03B7F8E8: ('native_event1_implementation_entry', 2, (0x03B6A09E, 2)),
    0x03B7F902: ('native_event1_or_store_retired', 2, (0x03B7F900, 2)),
    0x03B7F934: ('native_event1_wait_match_call', 4, (0x03B7F932, 2)),
    0x03B7F938: ('native_event1_wait_match_returned', 2, None),
    0x03B7F93E: ('native_event1_wait_result_store_retired', 2, (0x03B7F93C, 2)),
    0x03B7F986: ('native_event1_wait_owner_loaded', 2, (0x35C, 4)),
    0x03B7F99E: ('native_event1_wait_bit_clear_retired', 2, (0x03B7F99C, 2)),
    0x03B7F9A0: ('native_event1_owner_admission_call', 4, (0x03B7F99E, 2)),
    0x03B7F9AC: ('native_event1_deferred_race_bit_retired', 4, (0x03B7F9AA, 2)),
    0x03B80E30: ('native_event1_owner_admission_entered', 2, (0x03B7F9A0, 4)),
    0x139AC: ('native_type2_event1_dispatch_return', 2, (0x1B09A, 2)),
    0x03B7E26C: ('native_worker1003_event_wait_return', 4, None),
    0x03B7E27C: ('native_worker1003_relative_work_call', 4, (0x03C0096C, 2)),
    0x03B7DE18: ('native_owned_node_callback_call', 4, (0x03B7DE16, 2)),
    0x03CD66D0: ('native_owned_callback_flag_store_retired', 2, (0x03CD66CE, 2)),
    0x03B7E0C4: ('native_owned_one_shot_free_store_retired', 2, (0x03B7E0C2, 2)),
    0x03CD673C: ('native_task1002_flag_poll_exit', 2, (0x03CD673A, 2)),
}
TIMER_JOIN_CODE = (
    (0x344, 0x1C), (0x3A0, 0x10),
    (0x03C00960, 0x18), (0x03C009F8, 0x10),
    (0x16D92, 0x1A), (0x12030, 0x10),
    (0x03B7DCD8, 0x28), (0x03B76AB4, 0x34),
    (0x13924, 0xB4), (0x1B088, 0x18), (0x123A0, 0x10),
    (0x03B6A09C, 8), (0x03B7F8E8, 0x128), (0x03B80860, 0x1A),
    (0x03B7E248, 0x60), (0x03B848FC, 0x10),
    (0x03B7DDBC, 0x108), (0x03B7E0B8, 0x2C),
    (0x03CD66CA, 8), (0x03CD6732, 0x10),
)


class Source19TimerJoinObservation:
    def __init__(self):
        self.events = 0
        self.limit = 64
        self.seen = {}
        self.route = None
        self.skipped_context = 0

    @staticmethod
    def raw(observer, address, size):
        if (type(address) is not int or type(size) is not int or size <= 0
                or not observer.ordinary(address, size, True)):
            return None
        return observer.machine.read(address, size)

    def word(self, observer, address, size=4):
        raw = self.raw(observer, address, size)
        return None if raw is None else int.from_bytes(raw, 'little')

    def task(self, observer, address):
        task = observer.tcb(address)
        created = observer.created.get(address) if type(address) is int else None
        if (not task or not created or created.get('entry_pointer') != TIMER_JOIN_ENTRY
                or (task.get('stack_base'), task.get('stack_bytes')) != TIMER_JOIN_STACK):
            return None
        return dict(tcb=address, created=dict(created), native_tcb=task,
            wait20=self.word(observer, address+0x20),
            wait24=self.word(observer, address+0x24),
            flags29=self.word(observer, address+0x29, 1))

    def wait(self, observer, address):
        raw = self.raw(observer, address, 0x14)
        if raw is None or address & 3:
            return None
        value = [int.from_bytes(raw[i:i+4], 'little') for i in range(0, 0x14, 4)]
        task = self.task(observer, value[1])
        return dict(address=address, next=value[0], owner=value[1], mask=value[2],
                    result=value[3], mode=value[4], worker=task)

    def record(self, observer, address):
        kind = self.word(observer, address, 1) if type(address) is int else None
        event = self.word(observer, address+4) if type(address) is int else None
        mask = self.word(observer, address+8) if type(address) is int else None
        if None in (kind, event, mask):
            return None
        return dict(kind=kind, event=event, mask=mask)

    def slot(self, observer, route, allocated):
        node, handle = route.get('node'), route.get('handle')
        if (type(node) is not int or not 0x58E8 <= node < 0x5E48
                or (node-0x58E8) % 0x20 or type(handle) is not int or not 0 <= handle <= 0xFFFF):
            return None
        raw = self.raw(observer, node, 32)
        if (raw is None or int.from_bytes(raw[0x14:0x16], 'little') != handle
                or raw[0x18] != allocated):
            return None
        return raw

    def emit(self, observer, address, previous, **fields):
        label, width, predecessor = TIMER_JOIN_POINTS[address]
        self.events += 1
        self.seen[address] = self.seen.get(address, 0)+1
        observer.emit('source19_timer_join_'+label,
            route_id=self.route['id'], generation=self.route['generation'],
            previous_instruction=previous, expected_previous=predecessor,
            previous_matches=None if predecessor is None else previous == predecessor,
            original_instruction=observer.identity(address, width),
            **fields,
            scope='Passive exact type2/event1/worker lineage; generic ready/restore/resume and poll exit remain separate joins')

    def observe(self, observer, address, width, previous):
        point = TIMER_JOIN_POINTS[address]
        if self.events >= self.limit or self.seen.get(address, 0) >= 2:
            return
        m = observer.machine
        if m.cpu.cpsr & 0x3F != 0x33 or width != point[1]:
            self.skipped_context += 1
            return
        identity = observer.identity(address, width)
        if not identity or not identity['matches']:
            return
        reg = m.cpu.reg
        sp, lr = reg(13), reg(14)
        if address == 0x03B7DCF4:
            owner = getattr(m.board, 'source0_timer', None)
            q = getattr(m.board, 'queued_timer', None)
            event = getattr(owner, 'event', None)
            active = getattr(q, 'active', None)
            if (self.route is not None or sp != 0x3C2C0 or lr != 0x16DAB
                    or reg(0) != TIMER_JOIN_EVENT or reg(1) != 1
                    or type(event) is not dict or type(active) is not dict
                    or event.get('generation') != active.get('generation')):
                return
            identities = [observer.identity(a, n) for a, n in TIMER_JOIN_CODE]
            if any(not item or not item['matches'] for item in identities):
                return
            self.route = dict(id=observer.sequence, generation=event['generation'],
                producer_sp=sp, producer_tcb=self.word(observer, 0x2D30),
                node=active.get('node'), handle=active.get('handle'),
                event=dict(event), code=identities, freed=False, completed=False)
            self.emit(observer, address, previous, event_address=reg(0), mask=reg(1),
                      active_program=dict(active), code_identities=identities)
            return
        route = self.route
        if route is None or route['completed'] and (route['freed'] or address != 0x03B7E0C4):
            return
        if address in (0x03B76AB4, 0x03B76AC4, 0x03B76AD6, 0x03B76ADC, 0x03B76ADE):
            entry = address == 0x03B76AB4
            saved_lr = lr if entry else self.word(observer, sp+0xC)
            if saved_lr != 0x03B7DCF9 or sp != route['producer_sp']-(0 if entry else 0x10):
                return
            if address == 0x03B76AC4:
                buffer, count = reg(1), reg(2)
                if buffer not in TIMER_JOIN_BUFFERS or not 0 <= count < 32:
                    return
                route.update(buffer=buffer, ordinal=count, record=buffer+4+12*count)
            if address == 0x03B76AD6:
                record = self.record(observer, route.get('record'))
                if record != dict(kind=2, event=TIMER_JOIN_EVENT, mask=1):
                    return
                route['record_fields'] = record
            if address in (0x03B76ADC, 0x03B76ADE) and 'record_fields' not in route:
                return
            self.emit(observer, address, previous, record=route.get('record'),
                buffer=route.get('buffer'), ordinal=route.get('ordinal'),
                record_fields=route.get('record_fields'),
                active_buffer_pointer=self.word(observer, TIMER_JOIN_BUFFER_POINTER),
                irq=m.board.interrupts.snapshot(), registers_r0_to_r5=[reg(i) for i in range(6)])
            return
        if address in (0x13924, 0x1392C, 0x1398A, 0x13994):
            if 'record_fields' not in route:
                return
            selected = reg(0) if address in (0x1398A, 0x13994) else None
            self.emit(observer, address, previous, selected_buffer=selected,
                selected_buffer_matches=None if selected is None else selected == route.get('buffer'),
                irq=m.board.interrupts.snapshot(), registers_r0_to_r7=[reg(i) for i in range(8)])
            return
        if address == 0x139A8:
            record = self.record(observer, reg(5))
            if (reg(5) != route.get('record') or record != route.get('record_fields')
                    or reg(0) != TIMER_JOIN_EVENT or reg(1) != 1):
                return
            route.update(dispatch_sp=sp, event_body_sp=sp-0x38)
            self.emit(observer, address, previous, record=reg(5), record_fields=record,
                      event_address=reg(0), mask=reg(1))
            return
        if address in (0x1B088, 0x03B7F8E8, 0x03B7F902, 0x03B7F934,
                       0x03B7F938, 0x03B7F93E, 0x03B7F986, 0x03B7F99E,
                       0x03B7F9A0, 0x03B7F9AC, 0x03B80E30, 0x139AC):
            if 'dispatch_sp' not in route:
                return
            return_code = None
            if address == 0x1B088:
                if sp != route['dispatch_sp'] or lr != 0x139AD or reg(0) != TIMER_JOIN_EVENT or reg(1) != 1:
                    return
            elif address == 0x03B7F8E8:
                if sp != route['dispatch_sp']-8 or reg(0) != TIMER_JOIN_EVENT or reg(1) != 1:
                    return
            elif address == 0x139AC:
                if sp != route['dispatch_sp']:
                    return
            elif sp != route['event_body_sp']:
                return
            if address == 0x03B7F934:
                wait = self.wait(observer, reg(0))
                if not wait or not wait['worker'] or wait['mask'] != 1 or wait['mode'] != 2:
                    return
                route['wait'] = wait
                route['worker'] = wait['owner']
            if address in (0x03B7F986, 0x03B7F99E, 0x03B7F9A0, 0x03B7F9AC, 0x03B80E30):
                task = self.task(observer, reg(0) if address == 0x03B80E30 else reg(6))
                if not task or task['tcb'] != route.get('worker'):
                    return
                if address == 0x03B7F986:
                    if lr != 0x03B7F987:
                        return
                    return_code = [observer.identity(a,n) for a,n in (
                        (0x344,0x1C),(0x3A0,0x10),(0x03C00970,8),(0x03C00A00,4))]
                    if any(not item or not item['matches'] for item in return_code):
                        return
                    route['owner_before'] = task
                if address == 0x03B80E30 and lr != 0x03B7F9A5:
                    return
            else:
                task = None
            self.emit(observer, address, previous, event_address=TIMER_JOIN_EVENT,
                event_raw=(self.raw(observer, TIMER_JOIN_EVENT, 12) or b'').hex(),
                wait=route.get('wait'), owner_before=route.get('owner_before'), owner_now=task,
                owner_wait_list_matches=None if task is None else task['wait24'] == TIMER_JOIN_EVENT+4,
                before_blocked_bit2=None if route.get('owner_before') is None else
                    bool(route['owner_before']['flags29'] & 4),
                current_blocked_bit2=None if task is None else bool(task['flags29'] & 4),
                result=reg(0), registers_r0_to_r7=[reg(i) for i in range(8)],
                return_code_identities=return_code,
                generic_resume_join_tcb=route.get('worker'))
            return
        worker = route.get('worker')
        if address in (0x03B7E26C, 0x03B7E27C, 0x03B7DE18, 0x03CD66D0, 0x03B7E0C4):
            if worker is None or self.word(observer, 0x2D30) != worker or not self.task(observer, worker):
                return
            if address == 0x03B7E27C and (
                    lr != 0x03B7E27D or sp != sum(TIMER_JOIN_STACK)-0x20
                    or reg(4) != TIMER_JOIN_CONTROL or reg(5) != TIMER_JOIN_EVENT
                    or reg(6) != 0 or m.board.interrupts.depth != 0):
                return
            return_code = ([observer.identity(a,n) for a,n in (
                (0x03C00968,6),(0x03C009FC,4))] if address == 0x03B7E27C else None)
            if return_code is not None and any(not item or not item['matches'] for item in return_code):
                return
            if address == 0x03B7DE18 and (reg(4) != route['node'] or reg(1) != TIMER_JOIN_CALLBACK):
                return
            if address == 0x03B7DE18:
                slot = None if route['freed'] else self.slot(observer, route, 0)
                if (slot is None or self.word(observer,TIMER_JOIN_CONTROL+4) != route['node']
                        or int.from_bytes(slot[0x10:0x14],'little') != TIMER_JOIN_CALLBACK
                        or int.from_bytes(slot[0xC:0x10],'little') != 0 or reg(0) != 0):
                    return
                route['owned_callback_entered'] = True
            if address == 0x03CD66D0 and lr != 0x03B7DE1D:
                return
            if address == 0x03CD66D0:
                if route['freed'] or not route.get('owned_callback_entered'):
                    return
                route['owned_callback_store_seen'] = True
            if address == 0x03B7E0C4:
                slot = None if route['freed'] else self.slot(observer, route, 1)
                if (reg(0) != route['node'] or slot is None
                        or not route.get('owned_callback_store_seen')):
                    return
                route['freed'] = True
            elif address != 0x03B7DE18:
                slot = None if route['freed'] else self.slot(observer, route, 0)
            self.emit(observer, address, previous, worker=self.task(observer, worker),
                return_code_identities=return_code,
                native_slot=None if slot is None else slot.hex(), node=route['node'],
                controller=(self.raw(observer, TIMER_JOIN_CONTROL, 0x44) or b'').hex(),
                callback_flag=self.word(observer, 0x03162BE0), registers_r0_to_r7=[reg(i) for i in range(8)])
        elif address == 0x03CD673C:
            poll_tcb = self.word(observer, 0x2D30)
            created = observer.created.get(poll_tcb)
            task = observer.tcb(poll_tcb)
            if (not route.get('owned_callback_store_seen') or not created or not task
                    or created.get('entry_pointer') != 0x03CD66DB
                    or (task.get('stack_base'),task.get('stack_bytes')) != (0x0314E948,0xC80)
                    or reg(6) != 0x03162BD4 or self.word(observer,0x03162BE0) != 1):
                return
            self.emit(observer, address, previous, callback_flag=self.word(observer, 0x03162BE0),
                poll_task=task, generic_resume_join_tcb=worker,
                note='A native spinning-task poll exit, not a direct TCB unblock')
            route['completed'] = True

    def summary(self):
        return dict(events=self.events, max_events=self.limit, skipped_context=self.skipped_context,
            seen={hex(pc): n for pc, n in sorted(self.seen.items())},
            route=None if self.route is None else {key:self.route.get(key) for key in
                ('id','generation','producer_tcb','node','handle','buffer','ordinal','record','worker','freed','completed')},
            acceptance='Join exact owner to existing ready/pending/switch/restore/native_resume_entered and native_resume_next_instruction; absent stages remain NOT_OBSERVED')
