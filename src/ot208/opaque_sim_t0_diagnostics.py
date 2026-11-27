"""First SELECT's two unknown debug lanes, confined to the disabled logger.

The physical +70/+74 registers are not specified by the supplied primary
manual. Zero is only a representative: the five native stack copies retain
unknown low halfwords until genuine later CPU stores overwrite them.
"""
from copy import deepcopy

from .opaque_sim_diagnostics import OpaqueSIMDiagnostics, _guard, _matches, _same, _signature
from .opaque_sim_status import SIM_STACK, SIM_STACK_SIZE, SIM_ENTRY
from .provisioning import UNLOCKED_SHA256
from .sim_dma import captured_sim_frame, live_dma_snapshot, native_sim_frame
from .virtual_sim_card import live_card_snapshot


BASE = 0x80140000
STATUS_PC, DEBUG_PC, GATE_PC = 0x081A9482, 0x081A9486, 0x081A9496
FRAME_SP = 0x245D4
MAX_COMMAND_EPOCHS = 512
UNKNOWN_OFFSETS = (0, -24, -64, -68, -100)
PATH = tuple(int(value, 16) for value in '''
081a9484 081a9486 081a9488 081a948a 081a948c 081a948e 081a9490 081a9492
081ca308 081ca30a 081ca30c 081ca30e 081ca310
08127c88 08127c8a 08127c8c 08127c8e 08127c94 08127c96
081ca314 081ca316 081ca332 081d4344 081d4346 081d4348 081d434a
081d434c 081d434e 081d4354 081d4356 081ca336 081ca338 081ca33a 081ca33c
081ca33e 081ca364 081ca366 081ca368 081ca36a 081ca36c 081ca36e 081ca370
081ca372 081ca374 081ca376 081ca378 081ca37a 081ca37c 081ca37e 081ca380
0812812c 0812812e 08128130 08128132 08128134 08128136 08128138 0812813a
0812813c 0812813e 08128140 08128142 08128144 08128146 08128148 0812814a
0812814c 0812814e 08128150 08128152 08128154 08128156 08128158 0812821e
08128240 08128242 08128244 08128246 08128248 081ca384 081ca360 081ca362
081a9496
'''.split())
WINDOWS = ((0x081A9350, 0x1C0), (0x081CA308, 0x80), (0x08127C88, 0x14),
           (0x081D4344, 0x20), (0x0812812C, 0x120), (0x081A26D0, 0x48),
           (0x081133F0, 0x40), (0x080F6780, 0x48))


def _trace_epoch(row):
    """Detached latest receipt; complete source snapshots remain in the owner."""
    view = {key: deepcopy(row[key]) for key in ('entry', 'writes', 'reads', 'stores',
        'completed', 'unknown_bytes_at_archive', 'known_overwrite_bytes')}
    frame = row['frame']
    view['frame'] = frame.hex() if isinstance(frame, bytes) else frame
    view['card_history_sha256'] = _signature(row['card_proof'])
    view['dma_history_sha256'] = _signature(row['dma_proof'])
    return view


def project_trace_snapshot(state):
    """Read-only projection of an old full diagnostic event for comparison."""
    result = {key: deepcopy(value) for key, value in state.items() if key != 'previous_epochs'}
    history = state.get('previous_epochs', [])
    result['previous_epoch_count'] = len(history)
    result['last_previous_epoch'] = _trace_epoch(history[-1]) if history else None
    return result


class OpaqueSIMT0Diagnostics(OpaqueSIMDiagnostics):
    def __init__(self, firmware_data, *, memory_read, registers, card_snapshot,
                 dma_snapshot, enabled=False):
        super().__init__(firmware_data, memory_read=memory_read, registers=registers,
            sim_snapshot=card_snapshot, virtual_sim_snapshot=dma_snapshot, enabled=enabled)

    def configure_repeated_epochs(self, *, enabled=False):
        raise ValueError('SIM T0 diagnostic discard supports only the first native SELECT')

    def prepare_next_epoch(self, **kwargs):
        raise ValueError('SIM T0 diagnostic discard cannot manufacture a later command epoch')

    def _code(self):
        for address, size in WINDOWS:
            offset = address - 0x08000000
            _guard(self._ordinary(address, size) == self._image[offset:offset + size],
                   'native first SELECT, logger, filter or callers changed')

    def _prefix(self,epoch):
        card, dma = self._sim(), self._virtual()
        if epoch >= 2:
            header=card.get('tx') if type(card) is dict else None
            serial=epoch+1
            _guard(3 <= serial <= MAX_COMMAND_EPOCHS and type(header) is list and len(header) == 5
                and all(type(v) is int and 0 <= v <= 255 for v in header)
                and header[0] == 0xA0 and 1 <= header[4] <= 255
                and _matches(card,dict(enabled=True,firmware_sha256=UNLOCKED_SHA256,
                    native_control_read_issued=True,activation_epoch_started=True,
                    board_store_validated=True,global_store_observed=True,sequence_pending=False,
                    irq_asserted=False,powered=True,atr_events=2,atr_hex='3b00',
                    data_writes=5*serial,t0_commands=epoch,deactivations=1,rx=[],wire_remaining=0,
                    pending_kind=None,next_deadline=None))
                and _matches(card.get('registers'),{'0x80140000':1,'0x80140004':0x2C3,
                    '0x80140010':0x19C,'0x80140064':header[4]})
                and _matches(card.get('card'),dict(transactions=epoch,resets=2,inserted=True))
                and card.get('dma_request',{}).get('legacy_activation',{}).get('phase') == 'atr-published',
                'later diagnostic requires the continuously observed second ATR and fresh native command header')
            records=dma.get('captured_writes') if type(dma) is dict else None
            completed=dma.get('completed_transfers') if type(dma) is dict else None
            _guard(_matches(dma,dict(enabled=True,firmware_sha256=UNLOCKED_SHA256,
                    configured=True,sequence_pending=False,captured_configuration_writes=3*serial,
                    accepted_starts=epoch,active_transfer=None,next_deadline=None))
                and type(records) is list and len(records)==3*serial
                and type(completed) is list and len(completed)==epoch
                and _matches(records[-3],dict(command_serial=serial,header=bytes(header).hex()))
                and completed[-1].get('stop_pc') == 0x08187C48
                and completed[-1].get('ack_pc') == 0x08187C4E
                and completed[-1].get('next_command_setup',{}).get('configure_ack_pc') == 0x08187C4E
                and completed[-1]['next_command_setup'].get('command_serial') == serial
                and completed[-1]['next_command_setup'].get('header') == bytes(header).hex(),
                'later diagnostic lacks all prior transfers and its own three actual unstarted DMA stores')
            return deepcopy(card),deepcopy(dma)
        _guard(_matches(card, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            native_control_read_issued=True, activation_epoch_started=True,
            board_store_validated=True, global_store_observed=True,
            sequence_pending=False, irq_asserted=False, powered=True, atr_events=1,
            atr_hex='3b00', data_reads=2, data_writes=5*(epoch+1), t0_commands=epoch,
            deactivations=0, rx=[], tx=[0xA0, 0xC0 if epoch else 0xA4, 0, 0, 22 if epoch else 2],
            wire_remaining=0, pending_kind=None, next_deadline=None))
            and _matches(card.get('registers'), {'0x80140000': 1, '0x80140004': 0x283,
                '0x80140010': 0x19C, '0x80140060': 0x1A4 if epoch else 0, '0x80140064': 22 if epoch else 2})
            and _matches(card.get('card'), dict(transactions=epoch, resets=1, inserted=True))
            and (not epoch or card['card'].get('selected') == '0x7f20'),
            'the actual consumed ATR and first five-byte SELECT header are required')
        records = [dict(address=a, width=4, value=v, pc=p) for a, v, p in (
            (0x8003052C, 0x2476D, 0x080DC22A), (0x80030514, 0x14, 0x080DC3BC),
            (0x80030510, 2, 0x080DC3C0))]
        if epoch:
            records += [dict(address=a,width=4,value=v,pc=p) for a,v,p in (
                (0x8003052C,0x247A8,0x080DC24C),(0x80030514,0x40018,0x080DC3BC),
                (0x80030510,22,0x080DC3C0))]
        actual_records=dma.get('captured_writes') if type(dma) is dict else None
        _guard(_matches(dma, dict(enabled=True, firmware_sha256=UNLOCKED_SHA256,
            configured=True, sequence_pending=False, captured_configuration_writes=3*(epoch+1),
            accepted_starts=epoch,
            registers=({'0x8003052c': 0x247A8, '0x80030514': 0x40018, '0x80030510': 22,
                        '0x80030518':0} if epoch else
                       {'0x8003052c': 0x2476D, '0x80030514': 0x14, '0x80030510': 2})))
            and type(actual_records) is list and len(actual_records) == len(records)
            and all(_matches(actual,want) for actual,want in zip(actual_records,records)),
            'the actual three-store DMA5 configuration without any start is required')
        if epoch:
            completed=dma.get('completed_transfers')
            _guard(type(completed) is list and len(completed) == 1 and dma.get('active_transfer') is None
                and dma.get('next_deadline') is None
                and _matches(completed[0],dict(payload='7f20',byte_count=2,control=0x14,
                    stop_pc=0x08187C48,ack_pc=0x08187C4E,next_setup_stop_pc=0x08187C48,
                    next_setup_ack_pc=0x08187C4E,next_configure_stop_pc=0x08187C48,
                    next_configure_ack_pc=0x08187C4E)),
                'GET RESPONSE debug cannot reuse an incomplete first SELECT/stop/configure history')
        return deepcopy(card), deepcopy(dma)

    def _begin(self, sp):
        card=self._sim()
        epoch=card.get('t0_commands') if type(card) is dict else None
        _guard(type(epoch) is int and 0 <= epoch < MAX_COMMAND_EPOCHS,
               'diagnostic command serial is untyped or outside its finite scope')
        _guard(type(sp) is int and not sp&3 and SIM_STACK<=sp-100 and sp+0xA0<=SIM_STACK+SIM_STACK_SIZE
            and (epoch>=4 or sp==FRAME_SP) and (not self._issued or
            self._completed and epoch == self._epoch_id+1 and len(self._epoch_records) == self._epoch_id
            and not self._unknown and self._known_overwrite_bytes == 10*epoch)
            and (self._issued or epoch == 0),
            'every diagnostic needs its fresh next command and all prior unknown stack bytes genuinely overwritten')
        proof,dma=self._prefix(epoch)
        command,length=proof['tx'][1],proof['tx'][4]
        if epoch >= 2:
            setup=dma['completed_transfers'][-1]['next_command_setup']
            pointer,receive=setup['header_address'],setup['receive_length']
            header_length=5 if receive else 5+length
            _guard(sp==captured_sim_frame(setup),'logger does not use its actual earlier native setup frame')
            if epoch>=4:
                _guard(setup.get('native_frame')==native_sim_frame(self._ordinary,self._image,sp,receive!=0,command),
                       'later logger lost its actual registered-task/immediate-caller proof')
        else:
            pointer,receive,header_length=(0x2468C,22,5) if epoch else (0x24768,0,7)
        ins=command if receive else command|0x100
        entry = tuple(self._regs(n) for n in range(15))
        # The pinned logger path never accesses IP. Preserve the actual caller
        # scratch register through the gate for registered later command frames.
        ip = entry[12] if epoch >= 4 and type(entry[12]) is int and 0 <= entry[12] <= 0xFFFFFFFF else 0x08192AC5
        expected = (BASE + 0x60, header_length, length,
                    0x081CA385, 0x42EEC, pointer,receive, 0, 0, 0, SIM_STACK, 0x2485C, ip, sp, 0x081CA385)
        _guard(_same(entry, expected) and type(self._regs(15)) is int
            and self._regs(15) == STATUS_PC, 'first SELECT native registers changed')
        task = self._ordinary(self._word(0x40006594), 0x60)
        word = lambda n: int.from_bytes(task[n:n + 4], 'little')
        _guard(word(0xC) == 0x5441534B and task[0x10:0x14] == b'SIM\0'
            and word(0x24) == SIM_STACK and word(0x30) == SIM_STACK_SIZE and word(0x5C) == SIM_ENTRY
            and all(self._word(sp + offset) == value for offset, value in (
                (4,receive),(8,header_length),(0xC,receive),
                (0x10,0xA0),(0x14,command),(0x18,length),(0x28,ins),
                (0x54,0x081A2715),(0x9C,setup['native_frame']['outer_return']if epoch>=4
                    else 0x080F6835 if receive else 0x080F67C3)))
            and self._ordinary(pointer,5) == bytes(proof['tx']),
            'native SIM task, SELECT payload or saved callers changed')
        if epoch<4:_guard(self._word(sp+0x74)==0x0811342B,'original fixed-depth outer caller changed')
        if epoch < 2:
            _guard(self._ordinary(pointer,5 if epoch else 7) == bytes.fromhex(
                'a0c0000016' if epoch else 'a0a40000027f20'),
                'the original finite SELECT payload or GET RESPONSE header changed')
        self._code()
        self._trace_filter()
        frame = self._ordinary(sp + 0x1C, 0x84)
        if epoch:
            self._epoch_records.append(dict(entry=self._entry,frame=self._frame,
                card_proof=deepcopy(self._proof),dma_proof=deepcopy(self._virtual_proof),
                writes=self._writes,reads=self._reads,stores=self._write_index,completed=self._completed,
                unknown_bytes_at_archive=sorted(self._unknown),known_overwrite_bytes=self._known_overwrite_bytes))
        self._epoch_id=epoch
        self._sp, self._entry, self._proof, self._virtual_proof, self._frame = sp, entry, proof, dma, frame
        self._writes = self._expected_writes()
        self._issued, self._step, self._last_pc, self._reads = True, 0, STATUS_PC, 1
        self._write_index=0
        self._total_reads += 1

    def _expected_writes(self,*,epoch=None,entry=None,card_proof=None):
        epoch=self._epoch_id if epoch is None else epoch
        entry=self._entry if entry is None else entry
        proof=self._proof if card_proof is None else card_proof
        command,length=proof['tx'][1],proof['tx'][4]
        receive,header_length=entry[6],entry[1]
        records = [(0x081A9484, 0, 0)]
        records += [(0x081CA308, -36 + 4*n, value) for n, value in enumerate(
            (8, 0x9000F6, 0x08233198, 0, *entry[4:8], 0x081A9497))]
        records += [(pc, offset, value) for pc, offset, value in (
            (0x081CA36A, -52, receive), (0x081CA36E, -48, 0xA0), (0x081CA370, -44, command),
            (0x081CA372, -40, length), (0x081CA374, -60, receive), (0x081CA376, -56, header_length),
            (0x081CA378, -64, 0))]
        records += [(0x0812812C, -80 + 4*n, value) for n, value in enumerate(
            (8, 0x9000F6, 0x08233198, 0))]
        records += [(0x08128130, -100 + 4*n, value) for n, value in enumerate(
            (0, 0xA0, command, length, 0x081CA385))]
        return tuple((pc, entry[13] + offset, 4, value) for pc, offset, value in records)

    def read_override(self, address, width, *, pc, sp=None, r2=None):
        if not self.enabled:
            return None
        if not self.sequence_pending and address == BASE + 0x74 and pc == STATUS_PC:
            _guard(type(address) is int and type(width) is int and width == 2
                and type(pc) is int, 'the exact first debug halfword read is required')
            self._begin(sp)
            return 0
        if self.sequence_pending and address in (BASE + 0x70, BASE + 0x74):
            _guard(type(address) is int and type(width) is int and width == 2
                and type(pc) is int and pc == DEBUG_PC == self._last_pc == self._regs(15)
                and sp == self._regs(13) == self._sp and address == BASE + 0x70 and self._reads == 1,
                'only the exact following opaque debug halfword is supported')
            self._reads = 2
            self._total_reads += 1
            return 0
        return None  # In particular, the essential +74 consumer at 081A94B0 stays strict.

    def _apply_native_write_uncertainty(self, address, size):
        target = {address, address + 1} if address - self._sp in UNKNOWN_OFFSETS else set()
        released = self._overlap(address, size) - target
        self._unknown.difference_update(released)
        self._known_overwrite_bytes += len(released)
        self._unknown.update(target)

    def observe_instruction(self, pc, *, r0=None, r1=None, r2=None, cpsr=None, sp=None):
        if not self.sequence_pending:
            return
        _guard(type(pc) is int and pc == PATH[self._step] and self._regs(15) == pc,
               'native disabled first-SELECT logger path diverged')
        _guard(self._write_index == len(self._writes) or self._writes[self._write_index][0] != self._last_pc,
               'an actual logger stack store was not observed')
        _guard(not self._read_permits, 'an allowed opaque stack copy was not observed')
        _guard(_same(live_card_snapshot(self._sim), self._proof)
               and _same(live_dma_snapshot(self._virtual), self._virtual_proof),
               'card or DMA history changed during the diagnostic window')
        self._last_pc = pc
        offsets = {0x081CA368: 0, 0x081CA37A: -24, 0x08128242: -100}
        if pc in offsets:
            self._read_permits = {(self._sp + offsets[pc], 4)}
        if pc == GATE_PC:
            self._code()
            self._trace_filter()
            expected = list(self._entry)
            expected[:4] = (0x12, 0, 1, 0x081CA385)
            current = tuple(self._regs(n) for n in range(15))
            _guard(_same(current, tuple(expected)) and type(cpsr) is int
                and cpsr & 0xF00000FF == 0x40000033 and sp == self._sp
                and self._reads == 2 and self._write_index == len(self._writes)
                and self._ordinary(self._sp + 0x1C, 0x84) == self._frame,
                'logger return failed to discard the scalar registers/flags')
            self._step, self._completed = None, True
        else:
            self._step += 1

    def validate_state(self):
        _guard(type(self._issued) is bool and type(self._completed) is bool and not self.sequence_pending
            and not self._read_permits and type(self._unknown) is set
            and type(self._epoch_id) is int and 0 <= self._epoch_id < MAX_COMMAND_EPOCHS
            and type(self._epoch_records) is list and len(self._epoch_records) == self._epoch_id
            and type(self._known_overwrite_bytes) is int and self._known_overwrite_bytes >= 0
            and all(type(a) is int and SIM_STACK <= a < SIM_STACK + SIM_STACK_SIZE for a in self._unknown),
            'incomplete persistent diagnostic ownership')
        if not self._issued:
            _guard(not self._completed and self._sp is None and self._reads == self._write_index == 0
                and not self._unknown and self._proof is None and self._virtual_proof is None,
                'unissued diagnostic owner contains history')
        else:
            _guard(self._completed and type(self._sp)is int and not self._sp&3
                and SIM_STACK<=self._sp-100 and self._sp+0xA0<=SIM_STACK+SIM_STACK_SIZE
                and (self._epoch_id>=4 or self._sp==FRAME_SP) and self._entry[13]==self._sp
                and self._reads == 2 and self._write_index == 26
                and self._writes == self._expected_writes() and type(self._proof) is dict
                and type(self._virtual_proof) is dict
                and type(self._frame) is bytes and len(self._frame) == 0x84
                and len(self._unknown) + self._known_overwrite_bytes == 10*(self._epoch_id+1)
                and self._unknown <= {self._sp + n + b for n in UNKNOWN_OFFSETS for b in (0, 1)},
                'completed diagnostic owner lost native stores or uncertainty')
        for epoch,old in enumerate(self._epoch_records):
            fields={'entry','frame','card_proof','dma_proof','writes','reads','stores','completed',
                    'unknown_bytes_at_archive','known_overwrite_bytes'}
            _guard(type(old) is dict and set(old) == fields and _matches(old,dict(reads=2,stores=26,
                completed=True,unknown_bytes_at_archive=[],known_overwrite_bytes=10*(epoch+1)))
                and type(old['entry']) is tuple and len(old['entry']) == 15
                and type(old['frame']) is bytes and len(old['frame']) == 0x84
                and type(old['card_proof']) is dict and type(old['dma_proof']) is dict
                and old['writes'] == self._expected_writes(epoch=epoch,entry=old['entry'],card_proof=old['card_proof']),
                'an earlier diagnostic epoch was lost or reinterpreted')

    def snapshot(self):
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='OPAQUE DISCARD ONLY: first SELECT +74/+70 diagnostics through exact disabled logger',
            issued=self._issued, completed=self._completed, sequence_pending=self.sequence_pending,
            first_read_pc=STATUS_PC, second_read_pc=DEBUG_PC, gate_pc=GATE_PC, frame_sp=self._sp,
            admitted_opaque_reads=self._total_reads, stack_writes_observed=self._total_writes,
            expected_stack_writes=len(self._writes)*(self._epoch_id+1), unknown_range=list(self.unknown_range),
            unknown_bytes=sorted(self._unknown), known_overwrite_bytes=self._known_overwrite_bytes,
            card_history_sha256=_signature(self._proof) if self._proof is not None else None,
            dma_history_sha256=_signature(self._virtual_proof) if self._virtual_proof is not None else None,
            physical_debug_registers='UNKNOWN; no semantic value, success, timer, FIFO, IRQ or completion supplied',
            essential_status_consumer='081A94B0 remains diagnostic; no later command epoch admitted')
        if self._epoch_id:
            history=[{key:(value.hex() if key == 'frame' else deepcopy(value))
                      for key,value in row.items()} for row in self._epoch_records]
            state.update(current_command_epoch=self._epoch_id,previous_epochs=history,
                policy='OPAQUE DISCARD ONLY: first SELECT and fresh GET RESPONSE diagnostics through exact disabled logger')
        if self._epoch_id >= 2:
            state['policy']='OPAQUE DISCARD ONLY: bounded fresh native T0 command diagnostics; all earlier epochs retained'
            state['essential_status_consumer']='081A94B0 remains diagnostic; native R7 must skip it'
        return state

    def trace_snapshot(self):
        # Build current metadata directly. Do not construct/copy the complete
        # historical epochs just to discard them in a trace sink.
        state = dict(enabled=self.enabled, firmware_sha256=UNLOCKED_SHA256,
            policy='OPAQUE DISCARD ONLY: first SELECT +74/+70 diagnostics through exact disabled logger',
            issued=self._issued, completed=self._completed, sequence_pending=self.sequence_pending,
            first_read_pc=STATUS_PC, second_read_pc=DEBUG_PC, gate_pc=GATE_PC, frame_sp=self._sp,
            admitted_opaque_reads=self._total_reads, stack_writes_observed=self._total_writes,
            expected_stack_writes=len(self._writes)*(self._epoch_id+1), unknown_range=list(self.unknown_range),
            unknown_bytes=sorted(self._unknown), known_overwrite_bytes=self._known_overwrite_bytes,
            card_history_sha256=_signature(self._proof) if self._proof is not None else None,
            dma_history_sha256=_signature(self._virtual_proof) if self._virtual_proof is not None else None,
            physical_debug_registers='UNKNOWN; no semantic value, success, timer, FIFO, IRQ or completion supplied',
            essential_status_consumer='081A94B0 remains diagnostic; no later command epoch admitted')
        if self._epoch_id:
            state.update(current_command_epoch=self._epoch_id,
                policy='OPAQUE DISCARD ONLY: first SELECT and fresh GET RESPONSE diagnostics through exact disabled logger')
        if self._epoch_id >= 2:
            state['policy']='OPAQUE DISCARD ONLY: bounded fresh native T0 command diagnostics; all earlier epochs retained'
            state['essential_status_consumer']='081A94B0 remains diagnostic; native R7 must skip it'
        state['previous_epoch_count'] = len(self._epoch_records)
        state['last_previous_epoch'] = _trace_epoch(self._epoch_records[-1]) if self._epoch_records else None
        return state
