"""Original OT-208 instructions on a strict, bounded machine model."""
from collections import deque
import hashlib

from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from unicorn import (UC_PROT_ALL, UC_PROT_READ, UC_PROT_EXEC, UC_HOOK_CODE,
                     UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE)
from .profile import OT208Profile, FIRMWARE_SHA256
from .flash import NorFlash, NATIVE_ERASE_SECTORS
from .flash_bus import FlashBus
from .bootstrap import assert_bootstrap
from .interrupts import InterruptController
from .download import DownloadPorts
from .gpio import GPIO
from .lcd import LCDController
from .timers import GPTTimers
from .external_interrupts import ExternalInterrupts
from .virtual_headset import VirtualHeadset
from .voice_afe_requests import VoiceAFERequests
from .opaque_voice_limiter_bit0 import OpaqueVoiceLimiterBit0Set
from .voice_analog_bias_request import VoiceAnalogBiasRequest
from .headset_route_analog_ff_request import HeadsetRouteAnalogFFRequest
from .voice_dac_route_requests import VoiceDACRouteRequests
from .opaque_voice_analog_nonzero_read import OpaqueVoiceAnalogNonzeroRead
from .opaque_voice_bias_reassert import OpaqueVoiceBiasReassert, READ_PC as VOICE_BIAS_READ
from .opaque_voice_dac_shutdown import OpaqueVoiceDACShutdown
from .opaque_vapdn_route_update import OpaqueVAPDNRouteUpdate
from .virtual_voice_audio_off_zero import VirtualVoiceAudioOffZero
from .opaque_voice_afe_off_clear import OpaqueVoiceAFEOffClear
from .virtual_headset_adc_input import VirtualHeadsetADCInput
from .keypad import Keypad
from .uart import UARTController, ISR_DESCRIPTORS as UART_ISR
from .rtc import RTCRegisters
from .display import LCDFrameCapture
from .provisioning import create_security_engine
from .security_operation import WRAPPERS, capture_native_security_call
from .nvram_context import capture_native_nvram_context
from .startup_config import ACIF_CON0, DMA_LIMITERS, StartupConfiguration
from .task_evidence import NativeTaskEvidence
from .tdma_clock import TDMAClock, OFFCHIP_POSITION_OFFSETS, PASSIVE_BDL_POSITION_OFFSETS
from .bsi import BSIRegisters
from .dsp_patch import DSPPatchConfiguration
from .afe_config import AFEConfiguration, OpaqueAFECoefficientRead
from .power_gates import PowerGates
from .queue_evidence import NativeQueueEvidence
from .apc import APCRegisters
from .dsp_boot_peer import VirtualDSPBootPeer
from .afc import AFCRegisters
from .bfe_config import BFEConfiguration
from .analog_revision import AnalogRevisionInput
from .bpi import BPIRegisters
from .opaque_dsp_word import OpaqueDSPBootWord
from .dsp_configuration import DSPNativeConfiguration
from .dsp_audio_configuration import DSPAudioConfiguration
from .sherif import KnownMCUSherif
from .dsp_bridge import DSPBridgeWrites
from .dsp_runtime_audio_copy import DSPRuntimeAudioCopy
from .dsp_upsample_fir_copy import DSPUpsampleFIRCopy
from .dsp_second_upsample_fir_copy import DSPSecondUpsampleFIRCopy
from .dsp_third_upsample_fir_copy import DSPThirdUpsampleFIRCopy
from .afe_med_configuration_cycle import AFEMEDConfigurationCycle
from .afe_third_med_configuration_cycle import AFEThirdMEDConfigurationCycle
from .opaque_afe_audio_operation_reassert import OpaqueAFEAudioOperationReassert
from .opaque_third_afe_audio_operation_reassert import OpaqueThirdAFEAudioOperationReassert
from .afe_pending_audio_start import AFEPendingAudioStart
from .vbi_pending_audio_notification import VBIPendingAudioNotification
from .vbi_second_audio_notification import VBISecondAudioNotification
from .vbi_third_audio_notification import VBIThirdAudioNotification
from .analog_audio_power_request import AnalogAudioPowerRequest
from .analog_queued_zero_request import AnalogQueuedZeroRequest
from .analog_second_keytone_queued_zero import AnalogSecondKeytoneQueuedZeroRequest
from .analog_second_keytone_queued_ff import AnalogSecondKeytoneQueuedFFRequest
from .analog_third_queued_ff_request import AnalogThirdQueuedFFRequest
from .analog_pending_ff_restart_request import AnalogPendingFFRestartRequest
from .virtual_initial_playback_ack import VirtualInitialPlaybackAck
from .virtual_keytone_start import VirtualKeytoneStart
from .virtual_second_keytone_start import VirtualSecondKeytoneStart
from .virtual_keytone_cycle import VirtualKeytoneCycle
from .keytone_power_output_cycle import KeytonePowerOutputCycle
from . import native_audio_bridge
from .virtual_wt_stop_service import VirtualWTStopService
from .virtual_second_wt_stop_service import VirtualSecondWTStopService
from .virtual_third_wt_stop_service import VirtualThirdWTStopService
from .virtual_wt_stop_cycle import VirtualWTStopCycle
from .virtual_wt_stop_service import _digest as wt_request_digest
from .opaque_audio_off_cycle import OpaqueDSPAudioOffCycle
from .analog_shutdown_cycle import AnalogShutdownCycle
from .analog_shutdown_queued_zero import AnalogShutdownQueuedZero
from .virtual_commanded_off import VirtualCommandedOffInput
from .shutdown_audio_programming import NativeShutdownAudioProgramming
from .analog_shutdown_audio_ff import AnalogShutdownAudioFF
from .virtual_shutdown_wt_stop import VirtualShutdownWTStop
from .opaque_shutdown_analog_power import OpaqueShutdownAnalogPowerRead
from .opaque_dsp_bit0_clear import OpaqueDSPBit0Clear
from .shutdown_analog_low2 import OpaqueShutdownAnalogLow2Clear
from .shutdown_final_zero import AnalogShutdownFinalZero
from .shutdown_final_cleanup import VirtualShutdownFinalOffInput,OpaqueAFEFinalShutdownClear
from .virtual_shutdown_audio_start import VirtualShutdownAudioStart
from .shutdown_lifecycle import NativeShutdownLifecycle
from .virtual_rtc_power_off import VirtualRTCPowerOff, CUT_PC as RTC_POWER_OFF_PC
from .native_audio_programming_epoch import NativeAudioProgrammingEpoch
from .virtual_keytone_epoch import VirtualKeytoneEpoch
from .audio_runtime_factory import followup_resources
from .audio_runtime_epochs import AudioRuntimeEpochManager
from .dsp_runtime_request import DSPRuntimeRequestCapture
from .virtual_receive_underflow import VirtualReceiveUnderflowInputs
from .virtual_deferred_receive_underflow import VirtualDeferredReceiveUnderflowInputs
from .virtual_receive_job_underflow import VirtualReceiveJobUnderflowInputs
from .receive_pending_audio_off import source_snapshot as receive_audio_stop_source_snapshot
from .native_receive_job_cancellation import NativeReceiveJobCancellation
from .dsp_runtime_request_epoch import DSPRuntimeRequestEpoch
from .opaque_debug_assert import OpaqueDSPDebugControl
from .opaque_audio_control import OpaqueDSPAudioControl
from .opaque_vlb_control import OpaqueAFEVLBControl
from .opaque_vlb_set import OpaqueAFEVLBSet
from .opaque_bfe_backup import OpaqueBFEBackup
from .opaque_bfe_setup import OpaqueBFECalibrationSetup
from .dsp_calibration import DSPCalibrationRequestCapture
from .opaque_frame_marker import OpaqueDSPFrameMarker
from .opaque_dsp_debug_cache import (OpaqueDSPDebugCache, A4_READ as DSP_DEBUG_A4,
                                     COMMAND_READ as DSP_DEBUG_COMMAND)
from .opaque_dsp_debug_discard import OpaqueDSPDebugDiscard
from .slow_clock import SlowClockFrequencyRequest, OWNED as SLOW_CLOCK_PORTS
from .virtual_calibration_failure import VirtualCalibrationFailureInputs
from .virtual_frame_marker import VirtualFrameMarkerInput
from .opaque_dsp_masked_echo import OpaqueDSPMaskedFieldEcho
from .opaque_dsp_bit0_control import OpaqueDSPBit0ControlEcho
from .opaque_audio_off_control import OpaqueDSPAudioOffControl
from .opaque_second_audio_off_control import OpaqueSecondDSPAudioOffControl
from .opaque_third_audio_off_control import OpaqueThirdDSPAudioOffControl
from .analog_shutdown_output_cycle import AnalogShutdownOutputCycle
from .audio_programming_cycle import NativeAudioProgrammingCycle
from .opaque_analog_audio_power_read import OpaqueAnalogAudioPowerRead
from .opaque_second_analog_audio_power_read import OpaqueSecondAnalogAudioPowerRead
from .opaque_analog_audio_power_low2_clear import OpaqueAnalogAudioPowerLow2Clear
from .opaque_second_analog_audio_power_low2_clear import OpaqueSecondAnalogAudioPowerLow2Clear
from .auxadc import AuxiliaryADC
from .virtual_auxadc import VirtualAuxiliaryADC
from .dma_idle import DMAIdleStatus
from .sim_startup import SIMPassiveStartup
from .opaque_idle_emi_fence import OpaqueIdleEMIFenceRead
from .completed_sim_dma_fence import NativeSIMDMAStatusReceipt, OpaqueCompletedSIMDMAEMIFence
from .retired_sim_dma_fence import NativeRetiredSIMDMAStatusReceipt, OpaqueRetiredSIMDMAEMIFence
from .retired_sim_dma_irq_fence import OpaqueRetiredSIMDMAIRQFence
from .opaque_idle_emi_recovery import OpaqueIdleEMIRecoveryRead
from .completed_sim_dma_irq_fence import OpaqueCompletedSIMDMAIRQFence
from .pending_sim_dma_irq_fence import OpaquePendingSIMDMAIRQFence
from .sim_t0_publication import NativeSIMT0PublicationReceipt
from .published_sim_dma_irq_fence import OpaquePublishedSIMDMAIRQFence
from .opaque_sim_status import OpaqueSIMStatusRead
from .opaque_sim_control import OpaqueSIMControlRead
from .opaque_sim_status_second import OpaqueSIMSecondStatusRead
from .virtual_sim_no_atr import VirtualSIMNoATR
from .virtual_sim_card import VirtualSIMCard
from .sim_dma import SIMDMAChannel
from .opaque_sim_diagnostics import OpaqueSIMDiagnostics
from .opaque_sim_t0_diagnostics import OpaqueSIMT0Diagnostics
from .opaque_sim_deactivation_probe import OpaqueSIMDeactivationProbe
from .virtual_sim_deactivation import VirtualSIMDeactivation
from .opaque_sim_retry_status import OpaqueSIMRetryStatusRead
from .virtual_sim_initial_retries import VirtualSIMInitialRetries
from .opaque_shutdown_sim_off_probe import OpaqueShutdownSIMOffProbe
from .virtual_fm_no_ack import VirtualFMNoAck
from .virtual_fm_id_no_ack import VirtualFMIDNoAck
from .fm_irq_spill import FMIRQSpillRestore
from .idle_sleep import MCUIdleSleep
from .virtual_otp_marker import VirtualOTPMarkerInput
from .variant import (UNLOCKED_VARIANT, UNLOCKED_TIMING_LATCHES,
                      load_unlocked, assert_unlocked_bootstrap, unlocked_virtual_identity)


# Exact (address, width) and writer PC from the unlocked runtime. These sites
# reach the regular device owners without consulting the audio and SIM decoders.
_RUNTIME_WRITE_SITES = {
    # LCD configuration, panel bus and frame kick.
    (0x90000000, 1): (0x081A2A78, 0x081A2A7E, 0x081A2A82, 0x081A2A86, 0x081A2A8A,
                      0x081A2A90, 0x081A2A94, 0x081A2A9E, 0x081A2AA2, 0x081A2AA8, 0x081A2AAE),
    (0x90000004, 2): (0x08138B44, 0x081A2AB8),
    (0x9000000C, 2): (0x081390DA, 0x081A2ACC, 0x081A2AD2, 0x081E8ACC),
    (0x90000050, 4): (0x08138B7C, 0x08138B84, 0x08138B8E, 0x08138BDE, 0x08138BE6,
                      0x081A2AC2, 0x081E8756, 0x081E875C, 0x081E87B4, 0x081E87BE),
    (0x90000054, 4): (0x08138B56,),
    (0x90000058, 4): (0x08138BEE,),
    (0x9000005C, 4): (0x08138BF2,),
    (0x90000060, 4): (0x08138B70,),
    (0x90000070, 4): (0x08113002,),
    (0x90000074, 4): (0x0811300C,),
    (0x90000078, 4): (0x08113010,),
    (0x9000007C, 4): (0x0811301A,),
    (0x90009000, 1): (0x081A2A72, 0x081A2A8E, 0x081A2AAC),
    (0x90009100, 1): (0x081A2A7C, 0x081A2A80, 0x081A2A84, 0x081A2A88, 0x081A2A92,
                      0x081A2A9C, 0x081A2AA0, 0x081A2AA6),
    # Paired native SHERIF frame-table updates.
    (0x5000020C, 2): (0x080EA95C,),
    (0x5000020E, 2): (0x080EA974,),
    (0x580000AE, 2): (0x080EA960,),
    (0x580000B0, 2): (0x080EA976,),
    **{(address, 2): (0x080EA982,) for address in range(0x50000210, 0x50000220, 2)},
    **{(address, 2): (0x080EA992,) for address in range(0x580000B2, 0x580000C2, 2)},
    # Passive DMA limiters and ACIF word stores.
    (ACIF_CON0, 4): (0x081CA1EC, 0x081CA228),
    (0x80030128, 4): (0x081CA1CC, 0x081CA234),
    **{(address, 4): (0x081CA1D6, 0x081CA240) for address in DMA_LIMITERS if address != 0x80030128},
    # The runtime sleep request, display power gates, interrupt controller,
    # watchdog, TDMA and AFC writes.
    (0x80000114, 2): (0x08127032, 0x40000F10, 0x40000F16),
    (0x80000314, 2): (0x08139102, 0x081E8AF0),
    (0x80000318, 2): (0x080EBE94,),
    (0x80000324, 2): (0x081E8750, 0x081E87AE, 0x081E8B02),
    (0x80000328, 2): (0x080EBE9A,),
    (0x80020020, 4): (0x08192AD4,),
    (0x80020024, 4): (0x08192AB4,),
    (0x80020044, 4): (0x081002C2,),
    (0x80040008, 2): (0x400004E4,),
    (0x80200004, 2): (0x40003358,),
    (0x80200150, 2): (0x080EDE50, 0x400036EE),
    (0x80200158, 2): (0x080EDE5A,),
    (0x8020015C, 2): (0x080EDE62,),
    (0x80200160, 2): (0x080EDE6A,),
    (0x80200164, 2): (0x080EDE72,),
    (0x80200168, 2): (0x080EDE78,),
    **{(0x80240000 + offset, 2): (0x40003554 + offset,) for offset in range(0, 0x14, 4)},
}


class OT208Board:
    # Exact observed register access forms, with an explicit virtual reset 0.
    SHADOWS = {0x801700C0: ((2, 4), (4,)), 0x80000304: ((2,), (2,))}
    INIT_WRITES = {0x8020022C: (2, (0x3D,)), 0x50000000: (2, (0,)),
        0x80300000: (2, (0xC, 0xD, 0xE, 0xF)),
        0x80320000: (2, (0xC, 0xD, 0xE, 0xF)),
        **{address: (4, None) for address in range(0x80310000, 0x80310104, 4)}}
    ADVANCED_SHADOWS = {address: ((2,), (2,)) for address in
        (0x8016000C, 0x80150000, 0x80150004, 0x80150008, 0x8015000C, 0x80150010, 0x80150014,
         0x80040000, 0x80040004, 0x8004000C,
         *range(0x80500800, 0x80500820, 4))}
    ADVANCED_WRITES = {0x80000324: (1, 8, 0x80, 0x100, 0x400), 0x80000314: (0x80,), 0x80000318: (1,), 0x80200400: (6000,),
        0x80200404: (0,), 0x8020016C: (3,), 0x8027000C: (2968,),
        0x8021004C: (31,), 0x80500700: (0,)}
    def __init__(self, machine):
        self.machine = machine
        self.accesses = deque(maxlen=64)
        self.gpio_accesses = deque(maxlen=128)
        self.remap_state = 0
        self.config = {}
        self.dsp_peer = None
        self.dsp_configuration = None
        self.dsp_audio_configuration = None
        self.sherif = None
        self.dsp_bridge = None
        self.dsp_runtime_audio_copy = None
        self.dma = (DMAIdleStatus()
            if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.sim_startup = (SIMPassiveStartup(retain_baud_rate=True, retain_configuration=True,
                                            retain_wait_time=True, retain_fifo_flush=True,
                                            retain_retry_limits=True, retain_tide_configuration=True)
                    if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.analog_revision = (AnalogRevisionInput(machine.firmware.data, memory_read=machine.read,
                                                   value=machine.profile.analog_revision)
                                if machine.profile.analog_revision is not None else None)
        self.power_gates = (PowerGates(self.config)
                            if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.clock_setup else None)
        self.startup = (StartupConfiguration(self.config)
                        if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.patch = (DSPPatchConfiguration(self.config)
                      if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.afe = (AFEConfiguration(self.config, retain_iir_request=machine.profile.dsp_policy == 'boot-peer')
                    if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.bfe = (BFEConfiguration(self.config, machine=machine,
                                    opaque_calrcout=machine.profile.mode == 'ui-first')
                    if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config else None)
        self.auxadc = (AuxiliaryADC(self.config,
            timing_snapshot=(lambda: machine.tdma_clock.snapshot()) if machine.profile.timers else None)
            if machine.profile.variant == UNLOCKED_VARIANT and machine.profile.startup_config
            and machine.profile.frame_control_policy == 'virtual-input' else None)
        if machine.profile.adc_policy == 'virtual-battery':
            self.auxadc = VirtualAuxiliaryADC(self.config,
                raw_samples={6: machine.profile.adc_voltage_raw, 0: machine.profile.adc_temperature_raw},
                timing_snapshot=lambda: machine.tdma_clock.snapshot(), enabled=True)
        self.seed_state = 'idle'
        self.slow_clock = None
        self.conversions = 0
        self.last_poll = None
        self.poll_count = 0
        self.bounded_poll_waits = 0
        self.last_bounded_poll_deadline = None

    def access(self, address, width, direction, value=None):
        event = dict(address=address, width=width, direction=direction,
                     value=value, pc=self.machine.cpu.reg(15), task='bootstrap')
        self.accesses.append(event)
        if 0x80120000 <= address < 0x80121000:
            self.gpio_accesses.append(event)
        self.machine.trace('mmio', 'access', **event)
        return event

    def reschedule_timing(self):
        callback = getattr(self.machine, 'request_deadline_reschedule', None)
        if callback is not None:
            callback()

    def _copied_flash_emi_access(self, pc, *, write):
        """Route the original NOR helper's retained EMI word directly."""
        machine = self.machine
        if (type(machine) is not OT208Machine
                or pc not in ((0x3C4, 0x3CE) if write else (0x3BA, 0x3C2))
                or machine.profile.variant != UNLOCKED_VARIANT
                or machine.flash_bus is None or not machine.flash_bus.enabled
                or machine._active_opaque_control is not None
                or machine.pending is not None):
            return False
        if any(owner is not None and owner.sequence_pending for owner in (
                machine.opaque_dsp_word, machine.native_audio_programming_cycle,
                machine.native_audio_programming_epoch, machine.shutdown_audio_programming)):
            return False
        # All four instructions lie in this copied block and its literal pool.
        return machine.diagnostic_memory_read(0x3B4, 0x24) == machine.firmware.data[0x26EE60:0x26EE84]

    def _can_route_runtime_write(self):
        machine = self.machine
        if (type(machine) is not OT208Machine or machine.profile.variant != UNLOCKED_VARIANT
                or machine.virtual_sim_card is not None or machine.sim_dma is not None
                or self.sherif is None or not self.sherif.active
                or machine._active_opaque_control is not None or machine.pending is not None):
            return False
        # Programming sequences can own a write before the board has armed a
        # confined owner. Preserve their preflight across all register banks.
        return not any(owner is not None and owner.sequence_pending for owner in (
            machine.opaque_dsp_word, machine.opaque_bfe_backup, machine.native_audio_programming_cycle,
            machine.native_audio_programming_epoch, machine.shutdown_audio_programming))

    def read(self, address, width):
        try:
            value = self.read_value(address, width)
        except Trap:
            self.access(address, width, 'read')
            raise
        self.access(address, width, 'read', value)
        key = (address, width, self.machine.cpu.reg(15), value)
        self.poll_count = self.poll_count + 1 if key == self.last_poll else 1
        self.last_poll = key
        if self.poll_count > self.machine.profile.poll_limit:
            pending_deadline = getattr(self.auxadc, 'pending_poll_deadline', None)
            deadline = pending_deadline(address, width) if callable(pending_deadline) else None
            if (type(deadline) is int and deadline > self.machine.device_clock()):
                self.bounded_poll_waits = getattr(self, 'bounded_poll_waits', 0) + 1
                self.last_bounded_poll_deadline = deadline
                return value  # A verified pending event has a fixed future deadline; keep the poll count.
            raise Trap(f'Poll stalled: address={address:#010x}, width={width}, '
                       f'pc={key[2]:#010x}, value={value:#x}, count={self.poll_count}')
        return value

    def read_value(self, address, width):
        p = self.machine.profile
        pending = self.machine._active_opaque_control
        # The LCD and TDMA counter are frequently read during UI updates.
        # A confined sequence can observe a TDMA read, so it keeps the full
        # dispatch path. The device handlers still validate the access width.
        if pending is None and type(self.machine) is OT208Machine:
            if address == 0x80200000 and p.variant == UNLOCKED_VARIANT and p.timers:
                return self.machine.tdma_clock.read(address, width)
            if p.lcd and (0x90000000 <= address < 0x90001000 or address in (0x90009000, 0x90009100)):
                return self.machine.lcd.read(address, width)
        if (address == 0x80010050 and type(width) is int and width == 4
                and p.memory_controller and self.remap_state == 3 and address in self.config
                and type(self.machine) is OT208Machine
                and self._copied_flash_emi_access(self.machine.cpu.reg(15), write=False)):
            return self.config[address]
        # No guest instruction or model CPU-register write occurs during
        # one MMIO dispatch. Keep observations local to this call.
        registers = {}
        def reg(index):
            if index not in registers:
                registers[index] = self.machine.cpu.reg(index)
            return registers[index]
        if isinstance(pending, OpaqueVoiceBiasReassert):
            pending.preflight_read(address, width, reg(15))
        if address == 0x5800041C:
            from .wt_early_sos_stop import early_keytone
            value = early_keytone(self.machine, 'read', address=address, width=width, pc=reg(15))
            if value is not None:
                return value
        if address == 0x8050010C and reg(15) == VOICE_BIAS_READ and p.mode == 'ui-first':
            control = OpaqueVoiceBiasReassert.admit(self.machine, width)
            if control is not None:
                self.machine.arm_opaque_control_sequence(control)
                return control.representative
        # Resolve the independently proved native13 read before older analog
        # guards inspect the same port with their different saved operands.
        voice_nonzero = getattr(self.machine, 'opaque_voice_analog_nonzero_read', None)
        if voice_nonzero is not None and address == 0x80400024:
            value = voice_nonzero.early_sos_configuration_read(
                self.afe.backing, address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        vapdn_update = getattr(self.machine, 'opaque_vapdn_route_update', None)
        if vapdn_update is not None and address == 0x8050010C:
            value = vapdn_update.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(vapdn_update)
                return value
        voice_shutdown = getattr(self.machine, 'opaque_voice_dac_shutdown', None)
        if voice_shutdown is not None and address == 0x80500208:
            value = voice_shutdown.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(voice_shutdown)
                return value
        if voice_nonzero is not None and address == 0x80500208:
            value = voice_nonzero.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(voice_nonzero)
                return value
        if voice_nonzero is not None and address in (0x80400020, 0x80400024):
            already_armed = voice_nonzero.sequence_pending
            value = voice_nonzero.early_sos_operation_read(
                self.afe.backing, address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                if not already_armed:
                    self.machine.arm_opaque_control_sequence(voice_nonzero)
                return value
        voice_afe_off = getattr(self.machine, 'opaque_voice_afe_off_clear', None)
        if voice_afe_off is not None and address == 0x80400020:
            exit_zero = getattr(self.machine, 'f1_exit_zero', None)
            if exit_zero is not None and exit_zero._request is not None:
                value = self.machine.f1_exit_clear.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
                if value is not None:
                    self.machine.arm_opaque_control_sequence(self.machine.f1_exit_clear)
                    return value
            value = voice_afe_off.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(voice_afe_off)
                return value
        voice_off = getattr(self.machine, 'virtual_voice_audio_off_zero', None)
        if voice_off is not None and address == 0x80500208:
            exit_zero = getattr(self.machine, 'f1_exit_zero', None)
            if reg(15) == 0x080D8EE8 and self.machine.has_post_f1_menu_stop():
                epoch = self.machine.analog_shutdown_epoch
                value = epoch.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
                if value is not None:
                    self.machine.arm_opaque_control_sequence(epoch)
                    return value
            if exit_zero is not None and self.machine.is_f1_exit_stop():
                if exit_zero._request is None and reg(15) == 0x080D8EE8:
                    epoch = self.machine.analog_shutdown_epoch
                    value = epoch.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
                    if value is not None:
                        self.machine.arm_opaque_control_sequence(epoch)
                        return value
                value = self.machine.f1_exit_idle.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
                if value is not None:
                    self.machine.trace('boot', 'virtual_f1_exit_audio_idle', **self.machine.f1_exit_idle.snapshot())
                    return value
            value = voice_off.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                from .sim_call_audio_idle import GAME_POLICY, POLICY, PREVIEW_POLICY
                event = {POLICY: 'virtual_sim_call_audio_idle', GAME_POLICY: 'virtual_game_start_audio_idle',
                         PREVIEW_POLICY: 'virtual_preview_end_audio_idle'}.get(
                    p.voice_audio_off_policy, 'virtual_post_voice_full_zero')
                self.machine.trace('boot', event, **voice_off.snapshot())
                return value
        final_off=getattr(self.machine,'virtual_shutdown_final_off',None)
        if final_off is not None:
            value=final_off.read_override(address,width,pc=reg(15),sp=reg(13),r2=reg(2))
            if value is not None:
                self.machine.trace('boot','virtual_resource99_final_off_input',**final_off.snapshot())
                return value
        final_afe=getattr(self.machine,'opaque_afe_final_shutdown_clear',None)
        if final_afe is not None:
            value=final_afe.read_override(address,width,pc=reg(15),sp=reg(13),r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(final_afe)
                return value
        shutdown_low2=getattr(self.machine,'opaque_shutdown_analog_low2',None)
        if shutdown_low2 is not None:
            value=shutdown_low2.read_override(address,width,pc=reg(15),sp=reg(13),r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(shutdown_low2)
                return value
        bit_clear=getattr(self.machine,'opaque_dsp_bit0_clear',None)
        if bit_clear is not None:
            value=bit_clear.read_override(address,width,pc=reg(15),sp=reg(13),r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(bit_clear)
                return value
        shutdown_analog=getattr(self.machine,'opaque_shutdown_analog_power',None)
        if shutdown_analog is not None:
            value=shutdown_analog.read_override(address,width,pc=reg(15),sp=reg(13),r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(shutdown_analog)
                return value
        shutdown_off=getattr(self.machine,'opaque_shutdown_audio_off_cycle',None)
        if shutdown_off is not None:
            value=shutdown_off.read_override(address,width,pc=reg(15),sp=reg(13),r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(shutdown_off)
                return value
        shutdown_stop=getattr(self.machine,'virtual_shutdown_wt_stop',None)
        if shutdown_stop is not None:
            value=shutdown_stop.read_override(address,width,pc=reg(15),sp=reg(13))
            if value is not None:return value
        shutdown_start = getattr(self.machine, 'virtual_shutdown_audio_start', None)
        if shutdown_start is not None:
            value = shutdown_start.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'virtual_feeling_off_start_input', **shutdown_start.snapshot())
                return value
        shutdown_program = getattr(self.machine, 'shutdown_audio_programming', None)
        if shutdown_program is not None:
            value = shutdown_program.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                if (shutdown_program.sequence_pending
                        and getattr(self.machine, '_active_opaque_control', None) is not shutdown_program):
                    self.machine.arm_opaque_control_sequence(shutdown_program)
                return value
        commanded_off = getattr(self.machine, 'virtual_commanded_off', None)
        if commanded_off is not None:
            value = commanded_off.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.trace('boot', 'virtual_commanded_off_test_input', **commanded_off.snapshot())
                return value
        shutdown_clear = getattr(self.machine, 'opaque_afe_shutdown_clear', None)
        if shutdown_clear is not None:
            value = shutdown_clear.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(shutdown_clear)
                return value
        keytone_epoch = getattr(self.machine, 'virtual_keytone_epoch', None)
        if keytone_epoch is not None:
            value = keytone_epoch.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        programming_epoch = getattr(self.machine, 'native_audio_programming_epoch', None)
        if programming_epoch is not None:
            value = programming_epoch.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                if (programming_epoch.sequence_pending
                        and getattr(self.machine, '_active_opaque_control', None) is not programming_epoch):
                    self.machine.arm_opaque_control_sequence(programming_epoch)
                return value
        stop_cycle = getattr(self.machine, 'virtual_wt_stop_cycle', None)
        if stop_cycle is not None:
            value = stop_cycle.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'virtual_wt_stop_cycle_read', **stop_cycle.snapshot())
                return value
        audio_off_cycle = getattr(self.machine, 'opaque_audio_off_cycle', None)
        if audio_off_cycle is not None:
            value = audio_off_cycle.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(audio_off_cycle)
                return value
        shutdown_epoch = getattr(self.machine, 'analog_shutdown_epoch', None)
        if shutdown_epoch is not None:
            value = shutdown_epoch.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(shutdown_epoch)
                return value
        keytone_cycle = getattr(self.machine, 'virtual_keytone_cycle', None)
        if keytone_cycle is not None:
            value = keytone_cycle.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'virtual_keytone_cycle_read', **keytone_cycle.snapshot())
                return value
        programming = getattr(self.machine, 'native_audio_programming_cycle', None)
        if programming is not None:
            value = programming.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                if (programming.sequence_pending
                        and getattr(self.machine, '_active_opaque_control', None) is not programming):
                    self.machine.arm_opaque_control_sequence(programming)
                return value
        third_stop = getattr(self.machine, 'virtual_third_wt_stop_service', None)
        if third_stop is not None:
            value = third_stop.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'virtual_third_wt_stop_read', **third_stop.snapshot())
                return value
        second_keytone = getattr(self.machine, 'virtual_second_keytone_start', None)
        if second_keytone is not None:
            value = second_keytone.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'second_keytone_start_control_read', **second_keytone.snapshot())
                return value
        second_stop = getattr(self.machine, 'virtual_second_wt_stop_service', None)
        if second_stop is not None:
            value = second_stop.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'virtual_second_wt_stop_read', **second_stop.snapshot())
                return value
        keytone = getattr(self.machine, 'virtual_keytone_start', None)
        if keytone is not None:
            value = keytone.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'keytone_start_control_read', **keytone.snapshot())
                return value
        wt_stop = getattr(self.machine, 'virtual_wt_stop_service', None)
        if wt_stop is not None:
            value = wt_stop.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'virtual_first_wt_stop_read', **wt_stop.snapshot())
                return value
        playback_ack = getattr(self.machine, 'virtual_initial_playback_ack', None)
        if playback_ack is not None:
            value = playback_ack.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'virtual_initial_playback_ack_input', **playback_ack.snapshot())
                return value
        third_vbi = getattr(self.machine, 'vbi_third_audio_notification', None)
        if third_vbi is not None:
            value = third_vbi.read_override(address, width, pc=reg(15))
            if value is not None:
                return value
        shutdown_cycle = getattr(self.machine, 'analog_shutdown_output_cycle', None)
        if shutdown_cycle is not None:
            value = shutdown_cycle.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                if (shutdown_cycle.sequence_pending
                        and getattr(self.machine, '_active_opaque_control', None) is not shutdown_cycle):
                    self.machine.arm_opaque_control_sequence(shutdown_cycle)
                return value
        power_epoch = getattr(self.machine, 'keytone_power_output_epoch', None)
        if power_epoch is not None:
            value = power_epoch.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        power_cycle = getattr(self.machine, 'keytone_power_output_cycle', None)
        if power_cycle is not None:
            value = power_cycle.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        second_analog = getattr(self.machine, 'opaque_second_analog_audio_power_read', None)
        if second_analog is not None:
            value = second_analog.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(second_analog)
                return value
        second_low2 = getattr(self.machine, 'opaque_second_analog_audio_power_low2_clear', None)
        if second_low2 is not None:
            value = second_low2.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(second_low2)
                return value
        second_keytone_ff = getattr(self.machine, 'analog_second_keytone_queued_ff', None)
        if second_keytone_ff is not None:
            value = second_keytone_ff.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                raise Trap('Second-keytone queued FF captures outputs only; readback remains unknown')
        second_keytone_zero = getattr(self.machine, 'analog_second_keytone_queued_zero', None)
        if second_keytone_zero is not None:
            value = second_keytone_zero.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                raise Trap('Second-keytone queued zero captures outputs only; readback remains unknown')
        pending_restart = getattr(self.machine, 'analog_pending_ff_restart_request', None)
        if pending_restart is not None:
            value = pending_restart.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                raise Trap('Pending-FF restart may capture outputs only; device input is unsupported')
        analog_ff = getattr(self.machine, 'analog_third_queued_ff_request', None)
        if analog_ff is not None:
            value = analog_ff.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                raise Trap('Third queued analog FF may capture outputs only; device input is unsupported')
        analog_zero = getattr(self.machine, 'analog_queued_zero_request', None)
        if analog_zero is not None:
            value = analog_zero.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                raise Trap('Queued analog zero may capture outputs only; device input is unsupported')
        analog_clear = getattr(self.machine, 'opaque_analog_audio_power_low2_clear', None)
        if analog_clear is not None:
            value = analog_clear.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(analog_clear)
                return value
        analog_read = getattr(self.machine, 'opaque_analog_audio_power_read', None)
        if analog_read is not None:
            value = analog_read.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.arm_opaque_control_sequence(analog_read)
                return value
        analog_power = getattr(self.machine, 'analog_audio_power_request', None)
        voice_route = self.machine.voice_dac_route_requests
        if voice_route is not None and address in (0x8050010C, 0x80500208):
            value = voice_route.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        headset_ff = self.machine.headset_route_analog_ff_request
        if headset_ff is not None and address == 0x80500208:
            value = headset_ff.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        if analog_power is not None:
            value = analog_power.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        vbi = getattr(self.machine, 'vbi_pending_audio_notification', None)
        if vbi is not None:
            value = vbi.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        third_operation = getattr(self.machine, 'opaque_third_afe_audio_operation_reassert', None)
        if third_operation is not None:
            value = third_operation.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                if third_operation.sequence_pending and self.machine._active_opaque_control is not third_operation:
                    self.machine.arm_opaque_control_sequence(third_operation)
                return value
        operation_echo = getattr(self.machine, 'opaque_afe_audio_operation_reassert', None)
        if operation_echo is not None:
            value = operation_echo.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                if operation_echo.sequence_pending and getattr(self.machine, '_active_opaque_control', None) is not operation_echo:
                    self.machine.arm_opaque_control_sequence(operation_echo)
                return value
        third_med = getattr(self.machine, 'afe_third_med_configuration_cycle', None)
        if third_med is not None:
            value = third_med.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'native_third_med_configuration_read', **third_med.snapshot())
                return value
        med_cycle = getattr(self.machine, 'afe_med_configuration_cycle', None)
        if med_cycle is not None:
            value = med_cycle.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'native_afe_med_configuration_read', **med_cycle.trace_snapshot())
                return value
        audio_start = getattr(self.machine, 'afe_pending_audio_start', None)
        if audio_start is not None:
            value = audio_start.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                self.machine.trace('boot', 'native_afe_start_configuration_read', **audio_start.trace_snapshot())
                return value
        voice = self.machine.voice_afe_requests
        if voice is not None and address == 0x80400000:
            value = voice.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                return value
        bias = self.machine.voice_analog_bias_request
        if bias is not None and address == 0x8050010C:
            value = bias.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        receive_epoch = getattr(self.machine, 'dsp_runtime_request_epoch', None)
        if receive_epoch is not None:
            value = receive_epoch.read_override(address,width,pc=reg(15),sp=reg(13),r2=reg(2))
            if value is not None:
                self.machine.trace('boot','virtual_receive_job2_underflow_input',**receive_epoch.trace_snapshot())
                return value
        receive_job = getattr(self.machine, 'virtual_receive_job_underflow', None)
        if receive_job is not None:
            value = receive_job.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.trace('boot', 'virtual_receive_job_underflow_input', **receive_job.trace_snapshot())
                return value
        deferred = getattr(self.machine, 'virtual_deferred_receive_underflow', None)
        if deferred is not None:
            value = deferred.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.trace('boot', 'virtual_deferred_receive_underflow_input', **deferred.snapshot())
                return value
        receive = getattr(self.machine, 'virtual_receive_underflow', None)
        if receive is not None:
            value = receive.read_override(address, width,
                pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                self.machine.trace('boot', 'virtual_receive_underflow_input', **receive.snapshot())
                return value
        runtime = getattr(self.machine, 'dsp_runtime_request', None)
        if runtime is not None:
            # These exact nonessential observers preserve unknown cache bytes
            # and prove the native register/flag discard. They do not consume
            # a DSP response or revive retired boot/calibration data.
            debug = getattr(self.machine, 'opaque_dsp_debug_cache', None)
            pc = reg(15)
            if isinstance(debug, OpaqueDSPDebugCache) and (address, pc) in (
                    (DSP_DEBUG_A4.address, DSP_DEBUG_A4.read_pc),
                    (DSP_DEBUG_COMMAND.address, DSP_DEBUG_COMMAND.read_pc)):
                value = debug.read_override(address, width, pc=pc,
                    sp=reg(13), r2=reg(2))
                if value is not None:
                    if (debug.sequence_pending
                            and getattr(self.machine, '_active_opaque_control', None) is not debug):
                        self.machine.arm_opaque_control_sequence(debug)
                    return value
            value = runtime.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        if self.slow_clock is not None and address in SLOW_CLOCK_PORTS:
            value = self.slow_clock.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        fault = getattr(self.machine, 'virtual_calibration_failure', None)
        if fault is not None and address in (0x500000B0, 0x500000B6, 0x500000B8):
            value = fault.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        marker_input = getattr(self.machine, 'virtual_frame_marker', None)
        if marker_input is not None and address == 0x50000232:
            value = marker_input.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        diagnostic = getattr(self.machine, 'opaque_sim_t0_diagnostics', None)
        if diagnostic is not None and address in (0x80140070, 0x80140074):
            value = diagnostic.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                if diagnostic.sequence_pending and getattr(self.machine, '_active_opaque_control', None) is not diagnostic:
                    self.machine.arm_opaque_control_sequence(diagnostic)
                return value
        card = getattr(self.machine, 'virtual_sim_card', None)
        if card is not None and type(address) is int and 0x80140000 <= address < 0x80141000:
            before = card.next_deadline()
            value = card.read_override(address, width, pc=reg(15), sp=reg(13), r2=reg(2))
            if value is not None:
                if card.sequence_pending and getattr(self.machine, '_active_opaque_control', None) is not card:
                    self.machine.arm_opaque_control_sequence(card)
                if card.next_deadline() != before:
                    self.machine.request_deadline_reschedule()
                return value
        for control in (getattr(self.machine, 'opaque_debug_control', None),
                        getattr(self.machine, 'opaque_audio_control', None),
                        getattr(self.machine, 'opaque_afe_coefficients', None),
                        getattr(self.machine, 'opaque_afe_vlb', None),
                        getattr(self.machine, 'opaque_afe_vlb_set', None),
                        getattr(self.machine, 'opaque_bfe_backup', None),
                        getattr(self.machine, 'opaque_bfe_setup', None),
                        getattr(self.machine, 'opaque_dsp_debug_cache', None),
                        getattr(self.machine, 'opaque_dsp_debug_discard', None),
                        getattr(self.machine, 'opaque_dsp_masked_echo', None),
                        getattr(self.machine, 'opaque_dsp_bit0_control', None),
                        getattr(self.machine, 'opaque_voice_limiter_bit0', None),
                        getattr(self.machine, 'opaque_audio_off_control', None),
                        getattr(self.machine, 'opaque_second_audio_off_control', None),
                        getattr(self.machine, 'opaque_third_audio_off_control', None),
                        getattr(self.machine, 'opaque_retired_sim_dma_irq_fence', None),
                        getattr(self.machine, 'opaque_retired_sim_dma_fence', None),
                        getattr(self.machine, 'opaque_published_sim_dma_irq_fence', None),
                        getattr(self.machine, 'opaque_pending_sim_dma_irq_fence', None),
                        getattr(self.machine, 'opaque_completed_sim_dma_irq_fence', None),
                        getattr(self.machine, 'opaque_idle_emi_recovery', None),
                        getattr(self.machine, 'opaque_completed_sim_dma_fence', None),
                        getattr(self.machine, 'opaque_idle_emi_fence', None),
                        getattr(self.machine, 'opaque_sim_status', None),
                        getattr(self.machine, 'opaque_sim_status_second', None),
                        getattr(self.machine, 'opaque_sim_retry_status', None),
                        getattr(self.machine, 'opaque_sim_control', None),
                        getattr(self.machine, 'opaque_shutdown_sim_off_probe', None),
                        getattr(self.machine, 'virtual_sim_initial_retries', None),
                        getattr(self.machine, 'virtual_fm_id_no_ack', None),
                        getattr(self.machine, 'virtual_fm_no_ack', None),
                        getattr(self.machine, 'opaque_sim_diagnostics', None),
                        getattr(self.machine, 'opaque_sim_deactivation_probe', None),
                        getattr(self.machine, 'virtual_sim_deactivation', None),
                        getattr(self.machine, 'virtual_sim_no_atr', None),
                        getattr(self.machine, 'dsp_calibration', None),
                        getattr(self.machine, 'opaque_frame_marker', None)):
            if control is not None:
                value = control.read_override(address, width, pc=reg(15),
                                              sp=reg(13), r2=reg(2))
                if value is not None:
                    if (control.sequence_pending
                            and getattr(self.machine, '_active_opaque_control', None) is not control):
                        self.machine.arm_opaque_control_sequence(control)
                    return value
        if self.sherif is not None:
            value = self.sherif.read_override(address, width)
            if value is not None:
                return value
        for bridge in (getattr(self, 'dsp_runtime_audio_copy', None), self.dsp_bridge):
            if bridge is not None:
                value = bridge.read_override(address, width)
                if value is not None:
                    return value
        opaque = getattr(self.machine, 'opaque_dsp_word', None)
        if opaque is not None:
            value = opaque.read_override(address, width, pc=reg(15),
                                         sp=reg(13), r4=reg(4))
            if value is not None:
                self.machine.arm_opaque_sequence()
                return value
        if self.analog_revision is not None:
            value = self.analog_revision.read_override(address, width, pc=reg(15))
            if value is not None:
                return value
        if self.dsp_configuration is not None:
            value = self.dsp_configuration.read_override(address, width,
                pc=reg(15), sp=reg(13))
            if value is not None:
                return value
        if self.dsp_audio_configuration is not None:
            value = self.dsp_audio_configuration.read_override(address, width)
            if value is not None:
                return value
        if self.dsp_peer is not None:
            value = self.dsp_peer.read_override(address, width, pc=reg(15))
            if value is not None:
                return value
        for peripheral in (self.power_gates, self.patch, self.afe, self.bfe):
            if peripheral is not None:
                value = peripheral.read_override(address, width)
                if value is not None:
                    return value
        sim_dma = getattr(self.machine, 'sim_dma', None)
        if sim_dma is not None and (0x80030500 <= address < 0x80030600 or address == 0x80030000):
            value = sim_dma.read_override(address, width, pc=reg(15), sp=reg(13))
            if value is not None:
                receipt = getattr(self.machine, 'sim_dma_status_receipt', None)
                if receipt is not None and address == 0x80030000:
                    receipt.observe_native_read(address, width, value, pc=reg(15), sp=reg(13))
                retired = getattr(self.machine, 'retired_sim_dma_status_receipt', None)
                if retired is not None and address == 0x80030000:
                    retired.observe_native_read(address, width, value, pc=reg(15), sp=reg(13))
                return value
        if self.dma is not None and 0x80030000 <= address < 0x80031000:
            value = self.dma.read_override(address, width)
            if value is not None:
                return value
        sim = getattr(self, 'sim_startup', None)
        if sim is not None and 0x80140000 <= address < 0x80141000:
            value = sim.read_override(address, width)
            if value is not None:
                return value
        if self.auxadc is not None and 0x80270000 <= address < 0x80270030:
            value = self.auxadc.read_override(address, width, pc=reg(15))
            if value is not None:
                return value
        if p.variant == UNLOCKED_VARIANT and p.startup_config and 0x80220000 <= address < 0x80221000:
            return self.machine.bsi.read(address, width)
        if p.variant == UNLOCKED_VARIANT and p.startup_config and 0x80250000 <= address < 0x80251000:
            return self.machine.apc.read(address, width)
        if p.variant == UNLOCKED_VARIANT and p.startup_config and 0x80240000 <= address < 0x80241000:
            return self.machine.afc.read(address, width)
        if p.variant == UNLOCKED_VARIANT and p.startup_config and 0x80230000 <= address < 0x80231000:
            return self.machine.bpi.read(address, width)
        if p.variant == UNLOCKED_VARIANT and p.timers and address in (
                0x80200000, 0x80200004, 0x80200008, 0x8020000C,
                0x80200010, 0x80200014, 0x80200018, 0x80200020, 0x80200024, 0x80200030, 0x80200034,
                0x80200154, 0x80200174, 0x80200180, 0x80200184, 0x80200188, 0x8020018C, 0x80200190):
            return self.machine.tdma_clock.read(address, width)
        if (p.variant == UNLOCKED_VARIANT and p.timers
                and address in (0x80200150, 0x8020016C, 0x80200400, 0x80200404)
                and getattr(getattr(self.machine, 'tdma_clock', None), 'timed_events', False)):
            return self.machine.tdma_clock.read(address, width)
        if self.startup is not None:
            value = self.startup.read_override(address, width)
            if value is not None:
                return value
        if (p.variant == UNLOCKED_VARIANT and p.clock_setup and address == 0x80000100
                and width == 2 and address in self.config):
            return self.config[address]  # PLLCON native configuration, never a lock/ready response.
        if (p.variant == UNLOCKED_VARIANT and p.clock_setup and address == 0x80000118
                and type(width) is int and width == 2 and address in self.config):
            value = self.config[address]
            if type(value) is not int or not 0 <= value <= 0xFFFF:
                raise Trap('Unsupported OT208 MCUCLK_CON: retained native configuration is invalid')
            return value  # Actual MCU-authored R/W selectors, not a clock-speed or lock acknowledgement.
        if (p.variant == UNLOCKED_VARIANT and p.memory_controller and self.remap_state == 3
                and address in (0x80010000, 0x80010008) and type(width) is int and width == 4
                and address in self.config):
            value = self.config[address]
            if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
                raise Trap('Unsupported OT208 EMI timing: retained native configuration is invalid')
            return value  # Native-authored timing control only; no memory transfer or physical-clock response.
        if p.variant == UNLOCKED_VARIANT and p.clock_setup and address == 0x80000114 and width == 2:
            # Native IRQ RMW uses this request shadow. Primary fields are WO:
            # this is virtual-board control state, never a physical status read.
            return self.config.get(address, 0)
        if p.variant == UNLOCKED_VARIANT and p.clock_setup and address == 0x8000011C and width == 2:
            return self.config.get(address, 0x33)  # Documented DSP selector fields reset to3 each.
        if (p.variant == UNLOCKED_VARIANT and p.advanced_startup and width == 2
                and address in UNLOCKED_TIMING_LATCHES):
            return self.config.get(address, 0)
        if p.security_engine and address in (0x801700C0, 0x801700C4, 0x801700C8, 0x801700CC, 0x801700D0):
            return self.machine.security.read(address, width)
        if p.timestamp and address == 0x80200230 and width == 4:
            clock = getattr(self.machine, 'device_clock', self.machine.instruction_clock)
            return (clock() // p.timestamp_divisor) & 0xFFFFFF
        if (p.rtc_calendar and 0x80210000 <= address < 0x80210100 and
                (p.boot_inputs or address not in (0x80210000, 0x80210050, 0x80210054, 0x8021005C))):
            return self.machine.rtc.read(address, width)
        if p.i2c_setup and address in (0x80070010, 0x80070048) and width == 2:
            return self.config.get(address, 0)
        if p.uarts and (0x80130000 <= address < 0x80131000 or 0x80180000 <= address < 0x80181000):
            return self.machine.read_uart(address, width)
        if p.keypad and 0x80110000 <= address < 0x80111000:
            self.machine.ensure_boot_power()
            return self.machine.keypad.read(address, width)
        if p.boot_inputs:
            if address == 0x8021005C and width == 2:
                return self.config.get(address, p.power_cause)
            if address in (0x80210000, 0x80210050, 0x80210054) and width == 2:
                return self.config.get(address, 0)  # Explicit cold RTC signature policy.
            if 0x80020100 <= address < 0x80020200:
                headset = self.machine.virtual_headset
                value = headset.read_override(address, width) if headset is not None else None
                if value is not None:
                    return value
                return self.machine.external_interrupts.read(address, width)
        if p.timers and 0x80100000 <= address < 0x80101000:
            value = self.machine.timers.read(address, width)
            self.machine.publish_timer_irq()
            return value
        if (p.advanced_startup and address in self.ADVANCED_SHADOWS
                and width in self.ADVANCED_SHADOWS[address][0]):
            return self.config.get(address, 0) & ((1 << (8 * width)) - 1)
        if p.lcd and (0x90000000 <= address < 0x90001000 or address in (0x90009000, 0x90009100)):
            return self.machine.lcd.read(address, width)
        if p.gpio and 0x80120000 <= address < 0x80121000:
            return self.machine.gpio.read(address, width)
        if p.downloads and self.machine.downloads.handles(address):
            return self.machine.downloads.read(address, width)
        if p.interrupts and 0x80020000 <= address < 0x80021000:
            return self.machine.interrupts.read(address, width)
        if p.seed_completion and width == 2:
            if address == 0x80200218:
                return self.config.get(address, 0)
            if address == 0x8020021C:
                return 2 if self.seed_state == 'ready' else 0
            if address in (0x80200224, 0x80200228) and self.seed_state == 'ready':
                return p.seed_low if address == 0x80200228 else p.seed_high
        if p.boot_registers and width == 2:
            identity = {0x80000000: p.software_revision, 0x80000008: p.hardware_code,
                        0x8000F010: p.boot_flags, 0x8000F018: p.feature_flags,
                        0x80040018: self.config.get(address, p.reset_reason),
                        0x80000010: 0}
            if address in identity:
                return identity[address]
        if p.boot_registers and address in self.SHADOWS and width in self.SHADOWS[address][0]:
            return self.config.get(address, 0) & ((1 << (8 * width)) - 1)
        if self.machine.profile.remap and address == 0x80010040 and width == 4:
            return self.remap_state
        if (p.memory_controller and self.remap_state == 3 and address == 0x80010050
                and width == 4 and address in self.config):
            return self.config[address]  # Native copied flash-helper read/modify/write.
        raise Trap(f'Unknown essential MMIO read: {address:#010x}, width={width}, '
                   f'pc={reg(15):#010x}')

    def write(self, address, width, value):
        event = self.access(address, width, 'write', value)
        self.last_poll, self.poll_count = None, 0
        if (address == 0x80010050 and type(width) is int and width == 4
                and self.machine.profile.memory_controller and self.remap_state == 3
                and self._copied_flash_emi_access(event['pc'], write=True)):
            self.config[address] = value
            return
        # No guest instruction or model CPU-register write occurs during
        # one MMIO dispatch. Keep observations local to this call.
        registers = {}
        def reg(index):
            if index not in registers:
                registers[index] = self.machine.cpu.reg(index)
            return registers[index]
        if type(address) is int and type(width) is int:
            sites = _RUNTIME_WRITE_SITES.get((address, width))
            if (sites and event['pc'] in sites and self._can_route_runtime_write()
                    and reg(15) == event['pc']):
                return self._write_device(address, width, value, reg)
        pending_control = getattr(self.machine, '_active_opaque_control', None)
        if isinstance(pending_control, OpaqueVoiceBiasReassert):
            pending_control.write_override(address, width, value, pc=reg(15), sp=reg(13))
            return
        irq_spill = getattr(self.machine, 'fm_irq_spill', None)
        suspended_fm = (irq_spill is not None and irq_spill.irq_active
            and pending_control is self.machine.virtual_fm_no_ack
            and irq_spill.preflight_device_write(address, width, value, pc=reg(15), sp=reg(13)))
        if (pending_control is not None and pending_control.sequence_pending
                and not suspended_fm
                and pending_control in (getattr(self.machine, 'virtual_sim_no_atr', None),
                                        getattr(self.machine, 'virtual_sim_card', None),
                                        getattr(self.machine, 'opaque_sim_t0_diagnostics', None),
                                        getattr(self.machine, 'opaque_sim_diagnostics', None),
                                        getattr(self.machine, 'opaque_sim_deactivation_probe', None),
                                        getattr(self.machine, 'opaque_sim_retry_status', None),
                                        getattr(self.machine, 'opaque_retired_sim_dma_irq_fence', None),
                                        getattr(self.machine, 'opaque_retired_sim_dma_fence', None),
                                        getattr(self.machine, 'opaque_completed_sim_dma_fence', None),
                                        getattr(self.machine, 'opaque_completed_sim_dma_irq_fence', None),
                                        getattr(self.machine, 'opaque_published_sim_dma_irq_fence', None),
                                        getattr(self.machine, 'opaque_pending_sim_dma_irq_fence', None),
                                        getattr(self.machine, 'opaque_shutdown_sim_off_probe', None),
                                        getattr(self.machine, 'virtual_sim_initial_retries', None),
                                        getattr(self.machine, 'virtual_fm_no_ack', None),
                                        getattr(self.machine, 'virtual_fm_id_no_ack', None),
                                        getattr(self.machine, 'opaque_dsp_bit0_control', None),
                                        getattr(self.machine, 'opaque_voice_limiter_bit0', None),
                                        getattr(self.machine, 'opaque_dsp_bit0_clear', None),
                                        getattr(self.machine, 'opaque_shutdown_analog_power', None),
                                        getattr(self.machine, 'opaque_shutdown_analog_low2', None),
                                        getattr(self.machine, 'opaque_afe_final_shutdown_clear', None),
                                        getattr(self.machine, 'opaque_audio_off_control', None),
                                        getattr(self.machine, 'opaque_second_audio_off_control', None),
                                        getattr(self.machine, 'opaque_third_audio_off_control', None),
                                        getattr(self.machine, 'opaque_audio_off_cycle', None),
                                        getattr(self.machine, 'opaque_shutdown_audio_off_cycle', None),
                                        getattr(self.machine, 'analog_shutdown_epoch', None),
                                        getattr(self.machine, 'native_audio_programming_epoch', None),
                                        getattr(self.machine, 'analog_shutdown_output_cycle', None),
                                        getattr(self.machine, 'native_audio_programming_cycle', None),
                                        getattr(self.machine, 'opaque_analog_audio_power_read', None),
                                        getattr(self.machine, 'opaque_second_analog_audio_power_read', None),
                                        getattr(self.machine, 'opaque_voice_analog_nonzero_read', None),
                                        getattr(self.machine, 'opaque_voice_dac_shutdown', None),
                                        getattr(self.machine, 'opaque_vapdn_route_update', None),
                        getattr(self.machine, 'opaque_voice_afe_off_clear', None),
                        getattr(self.machine, 'f1_exit_clear', None),
                                        getattr(self.machine, 'opaque_analog_audio_power_low2_clear', None),
                                        getattr(self.machine, 'opaque_second_analog_audio_power_low2_clear', None),
                                        getattr(self.machine, 'opaque_afe_audio_operation_reassert', None),
                                        getattr(self.machine, 'opaque_afe_shutdown_clear', None),
                                        getattr(self.machine, 'opaque_third_afe_audio_operation_reassert', None),
                                        getattr(self.machine, 'virtual_sim_deactivation', None))
                and pending_control.write_override(address, width, value,
                    pc=reg(15), sp=reg(13))):
            return  # Preflight pending SIM sequences before another owner can mutate state.
        keytone_epoch = getattr(self.machine, 'virtual_keytone_epoch', None)
        final_zero=getattr(self.machine,'analog_shutdown_final_zero',None)
        if final_zero is not None and final_zero.write_override(address,width,value,pc=reg(15),sp=reg(13)):
            self.machine.trace('boot','native_resource99_final_zero',**final_zero.snapshot())
            return
        epoch_request = (keytone_epoch is not None and keytone_epoch.preflight_native_request(
            address, width, value, pc=reg(15), sp=reg(13)))
        if address == 0x5800041C:
            from .wt_early_sos_stop import early_keytone
            epoch_request = epoch_request or early_keytone(
                self.machine, 'pre', address=address, width=width, value=value, pc=reg(15))
        shutdown_stop=getattr(self.machine,'virtual_shutdown_wt_stop',None)
        shutdown_control=False
        if shutdown_stop is not None:
            shutdown_control=shutdown_stop.preflight_native_control_output(address,width,value,pc=reg(15),sp=reg(13))
            if shutdown_stop.write_override(address,width,value,pc=reg(15),sp=reg(13)):
                return
        shutdown_start = getattr(self.machine, 'virtual_shutdown_audio_start', None)
        epoch_request = epoch_request or (shutdown_start is not None and shutdown_start.preflight_native_request(
            address, width, value, pc=reg(15), sp=reg(13)))
        shutdown_program = getattr(self.machine, 'shutdown_audio_programming', None)
        if (shutdown_program is not None and shutdown_program.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            return
        if address == 0x80500200:
            power = self.machine.keytone_power_output_epoch
            if power is not None and power.write_idle_playback_gain(address, width, value, pc=reg(15), sp=reg(13)):
                return
        programming_epoch = getattr(self.machine, 'native_audio_programming_epoch', None)
        if (programming_epoch is not None and programming_epoch.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            return
        stop_cycle = getattr(self.machine, 'virtual_wt_stop_cycle', None)
        voice_nonzero = getattr(self.machine, 'opaque_voice_analog_nonzero_read', None)
        if (address == 0x80320004 and voice_nonzero is not None and self.sherif is not None
                and voice_nonzero.early_sos_notification(self.sherif, address, width, value, pc=reg(15), sp=reg(13))):
            return
        fresh_control_output = shutdown_control
        if stop_cycle is not None and not epoch_request and not shutdown_control:
            fresh_control_output = stop_cycle.preflight_native_control_output(
                address, width, value, pc=reg(15), sp=reg(13))
            if stop_cycle.write_override(address, width, value, pc=reg(15), sp=reg(13)):
                self.machine.trace('boot', 'native_wt_stop_cycle_output', **stop_cycle.snapshot())
                return
        keytone_cycle = getattr(self.machine, 'virtual_keytone_cycle', None)
        keytone_cycle_request = (keytone_cycle is not None and keytone_cycle.preflight_native_request(
            address, width, value, pc=reg(15), sp=reg(13)))
        programming = getattr(self.machine, 'native_audio_programming_cycle', None)
        if (programming is not None and programming.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_audio_programming_output', **programming.snapshot())
            return
        shutdown_zero = getattr(self.machine, 'analog_shutdown_queued_zero', None)
        shutdown_ff = getattr(self.machine,'analog_shutdown_audio_ff',None)
        if shutdown_ff is not None and shutdown_ff.write_override(address,width,value,pc=reg(15),sp=reg(13)):
            self.machine.trace('boot','native_feeling_off_queued_ff',**shutdown_ff.trace_snapshot())
            return
        if (address == 0x80500208 and value == 0
                and getattr(self.machine, 'f1_exit_zero', None) is not None
                and self.machine.is_f1_exit_stop()):
            zero = self.machine.f1_exit_zero
            if zero.write_override(address, width, value, pc=reg(15), sp=reg(13)):
                self.machine.trace('boot', 'native_f1_exit_queued_zero', **zero.snapshot())
                return
        if shutdown_zero is not None and shutdown_zero.write_override(address,width,value,pc=reg(15),sp=reg(13)):
            self.machine.trace('boot','native_shutdown_queued_zero_output',**shutdown_zero.trace_snapshot())
            return
        voice_route = self.machine.voice_dac_route_requests
        if (voice_route is not None and address in (0x8050010C, 0x80500208)
                and voice_route.write_override(address, width, value, pc=reg(15), sp=reg(13))):
            second = self.machine.virtual_second_wt_stop_service
            if address == 0x80500208 and second is not None and second.observe_published_voice_on():
                self.machine.request_deadline_reschedule()
            self.machine.trace('boot', 'native_voice_dac_route_request', **voice_route.snapshot())
            return
        headset_ff = self.machine.headset_route_analog_ff_request
        if (headset_ff is not None and address == 0x80500208
                and headset_ff.claims_pending_native_output(address, width, value, pc=reg(15), sp=reg(13))):
            if not headset_ff.write_override(address, width, value, pc=reg(15), sp=reg(13)):
                raise Trap('Pending native headset output lost its owning decoder')
            self.machine.trace('boot', 'native_headset_route_analog_ff_request', **headset_ff.snapshot())
            return
        vapdn_update = self.machine.opaque_vapdn_route_update
        if (vapdn_update is not None and address == 0x8050010C
                and vapdn_update.claims_pending_native_output(address, width, value, pc=reg(15), sp=reg(13))):
            if not vapdn_update.write_override(address, width, value, pc=reg(15), sp=reg(13)):
                raise Trap('Pending native VAPDN output lost its owning decoder')
            self.config[address] = value
            self.machine.trace('boot', 'native_vapdn_queued_output', **vapdn_update.snapshot())
            return
        power_epoch = getattr(self.machine, 'keytone_power_output_epoch', None)
        if (power_epoch is not None and power_epoch.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            return
        power_cycle = getattr(self.machine, 'keytone_power_output_cycle', None)
        if (power_cycle is not None and power_cycle.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_keytone_power_output_cycle', **power_cycle.snapshot())
            return
        headset_ff = self.machine.headset_route_analog_ff_request
        if (headset_ff is not None and address == 0x80500208
                and headset_ff.write_override(address, width, value, pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_headset_route_analog_ff_request', **headset_ff.snapshot())
            return
        second_keytone = getattr(self.machine, 'virtual_second_keytone_start', None)
        second_keytone_request = (second_keytone is not None and second_keytone.preflight_native_request(
            address, width, value, pc=reg(15), sp=reg(13)))
        third_stop = getattr(self.machine, 'virtual_third_wt_stop_service', None)
        third_control_output = False
        if third_stop is not None and not keytone_cycle_request and not fresh_control_output and not epoch_request:
            third_control_output = third_stop.preflight_native_control_output(
                address, width, value, pc=reg(15), sp=reg(13))
            if third_stop.write_override(address, width, value, pc=reg(15), sp=reg(13)):
                self.machine.trace('boot', 'native_third_wt_stop_output', **third_stop.snapshot())
                return
        third_vbi = getattr(self.machine, 'vbi_third_audio_notification', None)
        if (third_vbi is not None and third_vbi.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_third_vbi_audio_notification', **third_vbi.snapshot())
            return
        second_stop = getattr(self.machine, 'virtual_second_wt_stop_service', None)
        second_control_output = False
        if (second_stop is not None and not second_keytone_request and not third_control_output
                and not keytone_cycle_request and not fresh_control_output and not epoch_request):
            second_control_output = second_stop.preflight_native_control_output(
                address, width, value, pc=reg(15), sp=reg(13))
            if second_stop.write_override(address, width, value, pc=reg(15), sp=reg(13)):
                self.machine.trace('boot', 'native_second_wt_stop_output', **second_stop.snapshot())
                return
        second_vbi = getattr(self.machine, 'vbi_second_audio_notification', None)
        if (second_vbi is not None and second_vbi.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_second_vbi_audio_notification', **second_vbi.trace_snapshot())
            return
        second_keytone_ff = getattr(self.machine, 'analog_second_keytone_queued_ff', None)
        if (second_keytone_ff is not None and second_keytone_ff.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_second_keytone_queued_ff', **second_keytone_ff.snapshot())
            return
        second_keytone_zero = getattr(self.machine, 'analog_second_keytone_queued_zero', None)
        if (second_keytone_zero is not None and second_keytone_zero.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_second_keytone_queued_zero', **second_keytone_zero.snapshot())
            return
        pending_restart = getattr(self.machine, 'analog_pending_ff_restart_request', None)
        if (pending_restart is not None and pending_restart.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_pending_ff_restart_request', **pending_restart.snapshot())
            return
        analog_ff = getattr(self.machine, 'analog_third_queued_ff_request', None)
        if (analog_ff is not None and analog_ff.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_third_queued_analog_ff_request', **analog_ff.snapshot())
            return
        analog_zero = getattr(self.machine, 'analog_queued_zero_request', None)
        if (analog_zero is not None and analog_zero.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_queued_analog_zero_request', **analog_zero.snapshot())
            return
        keytone = getattr(self.machine, 'virtual_keytone_start', None)
        keytone_request = (keytone is not None and keytone.preflight_native_request(
            address, width, value, pc=reg(15), sp=reg(13)))
        wt_stop = getattr(self.machine, 'virtual_wt_stop_service', None)
        if (not keytone_request and not second_keytone_request and not second_control_output
                and not third_control_output
                and not keytone_cycle_request and not fresh_control_output and not epoch_request
                and wt_stop is not None and wt_stop.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_first_wt_stop_output', **wt_stop.snapshot())
            return
        runtime_epoch = getattr(self.machine, 'dsp_runtime_request_epoch', None)
        if (runtime_epoch is not None and runtime_epoch.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_replacement_dsp_request', **runtime_epoch.trace_snapshot())
            return
        runtime = getattr(self.machine, 'dsp_runtime_request', None)
        if (runtime is not None and runtime.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_dsp_runtime_request', **runtime.trace_snapshot())
            return
        if (self.slow_clock is not None and address in SLOW_CLOCK_PORTS
                and self.slow_clock.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            return
        card = getattr(self.machine, 'virtual_sim_card', None)
        if card is not None and type(address) is int and 0x80140000 <= address < 0x80141000:
            before = card.next_deadline()
            if card.write_override(address, width, value, pc=reg(15), sp=reg(13)):
                if card.sequence_pending and getattr(self.machine, '_active_opaque_control', None) is not card:
                    self.machine.arm_opaque_control_sequence(card)
                if card.next_deadline() != before:
                    self.machine.request_deadline_reschedule()
                return
        for control in (getattr(self.machine, 'opaque_debug_control', None),
                        getattr(self.machine, 'opaque_audio_control', None),
                        getattr(self.machine, 'opaque_afe_coefficients', None),
                        getattr(self.machine, 'opaque_afe_vlb', None),
                        getattr(self.machine, 'opaque_afe_vlb_set', None),
                        getattr(self.machine, 'opaque_bfe_backup', None),
                        getattr(self.machine, 'opaque_bfe_setup', None),
                        getattr(self.machine, 'opaque_dsp_debug_cache', None),
                        getattr(self.machine, 'opaque_dsp_debug_discard', None),
                        getattr(self.machine, 'opaque_dsp_masked_echo', None),
                        getattr(self.machine, 'opaque_dsp_bit0_control', None),
                        getattr(self.machine, 'opaque_dsp_bit0_clear', None),
                        getattr(self.machine, 'opaque_shutdown_analog_power', None),
                        getattr(self.machine, 'opaque_shutdown_analog_low2', None),
                        getattr(self.machine, 'opaque_afe_final_shutdown_clear', None),
                        getattr(self.machine, 'opaque_audio_off_control', None),
                        getattr(self.machine, 'opaque_second_audio_off_control', None),
                        getattr(self.machine, 'opaque_third_audio_off_control', None),
                        getattr(self.machine, 'opaque_audio_off_cycle', None),
                        getattr(self.machine, 'opaque_voice_limiter_bit0', None),
                        getattr(self.machine, 'opaque_shutdown_audio_off_cycle', None),
                        getattr(self.machine, 'analog_shutdown_epoch', None),
                        getattr(self.machine, 'native_audio_programming_epoch', None),
                        getattr(self.machine, 'analog_shutdown_output_cycle', None),
                        getattr(self.machine, 'native_audio_programming_cycle', None),
                        getattr(self.machine, 'opaque_analog_audio_power_read', None),
                        getattr(self.machine, 'opaque_second_analog_audio_power_read', None),
                        getattr(self.machine, 'opaque_voice_analog_nonzero_read', None),
                        getattr(self.machine, 'opaque_voice_dac_shutdown', None),
                        getattr(self.machine, 'opaque_vapdn_route_update', None),
                        getattr(self.machine, 'opaque_voice_afe_off_clear', None),
                        getattr(self.machine, 'f1_exit_clear', None),
                        getattr(self.machine, 'opaque_analog_audio_power_low2_clear', None),
                        getattr(self.machine, 'opaque_second_analog_audio_power_low2_clear', None),
                        getattr(self.machine, 'opaque_afe_audio_operation_reassert', None),
                        getattr(self.machine, 'opaque_third_afe_audio_operation_reassert', None),
                        getattr(self.machine, 'opaque_retired_sim_dma_irq_fence', None),
                        getattr(self.machine, 'opaque_retired_sim_dma_fence', None),
                        getattr(self.machine, 'opaque_published_sim_dma_irq_fence', None),
                        getattr(self.machine, 'opaque_pending_sim_dma_irq_fence', None),
                        getattr(self.machine, 'opaque_completed_sim_dma_irq_fence', None),
                        getattr(self.machine, 'opaque_idle_emi_recovery', None),
                        getattr(self.machine, 'opaque_completed_sim_dma_fence', None),
                        getattr(self.machine, 'opaque_idle_emi_fence', None),
                        getattr(self.machine, 'opaque_sim_status', None),
                        getattr(self.machine, 'opaque_sim_status_second', None),
                        getattr(self.machine, 'opaque_sim_retry_status', None),
                        getattr(self.machine, 'opaque_sim_control', None),
                        getattr(self.machine, 'opaque_shutdown_sim_off_probe', None),
                        getattr(self.machine, 'virtual_sim_initial_retries', None),
                        getattr(self.machine, 'virtual_fm_id_no_ack', None),
                        getattr(self.machine, 'virtual_fm_no_ack', None),
                        getattr(self.machine, 'opaque_sim_diagnostics', None),
                        getattr(self.machine, 'opaque_sim_deactivation_probe', None),
                        getattr(self.machine, 'virtual_sim_deactivation', None),
                        getattr(self.machine, 'virtual_sim_no_atr', None),
                        getattr(self.machine, 'dsp_calibration', None),
                        getattr(self.machine, 'opaque_frame_marker', None)):
            if suspended_fm and control is self.machine.virtual_fm_no_ack:
                continue  # Its exact IRQ preflight passed; ordinary device owners still decide.
            if (control is not None and control.write_override(address, width, value,
                    pc=reg(15), sp=reg(13))):
                if (control.sequence_pending
                        and getattr(self.machine, '_active_opaque_control', None) is not control):
                    self.machine.arm_opaque_control_sequence(control)
                return
        voice_nonzero = getattr(self.machine, 'opaque_voice_analog_nonzero_read', None)
        if (voice_nonzero is not None and 0x681073B4 <= address < 0x681073D4
                and voice_nonzero.early_sos_fir(address, width, value, pc=reg(15), sp=reg(13))):
            return
        third_copy = getattr(self.machine, 'dsp_third_upsample_fir_copy', None)
        if (third_copy is not None and third_copy.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_third_upsample_fir_copy', **third_copy.snapshot())
            return
        second_copy = getattr(self.machine, 'dsp_second_upsample_fir_copy', None)
        if (second_copy is not None and second_copy.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_second_upsample_fir_copy', **second_copy.trace_snapshot())
            return
        upsample = getattr(self.machine, 'dsp_upsample_fir_copy', None)
        if (upsample is not None and upsample.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_upsample_fir_copy', **upsample.trace_snapshot())
            return
        third_med = getattr(self.machine, 'afe_third_med_configuration_cycle', None)
        if (voice_nonzero is not None and address == 0x80400024 and voice_nonzero.early_sos_configuration(
                self.afe.backing, address, width, value, pc=reg(15), sp=reg(13))):
            return
        if (third_med is not None and third_med.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_third_med_configuration_write', **third_med.snapshot())
            return
        med_cycle = getattr(self.machine, 'afe_med_configuration_cycle', None)
        if (med_cycle is not None and med_cycle.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_afe_med_configuration_write', **med_cycle.trace_snapshot())
            return
        audio_start = getattr(self.machine, 'afe_pending_audio_start', None)
        if (audio_start is not None and audio_start.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_afe_pending_start_request', **audio_start.trace_snapshot())
            return
        voice = self.machine.voice_afe_requests
        if (voice is not None and address == 0x80400000
                and voice.write_override(address, width, value, pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_voice_afe_request', **voice.snapshot())
            return
        bias = self.machine.voice_analog_bias_request
        if (bias is not None and address == 0x8050010C
                and bias.write_override(address, width, value, pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_voice_analog_bias_request', **bias.snapshot())
            return
        vbi = getattr(self.machine, 'vbi_pending_audio_notification', None)
        if (vbi is not None and vbi.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_vbi_pending_audio_notification', **vbi.trace_snapshot())
            return
        analog_power = getattr(self.machine, 'analog_audio_power_request', None)
        if (analog_power is not None and analog_power.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_analog_audio_power_request', **analog_power.trace_snapshot())
            return
        if (self.dsp_configuration is not None
                and reg(15) in (0x40002B7E, 0x40002B80, 0x40002B94, 0x40002B98)
                and self.dsp_configuration.runtime_zero_mode_preflight(address, width, value,
                    pc=reg(15), sp=reg(13))):
            return
        sim_dma = getattr(self.machine, 'sim_dma', None)
        if (sim_dma is not None and 0x80030500 <= address < 0x80030600
                and sim_dma.write_override(address, width, value, pc=reg(15), sp=reg(13))):
            self.machine.trace('boot', 'native_sim_dma_configuration', **sim_dma.trace_snapshot())
            self.machine.request_deadline_reschedule()
            return
        if (self.dma is not None and 0x80030000 <= address < 0x80031000
                and self.dma.write_override(address, width, value)):
            return
        sim = getattr(self, 'sim_startup', None)
        if (sim is not None and 0x80140000 <= address < 0x80141000
                and sim.write_override(address, width, value, pc=reg(15))):
            return
        return self._write_device(address, width, value, reg)

    def _write_device(self, address, width, value, reg):
        if (self.sherif is not None and self.sherif.write_override(address, width, value,
                pc=reg(15))):
            voice_nonzero = getattr(self.machine, 'opaque_voice_analog_nonzero_read', None)
            receipt = getattr(voice_nonzero, '_receipt', None)
            if receipt is not None and 'early_keytone' in receipt:
                from .wt_early_sos_stop import early_keytone
                early_keytone(self.machine, 'store', address=address, width=width, value=value, pc=reg(15))
            programming = getattr(self.machine, 'native_audio_programming_cycle', None)
            if programming is not None:
                programming.observe_native_request(address, width, value, pc=reg(15), sp=reg(13))
            playback_ack = getattr(self.machine, 'virtual_initial_playback_ack', None)
            if (playback_ack is not None and playback_ack.observe_native_request(address, width, value,
                    pc=reg(15), sp=reg(13))):
                self.machine.trace('boot', 'native_initial_playback_ack_request', **playback_ack.snapshot())
            keytone = getattr(self.machine, 'virtual_keytone_start', None)
            if (keytone is not None and keytone.observe_native_request(address, width, value,
                    pc=reg(15), sp=reg(13))):
                self.machine.trace('boot', 'native_keytone_start_request', **keytone.snapshot())
            second_keytone = getattr(self.machine, 'virtual_second_keytone_start', None)
            if (second_keytone is not None and second_keytone.observe_native_request(address, width, value,
                    pc=reg(15), sp=reg(13))):
                self.machine.trace('boot', 'native_second_keytone_start_request', **second_keytone.snapshot())
            keytone_cycle = getattr(self.machine, 'virtual_keytone_cycle', None)
            if (keytone_cycle is not None and keytone_cycle.observe_native_request(address, width, value,
                    pc=reg(15), sp=reg(13))):
                self.machine.trace('boot', 'native_keytone_cycle_request', **keytone_cycle.snapshot())
            # The current request validates every retained predecessor at this
            # same accepted-write cursor. Publish the older observers first.
            runtime_epochs = getattr(self.machine, 'audio_runtime_epochs', None)
            if runtime_epochs is not None:
                runtime_epochs.observe_sherif_write(address, width, value, pc=reg(15), sp=reg(13))
            shutdown_program = getattr(self.machine, 'shutdown_audio_programming', None)
            if shutdown_program is not None:
                shutdown_program.observe_native_request(address, width, value, pc=reg(15), sp=reg(13))
            shutdown_start = getattr(self.machine, 'virtual_shutdown_audio_start', None)
            if shutdown_start is not None:
                shutdown_start.observe_native_request(address, width, value, pc=reg(15), sp=reg(13))
            marker_input = getattr(self.machine, 'virtual_frame_marker', None)
            if (marker_input is not None and marker_input.observe_native_request(address, width, value,
                    pc=reg(15), sp=reg(13))):
                self.machine.trace('boot', 'native_frame_marker_request', **marker_input.snapshot())
            return
        for bridge in (getattr(self, 'dsp_runtime_audio_copy', None), self.dsp_bridge):
            if (bridge is not None and bridge.write_override(address, width, value,
                    pc=reg(15), sp=reg(13),
                    r0=reg(0), r1=reg(1), r2=reg(2),
                    r3=reg(3))):
                return
        if (self.analog_revision is not None and self.analog_revision.write_override(address, width, value,
                pc=reg(15))):
            return
        if (self.dsp_configuration is not None and self.dsp_configuration.write_override(address, width, value,
                pc=reg(15), r1=reg(1), sp=reg(13))):
            return
        if (self.dsp_audio_configuration is not None and self.dsp_audio_configuration.write_override(
                address, width, value, pc=reg(15), sp=reg(13),
                r2=reg(2), r3=reg(3))):
            return
        if (self.dsp_peer is not None and self.dsp_peer.write_override(address, width, value,
                pc=reg(15), sp=reg(13))):
            return
        commanded_off = getattr(self.machine, 'virtual_commanded_off', None)
        final_off=getattr(self.machine,'virtual_shutdown_final_off',None)
        if final_off is not None:
            final_off.preflight_native_power_output(address,width,value,pc=reg(15),sp=reg(13))
        if commanded_off is not None:
            commanded_off.preflight_native_power_output(address, width, value, pc=reg(15), sp=reg(13))
        if self.power_gates is not None and self.power_gates.write_override(
                address, width, value, pc=reg(15)):
            if address >= 0x80000310:
                self.config[address] = value  # Retain command history separately from canonical state.
            if self.machine.profile.seed_completion and address == 0x80000328 and value == 1:
                self.seed_state = 'enabled'
            if commanded_off is not None:
                commanded_off.observe_native_power_output(address, width, value, pc=reg(15), sp=reg(13))
            if final_off is not None:
                final_off.observe_native_power_output(address,width,value,pc=reg(15),sp=reg(13))
            return
        for peripheral in (self.patch, self.afe, self.bfe):
            if peripheral is not None and peripheral.write_override(address, width, value):
                return
        if (self.auxadc is not None and 0x80270000 <= address < 0x80270030
                and self.auxadc.write_override(address, width, value, pc=reg(15))):
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.startup_config
                and 0x80220000 <= address < 0x80221000):
            self.machine.bsi.write(address, width, value)
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.startup_config
                and 0x80250000 <= address < 0x80251000):
            self.machine.apc.write(address, width, value)
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.startup_config
                and 0x80240000 <= address < 0x80241000):
            self.machine.afc.write(address, width, value)
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.startup_config
                and 0x80230000 <= address < 0x80231000):
            self.machine.bpi.write(address, width, value)
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.timers
                and address - 0x80200000 in OFFCHIP_POSITION_OFFSETS | PASSIVE_BDL_POSITION_OFFSETS):
            self.machine.tdma_clock.write(address, width, value)
            self.reschedule_timing()
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.timers
                and address in (0x80200000, 0x80200004, 0x80200008, 0x8020000C,
                                0x80200010, 0x80200014, 0x80200018, 0x80200020, 0x80200024, 0x80200030, 0x80200034,
                                0x80200154, 0x80200174, 0x80200180, 0x80200184, 0x80200188, 0x8020018C, 0x80200190)):
            self.machine.tdma_clock.write(address, width, value)
            self.reschedule_timing()
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.timers
                and address in (0x80200150, 0x8020016C, 0x80200400, 0x80200404)
                and getattr(getattr(self.machine, 'tdma_clock', None), 'timed_events', False)):
            self.machine.tdma_clock.write(address, width, value)
            self.reschedule_timing()
            return
        if (self.startup is not None and not (address == 0x80000700 and width == 2)
                and self.startup.write_override(address, width, value)):
            return
        sleep = getattr(self.machine, 'idle_sleep', None)
        if sleep is not None and address == 0x80000114 and sleep.write_override(
                address, width, value, pc=reg(15), sp=reg(13)):
            self.config[address] = value
            self.machine.sleep_gate.arm()
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.clock_setup
                and address == 0x80000114 and width == 2 and value == 0):
            self.config[address] = 0
            return  # Native IRQ clears its MCU/AHB request bits after wake.
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.clock_setup
                and address == 0x8000011C and width == 2 and not value & ~0x77):
            self.config[address] = value
            return
        if (self.machine.profile.advanced_startup and address == 0x80000314
                and width == 2 and value == 0):
            return  # PDN_SET1 is W1S; native UART channel2 writes no selected bit.
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.advanced_startup
                and width == 2 and address in UNLOCKED_TIMING_LATCHES):
            if value != 0:
                raise Trap(f'Unlocked TDMA event enable is unsupported: {address:#010x}, value={value:#x}')
            self.config[address] = value
            return
        if (self.machine.profile.variant == UNLOCKED_VARIANT and self.machine.profile.advanced_startup
                and width == 2 and (address, value) in ((0x80000318, 0x76C), (0x80000328, 0x11),
                                                       (0x80000318, 0x440), (0x80000328, 0x33D))):
            # Native 0x080EBE88 uses the supplied mode1 and mode0 table pairs.
            # These are power-down SET2/CLEAR2 commands, not completion status.
            self.config[address] = value
            return
        if self.machine.profile.security_engine and address in (0x801700C0, 0x801700C4, 0x801700C8, 0x801700CC, 0x801700D0):
            self.machine.security.write(address, width, value)
            return
        if (self.machine.profile.rtc_calendar and 0x80210000 <= address < 0x80210100 and
                (self.machine.profile.boot_inputs or address not in (0x80210000, 0x80210050, 0x80210054, 0x8021005C))):
            lifecycle = getattr(self.machine, 'native_shutdown_lifecycle', None)
            observed = lifecycle is not None and lifecycle.preflight_rtc_write(
                address, width, value, pc=reg(15), sp=reg(13))
            self.machine.rtc.write(address, width, value)
            if observed:
                lifecycle.observe_rtc_write(address, width, value, pc=reg(15), sp=reg(13))
            return
        if self.machine.profile.i2c_setup and address in (0x80070010, 0x80070048) and width == 2:
            self.config[address] = value
            return
        if self.machine.profile.uarts and (0x80130000 <= address < 0x80131000 or 0x80180000 <= address < 0x80181000):
            self.machine.write_uart(address, width, value)
            return
        if self.machine.profile.keypad and 0x80110000 <= address < 0x80111000:
            self.machine.keypad.write(address, width, value)
            return
        if self.machine.profile.boot_inputs and width == 2 and address in (0x80210050, 0x80210054, 0x8021005C):
            self.config[address] = value
            return
        if self.machine.profile.boot_inputs and 0x80020100 <= address < 0x80020200:
            self.machine.external_interrupts.write(address, width, value)
            if self.machine.virtual_headset is not None:
                self.machine.virtual_headset.observe_eint_write(address, width, value, pc=reg(15))
            return
        if self.machine.profile.timers and 0x80100000 <= address < 0x80101000:
            self.machine.timers.write(address, width, value)
            self.machine.publish_timer_irq()
            self.reschedule_timing()
            return
        if self.machine.profile.advanced_startup and width == 2:
            if ((address in self.ADVANCED_SHADOWS and (address != 0x80500818 or
                    self.machine.profile.board_init or address in self.config))
                    or value in self.ADVANCED_WRITES.get(address, ())):
                self.config[address] = value
                return
            if address == 0x80040018 and value == 0xFFA:
                self.config[address] = value
                return
        if self.machine.profile.lcd and (0x90000000 <= address < 0x90001000 or address in (0x90009000, 0x90009100)):
            self.machine.lcd.write(address, width, value)
            return
        if self.machine.profile.gpio and 0x80120000 <= address < 0x80121000:
            self.machine.gpio.write(address, width, value)
            return
        if self.machine.profile.downloads and self.machine.downloads.handles(address):
            self.machine.downloads.write(address, width, value)
            return
        if self.machine.profile.startup_config:
            policy = self.INIT_WRITES.get(address)
            if policy and width == policy[0] and (policy[1] is None or value in policy[1]):
                self.config[address] = value
                return
            if address == 0x80000328 and width == 2 and value == 0x800 and self.seed_state == 'ready':
                self.config[address] = value
                return  # A later native gate operation, not a new conversion.
        if self.machine.profile.interrupts and 0x80020000 <= address < 0x80021000:
            self.machine.interrupts.write(address, width, value)
            self.reschedule_timing()
            return
        if self.machine.profile.board_init and address == 0x80500818 and width == 2 and value == 0x51:
            self.config[address] = value
            return
        if self.machine.profile.seed_completion and width == 2:
            if address == 0x80000328 and value == 1:
                self.seed_state = 'enabled'
                self.config[address] = value
                return
            if address == 0x80200220 and value == 0 and self.seed_state == 'enabled':
                self.seed_state = 'configured'
                self.config[address] = value
                return
            if address == 0x80200218 and value & 1 and self.seed_state in ('configured', 'ready'):
                self.seed_state = 'ready'
                self.conversions += 1
                self.config[address] = value
                self.machine.trace('timer', 'synthetic_seed_completion',
                    policy='deterministic result on native trigger; physical peripheral UNKNOWN',
                    low=self.machine.profile.seed_low, high=self.machine.profile.seed_high)
                return
        if (self.machine.profile.clock_setup and width == 2 and
                address in (0x80000320, 0x80000100, 0x80000110, 0x80000118, 0x80000700)):
            self.config[address] = ((self.config.get(address, 0) & 0xFFFF0000) | value
                                    if address == 0x80000700 else value)
            return
        if (self.machine.profile.memory_controller and self.remap_state == 3 and width == 4
                and address in (0x80010000, 0x80010008, 0x80010044, 0x80010050, 0x80010078)):
            self.config[address] = value
            return
        if self.machine.profile.boot_registers and address == 0x80040008 and width in (2, 4) and value == 0x1971:
            self.config[address] = value
            return
        if (self.machine.profile.boot_registers and address in self.SHADOWS
                and width in self.SHADOWS[address][1]):
            self.config[address] = value
            return
        if self.machine.profile.remap:
            if address in (0x80010000, 0x80010008) and width == 4 and value == 0x44004404:
                self.config[address] = value
                return
            if address == 0x80010040 and width == 2:
                if value == 2 and self.remap_state == 0 and all(
                        self.config.get(a) == 0x44004404 for a in (0x80010000, 0x80010008)):
                    self.machine.queue_remap('begin')
                    self.remap_state = 2
                    return
                if value == 3 and self.remap_state == 2:
                    self.machine.queue_remap('finish')
                    self.remap_state = 3
                    return
        raise Trap(f'Unknown essential MMIO write: {address:#010x}, width={width}, '
                   f'value={value:#x}, pc={reg(15):#010x}')


class OT208Machine(CoreMachine):
    model_id = 'alcatel-ot208'
    def __init__(self, firmware, profile=None, *, trace=None, stop_at=None):
        self.profile = profile or OT208Profile()
        self.opaque_dsp_word = None
        self.opaque_debug_control = None
        self.opaque_audio_control = None
        self.opaque_afe_coefficients = None
        self.opaque_afe_vlb = None
        self.opaque_afe_vlb_set = None
        self.opaque_bfe_backup = None
        self.opaque_bfe_setup = None
        self.dsp_calibration = None
        self.dsp_runtime_request = None
        self.dsp_upsample_fir_copy = None
        self.dsp_second_upsample_fir_copy = None
        self.dsp_third_upsample_fir_copy = None
        self.afe_med_configuration_cycle = None
        self.afe_third_med_configuration_cycle = None
        self.opaque_afe_audio_operation_reassert = None
        self.opaque_third_afe_audio_operation_reassert = None
        self.afe_pending_audio_start = None
        self.voice_afe_requests = None
        self.voice_analog_bias_request = None
        self.headset_route_analog_ff_request = None
        self.voice_dac_route_requests = None
        self.opaque_voice_analog_nonzero_read = None
        self.opaque_voice_dac_shutdown = None
        self.opaque_vapdn_route_update = None
        self.virtual_voice_audio_off_zero = None
        self.opaque_voice_afe_off_clear = None
        self.virtual_headset_adc_input = None
        self.opaque_voice_limiter_bit0 = None
        self.vbi_pending_audio_notification = None
        self.vbi_second_audio_notification = None
        self.vbi_third_audio_notification = None
        self.analog_audio_power_request = None
        self.analog_queued_zero_request = None
        self.analog_second_keytone_queued_zero = None
        self.analog_second_keytone_queued_ff = None
        self.analog_third_queued_ff_request = None
        self.analog_pending_ff_restart_request = None
        self.virtual_initial_playback_ack = None
        self.virtual_keytone_start = None
        self.virtual_second_keytone_start = None
        self.virtual_keytone_cycle = None
        self.keytone_power_output_cycle = None
        self.virtual_wt_stop_service = None
        self.virtual_second_wt_stop_service = None
        self.virtual_third_wt_stop_service = None
        self.virtual_wt_stop_cycle = None
        self.opaque_audio_off_cycle = None
        self.analog_shutdown_epoch = None
        self.analog_shutdown_queued_zero = None
        self.f1_exit_zero = self.f1_exit_idle = self.f1_exit_clear = None
        self.virtual_commanded_off = None
        self.opaque_afe_shutdown_clear = None
        self.shutdown_audio_programming = None
        self.analog_shutdown_audio_ff = None
        self.virtual_shutdown_wt_stop = None
        self.opaque_shutdown_audio_off_cycle = None
        self.opaque_shutdown_analog_power = None
        self.opaque_shutdown_analog_low2 = None
        self.analog_shutdown_final_zero = None
        self.virtual_shutdown_final_off = None
        self.opaque_afe_final_shutdown_clear = None
        self.virtual_shutdown_audio_start = None
        self.native_shutdown_lifecycle = None
        self._shutdown_lifecycle_code_hooks = None
        self.virtual_rtc_power_off = None
        self._virtual_rtc_power_off_code_hook = None
        self.native_audio_programming_epoch = None
        self.virtual_keytone_epoch = None
        self.keytone_power_output_epoch = None
        self.audio_runtime_epochs = None
        self.virtual_receive_underflow = None
        self.virtual_deferred_receive_underflow = None
        self.virtual_receive_job_underflow = None
        self.native_receive_job_cancellation = None
        self.dsp_runtime_request_epoch = None
        self._receive_request_epoch_code_hooks = None
        self._receive_cancellation_code_hooks = self._receive_cancellation_write_hooks = None
        self.virtual_calibration_failure = None
        self.virtual_frame_marker = None
        self.opaque_frame_marker = None
        self.opaque_dsp_debug_cache = None
        self.opaque_dsp_debug_discard = None
        self.opaque_dsp_masked_echo = None
        self.opaque_dsp_bit0_control = None
        self.opaque_dsp_bit0_clear = None
        self.fm_irq_spill = None
        self.opaque_audio_off_control = None
        self.opaque_second_audio_off_control = None
        self.opaque_third_audio_off_control = None
        self.analog_shutdown_output_cycle = None
        self.native_audio_programming_cycle = None
        self.opaque_analog_audio_power_read = None
        self.opaque_second_analog_audio_power_read = None
        self.opaque_analog_audio_power_low2_clear = None
        self.opaque_second_analog_audio_power_low2_clear = None
        self.opaque_idle_emi_fence = None
        self.sim_dma_status_receipt = None
        self.opaque_completed_sim_dma_fence = None
        self.retired_sim_dma_status_receipt = None
        self.opaque_retired_sim_dma_fence = None
        self.opaque_retired_sim_dma_irq_fence = None
        self.opaque_completed_sim_dma_irq_fence = None
        self.opaque_pending_sim_dma_irq_fence = None
        self.sim_t0_publication_receipt = None
        self.opaque_published_sim_dma_irq_fence = None
        self.opaque_idle_emi_recovery = None
        self.opaque_sim_status = None
        self.opaque_sim_status_second = None
        self.opaque_sim_control = None
        self.virtual_sim_no_atr = None
        self.virtual_sim_card = None
        self.sim_dma = None
        self.opaque_sim_t0_diagnostics = None
        self.opaque_sim_diagnostics = None
        self.opaque_sim_deactivation_probe = None
        self.virtual_sim_deactivation = None
        self.opaque_sim_retry_status = None
        self.virtual_sim_initial_retries = None
        self.opaque_shutdown_sim_off_probe = None
        self.virtual_fm_no_ack = None
        self.virtual_fm_id_no_ack = None
        self.idle_sleep = None
        self.virtual_otp_marker = None
        self._sleep_elapsed_ticks = 0
        self._bfe_setup_memory_hooks = None
        self._active_opaque_control = None
        p = self.profile
        registers = (None,) * 15 + (p.entry,)
        super().__init__(CPUModel(p.backend),
                         reset_state=ResetState(p.reset_cpsr, registers),
                         trace=trace, native_hooks='auto', arm7_unaligned=False,
                         grouped_pending_hooks=True, sparse_code_hooks=True, stop_at=stop_at)
        self._instruction_entries = 0
        self.instruction_meter = self.cpu.native_hooks.sparse_code
        if self.instruction_meter is not None:
            self.instruction_meter.reset_meter(enabled=True)
        else:
            def count(uc, address, width, user):
                self._instruction_entries += 1
            self.uc.hook_add(UC_HOOK_CODE, count)
        self.remap_pending = None
        self.remap_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.apply_remap)
        self.frame_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.frame_boundary)
        self.deadline_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.deadline_boundary)
        self.irq_unmask_gate = self.cpu.native_hooks.pending_cpsr_hook(
            self.uc, self.irq_unmask_boundary, mask=0x80, value=0)
        self.variant_metadata = None
        if p.variant == UNLOCKED_VARIANT:
            variant_image, self.variant_metadata = load_unlocked(firmware, base=p.image_base)
            self.load_image(firmware, base=p.image_base, format='raw',
                            loader=lambda path, **options: variant_image)
        else:
            self.load_image(firmware, base=p.image_base, format='raw')
        self.firmware_sha256 = hashlib.sha256(self.firmware.data).hexdigest()
        self.map_image(permissions='rwx' if p.nor_identification else 'rx')
        # Reset-visible bytes are a mapping hypothesis, not preinstalled vectors.
        self.map_region(0, p.boot_window_size, 'reset-visible image window', perms=5)
        self.write(0, self.firmware.data[:p.boot_window_size])
        self.board = OT208Board(self)
        if p.variant == UNLOCKED_VARIANT and p.clock_setup:
            self.board.slow_clock = SlowClockFrequencyRequest(self.firmware.data,
                memory_read=self.diagnostic_memory_read,
                known_control_request=lambda: self.board.config.get(0x80200218))
        if p.dsp_policy == 'boot-peer':
            self.board.dsp_peer = VirtualDSPBootPeer(self.firmware.data,
                memory_read=self.read, patch_backing=self.board.config)
            self.board.dsp_configuration = DSPNativeConfiguration(self.firmware.data,
                memory_read=self.read, peer_snapshot=self.board.dsp_peer.snapshot)
            self.board.dsp_audio_configuration = DSPAudioConfiguration(self.firmware.data,
                memory_read=self.read, bootstrap_snapshot=self.board.dsp_configuration.snapshot)
            self.board.dsp_bridge = DSPBridgeWrites(self.firmware.data, memory_read=self.read,
                audio_snapshot=self.board.dsp_audio_configuration.snapshot)
            if p.frame_control_policy == 'virtual-input':
                self.board.dsp_bridge.configure_runtime_parameters(enabled=True)
                self.board.dsp_runtime_audio_copy = DSPRuntimeAudioCopy(self.firmware.data,
                    memory_read=self.read, bridge_snapshot=self.board.dsp_bridge.snapshot, enabled=True)
            if p.mode == 'ui-first' and p.startup_config:
                self.dsp_upsample_fir_copy = DSPUpsampleFIRCopy(self.firmware.data,
                    memory_read=self.read, registers=lambda n: self.cpu.reg(n), enabled=True)
                self.afe_pending_audio_start = AFEPendingAudioStart(self.firmware.data,
                    self.board.afe.backing, memory_read=self.read,
                    registers=lambda n: self.cpu.reg(n),
                    fir_snapshot=self.dsp_upsample_fir_copy.snapshot, enabled=True)
                self.vbi_pending_audio_notification = VBIPendingAudioNotification(self.firmware.data,
                    memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                    afe_start_snapshot=lambda: self.afe_pending_audio_start.snapshot(),
                    sherif_snapshot=lambda: self.board.sherif.snapshot(),
                    sherif_words=lambda: self.board.sherif.known_words, enabled=True)
                self.analog_audio_power_request = AnalogAudioPowerRequest(self.firmware.data,
                    self.board.afe.backing, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                    afe_start_snapshot=lambda: self.afe_pending_audio_start.snapshot(),
                    vbi_snapshot=lambda: self.vbi_pending_audio_notification.snapshot(), enabled=True)
                if p.playback_ack_policy == 'virtual-initial-ack':
                    self.virtual_initial_playback_ack = VirtualInitialPlaybackAck(self.firmware.data,
                        memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                        authored_word=lambda: (self.board.sherif.known_words.get(0x5800041C),
                            self.board.sherif.word_known_mask(0x5800041C)),
                        sherif_snapshot=lambda: self.board.sherif.snapshot(),
                        afe_start_snapshot=lambda: self.afe_pending_audio_start.snapshot(),
                        vbi_snapshot=lambda: self.vbi_pending_audio_notification.snapshot(),
                        device_clock=self.device_clock, enabled=True)
            self.board.dsp_configuration.configure_audio_interrupts(
                audio_snapshot=self.board.dsp_audio_configuration.snapshot,
                bridge_snapshot=self.board.dsp_bridge.snapshot)
            self.trace('boot', 'virtual_dsp_boot_peer', classification='EMULATOR POLICY',
                       scope='validated boot-control exchange only; DSP ISA and algorithms unsupported')
            if p.adc_policy == 'virtual-battery':
                self.trace('boot', 'virtual_battery_adc_inputs', classification='EMULATOR POLICY',
                           voltage_channel=6, temperature_channel=0,
                           voltage_raw=p.adc_voltage_raw, temperature_raw=p.adc_temperature_raw,
                           scope='native timing-triggered virtual board inputs; physical analog accuracy UNKNOWN')
            self.install_opaque_dsp_guard(OpaqueDSPBootWord(self.firmware.data,
                memory_read=self.diagnostic_memory_read, peer_snapshot=self.board.dsp_peer.snapshot,
                enabled=True))
            self.board.sherif = KnownMCUSherif(self.firmware.data, enabled=True,
                peer_snapshot=self.board.dsp_peer.readiness_snapshot,
                configuration_snapshot=self.board.dsp_configuration.readiness_snapshot,
                audio_snapshot=self.board.dsp_audio_configuration.readiness_snapshot,
                opaque_snapshot=self.opaque_dsp_word.readiness_snapshot,
                peer_words=self.board.dsp_peer.mcu_authored_words,
                configuration_words=lambda: dict(self.board.dsp_configuration.registers),
                audio_words=lambda: dict(self.board.dsp_audio_configuration.registers))
            if p.mode == 'ui-first' and p.startup_config:
                self.install_wt_stop_service(VirtualWTStopService(self.firmware.data,
                    memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                    initial_ack_snapshot=self.initial_playback_ack_snapshot,
                    afe_start_snapshot=lambda: self.afe_pending_audio_start.snapshot(),
                    vbi_snapshot=lambda: self.vbi_pending_audio_notification.snapshot(),
                    analog_power_snapshot=lambda: self.analog_audio_power_request.snapshot(),
                    sherif_snapshot=self.board.sherif.snapshot,
                    authored_word=lambda address: (self.board.sherif.known_words.get(address),
                        self.board.sherif.word_known_mask(address)),
                    device_clock=self.device_clock, on_irq=self.publish_wt_stop_irq,
                    enabled=p.wt_stop_policy == 'virtual-first-stop'))
            self.board.dsp_configuration.configure_runtime_zero_mode(
                known_word=lambda address: self.board.sherif.known_words.get(address))
            self.opaque_frame_marker = OpaqueDSPFrameMarker(self.firmware.data, enabled=True,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                word_known_mask=self.board.sherif.word_known_mask,
                sherif_snapshot=self.board.sherif.snapshot)
            self.install_opaque_debug_guard(OpaqueDSPDebugControl(self.firmware.data, enabled=True,
                memory_read=self.diagnostic_memory_read, sherif_snapshot=self.board.sherif.snapshot,
                audio_snapshot=self.board.dsp_audio_configuration.snapshot,
                bridge_snapshot=self.board.dsp_bridge.snapshot,
                record_partial=self.board.sherif.record_debug_assert_update,
                word_known_mask=self.board.sherif.word_known_mask))
            self.opaque_audio_control = OpaqueDSPAudioControl(self.firmware.data, enabled=True,
                memory_read=self.diagnostic_memory_read, sherif_snapshot=self.board.sherif.snapshot,
                audio_snapshot=self.board.dsp_audio_configuration.snapshot,
                bridge_snapshot=self.board.dsp_bridge.snapshot,
                record_partial=self.board.sherif.record_audio_par_update,
                word_known_mask=self.board.sherif.word_known_mask,
                known_afe_value=lambda: self.board.afe.read_override(0x80400018, 2))
            self.opaque_dsp_bit0_control = OpaqueDSPBit0ControlEcho(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                sherif_snapshot=self.board.sherif.snapshot,
                word_known_mask=self.board.sherif.word_known_mask,
                record_partial=self.board.sherif.record_bit0_control_update, enabled=True)
            self.opaque_dsp_bit0_clear = OpaqueDSPBit0Clear(self.firmware.data,
                memory_read=self.read,registers=lambda n:self.cpu.reg(n),
                sherif_snapshot=self.board.sherif.snapshot,
                word_known_mask=self.board.sherif.word_known_mask,
                record_partial=self.board.sherif.record_bit0_control_clear,enabled=True)
            self.opaque_audio_off_control = OpaqueDSPAudioOffControl(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                sherif_snapshot=self.board.sherif.snapshot,
                record_partial=self.board.sherif.record_audio_ctrl2_clear,
                word_known_mask=self.board.sherif.word_known_mask, enabled=True)
            self.opaque_analog_audio_power_read = OpaqueAnalogAudioPowerRead(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                authored_power_word=lambda: self.board.afe.backing.get(0x80500208),
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                wt_stop_snapshot=self.virtual_wt_stop_service.snapshot, enabled=True)
            self.opaque_analog_audio_power_low2_clear = OpaqueAnalogAudioPowerLow2Clear(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                authored_power_word=lambda: self.board.afe.backing.get(0x80500208),
                first_read_snapshot=self.opaque_analog_audio_power_read.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                wt_stop_snapshot=self.virtual_wt_stop_service.snapshot,
                record_partial_clear=self.analog_audio_power_request.record_partial_low2_clear,
                enabled=True)
            self.dsp_second_upsample_fir_copy = DSPSecondUpsampleFIRCopy(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                first_copy_snapshot=self.dsp_upsample_fir_copy.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                low2_clear_snapshot=self.opaque_analog_audio_power_low2_clear.snapshot,
                wt_stop_snapshot=self.virtual_wt_stop_service.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot, enabled=True)
            self.afe_med_configuration_cycle = AFEMEDConfigurationCycle(self.firmware.data,
                self.board.afe.backing, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                second_fir_snapshot=self.dsp_second_upsample_fir_copy.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                wt_stop_snapshot=self.virtual_wt_stop_service.snapshot, enabled=True)
            self.opaque_afe_audio_operation_reassert = OpaqueAFEAudioOperationReassert(self.firmware.data,
                self.board.afe.backing, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                second_fir_snapshot=self.dsp_second_upsample_fir_copy.snapshot,
                med_cycle_snapshot=self.afe_med_configuration_cycle.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                wt_stop_snapshot=self.virtual_wt_stop_service.snapshot, enabled=True)
            self.vbi_second_audio_notification = VBISecondAudioNotification(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                operation_reassert_snapshot=self.opaque_afe_audio_operation_reassert.snapshot,
                second_fir_snapshot=self.dsp_second_upsample_fir_copy.snapshot,
                med_cycle_snapshot=self.afe_med_configuration_cycle.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                first_vbi_snapshot=self.vbi_pending_audio_notification.snapshot,
                wt_stop_snapshot=self.virtual_wt_stop_service.snapshot,
                sherif_snapshot=self.board.sherif.snapshot,
                sherif_words=lambda: self.board.sherif.known_words, enabled=True)
            self.install_keytone_start_observer(VirtualKeytoneStart(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                authored_word=lambda: (self.board.sherif.known_words.get(0x5800041C),
                    self.board.sherif.word_known_mask(0x5800041C)),
                sherif_snapshot=self.board.sherif.snapshot,
                second_vbi_snapshot=self.vbi_second_audio_notification.snapshot,
                operation_snapshot=self.opaque_afe_audio_operation_reassert.snapshot,
                med_cycle_snapshot=self.afe_med_configuration_cycle.snapshot,
                second_fir_snapshot=self.dsp_second_upsample_fir_copy.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                initial_ack_snapshot=self.initial_playback_ack_snapshot,
                wt_stop_snapshot=self.virtual_wt_stop_service.snapshot,
                device_clock=self.device_clock,
                sherif_write_count=lambda: self.board.sherif.counts['writes'],
                enabled=p.keytone_start_policy == 'virtual-first-keytone-start'))
            self.analog_queued_zero_request = AnalogQueuedZeroRequest(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                keytone_snapshot=self.virtual_keytone_start.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                operation_snapshot=self.opaque_afe_audio_operation_reassert.snapshot,
                second_vbi_snapshot=self.vbi_second_audio_notification.snapshot,
                record_queued_zero=self.analog_audio_power_request.record_second_queued_zero,
                enabled=True)
            self.virtual_keytone_start.configure_queued_zero_snapshot(self.analog_queued_zero_request.snapshot)
            self.analog_third_queued_ff_request = AnalogThirdQueuedFFRequest(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                keytone_snapshot=self.virtual_keytone_start.snapshot,
                queued_zero_snapshot=self.analog_queued_zero_request.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                operation_snapshot=self.opaque_afe_audio_operation_reassert.snapshot,
                second_vbi_snapshot=self.vbi_second_audio_notification.snapshot,
                record_queued_ff=self.analog_audio_power_request.record_third_queued_ff,
                enabled=True)
            self.virtual_keytone_start.configure_queued_ff_snapshot(self.analog_third_queued_ff_request.snapshot)
            self.analog_pending_ff_restart_request = AnalogPendingFFRestartRequest(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                keytone_snapshot=self.virtual_keytone_start.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                operation_snapshot=self.opaque_afe_audio_operation_reassert.snapshot,
                second_vbi_snapshot=self.vbi_second_audio_notification.snapshot,
                known_gain_word=lambda: self.board.afe.backing.get(0x80500200),
                record_pending_ff_restart=self.analog_audio_power_request.record_pending_ff_restart,
                enabled=True)
            self.virtual_keytone_start.configure_pending_ff_restart_snapshot(
                self.analog_pending_ff_restart_request.snapshot)
            self.install_second_wt_stop_service(VirtualSecondWTStopService(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                first_wt_snapshot=self.virtual_wt_stop_service.snapshot,
                keytone_snapshot=self.virtual_keytone_start.snapshot,
                initial_ack_snapshot=self.initial_playback_ack_snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                vbi_snapshot=self.vbi_pending_audio_notification.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                sherif_snapshot=self.board.sherif.snapshot,
                authored_word=lambda address: (self.board.sherif.known_words.get(address),
                    self.board.sherif.word_known_mask(address)),
                device_clock=self.device_clock, on_irq=self.publish_second_wt_stop_irq,
                enabled=p.second_wt_stop_policy == 'virtual-second-stop'))
            self.opaque_second_audio_off_control = OpaqueSecondDSPAudioOffControl(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                sherif_snapshot=self.board.sherif.snapshot,
                record_partial=self.board.sherif.record_second_audio_ctrl2_clear,
                word_known_mask=self.board.sherif.word_known_mask,
                first_audio_off_snapshot=self.opaque_audio_off_control.snapshot,
                second_wt_snapshot=self.virtual_second_wt_stop_service.snapshot,
                enabled=True)
            self.opaque_second_analog_audio_power_read = OpaqueSecondAnalogAudioPowerRead(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                authored_power_word=lambda: self.board.afe.backing.get(0x80500208),
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                first_read_snapshot=self.opaque_analog_audio_power_read.snapshot,
                first_low2_snapshot=self.opaque_analog_audio_power_low2_clear.snapshot,
                second_wt_stop_snapshot=self.virtual_second_wt_stop_service.snapshot,
                second_audio_off_snapshot=self.opaque_second_audio_off_control.snapshot,
                restart_snapshot=self.analog_pending_ff_restart_request.snapshot,
                enabled=True)
            self.opaque_second_analog_audio_power_low2_clear = OpaqueSecondAnalogAudioPowerLow2Clear(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                authored_power_word=lambda: self.board.afe.backing.get(0x80500208),
                second_read_snapshot=self.opaque_second_analog_audio_power_read.snapshot,
                first_low2_snapshot=self.opaque_analog_audio_power_low2_clear.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                second_wt_stop_snapshot=self.virtual_second_wt_stop_service.snapshot,
                restart_snapshot=self.analog_pending_ff_restart_request.snapshot,
                record_partial_clear=self.analog_audio_power_request.record_second_shutdown_low2_clear,
                enabled=True)
            self.dsp_third_upsample_fir_copy = DSPThirdUpsampleFIRCopy(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                first_copy_snapshot=self.dsp_upsample_fir_copy.snapshot,
                second_copy_snapshot=self.dsp_second_upsample_fir_copy.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                second_low2_clear_snapshot=self.opaque_second_analog_audio_power_low2_clear.snapshot,
                second_wt_snapshot=self.virtual_second_wt_stop_service.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot, enabled=True)
            self.afe_third_med_configuration_cycle = AFEThirdMEDConfigurationCycle(self.firmware.data,
                self.board.afe.backing, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                third_fir_snapshot=self.dsp_third_upsample_fir_copy.snapshot,
                previous_cycle_snapshot=self.afe_med_configuration_cycle.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                second_low2_snapshot=self.opaque_second_analog_audio_power_low2_clear.snapshot,
                second_wt_snapshot=self.virtual_second_wt_stop_service.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot, enabled=True)
            self.opaque_third_afe_audio_operation_reassert = OpaqueThirdAFEAudioOperationReassert(self.firmware.data,
                self.board.afe.backing, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                third_fir_snapshot=self.dsp_third_upsample_fir_copy.snapshot,
                third_med_snapshot=self.afe_third_med_configuration_cycle.snapshot,
                previous_cycle_snapshot=self.afe_med_configuration_cycle.snapshot,
                second_low2_snapshot=self.opaque_second_analog_audio_power_low2_clear.snapshot,
                second_wt_snapshot=self.virtual_second_wt_stop_service.snapshot,
                previous_operation_snapshot=self.opaque_afe_audio_operation_reassert.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot, enabled=True)
            self.vbi_third_audio_notification = VBIThirdAudioNotification(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                third_operation_snapshot=self.opaque_third_afe_audio_operation_reassert.snapshot,
                third_fir_snapshot=self.dsp_third_upsample_fir_copy.snapshot,
                third_med_snapshot=self.afe_third_med_configuration_cycle.snapshot,
                previous_vbi_snapshot=self.vbi_second_audio_notification.snapshot,
                first_vbi_snapshot=self.vbi_pending_audio_notification.snapshot,
                second_wt_snapshot=self.virtual_second_wt_stop_service.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                second_low2_snapshot=self.opaque_second_analog_audio_power_low2_clear.snapshot,
                sherif_snapshot=self.board.sherif.snapshot,
                sherif_words=lambda: dict(self.board.sherif.known_words), enabled=True)
            self.install_second_keytone_start_observer(VirtualSecondKeytoneStart(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                authored_word=lambda: (self.board.sherif.known_words.get(0x5800041C),
                    self.board.sherif.word_known_mask(0x5800041C)),
                sherif_snapshot=lambda: self.board.sherif.snapshot(audio_scope=True),
                sherif_write_count=lambda: self.board.sherif.counts['writes'],
                third_vbi_snapshot=self.vbi_third_audio_notification.snapshot,
                third_operation_snapshot=self.opaque_third_afe_audio_operation_reassert.snapshot,
                third_med_snapshot=self.afe_third_med_configuration_cycle.snapshot,
                third_fir_snapshot=self.dsp_third_upsample_fir_copy.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                second_low2_snapshot=self.opaque_second_analog_audio_power_low2_clear.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                initial_ack_snapshot=self.initial_playback_ack_snapshot,
                first_wt_snapshot=self.virtual_wt_stop_service.snapshot,
                second_wt_snapshot=self.virtual_second_wt_stop_service.snapshot,
                first_keytone_snapshot=self.virtual_keytone_start.snapshot,
                device_clock=self.device_clock,
                enabled=p.second_keytone_start_policy == 'virtual-second-keytone-start'))
            self.analog_second_keytone_queued_zero = AnalogSecondKeytoneQueuedZeroRequest(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                keytone_snapshot=self.virtual_second_keytone_start.snapshot,
                second_low2_snapshot=self.opaque_second_analog_audio_power_low2_clear.snapshot,
                second_wt_snapshot=self.virtual_second_wt_stop_service.snapshot,
                third_vbi_snapshot=self.vbi_third_audio_notification.snapshot,
                third_fir_snapshot=self.dsp_third_upsample_fir_copy.snapshot,
                third_med_snapshot=self.afe_third_med_configuration_cycle.snapshot,
                third_operation_snapshot=self.opaque_third_afe_audio_operation_reassert.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                record_queued_zero=self.analog_audio_power_request.record_second_keytone_queued_zero,
                enabled=True)
            self.virtual_second_keytone_start.configure_queued_zero_snapshot(
                self.analog_second_keytone_queued_zero.snapshot)
            self.analog_second_keytone_queued_ff = AnalogSecondKeytoneQueuedFFRequest(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                keytone_snapshot=self.virtual_second_keytone_start.snapshot,
                second_low2_snapshot=self.opaque_second_analog_audio_power_low2_clear.snapshot,
                second_wt_snapshot=self.virtual_second_wt_stop_service.snapshot,
                third_vbi_snapshot=self.vbi_third_audio_notification.snapshot,
                third_fir_snapshot=self.dsp_third_upsample_fir_copy.snapshot,
                third_med_snapshot=self.afe_third_med_configuration_cycle.snapshot,
                third_operation_snapshot=self.opaque_third_afe_audio_operation_reassert.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                zero_snapshot=self.analog_second_keytone_queued_zero.snapshot,
                known_gain_word=lambda: self.board.afe.backing.get(0x80500200),
                record_queued_ff=self.analog_audio_power_request.record_second_keytone_queued_ff,
                enabled=True)
            self.virtual_second_keytone_start.configure_queued_ff_snapshot(
                self.analog_second_keytone_queued_ff.snapshot)
            self.install_third_wt_stop_service(VirtualThirdWTStopService(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                first_wt_snapshot=self.virtual_wt_stop_service.snapshot,
                second_wt_snapshot=self.virtual_second_wt_stop_service.snapshot,
                first_keytone_snapshot=self.virtual_keytone_start.snapshot,
                second_keytone_snapshot=self.virtual_second_keytone_start.snapshot,
                initial_ack_snapshot=self.initial_playback_ack_snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                vbi_snapshot=self.vbi_pending_audio_notification.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                sherif_snapshot=self.board.sherif.snapshot,
                authored_word=lambda address: (self.board.sherif.known_words.get(address),
                    self.board.sherif.word_known_mask(address)),
                device_clock=self.device_clock, on_irq=self.publish_third_wt_stop_irq,
                enabled=p.third_wt_stop_policy == 'virtual-third-stop'))
            self.opaque_third_audio_off_control = OpaqueThirdDSPAudioOffControl(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                sherif_snapshot=self.board.sherif.snapshot,
                record_partial=self.board.sherif.record_third_audio_ctrl2_clear,
                word_known_mask=self.board.sherif.word_known_mask,
                first_audio_off_snapshot=self.opaque_audio_off_control.snapshot,
                second_audio_off_snapshot=self.opaque_second_audio_off_control.snapshot,
                third_wt_snapshot=self.virtual_third_wt_stop_service.snapshot,
                enabled=True)
            self.analog_shutdown_output_cycle = AnalogShutdownOutputCycle(self.firmware.data,
                cycle_serial=3, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                authored_power_word=lambda: self.board.afe.backing.get(0x80500208),
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                stop_snapshot=self.virtual_third_wt_stop_service.snapshot,
                audio_off_snapshot=self.opaque_third_audio_off_control.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                prior_read_snapshot=self.opaque_second_analog_audio_power_read.snapshot,
                prior_low2_snapshot=self.opaque_second_analog_audio_power_low2_clear.snapshot,
                zero_snapshot=self.analog_second_keytone_queued_zero.snapshot,
                ff_snapshot=self.analog_second_keytone_queued_ff.snapshot,
                record_partial_clear=self.analog_audio_power_request.record_shutdown_cycle_low2,
                enabled=True)
            self.install_audio_programming_observer(NativeAudioProgrammingCycle(
                self.firmware.data, self.board.afe.backing,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                previous_programming_snapshots=lambda: dict(
                    fir=[self.dsp_upsample_fir_copy.snapshot(), self.dsp_second_upsample_fir_copy.snapshot(),
                         self.dsp_third_upsample_fir_copy.snapshot()],
                    med=[self.afe_med_configuration_cycle.snapshot(), self.afe_third_med_configuration_cycle.snapshot()],
                    operation=[self.opaque_afe_audio_operation_reassert.snapshot(),
                               self.opaque_third_afe_audio_operation_reassert.snapshot()],
                    vbi=[self.vbi_pending_audio_notification.snapshot(), self.vbi_second_audio_notification.snapshot(),
                         self.vbi_third_audio_notification.snapshot()]),
                third_wt_snapshot=self.virtual_third_wt_stop_service.snapshot,
                third_audio_off_snapshot=self.opaque_third_audio_off_control.snapshot,
                analog_shutdown_snapshot=self.analog_shutdown_output_cycle.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                sherif_snapshot=self.board.sherif.snapshot,
                sherif_words=lambda: dict(self.board.sherif.known_words),
                sherif_write_count=lambda: self.board.sherif.counts['writes'],
                device_clock=self.device_clock, enabled=True))
            self.install_keytone_cycle_observer(VirtualKeytoneCycle(self.firmware.data,
                cycle_serial=3, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                authored_word=lambda: (self.board.sherif.known_words.get(0x5800041C),
                    self.board.sherif.word_known_mask(0x5800041C)),
                sherif_snapshot=self.board.sherif.snapshot,
                sherif_write_count=lambda: self.board.sherif.counts['writes'],
                programming_snapshot=self.native_audio_programming_cycle.snapshot,
                shutdown_snapshot=self.analog_shutdown_output_cycle.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                stop_snapshot=self.virtual_third_wt_stop_service.snapshot,
                prior_stop_snapshots=(self.virtual_wt_stop_service.snapshot,
                                      self.virtual_second_wt_stop_service.snapshot),
                prior_start_snapshots=(self.virtual_keytone_start.snapshot,
                                       self.virtual_second_keytone_start.snapshot),
                initial_ack_snapshot=self.initial_playback_ack_snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                device_clock=self.device_clock,
                enabled=p.keytone_cycle_policy == 'virtual-cycle3-start'))
            self.keytone_power_output_cycle = KeytonePowerOutputCycle(self.firmware.data,
                cycle_serial=3, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                keytone_snapshot=self.virtual_keytone_cycle.snapshot,
                programming_snapshot=self.native_audio_programming_cycle.snapshot,
                shutdown_snapshot=self.analog_shutdown_output_cycle.snapshot,
                stop_snapshot=self.virtual_third_wt_stop_service.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                known_gain_word=lambda: self.board.afe.backing.get(0x80500200),
                record_output=lambda **record: self.analog_audio_power_request.record_keytone_cycle_output(**record),
                device_clock=self.device_clock, enabled=True)
            self.virtual_keytone_cycle.configure_queued_zero_snapshot(self.keytone_power_output_cycle.zero_snapshot)
            self.virtual_keytone_cycle.configure_queued_ff_snapshot(self.keytone_power_output_cycle.ff_snapshot)
            self.install_wt_stop_cycle(VirtualWTStopCycle(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                completed_stop_snapshots=(self.virtual_wt_stop_service.snapshot,
                    self.virtual_second_wt_stop_service.snapshot, self.virtual_third_wt_stop_service.snapshot),
                completed_start_snapshots=(self.virtual_keytone_start.snapshot,
                    self.virtual_second_keytone_start.snapshot, self.virtual_keytone_cycle.snapshot),
                initial_ack_snapshot=self.initial_playback_ack_snapshot,
                programming_snapshot=self.native_audio_programming_cycle.snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                vbi_snapshot=self.vbi_pending_audio_notification.snapshot,
                sherif_snapshot=self.board.sherif.snapshot,
                authored_word=lambda address: (self.board.sherif.known_words.get(address),
                    self.board.sherif.word_known_mask(address)),
                device_clock=self.device_clock, on_irq=self.publish_wt_stop_cycle_irq,
                enabled=p.audio_cycle_policy == 'virtual-request-cycles'))
            self.opaque_audio_off_cycle = OpaqueDSPAudioOffCycle(self.firmware.data,
                cycle_serial=4, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                sherif_snapshot=self.board.sherif.snapshot,
                record_partial=lambda **kw: self.board.sherif.record_audio_ctrl2_cycle_clear(
                    cycle_serial=4, request_sha256=wt_request_digest(self.virtual_wt_stop_cycle.snapshot()['request']), **kw),
                word_known_mask=self.board.sherif.word_known_mask,
                stop_snapshot=self.virtual_wt_stop_cycle.snapshot,
                prior_clear_snapshots=(self.opaque_audio_off_control.snapshot,
                    self.opaque_second_audio_off_control.snapshot, self.opaque_third_audio_off_control.snapshot),
                enabled=True)
            (self.analog_shutdown_epoch, self.native_audio_programming_epoch,
                self.virtual_keytone_epoch, self.keytone_power_output_epoch) = followup_resources(self,
                serial=4, stop=self.virtual_wt_stop_cycle, off=self.opaque_audio_off_cycle,
                previous_shutdowns=(self.analog_shutdown_output_cycle,),
                previous_programs=(self.native_audio_programming_cycle,),
                previous_stops=(self.virtual_wt_stop_service, self.virtual_second_wt_stop_service,
                    self.virtual_third_wt_stop_service),
                previous_starts=(self.virtual_keytone_start, self.virtual_second_keytone_start, self.virtual_keytone_cycle))
            self.audio_runtime_epochs = AudioRuntimeEpochManager(self,
                seed_stop=self.virtual_wt_stop_cycle, seed_off=self.opaque_audio_off_cycle,
                seed_shutdown=self.analog_shutdown_epoch, seed_program=self.native_audio_programming_epoch,
                seed_tone=self.virtual_keytone_epoch, seed_power=self.keytone_power_output_epoch,
                enabled=p.audio_cycle_policy == 'virtual-request-cycles')
            shutdown_zero_options = dict(
                memory_read=self.read,registers=lambda n:self.cpu.reg(n),
                stop_snapshot=lambda:self.audio_runtime_epochs.active.stop.snapshot(),
                off_snapshot=lambda:self.audio_runtime_epochs.active.off.snapshot(),
                shutdown_snapshot=lambda:self.audio_runtime_epochs.active.shutdown.snapshot(),
                program_snapshot=lambda:self.audio_runtime_epochs.active.program.snapshot(),
                tone_snapshot=lambda:self.audio_runtime_epochs.active.tone.snapshot(),
                stop_register_queue=lambda:self.audio_runtime_epochs.active.stop._register_queue_before,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                afe_start_snapshot=self.afe_pending_audio_start.snapshot,
                authored_power_word=lambda:self.board.afe.backing.get(0x80500208),
                record_output=self.analog_audio_power_request.record_shutdown_zero,
                device_clock=self.device_clock,enabled=True)
            self.analog_shutdown_queued_zero = AnalogShutdownQueuedZero(self.firmware.data, **shutdown_zero_options)
            self.f1_exit_zero = AnalogShutdownQueuedZero(self.firmware.data, **shutdown_zero_options, game_exit=True)
            if p.shutdown_policy == 'virtual-commanded-off':
                self.install_commanded_shutdown_policy()
            self.opaque_afe_coefficients = OpaqueAFECoefficientRead(self.firmware.data,
                enabled=True, memory_read=self.diagnostic_memory_read,
                afe_snapshot=self.board.afe.snapshot, registers=lambda n: self.cpu.reg(n))
            self.opaque_afe_vlb = OpaqueAFEVLBControl(self.firmware.data, enabled=True,
                memory_read=self.diagnostic_memory_read, afe_snapshot=self.board.afe.snapshot,
                coefficient_snapshot=self.opaque_afe_coefficients.snapshot,
                record_partial=self.board.afe.record_vlb_masked_clear,
                word_known_mask=self.board.afe.word_known_mask, registers=lambda n: self.cpu.reg(n))
            if self.board.dsp_runtime_audio_copy is not None:
                self.opaque_afe_vlb_set = OpaqueAFEVLBSet(self.firmware.data, enabled=True,
                    memory_read=self.diagnostic_memory_read, afe_snapshot=self.board.afe.snapshot,
                    runtime_copy_snapshot=self.board.dsp_runtime_audio_copy.retained_profile_snapshot,
                    runtime_current_copy_snapshot=self.board.dsp_runtime_audio_copy.snapshot,
                    record_partial=self.board.afe.record_vlb_masked_set,
                    record_profile=self.board.afe.record_vlb_profile_set,
                    record_followup=self.board.afe.record_vlb_followup_set,
                    word_known_mask=self.board.afe.word_known_mask, registers=lambda n: self.cpu.reg(n))
            self.opaque_bfe_backup = OpaqueBFEBackup(self.firmware.data, enabled=True,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                known_calrc_control=self.board.bfe.calrcout_control_value,
                known_misc_value=lambda: self.board.bfe.read_override(0x80500408, 2))
            self.opaque_bfe_setup = OpaqueBFECalibrationSetup(self.firmware.data, enabled=True,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                known_calrc_control=self.board.bfe.calrcout_control_value,
                known_bfe_value=lambda address: self.board.bfe.read_override(address, 2))
            self.dsp_calibration = DSPCalibrationRequestCapture(self.firmware.data, enabled=True,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                setup_snapshot=self.opaque_bfe_setup.snapshot,
                configuration_snapshot=self.board.dsp_configuration.snapshot,
                configuration_words=lambda: dict(self.board.dsp_configuration.registers))
            if p.calibration_policy == 'virtual-failure':
                self.virtual_calibration_failure = VirtualCalibrationFailureInputs(self.firmware.data,
                    memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                    request_snapshot=self.dsp_calibration.snapshot, enabled=True)
                self.opaque_bfe_backup.configure_failure_restore(
                    self.virtual_calibration_failure.snapshot, enabled=True)
                self.trace('boot', 'virtual_calibration_failure_inputs', classification='EMULATOR POLICY',
                           scope='initial command7 out-of-range test input; no physical measurement or successful calibration')
                if p.frame_control_policy == 'virtual-input':
                    self.virtual_frame_marker = VirtualFrameMarkerInput(self.firmware.data,
                        memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                        marker_snapshot=self.opaque_frame_marker.snapshot,
                        sherif_snapshot=self.board.sherif.snapshot,
                        known_words=lambda: self.board.sherif.known_words,
                        word_known_mask=self.board.sherif.word_known_mask,
                        failure_snapshot=self.virtual_calibration_failure.snapshot,
                        backup_snapshot=self.opaque_bfe_backup.snapshot, enabled=True)
                    if p.frame_control_repeat_policy == 'verified-requests':
                        self.virtual_frame_marker.configure_repeated_requests(enabled=True)
                        self.trace('boot', 'virtual_frame_marker_reuse_policy', classification='EMULATOR POLICY',
                            scope='one virtual accepted input per verified new native request; no physical DSP completion')
                    self.trace('boot', 'virtual_frame_marker_input', classification='EMULATOR POLICY',
                               scope='one exact accepted test input; physical DSP producer and algorithms UNKNOWN')
            self.opaque_dsp_debug_cache = OpaqueDSPDebugCache(self.firmware.data, enabled=True,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                known_apb_value=lambda: self.board.dsp_configuration.read_override(0x8030000C, 2),
                known_slave_argument=lambda: self.board.sherif.known_words.get(0x58000038))
            if p.frame_control_policy == 'virtual-input':
                self.opaque_dsp_debug_cache.configure_repeated_reads(enabled=True,
                    known_word32=lambda: (self.board.sherif.known_words.get(0x58000032)
                        if self.board.sherif.word_known_mask(0x58000032) == 0xFFFF else None),
                    known_tdma_enable1=lambda: (self.tdma_clock.read(0x80200154, 2)
                        if self.tdma_clock is not None else None))
            self.opaque_dsp_debug_discard = OpaqueDSPDebugDiscard(self.firmware.data, enabled=True,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                word_known_mask=self.board.sherif.word_known_mask,
                sherif_snapshot=self.board.sherif.snapshot)
            if p.frame_control_policy == 'virtual-input':
                self.opaque_dsp_debug_discard.configure_repeated_reads(enabled=True)
                self.opaque_sim_status = OpaqueSIMStatusRead(self.firmware.data,
                    memory_read=self.read, sim_snapshot=self.board.sim_startup.snapshot,
                    registers=lambda n: self.cpu.reg(n), enabled=True)
                self.board.sim_startup.configure_timeout_request(enabled=True,
                    status_discard_snapshot=self.opaque_sim_status.snapshot)
                self.board.sim_startup.configure_handshake_configuration(enabled=True)
                self.board.sim_startup.configure_initial_interrupt_mask(enabled=True,
                    status_strobe_snapshot=self.opaque_sim_status.snapshot)
                self.opaque_sim_control = OpaqueSIMControlRead(self.firmware.data,
                    memory_read=self.read, sim_snapshot=self.board.sim_startup.snapshot,
                    registers=lambda n: self.cpu.reg(n), enabled=True)
                self.opaque_sim_status_second = OpaqueSIMSecondStatusRead(self.firmware.data,
                    memory_read=self.read, sim_snapshot=self.board.sim_startup.snapshot,
                    registers=lambda n: self.cpu.reg(n), first_status_snapshot=self.opaque_sim_status.snapshot,
                    record_strobe=self.board.sim_startup.record_status_read_strobe, enabled=True)
                if p.sim_policy == 'virtual-no-atr':
                    self.virtual_sim_no_atr = VirtualSIMNoATR(self.firmware.data,
                        memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                        sim_snapshot=self.board.sim_startup.snapshot,
                        second_status_snapshot=self.opaque_sim_status_second.snapshot,
                        clock=self.device_clock, on_irq=self.sim_irq_changed,
                        on_activation=self.board.sim_startup.record_external_control_write,
                        instructions_per_qbit=p.tdma_divisor, enabled=True)
                    self.opaque_sim_diagnostics = OpaqueSIMDiagnostics(self.firmware.data,
                        memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                        sim_snapshot=self.board.sim_startup.snapshot,
                        virtual_sim_snapshot=self.virtual_sim_no_atr.snapshot, enabled=True)
                    self.opaque_sim_deactivation_probe = OpaqueSIMDeactivationProbe(self.firmware.data,
                        memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                        sim_snapshot=self.board.sim_startup.snapshot,
                        failure_snapshot=self.virtual_sim_no_atr.snapshot,
                        diagnostic_snapshot=self.opaque_sim_diagnostics.snapshot, enabled=True)
                    if p.sim_shutdown_policy == 'virtual-completion':
                        self.virtual_sim_deactivation = VirtualSIMDeactivation(self.firmware.data,
                            memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                            sim_snapshot=self.board.sim_startup.snapshot,
                            cold_snapshot=self.virtual_sim_no_atr.snapshot,
                            diagnostic_snapshot=self.opaque_sim_diagnostics.snapshot,
                            probe_snapshot=self.opaque_sim_deactivation_probe.snapshot,
                            clock=self.device_clock, on_irq=self.sim_irq_changed,
                            on_handoff=self.virtual_sim_no_atr.record_deactivation_handoff,
                            on_write=self.board.sim_startup.record_external_deactivation_write,
                            instructions_per_qbit=p.tdma_divisor, enabled=True)
                        self.board.sim_startup.configure_post_cleanup_retry(self.firmware.data,
                            memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                            shutdown_snapshot=self.virtual_sim_deactivation.snapshot, enabled=True)
                        self.opaque_sim_retry_status = OpaqueSIMRetryStatusRead(self.firmware.data,
                            memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                            sim_snapshot=self.board.sim_startup.snapshot,
                            retry_snapshot=self.board.sim_startup.retry_configuration_snapshot,
                            shutdown_snapshot=self.virtual_sim_deactivation.snapshot,
                            record_strobe=self.board.sim_startup.record_retry_status_read_strobe, enabled=True)
                        self.trace('boot', 'virtual_sim_shutdown_policy', classification='EMULATOR POLICY',
                            scope='first shutdown command readback and timed completion; physical SIM timing UNKNOWN')
                        if p.sim_retry_policy == 'virtual-no-response':
                            self.board.sim_startup.configure_repeated_retry_epochs(enabled=True)
                            self.opaque_sim_retry_status.configure_repeated_reads(enabled=True)
                            self.virtual_sim_initial_retries = VirtualSIMInitialRetries(self.firmware.data,
                                memory_read=self.read, diagnostic_memory_read=self.diagnostic_memory_read,
                                registers=lambda n: self.cpu.reg(n),
                                sim_snapshot=self.board.sim_startup.snapshot,
                                retry_snapshot=self.board.sim_startup.retry_configuration_snapshot,
                                retry_status_snapshot=self.opaque_sim_retry_status.snapshot,
                                first_shutdown_snapshot=self.virtual_sim_deactivation.snapshot,
                                diagnostics=self.opaque_sim_diagnostics,
                                clock=self.device_clock, on_irq=self.sim_irq_changed,
                                on_write=self.board.sim_startup.record_external_retry_epoch_write,
                                on_epoch_complete=self.board.sim_startup.finish_retry_epoch,
                                instructions_per_qbit=p.tdma_divisor, enabled=True)
                            self.trace('boot', 'virtual_sim_initial_retry_policy', classification='EMULATOR POLICY',
                                scope='exactly three further initial no-response/shutdown epochs; physical card and timing UNKNOWN')
                    start, end = self.opaque_sim_diagnostics.unknown_range
                    self.uc.hook_add(UC_HOOK_MEM_READ, self.observe_sim_diagnostic_read,
                                     begin=start - 63, end=end - 1)
                    self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_sim_diagnostic_write,
                                     begin=start - 63, end=end - 1)
                    self.uc.hook_add(UC_HOOK_CODE, self.observe_sim_diagnostic_fetch,
                                     begin=start - 3, end=end - 1)
                    self.trace('boot', 'virtual_sim_no_atr_policy', classification='EMULATOR POLICY',
                        scope='one virtual command readback and timed no-response failure; physical card and timing UNKNOWN')
                elif p.sim_policy == 'virtual-card':
                    self.virtual_sim_card = VirtualSIMCard(self.firmware.data,
                        memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                        sim_snapshot=self.board.sim_startup.snapshot,
                        second_status_snapshot=self.opaque_sim_status_second.snapshot,
                        clock=self.device_clock, on_irq=self.sim_irq_changed,
                        on_activation=self.board.sim_startup.record_external_control_write,
                        dma_snapshot=lambda: self.sim_dma.snapshot(),
                        shutdown_cleanup=lambda: (self.opaque_afe_final_shutdown_clear.snapshot()
                            if self.profile.shutdown_final_policy == 'virtual-resource99-final-off'
                            and self.opaque_afe_final_shutdown_clear is not None else None),
                        card_profile=p.sim,
                        instructions_per_qbit=p.tdma_divisor, enabled=True)
                    self.sim_dma = SIMDMAChannel(self.firmware.data,
                        memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                        card_snapshot=self.virtual_sim_card.snapshot, idle_snapshot=self.board.dma.snapshot,
                        clock=self.device_clock, card_transmit=self.virtual_sim_card.accept_dma_transmit,
                        on_start=self.board.dma.record_external_transfer_start,
                        receive_port=self.virtual_sim_card.dma_receive_port, memory_write=self.write,
                        byte_delay=lambda: self.virtual_sim_card._byte_delay, enabled=True)
                    self.opaque_sim_t0_diagnostics = OpaqueSIMT0Diagnostics(self.firmware.data,
                        memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                        card_snapshot=self.virtual_sim_card.snapshot, dma_snapshot=self.sim_dma.snapshot, enabled=True)
                    start, end = self.opaque_sim_t0_diagnostics.unknown_range
                    self.uc.hook_add(UC_HOOK_MEM_READ, self.observe_sim_t0_diagnostic_read,
                                     begin=start - 63, end=end - 1)
                    self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_sim_t0_diagnostic_write,
                                     begin=start - 63, end=end - 1)
                    self.uc.hook_add(UC_HOOK_CODE, self.observe_sim_t0_diagnostic_fetch,
                                     begin=start - 3, end=end - 1)
                    self.trace('boot', 'virtual_sim_card_policy', classification='EMULATOR POLICY',
                        scope='local synthetic TEST SIM via native controller; fresh cold activation required; no network')
                self.opaque_dsp_masked_echo = OpaqueDSPMaskedFieldEcho(self.firmware.data, enabled=True,
                    memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                    word_known_mask=self.board.sherif.word_known_mask,
                    known_words=lambda: self.board.sherif.known_words,
                    sherif_snapshot=self.board.sherif.snapshot,
                    calibration_snapshot=self.dsp_calibration.snapshot)
            start, end = self.opaque_dsp_debug_cache.unknown_range
            self.uc.hook_add(UC_HOOK_MEM_READ, self.observe_dsp_debug_cache_read, begin=start - 63, end=end - 1)
            self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_dsp_debug_cache_write, begin=start - 63, end=end - 1)
            self.uc.hook_add(UC_HOOK_CODE, self.observe_dsp_debug_cache_fetch, begin=start - 3, end=end - 1)
            start, end = self.opaque_bfe_backup.unknown_range
            self.uc.hook_add(UC_HOOK_MEM_READ, self.observe_bfe_shadow_read, begin=start - 63, end=end - 1)
            self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_bfe_shadow_write, begin=start - 63, end=end - 1)
            self.uc.hook_add(UC_HOOK_CODE, self.observe_bfe_shadow_fetch, begin=start - 3, end=end - 1)
        self.interrupts = InterruptController()
        self.external_interrupts = ExternalInterrupts(p.external_pin_levels)
        if p.variant == UNLOCKED_VARIANT and self.board.afe is not None:
            self.voice_afe_requests = VoiceAFERequests(self.firmware.data, self.board.config,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                device_clock=self.device_clock, enabled=p.mode == 'ui-first')
            if self.board.sherif is not None:
                self.opaque_voice_limiter_bit0 = OpaqueVoiceLimiterBit0Set(self.firmware.data,
                    memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                    cpsr=lambda: self.cpu.cpsr, voice_snapshot=self.voice_afe_requests.snapshot,
                    wt_stop_snapshot=self.voice_limiter_stop_snapshot,
                    sherif_snapshot=self.board.sherif.snapshot,
                    word_known_mask=self.board.sherif.word_known_mask,
                    record_partial=self.board.sherif.record_voice_limiter_bit0_set,
                    enabled=p.mode == 'ui-first')
        self.virtual_headset = VirtualHeadset(self.firmware.data,
            memory_read=self.read, eint_snapshot=self.external_interrupts.snapshot,
            native_irq_line=self.native_irq_line, set_irq_level=self.publish_headset_irq,
            device_clock=self.device_clock,
            enabled=(p.variant == UNLOCKED_VARIANT and p.mode == 'ui-first'
                     and p.boot_inputs and p.interrupts)) if p.variant == UNLOCKED_VARIANT else None
        if self.virtual_headset is not None and self.board.afe is not None:
            self.voice_analog_bias_request = VoiceAnalogBiasRequest(self.firmware.data,
                self.board.config, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                headset_snapshot=self.virtual_headset.snapshot, device_clock=self.device_clock,
                enabled=self.virtual_headset.enabled)
            if self.analog_audio_power_request is not None:
                self.headset_route_analog_ff_request = HeadsetRouteAnalogFFRequest(self.firmware.data,
                    memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                    bias_snapshot=self.voice_analog_bias_request.snapshot,
                    headset_snapshot=self.virtual_headset.snapshot,
                    analog_power_snapshot=self.analog_audio_power_request.snapshot,
                    device_clock=self.device_clock, enabled=self.virtual_headset.enabled)
        if (p.variant == UNLOCKED_VARIANT and self.board.afe is not None
                and self.analog_audio_power_request is not None and self.audio_runtime_epochs is not None):
            self.voice_dac_route_requests = VoiceDACRouteRequests(self.firmware.data,
                self.board.config, memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                source_snapshot=self.voice_dac_route_source_snapshot,
                analog_power_snapshot=self.analog_audio_power_request.snapshot,
                record_analog_request=self.analog_audio_power_request.record_voice_dac_route_request,
                device_clock=self.device_clock, enabled=p.mode == 'ui-first')
            self.opaque_voice_analog_nonzero_read = OpaqueVoiceAnalogNonzeroRead(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                source_snapshot=self.voice_analog_nonzero_source_snapshot,
                authored_word=self.voice_analog_authored_word,
                device_clock=self.device_clock, enabled=p.mode == 'ui-first')
            self.opaque_voice_dac_shutdown = OpaqueVoiceDACShutdown(self.firmware.data,
                memory_read=self.read, registers=self.cpu.reg, cpsr=self.voice_dac_shutdown_cpsr,
                source_snapshot=self.voice_dac_shutdown_source_snapshot,
                authored_word=self.voice_analog_authored_word,
                record_zero=self.analog_audio_power_request.record_voice_dac_shutdown_zero,
                device_clock=self.device_clock, enabled=p.mode == 'ui-first')
            self.opaque_vapdn_route_update = OpaqueVAPDNRouteUpdate(self.firmware.data,
                memory_read=self.read, registers=self.cpu.reg, cpsr=self.vapdn_route_update_cpsr,
                source_snapshot=self.vapdn_route_update_source_snapshot,
                authored_word=self.vapdn_authored_word,
                device_clock=self.device_clock, enabled=p.mode == 'ui-first')
            self.virtual_voice_audio_off_zero = VirtualVoiceAudioOffZero(self.firmware.data,
                memory_read=self.read, registers=self.cpu.reg, cpsr=self.voice_audio_off_cpsr,
                source_snapshot=self.voice_audio_off_source_snapshot,
                authored_word=self.voice_analog_authored_word,
                device_clock=self.device_clock,
                enabled=p.voice_audio_off_policy != 'strict')
            self.opaque_voice_afe_off_clear = OpaqueVoiceAFEOffClear(self.firmware.data,
                memory_read=self.read, registers=self.cpu.reg, cpsr=self.voice_audio_off_cpsr,
                source_snapshot=self.voice_afe_off_source_snapshot,
                authored_word=self.voice_afe_off_authored_word,
                record_clear=self.board.afe.record_voice_audio_off_clear,
                device_clock=self.device_clock, enabled=True)
            if self.f1_exit_zero is not None:
                from .sim_call_audio_idle import GAME_POLICY

                self.f1_exit_idle = VirtualVoiceAudioOffZero(self.firmware.data,
                    memory_read=self.read, registers=self.cpu.reg, cpsr=self.voice_audio_off_cpsr,
                    source_snapshot=self.f1_exit_idle_source,
                    authored_word=self.voice_analog_authored_word, device_clock=self.device_clock,
                    enabled=p.voice_audio_off_policy in (GAME_POLICY, 'virtual-post-voice-zero'))
                self.f1_exit_clear = OpaqueVoiceAFEOffClear(self.firmware.data,
                    memory_read=self.read, registers=self.cpu.reg, cpsr=self.voice_audio_off_cpsr,
                    source_snapshot=self.f1_exit_clear_source, authored_word=self.voice_afe_off_authored_word,
                    record_clear=self.board.afe.record_game_exit_clear, device_clock=self.device_clock, enabled=True)
        if (isinstance(self.board.auxadc, VirtualAuxiliaryADC)
                and self.voice_analog_bias_request is not None and self.headset_route_analog_ff_request is not None):
            self.virtual_headset_adc_input = VirtualHeadsetADCInput(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                headset_snapshot=self.virtual_headset.snapshot,
                bias_snapshot=self.voice_analog_bias_request.snapshot,
                route_ff_snapshot=self.headset_route_analog_ff_request.snapshot,
                device_clock=self.device_clock, enabled=p.headset_adc_policy == 'virtual-headset-raw400')
            self.board.auxadc.configure_headset_inputs(self.virtual_headset_adc_input)
            if self.virtual_headset_adc_input.enabled:
                self.trace('boot', 'virtual_headset_adc_policy', classification='EXPLICIT VIRTUAL TEST INPUT',
                    raw_code=400, scope='one fresh native accessory conversion after its actual timing event',
                    physical_sensor_accuracy='UNKNOWN')
        self.keypad = Keypad(on_change=self.keypad_changed)
        self._installing_boot_power = False
        self._pending_contact_irq = False
        self.native_key_events = deque(maxlen=256)
        self.native_key_event_count = 0
        self.native_security_calls = deque(maxlen=8)
        self.native_security_call_count = 0
        self.uarts = UARTController()
        self.rtc = RTCRegisters(reset_values={0x8021005C: p.power_cause})
        self.security = create_security_engine(p, self.firmware.data)
        if self.security.replay is not None:
            self.trace('boot', 'external_security_compatibility_replay',
                       classification='EMULATOR POLICY', authentic_plaintext='NOT ESTABLISHED',
                       cipher_algorithm='UNKNOWN', **self.security.replay.metadata())
        self.boot_power_installed = False
        self.boot_power_contact = None
        self.downloads = DownloadPorts()
        self.gpio = GPIO(p.gpio_input0, p.gpio_input1)
        if p.fm_serial_policy == 'virtual-no-ack':
            self.virtual_fm_no_ack = VirtualFMNoAck(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                gpio_snapshot=self.gpio.snapshot, mmio_history=lambda: list(self.board.gpio_accesses),
                enabled=True)
            self.virtual_fm_no_ack.configure_startup_rmw_probes(enabled=True)
            self.virtual_fm_no_ack.configure_remaining_startup_probes(enabled=True)
            self.virtual_fm_id_no_ack = VirtualFMIDNoAck(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                gpio_snapshot=self.gpio.snapshot, mmio_history=lambda: list(self.board.gpio_accesses),
                legacy_snapshot=self.virtual_fm_no_ack.trace_snapshot, enabled=True)
            from unicorn.arm_const import UC_ARM_REG_SPSR
            self.fm_irq_spill = FMIRQSpillRestore(self.firmware.data,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                cpsr=lambda: self.cpu.cpsr, spsr=lambda: self.uc.reg_read(UC_ARM_REG_SPSR),
                last_exception=lambda: self.cpu.last_exception,
                fm_owner=lambda: self.virtual_fm_no_ack, active_control=lambda: self._active_opaque_control,
                gpio_snapshot=self.gpio.snapshot, sim_diagnostics=lambda: self.opaque_sim_t0_diagnostics,
                enabled=True)
            # The active opaque hook covers all IRQ writes. These narrow hooks
            # retain spill authority after the foreground extractor has retired.
            for first, last in self.fm_irq_spill.guarded_word_ranges:
                self.uc.hook_add(UC_HOOK_MEM_READ, self.observe_fm_irq_read, begin=first-63, end=last+3)
                self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_fm_irq_persistent_write, begin=first-63, end=last+3)
                self.uc.hook_add(UC_HOOK_CODE, self.observe_fm_irq_fetch, begin=first-3, end=last+3)
            self.trace('boot', 'virtual_fm_no_ack_policy', classification='EMULATOR POLICY',
                scope='guarded native FM address probes use virtual non-acknowledgment; physical tuner UNKNOWN')
            self.trace('boot', 'virtual_fm_id_no_ack_policy', classification='EMULATOR POLICY',
                scope='six guarded generic ID address failures after 375 complete legacy probes; no tuner data')
        self.frame_events = deque(maxlen=64)
        self.first_frame = None
        self.display = LCDFrameCapture(self.read, p.frame_width, p.frame_height, p.coordinate_bias,
                                       on_frame=self.frame_received)
        self.lcd = LCDController(self.capture_transfer if p.capture_frames else None)
        self.timers = GPTTimers(self.device_clock, instructions_per_tick=p.instructions_per_tick)
        self.tdma_clock = (TDMAClock(self.device_clock, instructions_per_qbit=p.tdma_divisor,
                                     timed_events=p.mode == 'ui-first',
                                     on_irq=self.tdma_irq_changed if p.mode == 'ui-first' else None,
                                     on_event=self.tdma_event if p.mode == 'ui-first' else None)
                           if p.variant == UNLOCKED_VARIANT else None)
        self.bsi = (BSIRegisters(boot_data=p.bsi_boot_data, boot_aux=p.bsi_boot_aux,
                                on_transmit=self.bsi_transmitted,
                                tdma_enable_snapshot=(lambda: {address: self.board.config.get(address)
                                    for address in (0x80200158, 0x8020015C)})
                                    if p.mode == 'ui-first' and p.startup_config else None,
                                tdma_timing_snapshot=(self.tdma_clock.snapshot
                                    if p.mode == 'ui-first' and p.startup_config else None))
                    if p.variant == UNLOCKED_VARIANT else None)
        self.apc = APCRegisters() if p.variant == UNLOCKED_VARIANT else None
        self.afc = AFCRegisters() if p.variant == UNLOCKED_VARIANT else None
        self.bpi = (BPIRegisters(enable_registers=p.mode == 'ui-first', machine=self)
                    if p.variant == UNLOCKED_VARIANT else None)
        if p.variant == UNLOCKED_VARIANT and p.frame_control_policy == 'virtual-input':
            self.dsp_runtime_request = DSPRuntimeRequestCapture(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                peer_snapshot=self.board.dsp_peer.snapshot, bsi_snapshot=self.bsi.snapshot,
                bpi_snapshot=self.bpi.snapshot,
                tdma_enable_snapshot=lambda: {address: self.board.config.get(address)
                    for address in (0x80200158, 0x8020015C)}, enabled=True,
                configuration_snapshot=(self.board.dsp_configuration.snapshot
                    if self.dsp_calibration is not None else None),
                fresh_mode_readback=(self.dsp_calibration.read_override
                    if self.dsp_calibration is not None else None),
                allow_second_batch=p.frame_control_repeat_policy == 'verified-requests',
                allow_job_batches=p.frame_control_repeat_policy == 'verified-requests')
        if p.receive_policy == 'virtual-underflow':
            self.virtual_receive_underflow = VirtualReceiveUnderflowInputs(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                request_snapshot=self.dsp_runtime_request.snapshot,
                timing_snapshot=self.tdma_clock.snapshot, device_clock=self.device_clock, enabled=True)
            self.trace('boot', 'virtual_receive_underflow_policy', classification='EMULATOR POLICY',
                scope='one guarded nine-word underflow test pass; no physical measurements, DSP completion or deferred-slot input')
        if p.deferred_receive_policy == 'virtual-underflow':
            self.virtual_deferred_receive_underflow = VirtualDeferredReceiveUnderflowInputs(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                request_snapshot=self.dsp_runtime_request.snapshot,
                initial_policy_snapshot=self.virtual_receive_underflow.snapshot,
                timing_snapshot=self.tdma_clock.snapshot, marker_snapshot=self.virtual_frame_marker.snapshot,
                device_clock=self.device_clock, enabled=True)
            self.trace('boot', 'virtual_deferred_receive_underflow_policy', classification='EMULATOR POLICY',
                scope='one guarded deferred triplet; older batch slot3 only; no physical RF or DSP completion')
        if p.receive_job_policy == 'virtual-underflow':
            self.virtual_receive_job_underflow = VirtualReceiveJobUnderflowInputs(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                request_query=self.dsp_runtime_request.request_snapshot_for,
                initial_policy_snapshot=self.virtual_receive_underflow.snapshot,
                deferred_policy_snapshot=self.virtual_deferred_receive_underflow.snapshot,
                marker_snapshot=self.virtual_frame_marker.snapshot,
                afe_start_snapshot=lambda: self.afe_pending_audio_start.snapshot(),
                vbi_notification_snapshot=lambda: self.vbi_pending_audio_notification.snapshot(),
                timing_snapshot=self.tdma_clock.snapshot, device_clock=self.device_clock, enabled=True)
            self.trace('boot', 'virtual_receive_job_underflow_policy', classification='EMULATOR POLICY',
                scope='guarded zero test triplets for captured logical requests5..2740 of job444CC; no physical RF or DSP completion')
            self.native_receive_job_cancellation = NativeReceiveJobCancellation(self.firmware.data,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                request_snapshot=self.dsp_runtime_request.snapshot,
                initial_snapshot=self.virtual_receive_underflow.snapshot,
                deferred_snapshot=self.virtual_deferred_receive_underflow.snapshot,
                receive_snapshot=self.virtual_receive_job_underflow.snapshot,
                bpi_snapshot=self.bpi.snapshot, device_clock=self.device_clock, enabled=True)
            cancellation_snapshot = lambda: self.native_receive_job_cancellation.snapshot()
            self.dsp_runtime_request.configure_cancellation_snapshot(cancellation_snapshot)
            self.virtual_receive_job_underflow.configure_cancellation_snapshot(cancellation_snapshot)
            if self.opaque_dsp_bit0_control is not None:
                self.opaque_dsp_bit0_control.configure_cancelled_receive_context(lambda: dict(
                    cancellation=self.native_receive_job_cancellation.snapshot(),
                    requests=self.dsp_runtime_request.snapshot(),receive=self.virtual_receive_job_underflow.snapshot()))
            receipt = self.native_receive_job_cancellation
            self._receive_cancellation_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
                self.observe_receive_cancellation_instruction, begin=pc, end=pc) for pc in receipt.hook_pcs]
            self._receive_cancellation_write_hooks = [self.uc.hook_add(UC_HOOK_MEM_WRITE,
                self.observe_receive_cancellation_store, begin=begin-63, end=end)
                for begin,end in receipt.ordinary_write_ranges]
            self.dsp_runtime_request_epoch = DSPRuntimeRequestEpoch(self.firmware.data,
                memory_read=self.diagnostic_memory_read,registers=lambda n:self.cpu.reg(n),
                peer_snapshot=self.board.dsp_peer.snapshot,
                bsi_snapshot=self.bsi.receive_snapshot, bpi_snapshot=self.bpi.snapshot,
                tdma_enable_snapshot=lambda:{address:self.board.config.get(address) for address in(0x80200158,0x8020015C)},
                original_request_snapshot=self.dsp_runtime_request.snapshot,
                cancellation_snapshot=self.native_receive_job_cancellation.snapshot,
                original_receive_snapshot=self.virtual_receive_job_underflow.snapshot,
                device_clock=self.device_clock,enabled=True,
                input_enabled=p.receive_job2_policy=='virtual-underflow-job2',
                output_limit=2740 if p.receive_job2_policy=='virtual-underflow-job2' else 4,
                timing_snapshot=self.tdma_clock.snapshot,marker_snapshot=self.virtual_frame_marker.snapshot,
                audio_stop_snapshot=self.receive_audio_stop_snapshot,
                audio_program_snapshot=self.receive_audio_program_snapshot)
            self._receive_request_epoch_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
                self.observe_receive_request_epoch_instruction,begin=pc,end=pc)
                for pc in self.dsp_runtime_request_epoch.hook_pcs]
            self.virtual_receive_job_underflow.configure_following_requests_snapshot(self.dsp_runtime_request_epoch.initial_output_snapshot)
        self.flash = NorFlash(p.manufacturer_id, p.device_id,
            writable_regions=((0x3A0000, 0x3F8000),) if p.variant == UNLOCKED_VARIANT else (),
            erase_sectors=NATIVE_ERASE_SECTORS if p.variant == UNLOCKED_VARIANT else (),
            secsi_regions=((0x100, unlocked_virtual_identity(self.firmware.data)),)
                if p.variant == UNLOCKED_VARIANT and p.nvram_policy == 'virtual' else (),
            secsi_policy='EMULATOR POLICY: virtual test identity from external native prefix and native check digit'
                if p.variant == UNLOCKED_VARIANT and p.nvram_policy == 'virtual' else None)
        self.flash_bus = FlashBus(self, self.flash) if p.nor_identification else None
        if p.otp_marker_policy == 'virtual-unprovisioned':
            self.virtual_otp_marker = VirtualOTPMarkerInput(self.firmware.data,
                memory_read=self.read, registers=lambda n: self.cpu.reg(n),
                flash_snapshot=self.flash.snapshot, enabled=True)
            self.trace('boot', 'virtual_otp_provisioning_marker', classification='EMULATOR POLICY',
                scope='one guarded logical offset0A byteFF; physical provisioning marker UNKNOWN')
        if (p.variant == UNLOCKED_VARIANT and p.frame_control_policy == 'virtual-input'
                and self.board.dma is not None and self.flash_bus is not None):
            idle_bus_snapshot = lambda: dict(coherent_memory=True,
                dma=self.board.dma.snapshot(), flash=self.flash.snapshot(),
                pending_flash_restores=len(self.flash_bus.pending))
            self.opaque_idle_emi_fence = OpaqueIdleEMIFenceRead(self.firmware.data,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                bus_snapshot=idle_bus_snapshot, enabled=True)
            self.opaque_idle_emi_recovery = OpaqueIdleEMIRecoveryRead(self.firmware.data,
                memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                bus_snapshot=idle_bus_snapshot, enabled=True)
            if self.virtual_sim_card is not None and self.sim_dma is not None:
                completed_dma_callbacks = dict(dma_snapshot=self.board.dma.snapshot,
                    sim_dma_snapshot=self.sim_dma.snapshot, card_snapshot=self.virtual_sim_card.snapshot,
                    registers=lambda n: self.cpu.reg(n), instruction_clock=self.instruction_clock,
                    device_clock=self.device_clock, enabled=True)
                self.sim_dma_status_receipt = NativeSIMDMAStatusReceipt(self.firmware.data,
                    **completed_dma_callbacks)
                self.sim_t0_publication_receipt = NativeSIMT0PublicationReceipt(self.firmware.data,
                    dma_snapshot=self.board.dma.snapshot, sim_dma_snapshot=self.sim_dma.snapshot,
                    card_snapshot=self.virtual_sim_card.snapshot, instruction_clock=self.instruction_clock,
                    device_clock=self.device_clock, enabled=True)
                self.virtual_sim_card._publication_observer = self.sim_t0_publication_receipt.observe_publication
                self.opaque_completed_sim_dma_fence = OpaqueCompletedSIMDMAEMIFence(self.firmware.data,
                    **completed_dma_callbacks, memory_read=self.diagnostic_memory_read,
                    bus_snapshot=idle_bus_snapshot, status_snapshot=self.sim_dma_status_receipt.snapshot)
                self.retired_sim_dma_status_receipt = NativeRetiredSIMDMAStatusReceipt(self.firmware.data,
                    **completed_dma_callbacks, memory_read=self.diagnostic_memory_read)
                self.opaque_retired_sim_dma_fence = OpaqueRetiredSIMDMAEMIFence(self.firmware.data,
                    **completed_dma_callbacks, memory_read=self.diagnostic_memory_read,
                    bus_snapshot=idle_bus_snapshot, status_snapshot=self.retired_sim_dma_status_receipt.snapshot)
            self.map_device(0x24000000, 0x1000, self.board,
                'exact discarded native IDLE EMI fence; reserved memory remains unsupported')
            if p.clock_setup:
                self.idle_sleep = MCUIdleSleep(self.firmware.data,
                    memory_read=self.diagnostic_memory_read, registers=lambda n: self.cpu.reg(n),
                    clock=self.device_clock, enabled=True)
                self.sleep_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.sleep_boundary)
                if self.sim_dma_status_receipt is not None and self.opaque_completed_sim_dma_fence is not None:
                    if self.tdma_clock is not None:
                        self.opaque_retired_sim_dma_irq_fence = OpaqueRetiredSIMDMAIRQFence(self.firmware.data,
                            **completed_dma_callbacks, memory_read=self.diagnostic_memory_read,
                            bus_snapshot=idle_bus_snapshot, status_snapshot=self.retired_sim_dma_status_receipt.snapshot,
                            idle_fence_snapshot=self.opaque_retired_sim_dma_fence.snapshot,
                            idle_sleep_snapshot=self.idle_sleep.snapshot, irq_snapshot=self.interrupts.snapshot,
                            tdma_snapshot=self.tdma_clock.snapshot, timers_snapshot=self.timers.snapshot)
                    self.opaque_published_sim_dma_irq_fence = OpaquePublishedSIMDMAIRQFence(self.firmware.data,
                        **completed_dma_callbacks, memory_read=self.diagnostic_memory_read,
                        bus_snapshot=idle_bus_snapshot, status_snapshot=self.sim_dma_status_receipt.snapshot,
                        idle_fence_snapshot=self.opaque_completed_sim_dma_fence.snapshot,
                        idle_sleep_snapshot=self.idle_sleep.snapshot, irq_snapshot=self.interrupts.snapshot,
                        publication_snapshot=self.sim_t0_publication_receipt.snapshot)
                    self.opaque_completed_sim_dma_irq_fence = OpaqueCompletedSIMDMAIRQFence(self.firmware.data,
                        **completed_dma_callbacks, memory_read=self.diagnostic_memory_read,
                        bus_snapshot=idle_bus_snapshot, status_snapshot=self.sim_dma_status_receipt.snapshot,
                        idle_fence_snapshot=self.opaque_completed_sim_dma_fence.snapshot,
                        idle_sleep_snapshot=self.idle_sleep.snapshot, irq_snapshot=self.interrupts.snapshot)
                    if self.tdma_clock is not None:
                        self.opaque_pending_sim_dma_irq_fence = OpaquePendingSIMDMAIRQFence(self.firmware.data,
                            **completed_dma_callbacks, memory_read=self.diagnostic_memory_read,
                            bus_snapshot=idle_bus_snapshot, status_snapshot=self.sim_dma_status_receipt.snapshot,
                            idle_fence_snapshot=self.opaque_completed_sim_dma_fence.snapshot,
                            idle_sleep_snapshot=self.idle_sleep.snapshot, irq_snapshot=self.interrupts.snapshot,
                            tdma_snapshot=self.tdma_clock.snapshot)
        self.map_device(0x80010000, 0x1000, self.board, 'bootstrap remap controller')
        self.map_device(0x80040000, 0x1000, self.board, 'bootstrap unlock register')
        self.map_device(0x80000000, 0x1000, self.board, 'hardware identity')
        self.map_device(0x8000F000, 0x1000, self.board, 'hardware identity flags')
        self.map_device(0x80170000, 0x1000, self.board, 'observed mixed-width configuration')
        self.map_device(0x80200000, 0x1000, self.board, 'observed boot seed conversion')
        self.map_device(0x80500000, 0x1000, self.board, 'observed board initialization')
        self.map_device(0x80020000, 0x1000, self.board, 'native interrupt controller')
        if p.variant == UNLOCKED_VARIANT and p.startup_config:
            self.map_device(0x80030000, 0x1000, self.board, 'documented DMA configuration; transfers unsupported')
            self.map_device(0x80220000, 0x1000, self.board, 'bounded BSI data latches; transfers unsupported')
            self.map_device(0x80400000, 0x1000, self.board, 'bounded passive audio configuration; active operations unsupported')
            self.map_device(0x80410000, 0x1000, self.board, 'bounded passive BFE configuration; calibration and samples unsupported')
            self.map_device(0x80250000, 0x1000, self.board, 'passive APC mode configuration; DAC operations unsupported')
            self.map_device(0x80240000, 0x1000, self.board, 'AFC digital configuration/code; analog response unsupported')
            self.map_device(0x80230000, 0x1000, self.board, 'MCU-authored BPI digital configuration; RF events unsupported')
        self.map_device(0x80070000, 0x1000, self.board, 'observed I2C startup latches')
        for address in (0x50000000, 0x80300000, 0x80310000, 0x80320000):
            self.map_device(address, 0x1000, self.board, 'observed startup configuration')
        if self.board.dsp_peer is not None:
            self.map_device(0x58000000, 0x1000, self.board, 'virtual DSP boot-control peer; algorithms unsupported')
            self.map_device(0x60100000, 0x1000, self.board, 'guarded nonessential DSP boot word; other data unknown')
            self.map_device(0x68107000, 0x1000, self.board, 'bounded native DSP bridge writes; reads/results unsupported')
            self.map_device(0x68216000, 0x1000, self.board, 'bounded native DSP data-page writes; reads/results unsupported')
            self.map_device(0x68217000, 0x1000, self.board, 'bounded native DSP data-page parameter writes; reads/results unsupported')
        for address in (0x6000F000, 0x60310000, 0x6800F000, 0x68310000):
            self.map_device(address, 0x1000, self.board, 'bounded native download port')
        self.map_device(0x80120000, 0x1000, self.board, 'observed GPIO configuration and straps')
        self.map_device(0x80110000, 0x1000, self.board, 'native keypad contacts')
        if self.board.sim_startup is not None:
            self.map_device(0x80140000, 0x1000, self.board,
                'SIM disabled interrupt-enable latch; card/status/ATR remain unsupported')
        for address in (0x90000000, 0x90009000):
            self.map_device(address, 0x1000, self.board, 'native LCD controller and byte ports')
        for address in (0x80100000, 0x80150000, 0x80160000, 0x80210000, 0x80270000):
            self.map_device(address, 0x1000, self.board, 'observed peripheral startup controls')
        for address in (0x80130000, 0x80180000):
            self.map_device(address, 0x1000, self.board, 'native UART configuration and FIFOs')
        if p.assert_bootstrap:
            def check(uc, address, width, user):
                (assert_unlocked_bootstrap if p.variant == UNLOCKED_VARIANT else assert_bootstrap)(self)
            self.uc.hook_add(UC_HOOK_CODE, check,
                begin=p.image_base + 0x1450, end=p.image_base + 0x1450)
        key_observer_offset = 0x1F1B6 if p.variant == UNLOCKED_VARIANT else 0x1F0AA
        self.uc.hook_add(UC_HOOK_CODE, self.observe_native_key,
                         begin=p.image_base + key_observer_offset, end=p.image_base + key_observer_offset)
        assertion_offset = 0x1D3EAC if p.variant == UNLOCKED_VARIANT else 0x1D4108
        self.uc.hook_add(UC_HOOK_CODE, self.native_assertion,
                         begin=p.image_base + assertion_offset, end=p.image_base + assertion_offset)
        if self.variant_metadata is not None or self.firmware_sha256 == FIRMWARE_SHA256:
            security_entry = p.image_base + WRAPPERS[p.variant][0]
            self.uc.hook_add(UC_HOOK_CODE, self.observe_native_security,
                             begin=security_entry, end=security_entry)
        self.task_evidence = NativeTaskEvidence(self) if p.variant == UNLOCKED_VARIANT else None
        if self.task_evidence is not None:
            for task_pc in self.task_evidence.hook_pcs:
                self.uc.hook_add(UC_HOOK_CODE, self.observe_native_task, begin=task_pc, end=task_pc)
        self.queue_evidence = NativeQueueEvidence(self) if p.variant == UNLOCKED_VARIANT else None
        if self.queue_evidence is not None:
            for queue_pc in self.queue_evidence.hook_pcs:
                self.uc.hook_add(UC_HOOK_CODE, self.observe_native_queue, begin=queue_pc, end=queue_pc)
        self.install_shutdown_sim_off_probe()
        self.install_virtual_rtc_power_off()
        self.trace('boot', 'profile', firmware_sha256=self.firmware_sha256,
                   settings=p.snapshot(), cpu_revision='UNKNOWN',
                   backend_policy='ARMv5+ compatible execution hypothesis')

    def observe_receive_cancellation_instruction(self, uc, address, width, user):
        owner = self.native_receive_job_cancellation
        if owner is not None and self._check_opaque(owner.observe_instruction, address):
            self.trace('boot', 'native_receive_job_cancellation', **owner.snapshot())

    def observe_receive_request_epoch_instruction(self, uc, address, width, user):
        owner = self.dsp_runtime_request_epoch
        if owner is not None and self._check_opaque(owner.observe_instruction,address):
            self.trace('boot','native_replacement_dsp_request_commit',**owner.trace_snapshot())

    def observe_receive_cancellation_store(self, uc, access, address, width, value, user):
        owner = self.native_receive_job_cancellation
        if owner is not None:
            self._check_opaque(owner.observe_native_store, address, width, value,
                pc=self.cpu.reg(15), sp=self.cpu.reg(13))

    def latest_native_audio_operation(self):
        """Retain the actual most recent completed producer, never the unissued next job."""
        if self.audio_runtime_epochs is not None:
            for epoch in reversed(self.audio_runtime_epochs.epochs):
                operation = epoch.program._operation.snapshot()
                if epoch.program.snapshot().get('completed') is True and operation.get('completed') is True:
                    return dict(cycle_serial=epoch.program.cycle_serial, operation=operation)
        seed = self.native_audio_programming_cycle
        if seed is not None and seed.snapshot().get('completed') is True:
            operation = seed._operation.snapshot()
            if operation.get('completed') is True:
                return dict(cycle_serial=4, operation=operation)
        return None

    def install_commanded_shutdown_policy(self):
        """Construct only unissued host owners after an explicit prospective policy choice."""
        from .opaque_afe_shutdown_clear import OpaqueAFEShutdownClear
        if (self.profile.shutdown_policy != 'virtual-commanded-off' or self.audio_runtime_epochs is None
                or self.virtual_commanded_off is not None or self.opaque_afe_shutdown_clear is not None):
            raise ValueError('Commanded shutdown requires its explicit profile and fresh independent owners')
        policy = VirtualCommandedOffInput(self.firmware.data,
            memory_read=self.read, registers=lambda n: self.cpu.reg(n),
            shutdown_zero_snapshot=self.analog_shutdown_queued_zero.snapshot,
            stop_snapshot=lambda: self.audio_runtime_epochs.active.stop.snapshot(),
            off_snapshot=lambda: self.audio_runtime_epochs.active.off.snapshot(),
            shutdown_snapshot=lambda: self.audio_runtime_epochs.active.shutdown.snapshot(),
            program_snapshot=lambda: self.audio_runtime_epochs.active.program.snapshot(),
            tone_snapshot=lambda: self.audio_runtime_epochs.active.tone.snapshot(),
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            authored_power_word=lambda: self.board.afe.backing.get(0x80500208),
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,
            latest_operation_snapshot=self.latest_native_audio_operation,
            power_snapshot=self.board.power_gates.snapshot, device_clock=self.device_clock, enabled=True)
        clear = OpaqueAFEShutdownClear(self.firmware.data, self.board.afe.backing,
            memory_read=self.read, registers=lambda n: self.cpu.reg(n),
            virtual_off_snapshot=policy.snapshot, latest_operation_snapshot=self.latest_native_audio_operation,
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            afe_start_snapshot=self.afe_pending_audio_start.snapshot, enabled=True)
        program = NativeShutdownAudioProgramming(self.firmware.data, self.board.afe.backing,
            memory_read=self.read, registers=lambda n:self.cpu.reg(n),
            previous_programming_snapshots=lambda:self.native_audio_programming_epoch._previous(),
            stop_snapshot=lambda:self.audio_runtime_epochs.active.stop.snapshot(),
            off_snapshot=lambda:self.audio_runtime_epochs.active.off.snapshot(),
            analog_shutdown_snapshot=lambda:self.audio_runtime_epochs.active.shutdown.snapshot(),
            shutdown_zero_snapshot=self.analog_shutdown_queued_zero.snapshot,
            virtual_off_snapshot=policy.snapshot, afe_clear_snapshot=clear.snapshot,
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,
            sherif_snapshot=self.board.sherif.snapshot, sherif_words=lambda:dict(self.board.sherif.known_words),
            sherif_write_count=lambda:self.board.sherif.counts['writes'], device_clock=self.device_clock,
            enabled=True)
        self.virtual_commanded_off, self.opaque_afe_shutdown_clear = policy, clear
        self.shutdown_audio_programming = program
        clear.configure_native_successor(program.operation_authority)
        self.install_shutdown_audio_start_policy()
        self.native_shutdown_lifecycle = NativeShutdownLifecycle(self.firmware.data,
            memory_read=self.read, registers=lambda n:self.cpu.reg(n), device_clock=self.device_clock,
            rtc_snapshot=lambda:self.rtc.snapshot(), storage_snapshot=self.shutdown_storage_status,
            enabled=True)
        self._shutdown_lifecycle_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
            self.observe_shutdown_lifecycle_instruction, begin=pc, end=pc)
            for pc in self.native_shutdown_lifecycle.hook_pcs]
        self.install_shutdown_sim_off_probe()
        self.install_virtual_rtc_power_off()

    def install_virtual_rtc_power_off(self):
        """Cut the virtual board only after the complete native RTC request."""
        if (self.virtual_rtc_power_off is not None or self.native_shutdown_lifecycle is None
                or not hasattr(self, 'rtc')
                or self.profile.shutdown_final_policy != 'virtual-resource99-final-off'):
            return
        self.virtual_rtc_power_off = VirtualRTCPowerOff(self.firmware.data,
            memory_read=self.read, registers=lambda n: self.cpu.reg(n), cpsr=lambda: self.cpu.cpsr,
            lifecycle_snapshot=self.native_shutdown_lifecycle.snapshot, rtc_snapshot=self.rtc.snapshot,
            storage_snapshot=self.shutdown_storage_status, instruction_clock=self.instruction_clock,
            device_clock=self.device_clock, enabled=True)
        self._virtual_rtc_power_off_code_hook = self.uc.hook_add(UC_HOOK_CODE,
            self.observe_virtual_rtc_power_off, begin=RTC_POWER_OFF_PC, end=RTC_POWER_OFF_PC)

    @property
    def powered_off(self):
        owner = self.virtual_rtc_power_off
        return owner is not None and owner.powered_off

    def observe_virtual_rtc_power_off(self, uc, address, width, user):
        owner = self.virtual_rtc_power_off
        if owner is not None and self._check_opaque(owner.observe_instruction, address, width=width) and owner.powered_off:
            self.mark('POWER_OFF', classification='VIRTUAL BOARD POLICY',
                evidence='native NV/FS returns, idle storage and accepted RTC power-down request')
            self.pending = ('stop', 'POWER_OFF')
            self.trace('boot', 'virtual_rtc_power_off', **owner.snapshot())
            uc.emu_stop()

    def install_shutdown_sim_off_probe(self):
        """One initially unissued mask after both real parent controllers exist."""
        if (self.opaque_shutdown_sim_off_probe is not None or self.virtual_sim_initial_retries is None
                or self.opaque_afe_final_shutdown_clear is None or self.native_shutdown_lifecycle is None):
            return
        self.opaque_shutdown_sim_off_probe=OpaqueShutdownSIMOffProbe(self.firmware.data,
            memory_read=self.read,diagnostic_memory_read=self.diagnostic_memory_read,
            registers=lambda n:self.cpu.reg(n),sim_snapshot=self.board.sim_startup.snapshot,
            retry_snapshot=self.virtual_sim_initial_retries.snapshot,
            final_zero_snapshot=self.analog_shutdown_final_zero.snapshot,
            cleanup_snapshot=self.opaque_afe_final_shutdown_clear.snapshot,
            lifecycle_snapshot=self.native_shutdown_lifecycle.snapshot,enabled=True)

    def shutdown_audio_histories(self):
        """Actual independent prior owners, never a synthesized request view."""
        rows = self.audio_runtime_epochs.epochs
        return dict(stops=[owner.snapshot() for owner in (self.virtual_wt_stop_service,
            self.virtual_second_wt_stop_service,self.virtual_third_wt_stop_service,
            *(row.stop for row in rows))], starts=[owner.snapshot() for owner in (
            self.virtual_keytone_start,self.virtual_second_keytone_start,self.virtual_keytone_cycle,
            *(row.tone for row in rows[:-1]))], pending_start=rows[-1].tone.snapshot())

    def install_shutdown_audio_start_policy(self):
        """Select only a fresh Feeling_Off controller before its native idle read."""
        if self.profile.shutdown_audio_start_policy == 'strict':
            return
        if self.virtual_shutdown_audio_start is not None or self.shutdown_audio_programming is None:
            raise ValueError('Feeling_Off start requires its fresh independent programmed resource')
        self.virtual_shutdown_audio_start = VirtualShutdownAudioStart(self.firmware.data,
            memory_read=self.read,registers=lambda n:self.cpu.reg(n),
            authored_word=lambda:(self.board.sherif.known_words.get(0x5800041C),
                self.board.sherif.word_known_mask(0x5800041C)),
            sherif_snapshot=self.board.sherif.snapshot,sherif_write_count=lambda:self.board.sherif.counts['writes'],
            programming_snapshot=lambda:self.shutdown_audio_programming.snapshot(),
            prior_histories=self.shutdown_audio_histories,analog_power_snapshot=self.analog_audio_power_request.snapshot,
            shutdown_zero_snapshot=self.analog_shutdown_queued_zero.snapshot,
            virtual_off_snapshot=self.virtual_commanded_off.snapshot,afe_clear_snapshot=self.opaque_afe_shutdown_clear.snapshot,
            initial_ack_snapshot=self.virtual_initial_playback_ack.snapshot,
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,device_clock=self.device_clock,enabled=True)
        output=AnalogShutdownAudioFF(self.firmware.data,memory_read=self.read,registers=lambda n:self.cpu.reg(n),
            start_snapshot=lambda:self.virtual_shutdown_audio_start.snapshot(),
            programming_snapshot=lambda:self.shutdown_audio_programming.snapshot(),
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            shutdown_zero_snapshot=self.analog_shutdown_queued_zero.snapshot,
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,
            authored_power_word=lambda:self.board.afe.backing.get(0x80500208),
            record_output=self.analog_audio_power_request.record_shutdown_audio_ff,
            device_clock=self.device_clock,enabled=True)
        self.analog_shutdown_audio_ff=output
        self.virtual_shutdown_audio_start.configure_power_output(output.start_consumer_receipt)
        for owner in (self.analog_shutdown_queued_zero,self.virtual_commanded_off,self.shutdown_audio_programming,
                      self.opaque_afe_shutdown_clear):
            owner.configure_native_power_successor(output.retained_zero_authority)
        self.install_shutdown_wt_stop_policy()

    def shutdown_stop_history(self,kind,index):
        """Resolve real retained actors after normal dynamic epoch restore."""
        rows=self.audio_runtime_epochs.epochs
        if kind=='stop':
            fixed=(self.virtual_wt_stop_service,self.virtual_second_wt_stop_service,self.virtual_third_wt_stop_service)
            actor=fixed[index] if index<3 else rows[index-3].stop if index-3<len(rows) else None
        else:
            fixed=(self.virtual_keytone_start,self.virtual_second_keytone_start,self.virtual_keytone_cycle)
            actor=(self.virtual_shutdown_audio_start if index==11 else fixed[index] if index<3
                else rows[index-3].tone if index-3<len(rows) else None)
        return actor.snapshot() if actor is not None else {}

    def install_shutdown_wt_stop_policy(self):
        if self.virtual_shutdown_wt_stop is not None or self.virtual_shutdown_audio_start is None:
            raise ValueError('Feeling_Off stop requires a fresh independent actual start owner')
        stop=VirtualShutdownWTStop(self.firmware.data,memory_read=self.read,registers=lambda n:self.cpu.reg(n),
            completed_stop_snapshots=tuple(lambda n=n:self.shutdown_stop_history('stop',n)for n in range(12)),
            completed_start_snapshots=tuple(lambda n=n:self.shutdown_stop_history('start',n)for n in range(12)),
            initial_ack_snapshot=self.virtual_initial_playback_ack.snapshot,
            programming_snapshot=lambda:self.shutdown_audio_programming.snapshot(),
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,vbi_snapshot=self.vbi_pending_audio_notification.snapshot,
            sherif_snapshot=self.board.sherif.snapshot,
            authored_word=lambda a:(self.board.sherif.known_words.get(a),self.board.sherif.word_known_mask(a)),
            device_clock=self.device_clock,on_irq=self.publish_wt_stop_cycle_irq,
            shutdown_power_snapshot=self.analog_shutdown_audio_ff.snapshot,
            enabled=self.profile.shutdown_wt_stop_policy=='virtual-feeling-off-stop')
        self.virtual_shutdown_wt_stop=stop
        self.virtual_shutdown_audio_start.configure_native_stop(stop.retirement_receipt)
        self.shutdown_audio_programming.configure_native_stop_successor(stop.retirement_receipt)
        self.virtual_commanded_off.configure_native_stop_successor(stop.retirement_receipt)
        self.opaque_shutdown_audio_off_cycle=OpaqueDSPAudioOffCycle(self.firmware.data,cycle_serial=13,
            memory_read=self.read,registers=lambda n:self.cpu.reg(n),
            sherif_snapshot=self.board.sherif.snapshot,
            record_partial=lambda **kwargs:self.board.sherif.record_audio_ctrl2_cycle_clear(
                **kwargs,cycle_serial=stop.cycle_serial,request_sha256=wt_request_digest(stop.snapshot()['request'])),
            word_known_mask=self.board.sherif.word_known_mask,stop_snapshot=stop.snapshot,
            prior_clear_snapshots=tuple(lambda n=n:self.shutdown_clear_history(n)for n in range(12)),enabled=True)
        self.opaque_shutdown_analog_power=OpaqueShutdownAnalogPowerRead(self.firmware.data,
            memory_read=self.read,registers=lambda n:self.cpu.reg(n),
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            authored_power_word=lambda:self.board.config.get(0x80500208),
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,
            shutdown_stop_snapshot=stop.snapshot,shutdown_off_snapshot=self.opaque_shutdown_audio_off_cycle.snapshot,
            shutdown_power_snapshot=self.analog_shutdown_audio_ff.snapshot,
            retirement_receipt=stop.retirement_receipt,stop_register_queue=lambda:stop._register_queue_before,
            enabled=True)
        self.opaque_shutdown_analog_low2=OpaqueShutdownAnalogLow2Clear(self.firmware.data,
            memory_read=self.read,registers=lambda n:self.cpu.reg(n),
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            authored_power_word=lambda:self.board.config.get(0x80500208),
            first_read_snapshot=self.opaque_shutdown_analog_power.snapshot,
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,
            shutdown_stop_snapshot=stop.snapshot,shutdown_off_snapshot=self.opaque_shutdown_audio_off_cycle.snapshot,
            shutdown_power_snapshot=self.analog_shutdown_audio_ff.snapshot,
            stop_register_queue=lambda:stop._register_queue_before,
            record_partial=self.analog_audio_power_request.record_shutdown_audio_low2,enabled=True)
        self.opaque_shutdown_analog_power.configure_native_low2_successor(
            self.opaque_shutdown_analog_low2.historical_ff_authority)
        self.analog_shutdown_audio_ff.configure_native_low2_successor(
            self.opaque_shutdown_analog_low2.historical_ff_authority)
        self.analog_shutdown_final_zero=AnalogShutdownFinalZero(self.firmware.data,
            memory_read=self.read,registers=lambda n:self.cpu.reg(n),stop_snapshot=stop.snapshot,
            off_snapshot=self.opaque_shutdown_audio_off_cycle.snapshot,
            low2_snapshot=self.opaque_shutdown_analog_low2.snapshot,
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,
            stop_register_queue=lambda:stop._register_queue_before,
            authored_power_word=lambda:self.board.config.get(0x80500208),
            record_output=self.analog_audio_power_request.record_shutdown_audio_final_zero,
            device_clock=self.device_clock,enabled=True)
        self.opaque_shutdown_analog_low2.configure_native_zero_successor(
            self.analog_shutdown_final_zero.historical_low2_authority)
        self.virtual_shutdown_final_off=VirtualShutdownFinalOffInput(self.firmware.data,
            memory_read=self.read,registers=lambda n:self.cpu.reg(n),
            final_zero_snapshot=self.analog_shutdown_final_zero.snapshot,
            zero_registers=lambda:self.analog_shutdown_final_zero._entry,
            stop_snapshot=stop.snapshot,off_snapshot=self.opaque_shutdown_audio_off_cycle.snapshot,
            low2_snapshot=self.opaque_shutdown_analog_low2.snapshot,
            operation_snapshot=lambda:self.shutdown_audio_programming.snapshot(),
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            authored_power_word=lambda:self.board.config.get(0x80500208),
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,
            power_snapshot=self.board.power_gates.snapshot,device_clock=self.device_clock,
            enabled=self.profile.shutdown_final_policy=='virtual-resource99-final-off')
        self.opaque_afe_final_shutdown_clear=OpaqueAFEFinalShutdownClear(self.firmware.data,self.board.config,
            memory_read=self.read,registers=lambda n:self.cpu.reg(n),
            virtual_off_snapshot=self.virtual_shutdown_final_off.snapshot,
            latest_operation_snapshot=lambda:self.shutdown_audio_programming.snapshot(),
            analog_power_snapshot=self.analog_audio_power_request.snapshot,
            afe_start_snapshot=self.afe_pending_audio_start.snapshot,enabled=True)
        for owner in(self.shutdown_audio_programming,self.virtual_shutdown_audio_start,
                     self.opaque_shutdown_analog_power,self.opaque_shutdown_analog_low2):
            owner.configure_final_afe_successor(self.opaque_afe_final_shutdown_clear.retirement_receipt)

    def shutdown_clear_history(self,index):
        fixed=(self.opaque_audio_off_control,self.opaque_second_audio_off_control,self.opaque_third_audio_off_control)
        rows=self.audio_runtime_epochs.epochs
        actor=fixed[index] if index<3 else rows[index-3].off if index-3<len(rows) else None
        return actor.snapshot() if actor is not None else {}

    def shutdown_storage_status(self):
        """Inspect host model state only; do not read a functional MMIO port."""
        from hashlib import sha256
        import json
        security = self.security
        codec = getattr(security, 'nvram_codec', None)
        bus = self.flash_bus
        return dict(nor_state=self.flash.state,pending_flash_windows=len(bus.pending) if bus else 0,
            nor_program_requests=self.flash.program_requests,nor_erase_requests=self.flash.erase_requests,
            codec_pending=codec is not None and codec._pending is not None,
            security_nvram_pending=getattr(security,'nvram_operation',None) is not None,
            security_source_pending=getattr(security,'pending_source',None) is not None,
            security_phase=getattr(security,'_phase',None),
            device_transaction_pending=self.device_transaction is not None,
            fs_volume_sha256=sha256(bus.baseline[0x3A0000:0x3F8000]).hexdigest() if bus else None,
            codec_registry_sha256=sha256(json.dumps(codec.snapshot(),sort_keys=True,separators=(',',':')).encode()).hexdigest() if codec else None)

    def observe_shutdown_lifecycle_instruction(self,uc,address,width,user):
        owner = self.native_shutdown_lifecycle
        if owner is not None:
            self._check_opaque(owner.observe_instruction,address)

    def read(self, address, size):
        self.check_ordinary_memory_read(address, size)
        opaque = getattr(self, 'opaque_dsp_word', None)
        if opaque is not None:
            opaque.check_functional_read(address, size)
        bfe = getattr(self, 'opaque_bfe_backup', None)
        if bfe is not None:
            bfe.check_functional_read(address, size)
        setup = getattr(self, 'opaque_bfe_setup', None)
        if setup is not None:
            setup.check_functional_read(address, size)
        cache = getattr(self, 'opaque_dsp_debug_cache', None)
        if cache is not None:
            cache.check_functional_read(address, size)
        sim = getattr(self, 'opaque_sim_diagnostics', None)
        if sim is not None:
            sim.check_functional_read(address, size)
        sim_t0 = getattr(self, 'opaque_sim_t0_diagnostics', None)
        if sim_t0 is not None:
            sim_t0.check_functional_read(address, size)
        irq_spill = getattr(self, 'fm_irq_spill', None)
        if irq_spill is not None:
            irq_spill.check_functional_read(address, size)
        return super().read(address, size)

    def check_ordinary_memory_read(self, address, size):
        # Unicorn's MMIO callback ABI substitutes zero when a callback stops
        # the guest. Host/model reads cannot use that ABI: there is no running
        # guest to consume the pending trap, and reads could arm native guards.
        if (type(address) is not int or type(size) is not int or address < 0
                or size < 0 or address + size > 0x100000000):
            raise ValueError('OT208 memory reads require a bounded 32-bit byte span')
        if not any(region.base <= address and address + size <= region.base + region.size
                   for region in self.memory.descriptors):
            raise Trap(f'OT208 functional/diagnostic MMIO or unmapped memory read is unsupported: '
                       f'{address:#010x}, size={size}')

    def bsi_transmitted(self, record):
        self.trace('boot', 'native_bsi_digital_transmit', pc=self.cpu.reg(15),
                   classification='MCU-authored output; no RF response', **record)

    def tdma_irq_changed(self, logical, asserted):
        if not self.profile.interrupts:
            return
        line = self.native_irq_line(logical)
        if line is None:
            raise Trap('TDMA interrupt requires the native initialized inverse map')
        self.interrupts.set_level(line, asserted)
        self.trace('cpu', 'native_tdma_irq_level', logical_source=logical,
                   hardware_line=line, asserted=asserted, instruction=self.instruction_clock())

    def sim_irq_changed(self, asserted):
        if not self.profile.interrupts:
            raise Trap('Virtual SIM interrupt requires enabled native interrupt delivery')
        line = self.native_irq_line(4)
        if line is None:
            raise Trap('Virtual SIM interrupt requires the native initialized inverse map')
        self.interrupts.set_level(line, asserted)
        self.trace('cpu', 'virtual_sim_irq_level', classification='EMULATOR POLICY',
                   logical_source=4, hardware_line=line, asserted=asserted, device_clock=self.device_clock())

    def tdma_event(self, record):
        auxadc = getattr(self.board, 'auxadc', None)
        if auxadc is not None:
            auxadc.observe_tdma_event(record)
        self.trace('timer', 'tdma_event', **record)

    def diagnostic_memory_read(self, address, size):
        """Inspect bytes without making unknown data a functional model input."""
        self.check_ordinary_memory_read(address, size)
        return super().read(address, size)

    def install_opaque_dsp_guard(self, guard):
        if self.opaque_dsp_word is not None:
            raise ValueError('An opaque DSP guard is already installed')
        self.opaque_dsp_word = guard
        self.opaque_sequence_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.observe_opaque_instruction)
        self._opaque_sequence_write_hook = None
        start, end = guard.unknown_range
        # ARM multiple-register accesses can cover64 bytes. Filter by overlap
        # in Python after this widened start range, including unaligned loads.
        self.uc.hook_add(UC_HOOK_MEM_READ, self.observe_opaque_read, begin=start - 63, end=end - 1)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_opaque_write, begin=start - 63, end=end - 1)
        self.uc.hook_add(UC_HOOK_CODE, self.observe_opaque_fetch, begin=start - 3, end=end - 1)

    def install_keytone_start_observer(self, policy):
        if self.virtual_keytone_start is not None:
            raise ValueError('A first keypad-tone start observer is already installed')
        self.virtual_keytone_start = policy
        self._keytone_start_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
            self.observe_keytone_start_instruction, begin=pc, end=pc) for pc in policy.hook_pcs]

    def observe_keytone_start_instruction(self, uc, address, width, user):
        from .wt_early_sos_stop import early_keytone
        self._check_opaque(early_keytone, self, 'instruction', pc=address)
        policy = self.virtual_keytone_start
        before = policy.snapshot()
        if self._check_opaque(policy.observe_native_instruction, address):
            after = policy.snapshot()
            if after != before:
                self.trace('boot', 'native_keytone_start_wait', **after)

    def install_wt_stop_service(self, service):
        if self.virtual_wt_stop_service is not None:
            raise ValueError('A first WT stop service observer is already installed')
        self.virtual_wt_stop_service = service
        self._wt_stop_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
            self.observe_wt_stop_instruction, begin=pc, end=pc) for pc in service.hook_pcs]
        # There is no owned stop byte before the real producer is validated.
        self._wt_stop_write_hook = None

    def rebind_wt_stop_write_hook(self):
        """Watch only the first stop's captured handle, including after load."""
        previous = getattr(self, '_wt_stop_write_hook', None)
        service = self.virtual_wt_stop_service
        stop_byte = None
        if service is not None and service._pre is None:
            if service._request is not None:
                # The existing provider rejects a request without its source.
                service._object_address()
        elif service is not None:
            stop_byte = service._object_address() + 1
        # Recreating a hook at the same executing PC can invalidate its block.
        # Retain this host-only binding on debugger/native pre-store retries.
        if previous is not None and previous[0] == stop_byte:
            return
        if previous is not None:
            self.uc.hook_del(previous[1])
            self._wt_stop_write_hook = None
        if stop_byte is None:
            return
        # ARM multiple-register writes may start up to63 bytes before it.
        # Actual overlap, width, value and PC remain checked by the provider.
        hook = self.uc.hook_add(UC_HOOK_MEM_WRITE,
            self.observe_wt_stop_store, begin=max(0, stop_byte - 63), end=stop_byte)
        self._wt_stop_write_hook = (stop_byte, hook)

    def install_second_keytone_start_observer(self, policy):
        if self.virtual_second_keytone_start is not None:
            raise ValueError('A second keytone-start observer is already installed')
        self.virtual_second_keytone_start = policy
        self._second_keytone_start_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
            self.observe_second_keytone_start_instruction, begin=pc, end=pc) for pc in policy.hook_pcs]

    def observe_second_keytone_start_instruction(self, uc, address, width, user):
        policy = self.virtual_second_keytone_start
        before = policy.snapshot()
        if self._check_opaque(policy.observe_native_instruction, address):
            if address == native_audio_bridge.START_COMMIT:
                native_audio_bridge.observe_native_start(self, policy)
            after = policy.snapshot()
            if after != before:
                self.trace('boot', 'native_second_keytone_start_wait', **after)

    def observe_wt_stop_instruction(self, uc, address, width, user):
        if self.is_shutdown_asset_stop(address):
            return
        service = self.virtual_wt_stop_service
        before = service.next_deadline()
        if self._check_opaque(service.observe_native_instruction, address):
            if address == 0x080E90CE:
                self.rebind_wt_stop_write_hook()
            if address == 0x080E90D0:
                native_audio_bridge.observe_native_stop(self, service)
            if service.next_deadline() != before:
                self.request_deadline_reschedule()

    def observe_wt_stop_store(self, uc, access, address, width, value, user):
        self._check_opaque(self.virtual_wt_stop_service.observe_native_store,
            address, width, value, pc=self.cpu.reg(15), sp=self.cpu.reg(13))

    def publish_wt_stop_irq(self):
        line = self.native_irq_line(31)
        if not self.profile.interrupts or line is None:
            raise Trap('Virtual first WT stop requires the native installed DSP interrupt map')
        if self.interrupts.requests & (1 << line):
            raise Trap('Virtual first WT stop cannot replace an existing DSP interrupt request')
        self.interrupts.request(line)
        self.request_deadline_reschedule()
        self.trace('input', 'virtual_first_wt_stop_irq', logical_source=31, hardware_line=line,
                   classification='explicit virtual notification; physical DSP source/timing UNKNOWN')

    def install_second_wt_stop_service(self, service):
        if self.virtual_second_wt_stop_service is not None:
            raise ValueError('A second WT stop service observer is already installed')
        self.virtual_second_wt_stop_service = service
        self._second_wt_stop_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
            self.observe_second_wt_stop_instruction, begin=pc, end=pc) for pc in service.hook_pcs]
        self._second_wt_stop_write_hook = None

    def rebind_second_wt_stop_write_hook(self):
        """Follow the second request's sealed player without a broad RAM hook."""
        previous = getattr(self, '_second_wt_stop_write_hook', None)
        service = self.virtual_second_wt_stop_service
        stop_byte = None
        if service is not None and service._pre is None:
            if service._request is not None:
                service._object_address()  # Diagnose a request without its source.
        elif service is not None:
            stop_byte = service._object_address() + 1
        if previous is not None and previous[0] == stop_byte:
            return
        if previous is not None:
            self.uc.hook_del(previous[1])
            self._second_wt_stop_write_hook = None
        if stop_byte is None:
            return
        hook = self.uc.hook_add(UC_HOOK_MEM_WRITE,
            self.observe_second_wt_stop_store, begin=max(0, stop_byte - 63), end=stop_byte)
        self._second_wt_stop_write_hook = (stop_byte, hook)

    def observe_second_wt_stop_instruction(self, uc, address, width, user):
        if self.is_shutdown_asset_stop(address):
            return
        service = self.virtual_second_wt_stop_service
        before = service.next_deadline()
        if self._check_opaque(service.observe_native_instruction, address):
            if address == 0x080E90CE:
                self.rebind_second_wt_stop_write_hook()
            if service.next_deadline() != before:
                self.request_deadline_reschedule()

    def observe_second_wt_stop_store(self, uc, access, address, width, value, user):
        self._check_opaque(self.virtual_second_wt_stop_service.observe_native_store,
            address, width, value, pc=self.cpu.reg(15), sp=self.cpu.reg(13))

    def publish_second_wt_stop_irq(self):
        line = self.native_irq_line(31)
        if not self.profile.interrupts or line is None:
            raise Trap('Virtual second WT stop requires the native installed DSP interrupt map')
        if self.interrupts.requests & (1 << line):
            raise Trap('Virtual second WT stop cannot replace an existing DSP interrupt request')
        self.interrupts.request(line)
        self.request_deadline_reschedule()
        self.trace('input', 'virtual_second_wt_stop_irq', logical_source=31, hardware_line=line,
                   classification='explicit virtual test; physical DSP timing/completion UNKNOWN')

    def install_third_wt_stop_service(self, service):
        if self.virtual_third_wt_stop_service is not None:
            raise ValueError('A third WT stop service observer is already installed')
        self.virtual_third_wt_stop_service = service
        self._third_wt_stop_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
            self.observe_third_wt_stop_instruction, begin=pc, end=pc) for pc in service.hook_pcs]
        self._third_wt_stop_write_hook = None

    def rebind_third_wt_stop_write_hook(self):
        """Observe only the third request's sealed stop byte and overlaps."""
        previous = getattr(self, '_third_wt_stop_write_hook', None)
        service = self.virtual_third_wt_stop_service
        stop_byte = None
        if service is not None and service._pre is None:
            if service._request is not None:
                service._object_address()  # A request cannot replace its source.
        elif service is not None:
            stop_byte = service._object_address() + 1
        if previous is not None and previous[0] == stop_byte:
            return
        if previous is not None:
            self.uc.hook_del(previous[1])
            self._third_wt_stop_write_hook = None
        if stop_byte is None:
            return
        hook = self.uc.hook_add(UC_HOOK_MEM_WRITE,
            self.observe_third_wt_stop_store, begin=max(0, stop_byte - 63), end=stop_byte)
        self._third_wt_stop_write_hook = (stop_byte, hook)

    def observe_third_wt_stop_instruction(self, uc, address, width, user):
        if self.is_shutdown_asset_stop(address):
            return
        service = self.virtual_third_wt_stop_service
        before = service.next_deadline()
        if self._check_opaque(service.observe_native_instruction, address):
            if address == 0x080E90CE:
                self.rebind_third_wt_stop_write_hook()
            if service.next_deadline() != before:
                self.request_deadline_reschedule()

    def observe_third_wt_stop_store(self, uc, access, address, width, value, user):
        self._check_opaque(self.virtual_third_wt_stop_service.observe_native_store,
            address, width, value, pc=self.cpu.reg(15), sp=self.cpu.reg(13))

    def publish_third_wt_stop_irq(self):
        line = self.native_irq_line(31)
        if not self.profile.interrupts or line is None:
            raise Trap('Virtual third WT stop requires the native installed DSP interrupt map')
        if self.interrupts.requests & (1 << line):
            raise Trap('Virtual third WT stop cannot replace an existing DSP interrupt request')
        self.interrupts.request(line)
        self.request_deadline_reschedule()
        self.trace('input', 'virtual_third_wt_stop_irq', logical_source=31, hardware_line=line,
                   classification='explicit virtual test; physical DSP timing/completion UNKNOWN')

    def install_wt_stop_cycle(self, service):
        if self.virtual_wt_stop_cycle is not None:
            raise ValueError('A fresh WT stop observer is already installed')
        self.virtual_wt_stop_cycle = service
        self._wt_stop_cycle_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
            self.observe_wt_stop_cycle_instruction, begin=pc, end=pc) for pc in service.hook_pcs]
        self._wt_stop_cycle_write_hooks = [self.uc.hook_add(UC_HOOK_MEM_WRITE,
            self.observe_wt_stop_cycle_store, begin=lo, end=hi)
            for lo, hi in (service.ordinary_write_range,)]
        self._wt_stop_cycle_stop_hook = None
        self._wt_stop_cycle_retired_stop_hooks = {}

    def rebind_wt_stop_cycle_write_hook(self):
        """Follow the active request's actual stop byte, including overlaps."""
        previous = getattr(self, '_wt_stop_cycle_stop_hook', None)
        service = self.virtual_wt_stop_cycle
        stop_byte = None
        if service is not None and service._pre is None:
            if service._request is not None:
                service._object_address()  # A request cannot replace its pre-store source.
        elif service is not None:
            stop_byte = service._object_address() + 1
        if previous is None or previous[0] != stop_byte:
            if previous is not None:
                self.uc.hook_del(previous[1])
                self._wt_stop_cycle_stop_hook = None
            if stop_byte is not None:
                hook = self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_wt_stop_cycle_store,
                    begin=max(0, stop_byte - 63), end=stop_byte)
                self._wt_stop_cycle_stop_hook = (stop_byte, hook)
        from .wt_stop_hook_ranges import retired_ranges
        manager = self.audio_runtime_epochs
        ranges = retired_ranges(manager.epochs[:-1] if manager is not None else (), stop_byte)
        retained = getattr(self, '_wt_stop_cycle_retired_stop_hooks', {})
        for interval in tuple(retained):
            if interval not in ranges:
                self.uc.hook_del(retained.pop(interval))
        for interval in ranges:
            if interval not in retained:
                retained[interval] = self.uc.hook_add(UC_HOOK_MEM_WRITE,
                    self.observe_wt_stop_cycle_store, begin=interval[0], end=interval[1])
        self._wt_stop_cycle_retired_stop_hooks = retained

    def is_shutdown_asset_stop(self, address):
        stop = getattr(self, 'virtual_shutdown_wt_stop', None)
        return stop is not None and stop.claims_native_stop(address)

    def observe_wt_stop_cycle_instruction(self, uc, address, width, user):
        manager = self.audio_runtime_epochs
        before = manager.next_deadline()
        if not self.is_shutdown_asset_stop(address) and self._check_opaque(manager.observe_native_instruction, address):
            if address == 0x080E90CE:
                self.rebind_wt_stop_cycle_write_hook()
            if address == 0x080E90D0:
                native_audio_bridge.observe_native_stop(self, self.virtual_wt_stop_cycle)
            if manager.next_deadline() != before:
                self.request_deadline_reschedule()
        program = self.shutdown_audio_programming
        if program is not None and address in program.hook_pcs:
            self._check_opaque(program.observe_native_instruction, address)
        stop=getattr(self,'virtual_shutdown_wt_stop',None)
        if stop is not None:
            before=stop.next_deadline()
            if self._check_opaque(stop.observe_native_instruction,address):
                if address==0x080E90D0:
                    self.opaque_shutdown_audio_off_cycle.cycle_serial=stop.cycle_serial
                    native_audio_bridge.observe_native_stop(self,stop)
                if stop.next_deadline()!=before:self.request_deadline_reschedule()

    def observe_wt_stop_cycle_store(self, uc, access, address, width, value, user):
        self._check_opaque(self.audio_runtime_epochs.observe_native_store,
            address, width, value, pc=self.cpu.reg(15), sp=self.cpu.reg(13))
        program = self.shutdown_audio_programming
        if program is not None:
            self._check_opaque(program.observe_native_store,
                address, width, value, pc=self.cpu.reg(15), sp=self.cpu.reg(13))
        stop=getattr(self,'virtual_shutdown_wt_stop',None)
        if stop is not None:
            self._check_opaque(stop.observe_native_store,address,width,value,pc=self.cpu.reg(15),sp=self.cpu.reg(13))

    def publish_wt_stop_cycle_irq(self):
        line = self.native_irq_line(31)
        if not self.profile.interrupts or line is None:
            raise Trap('Virtual WT cycle requires the native installed DSP interrupt map')
        if self.interrupts.requests & (1 << line):
            raise Trap('Virtual WT cycle cannot replace an existing DSP interrupt request')
        self.interrupts.request(line)
        self.request_deadline_reschedule()
        self.trace('input', 'virtual_wt_stop_cycle_irq', logical_source=31, hardware_line=line,
                   classification='explicit virtual test; physical DSP timing/completion UNKNOWN')

    def install_keytone_cycle_observer(self, policy):
        if self.virtual_keytone_cycle is not None:
            raise ValueError('A finite keytone-cycle observer is already installed')
        self.virtual_keytone_cycle = policy
        self._keytone_cycle_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
            self.observe_keytone_cycle_instruction, begin=pc, end=pc) for pc in policy.hook_pcs]

    def observe_keytone_cycle_instruction(self, uc, address, width, user):
        self._check_opaque(self.virtual_keytone_cycle.observe_native_instruction, address)
        if address == native_audio_bridge.START_COMMIT:
            native_audio_bridge.observe_native_start(self, self.virtual_keytone_cycle)
        manager = self.audio_runtime_epochs
        if manager is not None:
            self._check_opaque(manager.observe_native_instruction, address)
            if address == native_audio_bridge.START_COMMIT:
                native_audio_bridge.observe_native_start(self, self.virtual_keytone_epoch)
        shutdown_start = getattr(self,'virtual_shutdown_audio_start',None)
        if shutdown_start is not None:
            if (self._check_opaque(shutdown_start.observe_native_instruction,address)
                    and address == native_audio_bridge.START_COMMIT):
                native_audio_bridge.observe_native_start(self,shutdown_start)

    def install_audio_programming_observer(self, policy):
        if self.native_audio_programming_cycle is not None:
            raise ValueError('An audio programming observer is already installed')
        self.native_audio_programming_cycle = policy
        self._audio_programming_code_hooks = [self.uc.hook_add(UC_HOOK_CODE,
            self.observe_audio_programming_instruction, begin=pc, end=pc) for pc in policy.hook_pcs]
        self._audio_programming_write_hook = self.uc.hook_add(UC_HOOK_MEM_WRITE,
            self.observe_audio_programming_store, begin=0x45BB4-63, end=0x45BFB)

    def observe_audio_programming_instruction(self, uc, address, width, user):
        self._check_opaque(self.native_audio_programming_cycle.observe_native_instruction, address)

    def observe_audio_programming_store(self, uc, access, address, width, value, user):
        self._check_opaque(self.native_audio_programming_cycle.observe_native_store,
            address, width, value, pc=self.cpu.reg(15), sp=self.cpu.reg(13))

    def install_opaque_debug_guard(self, guard):
        if self.opaque_debug_control is not None:
            raise ValueError('An opaque DSP debug-control guard is already installed')
        self.opaque_debug_control = guard
        self.opaque_debug_gate = self.cpu.native_hooks.pending_code_hook(self.uc, self.observe_opaque_debug_instruction)
        self._opaque_debug_write_hook = None

    def arm_opaque_debug_sequence(self):
        self.arm_opaque_control_sequence(self.opaque_debug_control)

    def arm_opaque_control_sequence(self, control):
        nested = self._opaque_debug_write_hook is not None
        if nested:
            if self.fm_irq_spill is None:
                raise Trap('An opaque DSP-control sequence was already armed')
            self.fm_irq_spill.begin_nested(control)
        if control is self.opaque_bfe_setup:
            self.install_bfe_setup_memory_guards()
        self._active_opaque_control = control
        if not nested:
            self.opaque_debug_gate.arm()
            self._opaque_debug_write_hook = self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_opaque_debug_write)
        event = ('virtual_sim_card_control_read' if control is getattr(self, 'virtual_sim_card', None)
                 else 'virtual_sim_control_read' if control is getattr(self, 'virtual_sim_no_atr', None)
                 else 'virtual_sim_deactivation_control_read' if control is getattr(self, 'virtual_sim_deactivation', None)
                 else 'virtual_sim_initial_retry_sequence' if control is getattr(self, 'virtual_sim_initial_retries', None)
                 else 'opaque_shutdown_sim_off_probe' if control is getattr(self, 'opaque_shutdown_sim_off_probe', None)
                 else 'virtual_fm_no_ack_read' if control is getattr(self, 'virtual_fm_no_ack', None)
                 else 'virtual_fm_id_no_ack_read' if control is getattr(self, 'virtual_fm_id_no_ack', None)
                 else 'opaque_dsp_bit0_echo' if control is getattr(self, 'opaque_dsp_bit0_control', None)
                 else 'opaque_voice_limiter_bit0_set' if control is getattr(self, 'opaque_voice_limiter_bit0', None)
                 else 'opaque_dsp_bit0_clear' if control is getattr(self, 'opaque_dsp_bit0_clear', None)
                 else 'opaque_shutdown_analog_nonzero' if control is getattr(self, 'opaque_shutdown_analog_power', None)
                 else 'opaque_shutdown_analog_low2' if control is getattr(self, 'opaque_shutdown_analog_low2', None)
                 else 'opaque_afe_final_shutdown_clear' if control is getattr(self, 'opaque_afe_final_shutdown_clear', None)
                 else 'opaque_audio_off_clear' if control is getattr(self, 'opaque_audio_off_control', None)
                 else 'opaque_second_audio_off_clear' if control is getattr(self, 'opaque_second_audio_off_control', None)
                 else 'opaque_third_audio_off_clear' if control is getattr(self, 'opaque_third_audio_off_control', None)
                 else 'opaque_shutdown_audio_off_clear' if control is getattr(self, 'opaque_shutdown_audio_off_cycle', None)
                 else 'native_analog_shutdown_cycle' if control is getattr(self, 'analog_shutdown_output_cycle', None)
                 else 'native_audio_programming_sequence' if control is getattr(self, 'native_audio_programming_cycle', None)
                 else 'opaque_analog_power_read' if control is getattr(self, 'opaque_analog_audio_power_read', None)
                 else 'opaque_second_analog_power_read' if control is getattr(self, 'opaque_second_analog_audio_power_read', None)
                 else 'opaque_voice_analog_nonzero_read' if control is self.opaque_voice_analog_nonzero_read
                 else 'opaque_voice_bias_reassert' if isinstance(control, OpaqueVoiceBiasReassert)
                 else 'opaque_voice_dac_shutdown' if control is self.opaque_voice_dac_shutdown
                 else 'opaque_vapdn_route_update' if control is self.opaque_vapdn_route_update
                 else 'opaque_voice_afe_off_clear' if control is self.opaque_voice_afe_off_clear
                 else 'opaque_f1_exit_afe_clear' if control is self.f1_exit_clear
                 else 'opaque_analog_power_low2_clear' if control is getattr(self, 'opaque_analog_audio_power_low2_clear', None)
                 else 'opaque_second_analog_power_low2_clear' if control is getattr(self, 'opaque_second_analog_audio_power_low2_clear', None)
                 else 'opaque_afe_operation_reassert' if control is getattr(self, 'opaque_afe_audio_operation_reassert', None)
                 else 'opaque_third_afe_operation_reassert' if control is getattr(self, 'opaque_third_afe_audio_operation_reassert', None)
                 else 'opaque_afe_shutdown_clear' if control is getattr(self, 'opaque_afe_shutdown_clear', None)
                 else 'opaque_shutdown_audio_operation' if control is getattr(self, 'shutdown_audio_programming', None)
                 else 'nonessential_opaque_sim_retry_status' if control is getattr(self, 'opaque_sim_retry_status', None)
                 else 'nonessential_opaque_sim_diagnostics' if control is getattr(self, 'opaque_sim_diagnostics', None)
                 else 'nonessential_opaque_sim_t0_diagnostics' if control is getattr(self, 'opaque_sim_t0_diagnostics', None)
                 else 'opaque_retired_sim_dma_read' if control is getattr(self, 'opaque_retired_sim_dma_fence', None)
                 else 'opaque_retired_sim_dma_irq_read' if control is getattr(self, 'opaque_retired_sim_dma_irq_fence', None)
                 else 'opaque_pending_sim_dma_irq_read' if control is getattr(self, 'opaque_pending_sim_dma_irq_fence', None)
                 else 'opaque_published_sim_dma_irq_read' if control is getattr(self, 'opaque_published_sim_dma_irq_fence', None)
                 else 'nonessential_opaque_sim_control_probe' if control in (
                     getattr(self, 'opaque_sim_control', None), getattr(self, 'opaque_sim_deactivation_probe', None))
                 else 'nonessential_opaque_dsp_control')
        state = (control.trace_snapshot() if control in (getattr(self, 'virtual_fm_no_ack', None),
                                                       getattr(self, 'virtual_fm_id_no_ack', None),
                                                       getattr(self, 'opaque_sim_t0_diagnostics', None),
                                                       getattr(self, 'opaque_retired_sim_dma_irq_fence', None),
                                                       getattr(self, 'opaque_pending_sim_dma_irq_fence', None),
                                                       getattr(self, 'opaque_published_sim_dma_irq_fence', None))
                 else control.snapshot())
        self.trace('boot', event, **state)

    def observe_opaque_debug_instruction(self, uc, address, width, user):
        control = self._active_opaque_control
        if control is None:
            return
        irq_spill = self.fm_irq_spill
        if irq_spill is not None and control is self.virtual_fm_no_ack:
            try:
                if irq_spill.observe_instruction(address):
                    return
            except Trap as error:
                self.pending = ('trap', str(error))
                self.uc.emu_stop()
                return
        self._check_opaque(control.observe_instruction, address,
            r0=self.cpu.reg(0), r1=self.cpu.reg(1), r2=self.cpu.reg(2),
            cpsr=self.cpu.cpsr, sp=self.cpu.reg(13))
        if self.pending is not None:
            return
        if not control.sequence_pending:
            if irq_spill is not None and irq_spill.nested_active:
                if not self._check_opaque(irq_spill.finish_nested, control):
                    return
                self._active_opaque_control = self.virtual_fm_no_ack
            else:
                self.opaque_debug_gate.disarm()
                if self._opaque_debug_write_hook is not None:
                    self.uc.hook_del(self._opaque_debug_write_hook)
                    self._opaque_debug_write_hook = None
                self._active_opaque_control = None
            if control is getattr(self, 'virtual_sim_card', None):
                self.trace('boot', 'virtual_sim_card_activation_request', **control.snapshot())
                self.request_deadline_reschedule()
            elif control is getattr(self, 'virtual_sim_no_atr', None):
                self.trace('boot', 'virtual_sim_activation_request', **control.snapshot())
                self.request_deadline_reschedule()
            elif control is getattr(self, 'virtual_sim_deactivation', None):
                self.trace('boot', 'virtual_sim_deactivation_request', **control.snapshot())
                self.request_deadline_reschedule()
            elif control is getattr(self, 'virtual_sim_initial_retries', None):
                self.trace('boot', 'virtual_sim_initial_retry_boundary', **control.snapshot())
                self.request_deadline_reschedule()
            elif control is getattr(self, 'virtual_fm_no_ack', None):
                self.trace('boot', 'virtual_fm_no_ack_sample', **control.trace_snapshot())
            elif control is getattr(self, 'virtual_fm_id_no_ack', None):
                self.trace('boot', 'virtual_fm_id_no_ack_sample', **control.trace_snapshot())
            elif control is getattr(self, 'opaque_dsp_bit0_control', None):
                self.trace('boot', 'opaque_dsp_bit0_echo_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_dsp_bit0_clear', None):
                self.trace('boot', 'opaque_dsp_bit0_clear_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_shutdown_analog_power', None):
                self.trace('boot', 'opaque_shutdown_analog_nonzero_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_shutdown_analog_low2', None):
                self.trace('boot', 'opaque_shutdown_analog_low2_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_afe_final_shutdown_clear', None):
                self.trace('boot','opaque_afe_final_shutdown_clear_completed',**control.snapshot())
            elif control is getattr(self, 'opaque_audio_off_control', None):
                self.trace('boot', 'opaque_audio_off_clear_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_second_audio_off_control', None):
                self.trace('boot', 'opaque_second_audio_off_clear_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_third_audio_off_control', None):
                self.trace('boot', 'opaque_third_audio_off_clear_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_shutdown_audio_off_cycle', None):
                self.trace('boot', 'opaque_shutdown_audio_off_clear_completed', **control.snapshot())
            elif control is getattr(self, 'analog_shutdown_output_cycle', None):
                self.trace('boot', 'native_analog_shutdown_cycle_boundary', **control.snapshot())
            elif control is getattr(self, 'native_audio_programming_cycle', None):
                self.trace('boot', 'native_audio_programming_sequence_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_analog_audio_power_read', None):
                self.trace('boot', 'opaque_analog_power_discarded', **control.snapshot())
            elif control is getattr(self, 'opaque_second_analog_audio_power_read', None):
                self.trace('boot', 'opaque_second_analog_power_discarded', **control.snapshot())
            elif control is self.opaque_voice_analog_nonzero_read:
                self.trace('boot', 'opaque_voice_analog_nonzero_discarded', **control.snapshot())
            elif isinstance(control, OpaqueVoiceBiasReassert):
                self.trace('boot', 'opaque_voice_bias_reassert_completed', **control.snapshot())
            elif control is self.opaque_voice_dac_shutdown:
                self.trace('boot', 'native_voice_dac_shutdown_completed', **control.snapshot())
            elif control is self.opaque_vapdn_route_update:
                self.trace('boot', 'native_vapdn_route_update_completed', **control.snapshot())
            elif control is self.f1_exit_clear:
                self.trace('boot', 'opaque_f1_exit_afe_clear_completed', **control.snapshot())
            elif control is self.opaque_voice_afe_off_clear:
                self.trace('boot', 'native_voice_afe_off_clear_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_analog_audio_power_low2_clear', None):
                self.trace('boot', 'opaque_analog_power_low2_clear_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_second_analog_audio_power_low2_clear', None):
                self.trace('boot', 'opaque_second_analog_power_low2_clear_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_afe_audio_operation_reassert', None):
                self.trace('boot', 'opaque_afe_operation_reassert_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_third_afe_audio_operation_reassert', None):
                self.trace('boot', 'opaque_third_afe_operation_reassert_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_afe_shutdown_clear', None):
                self.trace('boot', 'native_afe_shutdown_clear_completed', **control.snapshot())
            elif control is getattr(self, 'shutdown_audio_programming', None):
                self.trace('boot', 'native_shutdown_audio_operation_completed', **control.snapshot())
            elif control is getattr(self, 'opaque_sim_diagnostics', None):
                self.trace('boot', 'opaque_sim_diagnostics_discarded', **control.snapshot())
            elif control is getattr(self, 'opaque_sim_t0_diagnostics', None):
                self.trace('boot', 'opaque_sim_t0_diagnostics_discarded', **control.trace_snapshot())
            elif control is getattr(self, 'opaque_retired_sim_dma_fence', None):
                self.trace('boot', 'opaque_retired_sim_dma_discarded', **control.trace_snapshot())
            elif control is getattr(self, 'opaque_retired_sim_dma_irq_fence', None):
                self.trace('boot', 'opaque_retired_sim_dma_irq_discarded', **control.trace_snapshot())
            elif control is getattr(self, 'opaque_sim_retry_status', None):
                self.trace('boot', 'opaque_sim_retry_status_discarded', **control.snapshot())
            elif control is getattr(self, 'opaque_pending_sim_dma_irq_fence', None):
                self.trace('boot', 'opaque_pending_sim_dma_irq_discarded', **control.trace_snapshot())
            elif control is getattr(self, 'opaque_published_sim_dma_irq_fence', None):
                self.trace('boot', 'opaque_published_sim_dma_irq_discarded', **control.trace_snapshot())
            elif control in (getattr(self, 'opaque_sim_control', None),
                             getattr(self, 'opaque_sim_deactivation_probe', None)):
                self.trace('boot', 'opaque_sim_control_probe_masked', **control.snapshot())
            else:
                self.trace('boot', 'opaque_control_register_discarded', **control.snapshot())

    def observe_opaque_debug_write(self, uc, access, address, width, value, user):
        control = self._active_opaque_control
        irq_spill = self.fm_irq_spill
        if (irq_spill is not None and irq_spill.irq_active
                and control is self.virtual_fm_no_ack):
            self._check_opaque(irq_spill.observe_guest_write, address, width, value, pc=self.cpu.reg(15))
            return
        if control is not None and control.sequence_pending:
            self._check_opaque(control.observe_guest_write,
                               address, width, value, pc=self.cpu.reg(15))

    def observe_fm_irq_read(self, uc, access, address, width, value, user):
        self._check_opaque(self.fm_irq_spill.check_guest_read, address, width)

    def observe_fm_irq_persistent_write(self, uc, access, address, width, value, user):
        # The active hook is the single write feed during suspension, regardless
        # of Unicorn's registration order. Never count a native store twice.
        if (not self.fm_irq_spill.irq_active
                or self._active_opaque_control is not self.virtual_fm_no_ack):
            self._check_opaque(self.fm_irq_spill.observe_guest_write,
                address, width, value, pc=self.cpu.reg(15))

    def observe_fm_irq_fetch(self, uc, address, width, user):
        self._check_opaque(self.fm_irq_spill.check_code_fetch, address, width)

    def observe_sim_diagnostic_read(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_sim_diagnostics.check_guest_read, address, width)

    def observe_sim_diagnostic_write(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_sim_diagnostics.observe_persistent_write,
                           address, width, value, pc=self.cpu.reg(15))

    def observe_sim_diagnostic_fetch(self, uc, address, width, user):
        self._check_opaque(self.opaque_sim_diagnostics.check_code_fetch, address, width)

    def observe_sim_t0_diagnostic_read(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_sim_t0_diagnostics.check_guest_read, address, width)

    def observe_sim_t0_diagnostic_write(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_sim_t0_diagnostics.observe_persistent_write,
                           address, width, value, pc=self.cpu.reg(15))

    def observe_sim_t0_diagnostic_fetch(self, uc, address, width, user):
        self._check_opaque(self.opaque_sim_t0_diagnostics.check_code_fetch, address, width)

    def arm_opaque_sequence(self):
        self.opaque_sequence_gate.arm()
        if self._opaque_sequence_write_hook is not None:
            raise Trap('Opaque native sequence write guard was already armed')
        self._opaque_sequence_write_hook = self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_opaque_sequence_write)
        self.trace('boot', 'nonessential_opaque_dsp_word', **self.opaque_dsp_word.snapshot())

    def _check_opaque(self, check, *args, **kwargs):
        try:
            check(*args, **kwargs)
            return True
        except Trap as error:
            self.pending = ('trap', str(error))
            self.uc.emu_stop()
            return False

    def observe_opaque_instruction(self, uc, address, width, user):
        self._check_opaque(self.opaque_dsp_word.observe_instruction, address,
                           r0=self.cpu.reg(0), r1=self.cpu.reg(1))
        if not self.opaque_dsp_word.sequence_pending:
            self.opaque_sequence_gate.disarm()
            if self._opaque_sequence_write_hook is not None:
                self.uc.hook_del(self._opaque_sequence_write_hook)
                self._opaque_sequence_write_hook = None
            self.trace('boot', 'opaque_dsp_register_discarded', **self.opaque_dsp_word.snapshot())

    def observe_opaque_read(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_dsp_word.check_guest_read, address, width)

    def observe_opaque_write(self, uc, access, address, width, value, user):
        if not self.opaque_dsp_word.sequence_pending:
            self._check_opaque(self.opaque_dsp_word.observe_guest_write, address, width, value, pc=self.cpu.reg(15))

    def observe_opaque_sequence_write(self, uc, access, address, width, value, user):
        if self.opaque_dsp_word.sequence_pending:
            self._check_opaque(self.opaque_dsp_word.observe_guest_write, address, width, value, pc=self.cpu.reg(15))

    def observe_opaque_fetch(self, uc, address, width, user):
        self._check_opaque(self.opaque_dsp_word.check_code_fetch, address, width)

    def observe_bfe_shadow_read(self, uc, access, address, width, value, user):
        control = self.opaque_bfe_backup
        was_pending = control.sequence_pending
        if not self._check_opaque(control.check_guest_read, address, width):
            return
        if control.sequence_pending and not was_pending:
            self._check_opaque(self.arm_opaque_control_sequence, control)

    def observe_bfe_shadow_write(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_bfe_backup.observe_persistent_write,
                           address, width, value, pc=self.cpu.reg(15))

    def observe_bfe_shadow_fetch(self, uc, address, width, user):
        self._check_opaque(self.opaque_bfe_backup.check_code_fetch, address, width)

    def install_bfe_setup_memory_guards(self):
        if self._bfe_setup_memory_hooks is not None:
            return
        span = self.opaque_bfe_setup.unknown_range
        if span is None:
            raise Trap('Opaque BFE setup stack guards require an admitted native frame')
        start, end = span
        self._bfe_setup_memory_hooks = (
            self.uc.hook_add(UC_HOOK_MEM_READ, self.observe_bfe_setup_read, begin=start - 63, end=end - 1),
            self.uc.hook_add(UC_HOOK_MEM_WRITE, self.observe_bfe_setup_write, begin=start - 63, end=end - 1),
            self.uc.hook_add(UC_HOOK_CODE, self.observe_bfe_setup_fetch, begin=start - 3, end=end - 1))

    def observe_bfe_setup_read(self, uc, access, address, width, value, user):
        control = self.opaque_bfe_setup
        was_pending = control.sequence_pending
        if not self._check_opaque(control.check_guest_read, address, width):
            return
        if control.sequence_pending and not was_pending:
            self._check_opaque(self.arm_opaque_control_sequence, control)

    def observe_bfe_setup_write(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_bfe_setup.observe_persistent_write,
                           address, width, value, pc=self.cpu.reg(15))

    def observe_bfe_setup_fetch(self, uc, address, width, user):
        self._check_opaque(self.opaque_bfe_setup.check_code_fetch, address, width)

    def observe_dsp_debug_cache_read(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_dsp_debug_cache.check_guest_read, address, width)

    def observe_dsp_debug_cache_write(self, uc, access, address, width, value, user):
        self._check_opaque(self.opaque_dsp_debug_cache.observe_persistent_write,
                           address, width, value, pc=self.cpu.reg(15))

    def observe_dsp_debug_cache_fetch(self, uc, address, width, user):
        self._check_opaque(self.opaque_dsp_debug_cache.check_code_fetch, address, width)

    def queue_remap(self, operation):
        self.remap_pending = operation
        self.remap_gate.arm()

    def apply_remap(self, uc, address, size, user):
        self.remap_gate.disarm()
        operation, self.remap_pending = self.remap_pending, None
        if operation == 'begin':
            self.begin_remap()
        elif operation == 'finish':
            self.finish_remap()

    def begin_remap(self):
        p = self.profile
        self.uc.mem_protect(p.image_base, p.boot_window_size, UC_PROT_ALL)
        self.write(p.image_base, bytes([0xA5]) * p.boot_window_size)
        self.trace('memory', 'remap_staging', base=p.image_base, size=p.boot_window_size,
                   policy='virtual writable high window, low reset image retained')

    def finish_remap(self):
        p = self.profile
        copied = self.read(p.image_base, 0x174)
        self.assertion('native_reset_window_copy', copied == self.firmware.data[:0x174],
                       source=0, destination=p.image_base, size=0x174)
        self.memory.unmap(0)
        self.map_region(0, p.low_ram_size, 'firmware initialized low executable RAM', poison=0xA5)
        self.write(0, copied)
        self.write(p.image_base, self.firmware.data[:p.boot_window_size])
        self.uc.mem_protect(p.image_base, p.boot_window_size,
                            UC_PROT_ALL if p.nor_identification else UC_PROT_READ | UC_PROT_EXEC)
        if self.flash_bus:
            self.flash_bus.enabled = True
        self.map_region(p.ram_base, p.ram_size, 'bootstrap executable SRAM', poison=0xA5)
        self.trace('memory', 'remap_complete', control=3, copied_size=len(copied),
                   policy='low RAM and high read-only image; physical wiring unconfirmed')

    def restore_state_memory_layout(self, remap_state):
        """Build only saved topology; archive hydration supplies every byte.

        This is not firmware reset/scatter execution and records no bootstrap
        assertion. It is used exclusively on a fresh replacement during load.
        """
        if type(remap_state) is not int or remap_state not in (0, 2, 3):
            raise ValueError('Invalid OT208 saved remap topology')
        if self.board.remap_state != 0 or self.remap_pending is not None:
            raise ValueError('OT208 state topology requires a fresh replacement')
        if remap_state == 3:
            p = self.profile
            self.memory.unmap(0)
            self.map_region(0, p.low_ram_size, 'firmware initialized low executable RAM', poison=0xA5)
            self.map_region(p.ram_base, p.ram_size, 'bootstrap executable SRAM', poison=0xA5)

    def request_deadline_reschedule(self):
        self.deadline_gate.arm()

    def receive_uart_wire(self, index, data, *, require_at=False):
        if type(index) is not int or not 0 <= index < len(UART_ISR):
            raise ValueError('UART channel must be 0 or 1')
        if (self.powered_off or self.profile.variant != UNLOCKED_VARIANT
                or not self.profile.uarts or not self.profile.interrupts):
            return 0
        port = self.uarts.channels[index]
        if not port.native_wire_configured:
            return 0  # The endpoint retains early input until native configuration.
        line = self.native_irq_line(UART_ISR[index]['logical_source'])
        if line is None or not self.interrupts.mode & (1 << line):
            return 0
        # Native RMMI comes up before the identity table and the post-logo UI.
        if require_at and (self.lcd.transfer_count < 2 or self.read(0xF763, 1) != b'\x04'
                or self.read(0x6BDB1, 1) != b'\x04' or self.u32(0x6BDB4) != 0x6BDB8
                or self.u32(0x6C798) != 0x6C79C or not 0x20 <= self.read(0x6C898, 1)[0] <= 0x7E):
            return 0
        if port.wire is not None and port.wire['line'] != line:
            raise Trap('Native OT208 UART interrupt mapping changed after wire attachment')
        tick = self.device_clock()
        accepted = port.accept_wire(data, line=line, tick=tick)
        if accepted:
            self.publish_uart_irq(port, tick)
            self.request_deadline_reschedule()
        return accepted

    def publish_uart_irq(self, port, tick):
        line = port.wire['line']
        mask = 1 << line
        level = port.wire_cause(tick) is not None
        if level and not self.interrupts.mode & mask:
            raise Trap('Unsupported OT208 UART IRQ changed from the native level mode')
        if level != bool(self.interrupts.asserted & mask):
            self.interrupts.set_level(line, level)
            self.request_deadline_reschedule()

    def read_uart(self, address, width):
        index = int(address >= 0x80180000)
        port = self.uarts.channels[index]
        if port.wire is None:
            return self.uarts.read(address, width)
        if address == port.base + 8 and not port.lcr & 0x80:
            irq = UART_ISR[index]
            start, size = irq['code_start'], irq['code_size']
            offset = start - self.profile.image_base
            if (not port.native_wire_configured or self.cpu.reg(15) != irq['read_pc']
                    or self.read(start, size) != self.firmware.data[offset:offset + size]):
                raise Trap('Unsupported OT208 UART IIR consumer or framing')
            result = port.read_wire_iir(address, width, self.device_clock())
        else:
            result = port.read(address, width)
        if address in (port.base, port.base + 8):
            self.publish_uart_irq(port, self.device_clock())
        return result

    def write_uart(self, address, width, value):
        port = self.uarts.channels[int(address >= 0x80180000)]
        if port.wire is None:
            self.uarts.write(address, width, value)
            return
        tick = self.device_clock()
        deadline = port.wire_deadline(tick)
        port.write(address, width, value)
        self.publish_uart_irq(port, tick)
        if port.wire_deadline(tick) != deadline:
            self.request_deadline_reschedule()

    def deadline_boundary(self, uc, address, width, user):
        self.deadline_gate.disarm()
        self.pending = ('stop', 'device_deadline_reschedule')
        uc.emu_stop()

    def advance_timed_devices_once(self):
        for port in self.uarts.channels:
            if port.wire is not None:
                self.publish_uart_irq(port, self.device_clock())
        # The pristine endpoint costs no callback or snapshot while unused.
        if self.virtual_headset is not None and self.virtual_headset._requested_connected is not None:
            self.virtual_headset.service()
        if self.profile.timers:
            self.timers.advance()
            self.publish_timer_irq()
            if self.tdma_clock is not None:
                self.tdma_clock.advance()
        for sim in (getattr(self, 'virtual_sim_card', None), getattr(self, 'virtual_sim_no_atr', None),
                    getattr(self, 'virtual_sim_deactivation', None),
                    getattr(self, 'virtual_sim_initial_retries', None)):
            if sim is not None:
                sim.advance()
        sim_dma = getattr(self, 'sim_dma', None)
        if sim_dma is not None and sim_dma.advance():
            self.request_deadline_reschedule()
        wt_stop = getattr(self, 'virtual_wt_stop_service', None)
        if wt_stop is not None and wt_stop.advance():
            self.trace('boot', 'virtual_first_wt_stop_notification', **wt_stop.snapshot())
        second_stop = getattr(self, 'virtual_second_wt_stop_service', None)
        if second_stop is not None and second_stop.advance():
            self.trace('boot', 'virtual_second_wt_stop_notification', **second_stop.snapshot())
        third_stop = getattr(self, 'virtual_third_wt_stop_service', None)
        if third_stop is not None and third_stop.advance():
            self.trace('boot', 'virtual_third_wt_stop_notification', **third_stop.snapshot())
        stop_cycle = getattr(self, 'virtual_wt_stop_cycle', None)
        if stop_cycle is not None and stop_cycle.advance():
            self.trace('boot', 'virtual_wt_stop_cycle_notification', **stop_cycle.snapshot())
        stop=getattr(self,'virtual_shutdown_wt_stop',None)
        if stop is not None and stop.advance():
            self.trace('boot','virtual_feeling_off_stop_notification',**stop.snapshot())

    def timed_device_deadlines(self):
        deadlines = []
        for port in self.uarts.channels:
            if port.wire is not None:
                tick = self.device_clock()
                deadline = port.wire_deadline(tick)
                if deadline is not None:
                    deadlines.append(deadline - tick)
        sim_dma = getattr(self, 'sim_dma', None)
        if sim_dma is not None and sim_dma.next_deadline() is not None:
            deadlines.append(max(0, sim_dma.next_deadline() - self.device_clock()))
        if self.profile.timers:
            deadlines.append(self.timers.instructions_until_timeout())
            if self.tdma_clock is not None:
                deadlines.append(self.tdma_clock.instructions_until_event())
        for sim in (getattr(self, 'virtual_sim_card', None), getattr(self, 'virtual_sim_no_atr', None),
                    getattr(self, 'virtual_sim_deactivation', None),
                    getattr(self, 'virtual_sim_initial_retries', None)):
            if sim is None:
                continue
            absolute = sim.next_deadline()
            if absolute is not None:
                if type(absolute) is not int:
                    raise Trap('Virtual SIM deadline must be an absolute integer device tick')
                deadlines.append(absolute - self.device_clock())
        wt_stop = getattr(self, 'virtual_wt_stop_service', None)
        if wt_stop is not None:
            absolute = wt_stop.next_deadline()
            if absolute is not None:
                if type(absolute) is not int:
                    raise Trap('Virtual first WT stop deadline must be an absolute integer device tick')
                deadlines.append(absolute - self.device_clock())
        second_stop = getattr(self, 'virtual_second_wt_stop_service', None)
        if second_stop is not None:
            absolute = second_stop.next_deadline()
            if absolute is not None:
                if type(absolute) is not int:
                    raise Trap('Virtual second WT stop deadline must be an absolute integer device tick')
                deadlines.append(absolute - self.device_clock())
        third_stop = getattr(self, 'virtual_third_wt_stop_service', None)
        if third_stop is not None:
            absolute = third_stop.next_deadline()
            if absolute is not None:
                if type(absolute) is not int:
                    raise Trap('Virtual third WT stop deadline must be an absolute integer device tick')
                deadlines.append(absolute - self.device_clock())
        stop_cycle = getattr(self, 'virtual_wt_stop_cycle', None)
        if stop_cycle is not None:
            absolute = stop_cycle.next_deadline()
            if absolute is not None:
                if type(absolute) is not int:
                    raise Trap('Virtual WT cycle deadline must be an absolute integer device tick')
                deadlines.append(absolute-self.device_clock())
        stop=getattr(self,'virtual_shutdown_wt_stop',None)
        if stop is not None and stop.next_deadline() is not None:
            absolute=stop.next_deadline()
            if type(absolute)is not int:raise Trap('Feeling_Off WT deadline must be an absolute integer tick')
            deadlines.append(absolute-self.device_clock())
        return [value for value in deadlines if value is not None]

    def advance_timed_devices(self):
        self.advance_timed_devices_once()
        if getattr(self, 'idle_sleep', None) is not None and self.idle_sleep.sleeping:
            self.advance_sleep_until_irq()

    def advance_sleep_until_irq(self):
        # CPU admissions stop; the configured virtual peripheral clock keeps
        # running. Only existing device deadlines may produce a wake request.
        for _ in range(4096):
            if not self.idle_sleep.sleeping:
                return
            self.publish_keypad_irq()
            if self.profile.interrupts and self.interrupts.can_deliver:
                self.idle_sleep.wake(self.interrupts.snapshot(), time=self.device_clock())
                self.trace('cpu', 'native_idle_wake', **self.idle_sleep.snapshot())
                return
            deadlines = self.timed_device_deadlines()
            if not deadlines:
                raise Trap('Unsupported OT208 CPU sleep: no modeled peripheral wake deadline')
            if any(type(value) is not int or value <= 0 for value in deadlines):
                raise Trap('Unsupported OT208 CPU sleep: invalid peripheral wake deadline')
            self._sleep_elapsed_ticks += min(deadlines)
            self.advance_timed_devices_once()
        raise Trap('Unsupported OT208 CPU sleep: no eligible interrupt after4096 device deadlines')

    def sleep_boundary(self, uc, address, width, user):
        self.sleep_gate.disarm()
        if not self._check_opaque(self.idle_sleep.commit_instruction, address,
                r0=self.cpu.reg(0), r1=self.cpu.reg(1), r2=self.cpu.reg(2),
                cpsr=self.cpu.cpsr, sp=self.cpu.reg(13)):
            return
        self.trace('cpu', 'native_idle_sleep', **self.idle_sleep.snapshot())
        self.pending = ('stop', 'device_deadline_reschedule')
        uc.emu_stop()

    def irq_unmask_boundary(self, uc, address, width, user):
        # Watch instructions only while an eligible source waits for the CPU's
        # I bit. Native MSR/exception return can clear it within an allowance.
        if not self.interrupts.can_deliver:
            self.irq_unmask_gate.disarm()
        elif not self.cpu.cpsr & 0x80:
            self.irq_unmask_gate.disarm()
            self.pending = ('stop', 'device_deadline_reschedule')
            uc.emu_stop()

    def run(self, max_quanta=1, *, quantum=None):
        if type(max_quanta) is not int or max_quanta <= 0:
            raise ValueError('Run budget must be positive')
        if quantum is not None and (type(quantum) is not int or quantum <= 0):
            raise ValueError('Execution quantum must be a positive integer')
        if self.powered_off:
            self.virtual_rtc_power_off.validate_state()
            return 'POWER_OFF'
        try:
            for _ in range(max_quanta):
                remaining = quantum or self.profile.quantum
                while remaining > 0:
                    self.advance_timed_devices()
                    self.publish_keypad_irq()
                    if self.profile.interrupts and self.interrupts.can_deliver:
                        if self.cpu.take_exception('irq'):
                            self.irq_unmask_gate.disarm()
                            self.trace('cpu', 'native_irq_entry', pending=self.interrupts.pending,
                                       pc=self.cpu.reg(15))
                        else:
                            self.irq_unmask_gate.arm()
                    else:
                        self.irq_unmask_gate.disarm()
                    allowance = remaining
                    for deadline in self.timed_device_deadlines():
                        if type(deadline) is not int or deadline <= 0:
                            raise Trap('Device deadline must advance by at least one instruction')
                        allowance = min(allowance, deadline)
                    before = self.instruction_clock()
                    result = super().run(1, quantum=allowance)
                    remaining -= self.instruction_clock() - before
                    self.advance_timed_devices()
                    if result == 'device_deadline_reschedule':
                        continue  # Rebound the residual budget after the committed store.
                    if result != 'budget_exhausted':
                        return result
                    break  # A genuine device deadline or the quantum allowance ended.
            return 'budget_exhausted'
        finally:
            if self.flash_bus:
                self.flash_bus.restore()
            if self.powered_off:
                native_audio_bridge.stop_host(self)
            else:
                native_audio_bridge.service_host(self)

    def instruction_clock(self):
        # Pre-instruction admissions are deterministic virtual ticks, not cycles.
        return (self.instruction_meter.instruction_entries if self.instruction_meter is not None
                else self._instruction_entries)

    def initial_playback_ack_snapshot(self):
        ack = self.virtual_initial_playback_ack
        return ack.snapshot() if ack is not None else None

    def receive_audio_stop_snapshot(self, *, current=False, second=False):
        """Actual WT request and MCU-word metadata."""
        if second:
            return receive_audio_stop_source_snapshot(self.virtual_second_wt_stop_service, second=True)
        if current:
            from .receive_menu_audio import sources
            return sources(self)
        return receive_audio_stop_source_snapshot(self.virtual_wt_stop_service)

    def receive_audio_program_snapshot(self, *, third=False):
        """Actual independent tone CPU-output metadata, never MMIO."""
        if third:
            return dict(stop=self.receive_audio_stop_snapshot(second=True),
                fir=self.dsp_third_upsample_fir_copy.snapshot(),
                med=self.afe_third_med_configuration_cycle.snapshot(),
                vbi=self.vbi_third_audio_notification.snapshot())
        from .cold_first_tone_request import source_snapshot
        return source_snapshot(self)

    def device_clock(self):
        return self.instruction_clock() + getattr(self, '_sleep_elapsed_ticks', 0)

    def capture_transfer(self, registers, command_state):
        self.display.transfer(registers, command_state, pc=self.cpu.reg(15))

    def frame_received(self, frame):
        frame.metadata['native_key_event_count'] = self.native_key_event_count
        self.frame_events.append(frame)
        if self.first_frame is None:
            self.first_frame = frame
            self.milestones['first_native_frame'] = True
            self.trace('assertion', 'first_native_frame', passed=True, **frame.metadata)
            if self.stop_at == 'first_native_frame':
                self.frame_gate.arm()
            if self.profile.release_boot_power and self.boot_power_contact is not None:
                self.keypad.release(self.boot_power_contact)
                self.trace('input', 'boot_power_released', contact=self.boot_power_contact,
                           policy='release held power contact after first native frame')
        self.trace('lcd', 'native_frame', **frame.metadata)

    def frame_boundary(self, uc, address, width, user):
        self.frame_gate.disarm()
        self.pending = ('stop', 'first_native_frame')
        uc.emu_stop()

    def drain_frames(self):
        frames = list(self.frame_events)
        self.frame_events.clear()
        return frames

    def ensure_boot_power(self):
        if not self.profile.boot_power or self.boot_power_installed:
            return
        if self.board.remap_state != 3:
            raise Trap('Power contact requires the native initialized key map')
        pointer = self.u32(0x42DD8)
        base = self.profile.image_base
        self.assertion('native_power_key_map', base <= pointer < pointer + 41 <= base + len(self.firmware.data),
                       pointer=pointer)
        table = self.read(pointer, 41)
        logical = table[40]
        try:
            contact = table[:35].index(logical)
        except ValueError as error:
            raise Trap('Native power key is absent from initialized matrix table') from error
        self.boot_power_installed = True
        self.boot_power_contact = contact
        self._installing_boot_power = True
        try:
            self.keypad.press(contact)
        finally:
            self._installing_boot_power = False
        self.trace('input', 'cold_boot_power_contact', contact=contact, native_logical=logical,
                   keymap_pointer=pointer, policy='held physical contact at power-on; firmware decides boot')

    def keypad_changed(self, contact, pressed):
        self.trace('input', 'contact', contact=contact, pressed=pressed,
                   pc=self.cpu.reg(15), source='virtual physical contact')
        if self.profile.keypad_irq and not self._installing_boot_power:
            self._pending_contact_irq = True

    def publish_keypad_irq(self):
        if not self._pending_contact_irq or not self.profile.interrupts:
            return
        # Native080E9272 registers source8 as "KBD handler"; boot's inverse
        # map selects its physical line (7 in the captured unlocked image).
        line = self.native_irq_line(8)
        if line is None:
            return
        self.interrupts.request(line)
        self._pending_contact_irq = False
        self.trace('input', 'keypad_irq_requested', logical_source=8, hardware_line=line)

    def voice_limiter_stop_snapshot(self):
        """Keep the captured ToneOn stop after the manager advances to another row."""
        from .virtual_wt_stop_service import _digest
        owner = self.opaque_voice_limiter_bit0
        source = owner._source if owner is not None else None
        if source is None:
            stop = self.virtual_wt_stop_cycle
            if stop is None:
                return {}
            state = stop.snapshot()
            if stop._request is None:
                from .limiter_stop_source import genuinely_unissued
                state['native_stop_unissued'] = genuinely_unissued(stop)
            return state
        expected = source.get('stop_request_sha256')
        if 'standalone_voice_source' in source:
            proof = source['standalone_voice_source']
            closed = proof.get('closed_stop_reference') if type(proof) is dict else None
            if type(closed) is not dict:
                return None
            expected = closed.get('request_sha256')
        manager = self.audio_runtime_epochs
        matches = [] if manager is None else [row.stop for row in manager.epochs
            if row.stop._request is not None and _digest(row.stop._request) == expected]
        if len(matches) != 1:
            raise Trap('Voice limiter lost the unique captured native stop history')
        return matches[0].snapshot()

    def set_headset_connected(self, connected):
        """Queue an explicit virtual accessory input; firmware handles the edge."""
        if self.virtual_headset is None:
            raise ValueError('Virtual headset is unavailable for this image variant')
        self.virtual_headset.set_connected(connected)
        self.request_deadline_reschedule()

    def voice_dac_route_source_snapshot(self):
        """Keep the originally captured native tone as later audio rows append."""
        from .virtual_wt_stop_service import _digest
        owner = self.voice_dac_route_requests
        route = owner._route if owner is not None else None
        limiter = self.opaque_voice_limiter_bit0
        limiter_source = limiter._source if limiter is not None else None
        standalone = ('standalone_voice_source' in route.get('proof', {}) if type(route) is dict
                      else type(limiter_source) is dict and 'standalone_voice_source' in limiter_source)
        if standalone:
            if self.voice_afe_requests is None or limiter is None:
                raise Trap('Standalone voice DAC route lacks its actual VAFE/limiter outputs')
            return dict(voice=self.voice_afe_requests.snapshot(), limiter=limiter.snapshot())
        manager = self.audio_runtime_epochs
        if route is None:
            row = manager.active if manager is not None else None
        else:
            expected = route['proof']['tone_request_sha256']
            matches = [] if manager is None else [candidate for candidate in manager.epochs
                if candidate.tone._request is not None and _digest(candidate.tone._request) == expected]
            if len(matches) != 1:
                raise Trap('Voice DAC route lost the unique originally captured native tone request')
            row = matches[0]
        if row is None or self.voice_afe_requests is None or self.opaque_voice_limiter_bit0 is None:
            raise Trap('Voice DAC route lacks its actual native tone and voice sources')
        return dict(tone=row.tone.snapshot(), program=row.program.snapshot(), stop=row.stop.snapshot(),
            off=row.off.snapshot(), shutdown=row.shutdown.snapshot(),
            voice=self.voice_afe_requests.snapshot(), limiter=self.opaque_voice_limiter_bit0.snapshot())

    def voice_analog_authored_word(self):
        """Current MCU-authored lanes; this does not read the analog device."""
        analog = self.analog_audio_power_request
        return (analog.backing.get(0x80500208), 0x1F)

    def voice_dac_shutdown_cpsr(self):
        return self.cpu.cpsr

    def vapdn_route_update_cpsr(self):
        return self.cpu.cpsr

    def voice_audio_off_cpsr(self):
        return self.cpu.cpsr

    def is_f1_exit_stop(self):
        from .wt_cycle_object import STRING_STOP

        stop = self.virtual_wt_stop_cycle
        return (stop is not None and stop._request is not None
            and stop._pre.get(STRING_STOP, {}).get('f1_exit') is True)

    def has_post_f1_menu_stop(self):
        from .wt_cycle_object import REPLACEMENT_PLAY

        stop = self.virtual_wt_stop_cycle
        return (stop is not None and stop._native_state2 and stop._pre is not None
            and stop._pre.get(REPLACEMENT_PLAY, {}).get('post_f1') is True)

    def f1_exit_idle_source(self):
        from .sim_call_audio_idle import GAME_EXIT_TAG

        self.f1_exit_zero.validate_state()
        return dict(call_idle=self.f1_exit_zero._request, idle_tag=GAME_EXIT_TAG,
                    analog=self.analog_audio_power_request.snapshot())

    def f1_exit_clear_source(self):
        self.f1_exit_idle.validate_state()
        return dict(input=self.f1_exit_idle._request, queued_output=self.f1_exit_zero._request,
                    afe_start_request=self.afe_pending_audio_start._start)

    def voice_audio_off_source_snapshot(self):
        owner=self.opaque_vapdn_route_update
        from .sim_call_audio_idle import GAME_START, GAME_TAG, GAME_POLICY, POLICY, PREVIEW_END, PREVIEW_TAG, PREVIEW_POLICY
        policy = self.profile.voice_audio_off_policy
        zero = self.analog_shutdown_queued_zero
        receipt = zero._request if zero is not None else None
        proof = receipt.get('proof') if type(receipt) is dict else None
        game = type(proof) is dict and proof.get('purpose') == GAME_START
        if policy in (GAME_POLICY, PREVIEW_POLICY) or (policy == 'virtual-post-voice-zero' and game):
            purpose = PREVIEW_END if policy == PREVIEW_POLICY else GAME_START
            tag = PREVIEW_TAG if policy == PREVIEW_POLICY else GAME_TAG
            if type(proof) is dict and proof.get('purpose') == purpose:
                zero.validate_state()
                return dict(call_idle=receipt, analog=self.analog_audio_power_request.snapshot(), idle_tag=tag)
            return dict(call_idle=None, analog=None, idle_tag=tag)
        if self.profile.voice_audio_off_policy == POLICY:
            zero = self.analog_shutdown_queued_zero
            receipt = zero._request
            if self.virtual_sim_card is not None and receipt is not None and receipt['proof'].get('cycle_serial') == 7:
                zero.validate_state()
                return dict(call_idle=receipt, analog=self.analog_audio_power_request.snapshot())
            return dict(call_idle=None, analog=None)
        queued=type(owner._source) is dict and 'queued_output' in owner._source
        return dict(queued_output=owner.validate_queued_output() if queued else None,
            post_analog_sha256=owner._source.get('analog_history_sha256') if queued else None,
            vapdn_word=self.vapdn_authored_word(),analog=self.analog_audio_power_request.snapshot())

    def voice_afe_off_source_snapshot(self):
        # Read retained CPU histories, never a hardware read or expired frame.
        owner=self.virtual_voice_audio_off_zero
        owner.validate_state()
        issued=owner._request is not None
        from .sim_call_audio_idle import IDLE_TAGS
        if issued and owner._request.get('tag') in IDLE_TAGS:
            return dict(input=owner._request, queued_output=self.analog_shutdown_queued_zero._request,
                        afe_start_request=self.afe_pending_audio_start._start)
        return dict(input=owner._request,
            queued_output=self.opaque_vapdn_route_update.validate_queued_output() if issued else None,
            afe_start_request=self.afe_pending_audio_start._start)

    def voice_afe_off_authored_word(self):
        return (self.board.config.get(0x80400020), 1)

    def vapdn_authored_word(self):
        return (self.board.config.get(0x8050010C), 0x3F)

    def vapdn_route_update_source_snapshot(self):
        from .variant import UNLOCKED_IMAGE_SHA256
        from .voice_dac_route_requests import _digest
        from .opaque_vapdn_route_update import post_zero_analog_sha256
        zero=self.opaque_voice_dac_shutdown
        request=zero._receipt
        proof=request.get('proof') if type(request) is dict else None
        parent=dict(enabled=zero.enabled,firmware_sha256=UNLOCKED_IMAGE_SHA256,
            issued=zero._issued,completed=zero._completed,sequence_pending=zero.sequence_pending,
            board_store_validated=zero._board_store,global_store_observed=zero._global_store,
            published=zero._published,read_device_tick=zero._read_tick,
            request_sha256=_digest(request) if request is not None else None,
            source_sha256=proof.get('source_sha256') if type(proof) is dict else None,
            post_analog_sha256=post_zero_analog_sha256(zero._source,request) if request is not None else None)
        return dict(route=self.voice_dac_route_requests.snapshot(),
            analog=self.analog_audio_power_request.snapshot(),zero=parent)

    def voice_dac_shutdown_source_snapshot(self):
        return dict(route=self.voice_dac_route_requests.snapshot(),
            analog=self.analog_audio_power_request.snapshot())

    def voice_analog_nonzero_source_snapshot(self, *, active=False, stop_request_sha256=None):
        """Resolve a captured stop by identity as subsequent audio rows append."""
        from .virtual_wt_stop_service import _digest
        owner = self.opaque_voice_analog_nonzero_read
        receipt = owner._receipt if owner is not None else None
        manager = self.audio_runtime_epochs
        from .wt_early_sos_stop import retained_voice
        early_candidates = (
            (2, self.virtual_second_wt_stop_service, self.opaque_second_audio_off_control),
            (3, self.virtual_third_wt_stop_service, self.opaque_third_audio_off_control),
        )
        if active or receipt is None and stop_request_sha256 is None:
            row = manager.active if manager is not None else None
            requested = None
        else:
            requested = stop_request_sha256 if stop_request_sha256 is not None else receipt['stop_request_sha256']
            matches = [] if manager is None else [candidate for candidate in manager.epochs
                if candidate.stop._request is not None
                and _digest(candidate.stop._request) == requested]
            if len(matches) > 1:
                raise Trap('Native13 read lost its unique originally captured stop request')
            row = matches[0] if matches else None
        if row is None or row.stop._request is None:
            for serial, stop, off in reversed(early_candidates):
                if stop is None or off is None or stop._request is None:
                    continue
                state = stop.snapshot()
                if retained_voice(state, serial * 2) and (requested is None
                        or _digest(stop._request) == requested):
                    return dict(stop=dict(state, cycle_serial=serial), off=off.snapshot(),
                        analog=self.analog_audio_power_request.snapshot(), voice=self.voice_dac_route_requests.snapshot())
        if row is None or self.analog_audio_power_request is None or self.voice_dac_route_requests is None:
            raise Trap('Native13 read lacks its actual stop and analog-output owners')
        if active or stop_request_sha256 is not None:
            row.stop.validate_state()
        return dict(stop=row.stop.snapshot(), off=row.off.snapshot(),
            analog=self.analog_audio_power_request.snapshot(), voice=self.voice_dac_route_requests.snapshot())

    def publish_headset_irq(self, line, asserted):
        """The current accessory endpoint is the only active EINT source owner."""
        if not self.profile.interrupts or self.native_irq_line(11) != line:
            raise Trap('Virtual headset requires the native installed EINT interrupt map')
        self.interrupts.set_level(line, asserted)
        self.request_deadline_reschedule()

    def native_irq_line(self, logical):
        """Validate the inverse map produced by native boot; never seed it."""
        if not self.milestones.get('native_scatterload_complete'):
            return None
        map_offset = 0x22DA74 if self.profile.variant == UNLOCKED_VARIANT else 0x22DBD8
        table = self.firmware.data[map_offset:map_offset + 32]
        if len(table) != 32:
            raise Trap('Native interrupt map profile is incompatible with this image')
        expected = bytearray(32)
        for hardware, mapped_logical in enumerate(table):
            if mapped_logical >= 32:
                raise Trap('Native interrupt map profile is incompatible with this image')
            expected[mapped_logical] = hardware
        if self.read(0xE5D8, 32) != expected:
            return None  # Firmware has not installed its inverse mapping yet.
        return expected[logical]

    def publish_timer_irq(self):
        if not self.profile.interrupts:
            return
        line = self.native_irq_line(10)
        if line is not None:
            self.interrupts.set_level(line, self.timers.irq_asserted)

    def observe_native_key(self, uc, address, width, user):
        if self.read(address, 2) != b'\xA0\x47':
            raise Trap('Native UI-key observer opcode disproves this image profile')
        code = int.from_bytes(self.read(0x712BE, 2), 'little')
        kind = int.from_bytes(self.read(0x712C0, 2), 'little')
        if not 0 <= code < 21 or not 0 <= kind < 4:
            raise Trap('Native UI callback key fields are outside the observed table')
        handler = self.cpu.reg(4)
        expected = self.u32(0x7132C + 16 * code + 4 * kind)
        if kind == 3 and expected == 0:
            # Native original 0x0801F076..7E / unlocked 0x0801F182..8A.
            expected = self.u32(0x7132C + 16 * code)
        self.assertion('native_key_callback_table',
                       handler == expected,
                       code=code, kind=kind, handler=handler)
        self.native_key_event_count += 1
        event = dict(sequence=self.native_key_event_count, code=code, kind=kind,
                     handler=handler, pc=address, instruction=self.instruction_clock())
        self.native_key_events.append(event)
        self.trace('input', 'native_ui_key_callback', **event)

    def native_assertion(self, uc, address, width, user):
        fields = dict(pc=address, lr=self.cpu.reg(14),
                      arguments=[self.cpu.reg(n) for n in range(4)])
        self.trace('assertion', 'native_firmware_assertion', passed=False, **fields)
        raise Trap(f'Native firmware assertion at {address:#010x}; '
                   f'lr={fields["lr"]:#010x}, arguments={fields["arguments"]}')

    def observe_native_security(self, uc, address, width, user):
        fields = capture_native_security_call(self, address)
        self.native_security_call_count += 1
        fields['sequence'] = self.native_security_call_count
        self.native_security_calls.append(fields)
        self.trace('boot', 'native_security_operation', **fields)
        if hasattr(self.security, 'begin_native_call'):
            if self.profile.nvram_policy == 'virtual' and self.security.completed_provisioning:
                source_bytes, provenance = capture_native_nvram_context(self, fields)
                fields['nvram_provenance'] = provenance
                self.security.begin_native_call(fields, source_bytes=source_bytes,
                                                 provenance=provenance)
                self.trace('boot', 'native_virtual_nvram',
                           **self.security.nvram_operation.summary())
            else:
                self.security.begin_native_call(fields)

    def observe_native_task(self, uc, address, width, user):
        event = self.task_evidence.observe(address)
        self.trace('boot', 'native_task_boundary', **event)
        if not event['errors']:
            if event['kind'] == 'task_creation_return':
                self.milestones['native_task_creation'] = True
            elif event['kind'] == 'native_task_dispatch':
                self.milestones['native_task_dispatch'] = True
            elif event['kind'] == 'native_drvkbd_worker_entry':
                self.milestones['native_key_worker_entry'] = True

    def set_contact(self, contact, pressed):
        if type(pressed) is not bool:
            raise ValueError('Contact state must be boolean')
        if self.powered_off:
            raise Trap('OT208 virtual board is off; Reset starts a new phone')
        return (self.keypad.press if pressed else self.keypad.release)(contact)

    def observe_native_queue(self, uc, address, width, user):
        previous = self.queue_evidence.counts['task_exchanges']
        event = self.queue_evidence.observe(address)
        if event is not None:
            self.trace('boot', 'native_queue_boundary', **event)
        if self.queue_evidence.counts['task_exchanges'] > previous:
            self.milestones['native_two_task_message_exchange'] = True
            self.trace('assertion', 'native_two_task_message_exchange', passed=True,
                       **self.queue_evidence.exchanges[-1])

    def diagnostic(self, result, error=None):
        return dict(machine='alcatel-ot208', result=result, error=error,
                    variant=self.profile.variant, variant_metadata=self.variant_metadata,
                    firmware_sha256=self.firmware_sha256,
                    settings=self.profile.snapshot(), registers=self.cpu.snapshot(),
                    recent_blocks=list(self.recent_blocks),
                    recent_mmio=list(self.board.accesses), milestones=self.milestones,
                    bounded_poll_waits=getattr(self.board, 'bounded_poll_waits', 0),
                    last_bounded_poll_deadline=getattr(self.board, 'last_bounded_poll_deadline', None),
                    hardware=self.hardware_snapshot(), task='bootstrap', remap=self.board.remap_state,
                    flash=self.flash.snapshot(), seed_state=self.board.seed_state,
                    virtual_otp_marker=(self.virtual_otp_marker.snapshot()
                        if getattr(self, 'virtual_otp_marker', None) is not None else None),
                    slow_clock=self.board.slow_clock.snapshot() if self.board.slow_clock is not None else None,
                    interrupts=self.interrupts.snapshot(), gpio=self.gpio.snapshot(),
                    downloads=self.downloads.snapshot(), lcd=self.lcd.snapshot(),
                    instruction_admissions=self.instruction_clock(),
                    device_clock_ticks=self.device_clock(),
                    sleep_elapsed_ticks=getattr(self, '_sleep_elapsed_ticks', 0),
                    idle_sleep=(self.idle_sleep.snapshot() if getattr(self, 'idle_sleep', None) is not None else None),
                    timers=self.timers.snapshot(),
                    tdma_clock=self.tdma_clock.snapshot() if self.tdma_clock is not None else None,
                    bsi=self.bsi.snapshot() if self.bsi is not None else None,
                    apc=self.apc.snapshot() if self.apc is not None else None,
                    afc=self.afc.snapshot() if self.afc is not None else None,
                    bpi=self.bpi.snapshot() if self.bpi is not None else None,
                    power_gates=self.board.power_gates.snapshot() if self.board.power_gates is not None else None,
                    dsp_patch=self.board.patch.snapshot() if self.board.patch is not None else None,
                    dsp_boot_peer=self.board.dsp_peer.snapshot() if self.board.dsp_peer is not None else None,
                    dsp_configuration=self.board.dsp_configuration.snapshot() if self.board.dsp_configuration is not None else None,
                    dsp_audio_configuration=self.board.dsp_audio_configuration.snapshot() if self.board.dsp_audio_configuration is not None else None,
                    known_mcu_sherif=self.board.sherif.snapshot() if self.board.sherif is not None else None,
                    dsp_bridge=self.board.dsp_bridge.snapshot() if self.board.dsp_bridge is not None else None,
                    dsp_runtime_audio_copy=(self.board.dsp_runtime_audio_copy.snapshot()
                        if getattr(self.board, 'dsp_runtime_audio_copy', None) is not None else None),
                    dsp_upsample_fir_copy=(self.dsp_upsample_fir_copy.snapshot()
                        if getattr(self, 'dsp_upsample_fir_copy', None) is not None else None),
                    dsp_second_upsample_fir_copy=(self.dsp_second_upsample_fir_copy.snapshot()
                        if getattr(self, 'dsp_second_upsample_fir_copy', None) is not None else None),
                    dsp_third_upsample_fir_copy=(self.dsp_third_upsample_fir_copy.snapshot()
                        if getattr(self, 'dsp_third_upsample_fir_copy', None) is not None else None),
                    afe_med_configuration_cycle=(self.afe_med_configuration_cycle.snapshot()
                        if getattr(self, 'afe_med_configuration_cycle', None) is not None else None),
                    afe_third_med_configuration_cycle=(self.afe_third_med_configuration_cycle.snapshot()
                        if getattr(self, 'afe_third_med_configuration_cycle', None) is not None else None),
                    opaque_afe_audio_operation_reassert=(self.opaque_afe_audio_operation_reassert.snapshot()
                        if getattr(self, 'opaque_afe_audio_operation_reassert', None) is not None else None),
                    opaque_third_afe_audio_operation_reassert=(self.opaque_third_afe_audio_operation_reassert.snapshot()
                        if getattr(self, 'opaque_third_afe_audio_operation_reassert', None) is not None else None),
                    afe_pending_audio_start=(self.afe_pending_audio_start.snapshot()
                        if getattr(self, 'afe_pending_audio_start', None) is not None else None),
                    vbi_pending_audio_notification=(self.vbi_pending_audio_notification.snapshot()
                        if getattr(self, 'vbi_pending_audio_notification', None) is not None else None),
                    vbi_second_audio_notification=(self.vbi_second_audio_notification.snapshot()
                        if getattr(self, 'vbi_second_audio_notification', None) is not None else None),
                    vbi_third_audio_notification=(self.vbi_third_audio_notification.snapshot()
                        if getattr(self, 'vbi_third_audio_notification', None) is not None else None),
                    analog_audio_power_request=(self.analog_audio_power_request.snapshot()
                        if getattr(self, 'analog_audio_power_request', None) is not None else None),
                    analog_shutdown_queued_zero=(self.analog_shutdown_queued_zero.snapshot()
                        if getattr(self, 'analog_shutdown_queued_zero', None) is not None else None),
                    virtual_commanded_off=(self.virtual_commanded_off.snapshot()
                        if getattr(self, 'virtual_commanded_off', None) is not None else None),
                    opaque_afe_shutdown_clear=(self.opaque_afe_shutdown_clear.snapshot()
                        if getattr(self, 'opaque_afe_shutdown_clear', None) is not None else None),
                    shutdown_audio_programming=(self.shutdown_audio_programming.snapshot()
                        if getattr(self, 'shutdown_audio_programming', None) is not None else None),
                    analog_shutdown_audio_ff=(self.analog_shutdown_audio_ff.snapshot()
                        if getattr(self,'analog_shutdown_audio_ff',None) is not None else None),
                    virtual_shutdown_audio_start=(self.virtual_shutdown_audio_start.snapshot()
                        if getattr(self, 'virtual_shutdown_audio_start', None) is not None else None),
                    native_shutdown_lifecycle=(self.native_shutdown_lifecycle.snapshot()
                        if getattr(self, 'native_shutdown_lifecycle', None) is not None else None),
                    virtual_rtc_power_off=(self.virtual_rtc_power_off.snapshot()
                        if getattr(self, 'virtual_rtc_power_off', None) is not None else None),
                    virtual_initial_playback_ack=(self.virtual_initial_playback_ack.snapshot()
                        if getattr(self, 'virtual_initial_playback_ack', None) is not None else None),
                    virtual_keytone_start=(self.virtual_keytone_start.snapshot()
                        if getattr(self, 'virtual_keytone_start', None) is not None else None),
                    virtual_second_keytone_start=(self.virtual_second_keytone_start.snapshot()
                        if getattr(self, 'virtual_second_keytone_start', None) is not None else None),
                    virtual_wt_stop_cycle=(self.virtual_wt_stop_cycle.snapshot()
                        if getattr(self, 'virtual_wt_stop_cycle', None) is not None else None),
                    virtual_shutdown_wt_stop=(self.virtual_shutdown_wt_stop.snapshot()
                        if getattr(self,'virtual_shutdown_wt_stop',None)is not None else None),
                    opaque_shutdown_audio_off_cycle=(self.opaque_shutdown_audio_off_cycle.snapshot()
                        if getattr(self,'opaque_shutdown_audio_off_cycle',None)is not None else None),
                    opaque_shutdown_analog_power=(self.opaque_shutdown_analog_power.snapshot()
                        if getattr(self,'opaque_shutdown_analog_power',None)is not None else None),
                    opaque_shutdown_analog_low2=(self.opaque_shutdown_analog_low2.snapshot()
                        if getattr(self,'opaque_shutdown_analog_low2',None)is not None else None),
                    analog_shutdown_final_zero=(self.analog_shutdown_final_zero.snapshot()
                        if getattr(self,'analog_shutdown_final_zero',None)is not None else None),
                    virtual_shutdown_final_off=(self.virtual_shutdown_final_off.snapshot()
                        if getattr(self,'virtual_shutdown_final_off',None)is not None else None),
                    opaque_afe_final_shutdown_clear=(self.opaque_afe_final_shutdown_clear.snapshot()
                        if getattr(self,'opaque_afe_final_shutdown_clear',None)is not None else None),
                    virtual_keytone_cycle=(self.virtual_keytone_cycle.snapshot()
                        if getattr(self, 'virtual_keytone_cycle', None) is not None else None),
                    keytone_power_output_cycle=(self.keytone_power_output_cycle.snapshot()
                        if getattr(self, 'keytone_power_output_cycle', None) is not None else None),
                    analog_queued_zero_request=(self.analog_queued_zero_request.snapshot()
                        if getattr(self, 'analog_queued_zero_request', None) is not None else None),
                    analog_second_keytone_queued_zero=(self.analog_second_keytone_queued_zero.snapshot()
                        if getattr(self, 'analog_second_keytone_queued_zero', None) is not None else None),
                    analog_second_keytone_queued_ff=(self.analog_second_keytone_queued_ff.snapshot()
                        if getattr(self, 'analog_second_keytone_queued_ff', None) is not None else None),
                    analog_third_queued_ff_request=(self.analog_third_queued_ff_request.snapshot()
                        if getattr(self, 'analog_third_queued_ff_request', None) is not None else None),
                    analog_pending_ff_restart_request=(self.analog_pending_ff_restart_request.snapshot()
                        if getattr(self, 'analog_pending_ff_restart_request', None) is not None else None),
                    virtual_wt_stop_service=(self.virtual_wt_stop_service.snapshot()
                        if getattr(self, 'virtual_wt_stop_service', None) is not None else None),
                    virtual_second_wt_stop_service=(self.virtual_second_wt_stop_service.snapshot()
                        if getattr(self, 'virtual_second_wt_stop_service', None) is not None else None),
                    virtual_third_wt_stop_service=(self.virtual_third_wt_stop_service.snapshot()
                        if getattr(self, 'virtual_third_wt_stop_service', None) is not None else None),
                    dsp_runtime_request=(self.dsp_runtime_request.snapshot()
                        if self.dsp_runtime_request is not None else None),
                    virtual_receive_underflow=(self.virtual_receive_underflow.snapshot()
                        if getattr(self, 'virtual_receive_underflow', None) is not None else None),
                    virtual_deferred_receive_underflow=(self.virtual_deferred_receive_underflow.snapshot()
                        if getattr(self, 'virtual_deferred_receive_underflow', None) is not None else None),
                    native_receive_job_cancellation=(self.native_receive_job_cancellation.snapshot()
                        if getattr(self, 'native_receive_job_cancellation', None) is not None else None),
                    dsp_runtime_request_epoch=(self.dsp_runtime_request_epoch.snapshot()
                        if getattr(self, 'dsp_runtime_request_epoch', None) is not None else None),
                    virtual_receive_job_underflow=(self.virtual_receive_job_underflow.snapshot()
                        if getattr(self, 'virtual_receive_job_underflow', None) is not None else None),
                    opaque_dsp_word=self.opaque_dsp_word.snapshot() if self.opaque_dsp_word is not None else None,
                    opaque_debug_control=self.opaque_debug_control.snapshot() if self.opaque_debug_control is not None else None,
                    opaque_audio_control=self.opaque_audio_control.snapshot() if self.opaque_audio_control is not None else None,
                    opaque_afe_coefficients=self.opaque_afe_coefficients.snapshot() if self.opaque_afe_coefficients is not None else None,
                    opaque_afe_vlb=self.opaque_afe_vlb.snapshot() if self.opaque_afe_vlb is not None else None,
                    opaque_afe_vlb_set=(self.opaque_afe_vlb_set.snapshot()
                        if getattr(self, 'opaque_afe_vlb_set', None) is not None else None),
                    opaque_bfe_backup=self.opaque_bfe_backup.snapshot() if self.opaque_bfe_backup is not None else None,
                    opaque_bfe_setup=self.opaque_bfe_setup.snapshot() if self.opaque_bfe_setup is not None else None,
                    dsp_calibration=self.dsp_calibration.snapshot() if self.dsp_calibration is not None else None,
                    virtual_calibration_failure=self.virtual_calibration_failure.snapshot() if self.virtual_calibration_failure is not None else None,
                    virtual_frame_marker=self.virtual_frame_marker.snapshot() if self.virtual_frame_marker is not None else None,
                    opaque_frame_marker=self.opaque_frame_marker.snapshot() if self.opaque_frame_marker is not None else None,
                    opaque_dsp_debug_cache=self.opaque_dsp_debug_cache.snapshot() if self.opaque_dsp_debug_cache is not None else None,
                    opaque_dsp_debug_discard=self.opaque_dsp_debug_discard.snapshot() if self.opaque_dsp_debug_discard is not None else None,
                    opaque_dsp_masked_echo=self.opaque_dsp_masked_echo.snapshot() if self.opaque_dsp_masked_echo is not None else None,
                    opaque_idle_emi_fence=(self.opaque_idle_emi_fence.snapshot()
                        if getattr(self, 'opaque_idle_emi_fence', None) is not None else None),
                    sim_dma_status_receipt=(self.sim_dma_status_receipt.snapshot()
                        if getattr(self, 'sim_dma_status_receipt', None) is not None else None),
                    opaque_completed_sim_dma_fence=(self.opaque_completed_sim_dma_fence.snapshot()
                        if getattr(self, 'opaque_completed_sim_dma_fence', None) is not None else None),
                    retired_sim_dma_status_receipt=(self.retired_sim_dma_status_receipt.snapshot()
                        if getattr(self, 'retired_sim_dma_status_receipt', None) is not None else None),
                    opaque_retired_sim_dma_fence=(self.opaque_retired_sim_dma_fence.snapshot()
                        if getattr(self, 'opaque_retired_sim_dma_fence', None) is not None else None),
                    opaque_retired_sim_dma_irq_fence=(self.opaque_retired_sim_dma_irq_fence.snapshot()
                        if getattr(self, 'opaque_retired_sim_dma_irq_fence', None) is not None else None),
                    opaque_completed_sim_dma_irq_fence=(self.opaque_completed_sim_dma_irq_fence.snapshot()
                        if getattr(self, 'opaque_completed_sim_dma_irq_fence', None) is not None else None),
                    opaque_pending_sim_dma_irq_fence=(self.opaque_pending_sim_dma_irq_fence.snapshot()
                        if getattr(self, 'opaque_pending_sim_dma_irq_fence', None) is not None else None),
                    sim_t0_publication_receipt=(self.sim_t0_publication_receipt.snapshot()
                        if getattr(self, 'sim_t0_publication_receipt', None) is not None else None),
                    opaque_published_sim_dma_irq_fence=(self.opaque_published_sim_dma_irq_fence.snapshot()
                        if getattr(self, 'opaque_published_sim_dma_irq_fence', None) is not None else None),
                    opaque_idle_emi_recovery=(self.opaque_idle_emi_recovery.snapshot()
                        if getattr(self, 'opaque_idle_emi_recovery', None) is not None else None),
                    afe_configuration=self.board.afe.snapshot() if self.board.afe is not None else None,
                    bfe_configuration=self.board.bfe.snapshot() if self.board.bfe is not None else None,
                    auxiliary_adc=self.board.auxadc.snapshot() if self.board.auxadc is not None else None,
                    dma_idle=self.board.dma.snapshot() if self.board.dma is not None else None,
                    sim_startup=(self.board.sim_startup.snapshot()
                        if getattr(self.board, 'sim_startup', None) is not None else None),
                    sim_retry_configuration=(self.board.sim_startup.retry_configuration_snapshot()
                        if getattr(self.board, 'sim_startup', None) is not None else None),
                    opaque_sim_status=(self.opaque_sim_status.snapshot()
                        if getattr(self, 'opaque_sim_status', None) is not None else None),
                    opaque_sim_status_second=(self.opaque_sim_status_second.snapshot()
                        if getattr(self, 'opaque_sim_status_second', None) is not None else None),
                    opaque_sim_control=(self.opaque_sim_control.snapshot()
                        if getattr(self, 'opaque_sim_control', None) is not None else None),
                    sim_dma=self.sim_dma.snapshot() if getattr(self, 'sim_dma', None) is not None else None,
                    opaque_sim_t0_diagnostics=(self.opaque_sim_t0_diagnostics.snapshot()
                        if getattr(self, 'opaque_sim_t0_diagnostics', None) is not None else None),
                    virtual_sim_card=(self.virtual_sim_card.snapshot()
                        if getattr(self, 'virtual_sim_card', None) is not None else None),
                    virtual_sim_no_atr=(self.virtual_sim_no_atr.snapshot()
                        if getattr(self, 'virtual_sim_no_atr', None) is not None else None),
                    opaque_sim_diagnostics=(self.opaque_sim_diagnostics.snapshot()
                        if getattr(self, 'opaque_sim_diagnostics', None) is not None else None),
                    opaque_sim_deactivation_probe=(self.opaque_sim_deactivation_probe.snapshot()
                        if getattr(self, 'opaque_sim_deactivation_probe', None) is not None else None),
                    opaque_sim_retry_status=(self.opaque_sim_retry_status.snapshot()
                        if getattr(self, 'opaque_sim_retry_status', None) is not None else None),
                    virtual_sim_deactivation=(self.virtual_sim_deactivation.snapshot()
                        if getattr(self, 'virtual_sim_deactivation', None) is not None else None),
                    virtual_sim_initial_retries=(self.virtual_sim_initial_retries.snapshot()
                        if getattr(self, 'virtual_sim_initial_retries', None) is not None else None),
                    opaque_shutdown_sim_off_probe=(self.opaque_shutdown_sim_off_probe.snapshot()
                        if getattr(self,'opaque_shutdown_sim_off_probe',None)is not None else None),
                    virtual_fm_no_ack=(self.virtual_fm_no_ack.snapshot()
                        if getattr(self, 'virtual_fm_no_ack', None) is not None else None),
                    virtual_fm_id_no_ack=(self.virtual_fm_id_no_ack.snapshot()
                        if getattr(self, 'virtual_fm_id_no_ack', None) is not None else None),
                    fm_irq_spill=(self.fm_irq_spill.snapshot() if self.fm_irq_spill is not None else None),
                    opaque_dsp_bit0_control=(self.opaque_dsp_bit0_control.snapshot()
                        if getattr(self, 'opaque_dsp_bit0_control', None) is not None else None),
                    voice_afe_requests=(self.voice_afe_requests.snapshot()
                        if self.voice_afe_requests is not None else None),
                    voice_analog_bias_request=(self.voice_analog_bias_request.snapshot()
                        if self.voice_analog_bias_request is not None else None),
                    headset_route_analog_ff_request=(self.headset_route_analog_ff_request.snapshot()
                        if self.headset_route_analog_ff_request is not None else None),
                    voice_dac_route_requests=(self.voice_dac_route_requests.snapshot()
                        if self.voice_dac_route_requests is not None else None),
                    virtual_headset_adc_input=(self.virtual_headset_adc_input.snapshot()
                        if self.virtual_headset_adc_input is not None else None),
                    opaque_voice_limiter_bit0=(self.opaque_voice_limiter_bit0.snapshot()
                        if self.opaque_voice_limiter_bit0 is not None else None),
                    opaque_dsp_bit0_clear=(self.opaque_dsp_bit0_clear.snapshot()
                        if getattr(self,'opaque_dsp_bit0_clear',None)is not None else None),
                    opaque_audio_off_control=(self.opaque_audio_off_control.snapshot()
                        if getattr(self, 'opaque_audio_off_control', None) is not None else None),
                    opaque_second_audio_off_control=(self.opaque_second_audio_off_control.snapshot()
                        if getattr(self, 'opaque_second_audio_off_control', None) is not None else None),
                    opaque_third_audio_off_control=(self.opaque_third_audio_off_control.snapshot()
                        if getattr(self, 'opaque_third_audio_off_control', None) is not None else None),
                    analog_shutdown_output_cycle=(self.analog_shutdown_output_cycle.snapshot()
                        if getattr(self, 'analog_shutdown_output_cycle', None) is not None else None),
                    native_audio_programming_cycle=(self.native_audio_programming_cycle.snapshot()
                        if getattr(self, 'native_audio_programming_cycle', None) is not None else None),
                    opaque_analog_audio_power_read=(self.opaque_analog_audio_power_read.snapshot()
                        if getattr(self, 'opaque_analog_audio_power_read', None) is not None else None),
                    opaque_second_analog_audio_power_read=(self.opaque_second_analog_audio_power_read.snapshot()
                        if getattr(self, 'opaque_second_analog_audio_power_read', None) is not None else None),
                    opaque_voice_analog_nonzero_read=(self.opaque_voice_analog_nonzero_read.snapshot()
                        if self.opaque_voice_analog_nonzero_read is not None else None),
                    opaque_voice_dac_shutdown=(self.opaque_voice_dac_shutdown.snapshot()
                        if self.opaque_voice_dac_shutdown is not None else None),
                    opaque_vapdn_route_update=(self.opaque_vapdn_route_update.snapshot()
                        if self.opaque_vapdn_route_update is not None else None),
                    virtual_voice_audio_off_zero=(self.virtual_voice_audio_off_zero.snapshot()
                        if self.virtual_voice_audio_off_zero is not None else None),
                    opaque_voice_afe_off_clear=(self.opaque_voice_afe_off_clear.snapshot()
                        if self.opaque_voice_afe_off_clear is not None else None),
                    opaque_analog_audio_power_low2_clear=(self.opaque_analog_audio_power_low2_clear.snapshot()
                        if getattr(self, 'opaque_analog_audio_power_low2_clear', None) is not None else None),
                    opaque_second_analog_audio_power_low2_clear=(self.opaque_second_analog_audio_power_low2_clear.snapshot()
                        if getattr(self, 'opaque_second_analog_audio_power_low2_clear', None) is not None else None),
                    analog_revision=self.board.analog_revision.snapshot() if self.board.analog_revision is not None else None,
                    conversions=self.board.conversions, keypad=self.keypad.snapshot(),
                    boot_power_contact=self.boot_power_contact,
                    external_interrupts=self.external_interrupts.snapshot(),
                    virtual_headset=(self.virtual_headset.snapshot() if self.virtual_headset is not None else None),
                    uarts=self.uarts.snapshot(),
                    rtc=self.rtc.snapshot(), display=self.display.snapshot(), security=self.security.snapshot(),
                    native_key_event_count=self.native_key_event_count,
                    native_key_events=list(self.native_key_events),
                    native_security_call_count=self.native_security_call_count,
                    native_security_calls=list(self.native_security_calls),
                    native_tasks=self.task_evidence.snapshot() if self.task_evidence is not None else None,
                    native_queues=self.queue_evidence.snapshot() if self.queue_evidence is not None else None,
                    pending_contact_irq=self._pending_contact_irq)
