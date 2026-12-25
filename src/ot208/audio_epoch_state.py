"""Archive graph and ownership validation for separately retained audio epochs."""
from copy import deepcopy

from .audio_runtime_epochs import AudioEpoch,ALIASES
from .analog_audio_power_request import keytone_wait_timer_pair_matches
from .virtual_wt_stop_service import _digest
from .wt_tone_off_completion import validate_pending_tone_completion
from .wt_call_stop_context import ready_for_followup

ACTOR_CLASSES=dict(stop='virtual_wt_stop_cycle.VirtualWTStopCycle',off='opaque_audio_off_cycle.OpaqueDSPAudioOffCycle',
    shutdown='analog_shutdown_cycle.AnalogShutdownCycle',program='native_audio_programming_epoch.NativeAudioProgrammingEpoch',
    tone='virtual_keytone_epoch.VirtualKeytoneEpoch',power='keytone_power_output_epoch.KeytonePowerOutputEpoch')


def require(condition,detail):
    if not condition:raise ValueError('Invalid OT208 audio epochs: '+detail)


def ref(value,nodes,*,cls=None,kind=None):
    require(type(value) is dict and set(value)=={'ref'} and type(value['ref']) is int
        and 0<=value['ref']<len(nodes),'missing or malformed graph reference')
    node=nodes[value['ref']]
    require(type(node) is dict and (cls is None or node.get('cls')==cls)
        and (kind is None or node.get('kind')==kind),'graph resource has another type')
    return value['ref'],node


def prepare_scaffolds(machine,manifest,additions):
    nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
    manager=machine.audio_runtime_epochs
    if 'audio_runtime_epochs' not in root:
        require('audio_runtime_epochs' in additions,'current archive dropped its manager history')
        machine._state_restore_contract['legacy_audio_manager']=True
        return
    value=root['audio_runtime_epochs']
    if value is None:
        require(manager is None and all(root.get(name) is None for name in ALIASES.values()),
            'selected audio resources lost their manager')
        return
    require(manager is not None,'saved epochs require their selected native audio profile')
    manager_id,node=ref(value,nodes,cls='ot208.audio_runtime_epochs.AudioRuntimeEpochManager',kind='object')
    attrs=node.get('attrs')
    require(type(attrs) is dict and set(attrs)=={'enabled','epochs'}
        and type(attrs['enabled']) is bool and attrs['enabled'] is manager.enabled,'manager policy or fields changed')
    _,rows=ref(attrs['epochs'],nodes,kind='list')
    items=rows.get('items')
    require(type(items) is list and 1<=len(items)<=128 and 7*len(items)+2<=len(nodes),
        'epoch list exceeds exact graph/allocation bounds')
    seen_rows=set();seen_actors=set();last=None
    for serial,item in enumerate(items,4):
        index,row=ref(item,nodes,cls='ot208.audio_runtime_epochs.AudioEpoch',kind='object')
        require(index not in seen_rows,'duplicate epoch row')
        seen_rows.add(index);fields=row.get('attrs')
        require(type(fields) is dict and set(fields)=={'serial',*ALIASES}
            and type(fields['serial']) is int and fields['serial']==serial,'rows must be contiguous serial4..N')
        for name,cls in ACTOR_CLASSES.items():
            actor_id,actor=ref(fields[name],nodes,cls='ot208.'+cls,kind='object')
            require(actor_id not in seen_actors,'an actor was reused by another epoch or role')
            seen_actors.add(actor_id)
            require(type(actor.get('attrs')) is dict
                and type(actor['attrs'].get('cycle_serial')) is int
                and actor['attrs']['cycle_serial']==serial+(name=='program'),'actor serial does not match its row')
        last=fields
    require(all(root.get(alias)==last[name] for name,alias in ALIASES.items()),
        'root active aliases differ from the final saved row')
    require({i for i,n in enumerate(nodes) if n.get('cls')=='ot208.audio_runtime_epochs.AudioEpoch'}==seen_rows
        and {i for i,n in enumerate(nodes) if n.get('cls')=='ot208.audio_runtime_epochs.AudioRuntimeEpochManager'}=={manager_id},
        'unlisted epoch or manager history')
    manager.scaffold_for_restore(len(items))
    manager.adopt_aliases()  # Only the loader's fresh private replacement.


def finish_load(machine):
    manager=machine.audio_runtime_epochs
    if manager is None:return
    if machine._state_restore_contract.get('legacy_audio_manager'):
        require(len(manager.epochs)==1,'legacy wrapper acquired extra epochs')
        # References to genuine decoded resources; no actor state is created.
        manager.epochs=[AudioEpoch(4,**{name:getattr(machine,alias) for name,alias in ALIASES.items()})]
    check_aliases(machine)
    # Publisher closures are host bindings. In particular the seed's old
    # constructor closure referenced a mutable active alias; bind its own stop.
    for row in manager.epochs:
        row.off._record=lambda *,value=0,pc=0x080D985C,row=row:machine.board.sherif.record_audio_ctrl2_cycle_clear(
            value,pc=pc,cycle_serial=row.serial,request_sha256=_digest(row.stop.snapshot()['request']))


def check_aliases(machine):
    manager=machine.audio_runtime_epochs
    if manager is None:return
    require(manager._machine is machine and type(manager.enabled) is bool
        and manager.enabled==(machine.profile.audio_cycle_policy=='virtual-request-cycles'),
        'manager lost its current machine/profile binding')
    manager._validate_rows()
    require(1<=len(manager.epochs)<=128 and all(getattr(machine,alias) is getattr(manager.active,name)
        for name,alias in ALIASES.items()),'decoded active references split from the last row')


def bound(callback,owner):
    return callable(callback) and getattr(callback,'__self__',None) is owner


def validate_epochs(machine,ledger,power_ledger):
    manager=machine.audio_runtime_epochs
    if manager is None:
        require(all(getattr(machine,alias) is None for alias in ALIASES.values()),'audio aliases lack their manager')
        return
    check_aliases(machine)
    expected_enabled=manager.enabled;published=ledger or ();outputs=power_ledger or ()
    require(len(published)<=len(manager.epochs)+1 and len(outputs)<=2*(len(manager.epochs)+1),
        'authoritative ledger extends beyond separately retained actors')
    fixed_stops=(machine.virtual_wt_stop_service,machine.virtual_second_wt_stop_service,machine.virtual_third_wt_stop_service)
    fixed_starts=(machine.virtual_keytone_start,machine.virtual_second_keytone_start,machine.virtual_keytone_cycle)
    fixed_offs=(machine.opaque_audio_off_control,machine.opaque_second_audio_off_control,machine.opaque_third_audio_off_control)
    from . import game_midi_request as game
    analog = machine.analog_audio_power_request
    game_output = getattr(analog, '_game_midi_power', None)
    menu_output = getattr(analog, '_post_f1_keytone_ff', None)
    analog_state = analog.snapshot()
    game_owners = menu_owners = 0
    for index,row in enumerate(manager.epochs):
        serial=row.serial;stop,off,shutdown,program,tone,power=(getattr(row,k) for k in ALIASES)
        midi = game.record(program)
        menu = (program._request or {}).get(game.MENU_KEY)
        gain = getattr(power, '_game_gain', None)
        if midi is not None:
            game_owners += 1
            game.validate_saved(machine, row, midi, gain, game_output)
        elif menu is not None:
            menu_owners += 1
            game.validate_saved(machine, row, menu, gain, menu_output)
        else:
            require(gain is None, 'F1 gain lacks its native MIDI programming request')
        stop.validate_state()
        off.validate_state()
        shutdown.validate_state()
        validate_pending_tone_completion(stop,off)
        program.validate_state()
        tone.validate_state()
        require(all(type(actor.enabled) is bool and actor.enabled==(expected_enabled if name in ('stop','tone') else True)
            for name,actor in ((name,getattr(row,name)) for name in ALIASES)),'actor policy differs from selected profile')
        previous_stops=(*fixed_stops,*(old.stop for old in manager.epochs[:index]))
        previous_starts=(*fixed_starts,*(old.tone for old in manager.epochs[:index]))
        previous_offs=(*fixed_offs,*(old.off for old in manager.epochs[:index]))
        previous_shutdowns=(machine.analog_shutdown_output_cycle,*(old.shutdown for old in manager.epochs[:index]))
        for callbacks,owners in ((stop._previous_stops,previous_stops),(stop._previous_starts,previous_starts),
            (tone._prior_stops,previous_stops),(tone._prior_starts,previous_starts),
            (off._prior,previous_offs),(shutdown._previous,previous_shutdowns)):
            require(type(callbacks) is tuple and len(callbacks)==len(owners)
                and all(bound(fn,owner) for fn,owner in zip(callbacks,owners)),'preceding callback history is split')
        require(bound(off._stop,stop) and bound(shutdown._wt,stop) and bound(shutdown._off,off)
            and bound(program._wt,stop) and bound(program._off,off) and bound(program._shutdown,shutdown)
            and bound(tone._wt,stop) and bound(tone._program,program) and bound(tone._shutdown,shutdown)
            and bound(power._keytone,tone) and bound(power._programming,program)
            and bound(power._shutdown,shutdown) and bound(power._stop,stop)
            and bound(tone._queued_zero,power) and bound(tone._queued_ff,power),'current actor callback ownership is split')
        require(type(stop._event) is int and 0<=stop._event<=7 and type(stop._completed) is int
            and 0<=stop._completed<=stop._event and type(stop._stage) is int and 0<=stop._stage<=7
            and type(stop._inputs) is list and len(stop._inputs)==stop._event
            and (stop._event==0 or stop._request is not None)
            and (stop.enabled or stop._event==0),'separate WT notification budget/history is invalid')
        tick=-1
        for ordinal,event in enumerate(stop._inputs,1):
            require(type(event) is dict and all(type(event.get(k)) is int and event[k]==v for k,v in
                dict(ordinal=ordinal,logical_source=31,mailbox=0x58000008,notification=19,control=2 if ordinal<7 else 0).items())
                and type(event.get('device_tick')) is int and tick<event['device_tick']<=machine.device_clock(),
                'WT notification value, order or clock changed')
            tick=event['device_tick']
        require(stop._pre is None or type(stop._pre) is dict,'native stop pre-store token is invalid')
        if stop._pre is not None:
            from .wt_cycle_object import PREVIEW_STOP, PREVIEW_STOP_SP
            registers=stop._pre.get('registers')
            require(type(registers) is tuple and len(registers)==16
                and all(type(value) is int and 0<=value<=0xFFFFFFFF for value in registers)
                and (registers[13] in (0x27FE4,0x27FEC)
                     or registers[13] == PREVIEW_STOP_SP and PREVIEW_STOP in stop._pre),
                'native stop pre-store lost its actually captured proved frame')
        require(stop._request is None or type(stop._request) is dict and stop._pre is not None and stop._saw_store
            and stop._request.get('source')=='continuously-observed-native-stop-cycle'
            and type(stop._request.get('cycle_serial')) is int and stop._request['cycle_serial']==serial
            and type(stop._request.get('frame_sp')) is int
            and stop._request['frame_sp']==stop._pre['registers'][13],
            'native stop request lacks its actual pre/store/commit history')
        require(index==0 or stop._pre is not None,'a later row lacks its real prospective pre-store')
        require(type(stop._shutdown_stores) is list and len(stop._shutdown_stores)<=3
            and (stop._shutdown_enqueue is None or len(stop._shutdown_stores)==3)
            and (stop._shutdown_dequeue is None or stop._shutdown_enqueue is not None),
            'native shutdown queue token is incomplete')
        for token in (stop._shutdown_enqueue,stop._shutdown_dequeue):
            require(token is None or type(token) is dict and type(token.get('cycle_serial')) is int
                and token['cycle_serial']==serial,'native queue token belongs to another epoch')
        require(all(type(value) is bool for value in (off._issued,off._completed,off._board_store,off._global_store))
            and (not off._completed or off._issued and off._board_store and off._global_store)
            and (not off._issued or stop._request is not None and off._request_hash==_digest(stop._request)),
            'opaque clear lost its own request or dual store evidence')
        flags=(shutdown._issued,shutdown._nonzero_done,shutdown._low2_issued,shutdown._low2_done,
            shutdown._board_store,shutdown._global_store)
        require(all(type(flag) is bool for flag in flags) and shutdown._phase in (None,'nonzero','low2')
            and (not shutdown._nonzero_done or shutdown._issued and shutdown._nonzero_history is not None)
            and (not shutdown._issued or shutdown._source_analog is not None)
            and (not shutdown._low2_issued or shutdown._nonzero_done)
            and (not shutdown._low2_done or shutdown._low2_issued and shutdown._board_store and shutdown._global_store)
            and shutdown._global_store==(len(published)>=serial-2),
            'analog shutdown proof lost its separate authority slice')
        require(program.backing is machine.board.config and program._operation.backing is program.backing
            and program._operation._program is program and type(program._fir._writes) is list
            and len(program._fir._writes)<=16 and type(program._med_records) is list and len(program._med_records)<=4
            and (not program._fir._writes or program._request is not None)
            and (program._notification is None or program._enqueue is not None and program._dequeue is not None
                and len(program._prefix_records)==9),'native programming history or configuration alias is invalid')
        require(program._request is None or type(program._request.get('cycle_serial')) is int
            and program._request['cycle_serial']==serial+1,'native programming request belongs to another epoch')
        stages=(tone._idle,tone._pre,tone._accepted_request,tone._request_commit,tone._request,
            tone._initial_poll,tone._sleep_call,tone._sleep_return,tone._reply)
        require(all(stage is None or type(stage) is dict for stage in stages)
            and not any(stages[i] is not None and any(stage is None for stage in stages[:i]) for i in range(1,len(stages)))
            and (tone.enabled or all(stage is None for stage in stages)),
            'tone lacks its own ordered pre/store/commit/first-wait history')
        if tone._request is not None:
            require(tone._request.get('cycle_serial')==serial
                and tone._request.get('source')=='continuously-observed-keytone-cycle-store'
                and tone._accepted_request==tone._request,'tone request identity or accepted store changed')
        if tone._sleep_return is not None:
            require(type(tone._sleep_call.get('kernel_clock')) is int
                and type(tone._sleep_return.get('kernel_clock')) is int
                and 2<=((tone._sleep_return['kernel_clock']-tone._sleep_call['kernel_clock'])&0xFFFFFFFF)<0x80000000,
                'tone reply lacks its actual first native Sleep2 interval')
        records=tuple(record for record in (power._zero,power._ff) if record is not None)
        start=2*len(game.keytone_serials(analog_state, serial))
        expected = () if midi is not None or menu is not None else outputs[start:start+2]
        require((power._ff is None or power._zero is not None) and records==expected
            and (not records or tone._request is not None and tone._sleep_call is not None
                and power._source_analog is not None and power._request_hash==_digest(tone._request)
                and power._sleep_hash==_digest(tone._sleep_call)),
            'queued power outputs lost their own native request/wait or authority slice')
        for record in records:
            proof=record.get('proof',{})
            require(type(proof.get('native_timer_entry')) is int and 0<proof['native_timer_entry']<0x100000
                and not proof['native_timer_entry']&3 and proof.get('keytone_request_sha256')==power._request_hash
                and proof.get('keytone_sleep_call_sha256')==power._sleep_hash
                and proof.get('keytone_request_write_ordinal')==tone._request['write_ordinal'],
                'power publication has another request or invalid native first-wait timer')
        if len(records)==2:
            require(records[1]['proof'].get('zero_request_sha256')==_digest(records[0])
                and keytone_wait_timer_pair_matches(records[0]['proof'], records[1]['proof']),
                'queued zero/FF no longer share their actual timer and source')
        if index<len(manager.epochs)-1:
            require(stop._event==stop._completed==7 and stop._native_state2 is True and off._completed
                and (shutdown._low2_done or ready_for_followup(row,validate=True))
                and program._phase=='complete' and tone._reply is not None,
                'a new epoch bypassed an incomplete earlier native lifecycle')
    require(game_owners <= 1 and (game_output is None or game_owners == 1),
        'F1 power-on lacks a unique native MIDI request')
    require(menu_owners <= 1 and (menu_output is None or menu_owners == 1),
        'post-race power-on lacks a unique native Wood request')
