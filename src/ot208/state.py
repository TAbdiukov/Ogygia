"""Complete, versioned OT-208 states; host pointers are rebuilt, never loaded.

Only a stopped architectural boundary is supported. Diagnostic RAM dumps are
not this format and cannot recreate continuously observed request provenance.
"""
from collections import deque
from copy import deepcopy
import sys

MODEL, VERSION = 'alcatel-ot208', 1
# Trusted host codec capacity; this changes no guest graph or archive identity.
MAX_GRAPH_NODES = 500000
LEGACY_POLICY = 'coherent-native-boundary-request-histories-v1'
SECOND_STOP_POLICY = 'coherent-native-boundary-second-stop-histories-v2'
SECOND_AUDIO_OFF_POLICY = 'coherent-native-boundary-second-audio-off-histories-v3'
SECOND_ANALOG_READ_POLICY = 'coherent-native-boundary-second-analog-read-histories-v4'
SECOND_ANALOG_CLEAR_POLICY = 'coherent-native-boundary-second-analog-clear-histories-v5'
THIRD_FIR_POLICY = 'coherent-native-boundary-third-fir-histories-v6'
THIRD_MED_POLICY = 'coherent-native-boundary-third-med-histories-v7'
THIRD_OPERATION_POLICY = 'coherent-native-boundary-third-operation-histories-v8'
THIRD_VBI_POLICY = 'coherent-native-boundary-third-vbi-histories-v9'
SECOND_KEYTONE_POLICY = 'coherent-native-boundary-second-keytone-histories-v10'
SECOND_KEYTONE_ZERO_POLICY = 'coherent-native-boundary-second-keytone-zero-histories-v11'
SECOND_KEYTONE_FF_POLICY = 'coherent-native-boundary-second-keytone-ff-histories-v12'
THIRD_STOP_POLICY = 'coherent-native-boundary-third-stop-histories-v13'
THIRD_AUDIO_OFF_POLICY = 'coherent-native-boundary-third-audio-off-histories-v14'
ANALOG_SHUTDOWN_CYCLE_POLICY = 'coherent-native-boundary-analog-shutdown-cycle-histories-v15'
AUDIO_PROGRAMMING_CYCLE_POLICY = 'coherent-native-boundary-audio-programming-cycle-histories-v16'
KEYTONE_CYCLE_POLICY = 'coherent-native-boundary-keytone-cycle-histories-v17'
KEYTONE_POWER_CYCLE_POLICY = 'coherent-native-boundary-keytone-power-cycle-histories-v18'
FRESH_AUDIO_REQUEST_POLICY = 'coherent-native-boundary-fresh-audio-request-histories-v19'
LOCAL_TEST_SIM_POLICY = 'coherent-native-boundary-local-test-sim-histories-v20'
FRESH_AUDIO_CLEAR_POLICY = 'coherent-native-boundary-fresh-audio-clear-histories-v21'
SIM_DMA_PROGRAMMING_POLICY = 'coherent-native-boundary-local-test-sim-dma-histories-v22'
NATIVE_AUDIO_EPOCH_POLICY = 'coherent-native-boundary-native-audio-epochs-v23'
SIM_T0_DIAGNOSTICS_POLICY = 'coherent-native-boundary-local-test-sim-diagnostics-v24'
REUSABLE_AUDIO_EPOCH_POLICY = 'coherent-native-boundary-reusable-audio-epochs-v25'
SIM_DMA_TRANSMIT_POLICY = 'coherent-native-boundary-local-test-sim-dma-transmit-v26'
BPI_OUTPUT_POLICY = 'coherent-native-boundary-bpi-output-preserved-v27'
COLD_RECEIVE_POLICY = 'coherent-native-boundary-cold-receive-context-v28'
DELAYED_SHUTDOWN_ZERO_POLICY = 'coherent-native-boundary-delayed-shutdown-zero-v29'
COMMANDED_SHUTDOWN_POLICY = 'coherent-native-boundary-commanded-shutdown-v30'
RECEIVE_CANCELLATION_POLICY = 'coherent-native-boundary-native-receive-cancellation-v31'
SHUTDOWN_PROGRAMMING_POLICY = 'coherent-native-boundary-shutdown-asset-programming-v32'
REPLACEMENT_RECEIVE_OUTPUT_POLICY = 'coherent-native-boundary-replacement-receive-outputs-v33'
FEELING_OFF_START_POLICY = 'coherent-native-boundary-feeling-off-start-and-shutdown-receipts-v34'
JOB2_INPUT_POLICY = 'coherent-native-boundary-explicit-job2-underflow-v35'
FEELING_OFF_FF_POLICY = 'coherent-native-boundary-feeling-off-queued-ff-v36'
FEELING_OFF_STOP_POLICY = 'coherent-native-boundary-feeling-off-stop-v37'
CPU_CONFINEMENT_POLICY = 'coherent-native-boundary-proved-cpu-control-confinements-v38'
RESOURCE99_LOW2_POLICY = 'coherent-native-boundary-resource99-analog-low2-v39'
FM_IRQ_SPILL_POLICY = 'coherent-native-boundary-fm-irq-spill-confinement-v40'
RESOURCE99_FINAL_CLEANUP_POLICY = 'coherent-native-boundary-resource99-final-cleanup-v41'
COMPLETED_SIM_DMA_FENCE_POLICY = 'coherent-native-boundary-completed-sim-dma-fence-v42'
SHUTDOWN_SIM_OFF_POLICY = 'coherent-native-boundary-shutdown-simoff-mask-v43'
COMPLETED_SIM_DMA_IRQ_FENCE_POLICY = 'coherent-native-boundary-completed-sim-dma-irq-fence-v44'
VIRTUAL_RTC_POWER_OFF_POLICY = 'coherent-native-boundary-virtual-native-rtc-off-v45'
PENDING_SIM_DMA_IRQ_FENCE_POLICY = 'coherent-native-boundary-pending-sim-dma-irq-fences-v46'
PROSPECTIVE_SIM_T0_PUBLICATION_POLICY = 'coherent-native-boundary-prospective-sim-t0-publications-v47'
COLD_FIRST_TONE_POLICY = 'coherent-native-boundary-sealed-cold-first-tone-request-v48'
RETIRED_SIM_DMA_STATUS_POLICY = 'coherent-native-boundary-prospective-retired-sim-dma-status-v49'
RETIRED_SIM_CTIRQ_WAKE_POLICY = 'coherent-native-boundary-retired-sim-ctirq2-wake-v50'
VIRTUAL_HEADSET_POLICY = 'coherent-native-boundary-virtual-headset-eint-inputs-v51'
VOICE_AFE_REQUEST_POLICY = 'coherent-native-boundary-voice-afe-request-histories-v52'
VOICE_LIMITER_POLICY = 'coherent-native-boundary-confined-voice-limiter-bit0-v53'
HEADSET_BIAS_THIRD_POLICY = 'coherent-native-boundary-headset-bias-and-third-tone-source-v54'
HEADSET_ROUTE_POLICY = 'coherent-native-boundary-headset-route-ff-request-v55'
HEADSET_ADC_VOICE_DAC_POLICY = 'coherent-native-boundary-headset-adc-and-voice-dac-route-v56'
SECOND_HEADSET_OUTPUT_POLICY = 'coherent-native-boundary-second-headset-route-output-v57'
VOICE_NONZERO_PROFILE_COPY_POLICY = 'coherent-native-boundary-voice-nonzero-and-audio-profile-copy-v58'
PROFILE_VLB_POLICY = 'coherent-native-boundary-headset-profile-vlb-output-v59'
OBSERVED_COPY_SEQUENCES_POLICY = 'coherent-native-boundary-observed-audio-copy-sequences-v60'
OBSERVED_VLB_SEQUENCES_POLICY = 'coherent-native-boundary-observed-vlb-request-sequences-v61'
VOICE_DAC_SHUTDOWN_POLICY = 'coherent-native-boundary-native-voice-dac-shutdown-v62'
VAPDN_ROUTE_UPDATE_POLICY = 'coherent-native-boundary-native-vapdn-route-update-v63'
VIRTUAL_POST_VOICE_ZERO_POLICY = 'coherent-native-boundary-virtual-post-voice-zero-v64'
POLICY = 'coherent-native-boundary-native-voice-afe-off-clear-v65'


def state_adapter():
    return sys.modules[__name__]


# An explicit registry, including source-defined records created after reset.
CLASSES = tuple('ot208.' + name for name in (
    'machine.OT208Machine', 'machine.OT208Board', 'flash.NorFlash', 'flash_bus.FlashBus',
    'interrupts.InterruptController', 'external_interrupts.ExternalInterrupts',
    'virtual_headset.VirtualHeadset',
    'voice_afe_requests.VoiceAFERequests',
    'opaque_voice_limiter_bit0.OpaqueVoiceLimiterBit0Set',
    'voice_analog_bias_request.VoiceAnalogBiasRequest',
    'headset_route_analog_ff_request.HeadsetRouteAnalogFFRequest',
    'voice_dac_route_requests.VoiceDACRouteRequests',
    'opaque_voice_analog_nonzero_read.OpaqueVoiceAnalogNonzeroRead',
    'opaque_voice_dac_shutdown.OpaqueVoiceDACShutdown',
    'opaque_vapdn_route_update.OpaqueVAPDNRouteUpdate',
    'virtual_voice_audio_off_zero.VirtualVoiceAudioOffZero',
    'opaque_voice_afe_off_clear.OpaqueVoiceAFEOffClear',
    'virtual_headset_adc_input.VirtualHeadsetADCInput',
    'keypad.Keypad', 'uart.UARTController', 'uart.UARTChannel', 'rtc.RTCRegisters',
    'gpio.GPIO', 'download.DownloadPorts', 'lcd.LCDController',
    'display.LCDFrameCapture', 'display.LCDFrame', 'timers.GPTTimers',
    'tdma_clock.TDMAClock', 'bsi.BSIRegisters', 'bpi.BPIRegisters',
    'apc.APCRegisters', 'afc.AFCRegisters', 'dma_idle.DMAIdleStatus',
    'security.SecurityEngine', 'security._Replay', 'provisioning.ProvidedClearSecurityEngine',
    'nvram_security.VirtualNvramSecurityEngine', 'nvram_codec.VirtualNvramCodec',
    'nvram_codec.VirtualNvramOperation', 'nvram_codec._RegisteredBlock',
    'power_gates.PowerGates', 'startup_config.StartupConfiguration',
    'dsp_patch.DSPPatchConfiguration', 'afe_config.AFEConfiguration',
    'afe_config.OpaqueAFECoefficientRead', 'bfe_config.BFEConfiguration',
    'auxadc.AuxiliaryADC', 'virtual_auxadc.VirtualAuxiliaryADC',
    'slow_clock.SlowClockFrequencyRequest', 'sim_startup.SIMPassiveStartup',
    'sim_retry_configuration.SIMRetryConfiguration', 'analog_revision.AnalogRevisionInput',
    'sherif.KnownMCUSherif', 'dsp_boot_peer.VirtualDSPBootPeer',
    'dsp_configuration.DSPNativeConfiguration', 'dsp_audio_configuration.DSPAudioConfiguration',
    'dsp_bridge.DSPBridgeWrites', 'dsp_runtime_audio_copy.DSPRuntimeAudioCopy',
    'dsp_calibration.DSPCalibrationRequestCapture', 'dsp_runtime_request.DSPRuntimeRequestCapture',
    'dsp_upsample_fir_copy.DSPUpsampleFIRCopy', 'dsp_second_upsample_fir_copy.DSPSecondUpsampleFIRCopy',
    'dsp_third_upsample_fir_copy.DSPThirdUpsampleFIRCopy',
    'afe_pending_audio_start.AFEPendingAudioStart', 'afe_med_configuration_cycle.AFEMEDConfigurationCycle',
    'afe_third_med_configuration_cycle.AFEThirdMEDConfigurationCycle',
    'vbi_pending_audio_notification.VBIPendingAudioNotification',
    'vbi_second_audio_notification.VBISecondAudioNotification',
    'vbi_third_audio_notification.VBIThirdAudioNotification',
    'analog_audio_power_request.AnalogAudioPowerRequest',
    'analog_shutdown_queued_zero.AnalogShutdownQueuedZero',
    'virtual_commanded_off.VirtualCommandedOffInput',
    'opaque_afe_shutdown_clear.OpaqueAFEShutdownClear',
    'analog_queued_zero_request.AnalogQueuedZeroRequest',
    'analog_second_keytone_queued_zero.AnalogSecondKeytoneQueuedZeroRequest',
    'analog_second_keytone_queued_ff.AnalogSecondKeytoneQueuedFFRequest',
    'analog_third_queued_ff_request.AnalogThirdQueuedFFRequest',
    'analog_pending_ff_restart_request.AnalogPendingFFRestartRequest',
    'opaque_afe_audio_operation_reassert.OpaqueAFEAudioOperationReassert',
    'opaque_third_afe_audio_operation_reassert.OpaqueThirdAFEAudioOperationReassert',
    'opaque_analog_audio_power_read.OpaqueAnalogAudioPowerRead',
    'opaque_second_analog_audio_power_read.OpaqueSecondAnalogAudioPowerRead',
    'opaque_analog_audio_power_low2_clear.OpaqueAnalogAudioPowerLow2Clear',
    'opaque_second_analog_audio_power_low2_clear.OpaqueSecondAnalogAudioPowerLow2Clear',
    'opaque_audio_off_control.OpaqueDSPAudioOffControl',
    'opaque_second_audio_off_control.OpaqueSecondDSPAudioOffControl',
    'opaque_third_audio_off_control.OpaqueThirdDSPAudioOffControl',
    'analog_shutdown_output_cycle.AnalogShutdownOutputCycle',
    'audio_programming_cycle.NativeAudioProgrammingCycle',
    'audio_programming_cycle._ProgrammingOperation',
    'opaque_audio_control.OpaqueDSPAudioControl', 'opaque_bfe_backup.OpaqueBFEBackup',
    'opaque_bfe_setup.OpaqueBFECalibrationSetup', 'opaque_debug_assert.OpaqueDSPDebugControl',
    'opaque_dsp_bit0_control.OpaqueDSPBit0ControlEcho',
    'opaque_dsp_debug_cache.OpaqueDSPDebugCache', 'opaque_dsp_debug_cache._DebugRead',
    'opaque_dsp_debug_discard.OpaqueDSPDebugDiscard', 'opaque_dsp_masked_echo.OpaqueDSPMaskedFieldEcho',
    'opaque_dsp_word.OpaqueDSPBootWord', 'opaque_frame_marker.OpaqueDSPFrameMarker',
    'opaque_idle_emi_fence.OpaqueIdleEMIFenceRead', 'opaque_idle_emi_recovery.OpaqueIdleEMIRecoveryRead',
    'completed_sim_dma_fence.NativeSIMDMAStatusReceipt',
    'completed_sim_dma_fence.OpaqueCompletedSIMDMAEMIFence',
    'retired_sim_dma_fence.NativeRetiredSIMDMAStatusReceipt',
    'retired_sim_dma_fence.OpaqueRetiredSIMDMAEMIFence',
    'retired_sim_dma_irq_fence.OpaqueRetiredSIMDMAIRQFence',
    'completed_sim_dma_irq_fence.OpaqueCompletedSIMDMAIRQFence',
    'pending_sim_dma_irq_fence.OpaquePendingSIMDMAIRQFence',
    'sim_t0_publication.NativeSIMT0PublicationReceipt',
    'published_sim_dma_irq_fence.OpaquePublishedSIMDMAIRQFence',
    'opaque_sim_control.OpaqueSIMControlRead', 'opaque_sim_deactivation_probe.OpaqueSIMDeactivationProbe',
    'opaque_sim_diagnostics.OpaqueSIMDiagnostics', 'opaque_sim_retry_status.OpaqueSIMRetryStatusRead',
    'opaque_sim_t0_diagnostics.OpaqueSIMT0Diagnostics',
    'opaque_sim_status.OpaqueSIMStatusRead', 'opaque_sim_status_second.OpaqueSIMSecondStatusRead',
    'opaque_vlb_control.OpaqueAFEVLBControl', 'opaque_vlb_set.OpaqueAFEVLBSet',
    'virtual_calibration_failure.VirtualCalibrationFailureInputs',
    'virtual_frame_marker.VirtualFrameMarkerInput', 'virtual_fm_no_ack.VirtualFMNoAck',
    'fm_irq_spill.FMIRQSpillRestore',
    'virtual_fm_id_no_ack.VirtualFMIDNoAck', 'virtual_otp_marker.VirtualOTPMarkerInput',
    'virtual_receive_underflow.VirtualReceiveUnderflowInputs',
    'virtual_deferred_receive_underflow.VirtualDeferredReceiveUnderflowInputs',
    'virtual_receive_job_underflow.VirtualReceiveJobUnderflowInputs',
    'native_receive_job_cancellation.NativeReceiveJobCancellation',
    'dsp_runtime_request_epoch.DSPRuntimeRequestEpoch',
    'virtual_sim_no_atr.VirtualSIMNoATR', 'virtual_sim_card.VirtualSIMCard', 'sim_dma.SIMDMAChannel',
    'virtual_sim_deactivation.VirtualSIMDeactivation',
    'virtual_sim_initial_retries.VirtualSIMInitialRetries',
    'opaque_shutdown_sim_off_probe.OpaqueShutdownSIMOffProbe',
    'virtual_sim_initial_retries._RetryActivation', 'virtual_sim_initial_retries._RetryFailureProbe',
    'virtual_sim_initial_retries._RetryShutdown', 'virtual_sim_initial_retries._RetainedZeroProbe',
    'virtual_initial_playback_ack.VirtualInitialPlaybackAck',
    'virtual_wt_stop_service.VirtualWTStopService', 'virtual_keytone_start.VirtualKeytoneStart',
    'virtual_second_wt_stop_service.VirtualSecondWTStopService',
    'virtual_second_keytone_start.VirtualSecondKeytoneStart',
    'virtual_keytone_cycle.VirtualKeytoneCycle',
    'keytone_power_output_cycle.KeytonePowerOutputCycle',
    'virtual_third_wt_stop_service.VirtualThirdWTStopService',
    'virtual_wt_stop_cycle.VirtualWTStopCycle',
    'opaque_audio_off_cycle.OpaqueDSPAudioOffCycle',
    'analog_shutdown_cycle.AnalogShutdownCycle',
    'native_audio_programming_epoch.NativeAudioProgrammingEpoch',
    'shutdown_audio_programming.NativeShutdownAudioProgramming',
    'shutdown_audio_programming._ShutdownProgrammingOperation',
    'virtual_shutdown_audio_start.VirtualShutdownAudioStart',
    'shutdown_lifecycle.NativeShutdownLifecycle',
    'virtual_rtc_power_off.VirtualRTCPowerOff',
    'analog_shutdown_audio_ff.AnalogShutdownAudioFF',
    'virtual_shutdown_wt_stop.VirtualShutdownWTStop',
    'opaque_shutdown_analog_power.OpaqueShutdownAnalogPowerRead',
    'opaque_dsp_bit0_clear.OpaqueDSPBit0Clear',
    'shutdown_analog_low2.OpaqueShutdownAnalogLow2Clear',
    'shutdown_final_zero.AnalogShutdownFinalZero',
    'shutdown_final_cleanup.VirtualShutdownFinalOffInput',
    'shutdown_final_cleanup.OpaqueAFEFinalShutdownClear',
    'virtual_keytone_epoch.VirtualKeytoneEpoch',
    'keytone_power_output_epoch.KeytonePowerOutputEpoch',
    'audio_runtime_epochs.AudioEpoch', 'audio_runtime_epochs.AudioRuntimeEpochManager',
    'idle_sleep.MCUIdleSleep', 'task_evidence.NativeTaskEvidence', 'queue_evidence.NativeQueueEvidence',
))
EXCLUDED = {name.rsplit('.', 1)[1]: ('_image',) for name in CLASSES}
EXCLUDED.update({
    'OpaqueAFEVLBSet': ('_image', '_record_profile', '_current_copies', '_record_followup'),
    'OpaqueVoiceAnalogNonzeroRead': ('_image', '_read', '_regs', '_source', '_word', '_clock'),
    'OpaqueVoiceDACShutdown': ('_image', '_read', '_regs', '_cpsr', '_sources', '_authored', '_record', '_clock'),
    'OpaqueVAPDNRouteUpdate': ('_image', '_read', '_regs', '_cpsr', '_sources', '_authored', '_clock'),
    'VirtualVoiceAudioOffZero': ('_image', '_read', '_regs', '_cpsr', '_source', '_word', '_clock'),
    'OpaqueVoiceAFEOffClear': ('_image', '_read', '_regs', '_cpsr', '_source', '_word', '_record', '_clock'),
    'OT208Machine': ('instruction_meter', 'regions', 'variant_metadata', 'frame_events', 'at_interfaces',
        'remap_gate', 'frame_gate', 'deadline_gate', 'irq_unmask_gate', 'sleep_gate',
        'opaque_sequence_gate', 'opaque_debug_gate', '_bfe_setup_memory_hooks',
        '_opaque_sequence_write_hook', '_opaque_debug_write_hook',
        '_wt_stop_code_hooks', '_wt_stop_write_hook', '_keytone_start_code_hooks',
        '_second_wt_stop_code_hooks', '_second_wt_stop_write_hook',
        '_second_keytone_start_code_hooks',
        '_third_wt_stop_code_hooks', '_third_wt_stop_write_hook',
        '_audio_programming_code_hooks', '_audio_programming_write_hook',
        '_keytone_cycle_code_hooks',
         '_wt_stop_cycle_code_hooks', '_wt_stop_cycle_write_hooks', '_wt_stop_cycle_stop_hook',
         '_wt_stop_cycle_retired_stop_hooks',
        '_receive_cancellation_code_hooks', '_receive_cancellation_write_hooks',
        '_receive_request_epoch_code_hooks',
        '_shutdown_lifecycle_code_hooks',
        '_virtual_rtc_power_off_code_hook',
        '_native_transaction_state', '_native_transaction_devices', '_state_restore_contract',
        '_startup_settings'),
    'FlashBus': ('gate', 'read_gate', 'write_hook'),
    'DSPRuntimeRequestCapture': ('_image', '_mode_callbacks', '_mode_binding_at_request', '_cancellation'),
    'DSPRuntimeRequestEpoch': ('_image', '_mode_callbacks', '_mode_binding_at_request', '_cancellation',
        '_input_enabled', '_output_limit', '_input_timing', '_input_marker', '_audio_stop', '_audio_program'),
    'VirtualReceiveJobUnderflowInputs': ('_image', '_cancellation', '_following'),
    'OpaqueDSPBit0ControlEcho': ('_image', '_cancelled_receive_context'),
    'BSIRegisters': ('_post_timed_timing_binding',),
    'OpaqueDSPDebugControl': ('_image', '_state_callbacks'),
    'OpaqueDSPAudioControl': ('_image', '_state_callbacks'),
    'KnownMCUSherif': ('_state_callbacks', '_word_callbacks'),
    'FMIRQSpillRestore': ('_image', '_sim'),
    'VirtualKeytoneStart': ('_image', '_write_count'),
    'VirtualSecondKeytoneStart': ('_image', '_write_count', '_queued_zero',
        '_queued_ff', '_pending_ff_restart'),
    'VirtualShutdownAudioStart': ('_image', '_write_count', '_queued_zero', '_queued_ff',
        '_pending_ff_restart', '_power_snapshot','_stop_snapshot','_final_afe'),
    'VirtualShutdownWTStop': ('_image','_previous_stops','_previous_starts','_programming','_ff','_shutdown_start'),
    'OpaqueShutdownAnalogPowerRead': ('_image','_off','_power','_retirement','_queue','_low2_successor','_final_afe'),
    'OpaqueShutdownAnalogLow2Clear': ('_image','_off','_power','_queue','_publisher','_zero_successor','_final_afe'),
    'AnalogShutdownAudioFF': ('_image','_low2_successor'),
    'VirtualShutdownFinalOffInput': ('_image','_zero_regs'),
    'OpaqueShutdownSIMOffProbe': ('_image','_read','_diagnostic_read','_regs','_sim',
        '_retry','_zero','_cleanup','_lifecycle'),
    'VirtualKeytoneCycle': ('_image', '_write_count', '_queued_zero', '_queued_ff',
        '_pending_ff_restart', '_prior_stops', '_prior_starts'),
    'VirtualWTStopCycle': ('_image', '_previous_stops', '_previous_starts', '_programming'),
    'OpaqueDSPAudioOffCycle': ('_image', '_prior'),
    'AnalogShutdownCycle': ('_image', '_previous', '_stop_queue'),
    'NativeAudioProgrammingEpoch': ('_image', '_write_count'),
    'AudioRuntimeEpochManager': ('_machine',),
    'OpaqueAFEShutdownClear': ('_image', '_successor_snapshot', '_successor_power'),
    'AnalogShutdownQueuedZero': ('_image','_successor_power'),
    'VirtualCommandedOffInput': ('_image','_successor_power','_successor_stop'),
    'NativeShutdownAudioProgramming': ('_image','_write_count','_successor_power','_successor_stop','_final_afe'),
    'VirtualKeytoneEpoch': ('_image', '_write_count', '_queued_zero', '_queued_ff',
        '_pending_ff_restart', '_prior_stops', '_prior_starts'),
    'KeytonePowerOutputCycle': ('_image', '_read', '_regs', '_keytone', '_programming',
        '_shutdown', '_stop', '_analog', '_afe', '_gain', '_record', '_clock'),
    'VirtualSIMCard': ('_image', '_read', '_regs', '_sim', '_second', '_clock', '_on_irq', '_activation',
        '_dma', '_publication_observer', '_shutdown_cleanup', '_card_config', '_active_source_key'),
    'NativeRetiredSIMDMAStatusReceipt': ('_image', '_source_cache'),
    'VirtualHeadset': ('_image', '_read', '_eint', '_irq_line', '_set_irq', '_clock'),
    'VoiceAFERequests': ('_image', '_read', '_regs', '_clock'),
    'VoiceAnalogBiasRequest': ('_image', '_read', '_regs', '_headset', '_clock'),
    'HeadsetRouteAnalogFFRequest': ('_image', '_read', '_regs', '_bias', '_headset', '_analog', '_clock'),
    'VoiceDACRouteRequests': ('_image', '_read', '_regs', '_source', '_analog', '_record', '_clock'),
    'VirtualHeadsetADCInput': ('_image', '_read', '_regs', '_headset', '_bias', '_route', '_clock'),
    'VirtualAuxiliaryADC': ('_image', '_headset_inputs'),
    'OpaqueVoiceLimiterBit0Set': ('_image', '_read', '_regs', '_cpsr', '_voice', '_wt',
        '_sherif', '_mask', '_record'),
    'OpaqueRetiredSIMDMAIRQFence': ('_image', '_timers'),
    'SIMDMAChannel': ('_image', '_read', '_regs', '_card', '_idle', '_clock', '_transmit', '_on_start', '_delay', '_receive', '_write'),
    'ProvidedClearSecurityEngine': ('_provisioned_bytes',),
    'VirtualNvramSecurityEngine': ('_provisioned_bytes',),
})
INCLUDED = {name: ('config',) for name in
            ('OT208Board', 'Keypad', 'ExternalInterrupts', 'UARTChannel', 'SimCard')}
INCLUDED['BPIRegisters'] = ('output',)

# These source-defined optional records are absent before their actual native
# first invocation. None scaffolds permit hydration; no record is synthesized.
OPTIONAL = {
    'AFEMEDConfigurationCycle': ('_pending_analog_ff',),
    'DSPSecondUpsampleFIRCopy': ('_pending_analog_ff',),
    'VirtualKeytoneStart': ('_pending_analog_ff',),
    'AnalogAudioPowerRequest': ('_partial_low2_clear', '_pending_ff_restart',
                               '_second_queued_zero', '_third_queued_ff'),
    'OpaqueIdleEMIRecoveryRead': ('_frame',),
}
RECORDS = frozenset(('LCDFrame', '_DebugRead', 'VirtualNvramOperation', '_RegisteredBlock', '_Replay', 'AudioEpoch'))


def configuration(machine):
    inputs = getattr(machine, 'variant_metadata', None)
    return dict(profile=machine.profile.snapshot(), state_policy=POLICY,
        scatter_sha256=inputs.get('scatter_sha256') if inputs else None,
        external_sections=[{k: item[k] for k in ('name', 'address', 'size', 'sha256')}
                           for item in inputs['inputs']] if inputs else [],
        native_admission_meter=machine.instruction_meter is not None)


def _prior_schemas_without_commanded_off(machine):
    """Exact prior identities and their independently unissued additions."""
    current = configuration(machine)
    current['profile'].pop('shutdown_policy', None)
    shutdown_zero_only = ('analog_shutdown_queued_zero',)
    manager_only = ('audio_runtime_epochs', *shutdown_zero_only)
    diagnostics_only = ('opaque_sim_t0_diagnostics', *manager_only)
    epochs_only = ('analog_shutdown_epoch', 'native_audio_programming_epoch',
                   'virtual_keytone_epoch', 'keytone_power_output_epoch', *diagnostics_only)
    dma_only = ('sim_dma', *epochs_only)
    clear_only = ('opaque_audio_off_cycle', *dma_only)
    current_sim_variants = [(dict(current, state_policy=NATIVE_AUDIO_EPOCH_POLICY), diagnostics_only),
                            (dict(current, state_policy=SIM_DMA_PROGRAMMING_POLICY), epochs_only),
                            (dict(current, state_policy=FRESH_AUDIO_CLEAR_POLICY), dma_only),
                            (dict(current, state_policy=LOCAL_TEST_SIM_POLICY), clear_only)]
    current_sim_variants.insert(0, (dict(current, state_policy=REUSABLE_AUDIO_EPOCH_POLICY), ()))
    current_sim_variants.insert(0, (dict(current, state_policy=SIM_DMA_TRANSMIT_POLICY), ()))
    current_sim_variants.insert(0, (dict(current, state_policy=BPI_OUTPUT_POLICY), ()))
    current_sim_variants.insert(1, (dict(current, state_policy=SIM_T0_DIAGNOSTICS_POLICY), manager_only))
    current_sim_variants = [(config, tuple(dict.fromkeys((*omitted,*shutdown_zero_only))))
                            for config,omitted in current_sim_variants]
    current_sim_variants.insert(0,(dict(current,state_policy=COLD_RECEIVE_POLICY),shutdown_zero_only))
    # This new card policy requires a real cold activation. No older no-SIM
    # archive may create its controller, backend, FIFO or request history.
    if machine.profile.sim_policy == 'virtual-card':
        return tuple(current_sim_variants)
    card_only = ('virtual_sim_card', *clear_only)
    fresh_audio_only = ('virtual_wt_stop_cycle', *card_only)
    power_cycle_only = ('keytone_power_output_cycle', *fresh_audio_only)
    start_cycle_only = ('virtual_keytone_cycle', *power_cycle_only)
    programming_only = ('native_audio_programming_cycle', *start_cycle_only)
    shutdown_only = ('analog_shutdown_output_cycle', *programming_only)
    third_off_only = ('opaque_third_audio_off_control', *shutdown_only)
    third_stop_only = ('virtual_third_wt_stop_service', *third_off_only)
    ff_only = ('analog_second_keytone_queued_ff', *third_stop_only)
    zero_only = ('analog_second_keytone_queued_zero', *ff_only)
    keytone_only = ('virtual_second_keytone_start', *zero_only)
    vbi_only = ('vbi_third_audio_notification', *keytone_only)
    operation_only = ('opaque_third_afe_audio_operation_reassert', *vbi_only)
    med_only = ('afe_third_med_configuration_cycle', *operation_only)
    copy_only = ('dsp_third_upsample_fir_copy', *med_only)
    low2_only = ('opaque_second_analog_audio_power_low2_clear', *copy_only)
    analog_only = ('opaque_second_analog_audio_power_read', *low2_only)
    opaque_and_analog = ('opaque_second_audio_off_control', *analog_only)
    variants = [*current_sim_variants,
                (dict(current, state_policy=FRESH_AUDIO_REQUEST_POLICY), card_only),
                (dict(current, state_policy=KEYTONE_POWER_CYCLE_POLICY), fresh_audio_only),
                (dict(current, state_policy=KEYTONE_CYCLE_POLICY), power_cycle_only),
                (dict(current, state_policy=AUDIO_PROGRAMMING_CYCLE_POLICY), start_cycle_only),
                (dict(current, state_policy=ANALOG_SHUTDOWN_CYCLE_POLICY), programming_only),
                (dict(current, state_policy=THIRD_AUDIO_OFF_POLICY), shutdown_only),
                (dict(current, state_policy=THIRD_STOP_POLICY), third_off_only),
                (dict(current, state_policy=SECOND_KEYTONE_FF_POLICY), third_stop_only),
                (dict(current, state_policy=SECOND_KEYTONE_ZERO_POLICY), ff_only),
                (dict(current, state_policy=SECOND_KEYTONE_POLICY), zero_only),
                (dict(current, state_policy=THIRD_VBI_POLICY), keytone_only),
                (dict(current, state_policy=THIRD_OPERATION_POLICY), vbi_only),
                (dict(current, state_policy=THIRD_MED_POLICY), operation_only),
                (dict(current, state_policy=THIRD_FIR_POLICY), med_only),
                (dict(current, state_policy=SECOND_ANALOG_CLEAR_POLICY), copy_only),
                (dict(current, state_policy=SECOND_ANALOG_READ_POLICY), low2_only),
                (dict(current, state_policy=SECOND_AUDIO_OFF_POLICY), analog_only),
                (dict(current, state_policy=SECOND_STOP_POLICY), opaque_and_analog)]
    if getattr(machine.profile, 'second_keytone_start_policy', 'strict') == 'strict':
        for config, omitted in tuple(variants):
            profile = dict(config['profile'])
            profile.pop('second_keytone_start_policy', None)
            variants.append((dict(config, profile=profile), omitted))
    if getattr(machine.profile, 'second_wt_stop_policy', 'strict') == 'strict':
        prior_profile = dict(current['profile'])
        prior_profile.pop('second_wt_stop_policy', None)
        prior_profile.pop('second_keytone_start_policy', None)
        variants.extend((
            (dict(current, state_policy=SECOND_STOP_POLICY, profile=prior_profile), opaque_and_analog),
            (dict(current, state_policy=LEGACY_POLICY, profile=prior_profile),
                (*opaque_and_analog, 'virtual_second_wt_stop_service'))))
    if getattr(machine.profile, 'third_wt_stop_policy', 'strict') == 'strict':
        for config, omitted in tuple(variants):
            profile = dict(config['profile'])
            profile.pop('third_wt_stop_policy', None)
            variants.append((dict(config, profile=profile), omitted))
    if getattr(machine.profile, 'keytone_cycle_policy', 'strict') == 'strict':
        for config, omitted in tuple(variants):
            profile = dict(config['profile'])
            profile.pop('keytone_cycle_policy', None)
            variants.append((dict(config, profile=profile), omitted))
    if getattr(machine.profile, 'audio_cycle_policy', 'strict') == 'strict':
        for config, omitted in tuple(variants):
            profile = dict(config['profile'])
            profile.pop('audio_cycle_policy', None)
            variants.append((dict(config, profile=profile), omitted))
    return tuple(variants)


def _prior_schemas_with_commanded_off(machine):
    """The new virtual input never appears merely by loading an old state."""
    if machine.profile.shutdown_policy != 'strict':
        return ()
    added = ('virtual_commanded_off', 'opaque_afe_shutdown_clear')
    current = configuration(machine)
    old_profile = dict(current['profile'])
    old_profile.pop('shutdown_policy')
    legacy29 = (dict(current, state_policy=DELAYED_SHUTDOWN_ZERO_POLICY, profile=old_profile), added)
    older = tuple((config, tuple(dict.fromkeys((*omitted, *added))))
                  for config, omitted in _prior_schemas_without_commanded_off(machine))
    return (legacy29, *older)


def _prior_schemas_with_cancellation(machine):
    """An older archive gains only an unissued cancellation observer."""
    current = configuration(machine)
    added = ('native_receive_job_cancellation',)
    prior = ((dict(current, state_policy=COMMANDED_SHUTDOWN_POLICY), added),)
    return (*prior, *((config, tuple(dict.fromkeys((*omitted, *added))))
                       for config, omitted in _prior_schemas_with_commanded_off(machine)))


def _prior_schemas_with_shutdown_programming(machine):
    """Retain complete prior shutdown/cancellation receipts; add no input credit."""
    current = configuration(machine)
    added = ('shutdown_audio_programming',)
    prior = ((dict(current, state_policy=RECEIVE_CANCELLATION_POLICY), added),)
    return (*prior, *((config, tuple(dict.fromkeys((*omitted, *added))))
                       for config, omitted in _prior_schemas_with_cancellation(machine)))


def _prior_schemas_with_runtime_epoch(machine):
    """Retain exact V32 histories; a new CPU-output owner starts unissued."""
    current=configuration(machine)
    added=('dsp_runtime_request_epoch',)
    prior=((dict(current,state_policy=SHUTDOWN_PROGRAMMING_POLICY),added),)
    return (*prior,*((config,tuple(dict.fromkeys((*omitted,*added))))
                     for config,omitted in _prior_schemas_with_shutdown_programming(machine)))


def _prior_schemas_with_shutdown_start(machine):
    """Old archives add passive receipts only; no selected new start inputs."""
    if machine.profile.shutdown_audio_start_policy != 'strict':
        return ()
    current=configuration(machine)
    added=('virtual_shutdown_audio_start','native_shutdown_lifecycle')
    variants=((dict(current,state_policy=REPLACEMENT_RECEIVE_OUTPUT_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))
          for config,omitted in _prior_schemas_with_runtime_epoch(machine)))
    result=[]
    for config,omitted in variants:
        config=deepcopy(config)
        config['profile'].pop('shutdown_audio_start_policy',None)
        result.append((config,omitted))
    return tuple(result)


def _prior_schemas_with_job2(machine):
    """Legacy archives retain strict job2 inputs and all existing histories."""
    if machine.profile.receive_job2_policy!='strict':return ()
    current=configuration(machine);current['profile'].pop('receive_job2_policy')
    variants=[(dict(current,state_policy=FEELING_OFF_START_POLICY),())]
    for config,omitted in _prior_schemas_with_shutdown_start(machine):
        config=deepcopy(config);config['profile'].pop('receive_job2_policy',None)
        variants.append((config,omitted))
    return tuple(variants)


def _prior_schemas_with_shutdown_ff(machine):
    """Preserve selected V35 inputs; add only an unissued CPU-output observer."""
    added=('analog_shutdown_audio_ff',)
    return ((dict(configuration(machine),state_policy=JOB2_INPUT_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))
          for config,omitted in _prior_schemas_with_job2(machine)))


def _prior_schemas_with_shutdown_stop(machine):
    """A new default-strict stop observer never reconstructs a prior request."""
    if machine.profile.shutdown_wt_stop_policy!='strict':return ()
    added=('virtual_shutdown_wt_stop','opaque_shutdown_audio_off_cycle')
    variants=((dict(configuration(machine),state_policy=FEELING_OFF_FF_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))for config,omitted in _prior_schemas_with_shutdown_ff(machine)))
    result=[]
    for config,omitted in variants:
        config=deepcopy(config);config['profile'].pop('shutdown_wt_stop_policy',None)
        result.append((config,omitted))
    return tuple(result)


def _prior_schemas_with_cpu_confinements(machine):
    """Two CPU-only observers retain exact selected V37 input histories."""
    added=('opaque_shutdown_analog_power','opaque_dsp_bit0_clear')
    return ((dict(configuration(machine),state_policy=FEELING_OFF_STOP_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))
          for config,omitted in _prior_schemas_with_shutdown_stop(machine)))


def _prior_schemas_with_resource99_low2(machine):
    """An actual later partial-output receipt is never reconstructed."""
    added=('opaque_shutdown_analog_low2',)
    return ((dict(configuration(machine),state_policy=CPU_CONFINEMENT_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))
          for config,omitted in _prior_schemas_with_cpu_confinements(machine)))


def _prior_schemas_with_fm_irq(machine):
    """Retain exact V39 partial authority; add only an unissued CPU observer."""
    added = ('fm_irq_spill',)
    return ((dict(configuration(machine), state_policy=RESOURCE99_LOW2_POLICY), added),
        *((config, tuple(dict.fromkeys((*omitted, *added))))
          for config, omitted in _prior_schemas_with_resource99_low2(machine)))


def _prior_schemas_with_final_cleanup(machine):
    """The final input is prospective; exact V40 taint/history stays mandatory."""
    if machine.profile.shutdown_final_policy!='strict':return ()
    added=('analog_shutdown_final_zero','virtual_shutdown_final_off','opaque_afe_final_shutdown_clear')
    variants=((dict(configuration(machine),state_policy=FM_IRQ_SPILL_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))for config,omitted in _prior_schemas_with_fm_irq(machine)))
    result=[]
    for config,omitted in variants:
        config=deepcopy(config);config['profile'].pop('shutdown_final_policy',None)
        result.append((config,omitted))
    return tuple(result)


def _prior_schemas_with_completed_sim_dma(machine):
    """Add unissued passive owners; never reconstruct a prior status receipt."""
    added = ('sim_dma_status_receipt', 'opaque_completed_sim_dma_fence')
    return ((dict(configuration(machine), state_policy=RESOURCE99_FINAL_CLEANUP_POLICY), added),
        *((config, tuple(dict.fromkeys((*omitted, *added))))
          for config, omitted in _prior_schemas_with_final_cleanup(machine)))


def _prior_schemas_with_shutdown_sim_off(machine):
    """Keep every V42 status/fence receipt; add one unissued masked reader."""
    added=('opaque_shutdown_sim_off_probe',)
    return ((dict(configuration(machine),state_policy=COMPLETED_SIM_DMA_FENCE_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))
          for config,omitted in _prior_schemas_with_completed_sim_dma(machine)))


def _prior_schemas_with_completed_sim_irq(machine):
    """Retain every V43/V42 source and add only the unissued IRQ discard."""
    added=('opaque_completed_sim_dma_irq_fence',)
    return ((dict(configuration(machine),state_policy=SHUTDOWN_SIM_OFF_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))
          for config,omitted in _prior_schemas_with_shutdown_sim_off(machine)))


def _prior_schemas_with_virtual_rtc_power_off(machine):
    """The native command history survives; the new virtual cut is unissued."""
    added = ('virtual_rtc_power_off',)
    return ((dict(configuration(machine), state_policy=COMPLETED_SIM_DMA_IRQ_FENCE_POLICY), added),
        *((config, tuple(dict.fromkeys((*omitted, *added))))
          for config, omitted in _prior_schemas_with_completed_sim_irq(machine)))


def _prior_schemas_with_pending_sim_irq(machine):
    """Add one unissued category owner; retain the actual V45 virtual cut."""
    added=('opaque_pending_sim_dma_irq_fence',)
    return ((dict(configuration(machine),state_policy=VIRTUAL_RTC_POWER_OFF_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))
          for config,omitted in _prior_schemas_with_virtual_rtc_power_off(machine)))


def _prior_schemas_with_prospective_sim_t0(machine):
    """Only a fresh passive observer is added; never adopt a past publication."""
    added = ('sim_t0_publication_receipt', 'opaque_published_sim_dma_irq_fence')
    return ((dict(configuration(machine), state_policy=PENDING_SIM_DMA_IRQ_FENCE_POLICY), added),
        *((config, tuple(dict.fromkeys((*omitted, *added))))
          for config, omitted in _prior_schemas_with_pending_sim_irq(machine)))


def _prior_schemas_with_cold_first_tone(machine):
    """Only an unissued or original legacy FIR may lack the cold receipt."""
    return ((dict(configuration(machine),state_policy=PROSPECTIVE_SIM_T0_PUBLICATION_POLICY),()),
        *_prior_schemas_with_prospective_sim_t0(machine))


def _prior_schemas_with_retired_sim_dma_status(machine):
    """Add unissued retired-card observers, never a past accepted status read."""
    added=('retired_sim_dma_status_receipt','opaque_retired_sim_dma_fence')
    return ((dict(configuration(machine),state_policy=COLD_FIRST_TONE_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))
          for config,omitted in _prior_schemas_with_cold_first_tone(machine)))


def _prior_schemas_with_retired_sim_irq(machine):
    """Keep the actual V49 status/discard; add only an unissued wake reader."""
    added=('opaque_retired_sim_dma_irq_fence',)
    return ((dict(configuration(machine),state_policy=RETIRED_SIM_DMA_STATUS_POLICY),added),
        *((config,tuple(dict.fromkeys((*omitted,*added))))
          for config,omitted in _prior_schemas_with_retired_sim_dma_status(machine)))


def _prior_schemas_with_headset(machine):
    """Old states may gain only a pristine, inactive accessory endpoint."""
    added = ('virtual_headset',)
    return ((dict(configuration(machine), state_policy=RETIRED_SIM_CTIRQ_WAKE_POLICY), added),
        *((config, tuple(dict.fromkeys((*omitted, *added))))
          for config, omitted in _prior_schemas_with_retired_sim_irq(machine)))


def _prior_schemas_with_voice_requests(machine):
    """A new voice request observer starts empty, never from a retained latch."""
    added = ('voice_afe_requests',)
    return ((dict(configuration(machine), state_policy=VIRTUAL_HEADSET_POLICY), added),
        *((config, tuple(dict.fromkeys((*omitted, *added))))
          for config, omitted in _prior_schemas_with_headset(machine)))


def _prior_schemas_with_voice_limiter(machine):
    """Older archives gain only an unissued limiter confinement observer."""
    added = ('opaque_voice_limiter_bit0',)
    return ((dict(configuration(machine), state_policy=VOICE_AFE_REQUEST_POLICY), added),
        *((config, tuple(dict.fromkeys((*omitted, *added))))
          for config, omitted in _prior_schemas_with_voice_requests(machine)))


def _prior_schemas_with_headset_bias(machine):
    """Only an unissued bias owner and unissued/legacy third FIR can migrate."""
    added = ('voice_analog_bias_request',)
    return ((dict(configuration(machine), state_policy=VOICE_LIMITER_POLICY), added),
        *((config, tuple(dict.fromkeys((*omitted, *added))))
          for config, omitted in _prior_schemas_with_voice_limiter(machine)))


def _prior_schemas_with_headset_ff(machine):
    """A newly observed same-word route output requires a fresh native store."""
    added = ('headset_route_analog_ff_request',)
    return ((dict(configuration(machine), state_policy=HEADSET_BIAS_THIRD_POLICY), added),
        *((config, tuple(dict.fromkeys((*omitted, *added))))
          for config, omitted in _prior_schemas_with_headset_bias(machine)))


def _prior_schemas_with_adc_voice_dac(machine):
    """Old archives gain pristine request owners and no past ADC publication."""
    added = ('voice_dac_route_requests', 'virtual_headset_adc_input')
    prior = ((dict(configuration(machine), state_policy=HEADSET_ROUTE_POLICY), ()),
             *_prior_schemas_with_headset_ff(machine))
    variants = []
    for config, omitted in prior:
        profile = dict(config['profile'])
        profile.pop('headset_adc_policy')
        variants.append((dict(config, profile=profile),
                         tuple(dict.fromkeys((*omitted, *added)))))
    return tuple(variants)


def _prior_schemas_with_second_headset_output(machine):
    """A second accessory output needs a future observed CPU store."""
    return ((dict(configuration(machine), state_policy=HEADSET_ADC_VOICE_DAC_POLICY), ()),
            *_prior_schemas_with_adc_voice_dac(machine))


def _prior_schemas_with_voice_nonzero_profile(machine):
    """Future copy/read observers cannot reconstruct a past native action."""
    added = ('opaque_voice_analog_nonzero_read',)
    prior = ((dict(configuration(machine), state_policy=SECOND_HEADSET_OUTPUT_POLICY), ()),
             *_prior_schemas_with_second_headset_output(machine))
    return tuple((config, tuple(dict.fromkeys((*omitted, *added))))
                 for config, omitted in prior)


def _prior_schemas_with_profile_vlb(machine):
    """A later native OR8 store adds only its pristine nullable observer."""
    return ((dict(configuration(machine), state_policy=VOICE_NONZERO_PROFILE_COPY_POLICY), ()),
            *_prior_schemas_with_voice_nonzero_profile(machine))


def _prior_schemas_with_copy_sequences(machine):
    """Old first-profile history never synthesizes a subsequent CPU store."""
    return ((dict(configuration(machine), state_policy=PROFILE_VLB_POLICY), ()),
            *_prior_schemas_with_profile_vlb(machine))


def _prior_schemas_with_vlb_sequences(machine):
    """Later OR8 requests require fresh observed coefficient-copy receipts."""
    return ((dict(configuration(machine), state_policy=OBSERVED_COPY_SEQUENCES_POLICY), ()),
            *_prior_schemas_with_copy_sequences(machine))


def _prior_schemas_with_voice_dac_shutdown(machine):
    """A past analog request cannot reconstruct its later native shutdown."""
    prior=((dict(configuration(machine), state_policy=OBSERVED_VLB_SEQUENCES_POLICY), ()),
        *_prior_schemas_with_vlb_sequences(machine))
    return tuple((config,tuple(dict.fromkeys((*omitted,'opaque_voice_dac_shutdown'))))
        for config,omitted in prior)


def _prior_schemas_with_vapdn_route_update(machine):
    """The later native control read and queue stores require their own proof."""
    prior=((dict(configuration(machine),state_policy=VOICE_DAC_SHUTDOWN_POLICY),()),
        *_prior_schemas_with_voice_dac_shutdown(machine))
    return tuple((config,tuple(dict.fromkeys((*omitted,'opaque_vapdn_route_update'))))
        for config,omitted in prior)


def _prior_schemas_with_voice_audio_off_zero(machine):
    """Old profiles have no post-voice input capability or historical receipt."""
    if machine.profile.voice_audio_off_policy!='strict':
        return ()
    prior=((dict(configuration(machine),state_policy=VAPDN_ROUTE_UPDATE_POLICY),()),
        *_prior_schemas_with_vapdn_route_update(machine))
    result=[]
    for config,omitted in prior:
        profile=dict(config['profile']);profile.pop('voice_audio_off_policy')
        result.append((dict(config,profile=profile),
            tuple(dict.fromkeys((*omitted,'virtual_voice_audio_off_zero')))))
    return tuple(result)


def _prior_schemas(machine):
    """An actual earlier virtual input never synthesizes its later CPU clear."""
    prior=((dict(configuration(machine),state_policy=VIRTUAL_POST_VOICE_ZERO_POLICY),()),
        *_prior_schemas_with_voice_audio_off_zero(machine))
    return tuple((config,tuple(dict.fromkeys((*omitted,'opaque_voice_afe_off_clear'))))
        for config,omitted in prior)


def configuration_variants(machine):
    """Retain old histories; add only new independently unissued observers."""
    return tuple(config for config, omitted in _prior_schemas(machine))


def read_memory_for_archive(machine, address, size):
    """Inspect one declared ordinary region without consuming unknown bytes.

    Representatives and their separate uncertainty/provenance owners are both
    archived. This entry point never supplies data to a functional device read.
    """
    if (type(address) is not int or type(size) is not int
            or not any(address == region.base and size == region.size
                       for region in machine.memory.descriptors)):
        raise ValueError('OT208 archive inspection requires one complete ordinary region')
    return machine.diagnostic_memory_read(address, size)


def _objects(machine):
    """Visit actual model instances; never invoke a callback or device read."""
    seen, result = set(), []
    def visit(value):
        if id(value) in seen:
            return
        seen.add(id(value))
        if type(value).__module__.startswith('ot208.') and hasattr(value, '__dict__'):
            result.append(value)
            for field, child in vars(value).items():
                if field not in ('profile', '_image') and not callable(child):
                    visit(child)
        elif isinstance(value, dict):
            for child in value.values(): visit(child)
        elif isinstance(value, (tuple, list, deque, set, frozenset)):
            for child in value: visit(child)
    visit(machine)
    return result


def _boundary(machine):
    if getattr(machine, '_startup_settings', None) is not None:
        raise ValueError('Wait for OT208 startup settings to finish before saving a state')
    if machine.pending is not None and not (
            type(machine.pending) is tuple and len(machine.pending) == 2
            and machine.pending[0] == 'stop' and type(machine.pending[1]) is str):
        raise ValueError('OT208 state cannot resume a diagnostic trap or unfinished host retry')
    if machine.device_transaction is not None or machine.remap_pending is not None:
        raise ValueError('OT208 state requires a completed MMIO/remap boundary')
    if machine._active_opaque_control is not None:
        raise ValueError('OT208 state cannot interrupt an exclusive opaque sequence')
    if machine.flash_bus is not None and (machine.flash_bus.pending or machine.flash_bus.gate.active):
        raise ValueError('OT208 state cannot interrupt a temporary flash-bus overlay')
    if any(getattr(machine.cpu, field) is not None for field in
           ('_pending_unaligned', '_pending_thumb_bx_pc', '_pending_exception')):
        raise ValueError('OT208 state requires a completed CPU compatibility boundary')
    for field in ('remap_gate', 'deadline_gate', 'frame_gate', 'sleep_gate',
                  'opaque_sequence_gate', 'opaque_debug_gate'):
        if getattr(getattr(machine, field, None), 'active', False):
            raise ValueError('OT208 state cannot interrupt an armed transition: ' + field)
    for owner in _objects(machine):
        if getattr(owner, 'sequence_pending', False):
            raise ValueError('OT208 state cannot interrupt ' + type(owner).__name__)
    if machine.board.remap_state not in (0, 2, 3):
        raise ValueError('Invalid OT208 remap state')


def before_save(machine):
    _boundary(machine)
    _scaffold_optional(machine)
    if machine.audio_runtime_epochs is not None:
        from .wt_tone_off_completion import validate_pending_tone_completion
        for row in machine.audio_runtime_epochs.epochs:
            row.stop.validate_state()
            row.off.validate_state()
            row.shutdown.validate_state()
            validate_pending_tone_completion(row.stop, row.off)
            row.program.validate_state()
            row.tone.validate_state()
    _validate_cold_first_tone(machine)
    _validate_cold_receive(machine)
    _validate_native_cancellation(machine)
    _validate_runtime_epoch(machine)
    _validate_shutdown_start(machine)
    _validate_virtual_rtc_power_off(machine)
    _validate_shutdown_sim_off_probe(machine)
    if machine.virtual_sim_card is not None:
        machine.virtual_sim_card.validate_state()
    if machine.sim_dma is not None:
        machine.sim_dma.validate_state()
    if machine.opaque_sim_t0_diagnostics is not None:
        machine.opaque_sim_t0_diagnostics.validate_state()
    _validate_completed_sim_dma_fence(machine)
    _validate_retired_sim_dma_fence(machine)
    _validate_retired_sim_dma_irq_fence(machine)
    _validate_completed_sim_dma_irq_fence(machine)
    _validate_pending_sim_dma_irq_fence(machine)
    _validate_sim_t0_publication(machine)
    _validate_published_sim_dma_irq_fence(machine)
    _validate_fm_irq_spill(machine)
    from .headset_state import validate_headset
    validate_headset(machine)
    _validate_voice_afe_requests(machine)
    _validate_voice_limiter(machine)
    _validate_voice_bias(machine)
    _validate_headset_ff(machine)
    _validate_voice_dac_route(machine)
    _validate_voice_analog_nonzero(machine)
    _validate_voice_dac_shutdown(machine)
    _validate_vapdn_route_update(machine)
    _validate_voice_audio_off_zero(machine)
    _validate_voice_afe_off_clear(machine)
    from .game_midi_request import validate_exit_cleanup
    validate_exit_cleanup(machine)
    _validate_runtime_audio_profile(machine)
    _validate_vlb_profile_set(machine)
    _validate_headset_adc(machine)
    _validate_third_followup(machine)
    _validate_third_audio_off(machine)
    _validate_initial_order_programming(machine)
    if machine.flash_bus is not None:
        machine.flash_bus.restore()  # Retire temporary bus overlays, not commands.
    meter = machine.instruction_meter
    machine._state_native_meter = meter.meter_snapshot() if meter is not None else None
    runtime = machine.dsp_runtime_request
    bsi = machine.bsi
    if runtime is not None and runtime._mode_binding_at_request is not None and runtime._mode_binding_at_request is not runtime._mode_callbacks:
        raise ValueError('OT208 state cannot repair a replaced native mode callback binding')
    if bsi is not None and bsi._post_timed_timing_binding is not None and bsi._post_timed_timing_binding is not bsi.tdma_timing_snapshot:
        raise ValueError('OT208 state cannot repair a replaced BSI timing callback binding')
    machine._state_bindings = dict(
        runtime_mode=(runtime is not None and runtime._mode_binding_at_request is not None),
        bsi_timing=(bsi is not None and bsi._post_timed_timing_binding is not None),
        bfe_memory_guard=machine._bfe_setup_memory_hooks is not None)


def _initialize(machine):
    # These frozen records originate in module constants. Hydration must never
    # mutate a constant also used by the active phone on a rejected load.
    if machine.opaque_dsp_debug_cache is not None:
        machine.opaque_dsp_debug_cache._sites = deepcopy(machine.opaque_dsp_debug_cache._sites)
    machine._state_native_meter = None
    machine._state_bindings = None
    _scaffold_optional(machine)
    # Constructor policy/data contracts, excluded from archives themselves.
    machine._state_restore_contract = {
        'components': {field: type(value) for field, value in vars(machine).items()
                       if type(value).__module__.startswith('ot208.') and field != 'profile'},
        'board_components': {field: type(value) for field, value in vars(machine.board).items()
                            if type(value).__module__.startswith('ot208.')},
        'policy': [(owner, {field: deepcopy(value) for field, value in vars(owner).items()
                           if field in ('enabled', '_enabled', 'base', 'instructions_per_tick',
                                        'instructions_per_qbit', '_delay', '_allow_job_batches',
                                        '_allow_second_batch', '_sites')
                           and not (type(owner).__name__ == 'FlashBus' and field == 'enabled')})
                   for owner in _objects(machine)]}


def construct(machine):
    from .machine import OT208Machine
    replacement = OT208Machine(machine.firmware.path, machine.profile,
                               trace=machine.trace, stop_at=machine.stop_at)
    _initialize(replacement)
    return replacement


def _scaffold_optional(machine):
    for owner in _objects(machine):
        for field in OPTIONAL.get(type(owner).__name__, ()):
            if not hasattr(owner, field): setattr(owner, field, None)


def validate_archive(machine, manifest, blobs):
    """Require complete source-defined fields; missing histories never default."""
    from phoneemu.savestates import StateGraph, _json, sha256
    registry = StateGraph(state_adapter())
    root = manifest['graph']['root']
    nodes = manifest['graph']['nodes']
    if (type(root) is not dict or set(root) != {'ref'} or type(root['ref']) is not int
            or not 0 <= root['ref'] < len(nodes)
            or nodes[root['ref']].get('cls') != 'ot208.machine.OT208Machine'):
        raise ValueError('Invalid OT208 root object')
    _prepare_retry_scaffolds(machine, nodes)
    additions = set()
    missing_analog_fields = set()
    legacy_voice_afe_clear = False
    legacy_bpi_output = False
    legacy_cold_receive = False
    prior_card_dma_field = False
    legacy_cold_followup = False
    legacy_third_followup = False
    legacy_headset_followup = False
    legacy_audio_profile_copy = False
    legacy_vlb_profile_set = False
    legacy_audio_copy_sequence = False
    legacy_vlb_sequence = False
    for config, omitted in _prior_schemas(machine):
        if manifest['identity']['configuration_sha256'] == sha256(_json(config)).hexdigest():
            legacy_voice_afe_clear = True
            if 'opaque_voice_afe_off_clear' in nodes[root['ref']]['attrs']:
                raise ValueError('Legacy OT208 archive cannot supply a future AFE bit0 clear')
            if config['state_policy'] == VIRTUAL_POST_VOICE_ZERO_POLICY:
                additions.update(omitted)
                break
            if 'virtual_voice_audio_off_zero' in nodes[root['ref']]['attrs']:
                raise ValueError('Legacy OT208 archive cannot supply a future virtual post-voice input')
            if config['state_policy'] == VAPDN_ROUTE_UPDATE_POLICY:
                additions.update(omitted)
                break
            if 'opaque_vapdn_route_update' in nodes[root['ref']]['attrs']:
                raise ValueError('Legacy OT208 archive cannot supply a future VAPDN route update')
            if config['state_policy'] == VOICE_DAC_SHUTDOWN_POLICY:
                additions.update(omitted)
                break
            if 'opaque_voice_dac_shutdown' in nodes[root['ref']]['attrs']:
                raise ValueError('Legacy OT208 archive cannot supply a future voice DAC shutdown')
            missing_analog_fields.add('_voice_dac_shutdown')
            if config['state_policy'] == OBSERVED_VLB_SEQUENCES_POLICY:
                additions.update(omitted)
                break
            legacy_vlb_sequence = True
            if config['state_policy'] == OBSERVED_COPY_SEQUENCES_POLICY:
                additions.update(omitted)
                break
            legacy_audio_copy_sequence = True
            if config['state_policy'] == PROFILE_VLB_POLICY:
                additions.update(omitted)
                break
            legacy_vlb_profile_set = True
            if config['state_policy'] == VOICE_NONZERO_PROFILE_COPY_POLICY:
                additions.update(omitted)
                break
            legacy_audio_profile_copy = True
            if 'opaque_voice_analog_nonzero_read' in nodes[root['ref']]['attrs']:
                raise ValueError('Legacy OT208 archive cannot supply a future native13 read')
            if config['state_policy'] == SECOND_HEADSET_OUTPUT_POLICY:
                additions.update(omitted)
                break
            legacy_headset_followup = True
            if config['state_policy'] == HEADSET_ADC_VOICE_DAC_POLICY:
                additions.update(omitted)
                break
            legacy_third_followup = config['state_policy'] not in (HEADSET_BIAS_THIRD_POLICY, HEADSET_ROUTE_POLICY)
            missing_analog_fields.add('_voice_dac_route')
            for field in ('voice_dac_route_requests', 'virtual_headset_adc_input'):
                if field in nodes[root['ref']]['attrs']:
                    raise ValueError('Legacy OT208 archive cannot supply future route or ADC histories')
            if ('virtual_headset' in nodes[root['ref']]['attrs']
                    and config['state_policy'] not in (VIRTUAL_HEADSET_POLICY, VOICE_AFE_REQUEST_POLICY, VOICE_LIMITER_POLICY, HEADSET_BIAS_THIRD_POLICY, HEADSET_ROUTE_POLICY)):
                raise ValueError('Legacy OT208 archive cannot supply future headset actions')
            if ('voice_afe_requests' in nodes[root['ref']]['attrs']
                    and config['state_policy'] not in (VOICE_AFE_REQUEST_POLICY, VOICE_LIMITER_POLICY, HEADSET_BIAS_THIRD_POLICY, HEADSET_ROUTE_POLICY)):
                raise ValueError('Legacy OT208 archive cannot supply future voice requests')
            if ('opaque_voice_limiter_bit0' in nodes[root['ref']]['attrs']
                    and config['state_policy'] not in (VOICE_LIMITER_POLICY, HEADSET_BIAS_THIRD_POLICY, HEADSET_ROUTE_POLICY)):
                raise ValueError('Legacy OT208 archive cannot supply future voice limiter history')
            if ('voice_analog_bias_request' in nodes[root['ref']]['attrs']
                    and config['state_policy'] not in (HEADSET_BIAS_THIRD_POLICY, HEADSET_ROUTE_POLICY)):
                raise ValueError('Legacy OT208 archive cannot supply future microphone bias requests')
            if ('headset_route_analog_ff_request' in nodes[root['ref']]['attrs']
                    and config['state_policy'] != HEADSET_ROUTE_POLICY):
                raise ValueError('Legacy OT208 archive cannot supply a future headset-route FF request')
            additions.update(omitted)
            if config['state_policy'] in (RETIRED_SIM_CTIRQ_WAKE_POLICY, VIRTUAL_HEADSET_POLICY, VOICE_AFE_REQUEST_POLICY, VOICE_LIMITER_POLICY, HEADSET_BIAS_THIRD_POLICY, HEADSET_ROUTE_POLICY):
                break
            if (config['state_policy'] != RETIRED_SIM_DMA_STATUS_POLICY
                    and any(field in nodes[root['ref']]['attrs'] for field in
                        ('retired_sim_dma_status_receipt','opaque_retired_sim_dma_fence'))):
                raise ValueError('Legacy OT208 archive cannot supply future retired SIM DMA observers')
            if 'opaque_retired_sim_dma_irq_fence' in nodes[root['ref']]['attrs']:
                raise ValueError('Legacy OT208 archive cannot supply a future retired SIM IRQ observer')
            additions.update(omitted)
            legacy_cold_followup = config['state_policy'] not in (COLD_FIRST_TONE_POLICY, RETIRED_SIM_DMA_STATUS_POLICY)
            if config['state_policy'] not in(RESOURCE99_FINAL_CLEANUP_POLICY,COMPLETED_SIM_DMA_FENCE_POLICY,SHUTDOWN_SIM_OFF_POLICY,COMPLETED_SIM_DMA_IRQ_FENCE_POLICY,VIRTUAL_RTC_POWER_OFF_POLICY,PENDING_SIM_DMA_IRQ_FENCE_POLICY,PROSPECTIVE_SIM_T0_PUBLICATION_POLICY,COLD_FIRST_TONE_POLICY,RETIRED_SIM_DMA_STATUS_POLICY):
                missing_analog_fields.add('_shutdown_audio_final_zero')
            if config['state_policy'] not in(RESOURCE99_LOW2_POLICY,FM_IRQ_SPILL_POLICY,RESOURCE99_FINAL_CLEANUP_POLICY,COMPLETED_SIM_DMA_FENCE_POLICY,SHUTDOWN_SIM_OFF_POLICY,COMPLETED_SIM_DMA_IRQ_FENCE_POLICY,VIRTUAL_RTC_POWER_OFF_POLICY,PENDING_SIM_DMA_IRQ_FENCE_POLICY,PROSPECTIVE_SIM_T0_PUBLICATION_POLICY,COLD_FIRST_TONE_POLICY,RETIRED_SIM_DMA_STATUS_POLICY):
                missing_analog_fields.add('_shutdown_audio_low2')
            if config['state_policy'] not in(FEELING_OFF_FF_POLICY,FEELING_OFF_STOP_POLICY,CPU_CONFINEMENT_POLICY,RESOURCE99_LOW2_POLICY,FM_IRQ_SPILL_POLICY,RESOURCE99_FINAL_CLEANUP_POLICY,COMPLETED_SIM_DMA_FENCE_POLICY,SHUTDOWN_SIM_OFF_POLICY,COMPLETED_SIM_DMA_IRQ_FENCE_POLICY,VIRTUAL_RTC_POWER_OFF_POLICY,PENDING_SIM_DMA_IRQ_FENCE_POLICY,PROSPECTIVE_SIM_T0_PUBLICATION_POLICY,COLD_FIRST_TONE_POLICY,RETIRED_SIM_DMA_STATUS_POLICY):missing_analog_fields.add('_shutdown_audio_ff')
            legacy_bpi_output = config['state_policy'] not in (BPI_OUTPUT_POLICY,COLD_RECEIVE_POLICY,DELAYED_SHUTDOWN_ZERO_POLICY,COMMANDED_SHUTDOWN_POLICY,RECEIVE_CANCELLATION_POLICY,SHUTDOWN_PROGRAMMING_POLICY,REPLACEMENT_RECEIVE_OUTPUT_POLICY,FEELING_OFF_START_POLICY,JOB2_INPUT_POLICY,FEELING_OFF_FF_POLICY,FEELING_OFF_STOP_POLICY,CPU_CONFINEMENT_POLICY,RESOURCE99_LOW2_POLICY,FM_IRQ_SPILL_POLICY,RESOURCE99_FINAL_CLEANUP_POLICY,COMPLETED_SIM_DMA_FENCE_POLICY,SHUTDOWN_SIM_OFF_POLICY,COMPLETED_SIM_DMA_IRQ_FENCE_POLICY,VIRTUAL_RTC_POWER_OFF_POLICY,PENDING_SIM_DMA_IRQ_FENCE_POLICY,PROSPECTIVE_SIM_T0_PUBLICATION_POLICY,COLD_FIRST_TONE_POLICY,RETIRED_SIM_DMA_STATUS_POLICY)
            legacy_cold_receive = config['state_policy'] not in (COLD_RECEIVE_POLICY,DELAYED_SHUTDOWN_ZERO_POLICY,COMMANDED_SHUTDOWN_POLICY,RECEIVE_CANCELLATION_POLICY,SHUTDOWN_PROGRAMMING_POLICY,REPLACEMENT_RECEIVE_OUTPUT_POLICY,FEELING_OFF_START_POLICY,JOB2_INPUT_POLICY,FEELING_OFF_FF_POLICY,FEELING_OFF_STOP_POLICY,CPU_CONFINEMENT_POLICY,RESOURCE99_LOW2_POLICY,FM_IRQ_SPILL_POLICY,RESOURCE99_FINAL_CLEANUP_POLICY,COMPLETED_SIM_DMA_FENCE_POLICY,SHUTDOWN_SIM_OFF_POLICY,COMPLETED_SIM_DMA_IRQ_FENCE_POLICY,VIRTUAL_RTC_POWER_OFF_POLICY,PENDING_SIM_DMA_IRQ_FENCE_POLICY,PROSPECTIVE_SIM_T0_PUBLICATION_POLICY,COLD_FIRST_TONE_POLICY,RETIRED_SIM_DMA_STATUS_POLICY)
            if config['state_policy'] not in (DELAYED_SHUTDOWN_ZERO_POLICY,COMMANDED_SHUTDOWN_POLICY,RECEIVE_CANCELLATION_POLICY,SHUTDOWN_PROGRAMMING_POLICY,REPLACEMENT_RECEIVE_OUTPUT_POLICY,FEELING_OFF_START_POLICY,JOB2_INPUT_POLICY,FEELING_OFF_FF_POLICY,FEELING_OFF_STOP_POLICY,CPU_CONFINEMENT_POLICY,RESOURCE99_LOW2_POLICY,FM_IRQ_SPILL_POLICY,RESOURCE99_FINAL_CLEANUP_POLICY,COMPLETED_SIM_DMA_FENCE_POLICY,SHUTDOWN_SIM_OFF_POLICY,COMPLETED_SIM_DMA_IRQ_FENCE_POLICY,VIRTUAL_RTC_POWER_OFF_POLICY,PENDING_SIM_DMA_IRQ_FENCE_POLICY,PROSPECTIVE_SIM_T0_PUBLICATION_POLICY,COLD_FIRST_TONE_POLICY,RETIRED_SIM_DMA_STATUS_POLICY):
                missing_analog_fields.add('_shutdown_zero')
            prior_card_dma_field = config['state_policy'] in (LOCAL_TEST_SIM_POLICY,
                FRESH_AUDIO_CLEAR_POLICY, SIM_DMA_PROGRAMMING_POLICY, NATIVE_AUDIO_EPOCH_POLICY,
                SIM_T0_DIAGNOSTICS_POLICY, REUSABLE_AUDIO_EPOCH_POLICY)
            if config['state_policy'] in (LEGACY_POLICY, SECOND_STOP_POLICY,
                    SECOND_AUDIO_OFF_POLICY, SECOND_ANALOG_READ_POLICY):
                missing_analog_fields.add('_second_shutdown_low2')
            if config['state_policy'] in (LEGACY_POLICY, SECOND_STOP_POLICY,
                    SECOND_AUDIO_OFF_POLICY, SECOND_ANALOG_READ_POLICY,
                    SECOND_ANALOG_CLEAR_POLICY, THIRD_FIR_POLICY, THIRD_MED_POLICY,
                    THIRD_OPERATION_POLICY, THIRD_VBI_POLICY, SECOND_KEYTONE_POLICY):
                missing_analog_fields.add('_second_keytone_zero')
            if config['state_policy'] in (LEGACY_POLICY, SECOND_STOP_POLICY,
                    SECOND_AUDIO_OFF_POLICY, SECOND_ANALOG_READ_POLICY,
                    SECOND_ANALOG_CLEAR_POLICY, THIRD_FIR_POLICY, THIRD_MED_POLICY,
                    THIRD_OPERATION_POLICY, THIRD_VBI_POLICY, SECOND_KEYTONE_POLICY,
                    SECOND_KEYTONE_ZERO_POLICY):
                missing_analog_fields.add('_second_keytone_ff')
            if config['state_policy'] in (LEGACY_POLICY, SECOND_STOP_POLICY,
                    SECOND_AUDIO_OFF_POLICY, SECOND_ANALOG_READ_POLICY,
                    SECOND_ANALOG_CLEAR_POLICY, THIRD_FIR_POLICY, THIRD_MED_POLICY,
                    THIRD_OPERATION_POLICY, THIRD_VBI_POLICY, SECOND_KEYTONE_POLICY,
                    SECOND_KEYTONE_ZERO_POLICY, SECOND_KEYTONE_FF_POLICY,
                    THIRD_STOP_POLICY, THIRD_AUDIO_OFF_POLICY):
                missing_analog_fields.add('_shutdown_cycle_low2')
            if config['state_policy'] in (LEGACY_POLICY, SECOND_STOP_POLICY,
                    SECOND_AUDIO_OFF_POLICY, SECOND_ANALOG_READ_POLICY,
                    SECOND_ANALOG_CLEAR_POLICY, THIRD_FIR_POLICY, THIRD_MED_POLICY,
                    THIRD_OPERATION_POLICY, THIRD_VBI_POLICY, SECOND_KEYTONE_POLICY,
                    SECOND_KEYTONE_ZERO_POLICY, SECOND_KEYTONE_FF_POLICY,
                    THIRD_STOP_POLICY, THIRD_AUDIO_OFF_POLICY, ANALOG_SHUTDOWN_CYCLE_POLICY,
                    AUDIO_PROGRAMMING_CYCLE_POLICY, KEYTONE_CYCLE_POLICY):
                missing_analog_fields.add('_keytone_cycle_outputs')
    game_exit_fields = {'f1_exit_zero', 'f1_exit_idle', 'f1_exit_clear'}
    if game_exit_fields.isdisjoint(nodes[root['ref']]['attrs']):
        additions.update(game_exit_fields)
    machine._state_restore_contract['added_components'] = tuple(
        field for field in additions if field not in nodes[root['ref']]['attrs'])
    machine._state_restore_contract['legacy_headset_followup'] = legacy_headset_followup
    machine._state_restore_contract['legacy_audio_profile_copy'] = legacy_audio_profile_copy
    machine._state_restore_contract['legacy_vlb_profile_set'] = legacy_vlb_profile_set
    machine._state_restore_contract['legacy_audio_copy_sequence'] = legacy_audio_copy_sequence
    machine._state_restore_contract['legacy_vlb_sequence'] = legacy_vlb_sequence
    machine._state_restore_contract['legacy_voice_afe_clear'] = legacy_voice_afe_clear
    from .audio_epoch_state import prepare_scaffolds
    prepare_scaffolds(machine, manifest, additions)
    for node in nodes:
        if node.get('kind') != 'object': continue
        cls = registry.classes[node['cls']]
        if cls.__module__ == 'phoneemu.sim_card' and cls.__name__ == 'SimCard':
            from phoneemu.sim_card import SimCard
            if machine.virtual_sim_card is None or cls is not SimCard:
                raise ValueError('A local TEST SIM backend requires its selected controller')
            prototype = machine.virtual_sim_card.card
            required = {field for field, item in vars(prototype).items()
                        if not registry.omitted(prototype, field, item)}
            if type(node.get('attrs')) is not dict or not required <= set(node['attrs']):
                raise ValueError('Incomplete OT208 local TEST SIM backend fields')
            continue
        if not cls.__module__.startswith('ot208.'):
            raise ValueError('Unexpected OT208 state class')
        value = machine
        try:
            for kind, key in node['path']:
                if kind == 'attr': value = getattr(value, key)
                elif kind == 'index': value = value[key]
                else: value = None; break
        except (AttributeError, KeyError, IndexError, TypeError): value = None
        if type(value) is not cls:
            if cls.__name__ in RECORDS:
                required = set(cls.__dataclass_fields__)
            else:
                raise ValueError('Missing OT208 constructed component: ' + node['cls'])
        else:
            required = {field for field, item in vars(value).items()
                        if not registry.omitted(value, field, item)}
            if value is machine:
                required.difference_update(additions)
            elif cls.__name__ == 'UARTChannel':
                # Pre-wire archives contain only the original polling registers and FIFOs.
                required.discard('wire')
            elif cls.__name__ == 'OpaqueAFEVLBSet' and legacy_vlb_profile_set:
                if '_profile_set' in node.get('attrs', {}):
                    raise ValueError('Legacy OT208 archive cannot supply a future profile VLB output')
                required.discard('_profile_set')
            elif cls.__name__ == 'DSPRuntimeAudioCopy' and legacy_audio_profile_copy:
                if '_profile_copy' in node.get('attrs', {}):
                    raise ValueError('Legacy OT208 archive cannot supply a future coefficient profile copy')
                required.discard('_profile_copy')
            elif cls.__name__ == 'HeadsetRouteAnalogFFRequest' and legacy_headset_followup:
                if '_followup_request' in node.get('attrs', {}):
                    raise ValueError('Legacy OT208 archive cannot supply a future second headset output')
                required.discard('_followup_request')
            elif cls.__name__ == 'AnalogAudioPowerRequest':
                if '_voice_dac_shutdown' in missing_analog_fields and '_voice_dac_shutdown' in node.get('attrs', {}):
                    raise ValueError('Legacy OT208 archive cannot supply future voice DAC shutdown authority')
                if '_voice_dac_route' in missing_analog_fields and '_voice_dac_route' in node.get('attrs', {}):
                    raise ValueError('Legacy OT208 archive cannot supply future voice DAC authority')
                if '_shutdown_audio_ff' in missing_analog_fields and '_shutdown_audio_ff' in node.get('attrs',{}):
                    raise ValueError('Legacy OT208 archive cannot supply future Feeling_Off FF history')
                if '_shutdown_zero' in missing_analog_fields and '_shutdown_zero' in node.get('attrs',{}):
                    raise ValueError('Legacy OT208 archive cannot supply future shutdown-zero history')
                required.difference_update(missing_analog_fields)
                required.difference_update(('_game_midi_power', '_game_exit_zero', '_post_f1_keytone_ff'))
            elif cls.__name__ == 'KeytonePowerOutputEpoch':
                required.discard('_game_gain')
            elif cls.__name__ == 'DSPRuntimeRequestEpoch':
                required.difference_update(('_normal_restart', '_scan_address', '_scan_history'))
            elif cls.__name__ == 'AFEConfiguration':
                required.discard('_game_exit_clear')
                if legacy_voice_afe_clear:
                    if '_voice_audio_off_clear' in node.get('attrs', {}):
                        raise ValueError('Legacy OT208 archive cannot supply future AFE clear authority')
                    required.discard('_voice_audio_off_clear')
            elif cls.__name__ == 'BPIRegisters' and legacy_bpi_output:
                if 'output' in node.get('attrs', {}):
                    raise ValueError('Legacy OT208 archives cannot supply the previously omitted BPI output')
                required.discard('output')
                machine._state_restore_contract['legacy_bpi_output_unknown'] = True
            elif cls.__name__ == 'VirtualReceiveUnderflowInputs' and legacy_cold_receive:
                if '_cold_context' in node.get('attrs', {}):
                    raise ValueError('Legacy OT208 receive archive cannot supply a future cold descriptor')
                required.discard('_cold_context')
            elif cls.__name__ == 'DSPSecondUpsampleFIRCopy' and legacy_cold_followup:
                if '_cold_followup_request' in node.get('attrs', {}):
                    raise ValueError('Legacy OT208 FIR archive cannot supply a future cold MED receipt')
                required.discard('_cold_followup_request')
            elif cls.__name__ == 'DSPThirdUpsampleFIRCopy' and legacy_third_followup:
                if '_initial_followup_request' in node.get('attrs', {}):
                    raise ValueError('Legacy OT208 archive cannot supply a future third-tone descriptor')
                required.discard('_initial_followup_request')
                machine._state_restore_contract['legacy_third_followup'] = True
            elif cls.__name__ == 'VirtualSIMCard' and prior_card_dma_field:
                if '_dma_request' not in node.get('attrs', {}):
                    required.discard('_dma_request')
                    machine._state_restore_contract['fresh_card_dma_request'] = True
        attrs = node.get('attrs')
        if cls.__name__ == 'VirtualSIMCard':
            # Older archives have no phone-shutdown receipt. The card validator
            # requires it whenever the later power-down was armed or published.
            required.discard('_phone_shutdown')
        if cls.__name__ == 'DSPRuntimeAudioCopy' and legacy_audio_copy_sequence:
            if '_profile_copies' in node.get('attrs', {}):
                raise ValueError('Legacy OT208 archive cannot supply future coefficient-copy sequences')
            required.discard('_profile_copies')
        if cls.__name__ == 'OpaqueAFEVLBSet' and legacy_vlb_sequence:
            if '_profile_sets' in node.get('attrs', {}):
                raise ValueError('Legacy OT208 archive cannot supply future VLB request sequences')
            required.discard('_profile_sets')
        if type(attrs) is not dict or not required <= set(attrs):
            raise ValueError('Incomplete OT208 state fields: ' + node['cls'])


def _prepare_retry_scaffolds(machine, nodes):
    """Fresh resources for saved actors; constructors issue no native actions."""
    from .virtual_sim_initial_retries import (
        _RetryActivation, _RetryFailureProbe, _RetryShutdown, _RetainedZeroProbe)
    master = machine.virtual_sim_initial_retries
    names = {node.get('cls') for node in nodes if node.get('kind') == 'object'}
    prefix = 'ot208.virtual_sim_initial_retries.'
    if any(prefix + cls.__name__ in names for cls in
           (_RetryActivation, _RetryFailureProbe, _RetryShutdown, _RetainedZeroProbe)):
        if master is None or not master.enabled:
            raise ValueError('Saved SIM actors require the selected bounded retry policy')
        if prefix + '_RetryActivation' in names:
            master._activation = _RetryActivation(master, 1)
        if prefix + '_RetryFailureProbe' in names:
            if master._activation is None: raise ValueError('SIM probe lacks saved activation')
            master._probe = _RetryFailureProbe(master, 1, master._activation)
        if prefix + '_RetryShutdown' in names:
            if master._activation is None or master._probe is None:
                raise ValueError('SIM shutdown lacks saved activation/probe')
            master._shutdown = _RetryShutdown(master, 1, master._activation, master._probe)
        if prefix + '_RetainedZeroProbe' in names:
            master._zero = _RetainedZeroProbe(master, 'final')


def prepare_memory(machine, manifest):
    root = manifest['graph']['nodes'][manifest['graph']['root']['ref']]
    board = manifest['graph']['nodes'][root['attrs']['board']['ref']]
    remap = board['attrs']['remap_state']
    machine.restore_state_memory_layout(remap)
    _scaffold_optional(machine)


def new_object(cls, machine):
    if cls.__module__ == 'phoneemu.sim_card' and cls.__name__ == 'SimCard':
        from phoneemu.sim_card import SimCard
        if machine.virtual_sim_card is None or cls is not SimCard:
            raise ValueError('A local TEST SIM backend requires its selected controller')
        return machine.virtual_sim_card.new_backend()
    if cls.__name__ in RECORDS:
        return cls.__new__(cls)
    if cls.__module__ == 'ot208.virtual_sim_initial_retries':
        master = machine.virtual_sim_initial_retries
        if cls.__name__ == '_RetryActivation': return cls(master, 1)
        if cls.__name__ == '_RetryFailureProbe': return cls(master, 1, master._activation)
        if cls.__name__ == '_RetryShutdown': return cls(master, 1, master._activation, master._probe)
        if cls.__name__ == '_RetainedZeroProbe': return cls(master, 'final')
    raise ValueError('Unconstructed OT208 resource: ' + cls.__name__)


def _validate_cold_receive(machine):
    owner = machine.virtual_receive_underflow
    if owner is None:
        return
    from .receive_cold_job_context import request_source, validate_retained
    from phoneemu.errors import Trap
    try:
        source = request_source(owner._request())
        if source is not None and owner._next > 0 and owner._cold_context is None:
            raise ValueError('OT208 persisted-cold receive words lack their actual first-input descriptor')
        validate_retained(owner)
    except Trap as error:
        raise ValueError('Invalid OT208 cold receive history: '+str(error)) from error


def _validate_native_cancellation(machine):
    owner = machine.native_receive_job_cancellation
    if owner is None:return
    from phoneemu.errors import Trap
    try:
        owner.validate_state()
        from .native_receive_job_cancellation import digest
        snapshot=owner.snapshot()
        runtime=machine.dsp_runtime_request
        receive=machine.virtual_receive_job_underflow
        records=runtime._requests if runtime is not None else []
        sources=[record.get('native_job',{}) for record in records]
        if receive is not None and receive._last_job is not None:sources.append(receive._last_job)
        for source in sources:
            if 'native_cancellation_sha256' in source:
                if (not snapshot['completed'] or source['native_cancellation_sha256']!=digest(snapshot)
                        or source.get('effective_target')!=snapshot['effective_target']):
                    raise ValueError('OT208 cancelled-job progress lacks its actual native receipt')
        if snapshot['completed']:
            target=snapshot['effective_target']
            if len(records)>target or receive._serial>target+1:
                raise ValueError('OT208 cancellation cannot admit replacement-job outputs or test words')
    except (Trap, KeyError, TypeError) as error:
        raise ValueError('Invalid OT208 native receive cancellation history: '+str(error)) from error


def _validate_virtual_rtc_power_off(machine):
    from .virtual_rtc_power_off import VirtualRTCPowerOff
    owner = machine.virtual_rtc_power_off
    selected = (machine.native_shutdown_lifecycle is not None
        and machine.profile.shutdown_final_policy == 'virtual-resource99-final-off')
    if not selected:
        if owner is not None or machine.milestones.get('POWER_OFF'):
            raise ValueError('OT208 virtual off requires the selected native final-shutdown policy')
        return
    if type(owner) is not VirtualRTCPowerOff or owner.enabled is not True:
        raise ValueError('OT208 virtual RTC off lost its explicit owner')
    for callback, target, method in ((owner._read, machine, 'read'),
            (owner._lifecycle, machine.native_shutdown_lifecycle, 'snapshot'),
            (owner._rtc, machine.rtc, 'snapshot'), (owner._storage, machine, 'shutdown_storage_status'),
            (owner._instruction, machine, 'instruction_clock'), (owner._clock, machine, 'device_clock')):
        if (getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(getattr(target, method), '__func__', None)):
            raise ValueError('OT208 virtual off lost an actual source or clock binding')
    owner.validate_state()
    if machine.milestones.get('POWER_OFF', False) is not owner.powered_off:
        raise ValueError('OT208 virtual off receipt and stopped milestone disagree')


def _validate_completed_sim_dma_fence(machine):
    from .completed_sim_dma_fence import NativeSIMDMAStatusReceipt, OpaqueCompletedSIMDMAEMIFence
    receipt, fence = machine.sim_dma_status_receipt, machine.opaque_completed_sim_dma_fence
    selected = machine.virtual_sim_card is not None and machine.opaque_idle_emi_fence is not None
    if not selected:
        if receipt is not None or fence is not None:
            raise ValueError('OT208 completed SIM fence requires the selected local-card and IDLE owners')
        return
    if (type(receipt) is not NativeSIMDMAStatusReceipt or type(fence) is not OpaqueCompletedSIMDMAEMIFence
            or receipt.enabled is not True or fence.enabled is not True
            or machine.sim_dma is None or machine.board.dma is None
            or getattr(fence._status, '__self__', None) is not receipt):
        raise ValueError('OT208 completed SIM fence lost its separate strict status observer')
    for owner in (receipt, fence):
        for callback, target in ((owner._dma, machine.board.dma), (owner._sim, machine.sim_dma),
                                 (owner._card, machine.virtual_sim_card),
                                 (owner._instruction, machine), (owner._clock, machine)):
            if getattr(callback, '__self__', None) is not target:
                raise ValueError('OT208 completed SIM fence lost its actual source or clock binding')
        owner.validate_state()


def _validate_retired_sim_dma_fence(machine):
    from .retired_sim_dma_fence import NativeRetiredSIMDMAStatusReceipt, OpaqueRetiredSIMDMAEMIFence
    receipt, fence = machine.retired_sim_dma_status_receipt, machine.opaque_retired_sim_dma_fence
    selected = machine.virtual_sim_card is not None and machine.opaque_idle_emi_fence is not None
    if not selected:
        if receipt is not None or fence is not None:
            raise ValueError('OT208 retired SIM fence requires the selected local card and IDLE owners')
        return
    if (type(receipt) is not NativeRetiredSIMDMAStatusReceipt or type(fence) is not OpaqueRetiredSIMDMAEMIFence
            or receipt.enabled is not True or fence.enabled is not True
            or machine.sim_dma is None or machine.board.dma is None):
        raise ValueError('OT208 retired SIM fence lost its separate prospective observer')
    for owner in (receipt, fence):
        for callback, target, method in ((owner._dma, machine.board.dma, 'snapshot'),
                (owner._sim, machine.sim_dma, 'snapshot'), (owner._card, machine.virtual_sim_card, 'snapshot'),
                (owner._instruction, machine, 'instruction_clock'), (owner._clock, machine, 'device_clock'),
                (owner._read, machine, 'diagnostic_memory_read')):
            if (getattr(callback, '__self__', None) is not target
                    or getattr(callback, '__func__', None) is not getattr(getattr(target, method), '__func__', None)):
                raise ValueError('OT208 retired SIM fence lost an actual source, memory or clock binding')
        owner.validate_state()
    if (getattr(fence._status, '__self__', None) is not receipt
            or getattr(fence._status, '__func__', None) is not type(receipt).snapshot):
        raise ValueError('OT208 retired SIM fence lost its actual accepted-read observer')


def _validate_retired_sim_dma_irq_fence(machine):
    from .retired_sim_dma_irq_fence import OpaqueRetiredSIMDMAIRQFence
    owner = machine.opaque_retired_sim_dma_irq_fence
    selected = (machine.retired_sim_dma_status_receipt is not None
        and machine.opaque_retired_sim_dma_fence is not None
        and machine.idle_sleep is not None and machine.tdma_clock is not None)
    if not selected:
        if owner is not None:
            raise ValueError('OT208 retired SIM IRQ fence requires actual status, IDLE and TDMA owners')
        return
    if type(owner) is not OpaqueRetiredSIMDMAIRQFence or owner.enabled is not True:
        raise ValueError('OT208 retired SIM IRQ fence lost its independent source owner')
    for callback, target, method in ((owner._dma, machine.board.dma, 'snapshot'),
            (owner._sim, machine.sim_dma, 'snapshot'), (owner._card, machine.virtual_sim_card, 'snapshot'),
            (owner._status, machine.retired_sim_dma_status_receipt, 'snapshot'),
            (owner._idle, machine.opaque_retired_sim_dma_fence, 'snapshot'),
            (owner._sleep, machine.idle_sleep, 'snapshot'), (owner._irq, machine.interrupts, 'snapshot'),
            (owner._tdma, machine.tdma_clock, 'snapshot'), (owner._timers, machine.timers, 'snapshot'),
            (owner._read, machine, 'diagnostic_memory_read'),
            (owner._instruction, machine, 'instruction_clock'), (owner._clock, machine, 'device_clock')):
        if (target is None or getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(getattr(target, method), '__func__', None)):
            raise ValueError('OT208 retired SIM IRQ fence lost an actual source, memory or clock binding')
    owner.validate_state()


def _validate_shutdown_sim_off_probe(machine):
    from .opaque_shutdown_sim_off_probe import OpaqueShutdownSIMOffProbe
    owner=machine.opaque_shutdown_sim_off_probe
    selected=(machine.virtual_sim_initial_retries is not None
        and machine.opaque_afe_final_shutdown_clear is not None)
    if not selected:
        if owner is not None:raise ValueError('OT208 shutdown SIM mask lacks its selected native parent owners')
        return
    if type(owner)is not OpaqueShutdownSIMOffProbe or owner.enabled is not True:
        raise ValueError('OT208 shutdown SIM mask lost its independent default-off observer')
    for callback,target,method in((owner._read,machine,'read'),
            (owner._diagnostic_read,machine,'diagnostic_memory_read'),
            (owner._sim,machine.board.sim_startup,'snapshot'),
            (owner._retry,machine.virtual_sim_initial_retries,'snapshot'),
            (owner._zero,machine.analog_shutdown_final_zero,'snapshot'),
            (owner._cleanup,machine.opaque_afe_final_shutdown_clear,'snapshot'),
            (owner._lifecycle,machine.native_shutdown_lifecycle,'snapshot')):
        if (target is None or getattr(callback,'__self__',None)is not target
                or getattr(callback,'__func__',None)is not getattr(getattr(target,method),'__func__',None)):
            raise ValueError('OT208 shutdown SIM mask lost an actual native source/memory binding')
    owner.validate_state()


def _validate_completed_sim_dma_irq_fence(machine):
    from .completed_sim_dma_irq_fence import OpaqueCompletedSIMDMAIRQFence
    owner=machine.opaque_completed_sim_dma_irq_fence
    selected=(machine.sim_dma_status_receipt is not None
        and machine.opaque_completed_sim_dma_fence is not None and machine.idle_sleep is not None)
    if not selected:
        if owner is not None:
            raise ValueError('OT208 completed SIM IRQ fence lacks its actual selected IDLE/status owners')
        return
    if type(owner)is not OpaqueCompletedSIMDMAIRQFence or owner.enabled is not True:
        raise ValueError('OT208 completed SIM IRQ fence lost its separate default-off owner')
    for callback,target,method in ((owner._read,machine,'diagnostic_memory_read'),
            (owner._dma,machine.board.dma,'snapshot'),(owner._sim,machine.sim_dma,'snapshot'),
            (owner._card,machine.virtual_sim_card,'snapshot'),
            (owner._status,machine.sim_dma_status_receipt,'snapshot'),
            (owner._idle,machine.opaque_completed_sim_dma_fence,'snapshot'),
            (owner._sleep,machine.idle_sleep,'snapshot'),(owner._irq,machine.interrupts,'snapshot'),
            (owner._instruction,machine,'instruction_clock'),(owner._clock,machine,'device_clock')):
        if (target is None or getattr(callback,'__self__',None)is not target
                or getattr(callback,'__func__',None)is not getattr(getattr(target,method),'__func__',None)):
            raise ValueError('OT208 completed SIM IRQ fence lost an actual source/clock/memory binding')
    owner.validate_state()


def _validate_pending_sim_dma_irq_fence(machine):
    from .pending_sim_dma_irq_fence import OpaquePendingSIMDMAIRQFence
    owner=machine.opaque_pending_sim_dma_irq_fence
    selected=(machine.sim_dma_status_receipt is not None and machine.opaque_completed_sim_dma_fence is not None
        and machine.idle_sleep is not None and machine.tdma_clock is not None)
    if not selected:
        if owner is not None:raise ValueError('OT208 pending SIM IRQ fence lacks its actual selected source owners')
        return
    if type(owner)is not OpaquePendingSIMDMAIRQFence or owner.enabled is not True:
        raise ValueError('OT208 pending SIM IRQ fence lost its independent guarded owner')
    for callback,target,method in((owner._read,machine,'diagnostic_memory_read'),
            (owner._dma,machine.board.dma,'snapshot'),(owner._sim,machine.sim_dma,'snapshot'),
            (owner._card,machine.virtual_sim_card,'snapshot'),(owner._status,machine.sim_dma_status_receipt,'snapshot'),
            (owner._idle,machine.opaque_completed_sim_dma_fence,'snapshot'),(owner._sleep,machine.idle_sleep,'snapshot'),
            (owner._irq,machine.interrupts,'snapshot'),(owner._tdma,machine.tdma_clock,'snapshot'),
            (owner._instruction,machine,'instruction_clock'),(owner._clock,machine,'device_clock')):
        if(target is None or getattr(callback,'__self__',None)is not target
            or getattr(callback,'__func__',None)is not getattr(getattr(target,method),'__func__',None)):
            raise ValueError('OT208 pending SIM IRQ fence lost an actual source/clock/memory binding')
    owner.validate_state()


def _validate_sim_t0_publication(machine):
    from .sim_t0_publication import NativeSIMT0PublicationReceipt
    owner = machine.sim_t0_publication_receipt
    card = machine.virtual_sim_card
    selected = card is not None and machine.sim_dma is not None and machine.sim_dma_status_receipt is not None
    if not selected:
        if owner is not None or card is not None and card._publication_observer is not None:
            raise ValueError('OT208 SIM publication observer lacks its actual controller/DMA owners')
        return
    if type(owner) is not NativeSIMT0PublicationReceipt or owner.enabled is not True:
        raise ValueError('OT208 SIM publication history lost its independent passive owner')
    for callback, target, method in ((owner._dma, machine.board.dma, 'snapshot'),
            (owner._sim, machine.sim_dma, 'snapshot'), (owner._card, card, 'snapshot'),
            (owner._instruction, machine, 'instruction_clock'), (owner._clock, machine, 'device_clock'),
            (card._publication_observer, owner, 'observe_publication')):
        if (getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(getattr(target, method), '__func__', None)):
            raise ValueError('OT208 SIM publication history lost an actual host callback binding')
    owner.validate_state()
    if (owner._records and (owner._records[-1]['command_serial'] > card._commands
            or owner._records[-1]['publication_tick'] > machine.device_clock()
            or owner._records[-1]['instruction_clock'] > machine.instruction_clock())):
        raise ValueError('OT208 SIM publication receipt is ahead of the actual controller/clocks')


def _validate_published_sim_dma_irq_fence(machine):
    from .published_sim_dma_irq_fence import OpaquePublishedSIMDMAIRQFence, _digest
    owner = machine.opaque_published_sim_dma_irq_fence
    selected = (machine.sim_t0_publication_receipt is not None and machine.idle_sleep is not None
        and machine.sim_dma_status_receipt is not None and machine.opaque_completed_sim_dma_fence is not None)
    if not selected:
        if owner is not None:
            raise ValueError('OT208 published SIM IRQ fence lacks its continuously observed sources')
        return
    if type(owner) is not OpaquePublishedSIMDMAIRQFence or owner.enabled is not True:
        raise ValueError('OT208 published SIM IRQ fence lost its independent owner')
    for callback, target, method in ((owner._read, machine, 'diagnostic_memory_read'),
            (owner._dma, machine.board.dma, 'snapshot'), (owner._sim, machine.sim_dma, 'snapshot'),
            (owner._card, machine.virtual_sim_card, 'snapshot'),
            (owner._status, machine.sim_dma_status_receipt, 'snapshot'),
            (owner._idle, machine.opaque_completed_sim_dma_fence, 'snapshot'),
            (owner._sleep, machine.idle_sleep, 'snapshot'), (owner._irq, machine.interrupts, 'snapshot'),
            (owner._publication, machine.sim_t0_publication_receipt, 'snapshot'),
            (owner._instruction, machine, 'instruction_clock'), (owner._clock, machine, 'device_clock')):
        if (getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(getattr(target, method), '__func__', None)):
            raise ValueError('OT208 published SIM IRQ fence lost an actual host source binding')
    owner.validate_state()
    observer = machine.sim_t0_publication_receipt
    for row in owner._records:
        source = row['proof']['published_card_source']
        retained = observer.retained_snapshot(source['publication_ordinal'])
        if (_digest(retained['eligible_receipt']) != _digest(source['publication_receipt'])
                or _digest(retained) != source['publication_history_sha256']):
            raise ValueError('OT208 published SIM IRQ history lost its actual prospective publication prefix')


def _validate_fm_irq_spill(machine):
    from .fm_irq_spill import FMIRQSpillRestore
    owner = machine.fm_irq_spill
    if machine.profile.fm_serial_policy != 'virtual-no-ack':
        if owner is not None:
            raise ValueError('OT208 strict FM profile cannot import an IRQ spill owner')
        return
    if (type(owner) is not FMIRQSpillRestore or owner.enabled is not True
            or owner._fm() is not machine.virtual_fm_no_ack
            or getattr(owner._read, '__self__', None) is not machine
            or getattr(owner._gpio, '__self__', None) is not machine.gpio
            or owner._sim is None or owner._sim() is not machine.opaque_sim_t0_diagnostics):
        raise ValueError('OT208 FM IRQ spill lost its actual foreground/memory/GPIO bindings')
    owner.validate_state()


def _validate_runtime_epoch(machine):
    owner=machine.dsp_runtime_request_epoch
    if owner is None:return
    from phoneemu.errors import Trap
    try:
        callback = owner._audio_stop
        if (getattr(callback, '__self__', None) is not machine
                or getattr(callback, '__func__', None) is not type(machine).receive_audio_stop_snapshot):
            raise ValueError('OT208 job2 queued-off source lost its actual Machine binding')
        callback = owner._audio_program
        if (getattr(callback,'__self__',None) is not machine
                or getattr(callback,'__func__',None) is not type(machine).receive_audio_program_snapshot):
            raise ValueError('OT208 job2 first-tone source lost its actual Machine binding')
        selected=machine.profile.receive_job2_policy=='virtual-underflow-job2'
        if owner._input_enabled is not selected or owner._output_limit!=(2740 if selected else 4):
            raise ValueError('OT208 job2 input/output selection differs from its explicit profile')
        owner.validate_state()
        receive=machine.virtual_receive_job_underflow
        if receive is not None and receive._last_job is not None and 'following_output_epoch_sha256' in receive._last_job:
            from .native_receive_job_cancellation import digest
            snapshot=owner.initial_output_snapshot();triplet=receive._triplet
            output_end = snapshot['global_output_base'] + 4
            if (not snapshot['completed'] or receive._last_job['following_output_epoch_sha256']!=digest(snapshot)
                    or receive._last_job.get('global_output_consumer')!=output_end or type(triplet) is not dict
                    or triplet.get('following_output_epoch_sha256')!=digest(snapshot)
                    or triplet.get('following_original_request_history_sha256')!=digest(machine.dsp_runtime_request._requests)
                    or triplet.get('following_global_output_end')!=output_end):
                raise ValueError('OT208 final old triplet lacks its actual following output receipt')
    except (Trap,KeyError,TypeError,IndexError) as error:
        raise ValueError('Invalid OT208 replacement receive output history: '+str(error)) from error


def _validate_voice_afe_requests(machine, *, pristine=False):
    from .voice_afe_requests import VoiceAFERequests
    owner = machine.voice_afe_requests
    selected = machine.profile.variant == 'alnl1-unlocked' and machine.board.afe is not None
    if not selected:
        if owner is not None:
            raise ValueError('OT208 voice request observer lacks its selected board')
        return
    if type(owner) is not VoiceAFERequests or owner.enabled is not (machine.profile.mode == 'ui-first'):
        raise ValueError('OT208 voice request observer differs from its selected policy')
    owner.validate_state()
    if owner.backing is not machine.board.config:
        raise ValueError('OT208 voice request configuration alias split')
    for callback, method in ((owner._read, 'read'), (owner._clock, 'device_clock')):
        if (getattr(callback, '__self__', None) is not machine
                or getattr(callback, '__func__', None) is not getattr(type(machine), method)):
            raise ValueError('OT208 voice request observer lost its native memory/clock binding')
    if pristine and owner._voice_requests:
        raise ValueError('Legacy OT208 state cannot reconstruct a voice request')
    if owner._voice_requests and owner._voice_requests[-1]['device_tick'] > machine.device_clock():
        raise ValueError('OT208 voice request history is ahead of its device clock')


def _validate_voice_limiter(machine, *, pristine=False):
    from .opaque_voice_limiter_bit0 import OpaqueVoiceLimiterBit0Set
    owner = machine.opaque_voice_limiter_bit0
    selected = machine.voice_afe_requests is not None and machine.board.sherif is not None
    if not selected:
        if owner is not None:
            raise ValueError('OT208 voice limiter confinement lacks its native parents')
        return
    if (type(owner) is not OpaqueVoiceLimiterBit0Set
            or owner.enabled is not (machine.profile.mode == 'ui-first')):
        raise ValueError('OT208 voice limiter confinement differs from its selected policy')
    for callback, target, method in ((owner._read, machine, 'read'),
            (owner._voice, machine.voice_afe_requests, 'snapshot'),
            (owner._wt, machine, 'voice_limiter_stop_snapshot'),
            (owner._sherif, machine.board.sherif, 'snapshot'),
            (owner._mask, machine.board.sherif, 'word_known_mask'),
            (owner._record, machine.board.sherif, 'record_voice_limiter_bit0_set')):
        if (getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(type(target), method)):
            raise ValueError('OT208 voice limiter lost its source or partial-word publisher')
    from phoneemu.errors import Trap
    try:
        owner.validate_state()
    except Trap as error:
        raise ValueError('Invalid OT208 voice limiter confinement: ' + str(error)) from error
    mask = machine.board.sherif.word_known_mask(0x580003B6)
    if not owner._issued and mask not in (0, 0xFFFF):
        raise ValueError('Unissued OT208 limiter observer cannot import a partial control word')
    if pristine and owner._issued:
        raise ValueError('Legacy OT208 state cannot reconstruct a limiter read')


def _validate_voice_bias(machine, *, pristine=False):
    from .voice_analog_bias_request import VoiceAnalogBiasRequest
    owner = machine.voice_analog_bias_request
    selected = machine.virtual_headset is not None and machine.board.afe is not None
    if not selected:
        if owner is not None:
            raise ValueError('OT208 microphone bias request lacks its selected board')
        return
    if type(owner) is not VoiceAnalogBiasRequest or owner.enabled is not machine.virtual_headset.enabled:
        raise ValueError('OT208 microphone bias request differs from its accessory capability')
    word=owner.backing.get(0x8050010C)
    foreign=(machine.voice_dac_route_requests if word==0x24 else
        machine.opaque_vapdn_route_update if word==0x25 else None)
    owner.validate_state(shared_control_owner=foreign)
    if owner.backing is not machine.board.config:
        raise ValueError('OT208 microphone bias configuration alias split')
    for callback, target, method in ((owner._read, machine, 'read'),
            (owner._headset, machine.virtual_headset, 'snapshot'),
            (owner._clock, machine, 'device_clock')):
        if (getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(type(target), method)):
            raise ValueError('OT208 microphone bias observer lost its actual source binding')
    if pristine and owner._requests:
        raise ValueError('Legacy OT208 state cannot reconstruct a microphone bias store')
    if owner._requests and owner._requests[-1]['device_tick'] > machine.device_clock():
        raise ValueError('OT208 microphone bias history is ahead of its device clock')


def _validate_headset_ff(machine, *, pristine=False, legacy_followup=False):
    from .headset_route_analog_ff_request import HeadsetRouteAnalogFFRequest
    from phoneemu.errors import Trap
    owner = machine.headset_route_analog_ff_request
    selected = machine.voice_analog_bias_request is not None and machine.analog_audio_power_request is not None
    if not selected:
        if owner is not None:
            raise ValueError('OT208 headset route request lacks its native analog sources')
        return
    if type(owner) is not HeadsetRouteAnalogFFRequest or owner.enabled is not machine.virtual_headset.enabled:
        raise ValueError('OT208 headset route request differs from its selected accessory')
    if not hasattr(owner, '_followup_request'):
        raise ValueError('OT208 headset route lost its nullable second-output field')
    if legacy_followup and owner._followup_request is not None:
        raise ValueError('Legacy OT208 state cannot reconstruct a second headset route output')
    for callback, target, method in ((owner._read, machine, 'read'),
            (owner._bias, machine.voice_analog_bias_request, 'snapshot'),
            (owner._headset, machine.virtual_headset, 'snapshot'),
            (owner._analog, machine.analog_audio_power_request, 'snapshot'),
            (owner._clock, machine, 'device_clock')):
        if (getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(type(target), method)):
            raise ValueError('OT208 headset route request lost its actual source binding')
    try:
        owner.validate_state()
    except Trap as error:
        raise ValueError('Invalid OT208 headset route request: ' + str(error)) from error
    if pristine and (owner._request is not None or owner._followup_request is not None):
        raise ValueError('Legacy OT208 state cannot reconstruct a headset-route output')
    if owner._request is not None and owner._request['proof']['device_tick'] > machine.device_clock():
        raise ValueError('OT208 headset-route request is ahead of its device clock')


def _validate_voice_dac_route(machine, *, pristine=False):
    from .voice_dac_route_requests import VoiceDACRouteRequests
    from .virtual_wt_stop_service import _digest
    from .variant import UNLOCKED_VARIANT
    owner = machine.voice_dac_route_requests
    analog = machine.analog_audio_power_request
    selected = (machine.profile.variant == UNLOCKED_VARIANT and machine.board.afe is not None
                and analog is not None and machine.audio_runtime_epochs is not None)
    if not selected:
        if owner is not None:
            raise ValueError('OT208 voice DAC route lacks its native audio sources')
        return
    if type(owner) is not VoiceDACRouteRequests or owner.enabled is not (machine.profile.mode == 'ui-first'):
        raise ValueError('OT208 voice DAC route differs from its selected board')
    if owner.backing is not machine.board.config:
        raise ValueError('OT208 voice DAC route configuration alias split')
    for callback, target, method in ((owner._read, machine, 'read'),
            (owner._source, machine, 'voice_dac_route_source_snapshot'),
            (owner._analog, analog, 'snapshot'),
            (owner._record, analog, 'record_voice_dac_route_request'),
            (owner._clock, machine, 'device_clock')):
        if (getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(type(target), method)):
            raise ValueError('OT208 voice DAC route lost its actual source binding')
    owner.validate_state()
    if pristine and (owner._route is not None or owner._analog_request is not None):
        raise ValueError('Legacy OT208 state cannot reconstruct voice DAC outputs')
    if _digest(owner._analog_request) != _digest(analog._voice_dac_route):
        raise ValueError('OT208 voice DAC route authority lacks its matching actual CPU output')
    for request in (owner._route, owner._analog_request):
        if request is not None and request['proof']['device_tick'] > machine.device_clock():
            raise ValueError('OT208 voice DAC route history is ahead of its device clock')


def _validate_headset_adc(machine, *, pristine=False):
    from .virtual_auxadc import VirtualAuxiliaryADC
    from .virtual_headset_adc_input import VirtualHeadsetADCInput
    owner = machine.virtual_headset_adc_input
    adc = machine.board.auxadc
    selected = (isinstance(adc, VirtualAuxiliaryADC) and machine.voice_analog_bias_request is not None
                and machine.headset_route_analog_ff_request is not None)
    if not selected:
        if owner is not None or getattr(adc, '_headset_inputs', None) is not None:
            raise ValueError('OT208 headset ADC lacks its native accessory sources')
        return
    if (type(owner) is not VirtualHeadsetADCInput
            or owner.enabled is not (machine.profile.headset_adc_policy == 'virtual-headset-raw400')
            or adc._headset_inputs is not owner):
        raise ValueError('OT208 headset ADC differs from its selected input and conversion owner')
    for callback, target, method in ((owner._read, machine, 'read'),
            (owner._headset, machine.virtual_headset, 'snapshot'),
            (owner._bias, machine.voice_analog_bias_request, 'snapshot'),
            (owner._route, machine.headset_route_analog_ff_request, 'snapshot'),
            (owner._clock, machine, 'device_clock')):
        if (getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(type(target), method)):
            raise ValueError('OT208 headset ADC lost its actual accessory source binding')
    owner.validate_state()
    owner.validate_adc_owner(adc)
    if pristine and (owner._request is not None or owner._publication is not None or owner._sample_reads):
        raise ValueError('Legacy OT208 state cannot reconstruct a headset conversion or sample')


def _validate_voice_analog_nonzero(machine, *, pristine=False):
    from .opaque_voice_analog_nonzero_read import OpaqueVoiceAnalogNonzeroRead
    owner = machine.opaque_voice_analog_nonzero_read
    selected = machine.voice_dac_route_requests is not None
    if not selected:
        if owner is not None:
            raise ValueError('OT208 native13 read lacks its actual analog-output owners')
        return
    if (type(owner) is not OpaqueVoiceAnalogNonzeroRead
            or owner.enabled is not (machine.profile.mode == 'ui-first')):
        raise ValueError('OT208 native13 read differs from its selected board')
    for callback, method in ((owner._read, 'read'),
            (owner._source, 'voice_analog_nonzero_source_snapshot'),
            (owner._word, 'voice_analog_authored_word'), (owner._clock, 'device_clock')):
        if (getattr(callback, '__self__', None) is not machine
                or getattr(callback, '__func__', None) is not getattr(type(machine), method)):
            raise ValueError('OT208 native13 read lost its actual source binding')
    owner.validate_state()
    if pristine and owner._issued:
        raise ValueError('Legacy OT208 state cannot reconstruct a completed native13 read')


def _validate_voice_dac_shutdown(machine, *, pristine=False):
    from .opaque_voice_dac_shutdown import OpaqueVoiceDACShutdown
    owner,analog=machine.opaque_voice_dac_shutdown,machine.analog_audio_power_request
    publication=getattr(analog,'_voice_dac_shutdown',None)
    if machine.voice_dac_route_requests is None:
        if owner is not None or publication is not None:
            raise ValueError('OT208 voice DAC shutdown lacks its native route source')
        return
    if (type(owner) is not OpaqueVoiceDACShutdown
            or owner.enabled is not(machine.profile.mode=='ui-first')
            or analog is None or not hasattr(analog,'_voice_dac_shutdown')):
        raise ValueError('OT208 voice DAC shutdown differs from its selected board')
    bindings=((owner._read,machine,'read'),
        (owner._regs,machine.cpu,'reg'),
        (owner._cpsr,machine,'voice_dac_shutdown_cpsr'),
        (owner._sources,machine,'voice_dac_shutdown_source_snapshot'),
        (owner._authored,machine,'voice_analog_authored_word'),
        (owner._record,analog,'record_voice_dac_shutdown_zero'),
        (owner._clock,machine,'device_clock'))
    for callback,target,method in bindings:
        if (getattr(callback,'__self__',None) is not target
                or getattr(callback,'__func__',None) is not getattr(type(target),method)):
            raise ValueError('OT208 voice DAC shutdown lost its native source binding')
    owner.validate_state()
    if owner._published is not(publication is not None) or (publication is not None
            and (owner._receipt!=publication or not(owner._board_store and owner._global_store))):
        raise ValueError('OT208 voice DAC shutdown lost its independent CPU store publication')
    if owner._read_tick is not None and owner._read_tick>machine.device_clock():
        raise ValueError('OT208 voice DAC shutdown is ahead of its native clock')
    if pristine and (owner._issued or publication is not None or owner._source is not None):
        raise ValueError('Legacy OT208 state cannot reconstruct a voice DAC shutdown')


def _validate_vapdn_route_update(machine, *, pristine=False):
    from .opaque_vapdn_route_update import OpaqueVAPDNRouteUpdate
    owner=machine.opaque_vapdn_route_update
    if machine.opaque_voice_dac_shutdown is None:
        if owner is not None:
            raise ValueError('OT208 VAPDN update lacks its native shutdown source')
        return
    if (type(owner) is not OpaqueVAPDNRouteUpdate
            or owner.enabled is not(machine.profile.mode=='ui-first')):
        raise ValueError('OT208 VAPDN update differs from its selected board')
    for callback,target,method in ((owner._read,machine,'read'),
            (owner._regs,machine.cpu,'reg'),
            (owner._cpsr,machine,'vapdn_route_update_cpsr'),
            (owner._sources,machine,'vapdn_route_update_source_snapshot'),
            (owner._authored,machine,'vapdn_authored_word'),
            (owner._clock,machine,'device_clock')):
        if (getattr(callback,'__self__',None) is not target
                or getattr(callback,'__func__',None) is not getattr(type(target),method)):
            raise ValueError('OT208 VAPDN update lost its actual source binding')
    owner.validate_state()
    queued=type(owner._source) is dict and 'queued_output' in owner._source
    if machine.board.config.get(0x8050010C)==0x25 or queued:
        receipt=owner.validate_queued_output(current_word=machine.vapdn_authored_word())
        if type(receipt) is not dict:
            raise ValueError('OT208 queued VAPDN word lacks its actual native output receipt')
    for tick in (owner._read_tick,owner._board_tick):
        if tick is not None and tick>machine.device_clock():
            raise ValueError('OT208 VAPDN update is ahead of its native clock')
    if pristine and (owner._issued or owner._stores or owner._source is not None):
        raise ValueError('Legacy OT208 state cannot reconstruct a VAPDN queue request')


def _validate_voice_audio_off_zero(machine, *, pristine=False):
    from .virtual_voice_audio_off_zero import VirtualVoiceAudioOffZero
    owner=machine.virtual_voice_audio_off_zero
    if machine.opaque_vapdn_route_update is None:
        if owner is not None:
            raise ValueError('OT208 virtual post-voice input lacks its native producer')
        return
    selected=machine.profile.voice_audio_off_policy!='strict'
    if type(owner) is not VirtualVoiceAudioOffZero or owner.enabled is not selected:
        raise ValueError('OT208 post-voice input differs from its explicit profile')
    for callback,target,method in ((owner._read,machine,'read'),
            (owner._regs,machine.cpu,'reg'),
            (owner._cpsr,machine,'voice_audio_off_cpsr'),
            (owner._source,machine,'voice_audio_off_source_snapshot'),
            (owner._word,machine,'voice_analog_authored_word'),
            (owner._clock,machine,'device_clock')):
        if (getattr(callback,'__self__',None) is not target
                or getattr(callback,'__func__',None) is not getattr(type(target),method)):
            raise ValueError('OT208 post-voice input lost its real request binding')
    owner.validate_state()
    if selected and owner._request is None:
        pc=machine.cpu.reg(15)
        if pc in range(0x080D8EEA,0x080D8EFA,2) and machine.voice_analog_authored_word()==(0,0x1F):
            source=machine.voice_audio_off_source_snapshot()
            if source.get('queued_output') is not None or source.get('call_idle') is not None:
                raise ValueError('OT208 post-read cleanup cannot omit its supplied virtual input receipt')
    if pristine and owner._request is not None:
        raise ValueError('Legacy OT208 state cannot reconstruct a supplied post-voice input')


def _validate_voice_afe_off_clear(machine, *, pristine=False):
    from .opaque_voice_afe_off_clear import OpaqueVoiceAFEOffClear, checked_clear_record
    from phoneemu.errors import Trap
    owner=machine.opaque_voice_afe_off_clear
    afe=machine.board.afe
    publication=afe._voice_audio_off_clear if afe is not None else None
    if machine.virtual_voice_audio_off_zero is None:
        if owner is not None or publication is not None:
            raise ValueError('OT208 AFE clear lacks its actual post-voice input owner')
        return
    if (type(owner) is not OpaqueVoiceAFEOffClear or afe is None
            or owner.enabled is not(machine.profile.mode=='ui-first')):
        raise ValueError('OT208 AFE clear differs from its selected board')
    for callback,target,method in ((owner._read,machine,'read'),
            (owner._regs,machine.cpu,'reg'),
            (owner._cpsr,machine,'voice_audio_off_cpsr'),
            (owner._source,machine,'voice_afe_off_source_snapshot'),
            (owner._word,machine,'voice_afe_off_authored_word'),
            (owner._record,afe,'record_voice_audio_off_clear'),
            (owner._clock,machine,'device_clock')):
        if (getattr(callback,'__self__',None) is not target
                or getattr(callback,'__func__',None) is not getattr(type(target),method)):
            raise ValueError('OT208 AFE clear lost its native source binding')
    owner.validate_state()
    if publication is not None:
        try:
            checked_clear_record(publication)
        except Trap as error:
            raise ValueError('OT208 AFE publication lost its typed clear receipt') from error
    from .game_midi_request import exit_afe_reenabled, record
    from .virtual_wt_stop_service import _digest
    manager = machine.audio_runtime_epochs
    reenabled = exit_afe_reenabled(machine) if afe._game_exit_clear is not None else (manager is not None and any(
        (game := record(row.program)) is not None and game['prior']['clear_sha256'] == _digest(publication)
        and row.program._operation._board_op and row.program._operation._global_op for row in manager.epochs))
    if owner._published is not(publication is not None) or (publication is not None
            and (owner._receipt!=publication or not(owner._board_store and owner._global_store)
                or type(machine.board.config.get(0x80400020)) is not int
                or machine.voice_afe_off_authored_word()!=(int(reenabled),1))):
        raise ValueError('OT208 AFE clear lost its independent CPU store publication')
    producer=machine.opaque_vapdn_route_update
    queued=type(producer._source) is dict and 'queued_output' in producer._source
    from .sim_call_audio_idle import IDLE_POLICIES
    if machine.profile.voice_audio_off_policy in (*IDLE_POLICIES, 'virtual-post-voice-zero'):
        queued=queued or machine.voice_audio_off_source_snapshot().get('call_idle') is not None
    if (queued and machine.board.config.get(0x80400020)==0
            and (publication is None or machine.virtual_voice_audio_off_zero._request is None)):
        raise ValueError('OT208 post-input AFE zero lacks its actual native clear receipt')
    if any(tick is not None and tick>machine.device_clock()
            for tick in (owner._read_tick,owner._store_tick,owner._flag_tick)):
        raise ValueError('OT208 AFE clear is ahead of its native clock')
    if pristine and (owner._issued or publication is not None or owner._parents is not None):
        raise ValueError('Legacy OT208 state cannot reconstruct a native AFE clear')


def _validate_runtime_audio_profile(machine, *, pristine=False, pristine_sequence=False):
    from .dsp_runtime_audio_copy import DSPRuntimeAudioCopy
    owner = machine.board.dsp_runtime_audio_copy
    if owner is None:
        return
    if (type(owner) is not DSPRuntimeAudioCopy or not hasattr(owner, '_profile_copy')
            or not hasattr(owner, '_profile_copies')):
        raise ValueError('OT208 native audio coefficient owner lost its profile ledger')
    for callback, target, method in ((owner._read, machine, 'read'),
            (owner._bridge, machine.board.dsp_bridge, 'snapshot')):
        if (target is None or getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(type(target), method)):
            raise ValueError('OT208 coefficient copy lost its actual source binding')
    owner.validate_profile_copy()
    if pristine and owner._profile_copy is not None:
        raise ValueError('Legacy OT208 state cannot reconstruct a coefficient profile copy')
    if pristine_sequence and owner._profile_copies is not None:
        raise ValueError('Legacy OT208 state cannot reconstruct a subsequent coefficient copy')


def _validate_vlb_profile_set(machine, *, pristine=False, pristine_sequence=False):
    from .opaque_vlb_set import OpaqueAFEVLBSet
    owner, afe = machine.opaque_afe_vlb_set, machine.board.afe
    if owner is None:
        if afe is not None and getattr(afe, 'vlb_masked_sets', 0) > 1:
            raise ValueError('OT208 profile VLB publication lacks its native owner')
        return
    if (type(owner) is not OpaqueAFEVLBSet or not hasattr(owner, '_profile_set')
            or not hasattr(owner, '_profile_sets')):
        raise ValueError('OT208 VLB owner lost its profile-output ledger')
    for callback, target, method in ((owner._read, machine, 'diagnostic_memory_read'),
            (owner._afe, afe, 'snapshot'), (owner._known, afe, 'word_known_mask'),
            (owner._record, afe, 'record_vlb_masked_set'),
            (owner._record_profile, afe, 'record_vlb_profile_set'),
            (owner._record_followup, afe, 'record_vlb_followup_set'),
            (owner._current_copies, machine.board.dsp_runtime_audio_copy, 'snapshot'),
            (owner._copies, machine.board.dsp_runtime_audio_copy, 'retained_profile_snapshot')):
        if (target is None or getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(type(target), method)):
            raise ValueError('OT208 profile VLB output lost its actual source/publisher binding')
    owner.validate_profile_set()
    if pristine and owner._profile_set is not None:
        raise ValueError('Legacy OT208 state cannot reconstruct a profile VLB output')
    if pristine_sequence and owner._profile_sets is not None:
        raise ValueError('Legacy OT208 state cannot reconstruct subsequent VLB requests')
    if owner._profile_set is None and getattr(afe, 'vlb_masked_sets', 0) > 1:
        raise ValueError('OT208 profile VLB publication lacks its owned request receipt')


def _validate_third_followup(machine, *, legacy=False):
    owner = machine.dsp_third_upsample_fir_copy
    if owner is None:
        return
    from .third_tone_native_request import legacy_without_initial_followup, validate_retained, validate
    from .virtual_wt_stop_service import _digest
    from phoneemu.errors import Trap
    try:
        if not hasattr(owner, '_initial_followup_request'):
            raise ValueError('OT208 third FIR lost its nullable native descriptor field')
        if legacy and (owner._initial_followup_request is not None
                       or not legacy_without_initial_followup(owner)):
            raise ValueError('Legacy OT208 third FIR cannot reconstruct a native follow-up descriptor')
        validate_retained(owner)
        med = machine.afe_third_med_configuration_cycle
        operation = machine.opaque_third_afe_audio_operation_reassert
        vbi = machine.vbi_third_audio_notification
        records = med._records if med is not None else []
        issued = operation is not None and operation._issued
        request = vbi._request if vbi is not None else None
        if type(records) is not list or type(issued) is not bool or request is not None and type(request) is not dict:
            raise ValueError('OT208 third native programming prefix has untyped progress')
        if records or issued or request is not None:
            if len(owner._copy._writes) != 16:
                raise ValueError('OT208 third MED/operation/VBI lacks all sixteen native FIR stores')
        if issued or request is not None:
            if len(records) != 4:
                raise ValueError('OT208 third operation/VBI lacks its four native MED accesses')
        if request is not None and (operation is None or operation._completed is not True):
            raise ValueError('OT208 third VBI precedes native operation-register disposal')
        descriptor = owner._initial_followup_request
        if descriptor is not None and request is not None:
            proof = request.get('proof') if type(request) is dict else None
            candidate = proof.get('initial_followup_request') if type(proof) is dict else None
            if type(candidate) is not dict or _digest(candidate) != _digest(descriptor):
                raise ValueError('OT208 third VBI lost or changed its actual owned follow-up descriptor')
            validate(owner, candidate, owner._wt())
    except Trap as error:
        raise ValueError('Invalid OT208 third-tone native source: ' + str(error)) from error


def _validate_third_audio_off(machine):
    from .opaque_third_audio_off_control import OpaqueThirdDSPAudioOffControl
    from phoneemu.errors import Trap
    owner = machine.opaque_third_audio_off_control
    if owner is None:
        return
    sherif = machine.board.sherif
    if (type(owner) is not OpaqueThirdDSPAudioOffControl or owner.enabled is not True
            or sherif is None or machine.virtual_third_wt_stop_service is None):
        raise ValueError('OT208 third audio clear lacks its actual native sources')
    for callback, target, method in ((owner._read, machine, 'read'),
            (owner._first, machine.opaque_audio_off_control, 'snapshot'),
            (owner._second, machine.opaque_second_audio_off_control, 'snapshot'),
            (owner._third, machine.virtual_third_wt_stop_service, 'snapshot'),
            (owner._sherif, sherif, 'snapshot'), (owner._mask, sherif, 'word_known_mask'),
            (owner._record, sherif, 'record_third_audio_ctrl2_clear')):
        if (target is None or getattr(callback, '__self__', None) is not target
                or getattr(callback, '__func__', None) is not getattr(type(target), method)):
            raise ValueError('OT208 third audio clear lost its source or partial publisher binding')
    try:
        owner.validate_state()
    except Trap as error:
        raise ValueError('Invalid OT208 third audio clear: ' + str(error)) from error
    count = sherif.counts.get('third_audio_ctrl2_clears', 0)
    if type(count) is not int or count != int(owner._global_store):
        raise ValueError('OT208 third audio clear lacks its matching actual publication')
    if owner._issued:
        stop = machine.virtual_third_wt_stop_service
        if (stop._request is None or stop._event != 7 or stop._completed != 7
                or stop._vbi_stop is None and not owner._retained_voice()):
            raise ValueError('OT208 third audio clear lacks its completed native stop or retained voice path')
        early = stop._pre.get('native_call_stop') if stop._pre is not None else None
        if early is not None:
            from .wt_early_sos_stop import early_followup
            try:
                admitted = early_followup(stop, 3, live=False)
            except Trap as error:
                raise ValueError('Invalid OT208 early SOS stop-by-string history') from error
            if early != admitted:
                raise ValueError('OT208 early SOS stop-by-string lost its original voice and start receipts')


def _validate_initial_order_programming(machine):
    from .programming_cycle_request import validate_retained, legacy_without_initial_followup
    from phoneemu.errors import Trap
    owner = machine.native_audio_programming_cycle
    if owner is None:
        return
    try:
        if owner._request is None and not legacy_without_initial_followup(owner):
            raise ValueError('Unissued OT208 programming cannot reconstruct a captured source')
        validate_retained(owner)
    except Trap as error:
        raise ValueError('Invalid OT208 initial-order programming: ' + str(error)) from error


def after_load(machine):
    contract = machine._state_restore_contract
    if 'voice_dac_route_requests' in contract.get('added_components', ()):
        route = machine.voice_dac_route_requests
        if route is not None:
            if route._route is not None or route._analog_request is not None:
                raise ValueError('New OT208 voice DAC observer cannot contain reconstructed history')
            route.backing = machine.board.config
    if 'voice_analog_bias_request' in contract.get('added_components', ()):
        bias = machine.voice_analog_bias_request
        if bias is not None:
            bias.validate_state()
            if bias._requests:
                raise ValueError('New OT208 bias observer cannot contain reconstructed history')
            bias.backing = machine.board.config
    if 'voice_afe_requests' in contract.get('added_components', ()):
        voice = machine.voice_afe_requests
        if voice is not None:
            voice.validate_state()
            if voice._voice_requests:
                raise ValueError('New OT208 voice observer cannot contain reconstructed history')
            voice.backing = machine.board.config
    if 'opaque_afe_final_shutdown_clear'in contract.get('added_components',()):
        final=machine.opaque_afe_final_shutdown_clear
        if final is not None:
            final.validate_state()
            if final._issued or final._source_afe is not None:
                raise ValueError('Fresh final AFE observer cannot contain reconstructed history')
            final.backing=machine.board.config
    if contract.get('legacy_bpi_output_unknown') and machine.bpi.output is not None:
        raise ValueError('Legacy OT208 BPI output must remain unknown; no history reconstruction')
    _validate_cold_receive(machine)
    if contract.get('fresh_card_dma_request'):
        card = machine.virtual_sim_card
        if (card is None or card._dma_request is not None or card._commands != 0
                or card._registers.get(0x80140060, 0) != 0 or len(card._tx) > 5
                or card._scheduled is not None and card._scheduled.get('kind') != 'reset'):
            raise ValueError('An older SIM state already issued a command; missing DMA history cannot be reconstructed')
    # A component absent from an explicitly older schema is still its fresh,
    # independently unissued constructor resource. Its authoritative backing
    # follows the restored dictionary, not the retired constructor dictionary.
    # Serialized components never take this route: split aliases still reject.
    if 'afe_third_med_configuration_cycle' in contract.get('added_components', ()):
        cycle = machine.afe_third_med_configuration_cycle
        if cycle is not None:
            if cycle._records != [] or cycle._parents is not None:
                raise ValueError('New OT208 configuration component has fabricated migration history')
            cycle.backing = machine.board.config
    if 'opaque_third_afe_audio_operation_reassert' in contract.get('added_components', ()):
        operation = machine.opaque_third_afe_audio_operation_reassert
        if operation is not None:
            if operation._issued is not False or operation._step is not None or operation._parents is not None:
                raise ValueError('New OT208 operation component has fabricated migration history')
            operation.backing = machine.board.config
    for field in ('native_audio_programming_cycle', 'native_audio_programming_epoch',
                  'shutdown_audio_programming'):
        if field not in contract.get('added_components', ()):
            continue
        program = getattr(machine, field)
        if program is not None:
            if (program._request is not None or program._fir._writes or program._med_records
                    or program._queue_stores or program._enqueue is not None
                    or program._dequeue is not None or program._notification is not None
                    or program._operation._issued or program._operation._step is not None):
                raise ValueError('New OT208 programming component has fabricated migration history')
            program.backing = machine.board.config
            program._operation.backing = machine.board.config
    from .audio_epoch_state import finish_load
    finish_load(machine)
    for field, cls in contract['components'].items():
        if type(getattr(machine, field)) is not cls:
            raise ValueError('OT208 component differs from selected profile: ' + field)
    for field, cls in contract['board_components'].items():
        if type(getattr(machine.board, field)) is not cls:
            raise ValueError('OT208 board component differs from selected profile: ' + field)
    for owner, values in contract['policy']:
        for field, expected in values.items():
            if type(getattr(owner, field)) is not type(expected) or getattr(owner, field) != expected:
                raise ValueError('OT208 restored device policy differs: ' + type(owner).__name__ + '.' + field)
    bindings = machine._state_bindings
    if (type(bindings) is not dict or set(bindings) != {'runtime_mode', 'bsi_timing', 'bfe_memory_guard'}
            or any(type(value) is not bool for value in bindings.values())):
        raise ValueError('Invalid OT208 callback binding metadata')
    runtime = machine.dsp_runtime_request
    if bindings['runtime_mode'] is not (runtime is not None and runtime._mode_baseline is not None):
        raise ValueError('OT208 mode binding differs from its saved native baseline')
    if bindings['runtime_mode']:
        if runtime is None or runtime._mode_callbacks is None or not runtime._requests or runtime._mode_baseline is None:
            raise ValueError('OT208 mode binding lacks its real request baseline')
        runtime._mode_binding_at_request = runtime._mode_callbacks
    if bindings['bsi_timing']:
        if machine.bsi is None or machine.bsi._post_timed_epoch is None:
            raise ValueError('OT208 BSI binding lacks its staged output epoch')
        machine.bsi._post_timed_timing_binding = machine.bsi.tdma_timing_snapshot
    if bindings['bsi_timing'] is not (machine.bsi is not None and machine.bsi._post_timed_epoch is not None):
        raise ValueError('OT208 BSI timing binding differs from its saved staged epoch')
    if bindings['bfe_memory_guard']:
        if machine.opaque_bfe_setup is None:
            raise ValueError('OT208 BFE guards lack their uncertainty owner')
        machine.install_bfe_setup_memory_guards()
    if machine.opaque_bfe_setup is not None and bindings['bfe_memory_guard'] is not machine.opaque_bfe_setup._issued:
        raise ValueError('OT208 BFE uncertainty history lost its memory observers')
    if machine.virtual_sim_card is not None:
        card = machine.virtual_sim_card
        card.validate_state()
        if card._armed:
            line = machine.native_irq_line(4)
            if line is None or bool(machine.interrupts.asserted & (1 << line)) != card.irq_asserted:
                raise ValueError('OT208 local TEST SIM lost its native IRQ level ownership')
    if machine.sim_dma is not None:
        machine.sim_dma.validate_state()
    if machine.opaque_sim_t0_diagnostics is not None:
        machine.opaque_sim_t0_diagnostics.validate_state()
    _validate_completed_sim_dma_fence(machine)
    _validate_retired_sim_dma_fence(machine)
    _validate_retired_sim_dma_irq_fence(machine)
    _validate_completed_sim_dma_irq_fence(machine)
    _validate_pending_sim_dma_irq_fence(machine)
    _validate_fm_irq_spill(machine)
    retries, diagnostics = machine.virtual_sim_initial_retries, machine.opaque_sim_diagnostics
    if diagnostics is not None and diagnostics._epoch_id:
        if retries is None or retries._activation is None or retries._activation._epoch_id != diagnostics._epoch_id:
            raise ValueError('OT208 SIM diagnostic epoch has no actual retained activation')
        diagnostics._virtual = retries._activation.snapshot
    meter = machine.instruction_meter
    if meter is None:
        if machine._state_native_meter is not None: raise ValueError('Unexpected OT208 native meter')
    else:
        if type(machine._state_native_meter) is not dict or machine._state_native_meter.get('enabled') is not True:
            raise ValueError('OT208 native instruction meter must retain its active clock')
        meter.restore_meter(machine._state_native_meter)
    if not _uint(machine._instruction_entries, 64):
        raise ValueError('Invalid OT208 Python instruction count')
    if type(machine._sleep_elapsed_ticks) is not int or machine._sleep_elapsed_ticks < 0:
        raise ValueError('Invalid OT208 elapsed sleep time')
    now = machine.device_clock()
    from .headset_state import validate_headset
    validate_headset(machine,
        pristine=('virtual_headset' in contract.get('added_components', ())))
    _validate_voice_afe_requests(machine,
        pristine=('voice_afe_requests' in contract.get('added_components', ())))
    _validate_voice_limiter(machine,
        pristine=('opaque_voice_limiter_bit0' in contract.get('added_components', ())))
    _validate_voice_bias(machine,
        pristine=('voice_analog_bias_request' in contract.get('added_components', ())))
    _validate_headset_ff(machine,
        pristine=('headset_route_analog_ff_request' in contract.get('added_components', ())),
        legacy_followup=contract.get('legacy_headset_followup', False))
    _validate_voice_dac_route(machine,
        pristine=('voice_dac_route_requests' in contract.get('added_components', ())))
    _validate_voice_analog_nonzero(machine,
        pristine=('opaque_voice_analog_nonzero_read' in contract.get('added_components', ())))
    _validate_voice_dac_shutdown(machine,
        pristine=('opaque_voice_dac_shutdown' in contract.get('added_components', ())))
    _validate_vapdn_route_update(machine,
        pristine=('opaque_vapdn_route_update' in contract.get('added_components', ())))
    _validate_voice_audio_off_zero(machine,
        pristine=('virtual_voice_audio_off_zero' in contract.get('added_components', ())))
    _validate_voice_afe_off_clear(machine,
        pristine=('opaque_voice_afe_off_clear' in contract.get('added_components', ())))
    _validate_runtime_audio_profile(machine,
        pristine=contract.get('legacy_audio_profile_copy', False),
        pristine_sequence=contract.get('legacy_audio_copy_sequence', False))
    _validate_vlb_profile_set(machine,
        pristine=contract.get('legacy_vlb_profile_set', False),
        pristine_sequence=contract.get('legacy_vlb_sequence', False))
    _validate_headset_adc(machine,
        pristine=('virtual_headset_adc_input' in contract.get('added_components', ())))
    _validate_third_followup(machine, legacy=contract.get('legacy_third_followup', False))
    _validate_third_audio_off(machine)
    _validate_initial_order_programming(machine)
    _validate_sim_t0_publication(machine)
    _validate_published_sim_dma_irq_fence(machine)
    _validate_native_cancellation(machine)
    _validate_runtime_epoch(machine)
    if machine.timers.last_clock > now or (machine.tdma_clock is not None and machine.tdma_clock.last_instruction > now):
        raise ValueError('OT208 device clock precedes its captured peripherals')
    for owner in _objects(machine):
        backing = getattr(owner, 'backing', None)
        if backing is not None and backing is not machine.board.config:
            raise ValueError('OT208 authoritative configuration alias split')
    _validate_data(machine)
    machine.rebind_wt_stop_write_hook()
    machine.rebind_second_wt_stop_write_hook()
    machine.rebind_third_wt_stop_write_hook()
    machine.rebind_wt_stop_cycle_write_hook()
    if machine.flash_bus is not None:
        if len(machine.flash_bus.baseline) != len(machine.firmware.data):
            raise ValueError('Invalid OT208 NOR array extent')
        if machine.flash_bus.pending:
            raise ValueError('OT208 archive retains an unfinished flash overlay')
        if machine.flash_bus.enabled is not (machine.board.remap_state == 3):
            raise ValueError('OT208 NOR enable differs from the restored remap phase')
        start = 0 if machine.flash_bus.enabled else machine.profile.boot_window_size
        if machine.read(machine.profile.image_base + start, len(machine.flash_bus.baseline) - start) != bytes(machine.flash_bus.baseline[start:]):
            raise ValueError('OT208 mapped NOR and authoritative array disagree')
        (machine.flash_bus.read_gate.arm if machine.flash.state == 'ARRAY'
         else machine.flash_bus.read_gate.disarm)()
    _boundary(machine)
    if machine.interrupts.can_deliver and machine.cpu.cpsr & 0x80:
        machine.irq_unmask_gate.arm()


def _uint(value, bits=32):
    return type(value) is int and 0 <= value < 1 << bits


def _validate_shutdown_start(machine):
    from .virtual_shutdown_audio_start import VirtualShutdownAudioStart
    from .shutdown_lifecycle import NativeShutdownLifecycle
    from .opaque_dsp_bit0_clear import OpaqueDSPBit0Clear
    clear=machine.opaque_dsp_bit0_clear
    if machine.profile.dsp_policy=='boot-peer':
        if (type(clear)is not OpaqueDSPBit0Clear or clear.enabled is not True
                or getattr(clear._record,'__self__',None)is not machine.board.sherif
                or getattr(clear._mask,'__self__',None)is not machine.board.sherif):
            raise ValueError('OT208 mode2 clear lost its independent partial authority binding')
        clear.validate_state()
    elif clear is not None:
        raise ValueError('OT208 strict DSP profile cannot import mode2 clear history')
    start=machine.virtual_shutdown_audio_start
    selected=machine.profile.shutdown_audio_start_policy == 'virtual-feeling-off-start'
    if selected:
        if type(start) is not VirtualShutdownAudioStart or start.enabled is not True:
            raise ValueError('OT208 Feeling_Off inputs differ from their explicit policy')
        start.validate_state()
    elif start is not None:
        raise ValueError('OT208 strict Feeling_Off profile cannot import an input owner')
    from .virtual_shutdown_wt_stop import VirtualShutdownWTStop
    stop=machine.virtual_shutdown_wt_stop
    if selected:
        if (type(stop)is not VirtualShutdownWTStop
                or stop.enabled is not(machine.profile.shutdown_wt_stop_policy=='virtual-feeling-off-stop')
                or getattr(start._stop_snapshot,'__self__',None)is not stop
                or getattr(machine.shutdown_audio_programming._successor_stop,'__self__',None)is not stop
                or getattr(machine.virtual_commanded_off._successor_stop,'__self__',None)is not stop):
            raise ValueError('OT208 Feeling_Off stop lost its separate policy/request bindings')
        stop.validate_state()
        from .opaque_audio_off_cycle import OpaqueDSPAudioOffCycle
        off=machine.opaque_shutdown_audio_off_cycle
        if (type(off)is not OpaqueDSPAudioOffCycle or off.enabled is not True or off.cycle_serial!=stop.cycle_serial
                or getattr(off._stop,'__self__',None)is not stop or len(off._prior)!=12):
            raise ValueError('OT208 Feeling_Off cleanup lost its separate actual stop or retained clear histories')
        if off._completed:
            from .virtual_wt_stop_service import _digest
            if not(off._issued and off._board_store and off._global_store
                    and off._request_hash==_digest(stop._request)
                    and machine.board.sherif.counts.get('audio_ctrl2_cycle_clears')==stop.cycle_serial-3
                    and machine.board.sherif.word_known_mask(0x5800037E)==3
                    and type(machine.board.sherif._words.get(0x5800037E))is int
                    and machine.board.sherif._words[0x5800037E]==0):
                raise ValueError('OT208 Feeling_Off cleanup lost the exact native dual-store publication')
        from .opaque_shutdown_analog_power import OpaqueShutdownAnalogPowerRead
        analog=machine.opaque_shutdown_analog_power
        if (type(analog)is not OpaqueShutdownAnalogPowerRead or analog.enabled is not True
                or getattr(analog._wt,'__self__',None)is not stop
                or getattr(analog._off,'__self__',None)is not off
                or getattr(analog._power,'__self__',None)is not machine.analog_shutdown_audio_ff
                or getattr(analog._retirement,'__self__',None)is not stop):
            raise ValueError('OT208 shutdown analog proof lost its separate actual source bindings')
        analog.validate_state()
        from .shutdown_analog_low2 import OpaqueShutdownAnalogLow2Clear
        low2=machine.opaque_shutdown_analog_low2
        if (type(low2)is not OpaqueShutdownAnalogLow2Clear or low2.enabled is not True
                or getattr(low2._publisher,'__self__',None)is not machine.analog_audio_power_request
                or getattr(low2._first,'__self__',None)is not analog
                or getattr(low2._wt,'__self__',None)is not stop
                or getattr(analog._low2_successor,'__self__',None)is not low2
                or getattr(machine.analog_shutdown_audio_ff._low2_successor,'__self__',None)is not low2):
            raise ValueError('OT208 resource99 partial output lost its distinct source/authority bindings')
        low2.validate_state()
        if (machine.analog_audio_power_request._shutdown_audio_low2 is None)!=(not low2._global_store):
            raise ValueError('OT208 resource99 partial authority has no matching actual global store')
        from .shutdown_final_zero import AnalogShutdownFinalZero
        from .shutdown_final_cleanup import VirtualShutdownFinalOffInput,OpaqueAFEFinalShutdownClear
        final=machine.analog_shutdown_final_zero;test=machine.virtual_shutdown_final_off;clear=machine.opaque_afe_final_shutdown_clear
        if (type(final)is not AnalogShutdownFinalZero or final.enabled is not True
                or getattr(final._record,'__self__',None)is not machine.analog_audio_power_request
                or getattr(low2._zero_successor,'__self__',None)is not final
                or type(test)is not VirtualShutdownFinalOffInput
                or test.enabled is not(machine.profile.shutdown_final_policy=='virtual-resource99-final-off')
                or getattr(test._zero,'__self__',None)is not final
                or type(clear)is not OpaqueAFEFinalShutdownClear or clear.enabled is not True
                or getattr(clear._off,'__self__',None)is not test or clear.backing is not machine.board.config
                or any(getattr(owner._final_afe,'__self__',None)is not clear for owner in
                    (machine.shutdown_audio_programming,machine.virtual_shutdown_audio_start,
                     machine.opaque_shutdown_analog_power,machine.opaque_shutdown_analog_low2))):
            raise ValueError('OT208 final resource99 output/input/AFE roots lost their separate bindings or policy')
        final.validate_state();test.validate_state();clear.validate_state()
        if (machine.analog_audio_power_request._shutdown_audio_final_zero is None)!=(final._request is None):
            raise ValueError('OT208 final zero authority has no matching actual native output')
    elif stop is not None:
        raise ValueError('OT208 strict Feeling_Off start cannot import a stop actor')
    elif machine.opaque_shutdown_audio_off_cycle is not None:
        raise ValueError('OT208 strict Feeling_Off start cannot import a cleanup actor')
    elif machine.opaque_shutdown_analog_power is not None:
        raise ValueError('OT208 strict Feeling_Off start cannot import an analog actor')
    elif machine.opaque_shutdown_analog_low2 is not None:
        raise ValueError('OT208 strict Feeling_Off start cannot import a low2 actor')
    elif any(getattr(machine,name)is not None for name in('analog_shutdown_final_zero','virtual_shutdown_final_off','opaque_afe_final_shutdown_clear')):
        raise ValueError('OT208 strict Feeling_Off start cannot import final cleanup actors')
    from .analog_shutdown_audio_ff import AnalogShutdownAudioFF
    output=machine.analog_shutdown_audio_ff
    if selected:
        if (type(output)is not AnalogShutdownAudioFF or output.enabled is not True
                or getattr(start._power_snapshot,'__self__',None)is not output
                or getattr(output._record,'__self__',None)is not machine.analog_audio_power_request
                or any(getattr(owner._successor_power,'__self__',None)is not output for owner in
                    (machine.analog_shutdown_queued_zero,machine.virtual_commanded_off,machine.shutdown_audio_programming,
                     machine.opaque_afe_shutdown_clear))):
            raise ValueError('OT208 Feeling_Off FF lost its independent authority/successor bindings')
        output.validate_state()
    elif output is not None or getattr(machine.analog_audio_power_request,'_shutdown_audio_ff',None)is not None:
        raise ValueError('OT208 strict Feeling_Off profile cannot import a later FF output')
    lifecycle=machine.native_shutdown_lifecycle
    if machine.profile.shutdown_policy == 'virtual-commanded-off':
        if type(lifecycle) is not NativeShutdownLifecycle or lifecycle.enabled is not True:
            raise ValueError('OT208 commanded shutdown lost its continuous passive receipts')
        lifecycle.validate_state()
    elif lifecycle is not None:
        raise ValueError('OT208 strict shutdown cannot import lifecycle receipts')


def _validate_cold_first_tone(machine):
    second=machine.dsp_second_upsample_fir_copy
    if second is None:return
    if getattr(second._wt,'__self__',None) is not machine.virtual_wt_stop_service:
        raise ValueError('OT208 second FIR lost its actual first-stop source binding')
    second.validate_state()
    consumers=((machine.afe_med_configuration_cycle,lambda o:bool(o._records)),
               (machine.opaque_afe_audio_operation_reassert,lambda o:o._issued),
               (machine.vbi_second_audio_notification,lambda o:o._request is not None))
    if any(owner is not None and active(owner)for owner,active in consumers) and len(second._copy._writes)!=16:
        raise ValueError('OT208 active MED/operation/VBI lost the complete native first-tone FIR history')
    proof=second.snapshot().get('cold_first_tone_request')
    if proof is not None:
        # The factory recomputes live pending-phase parent digests, while
        # deliberately retaining earlier receipts after later history appends.
        machine.receive_audio_program_snapshot()
    for owner,active in consumers:
        if owner is None or not active(owner):continue
        candidate=owner.snapshot().get('cold_first_tone_request')
        if candidate!=proof:
            raise ValueError('OT208 cold follow-up actors replaced the sealed first FIR descriptor')
        if candidate is not None:
            from .cold_first_tone_request import validate as validate_descriptor
            validate_descriptor(owner,candidate,machine.virtual_wt_stop_service.snapshot())


def _validate_data(machine):
    """Validate shared ownership, uncertainty, timer phase and finite budgets."""
    _validate_shutdown_start(machine)
    _validate_virtual_rtc_power_off(machine)
    _validate_shutdown_sim_off_probe(machine)
    _validate_cold_first_tone(machine)
    from .virtual_commanded_off import VirtualCommandedOffInput
    from .opaque_afe_shutdown_clear import OpaqueAFEShutdownClear
    selected = machine.profile.shutdown_policy == 'virtual-commanded-off'
    owners = (machine.virtual_commanded_off, machine.opaque_afe_shutdown_clear)
    if (selected and not (type(owners[0]) is VirtualCommandedOffInput
            and type(owners[1]) is OpaqueAFEShutdownClear and all(owner.enabled is True for owner in owners))
            or not selected and any(owner is not None for owner in owners)):
        raise ValueError('OT208 commanded shutdown owners do not match the explicit profile')
    if selected and (owners[1].backing is not machine.board.afe.backing
            or getattr(owners[1]._off, '__self__', None) is not owners[0]):
        raise ValueError('OT208 commanded shutdown partial-word authority belongs to another owner')
    if machine.analog_shutdown_queued_zero is not None:
        machine.analog_shutdown_queued_zero.validate_state()
    from .game_midi_request import validate_exit_cleanup
    validate_exit_cleanup(machine)
    for name in ('virtual_commanded_off', 'opaque_afe_shutdown_clear'):
        owner = getattr(machine, name, None)
        if owner is not None:
            owner.validate_state()
    from .shutdown_audio_programming import NativeShutdownAudioProgramming
    program = machine.shutdown_audio_programming
    if selected:
        if (type(program) is not NativeShutdownAudioProgramming or program.enabled is not True
                or program.backing is not machine.board.afe.backing
                or getattr(program._virtual_off, '__self__', None) is not machine.virtual_commanded_off
                or getattr(program._afe_clear, '__self__', None) is not machine.opaque_afe_shutdown_clear):
            raise ValueError('OT208 shutdown asset programming lost its selected independent source/authority')
        program.validate_state()
    elif program is not None:
        raise ValueError('OT208 strict shutdown cannot import a selected asset programming actor')
    if machine.bpi.output is not None and not _uint(machine.bpi.output, 10):
        raise ValueError('Invalid OT208 native BPI immediate output latch')
    if machine.board.machine is not machine or machine.flash_bus is not None and (
            machine.flash_bus.machine is not machine or machine.flash_bus.flash is not machine.flash):
        raise ValueError('OT208 saved bus belongs to another owner')
    display = machine.display
    if (display.width, display.height, display.bias) != (
            machine.profile.frame_width, machine.profile.frame_height, machine.profile.coordinate_bias):
        raise ValueError('OT208 native canvas differs from its selected geometry')
    if not _uint(display.frame_count, 64) or not _uint(machine.lcd.transfer_count, 64):
        raise ValueError('Invalid OT208 LCD frame counters')
    if machine.profile.capture_frames and display.frame_count != machine.lcd.transfer_count:
        raise ValueError('OT208 native frame and transfer counters disagree')
    if display.frame_count == 0:
        if display.last_frame is not None or machine.first_frame is not None:
            raise ValueError('OT208 uninitialized LCD contains a frame')
    else:
        validate_frame(display.last_frame, display.width, display.height, display.frame_count)
        validate_frame(machine.first_frame, display.width, display.height, 1)
    if machine.frame_events:
        raise ValueError('OT208 restored host frame queue must start empty')
    irq = machine.interrupts
    if (any(not _uint(getattr(irq, key)) for key in ('mask', 'mode', 'pending', 'asserted'))
            or irq.active is not None and not _uint(irq.active, 5)
            or tuple(sorted(irq.priority_order)) != tuple(range(32))):
        raise ValueError('Invalid OT208 interrupt state')
    from .uart import ISR_DESCRIPTORS, RX_IDLE_TICKS, WIRE_RX_CAPACITY
    from .variant import UNLOCKED_VARIANT
    for port, descriptor in zip(machine.uarts.channels, ISR_DESCRIPTORS, strict=True):
        line = machine.native_irq_line(descriptor['logical_source'])
        asserted = line is not None and bool(irq.asserted & (1 << line))
        wire = port.wire
        if wire is None:
            if asserted:
                raise ValueError('OT208 UART line has no saved virtual wire')
            continue
        tick = machine.device_clock()
        if (machine.profile.variant != UNLOCKED_VARIANT or not machine.profile.uarts
                or not machine.profile.interrupts
                or type(wire) is not dict or set(wire) != {'line', 'rx_deadline', 'tx_empty'}
                or line is None or type(wire['line']) is not int or wire['line'] != line
                or not irq.mode & (1 << line) or port.base != descriptor['base']
                or len(port.rx) > WIRE_RX_CAPACITY or any(not _uint(value, 8) for value in port.rx)
                or (wire['rx_deadline'] is None) != (not port.rx)
                or port.rx and (not _uint(wire['rx_deadline'], 64) or wire['rx_deadline'] > tick + RX_IDLE_TICKS)
                or type(wire['tx_empty']) is not bool
                or wire['tx_empty'] and not port.wire_tx_enabled
                or asserted != (port.wire_cause(tick) is not None)):
            raise ValueError('Invalid OT208 native UART wire state')
    keypad = machine.keypad
    if (type(keypad.pressed) is not set or any(not _uint(c, 6) or c >= 35 for c in keypad.pressed)
            or not _uint(keypad.config, 16) or not _uint(keypad.edge_count, 64)):
        raise ValueError('Invalid OT208 keypad state')
    if not isinstance(keypad.recent_edges, deque) or keypad.recent_edges.maxlen != 64:
        raise ValueError('Invalid OT208 keypad edge history')
    for index, edge in enumerate(keypad.recent_edges):
        if (type(edge) is not dict or set(edge) != {'contact', 'pressed', 'sequence'}
                or not _uint(edge['contact'], 6) or edge['contact'] >= 35 or type(edge['pressed']) is not bool
                or edge['sequence'] != keypad.edge_count - len(keypad.recent_edges) + 1 + index):
            raise ValueError('Incoherent OT208 keypad edge history')
    timers = machine.timers
    if any(type(getattr(timers, field)) is not list or len(getattr(timers, field)) != count
           for field, count in (('phases', 3), ('running', 2), ('remaining', 2), ('expirations', 2))):
        raise ValueError('Invalid OT208 GPT channel geometry')
    if (any(type(v) is not bool for v in timers.running)
            or any(not _uint(v, 64) for v in (*timers.phases, *timers.remaining, *timers.expirations))
            or not _uint(timers.counter, 16) or not _uint(timers.status, 2)):
        raise ValueError('Invalid OT208 GPT phase/count state')
    for i, phase in enumerate(timers.phases):
        divisor = timers.instructions_per_tick << (timers.registers[timers.PRESCALERS[i]] & 7)
        if phase >= divisor: raise ValueError('OT208 GPT fraction exceeds its divider')
    sherif = machine.board.sherif
    if sherif is not None:
        if set(sherif._words) != set(sherif._known_masks) or any(
                not _uint(address) or not sherif.owns(address) or not _uint(value, 16)
                or not _uint(sherif._known_masks[address], 16)
                or value & ~sherif._known_masks[address]
                for address, value in sherif._words.items()):
            raise ValueError('Invalid OT208 SHERIF authoritative words/uncertainty masks')
    runtime = machine.dsp_runtime_request
    if runtime is not None and (len(runtime._requests) > 2740 or any(
            record.get('logical_serial') != i + 1 or record.get('sequence') != i + 1
            or record.get('command') != 3 or record.get('width') != 2
            or record.get('state') != 'pending; DSP execution unsupported'
            for i, record in enumerate(runtime._requests))):
        raise ValueError('Invalid OT208 pending native DSP request history')
    receive = machine.virtual_receive_job_underflow
    if receive is not None and (not _uint(receive._serial, 16) or not 5 <= receive._serial <= 2741
            or not _uint(receive._stage, 2) or receive._stage > 2
            or receive._words != 3 * (receive._serial - 5) + receive._stage
            or receive._words > 8208 or runtime is None
            or receive._words > 0 and receive._serial - 1 > len(runtime._requests)):
        raise ValueError('Invalid OT208 bounded receive-input cursor')
    initial = machine.virtual_receive_underflow
    deferred = machine.virtual_deferred_receive_underflow
    for owner, limit in ((initial, 9), (deferred, 3)):
        if owner is not None and (not _uint(owner._next, 4) or owner._next > limit):
            raise ValueError('Invalid OT208 initial receive-input budget')
    ack = machine.virtual_initial_playback_ack
    if ack is not None and ack._issued is not None and ack._request is None:
        raise ValueError('OT208 initial playback input lacks its observed request')
    wt = machine.virtual_wt_stop_service
    if wt is not None and (not _uint(wt._event, 3) or not _uint(wt._completed, 3)
            or wt._completed > wt._event or not _uint(wt._stage, 3)
            or type(wt._inputs) is not list or len(wt._inputs) != wt._event
            or any(item.get('ordinal') != index + 1 for index, item in enumerate(wt._inputs))
            or wt._event > 0 and wt._request is None):
        raise ValueError('Invalid OT208 spent WT notification budget/history')
    second = machine.virtual_second_wt_stop_service
    if second is not None and (not _uint(second._event, 3) or not _uint(second._completed, 3)
            or second._completed > second._event or not _uint(second._stage, 3)
            or type(second._inputs) is not list or len(second._inputs) != second._event
            or any(item.get('ordinal') != index + 1 for index, item in enumerate(second._inputs))
            or second._event > 0 and second._request is None
            or not second.enabled and second._event != 0):
        raise ValueError('Invalid OT208 separate second WT notification budget/history')
    if second is not None:
        second.validate_pending_sos_voice()
    third = machine.virtual_third_wt_stop_service
    if third is not None and (not _uint(third._event, 3) or not _uint(third._completed, 3)
            or third._completed > third._event or not _uint(third._stage, 3)
            or type(third._inputs) is not list or len(third._inputs) != third._event
            or any(item.get('ordinal') != index + 1 for index, item in enumerate(third._inputs))
            or third._event > 0 and third._request is None
            or not third.enabled and third._event != 0):
        raise ValueError('Invalid OT208 separate third WT notification budget/history')
    keytone = machine.virtual_keytone_start
    if keytone is not None:
        keytone.validate_retained_reply()
        stages = (keytone._idle, keytone._request, keytone._initial_poll,
                  keytone._sleep_call, keytone._sleep_return, keytone._reply)
        if any(value is not None and type(value) is not dict for value in stages):
            raise ValueError('Invalid OT208 keytone-start provenance records')
        if any(stages[index] is not None and any(value is None for value in stages[:index])
               for index in range(1, len(stages))):
            raise ValueError('OT208 keytone input lacks its actual preceding request/wait history')
    second_keytone = machine.virtual_second_keytone_start
    if second_keytone is not None:
        stages = (second_keytone._idle, second_keytone._pre, second_keytone._accepted_request,
                  second_keytone._request_commit, second_keytone._request,
                  second_keytone._initial_poll, second_keytone._sleep_call,
                  second_keytone._sleep_return, second_keytone._reply)
        if any(value is not None and type(value) is not dict for value in stages):
            raise ValueError('Invalid OT208 separate second-keytone provenance records')
        if any(stages[index] is not None and any(value is None for value in stages[:index])
               for index in range(1, len(stages))):
            raise ValueError('OT208 second keytone lacks actual pre/store/commit/wait history')
    keytone_cycle = machine.virtual_keytone_cycle
    if keytone_cycle is not None:
        stages = (keytone_cycle._idle, keytone_cycle._pre, keytone_cycle._accepted_request,
                  keytone_cycle._request_commit, keytone_cycle._request,
                  keytone_cycle._initial_poll, keytone_cycle._sleep_call,
                  keytone_cycle._sleep_return, keytone_cycle._reply)
        if (type(keytone_cycle.cycle_serial) is not int or keytone_cycle.cycle_serial != 3
                or any(value is not None and type(value) is not dict for value in stages)
                or any(stages[index] is not None and any(value is None for value in stages[:index])
                       for index in range(1, len(stages)))
                or not keytone_cycle.enabled and any(value is not None for value in stages)):
            raise ValueError('Invalid OT208 finite-keytone actual request/wait history')
        if keytone_cycle._request is not None and (
                keytone_cycle._request.get('source') != 'continuously-observed-keytone-cycle-store'
                or type(keytone_cycle._request.get('cycle_serial')) is not int
                or keytone_cycle._request['cycle_serial'] != 3):
            raise ValueError('OT208 finite keytone request lost its separate cycle identity')
    shutdown = machine.analog_shutdown_output_cycle
    analog = machine.analog_audio_power_request
    ledger = None if analog is None else getattr(analog, '_shutdown_cycle_low2', None)
    expected_publication = dict(cycle_serial=3, address=0x80500208, width=2,
        value=0x1C, pc=0x081842BC, source_known_value=0x1F,
        known_mask=0x1F, unknown_mask=0xFFE0)
    if ledger is not None and (type(ledger) is not tuple or not ledger
            or any(type(row) is not dict or set(row) != set(expected_publication)
                or any(type(row[key]) is not int or row[key] != value
                    for key, value in (expected_publication | dict(cycle_serial=index+3)).items())
                for index, row in enumerate(ledger))):
        raise ValueError('Invalid OT208 append-only analog shutdown publication')
    if shutdown is not None:
        flags = (shutdown._issued, shutdown._nonzero_done, shutdown._low2_issued,
                 shutdown._low2_done, shutdown._board_store, shutdown._global_store)
        if (shutdown.cycle_serial != 3 or type(shutdown.cycle_serial) is not int
                or any(type(flag) is not bool for flag in flags)
                or shutdown._phase not in (None, 'nonzero', 'low2')
                or shutdown._nonzero_done and (not shutdown._issued or shutdown._nonzero_history is None)
                or shutdown._issued and shutdown._source_analog is None
                or shutdown._low2_issued and not shutdown._nonzero_done
                or shutdown._low2_done and not (shutdown._low2_issued and shutdown._board_store and shutdown._global_store)
                or shutdown._global_store != (ledger is not None)):
            raise ValueError('Invalid OT208 native analog shutdown cycle history')
    programming = machine.native_audio_programming_cycle
    if programming is not None:
        if (programming.backing is not machine.board.config
                or programming._operation.backing is not programming.backing
                or programming._operation._program is not programming
                or len(programming._fir._writes) > 16
                or len(programming._med_records) > 4
                or programming._fir._writes and programming._request is None
                or programming._notification is not None and (
                    programming._enqueue is None or programming._dequeue is None
                    or len(programming._prefix_records) != 9)):
            raise ValueError('Invalid OT208 native audio programming job or shared backing')
    power = machine.keytone_power_output_cycle
    power_ledger = None if analog is None else getattr(analog, '_keytone_cycle_outputs', None)
    if power_ledger is not None:
        if type(power_ledger) is not tuple or not power_ledger:
            raise ValueError('Invalid OT208 finite keytone power publication count')
        from .game_midi_request import keytone_serials
        serials = keytone_serials(analog.snapshot(), ledger[-1]['cycle_serial']+1) if ledger else []
        if len(power_ledger) > 2*len(serials):
            raise ValueError('OT208 keytone power publications extend beyond the native shutdown ledger')
        for index, record in enumerate(power_ledger):
            expected = dict(address=0x80500208, width=2, value=0 if index % 2 == 0 else 0xFF, pc=0x080D8EAA)
            if (type(record) is not dict or set(record) != set(expected) | {'proof'}
                    or any(type(record[key]) is not int or record[key] != value for key, value in expected.items())
                    or type(record['proof']) is not dict or type(record['proof'].get('cycle_serial')) is not int
                    or record['proof']['cycle_serial'] != serials[index//2]):
                raise ValueError('Invalid OT208 finite keytone power publication record')
    if power is not None:
        from .keytone_power_output_cycle import _digest as power_digest
        records = tuple(record for record in (power._zero, power._ff) if record is not None)
        if (type(power.cycle_serial) is not int or power.cycle_serial != 3
                or power._ff is not None and power._zero is None
                or records != (power_ledger or ())[:2]
                or records and (keytone_cycle is None or keytone_cycle._request is None
                    or keytone_cycle._sleep_call is None or power._source_analog is None
                    or power._request_hash != power_digest(keytone_cycle._request)
                    or power._sleep_hash != power_digest(keytone_cycle._sleep_call))):
            raise ValueError('OT208 keytone power outputs lost their actual request/wait or authority history')
        if records and any(record['proof'].get('keytone_request_sha256') != power._request_hash
                or record['proof'].get('keytone_sleep_call_sha256') != power._sleep_hash
                or record['proof'].get('keytone_request_write_ordinal') != keytone_cycle._request['write_ordinal']
                for record in records):
            raise ValueError('OT208 keytone power publication belongs to a different native request')
    from .audio_epoch_state import validate_epochs
    validate_epochs(machine, ledger, power_ledger)
    retries = machine.virtual_sim_initial_retries
    if retries is not None:
        if not 0 <= retries._epoch <= 3 or len(retries._records) > 3:
            raise ValueError('Invalid OT208 bounded SIM retry history')
        for actor in (retries._activation, retries._probe, retries._shutdown, retries._zero):
            if actor is not None and actor._master is not retries:
                raise ValueError('OT208 SIM actor ownership split')
        for actor in (retries._activation, retries._probe, retries._shutdown):
            if actor is not None and (not actor.enabled or actor._epoch_id != retries._epoch):
                raise ValueError('OT208 retained SIM actor epoch differs')
    codec = getattr(machine.security, 'nvram_codec', None)
    if codec is not None:
        from hashlib import sha256
        if len(codec._registry) > codec.max_records or sum(len(r.plaintext) + len(r.ciphertext)
                for r in codec._registry.values()) != codec._registry_bytes or codec._registry_bytes > codec.max_bytes:
            raise ValueError('Invalid OT208 native-created NVRAM registry geometry')
        for key, record in codec._registry.items():
            if key != (record.seed, sha256(record.ciphertext).hexdigest(), dict(record.provenance).get('path')):
                raise ValueError('OT208 NVRAM record lost its native provenance identity')


def validate_frame(frame, width, height, serial):
    """Check saved native canvas data, without reading a newer source buffer."""
    from hashlib import sha256
    from .display import LCDFrame
    from .lcd import decode_rgb565
    if (type(frame) is not LCDFrame or (frame.width, frame.height) != (width, height)
            or type(frame.raw) is not bytes or len(frame.raw) != width * height * 2
            or type(frame.rgb) is not bytes or len(frame.rgb) != width * height * 3
            or type(frame.metadata) is not dict or frame.metadata.get('frame') != serial
            or frame.metadata.get('canvas_sha256') != sha256(frame.raw).hexdigest()
            or frame.metadata.get('rgb_sha256') != sha256(frame.rgb).hexdigest()
            or decode_rgb565(frame.raw, width, height) != frame.rgb):
        raise ValueError('Invalid OT208 saved native LCD canvas')
    # RAM can legitimately have changed since a transfer, and a partial canvas
    # includes older ROI pixels. Do not substitute a current RAM projection.


def dispose(machine):
    """No host output/storage is opened by the OT208 constructor."""
