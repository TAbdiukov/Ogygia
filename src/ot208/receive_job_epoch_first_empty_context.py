"""Retain the real final immediate receipt before job2's first empty callback.

This proves clock/FIFO provenance only. It supplies no word or native credit.
Older consumed archives retain their exactly evidenced legacy geometry.
"""
from copy import copy,deepcopy

from phoneemu.errors import Trap
from .receive_job_epoch_inputs import initial_geometry

SOURCE='exhausted_interval_source'


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 first-empty native context: '+detail)


def capture_source(owner):
    source=dict(words=owner._input_words,serial=owner._input_serial,stage=owner._input_stage,
        latest=deepcopy(owner._input_latest),triplet=deepcopy(owner._input_triplet),
        job=deepcopy(owner._input_last_job),batch=deepcopy(owner._input_batch))
    validate_source(owner,source)
    return source


def source_for_read(owner):
    # Preserve the established fresh legacy receipt as well as older consumed
    # archives. Only a different actually observed context needs the new row.
    if initial_geometry(owner)==(630,578,575):return None
    return capture_source(owner)


def validate_source(owner,source):
    _guard(type(source) is dict and set(source)=={'words','serial','stage','latest','triplet','job','batch'}
        and all(type(source.get(k)) is int for k in('words','serial','stage'))
        and (source['words'],source['serial'],source['stage'])==(1641,548,0)
        and all(type(source.get(k)) is dict for k in('latest','triplet','job','batch'))
        and SOURCE not in source['job'] and 'native_credit_release' not in source['job'],
        'only the actual completed547 source can precede the first empty callback')
    view=copy(owner)
    for field,key in(('_input_words','words'),('_input_serial','serial'),('_input_stage','stage'),
        ('_input_latest','latest'),('_input_triplet','triplet'),('_input_last_job','job'),('_input_batch','batch')):
        setattr(view,field,source[key])
    view._input_last_tick=source['latest'].get('device_tick')
    from .receive_job_epoch_pipeline import validate_pipeline_inputs
    validate_pipeline_inputs(view)
    latest,triplet,job,batch=(source[k] for k in('latest','triplet','job','batch'))
    epoch=batch.get('epoch');producer,consumer=job.get('fifo_producer'),job.get('fifo_consumer')
    _guard(latest.get('job_logical_serial')==547 and latest.get('stage')==2 and latest.get('value')==0
        and triplet.get('coexisting_audio_request') is False
        and triplet.get('coexisting_active_audio_state') is False
        and triplet.get('audio_marker_omitted') is False and triplet.get('empty_boundary',False) is False
        and triplet.get('current_output_count')==548 and batch.get('number')==137
        and type(epoch) is tuple and len(epoch)==3 and all(type(n) is int for n in epoch)
        and epoch==(job.get('tdma_frame'),job.get('validation_count'),job.get('dtirq_requests'))
        and epoch[1]==epoch[0]+1 and epoch[2]==179
        and type(producer) is int and type(consumer) is int
        and 0<consumer<producer<=0xFFFFFFFF-3 and producer-consumer==3,
        'the first empty source lost its real immediate epoch, normal flags or callback FIFO')
    return epoch[0]+1,epoch[0]+2,179,producer+1,consumer+3,epoch[0]


def geometry(owner,source):
    if source is not None:return validate_source(owner,source)
    _guard(initial_geometry(owner)==(630,578,575),
        'a nonlegacy consumed empty callback requires its actually captured preceding source')
    return 767,768,179,1123,1122,766


def retained_geometry(owner,job):
    _guard(type(job) is dict,'the first empty callback lost its native job receipt')
    return geometry(owner,job.get(SOURCE))
