"""Construct fresh native audio resources; issue no guest event or write."""
from .analog_shutdown_cycle import AnalogShutdownCycle
from .audio_programming_cycle import live_programming_snapshot
from .native_audio_programming_epoch import NativeAudioProgrammingEpoch
from .virtual_keytone_epoch import VirtualKeytoneEpoch
from .keytone_power_output_epoch import KeytonePowerOutputEpoch


def followup_resources(machine, *, serial, stop, off, previous_shutdowns,
                       previous_programs, previous_stops, previous_starts):
    m = machine
    shutdown = AnalogShutdownCycle(m.firmware.data, cycle_serial=serial,
        memory_read=m.read, registers=lambda n: m.cpu.reg(n),
        authored_power_word=lambda: m.board.afe.backing.get(0x80500208),
        analog_power_snapshot=m.analog_audio_power_request.snapshot,
        stop_snapshot=stop.snapshot, audio_off_snapshot=off.snapshot,
        afe_start_snapshot=m.afe_pending_audio_start.snapshot,
        prior_shutdown_snapshots=tuple(item.snapshot for item in previous_shutdowns),
        stop_register_queue=lambda: stop._register_queue_before,
        record_partial_clear=m.analog_audio_power_request.record_shutdown_cycle_low2,
        enabled=True)

    def programming_history():
        # The programming validators consume this history synchronously and
        # copy any row they normalize before hashing.
        return dict(
            fir=[m.dsp_upsample_fir_copy.snapshot(), m.dsp_second_upsample_fir_copy.snapshot(),
                m.dsp_third_upsample_fir_copy.snapshot(), *(item._fir_snapshot() for item in previous_programs)],
            med=[m.afe_med_configuration_cycle.snapshot(), m.afe_third_med_configuration_cycle.snapshot(),
                *(item._med_snapshot() for item in previous_programs)],
            operation=[m.opaque_afe_audio_operation_reassert.snapshot(), m.opaque_third_afe_audio_operation_reassert.snapshot(),
                *(item._operation.snapshot() for item in previous_programs)],
            vbi=[m.vbi_pending_audio_notification.snapshot(), m.vbi_second_audio_notification.snapshot(),
                m.vbi_third_audio_notification.snapshot(),
                *(live_programming_snapshot(item.snapshot) for item in previous_programs)])

    program = NativeAudioProgrammingEpoch(m.firmware.data, m.board.afe.backing,
        cycle_serial=serial+1, memory_read=m.read, registers=lambda n: m.cpu.reg(n),
        previous_programming_snapshots=programming_history,
        third_wt_snapshot=stop.snapshot, third_audio_off_snapshot=off.snapshot,
        analog_shutdown_snapshot=shutdown.snapshot,
        analog_power_snapshot=m.analog_audio_power_request.snapshot,
        afe_start_snapshot=m.afe_pending_audio_start.snapshot,
        sherif_snapshot=m.board.sherif.snapshot,
        sherif_words=lambda: dict(m.board.sherif.known_words),
        sherif_write_count=lambda: m.board.sherif.counts['writes'],
        device_clock=m.device_clock, enabled=True)
    tone = VirtualKeytoneEpoch(m.firmware.data, cycle_serial=serial,
        memory_read=m.read, registers=lambda n: m.cpu.reg(n),
        authored_word=lambda: (m.board.sherif.known_words.get(0x5800041C), m.board.sherif.word_known_mask(0x5800041C)),
        sherif_snapshot=lambda: m.board.sherif.snapshot(audio_scope=True),
        sherif_write_count=lambda: m.board.sherif.counts['writes'],
        programming_snapshot=program.snapshot, shutdown_snapshot=shutdown.snapshot,
        analog_power_snapshot=m.analog_audio_power_request.snapshot, stop_snapshot=stop.snapshot,
        prior_stop_snapshots=tuple(item.snapshot for item in previous_stops),
        prior_start_snapshots=tuple(item.snapshot for item in previous_starts),
        initial_ack_snapshot=m.initial_playback_ack_snapshot,
        afe_start_snapshot=m.afe_pending_audio_start.snapshot, device_clock=m.device_clock,
        enabled=m.profile.audio_cycle_policy == 'virtual-request-cycles')
    power = KeytonePowerOutputEpoch(m.firmware.data, cycle_serial=serial,
        memory_read=m.read, registers=lambda n: m.cpu.reg(n),
        keytone_snapshot=tone.snapshot, programming_snapshot=program.snapshot,
        sherif_snapshot=m.board.sherif.snapshot,
        shutdown_snapshot=shutdown.snapshot, stop_snapshot=stop.snapshot,
        analog_power_snapshot=m.analog_audio_power_request.snapshot,
        afe_start_snapshot=m.afe_pending_audio_start.snapshot,
        known_gain_word=lambda: m.board.afe.backing.get(0x80500200),
        record_output=m.analog_audio_power_request.record_keytone_cycle_output,
        device_clock=m.device_clock, enabled=True)
    tone.configure_queued_zero_snapshot(power.zero_snapshot)
    tone.configure_queued_ff_snapshot(power.ff_snapshot)
    return shutdown, program, tone, power
