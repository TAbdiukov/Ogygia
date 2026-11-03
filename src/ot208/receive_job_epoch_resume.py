"""Normal job2 pipeline resumes only from its recorded native credit return.

Full historical validation is performed at accepted MCU stores and state load.
Each input additionally joins its own accepted command/commit to this receipt;
the hot lookup does not copy or re-hash the entire older command prefix.
"""
from phoneemu.errors import Trap
from .native_receive_job_cancellation import digest

KEY='native_credit_release'


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 job2 pipeline credit join: '+detail)


def credit(owner):
    job=owner._input_last_job
    if not isinstance(job,dict) or job.get(KEY) is None:return None
    state=job[KEY]
    if not isinstance(state,dict) or state.get('returned') is None:return None
    pre,store,commit,exit,returned=(state.get(k) for k in('pre','store','commit','exit','returned'))
    _guard(all(type(v) is dict for v in(pre,store,commit,exit,returned))
        and pre.get('old_limit')==548 and pre.get('requested_increment')==548 and pre.get('target')==2740
        and store.get('pc')==0x0819A74E and store.get('address')==0x445AC and store.get('width')==4
        and store.get('value')==1096 and store.get('pre_sha256')==digest(pre)
        and commit.get('pc')==0x0819A750 and commit.get('value')==1096 and commit.get('store_sha256')==digest(store)
        and exit.get('pc')==0x0819A758 and exit.get('value')==1096 and exit.get('commit_sha256')==digest(commit)
        and returned.get('pc')==0x0819BA4E and returned.get('value')==1096 and returned.get('exit_sha256')==digest(exit)
        and state.get('clamp') is None and all(type(v.get('device_tick')) is int for v in(pre,store,commit,exit,returned))
        and pre['device_tick']<store['device_tick']<commit['device_tick']<exit['device_tick']<returned['device_tick']<=owner._clock(),
        'a native limit cannot create credit without every actual recorded CPU stage')
    return state


def normal_limit(owner):
    state=credit(owner)
    return state['returned']['value'] if state is not None else 548


def resumed_first_epoch(owner,epoch,observation):
    state=credit(owner)
    if state is None or owner._input_serial!=state['pre']['old_limit']+1:return False
    source=state['pre']['empty_input_progress'];prior=source['job'];latest=source['latest']
    old=prior['native_marker_observation']
    _guard(owner._input_stage==0 and owner._input_words==1644
        and owner._input_latest==latest and latest.get('job_logical_serial')==548 and latest.get('stage')==2
        and epoch[0]>prior['tdma_frame'] and epoch[2]>prior['dtirq_requests']
        and observation['marker_count']==old['marker_count']==179
        and observation['request_serial']>old['request_serial']
        and observation['request_serial']-old['request_serial']==observation['superseded']-old['superseded']
        and observation['accepted_barrier']==old['accepted_barrier']
        and observation['owner_write_count']>old['owner_write_count'],
        'resumed first batch needs a real fresh timing pair and tracked unconsumed-marker replacements')
    return True
