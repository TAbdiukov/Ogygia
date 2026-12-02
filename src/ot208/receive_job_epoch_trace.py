"""Bounded event projection; authoritative histories stay on the epoch owner.

Only the latest detached records are needed for each receive-input event. Full
diagnostics and save states retain every request, native store and input receipt.
This projection neither validates a request nor grants permission to execute it.
"""
from copy import deepcopy


def trace_snapshot(owner):
    result = owner._metadata()
    for history, count, latest in (
        (owner._requests, 'record_count', 'latest_request'),
        (owner._pre_stores, 'native_pre_store_count', 'latest_native_pre_store'),
        (owner._commits, 'native_commit_count', 'latest_native_commit'),
    ):
        result[count] = len(history)
        result[latest] = deepcopy(history[-1]) if history else None
    if owner._input_enabled or owner._normal_restart:
        result.update(
            next_job_logical_serial=owner._input_serial,
            next_word_index=owner._input_stage,
            latest_virtual_input=deepcopy(owner._input_latest),
            first_virtual_input_device_tick=owner._input_first_tick,
            last_virtual_input_device_tick=owner._input_last_tick,
            native_old_job_end_observed=owner._native_end is not None,
        )
        job = owner._input_last_job
        credit = job.get('native_credit_release') if isinstance(job, dict) else None
        returned = credit.get('returned') if isinstance(credit, dict) else None
        chain = job.get('native_credit_releases') if isinstance(job, dict) else None
        if type(chain) is tuple:
            # Credit receipts are a separate finite chain, never the request
            # history. An in-progress store cannot replace a completed return.
            for receipt in reversed(chain):
                if isinstance(receipt, dict) and receipt.get('returned') is not None:
                    returned = receipt['returned']
                    break
        result['latest_native_credit_return'] = deepcopy(returned)
    return result
