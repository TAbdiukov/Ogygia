"""Ordered resources for fresh native audio epochs; no request reconstruction.

Construction and routing never execute a guest callback. Only an actual native
pre-store instruction can prospectively add the next independent request owner.
"""
from dataclasses import dataclass

from phoneemu.errors import Trap
from .audio_runtime_factory import followup_resources
from .native_audio_programming_epoch import NativeAudioProgrammingEpoch
from .virtual_keytone_epoch import VirtualKeytoneEpoch
from .opaque_audio_off_cycle import OpaqueDSPAudioOffCycle
from .virtual_wt_stop_cycle import VirtualWTStopCycle
from .virtual_wt_stop_service import STOP_PC, _digest


ALIASES = dict(stop='virtual_wt_stop_cycle',off='opaque_audio_off_cycle',
    shutdown='analog_shutdown_epoch',program='native_audio_programming_epoch',
    tone='virtual_keytone_epoch',power='keytone_power_output_epoch')


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 audio epoch manager: '+detail)


@dataclass
class AudioEpoch:
    serial:int
    stop:object
    off:object
    shutdown:object
    program:object
    tone:object
    power:object


class AudioRuntimeEpochManager:
    """Retain every actor; the core may expose the last row through its aliases."""
    hook_pcs=tuple(sorted(set((*VirtualWTStopCycle.hook_pcs,
        *NativeAudioProgrammingEpoch.hook_pcs,*VirtualKeytoneEpoch.hook_pcs))))

    def __init__(self,machine,*,seed_stop,seed_off,seed_shutdown,seed_program,
                 seed_tone,seed_power,enabled=False):
        if type(enabled) is not bool:raise ValueError('Audio epoch enable must be boolean')
        self._machine=machine
        self.enabled=enabled
        self.epochs=[AudioEpoch(4,seed_stop,seed_off,seed_shutdown,seed_program,seed_tone,seed_power)]
        self._validate_rows()

    @property
    def active(self):
        self._validate_rows()
        return self.epochs[-1]

    def _validate_rows(self):
        _guard(type(self.epochs) is list and bool(self.epochs),'separate seed history is missing')
        for index,row in enumerate(self.epochs,4):
            _guard(type(row) is AudioEpoch and type(row.serial) is int and row.serial==index,
                'epoch rows are missing, duplicated or reordered')
            for name in ALIASES:
                actor=getattr(row,name)
                _guard(type(getattr(actor,'cycle_serial',None)) is int
                    and actor.cycle_serial==index+(name=='program'),
                    'actor does not belong to its independent native epoch')

    def adopt_aliases(self):
        """Host references only; a loader must first validate its alias graph."""
        row=self.active
        for field,alias in ALIASES.items():setattr(self._machine,alias,getattr(row,field))

    def _fixed_stops(self):
        m=self._machine
        return (m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,m.virtual_third_wt_stop_service)

    def _fixed_starts(self):
        m=self._machine
        return (m.virtual_keytone_start,m.virtual_second_keytone_start,m.virtual_keytone_cycle)

    def _construct_next(self):
        """Create unissued resources; the caller must establish a real pre-store."""
        m=self._machine;serial=self.active.serial+1
        stops=(*self._fixed_stops(),*(row.stop for row in self.epochs))
        starts=(*self._fixed_starts(),*(row.tone for row in self.epochs))
        stop=VirtualWTStopCycle(m.firmware.data,memory_read=m.read,registers=lambda n:m.cpu.reg(n),
            completed_stop_snapshots=tuple(actor.snapshot for actor in stops),
            completed_start_snapshots=tuple(actor.snapshot for actor in starts),
            initial_ack_snapshot=m.virtual_initial_playback_ack.snapshot,
            programming_snapshot=self.active.program.snapshot,
            analog_power_snapshot=m.analog_audio_power_request.snapshot,
            afe_start_snapshot=m.afe_pending_audio_start.snapshot,
            vbi_snapshot=m.vbi_pending_audio_notification.snapshot,
            sherif_snapshot=m.board.sherif.snapshot,
            authored_word=lambda address:(m.board.sherif.known_words.get(address),m.board.sherif.word_known_mask(address)),
            device_clock=m.device_clock,on_irq=m.publish_wt_stop_cycle_irq,enabled=self.enabled)
        clears=(m.opaque_audio_off_control,m.opaque_second_audio_off_control,m.opaque_third_audio_off_control,
            *(row.off for row in self.epochs))
        off=OpaqueDSPAudioOffCycle(m.firmware.data,cycle_serial=serial,memory_read=m.read,
            registers=lambda n:m.cpu.reg(n),sherif_snapshot=m.board.sherif.snapshot,
            record_partial=lambda **kw:m.board.sherif.record_audio_ctrl2_cycle_clear(cycle_serial=serial,
                request_sha256=_digest(stop.snapshot()['request']),**kw),
            word_known_mask=m.board.sherif.word_known_mask,stop_snapshot=stop.snapshot,
            prior_clear_snapshots=tuple(actor.snapshot for actor in clears),enabled=True)
        shutdown,program,tone,power=followup_resources(m,serial=serial,stop=stop,off=off,
            previous_shutdowns=(m.analog_shutdown_output_cycle,*(row.shutdown for row in self.epochs)),
            previous_programs=(m.native_audio_programming_cycle,*(row.program for row in self.epochs)),
            previous_stops=stops,previous_starts=starts)
        return AudioEpoch(serial,stop,off,shutdown,program,tone,power)

    def _next_pre_store(self,pc):
        if not self.enabled or pc!=STOP_PC:return False
        current=self.active
        if current.stop.snapshot().get('recorded_native_stop_requests')!=1:return False
        tone=current.tone.snapshot()
        if not (tone.get('issued_start_replies')==1 and tone.get('issued_test_inputs')==2
                and tone.get('recorded_native_requests')==1
                and type(tone.get('start_reply')) is dict and tone.get('sequence_pending') is False):
            return False
        # The complete original WT guard verifies code, current playing3/stop0,
        # pre-store registers/frame, every preceding budget and native queues.
        # Its tentative state is discarded on failure; no input is issued here.
        candidate=self._construct_next()
        _guard(candidate.stop.observe_native_instruction(pc) is True,
            'new owner did not accept the actual fresh pre-store instruction')
        self.epochs.append(candidate)
        self.adopt_aliases()
        return True

    def observe_native_instruction(self,pc):
        if type(pc) is not int:raise ValueError('Native audio observer PC must be integer')
        if self._next_pre_store(pc):return True
        row=self.active;accepted=False
        for actor in (row.stop,row.program,row.tone):
            if pc in actor.hook_pcs:
                accepted=bool(actor.observe_native_instruction(pc)) or accepted
        return accepted

    def observe_native_store(self,address,width,value,*,pc,sp=None):
        accepted=False
        for row in self.epochs[:-1]:
            # A retired request owns its captured byte even after the player
            # allocation is reused. Do not consult today's registration/RAM,
            # or assume that every epoch used the legacy player's address.
            request=row.stop._request
            stop_byte=request.get('address') if type(request) is dict else None
            _guard(type(stop_byte) is int,'retired owner lost its captured stop byte')
            if address<=stop_byte<address+width:
                accepted=bool(row.stop.observe_native_store(address,width,value,pc=pc,sp=sp)) or accepted
        row=self.active
        for actor in (row.stop,row.program):
            accepted=bool(actor.observe_native_store(address,width,value,pc=pc,sp=sp)) or accepted
        return accepted

    def observe_sherif_write(self,address,width,value,*,pc,sp=None):
        """After one authoritative accepted store, update every real cursor once."""
        accepted=False
        for row in self.epochs:
            for actor in (row.program,row.tone):
                accepted=bool(actor.observe_native_request(address,width,value,pc=pc,sp=sp)) or accepted
        return accepted

    def next_deadline(self):
        return self.active.stop.next_deadline() if self.enabled else None

    def advance(self,now=None):
        return self.active.stop.advance(now) if self.enabled else False

    def scaffold_for_restore(self,epoch_count):
        """Fresh loader scaffolds only; decoded archives must supply all history."""
        if type(epoch_count) is not int or epoch_count<1:raise ValueError('Exact positive epoch count required')
        _guard(len(self.epochs)==1,'restore scaffolding cannot replace retained epochs')
        row=self.active
        _guard(all(getattr(actor,'_request',None) is None for actor in (row.stop,row.program,row.tone))
            and getattr(row.stop,'_pre',None) is None and getattr(row.tone,'_idle',None) is None
            and not row.off._issued and not row.shutdown._issued
            and not row.program._fir._writes,
            'restore scaffolding requires pristine constructor resources, never a held runtime request')
        while len(self.epochs)<epoch_count:self.epochs.append(self._construct_next())
        # No automatic adoption: a loader first checks the archive alias graph,
        # then points its private replacement at the matching decode scaffolds.

    def snapshot(self):
        self._validate_rows()
        return dict(enabled=self.enabled,epoch_count=len(self.epochs),active_serial=self.active.serial,
            epochs=[dict(serial=row.serial,**{name:getattr(row,name).snapshot() for name in ALIASES}) for row in self.epochs])

    def trace_snapshot(self):
        row=self.active
        return dict(enabled=self.enabled,epoch_count=len(self.epochs),active_serial=row.serial,
            active_stop_requests=int(row.stop._request is not None),active_stop_notifications=row.stop._event,
            active_start_replies=int(row.tone._reply is not None))
