"""bounded OT756 native-M3 observation, no guest effects.

Intended package module ot756.validation.native_m3. The CLI keeps this object
outside the machine/state graph. The default launcher never constructs it.
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from unicorn import UC_HOOK_CODE

from ..machine import COPY_RANGES, ROM_BASE, ROM_OFFSET, ROM_SIZE
from ..firmware import IMAGE_SHA256
from .m3_timer import Source19TimerJoinObservation, TIMER_JOIN_POINTS
from .m3_report import classify_native_m3

OBSERVER_VERSION = 'ot756-native-m3-causal-observer-v1'
PREFIX = {0: ('reset_vector', 4, 0x13),
    0x03C005AC: ('reset_handler', 4, 0x13),
    0x03C00868: ('runtime_relocation', 4, 0x13),
    0x03B7FC50: ('kernel_entry', 2, 0x33)}
SOURCE0_POINTS = {
    0x1BD18: ('timer_program_committed', 2, (0x1BD16, 2)),
    0x16EE6: ('timer_program_updater_returned', 4, (0x1BD18, 2)),
    0x16BD4: ('irq0_handler_entered', 2, None),
    0x16BDA: ('irq0_first_status_retired', 2, (0x16BD8, 2)),
    0x16DA6: ('irq0_expiry_notification_call', 4, None),
    0x16DAA: ('irq0_expiry_notification_returned', 2, None),
    0x16BF0: ('irq0_final_status_retired', 2, (0x16BEE, 2)),
    0x214: ('irq0_handler_returned', 2, (0x16BF4, 2)),
    0x03B7DCEA: ('timer_pending_store_retired', 2, (0x03B7DCE8, 2)),
    0x03B7E278: ('worker_pending_clear_retired', 4, (0x03B7E276, 2)),
    0x03B7DDDC: ('head_delta_zero_retired', 2, (0x03B7DDDA, 2)),
}


TCB_SAVED_SP, TCB_STACK_BASE, TCB_STACK_BYTES = 0x14, 0x18, 0x1C

TCB_SCHEDULER = 0x2C

FRAME_BYTES, FRAME_R10, FRAME_LR = 0x28, 0x18, 0x24

CURRENT_TCB, CONTROL_WORD = 0x2D30, 0x2D34

TRAMPOLINE = 0x03B80EE0

GUARDS = (
    (0x03B800F0, 0x03B80158, 'Thumb'),
    (0x03B80FD8, 0x03B810B8, 'Thumb'),
    (0x03B80604, 0x03B80634, 'Thumb'),
    (0x03B80E30, 0x03B80EC4, 'Thumb'),
    (0x03B80F0C, 0x03B80F30, 'Thumb'),
    (0x03B69FC0, 0x03B69FD8, 'mixed'),
    (0x03B80EE0, 0x03B80EF8, 'Thumb'),
    (0x03B6AD7C, 0x03B6ADAE, 'Thumb'),
    (0x03B8090C, 0x03B80994, 'Thumb'),
    (0x03B80278, 0x03B802F4, 'Thumb'),
    (0x03B803A0, 0x03B803E8, 'Thumb'),
)

FIXED = {
    0x03B80138: 'bootstrap_current_published',
    0x03B80FD8: 'creator_entry',
    0x03B80604: 'frame_initializer_entry',
    0x03B81084: 'frame_initialized',
    0x03B80E30: 'runnable_admission_entry',
    0x03B80E58: 'runnable_direct_state_published',
    0x03B80EA4: 'pending_node_published',
    0x03B8090C: 'ready_queue_entry',
    0x03B8097A: 'ready_queue_tail_linked',
    0x03B80988: 'ready_queue_head_linked',
    0x03B80F0C: 'switch_entry',
    0x03B80F14: 'current_tcb_published',
    0x03B80F22: 'switch_arguments_ready',
    0x03B69FC4: 'arm_save_entry',
    0x03B69FCC: 'old_saved_sp_committed',
    0x03B69FD0: 'new_sp_loaded_before_restore',
    0x03B69FD4: 'register_frame_restored',
    TRAMPOLINE: 'trampoline_entry',
    0x03B80EEE: 'saved_entry_loaded',
    0x03B80278: 'pending_list_dispatcher_entry',
    0x03B802D0: 'pending_selected_switch_call',
    0x03B803A0: 'ready_queue_selector_entry',
}




class NativeM3Collector:
    """One original-reset validation session; machine state never references it."""

    def __init__(self, machine, *, run_id):
        if type(run_id) is not str or len(run_id) != 32 or any(c not in '0123456789abcdef' for c in run_id):
            raise ValueError('Native-M3 launch requires its own typed run identity')
        self.run_id = run_id
        if (machine.quanta != 0 or machine.instruction_entries != 0
                or machine.irq_entries != 0 or machine.remapped is not False
                or machine.milestones or machine.cpu.reg(15) != 0 or machine.cpu.cpsr != 0xD3):
            raise ValueError('Native-M3 observer requires a newly constructed original-reset machine')
        self.machine = machine
        self.image = machine.firmware
        self.image_hash = self.image.sha256
        if (type(self.image.data) is not bytes or self.image.data is not self.image.file_data
                or self.image_hash != IMAGE_SHA256 or sha256(self.image.data).hexdigest() != IMAGE_SHA256
                or machine.read(0, 4) != self.image.data[0xC00000:0xC00004]):
            raise ValueError('Native-M3 observer requires canonical actual image/reset alias bytes')
        self.start = dict(cpu=machine.cpu.snapshot(), remapped=machine.remapped,
            instruction_entries=machine.instruction_entries, quanta=machine.quanta,
            irq_entries=machine.irq_entries, reset_identity=dict(runtime=0,
                raw=0xC00000, size=4, matches=True,
                sha256=sha256(self.image.data[0xC00000:0xC00004]).hexdigest()))
        self.events, self.errors, self.active_creators = [], [], []
        self.counts, self.omitted = Counter(), Counter()
        self.created, self.dynamic_entries = {}, {}
        self.bootstrap = self.switch = self.previous = None
        self.accepted_previous = None
        self.entry_followup = None
        self.started_tcbs = set()
        self.resume_candidate = self.resume_followup = None
        self.sequence = self.record_id = 0
        self.source19_timer_join = Source19TimerJoinObservation()
        self.source0_generation = None
        self.programs = {}
        self.irq_return = self.irq_return_followup = None
        self.irq_returns = 0
        self.irq_window = None
        self.prefix_seen = set()
        self._limits = Counter()
        self._classified_key = None
        self.stop = None
        self._hook = machine.uc.hook_add(UC_HOOK_CODE, self.observe)
        self._closed = False

    def close(self):
        if not self._closed:
            self.machine.uc.hook_del(self._hook)
            self._closed = True

    def error(self, reason, **fields):
        self.counts['observer_errors'] += 1
        if len(self.errors) < 32:
            self.errors.append(dict(reason=reason, sequence=self.sequence,
                                    context=self.machine.context(), **deepcopy(fields)))

    def emit(self, name, **fields):
        reserved = {'record_id', 'sequence', 'event', 'context', 'instruction_entries',
                    'board_ticks', 'board_epoch', 'control_word', 'current_tcb'}
        collisions = reserved.intersection(fields)
        if collisions:
            self.error('observer payload collides with reserved event envelope',
                       event_name=name, collisions=sorted(collisions))
            fields = {'invalid_payload': deepcopy(fields)}
        if 'original_instruction' not in fields:
            fields['original_instruction'] = (None if self.previous is None else
                self.identity(self.previous[0], self.previous[1]))
        self.counts[name] += 1
        tcb = self.word(CURRENT_TCB)
        route = self.source19_timer_join.route
        selected_worker = None if route is None else route.get('worker')
        candidate_tcb = ((fields.get('tcb') or {}).get('address')
                         if type(fields.get('tcb')) is dict else None)
        switch = fields.get('switch')
        candidate_tcb = candidate_tcb or (switch.get('new_tcb') if type(switch) is dict else None)
        candidate_tcb = candidate_tcb or (fields.get('resume') or {}).get('tcb') or tcb
        critical = (name.startswith(('source19_timer_join_', 'm3_source0_', 'irq_return_'))
                    or selected_worker is not None and candidate_tcb == selected_worker
                    or route is not None and not route.get('completed') and name == 'switch_entry')
        key = (name, candidate_tcb)
        limit = 128 if critical else 4
        if self._limits[key] >= limit or len(self.events) >= 4096:
            self.omitted['critical' if critical else 'background'] += 1
            return
        self._limits[key] += 1
        self.record_id += 1
        self.events.append(dict(record_id=self.record_id, sequence=self.sequence,
            event=name, context=self.machine.context(),
            instruction_entries=self.machine.instruction_entries,
            board_ticks=self.machine.board.timers.elapsed_ticks,
            board_epoch=self.machine.board.timers.epochs,
            control_word=self.word(CONTROL_WORD), current_tcb=tcb,
            **deepcopy(fields)))

    def irq(self):
        irq = self.machine.board.interrupts
        return dict(depth=irq.depth, mask=irq.mask, causes=irq.causes,
                    configuration=list(irq.configuration), fiq_selection=irq.fiq_selection)

    def observe_source0(self, address, width, previous):
        if address not in SOURCE0_POINTS:
            return
        m = self.machine
        label, expected_width, predecessor = SOURCE0_POINTS[address]
        if m.cpu.cpsr & 0x3F != 0x33 or width != expected_width:
            return
        # This shared caller also follows the completed-counter getter POP.
        # Only the programmer POP is an updater-program-return observation.
        if address == 0x16EE6 and previous != predecessor:
            return
        identity = self.identity(address, width)
        if not identity or not identity['matches']:
            self.error('M3 source0 original opcode identity', address=address)
            return
        if address in (0x1BD18, 0x16EE6):
            active = m.board.queued_timer.active
            if type(active) is not dict:
                return
            generation = active.get('generation')
            if type(generation) is not int:
                self.error('M3 accepted timer program has no typed generation')
                return
            if address == 0x1BD18:
                if generation not in self.programs and len(self.programs) >= 32:
                    self.omitted['programs'] += 1
                    return
                self.programs[generation] = deepcopy(active)
            if generation not in self.programs:
                return
        else:
            owner = m.board.source0_timer
            event = owner.event
            if address == 0x16BD4:
                if self.source0_generation is not None or type(event) is not dict:
                    return
                generation = event.get('generation')
                if generation not in self.programs or owner.generation != generation:
                    return
                self.source0_generation = generation
                if self.irq_window is not None:
                    self.irq_window['generations'].append(generation)
            generation = self.source0_generation
            if generation is None:
                return
            if address == 0x214 and previous != predecessor:
                return
            if address in (0x16BDA, 0x16DA6, 0x16DAA, 0x16BF0):
                if owner.generation != generation:
                    return
        head_delta = None
        if address == 0x03B7DDDC:
            route = self.source19_timer_join.route
            if (route is None or route.get('freed') or m.cpu.reg(0) != route.get('node')
                    or m.cpu.reg(4) != 0 or m.cpu.reg(7) != 0x03169D40
                    or self.word(CURRENT_TCB) != route.get('worker')
                    or self.source19_timer_join.slot(self, route, 0) is None):
                return
            head_delta = self.word(route['node']+4)
        self.emit('m3_source0_'+label, generation=generation,
            previous_instruction=previous, expected_previous=predecessor,
            previous_matches=None if predecessor is None else previous == predecessor,
            original_instruction=identity, program=self.programs[generation],
            source0_phase=m.board.source0_timer.phase,
            source0_event=deepcopy(m.board.source0_timer.event),
            receipt=deepcopy(m.board.source0_timer.receipt),
            irq=self.irq(), result=m.cpu.reg(0),
            registers_r0_to_r8=[m.cpu.reg(i) for i in range(9)],
            callback_flag=self.word(0x03162BE0), timer_pending=self.word(0x03169D40),
            timer_head=self.word(0x03169D44), head_delta=head_delta)

    def observe_irq_return(self, address, width, previous):
        m = self.machine
        if self.irq_return_followup is not None:
            record, self.irq_return_followup = self.irq_return_followup, None
            self.emit('irq_return_next_instruction', returned=record,
                      identity=self.identity(address, width), previous_instruction=previous)
        if self.irq_return is not None:
            record, self.irq_return = self.irq_return, None
            identity = self.identity(address, width)
            if (previous == (0x2B8, 4) and address == record['target']
                    and m.cpu.snapshot() == record['expected_cpu']
                    and identity and identity['matches']):
                self.irq_returns += 1
                self.emit('irq_return_entered', returned=record, identity=identity,
                          actual_cpu=m.cpu.snapshot())
                self.irq_return_followup = record
            elif address == 0x18 and m.irq_entries > record['irq_entries']:
                self.emit('irq_return_candidate_interrupted', returned=record)
            else:
                self.error('native architectural IRQ return differs from original guest frame',
                           candidate=record, actual=m.cpu.snapshot())
        if (address != 0x2B8 or width != 4 or previous != (0x2B4, 4)
                or self.irq_returns >= 4 or self.irq_window is None
                or self.source0_generation not in self.irq_window['generations']):
            return
        identity = self.identity(0, 0x4F4)
        sp = m.cpu.reg(13)
        if (not identity or not identity['matches'] or m.cpu.cpsr & 0x3F != 0x13
                or not self.ordinary(sp-4, 0x34, True)):
            return
        raw = m.read(sp-4, 0x34)
        words = [int.from_bytes(raw[i:i+4], 'little') for i in range(0, 0x34, 4)]
        # This scenario admits only the actual SVC interrupted-task route.
        if words[0] & 31 != 0x13:
            return
        expected = m.cpu.snapshot()
        expected['cpsr'] = words[0]
        expected['registers'][:9] = words[1:10]
        expected['registers'][12:15] = [words[10], sp+0x30, words[11]]
        expected['registers'][15] = words[12] & (~1 if words[0] & 32 else ~3)
        self.irq_return = dict(target=expected['registers'][15], expected_cpu=expected,
            irq_entries=m.irq_entries, current_tcb=self.word(CURRENT_TCB),
            frame_sp=sp-4, frame_hex=raw.hex(), original_instruction=identity,
            service_window=deepcopy(self.irq_window))
        self.emit('irq_return_candidate', returned=self.irq_return)

    def observe_prefix(self, address, width):
        if address not in PREFIX or address in self.prefix_seen:
            return
        label, expected_width, state = PREFIX[address]
        identity = self.identity(address, width)
        if (width != expected_width or self.machine.cpu.cpsr & 0x3F != state
                or not identity or not identity['matches']):
            self.error('Original-reset native prefix identity/state', address=address)
            return
        copies = ([self.identity(a, n) for a, _, n in COPY_RANGES]
                  if address == 0x03C00868 else [])
        if any(not item or not item['matches'] for item in copies):
            self.error('Native relocation prefix live copy identity')
            return
        self.prefix_seen.add(address)
        self.emit('native_prefix_'+label, original_instruction=identity,
                  relocation_copies=copies, remapped=self.machine.remapped)

    def observe(self, uc, address, width, data):
        if self.machine.pending is not None:
            return                # Production stopped before this instruction.
        self.sequence += 1
        previous, self.previous = self.previous, (address, width)
        self.accepted_previous = previous
        try:
            if address == 0x18 and width == 4 and self.machine.cpu.cpsr & 0x3F == 0x12:
                # A newly observed vector starts a new common-dispatch window.
                # Untracked nested/suspended windows cannot yield a false join.
                self.irq_window = dict(irq_entry=self.machine.irq_entries,
                    vector_sequence=self.sequence, generations=[],
                    vector_identity=self.identity(0x18, 4))
            self.observe_prefix(address, width)
            self.observe_irq_return(address, width, previous)
            self.observe_source0(address, width, previous)
            if address in TIMER_JOIN_POINTS:
                before = self.source19_timer_join.seen.get(address, 0)
                self.source19_timer_join.observe(self, address, width, previous)
                route = self.source19_timer_join.route
                if (address == 0x139A8 and route is not None and self.irq_window is not None
                        and self.source19_timer_join.seen.get(address, 0) > before
                        and route.get('dispatch_sp') is not None
                        and route['generation'] not in self.irq_window['generations']):
                    self.irq_window['generations'].append(route['generation'])
            self._observe(address, width, None if previous is None else previous[0])
            self.maybe_stop(address, width)
        except Exception as error:
            self.error('passive M3 collector diagnostic exception', detail=str(error))

    def maybe_stop(self, address, width):
        """Request only an evidenced diagnostic boundary, never a guest effect."""
        m = self.machine
        route = self.source19_timer_join.route
        if (m.pending is not None or self.stop is not None or self.counts['observer_errors']
                or route is None or not route.get('freed') or not route.get('completed')):
            return False
        key = (self.record_id, self.counts['observer_errors'], self.omitted['critical'])
        if key == self._classified_key:
            return False
        self._classified_key = key
        if classify_native_m3(self.report())['status'] != 'PASS':
            return False
        identity = self.identity(address, width)
        if (type(address) is not int or type(width) is not int or width not in (2,4)
                or address != m.cpu.reg(15) or self.previous != (address,width)
                or not identity or identity['matches'] is not True):
            self.error('Native-M3 diagnostic stop original current instruction differs')
            return False
        before = m.cpu.snapshot()
        self.stop = dict(context=m.context(), original_instruction=identity,
            checked_record_id=self.record_id, cpu_before=before,
            board_ticks=m.board.timers.elapsed_ticks, board_epoch=m.board.timers.epochs,
            instruction_entries=m.instruction_entries,
            pre_instruction=True, guest_mutation=False,
            accounting='Diagnostic stop before this instruction; hook entry is not retirement')
        m.pending = ('stop','native_m3_observed')
        m.uc.emu_stop()
        self.stop['cpu_after'] = m.cpu.snapshot()
        if self.stop['cpu_after'] != before:
            self.error('Native-M3 diagnostic stop changed architectural CPU state')
        return True

    def report(self):
        return dict(schema_version=1, observer_version=OBSERVER_VERSION,
            run_id=self.run_id,
            firmware_sha256=self.image_hash, origin='original reset',
            start=deepcopy(self.start),
            stop=deepcopy(self.stop),
            counts=dict(self.counts), omitted=dict(self.omitted),
            events=deepcopy(self.events), observer_errors=deepcopy(self.errors),
            created_contexts=deepcopy(self.created),
            source19_timer_join=self.source19_timer_join.summary(),
            programs=deepcopy(self.programs), observer_mutates_guest=False,
            complete_m3=False,
            scope='Native reset/dispatch/timer-wake observations; focused IRQ contracts and G1 remain separate')

    def run(self, max_quanta):
        if type(max_quanta) is not int or max_quanta <= 0:
            return self.machine.run(max_quanta)
        for _ in range(max_quanta):
            result = self.machine.run(1)
            if self.counts['observer_errors']:
                raise ValueError('Native-M3 observation failed; retained diagnostic report is required')
            if result != 'budget_exhausted':
                return result
        return 'budget_exhausted'


    def ordinary(self, address, size, writable=False):
        return (type(address) is int and type(size) is int and size >= 0
            and any(r.base <= address and address+size <= r.base+r.size
                    and ('w' if writable else 'r') in r.permissions
                    for r in self.machine.memory.descriptors))

    def word(self, address):
        return int.from_bytes(self.machine.read(address, 0x4), 'little') if self.ordinary(address, 0x4) else None

    def raw(self, address, size):
        if 0x02800000 <= address and address+size <= 0x03000000:
            return address-0x02800000  # Independently backed lower NOR bank.
        if ROM_BASE <= address and address+size <= ROM_BASE+ROM_SIZE:
            return ROM_OFFSET+address-ROM_BASE
        if not self.machine.remapped:
            return 0xC00000+address if 0 <= address and address+size <= 0x1000 else None
        return next((source+address-destination for destination, source, length in COPY_RANGES
                     if destination <= address and address+size <= destination+length), None)

    def identity(self, address, size):
        offset = self.raw(address, size)
        if offset is None or not self.ordinary(address, size): return None
        expected = self.image.data[offset:offset+size]
        return dict(runtime=address, raw=offset, size=size,
            sha256=sha256(expected).hexdigest(), matches=self.machine.read(address, size) == expected)

    def guard(self, address, width):
        state = 'ARM' if 0x03B69FC4 <= address < 0x03B69FD8 else 'Thumb'
        cpsr = self.machine.cpu.cpsr
        span = next(((a, z) for a, z, _ in GUARDS if a <= address < z), None)
        identity = self.identity(span[0], span[1]-span[0]) if span else None
        expected_width = 4 if state == 'ARM' or address in (0x03B80F22,0x03B80EEE,0x03B802D0) else 2
        valid = (width == expected_width
                 and cpsr & 0x3F == (0x13 if state == 'ARM' else 0x33)
                 and identity is not None and identity['matches'])
        if not valid: self.error('original context/code guard failed', address=address, identity=identity)
        return valid

    def pool(self):
        return dict(base=self.word(0x660), count=self.word(0x664), stride=self.word(0x668),
                    scheduler_offset=self.word(0x32DC))

    def tcb(self, address):
        pool = self.pool()
        if (pool['base'] != 0x1A3C or pool['count'] != 0x32 or pool['stride'] != 0x40
                or pool['scheduler_offset'] != TCB_SCHEDULER or type(address) is not int
                or not pool['base'] <= address < pool['base']+pool['count']*pool['stride']
                or (address-pool['base']) % pool['stride'] or not self.ordinary(address, 0x40, True)):
            return None
        raw = self.machine.read(address, 0x40)
        fields = dict(address=address, pool=pool, raw_hex=raw.hex(), bootstrap=address == self.bootstrap,
            saved_sp=self.word(address+TCB_SAVED_SP), stack_base=self.word(address+TCB_STACK_BASE),
            stack_bytes=self.word(address+TCB_STACK_BYTES), scheduler_node=address+TCB_SCHEDULER,
            priority=self.word(address+TCB_SCHEDULER+0x8),
            runnable_state=self.word(address+TCB_SCHEDULER+0x10),
            pending_next=self.word(address+TCB_SCHEDULER+0xC))
        base, size, sp = fields['stack_base'], fields['stack_bytes'], fields['saved_sp']
        if (not fields['bootstrap'] and type(base) is int and type(size) is int and size >= FRAME_BYTES
                and self.ordinary(base, size, True)):
            fields['saved_entry_pointer'] = self.word(base)
            if type(sp) is int and sp != 0 and base <= sp and sp+FRAME_BYTES <= base+size and sp % 0x4 == 0:
                frame = self.machine.read(sp, FRAME_BYTES)
                fields['frame_hex'] = frame.hex()
                fields['frame_words_r4_to_r12_lr'] = [int.from_bytes(frame[i:i+0x4], 'little')
                                                      for i in range(0, FRAME_BYTES, 0x4)]
        return fields

    def _observe(self, address, width, previous):
        m = self.machine
        if self.resume_followup is not None:
            pending, self.resume_followup = self.resume_followup, None
            self.emit('native_resume_next_instruction', resume=pending,
                next_identity=self.identity(address,width),previous_instruction=previous,
                scope='Native resumed instruction has a later observed guest instruction; no IRQ causality claim')
        candidate=self.resume_candidate
        if candidate is not None:
            self.resume_candidate=None
            identity=self.identity(address,width)
            valid=(address==candidate['target'] and previous==0x03B69FD4
                and self.word(CURRENT_TCB)==candidate['tcb']
                and m.cpu.snapshot()==candidate['expected_cpu'] and identity and identity['matches'])
            if valid:
                self.emit('native_resume_entered',resume=candidate,identity=identity,actual_cpu=m.cpu.snapshot(),
                    scope='Actual original BX after saved-frame restoration; native wake/IRQ causality separate')
                self.resume_followup=deepcopy(candidate)
                self.resume_followup['entered_sequence']=self.sequence
            elif address==0x18 and m.irq_entries>candidate['irq_entries'] and m.cpu.cpsr&0x1F==0x12:
                self.emit('native_resume_candidate_interrupted',resume=candidate,
                    scope='Native IRQ precedes the first observed resumed instruction; resume execution unproved')
            else:self.error('native saved-frame resume route/context mismatch',candidate=candidate,identity=identity)
        if self.entry_followup is not None:
            pending, self.entry_followup = self.entry_followup, None
            self.started_tcbs.add(pending['tcb'])
            self.emit('saved_entry_next_instruction', previous_entry=pending,
                      next_identity=self.identity(address, width))
        for call in list(reversed(self.active_creators)):
            if address == call['return_pc'] and m.cpu.reg(0xD) == call['sp']:
                self.emit('creator_public_return', call=call, status=m.cpu.reg(0),
                          returned_handle=self.word(call['handle_output']))
                self.active_creators.remove(call)
                break
        if address in self.dynamic_entries:
            current = self.word(CURRENT_TCB)
            record = self.created.get(current)
            if (current not in self.started_tcbs and record is not None
                    and record['entry_pointer'] & ~0x1 == address):
                identity = self.identity(address, width)
                if (identity and identity['matches'] and previous == 0x03B6AD80
                        and m.cpu.reg(0xE) == 0x03B80EF3
                        and bool(m.cpu.cpsr & 0x20) == bool(record['entry_pointer'] & 0x1)):
                    self.emit('saved_entry_entered', tcb=self.tcb(current), identity=identity,
                              expected_entry=record['entry_pointer'], previous_instruction=previous)
                    self.entry_followup = dict(tcb=current, entry=address, width=width)
                else: self.error('saved-entry route/identity did not match', identity=identity, previous=previous)
        if address not in FIXED or not self.guard(address, width): return
        name, fields = FIXED[address], {}
        if address == 0x03B80138:
            self.bootstrap = self.word(CURRENT_TCB)
            fields['tcb'] = self.tcb(self.bootstrap)
        elif address == 0x03B80FD8:
            args = [m.cpu.reg(i) for i in range(0x4)]
            call = dict(call_id=self.sequence, arguments=args, parameters=self.word(m.cpu.reg(0xD)),
                        handle_output=args[0x1], return_pc=m.cpu.reg(0xE) & ~0x1,
                        sp=m.cpu.reg(0xD))
            if len(self.active_creators) < 0x80: self.active_creators.append(call)
            fields['call'] = call
        elif address == 0x03B80604:
            fields.update(tcb=self.tcb(m.cpu.reg(0)-TCB_SAVED_SP), parameters=m.cpu.reg(0x1))
        elif address == 0x03B81084:
            tcb = self.tcb(m.cpu.reg(0x4))
            parameters = m.cpu.reg(0x5)
            entry = self.word(parameters+0x8)
            words = (tcb or {}).get('frame_words_r4_to_r12_lr')
            valid = (tcb and words and len(words) == 0xA
                and tcb['saved_sp'] == tcb['stack_base']+tcb['stack_bytes']-FRAME_BYTES
                and words[0x6] == tcb['stack_base'] and words[0x9] == TRAMPOLINE | 0x1
                and all(value == 0 for i, value in enumerate(words) if i not in (0x6, 0x9))
                and tcb.get('saved_entry_pointer') == entry)
            fields.update(tcb=tcb, parameters=parameters, entry_pointer=entry,
                          initialized_shape_valid=bool(valid))
            if valid:
                self.created[tcb['address']] = dict(entry_pointer=entry, initial_frame=tcb['saved_sp'])
                self.dynamic_entries.setdefault(entry & ~0x1, set()).add(tcb['address'])
                fields['dynamic_entry_observer_installed_before_enqueue'] = True
            else: self.error('initialized native TCB/frame shape did not match', snapshot=tcb)
        elif address in (0x03B80E30, 0x03B80E58, 0x03B80EA4):
            tcb = self.tcb(m.cpu.reg(0) if address == 0x03B80E30 else m.cpu.reg(0x5))
            fields.update(tcb=tcb, pending_head=self.word(0x67C))
        elif address in (0x03B8090C, 0x03B8097A, 0x03B80988):
            node = m.cpu.reg(0) if address == 0x03B8090C else m.cpu.reg(0x2)
            fields.update(node=node, tcb=self.tcb(node-TCB_SCHEDULER),
                node_next=self.word(node), node_previous=self.word(node+0x4),
                ready_bitmap=self.word(0x2EDC), lowest_ready_priority=self.word(0x2FB0))
        elif address == 0x03B80F0C:
            target = m.cpu.reg(0)
            self.switch = dict(switch_id=self.sequence, old_tcb=self.word(CURRENT_TCB), new_tcb=target,
                               target_before_restore=self.tcb(target),
                               entry_previous=self.accepted_previous, entry_lr=m.cpu.reg(14))
            fields['switch'] = dict(self.switch)
        elif address == 0x03B802D0:
            target = m.cpu.reg(0)
            fields.update(tcb=self.tcb(target), previous_instruction=self.accepted_previous,
                expected_previous=(0x03B802CE,2),
                previous_matches=self.accepted_previous == (0x03B802CE,2),
                selection=dict(target_tcb=target, selected_node=m.cpu.reg(4),
                    current_node=m.cpu.reg(6), remaining=m.cpu.reg(5),
                    scheduler_offset=self.word(0x32DC)))
        elif address == 0x03B80F22:
            fields.update(old_saved_sp_output=m.cpu.reg(0), new_frame_pointer=m.cpu.reg(0x1),
                          switch=self.switch)
        elif address in (0x03B69FC4, 0x03B69FCC, 0x03B69FD0):
            fields.update(switch=self.switch, save_output=m.cpu.reg(0),
                committed_old_saved_sp=self.word(m.cpu.reg(0)), new_sp_argument=m.cpu.reg(0x1),
                cpu_sp=m.cpu.reg(0xD))
        elif address == 0x03B69FD4:
            tcb = self.tcb(self.word(CURRENT_TCB))
            words = (tcb or {}).get('frame_words_r4_to_r12_lr')
            registers = [m.cpu.reg(i) for i in range(0x4, 0xD)] + [m.cpu.reg(0xE)]
            fields.update(switch=self.switch, tcb=tcb, actual_cpu_before_bx=m.cpu.snapshot(), restored_registers_r4_to_r12_lr=registers,
                restored_values_match_saved_frame=bool(words and words == registers), cpu_sp=m.cpu.reg(0xD))
            self.resume_candidate=None
            current=self.word(CURRENT_TCB)
            if (current in self.started_tcbs and words and words==registers
                    and words[-1]!=(TRAMPOLINE|1) and self.switch is not None):
                target=words[-1]&~1
                identity=self.identity(target,2 if words[-1]&1 else 4)
                if identity and identity['matches']:
                    expected=m.cpu.snapshot()
                    expected['registers'][15]=target
                    expected['cpsr']=(expected['cpsr']&~0x20)|(0x20 if words[-1]&1 else 0)
                    self.resume_candidate=dict(tcb=current,target=target,expected_cpu=expected,
                        switch=deepcopy(self.switch),frame=deepcopy(tcb),irq_entries=m.irq_entries)
                    fields['noninitial_resume_candidate']=deepcopy(self.resume_candidate)
        elif address in (TRAMPOLINE, 0x03B80EEE):
            fields.update(tcb=self.tcb(self.word(CURRENT_TCB)), previous_instruction=previous,
                          loaded_entry=m.cpu.reg(0) if address == 0x03B80EEE else None,
                          switch=self.switch)
        else: fields['tcb'] = self.tcb(self.word(CURRENT_TCB))
        self.emit(name, **fields)
