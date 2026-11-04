"""CPU-authored pending audio packet may coexist with the receive callback.

This proves the existing exact enqueue/flag path. It supplies no audio input,
AFE/DSP status, sample, IRQ or completion.
"""
import hashlib
import struct
from copy import deepcopy

from phoneemu.errors import Trap
from .virtual_receive_job_underflow import AUDIO_FLAG_CODE_WINDOWS
from .native_receive_job_cancellation import digest
from .variant import UNLOCKED_IMAGE_SHA256

WORDS=(0,0,1,0,0x08184AF9,0x00020040)


def _guard(condition,detail):
    if not condition:raise Trap('Unsupported OT208 receive pending-audio join: '+detail)


def capture_pending(owner,pending):
    if not pending:return None
    if owner._ordinary(0x45BAC,24)!=struct.pack('<6I',*WORDS):
        from .receive_job_epoch_deferred import _View
        return _View(owner)._audio_followup_pending_proof()
    _guard(owner._ordinary(0xBB4C0,1)==b'\0', 'exact first native queued audio packet and flag are required')
    hashes=[]
    for address,size in AUDIO_FLAG_CODE_WINDOWS:
        owner._code(address,size);hashes.append(hashlib.sha256(owner._ordinary(address,size)).hexdigest())
    return dict(classification='CONFIRMED CPU-authored pending audio enqueue; no engine input/completion',
        queue_address=0x45BAC,queue_words=list(WORDS),zero_state_address=0xBB4C0,zero_state=0,
        native_code_sha256=hashes)


def validate_pending(owner,proof,pending):
    _guard(type(pending) is bool, 'stored pending audio classification must be explicit')
    if not pending:
        _guard(proof is None, 'normal receive state cannot import a pending audio receipt')
        return
    if isinstance(proof,dict) and proof.get('tag')=='job2-pending-first-wood-tone-v1':
        from .receive_job_epoch_deferred import _View
        from .receive_pending_first_tone import validate_pending_first_tone
        validate_pending_first_tone(_View(owner),proof)
        return
    hashes=[hashlib.sha256(owner._image[a-0x08000000:a-0x08000000+n]).hexdigest() for a,n in AUDIO_FLAG_CODE_WINDOWS]
    _guard(type(proof) is dict and proof.get('queue_address')==0x45BAC and proof.get('queue_words')==list(WORDS)
        and proof.get('zero_state_address')==0xBB4C0 and proof.get('zero_state')==0
        and proof.get('native_code_sha256')==hashes, 'stored audio flag lost its actual native queue/code proof')


def capture_active(owner,view,active,omitted):
    if not active:return None
    # The existing bound original owner supplies its actual shared CPU-output
    # callbacks; there is no new callback/root or reconstructed audio history.
    first_tone=view._audio_active_proof()
    afe,vbi=view._afe_start(),view._vbi_notification()
    result=dict(classification='CONFIRMED native AFE/VBI pending output and MCU state10; no DSP completion',
        afe=afe,vbi=vbi,afe_sha256=digest(afe),vbi_sha256=digest(vbi))
    if first_tone is not None:
        from .receive_replied_first_tone import TAG as REPLIED_TAG
        if first_tone.get('tag')==REPLIED_TAG:
            result['first_tone_proof']=first_tone['pre_reply_proof']
            result['first_tone_replied_proof']=first_tone
        else:result['first_tone_proof']=first_tone
        validate_active(owner,result,True)
    return result


def validate_active(owner,proof,active):
    _guard(type(active) is bool, 'stored active audio classification must be explicit')
    if not active:
        _guard(proof is None, 'inactive callback cannot import active audio proof')
        return
    _guard(type(proof) is dict and type(proof.get('afe')) is dict and type(proof.get('vbi')) is dict,
        'active audio needs actual captured CPU output owners')
    afe,vbi=proof['afe'],proof['vbi']
    for snapshot,expected in((afe,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,mcu_start_requests=1,
        pending_engine_request=True,mcu_configuration_reads=1,mcu_configuration_reasserts=1,shared_operation_bus_word=1)),
        (vbi,dict(enabled=True,firmware_sha256=UNLOCKED_IMAGE_SHA256,mcu_notification_requests=1,pending_notification=True))):
        _guard(all(type(snapshot.get(k)) is type(v) and snapshot[k]==v for k,v in expected.items()),
            'stored audio proof changed its actual pending AFE/VBI provenance')
    _guard(proof.get('afe_sha256')==digest(afe) and proof.get('vbi_sha256')==digest(vbi)
        and afe.get('captured_start')==dict(address=0x80400020,width=2,value=1,pc=0x081845A2)
        and afe.get('captured_configuration_read')==dict(address=0x80400024,width=2,value=0x900,pc=0x081845A4)
        and afe.get('captured_configuration_reassert')==dict(address=0x80400024,width=2,value=0x900,pc=0x081845B0)
        and all(vbi.get('captured_request',{}).get(k)==v for k,v in dict(address=0x80320004,width=2,value=0x838,pc=0x08184B86).items())
        and vbi['captured_request'].get('proof',{}).get('afe_start_pending') is True,
        'stored active audio lost its actual native stores')
    if 'first_tone_proof' in proof:
        from .receive_active_first_tone import validate_active_first_tone
        from .receive_job_epoch_deferred import _View
        validate_active_first_tone(_View(owner),proof['first_tone_proof'])
        replied=proof.get('first_tone_replied_proof')
        if replied is not None:
            from .receive_replied_first_tone import validate_replied
            validate_replied(_View(owner),replied)
            _guard(digest(replied['pre_reply_proof'])==digest(proof['first_tone_proof']),
                'the replied input lost its actual retained pre-reply source')


def transition(owner,active,omitted,epoch,observation):
    previous=owner._input_triplet;latest=owner._input_latest
    if not active:
        _guard(not isinstance(previous,dict) or not previous.get('coexisting_active_audio_state',False),
            'established MCU state10 disappeared without a supported transition')
        return None
    _guard(isinstance(previous,dict) and isinstance(latest,dict)
        and latest.get('job_logical_serial')==owner._input_serial-(0 if owner._input_stage else 1),
        'active callback lost its immediately preceding actual receive input')
    if owner._input_stage:
        history=previous.get('audio_transition')
        _guard(type(history) is dict and previous.get('epoch')==epoch
            and previous.get('audio_marker_omitted') is omitted, 'one active triplet changed transition provenance')
        return history
    history=previous.get('audio_transition')
    if not previous.get('coexisting_active_audio_state',False):
        _guard(history is None and omitted and (owner._input_serial-1)%4==3
            and previous.get('coexisting_audio_request') is True and latest.get('stage')==2
            and (latest['job_logical_serial']-1)%4==2
            and epoch==tuple(n+1 for n in previous['epoch']),
            'first active callback requires the actual immediately preceding pending-audio transition')
        return dict(pending_latest=deepcopy(latest),pending_triplet=deepcopy(previous),
            first_active_serial=owner._input_serial,first_active_epoch=epoch,
            first_active_marker=deepcopy(observation),normal_after_omission=None)
    _guard(type(history) is dict, 'missing active transition cannot be reconstructed from state10 alone')
    if omitted:
        _guard(epoch==history['first_active_epoch'] and previous.get('audio_marker_omitted') is True,
            'omitted marker is restricted to the actually observed first active epoch')
    elif previous.get('audio_marker_omitted') is True:
        _guard(omitted_marker_join(owner,epoch,observation), 'return to normal scheduling lost its actual omission source')
        history=deepcopy(history)
        history['normal_after_omission']=dict(first_normal_serial=owner._input_serial,first_normal_epoch=epoch,
            native_marker_observation=deepcopy(observation),completed_omitted_latest=deepcopy(latest),
            completed_omitted_request_sha256=previous['request_sha256'])
    return history


def omitted_marker_join(owner,epoch,observation):
    previous=owner._input_triplet
    if (not isinstance(previous,dict) or not previous.get('coexisting_active_audio_state')
            or not previous.get('audio_marker_omitted')):return False
    history=previous.get('audio_transition');latest=owner._input_latest
    _guard(isinstance(history,dict) and history.get('normal_after_omission') is None
        and owner._input_stage==0 and (owner._input_serial-1)%4==3
        and latest.get('job_logical_serial')==owner._input_serial-1 and latest.get('stage')==2
        and latest.get('native_marker_omitted_in_transition') is True
        and latest['job_logical_serial']==history['first_active_serial']+3
        and epoch[0]>history['first_active_epoch'][0] and epoch[2]>history['first_active_epoch'][2],
        'one missing marker requires the complete actual immediately preceding omitted epoch')
    old=history['first_active_marker']
    _guard(observation['marker_count']==old['marker_count']
        and observation['request_serial']>old['request_serial']
        and observation['request_serial']-old['request_serial']==observation['superseded']-old['superseded']
        and observation['accepted_barrier']==old['accepted_barrier']
        and observation['owner_write_count']>old['owner_write_count'],
        'normal scheduling must retain the one unconsumed-marker gap and actual fresh producer replacements')
    return True


def validate_transition(owner,history,triplet,latest,active):
    if not active:
        _guard(history is None, 'inactive input cannot import a state10 transition')
        return
    _guard(type(history) is dict and type(history.get('pending_latest')) is dict
        and type(history.get('pending_triplet')) is dict, 'missing actual pending-to-active transition receipt')
    before=history['pending_latest'];prior=history['pending_triplet'];serial=before.get('job_logical_serial')
    _guard(type(serial) is int and 1<=serial<=len(owner._commits) and (serial-1)%4==2
        and before.get('global_request_serial')==164+serial and before.get('stage')==2 and before.get('value')==0
        and history.get('first_active_serial')==serial+1 and prior.get('coexisting_audio_request') is True
        and history.get('first_active_epoch')==tuple(n+1 for n in prior['epoch'])
        and history.get('first_active_marker',{}).get('marker_count')==prior['native_marker_observation']['marker_count']+1,
        'stored first active callback lost its actual pending predecessor/epoch')
    validate_pending(owner,prior.get('pending_audio_proof'),True)
    if prior.get('pending_audio_proof',{}).get('tag')=='job2-pending-first-wood-tone-v1':
        first_tone=triplet.get('active_audio_proof',{}).get('first_tone_proof')
        _guard(type(first_tone)is dict and first_tone.get('first_serial')==history['first_active_serial']
            and digest(first_tone.get('pending_triplet'))==digest(prior)
            and digest(first_tone.get('pending_latest'))==digest(before),
            'the new first-tone active transition cannot lose or replace its programming/wait receipt')
        replied=triplet['active_audio_proof'].get('first_tone_replied_proof')
        _guard(replied is not None or latest['job_logical_serial']<=first_tone['first_serial']+7,
            'post-reply inputs cannot drop the completed FF/return/reply receipt')
        if replied is not None:
            _guard(replied['logical_serial']==latest['job_logical_serial'],
                'the replied receipt belongs to another actual receive publication')
        if 'normal_origin'in first_tone:
            origin=first_tone['normal_origin'];normal=history.get('normal_after_omission')
            _guard(type(normal)is dict
                and digest(origin['completed_omitted_latest'])==digest(normal.get('completed_omitted_latest'))
                and origin['completed_request_sha256']==normal.get('completed_omitted_request_sha256'),
                'the normal first-tone receipt lost the actual native marker-transition join')
    record=owner._requests[serial-1];words=record['bsi_data_words'];port=0x80220068+0x10*((serial-1)%4)
    from .receive_job_epoch_pipeline import gain_for
    gain,table=gain_for(owner,serial,words.get(port,words.get(str(port))))
    _guard(prior.get('request_sha256')==digest(record) and prior.get('gain_table_digest')==table
        and before.get('gain')==gain and type(before.get('device_tick')) is int
        and before['device_tick']<latest['device_tick']<=owner._clock(),
        'stored audio transition has no real preceding approved request/input')
    if triplet.get('audio_marker_omitted'):
        _guard(triplet.get('epoch')==history['first_active_epoch']
            and triplet.get('native_marker_observation')==history['first_active_marker']
            and history['first_active_serial']<=latest['job_logical_serial']<=history['first_active_serial']+3,
            'unobserved repeated marker omission cannot borrow the first active transition')
    else:
        normal=history.get('normal_after_omission')
        _guard(type(normal) is dict and type(normal.get('completed_omitted_latest')) is dict,
            'normal active scheduling cannot reconstruct an omitted predecessor')
        old=history['first_active_marker'];observed=normal.get('native_marker_observation',{})
        completed=normal['completed_omitted_latest'];serial=completed.get('job_logical_serial')
        _guard(serial==history['first_active_serial']+3 and normal.get('first_normal_serial')==serial+1
            and completed.get('stage')==2 and completed.get('value')==0
            and completed.get('native_marker_omitted_in_transition') is True
            and normal.get('completed_omitted_request_sha256')==digest(owner._requests[serial-1])
            and type(normal.get('first_normal_epoch')) is tuple and len(normal['first_normal_epoch'])==3
            and normal['first_normal_epoch'][0]>history['first_active_epoch'][0]
            and normal['first_normal_epoch'][2]>history['first_active_epoch'][2]
            and observed.get('marker_count')==old['marker_count']
            and observed.get('request_serial',0)-old['request_serial']==observed.get('superseded',0)-old['superseded']
            and observed.get('request_serial',0)>old['request_serial']
            and observed.get('accepted_barrier')==old['accepted_barrier']
            and observed.get('owner_write_count',0)>old['owner_write_count']
            and triplet['epoch'][0]>=normal['first_normal_epoch'][0],
            'stored first normal callback lost its actual one-omission/native-marker join')
