"""Prospective job2 test-policy selection, without guest execution or repair."""
from dataclasses import replace
from hashlib import sha256
import json

from phoneemu import savestates
from phoneemu.errors import Trap
from . import state
from .native_receive_job_cancellation import digest
from .receive_job_epoch_inputs import preflight_first_input


def fingerprint(machine):
    graph=savestates.StateGraph(state.state_adapter())
    objects=graph.capture(machine)
    # Set membership is guest data; iteration order is not. Preserve all
    # ordered containers and every graph alias while comparing unordered sets.
    for node in objects['nodes']:
        if node.get('kind') in('set','frozenset'):
            node['items'].sort(key=lambda item:json.dumps(item,sort_keys=True,separators=(',',':')))
    return dict(cpu=savestates.export_context(machine.cpu.save(),machine.cpu),
        memory=[(region.snapshot(),sha256(machine.diagnostic_memory_read(region.base,region.size)).hexdigest())
                for region in machine.memory.descriptors],
        graph=objects,blobs={name:sha256(data).hexdigest() for name,data in graph.blobs.items()},
        instruction_clock=machine.instruction_clock(),device_clock=machine.device_clock())


def select_job2_policy(machine):
    """Select only the exact unissued first consumer; retain every guest field."""
    owner=machine.dsp_runtime_request_epoch
    if (machine.profile.receive_job2_policy!='strict' or owner is None or owner._input_enabled is not False
            or owner._output_limit!=4 or owner._input_words!=0 or owner._input_context is not None
            or len(owner._requests)!=len(owner._commits) or len(owner._requests)!=4
            or owner._pending_commit is not None or owner._invalid is not None):
        raise ValueError('Job2 selection requires the actual unissued first consumer and four complete native output receipts')
    before=fingerprint(machine)
    try:
        checked=preflight_first_input(owner,pc=machine.cpu.reg(15),sp=machine.cpu.reg(13),
            timing_snapshot=machine.tdma_clock.snapshot,marker_snapshot=machine.virtual_frame_marker.snapshot)
    except Trap as error:
        raise ValueError('Job2 prospective first-consumer guard rejected: '+str(error)) from error
    if fingerprint(machine)!=before:
        raise ValueError('Read-only job2 selection guards changed guest state')
    selected=replace(machine.profile,receive_job2_policy='virtual-underflow-job2')
    old_profile=machine.profile
    old_resources=(owner._input_enabled,owner._output_limit,owner._input_timing,owner._input_marker)
    machine.profile=selected
    owner._input_enabled,owner._output_limit=True,2740
    owner._input_timing,owner._input_marker=machine.tdma_clock.snapshot,machine.virtual_frame_marker.snapshot
    if fingerprint(machine)!=before:
        machine.profile=old_profile
        owner._input_enabled,owner._output_limit,owner._input_timing,owner._input_marker=old_resources
        raise ValueError('Prospective job2 policy selection changed guest data or existing request/input histories')
    return dict(policy='virtual-underflow-job2',job_serial=2,job_address=0x44590,
        first_global_request=165,first_job_request=1,finite_job_target=2740,maximum_virtual_words=8220,
        current_supported_input_prefix=9,source_request_sha256=digest(checked['record']),
        instruction_clock=machine.instruction_clock(),device_clock=machine.device_clock(),
        guest_execution=False,guest_memory_writes=False,new_input_words=0,reconstructed_history=False,
        immutable_initial_output_sha256=digest(owner.initial_output_snapshot()),
        classification='EXPLICIT VIRTUAL zero-underflow convention; physical RF samples/companions and DSP execution UNKNOWN')
