"""Separate default-off Feeling_Off idle0/native-wait/start2 convention.

The actual MCU authors1. No earlier request is adopted, no old audio budget
is reset and no DSP execution, sample, IRQ or physical readiness is implied.
"""
from copy import deepcopy
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256
from .virtual_keytone_start import (VirtualKeytoneStart, ADDRESS, IDLE_PC, REQUEST_PC,
    POLL_PC, SLEEP_CALL, SLEEP_RETURN, FRAME_SP, MED_TCB, CODE_WINDOWS, SAVED_RETURNS, _digest)
from .virtual_second_keytone_start import VirtualSecondKeytoneStart, REQUEST_COMMIT


def guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual Feeling_Off start: ' + detail)


def matches(record, expected):
    return type(record) is dict and all(type(record.get(key)) is type(value) and record[key] == value
                                       for key,value in expected.items())


class VirtualShutdownAudioStart(VirtualSecondKeytoneStart):
    hook_pcs = (REQUEST_PC, REQUEST_COMMIT, SLEEP_CALL, SLEEP_RETURN)

    def __init__(self, image, *, memory_read, registers, authored_word, sherif_snapshot,
                 sherif_write_count, programming_snapshot, prior_histories, analog_power_snapshot,
                 shutdown_zero_snapshot, virtual_off_snapshot, afe_clear_snapshot,
                 initial_ack_snapshot, afe_start_snapshot, device_clock, enabled=False):
        callbacks=(programming_snapshot,prior_histories,analog_power_snapshot,shutdown_zero_snapshot,
                   virtual_off_snapshot,afe_clear_snapshot,sherif_write_count)
        if any(not callable(fn) for fn in callbacks):
            raise ValueError('Feeling_Off start requires actual independent output/history/cursor owners')
        VirtualKeytoneStart.__init__(self,image,memory_read=memory_read,registers=registers,
            authored_word=authored_word,sherif_snapshot=sherif_snapshot,
            second_vbi_snapshot=programming_snapshot,operation_snapshot=programming_snapshot,
            med_cycle_snapshot=programming_snapshot,second_fir_snapshot=programming_snapshot,
            afe_start_snapshot=afe_start_snapshot,initial_ack_snapshot=initial_ack_snapshot,
            wt_stop_snapshot=programming_snapshot,device_clock=device_clock,
            sherif_write_count=sherif_write_count,enabled=enabled)
        self._program,self._prior,self._analog,self._zero,self._off,self._clear=callbacks[:6]
        self._pre=self._accepted_request=self._request_commit=None
        self._power_snapshot=None
        self._stop_snapshot=None
        self._final_afe=None

    def configure_final_afe_successor(self,callback):
        if not callable(callback)or self._final_afe is not None:raise ValueError('Final AFE successor must be independently bound once')
        self._final_afe=callback

    def configure_native_stop(self,callback):
        if not callable(callback) or self._stop_snapshot is not None:
            raise ValueError('Feeling_Off start requires one independent later native stop owner')
        self._stop_snapshot=callback

    def _stop_receipt(self):
        receipt=self._stop_snapshot() if self._stop_snapshot is not None else None
        if receipt is not None:
            from .virtual_shutdown_wt_stop import checked_retirement
            checked_retirement(receipt)
            guard(receipt['source_start_request_sha256']==_digest(self._request),
                  'later stop belongs to another resource99 start')
        return receipt

    def configure_power_output(self,callback):
        if not callable(callback) or self._power_snapshot is not None:
            raise ValueError('Feeling_Off start requires one independent actual power-output owner')
        self._power_snapshot=callback

    def _power_receipt(self):
        state=self._power_snapshot() if self._power_snapshot is not None else None
        if state is None:return None,None
        guard(type(state)is dict and set(state)=={'output','retained_zero'},'mixed power-output owner view')
        output=state['output']
        if output.get('captured_request') is None:
            guard(state['retained_zero']is None and output.get('mcu_shutdown_audio_ff_requests')==0,
                  'unissued power output contains authority')
            return None,None
        request=output.get('captured_request');proof=request.get('proof')if type(request)is dict else None
        guard(matches(output,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False,
                mcu_shutdown_audio_ff_requests=1,representative=31,known_mask=31,unknown_mask=0xFFE0))
            and matches(request,dict(address=0x80500208,width=2,value=0xFF,pc=0x080D8EAA))
            and type(proof)is dict and proof.get('start_request_sha256')==_digest(self._request)
            and proof.get('native_sleep_call_sha256')==_digest(self._sleep_call)
            and self._request is not None and self._sleep_call is not None
            and self._pre is not None and self._request_commit is not None,
            'later queue authority lacks this real continuously observed resource99 request and first wait')
        return request,state['retained_zero']

    def _ready(self):
        program = self._program()
        serial = program.get('cycle_serial')
        return type(serial) is int and serial >= 5 and matches(program,dict(phase='complete',completed=True))

    def _pending_ff_proof(self,*unused):return None

    def _predecessors(self,*,after_request=False):
        program,prior,analog,zero,off,clear,initial,afe=(self._program(),self._prior(),self._analog(),
            self._zero(),self._off(),self._clear(),self._initial(),self._afe())
        if self._final_afe is not None:
            from .shutdown_final_cleanup import retained_afe_view
            afe,_=retained_afe_view(afe,afe.get('shared_operation_bus_word'),self._final_afe())
        receipt=self._stop_receipt()
        if receipt is not None:
            from .virtual_shutdown_wt_stop import retained_stop_view,retained_start_view
            prior=deepcopy(prior)
            prior['stops']=[retained_stop_view(row,receipt)for row in prior['stops']]
            prior['starts']=[retained_start_view(row,receipt)for row in prior['starts']]
            initial=retained_start_view(initial,receipt)
        _,successor=self._power_receipt()
        from .analog_shutdown_audio_ff import retained_zero_view
        analog,_=retained_zero_view(analog,analog.get('authored_configuration_word'),successor)
        common=dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,sequence_pending=False)
        serial = program.get('cycle_serial')
        guard(type(serial) is int and serial >= 5 and matches(program,common|dict(phase='complete',completed=True,
                invalidating_native_observation=None))
            and matches(program.get('shutdown_asset'),dict(resource_id=0x99,resource_name='Feeling_Off_mid',
                asset_address=0x0828AC8E,asset_size=0x355,smf_track_count=7,native_argument=2))
            and matches(program.get('captured_native_request'),dict(
                source='continuously-observed-native-shutdown-asset-first-FIR-store',cycle_serial=serial)),
            'the distinct real resource99 programming request is incomplete or changed')
        notification=program.get('captured_notification');proof=notification.get('proof') if type(notification) is dict else None
        guard(matches(notification,dict(address=0x80320004,width=2,value=0x838,pc=0x08184B86))
            and matches(proof,dict(cycle_serial=serial,retained_mcu_playback_control=3))
            and all(proof.get(key) == _digest(program.get(source)) for key,source in
                (('request_sha256','captured_native_request'),('enqueue_sha256','captured_am_enqueue'),
                 ('dequeue_sha256','captured_am_dequeue'),('fir_sha256','fir'),('med_sha256','med'),
                 ('operation_sha256','operation')))
            and matches(program.get('operation'),dict(completed=True,source_known_bit0=0))
            and program['operation'].get('operation_partial_word') == dict(representative=1,known_mask=1,unknown_mask=0xFFFE)
            and len(proof.get('native_parameter_prefix',[])) == 9,
            'resource99 lacks its actual FIR/MED/native-queue/known0-clobber/nine-prefix/838 receipts')
        guard(type(prior) is dict and set(prior) == {'stops','starts','pending_start'}
            and type(prior['stops']) in (list,tuple) and len(prior['stops']) == serial-1
            and type(prior['starts']) in (list,tuple) and len(prior['starts']) == serial-2,
            'all previous stops and completed starts must remain independently retained')
        normalized_prior=deepcopy(prior)
        for stop in prior['stops']:
            request = stop.get('request')
            stop_byte = request.get('address') if type(request) is dict else None
            guard(matches(stop,common|dict(recorded_native_stop_requests=1,issued_notifications=7,
                    completed_native_tick_events=7,native_state2_observed=True))
                and type(stop.get('virtual_inputs')) is list and len(stop['virtual_inputs']) == 7
                and type(stop_byte) is int
                and stop.get('invalidating_stop_write') == dict(address=stop_byte,width=1,value=0,pc=0x080E8F50),
                'a prior stop budget/request was reset, reused or reinterpreted')
        invalid=dict(address=ADDRESS,width=2,value=1 if after_request else 3,
                     pc=REQUEST_PC if after_request else 0x080DCCA8)
        for index,start in enumerate(prior['starts']):
            guard(matches(start,common|dict(issued_test_inputs=2,recorded_native_requests=1,
                    issued_idle_inputs=1,issued_start_replies=1))
                and matches(start.get('invalidating_native_write'),invalid),
                'a prior completed start is missing its spent budget or real subsequent MCU write')
            normalized_prior['starts'][index].pop('invalidating_native_write',None)
            normalized_prior['starts'][index].pop('observed_absolute_writes',None)
        pending=prior['pending_start']
        guard(matches(pending,common|dict(issued_test_inputs=0,recorded_native_requests=0,
                issued_idle_inputs=0,issued_start_replies=0))
            and all(pending.get(key) is None for key in ('idle_input','request','native_request_pre',
                'accepted_native_store','native_request_commit','initial_authored_poll','native_sleep_call',
                'native_sleep_return','start_reply','invalidating_native_write')),
            'the unused Wood controller cannot create resource99 credit')
        normalized_prior['pending_start'].pop('observed_absolute_writes',None)
        guard(matches(initial,common|dict(recorded_native_requests=1,issued_test_inputs=1))
            and matches(initial.get('invalidating_native_write'),invalid)
            and matches(zero,common|dict(mcu_shutdown_zero_requests=1,representative=0,known_mask=31,unknown_mask=0xFFE0))
            and matches(off,common|dict(issued_test_inputs=1))
            and matches(clear,common|dict(completed=True,known_mask=1,unknown_mask=0xFFFE))
            and matches(afe,common|dict(mcu_start_requests=1,pending_engine_request=True,shared_operation_bus_word=1))
            and analog.get('authored_configuration_word') == 0
            and analog.get('partial_control_word') == dict(representative=0,known_mask=31,unknown_mask=0xFFE0)
            and zero.get('captured_request') == analog.get('captured_shutdown_zero'),
            'old initial/commanded-off inputs or both retained partial-control authorities changed')
        fixed_program=deepcopy(program);fixed_program.pop('observed_absolute_writes',None)
        fixed_initial=deepcopy(initial);fixed_initial.pop('invalidating_native_write',None)
        fixed_initial.pop('observed_absolute_writes',None)
        result=_digest((fixed_program,normalized_prior,analog,zero,off,clear,fixed_initial,afe))
        guard(self._parents is None or result == self._parents,
              'resource99 predecessor history changed after its selected idle test')
        return result

    def _register_queue(self,phase):
        request,_=self._power_receipt()
        if request is not None:
            guard(phase in ('sleep-return','reply')
                and self._ordinary(0x45B74,8)==bytes(8)
                and self._ordinary(0x45B7C,40)==struct.pack('<10I',*request['proof']['native_register_queue_after']),
                'captured Feeling_Off FF permits only its exact forward first-wait return/reply queue24/24')
            return
        queue = self._program().get('native_queue_baseline', {}).get('register_queue_words')
        guard(type(queue) is list and len(queue) == 10
            and self._ordinary(0x45B74,8) == bytes.fromhex('0001000000000000')
            and self._ordinary(0x45B7C,40) == struct.pack('<10I', *queue),
            'resource99 needs its actual drained shutdown-zero queue; later power outputs remain diagnostic')

    def _history(self,expected_word):
        total,recent=VirtualKeytoneStart._history(self,expected_word)
        guard(total == self._cursor(),'current native accepted-write cursor changed')
        if self._idle is None:
            program=self._program();proof=program['captured_notification']['proof']
            state=self._sherif()
            guard(total >= proof['native_prefix_final_write_count']+13
                and program.get('observed_absolute_writes') == total
                and state.get('full_known_words_sha256') == proof['sherif_known_words_sha256']
                and state.get('known_word_count') == proof['sherif_known_word_count']
                and (self._observed_total is None or self._observed_total == total),
                'idle must follow actual program13/setup stores and the continuously retained control3 map')
        return total,recent

    def _context(self,pc,sp,*,phase):
        from .analog_shutdown_queued_zero import shutdown_asset_player
        player = shutdown_asset_player(self._zero())
        guard(type(pc) is int and self._regs(15) == pc and type(sp) is int and sp == FRAME_SP
            and self._regs(13) == FRAME_SP and self._u32(0x40006594) == MED_TCB
            and self._ordinary(MED_TCB+0xC,8) == struct.pack('<I',0x5441534B)+b'MED\0'
            and self._u32(MED_TCB+0x24) == 0x274B0 and self._u32(MED_TCB+0x30) == 0xBF8,
            'resource99 start is not the actual native MED task/frame')
        expected={6:0x08247F90,7:0,10:0x274B0,11:MED_TCB-8}
        if phase=='idle':expected.update({0:0x58000440,1:1,2:1,3:1,4:0x58000400,5:0})
        elif phase in ('request','commit'):expected.update({0:1,4:0x58000400,5:0})
        elif phase=='initial-poll':expected.update({0:0x58000400,4:0x2BD,5:0})
        elif phase=='sleep-call':expected.update({0:2,4:0x2BD,5:0})
        else:expected.update({4:0x2BD,5:0 if phase=='sleep-return' else 1})
        guard(all(type(self._regs(n)) is int and self._regs(n) == value for n,value in expected.items())
            and all(self._u32(FRAME_SP+offset) == value for offset,value in SAVED_RETURNS)
            and self._ordinary(FRAME_SP+0x6C,36) == struct.pack('<9I',
                0x0828AC8E,0x355,2,0,0xFFFFFFFF,2,0,0x11,0x081B623F)
            and self._u32(FRAME_SP+0x94) == 0x10E68 and self._u32(FRAME_SP+0xA4) == 0x081B6713
            and self._ordinary(player,4) == b'\x03\0\x01\x64'
            and self._u32(FRAME_SP+0x14) == player
            and self._ordinary(0x1C9EC,12) == struct.pack('<3I',0x0828AC8E,0x355,1)
            and self._u32(0x1C54C+8) == 0x0828ACED and self._ordinary(0x1C54C+0x234,64) == bytes(64)
            and self._ordinary(0x6B63C,2) == bytes(2)
            and self._ordinary(0x96A38,8) == bytes.fromhex('0000010100010000')
            and self._ordinary(0x712C6,4) == bytes(4),
            'actual Feeling_Off asset/parser/caller/first native iteration changed')
        baseline=self._program().get('native_queue_baseline',{})
        words, cursor = baseline.get('am_words'), baseline.get('am_cursor')
        guard(type(words) is list and len(words) == 20 and type(cursor) is int
              and 0 <= cursor < 0xFFFFFFFF, 'actual AM source baseline missing')
        current=list(words);current[:4]=[0x10,0,cursor+1,cursor+1]
        slot = 4+2*(cursor&7)
        current[slot:slot+2]=[0x08184AF9,0x20040]
        guard(self._ordinary(0x45BAC,80) == struct.pack('<20I',*current),
              'current native AM25 callback is not this resource99 request')
        self._register_queue(phase)
        for address,size in (*CODE_WINDOWS,(0x081B6158,0x238)):
            offset=address-0x08000000
            guard(self._ordinary(address,size) == self._image[offset:offset+size],
                  'native idle/store/poll/Sleep2/catalog/Feeling_Off caller code changed')
        if phase in ('sleep-return','reply'):
            guard(self._ordinary(MED_TCB+0x18,1) == b'\0' and self._u32(MED_TCB+0x74) == 0
                and self._u32(MED_TCB+0x7C) == 0 and self._u32(MED_TCB+0x80) == MED_TCB,
                'actual native MED wait has not expired into a runnable task')
        frame=sha256(self._ordinary(FRAME_SP,0x60)).hexdigest()
        guard(self._frame_hash is None or frame == self._frame_hash,'actual request frame changed')
        return frame

    def observe_native_request(self,*args,**kwargs):
        accepted=super().observe_native_request(*args,**kwargs)
        if accepted:
            self._accepted_request.update(source='continuously-observed-native-feeling-off-start-store',
                                          program_serial=self._program()['cycle_serial'],resource_id=0x99)
        return accepted

    def snapshot(self):
        state=super().snapshot()
        state.update(policy='EXPLICIT VIRTUAL POLICY: one Feeling_Off idle0 and post-native-first-Sleep2 start2',
            request_scope='one resource99 shutdown sound; every earlier audio/commanded-off budget retained',
            phase='native-feeling-off-start',program_serial=self._program()['cycle_serial'],resource_id=0x99)
        return state

    def validate_state(self):
        def check(condition,detail):
            if not condition:raise ValueError('Invalid OT208 Feeling_Off start: '+detail)
        stages=(self._idle,self._pre,self._accepted_request,self._request_commit,self._request,
                self._initial_poll,self._sleep_call,self._sleep_return,self._reply)
        check(type(self.enabled) is bool and all(stage is None or type(stage) is dict for stage in stages)
            and (self.enabled or all(stage is None for stage in stages)),
            'disabled owner or native stage types changed')
        if self._idle is None:
            check(all(stage is None for stage in stages) and self._parents is self._frame_hash is self._invalidated is None,
                  'unissued controller contains reconstructed request/input history')
            return
        retired=self._stop_receipt()
        invalid_ok=self._invalidated is None or (self._reply is not None and retired is not None
            and self._invalidated==retired['native_control3']==dict(address=ADDRESS,width=2,value=3,pc=0x080DCCA8))
        check(invalid_ok and type(self._observed_total) is int
            and type(self._parents) is str and len(self._parents)==64
            and type(self._frame_hash) is str and len(self._frame_hash)==64,
            'issued idle lost its exact history/cursor/frame')
        # Request is assigned only at post-store commit; the accepted-store
        # stage and commit stage are independent and must both remain present.
        check((self._pre is not None or all(stage is None for stage in stages[2:]))
            and (self._accepted_request is not None or all(stage is None for stage in stages[3:]))
            and (self._request_commit is not None) == (self._request is not None)
            and (self._request is not None or all(stage is None for stage in stages[5:]))
            and (self._initial_poll is not None or all(stage is None for stage in stages[6:]))
            and (self._sleep_call is not None or all(stage is None for stage in stages[7:]))
            and (self._sleep_return is not None or self._reply is None),
            'native pre/store/commit/first-poll/Sleep2 stages were lost or reordered')
        if self._request is not None:
            check(self._request == self._accepted_request
                and matches(self._request,dict(source='continuously-observed-native-feeling-off-start-store',
                    program_serial=self._program()['cycle_serial'],resource_id=0x99,address=ADDRESS,width=2,value=1,pc=REQUEST_PC))
                and self._pre.get('pc') == REQUEST_PC and self._request_commit.get('pc') == REQUEST_COMMIT
                and self._pre.get('write_baseline') == self._idle.get('write_baseline')
                and self._request.get('write_ordinal') == self._idle['write_baseline']+1,
                'actual native request is not this resource99 pre/store/commit token')
        if self._sleep_return is not None:
            check(type(self._sleep_return.get('kernel_clock')) is int
                and type(self._sleep_call.get('kernel_clock')) is int
                and 2 <= ((self._sleep_return['kernel_clock']-self._sleep_call['kernel_clock'])&0xFFFFFFFF) < 0x80000000,
                'start reply lacks the real first native Sleep2 interval')
        if self._reply is not None:
            check(matches(self._reply,dict(address=ADDRESS,width=2,value=2,pc=POLL_PC,iteration=1))
                and self._reply.get('request_write_ordinal') == self._request['write_ordinal'],
                'the single reply belongs to another request or poll iteration')
        try:self._predecessors(after_request=self._accepted_request is not None)
        except Trap as error:raise ValueError(str(error)) from error
