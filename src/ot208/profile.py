"""Explicit OT-208 hypotheses and overrideable virtual-board policies."""
from dataclasses import asdict, dataclass, fields, replace
import json
from pathlib import Path
from phoneemu.sim_card import LocalSIMProfile


FIRMWARE_SHA256 = '899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0'


@dataclass(frozen=True)
class OT208Profile:
    machine: str = 'alcatel-ot208'
    variant: str = 'original'
    # BLX instructions establish ARMv5+, not the historical silicon revision.
    backend: str = 'ARM926'
    image_base: int = 0x08000000
    entry: int = 0
    reset_cpsr: int = 0xD3
    boot_window_size: int = 0x1000
    ram_base: int = 0x40000000
    ram_size: int = 0x9000
    low_ram_size: int = 0x100000
    quantum: int = 100000
    mode: str = 'strict'
    remap: bool = True
    boot_registers: bool = True
    hardware_code: int = 0x6223
    software_revision: int = 0
    boot_flags: int = 0
    reset_reason: int = 0
    nor_identification: bool = True
    manufacturer_id: int = 0x01
    device_id: int = 0x227E
    memory_controller: bool = True
    clock_setup: bool = True
    seed_completion: bool = True
    seed_low: int = 0x300
    seed_high: int = 0
    assert_bootstrap: bool = True
    board_init: bool = True
    interrupts: bool = True
    startup_config: bool = True
    downloads: bool = True
    gpio: bool = True
    gpio_input0: int = 0
    gpio_input1: int = 0
    lcd: bool = True
    advanced_startup: bool = True
    timers: bool = True
    instructions_per_tick: int = 32
    boot_inputs: bool = True
    power_cause: int = 0
    external_pin_levels: int = 0
    keypad: bool = True
    boot_power: bool = True
    uarts: bool = True
    i2c_setup: bool = True
    rtc_calendar: bool = True
    capture_frames: bool = True
    frame_width: int = 128
    frame_height: int = 128
    coordinate_bias: int = 128
    timestamp: bool = True
    timestamp_divisor: int = 32
    tdma_divisor: int = 32
    bsi_boot_data: int = 0
    bsi_boot_aux: int = 0
    feature_flags: int = 0x8000
    release_boot_power: bool = True
    security_engine: bool = True
    security_replay: str | None = None
    secro_policy: str = 'strict'
    nvram_policy: str = 'strict'
    otp_marker_policy: str = 'strict'
    sim_policy: str = 'strict'
    sim_shutdown_policy: str = 'strict'
    sim_retry_policy: str = 'strict'
    sim: LocalSIMProfile | None = None
    fm_serial_policy: str = 'strict'
    dsp_policy: str = 'strict'
    calibration_policy: str = 'strict'
    frame_control_policy: str = 'strict'
    frame_control_repeat_policy: str = 'strict'
    receive_policy: str = 'strict'
    deferred_receive_policy: str = 'strict'
    receive_job_policy: str = 'strict'
    receive_job2_policy: str = 'strict'
    playback_ack_policy: str = 'strict'
    wt_stop_policy: str = 'strict'
    keytone_start_policy: str = 'strict'
    second_wt_stop_policy: str = 'strict'
    second_keytone_start_policy: str = 'strict'
    third_wt_stop_policy: str = 'strict'
    keytone_cycle_policy: str = 'strict'
    audio_cycle_policy: str = 'strict'
    shutdown_policy: str = 'strict'
    shutdown_audio_start_policy: str = 'strict'
    shutdown_wt_stop_policy: str = 'strict'
    shutdown_final_policy: str = 'strict'
    adc_policy: str = 'strict'
    adc_voltage_raw: int | None = None
    adc_temperature_raw: int | None = None
    headset_adc_policy: str = 'strict'
    voice_audio_off_policy: str = 'strict'
    analog_revision: int | None = None
    keypad_irq: bool = True
    poll_limit: int = 10000

    def __post_init__(self):
        if self.machine != 'alcatel-ot208':
            raise ValueError('OT-208 profile machine must be alcatel-ot208')
        if self.variant not in ('original', 'alnl1-unlocked'):
            raise ValueError('variant must be original or explicitly selected alnl1-unlocked')
        for name in ('image_base', 'entry', 'reset_cpsr', 'boot_window_size',
                     'ram_base', 'ram_size', 'low_ram_size', 'quantum', 'poll_limit',
                     'hardware_code', 'software_revision', 'boot_flags', 'reset_reason',
                     'manufacturer_id', 'device_id', 'seed_low', 'seed_high', 'gpio_input0', 'gpio_input1', 'instructions_per_tick', 'power_cause', 'external_pin_levels', 'frame_width', 'frame_height', 'coordinate_bias', 'timestamp_divisor', 'tdma_divisor', 'bsi_boot_data', 'bsi_boot_aux', 'feature_flags'):
            value = getattr(self, name)
            if type(value) is not int or not 0 <= value <= 0xFFFFFFFF:
                raise ValueError(f'{name} must be an unsigned 32-bit integer')
        if self.variant == 'alnl1-unlocked' and self.ram_size < 0xA000:
            raise ValueError('alnl1-unlocked scatter requires explicit ram_size >= 0xa000')
        if self.backend not in ('ARM926', 'TI925T'):
            raise ValueError('backend must be ARM926 or TI925T')
        if self.mode not in ('strict', 'ui-first'):
            raise ValueError('mode must be strict or ui-first; unknown services always trap')
        if any(type(getattr(self, n)) is not bool for n in ('remap', 'boot_registers', 'nor_identification', 'memory_controller', 'clock_setup', 'seed_completion', 'assert_bootstrap', 'board_init', 'interrupts', 'startup_config', 'downloads', 'gpio', 'lcd', 'advanced_startup', 'timers', 'boot_inputs', 'keypad', 'boot_power', 'uarts', 'i2c_setup', 'rtc_calendar', 'capture_frames', 'timestamp', 'release_boot_power', 'security_engine', 'keypad_irq')):
            raise ValueError('board policy switches must be boolean')
        if self.security_replay is not None and (not isinstance(self.security_replay, str) or not self.security_replay):
            raise ValueError('security_replay must be an external manifest path or null')
        if self.security_replay is not None and (self.mode != 'ui-first' or not self.security_engine):
            raise ValueError('security_replay requires ui-first mode with the Security Engine enabled')
        if self.secro_policy not in ('strict', 'provided-clear'):
            raise ValueError('secro_policy must be strict or explicitly selected provided-clear')
        if self.secro_policy == 'provided-clear' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or not self.security_engine or self.security_replay is not None):
            raise ValueError('provided-clear SECRO requires alnl1-unlocked, ui-first, enabled Security Engine and no replay')
        if self.nvram_policy not in ('strict', 'virtual'):
            raise ValueError('nvram_policy must be strict or explicitly selected virtual')
        if self.nvram_policy == 'virtual' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or self.secro_policy != 'provided-clear'):
            raise ValueError('virtual NVRAM requires alnl1-unlocked, ui-first and provided-clear SECRO')
        if self.otp_marker_policy not in ('strict', 'virtual-unprovisioned'):
            raise ValueError('otp_marker_policy must be strict or explicitly selected virtual-unprovisioned')
        if self.otp_marker_policy == 'virtual-unprovisioned' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or self.nvram_policy != 'virtual' or not self.nor_identification):
            raise ValueError('virtual-unprovisioned OTP marker requires the unlocked virtual-NVRAM profile and NOR')
        if self.dsp_policy not in ('strict', 'boot-peer'):
            raise ValueError('dsp_policy must be strict or explicitly selected boot-peer')
        if self.dsp_policy == 'boot-peer' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or not self.startup_config):
            raise ValueError('DSP boot-peer requires alnl1-unlocked, ui-first and startup configuration')
        if self.playback_ack_policy not in ('strict', 'virtual-initial-ack'):
            raise ValueError('playback_ack_policy must be strict or explicitly selected virtual-initial-ack')
        if self.playback_ack_policy == 'virtual-initial-ack' and (
                self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or not self.startup_config or self.dsp_policy != 'boot-peer'):
            raise ValueError('virtual-initial-ack playback input requires the unlocked ui-first boot-peer startup profile')
        if self.wt_stop_policy not in ('strict', 'virtual-first-stop'):
            raise ValueError('wt_stop_policy must be strict or explicitly selected virtual-first-stop')
        if self.wt_stop_policy == 'virtual-first-stop' and (
                self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or self.dsp_policy != 'boot-peer' or not self.startup_config
                or not self.interrupts or not self.timers
                or self.playback_ack_policy != 'virtual-initial-ack'):
            raise ValueError('virtual-first-stop requires the unlocked initial-playback profile, timers and interrupts')
        if self.keytone_start_policy not in ('strict', 'virtual-first-keytone-start'):
            raise ValueError('keytone_start_policy must be strict or explicitly selected virtual-first-keytone-start')
        if self.keytone_start_policy == 'virtual-first-keytone-start' and (
                self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or self.dsp_policy != 'boot-peer' or not self.startup_config
                or not self.interrupts or not self.timers
                or self.playback_ack_policy != 'virtual-initial-ack'
                or self.wt_stop_policy != 'virtual-first-stop'):
            raise ValueError('virtual-first-keytone-start requires the unlocked initial-playback/first-stop profile, timers and interrupts')
        if self.second_wt_stop_policy not in ('strict', 'virtual-second-stop'):
            raise ValueError('second_wt_stop_policy must be strict or explicitly selected virtual-second-stop')
        if self.second_wt_stop_policy == 'virtual-second-stop' and (
                self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or self.dsp_policy != 'boot-peer' or not self.startup_config
                or not self.interrupts or not self.timers
                or self.playback_ack_policy != 'virtual-initial-ack'
                or self.wt_stop_policy != 'virtual-first-stop'
                or self.keytone_start_policy != 'virtual-first-keytone-start'):
            raise ValueError('virtual-second-stop requires the unlocked initial-playback/first-stop/keytone startup profile, timers and interrupts')
        if self.second_keytone_start_policy not in ('strict', 'virtual-second-keytone-start'):
            raise ValueError('second_keytone_start_policy must be strict or explicitly selected virtual-second-keytone-start')
        if self.second_keytone_start_policy == 'virtual-second-keytone-start' and (
                self.second_wt_stop_policy != 'virtual-second-stop'
                or self.keytone_start_policy != 'virtual-first-keytone-start'
                or self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or not self.timers or not self.interrupts):
            raise ValueError('virtual-second-keytone-start requires the verified unlocked second-stop profile, timers and interrupts')
        if self.third_wt_stop_policy not in ('strict', 'virtual-third-stop'):
            raise ValueError('third_wt_stop_policy must be strict or explicitly selected virtual-third-stop')
        if self.third_wt_stop_policy == 'virtual-third-stop' and (
                self.second_keytone_start_policy != 'virtual-second-keytone-start'
                or self.second_wt_stop_policy != 'virtual-second-stop'
                or self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or self.dsp_policy != 'boot-peer' or not self.startup_config
                or not self.timers or not self.interrupts):
            raise ValueError('virtual-third-stop requires the verified unlocked second-keytone profile, timers and interrupts')
        if self.keytone_cycle_policy not in ('strict', 'virtual-cycle3-start'):
            raise ValueError('keytone_cycle_policy must be strict or explicitly selected virtual-cycle3-start')
        if self.keytone_cycle_policy == 'virtual-cycle3-start' and (
                self.third_wt_stop_policy != 'virtual-third-stop'
                or self.second_keytone_start_policy != 'virtual-second-keytone-start'
                or self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or self.dsp_policy != 'boot-peer' or not self.startup_config
                or not self.timers or not self.interrupts):
            raise ValueError('virtual-cycle3-start requires the verified unlocked third-stop profile, timers and interrupts')
        if self.audio_cycle_policy not in ('strict', 'virtual-request-cycles'):
            raise ValueError('audio_cycle_policy must be strict or virtual-request-cycles')
        if (self.audio_cycle_policy == 'virtual-request-cycles'
                and self.keytone_cycle_policy != 'virtual-cycle3-start'):
            raise ValueError('virtual-request-cycles requires the verified unlocked keytone profile')
        if self.shutdown_policy not in ('strict', 'virtual-commanded-off'):
            raise ValueError('shutdown_policy must be strict or explicitly selected virtual-commanded-off')
        if self.shutdown_policy == 'virtual-commanded-off' and (
                self.audio_cycle_policy != 'virtual-request-cycles'
                or self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or self.dsp_policy != 'boot-peer' or not self.startup_config
                or not self.timers or not self.interrupts):
            raise ValueError('virtual-commanded-off requires the verified unlocked native audio-cycle startup profile')
        if self.shutdown_audio_start_policy not in ('strict', 'virtual-feeling-off-start'):
            raise ValueError('shutdown_audio_start_policy must be strict or explicitly selected virtual-feeling-off-start')
        if (self.shutdown_audio_start_policy == 'virtual-feeling-off-start'
                and self.shutdown_policy != 'virtual-commanded-off'):
            raise ValueError('virtual-feeling-off-start requires the verified commanded-shutdown audio profile')
        if self.shutdown_wt_stop_policy not in ('strict','virtual-feeling-off-stop'):
            raise ValueError('shutdown_wt_stop_policy must be strict or explicitly selected virtual-feeling-off-stop')
        if (self.shutdown_wt_stop_policy=='virtual-feeling-off-stop'
                and self.shutdown_audio_start_policy!='virtual-feeling-off-start'):
            raise ValueError('virtual-feeling-off-stop requires the verified distinct Feeling_Off start policy')
        if self.shutdown_final_policy not in('strict','virtual-resource99-final-off'):
            raise ValueError('shutdown_final_policy must be strict or explicitly selected virtual-resource99-final-off')
        if (self.shutdown_final_policy=='virtual-resource99-final-off'
                and self.shutdown_wt_stop_policy!='virtual-feeling-off-stop'):
            raise ValueError('virtual-resource99-final-off requires the verified separate Feeling_Off stop profile')
        if self.calibration_policy not in ('strict', 'virtual-failure'):
            raise ValueError('calibration_policy must be strict or explicitly selected virtual-failure')
        if self.calibration_policy == 'virtual-failure' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or self.dsp_policy != 'boot-peer'):
            raise ValueError('virtual-failure calibration_policy requires alnl1-unlocked, ui-first and DSP boot-peer')
        if self.frame_control_policy not in ('strict', 'virtual-input'):
            raise ValueError('frame_control_policy must be strict or explicitly selected virtual-input')
        if self.frame_control_policy == 'virtual-input' and self.calibration_policy != 'virtual-failure':
            raise ValueError('virtual-input frame_control_policy requires the explicit unlocked virtual-failure profile')
        if self.frame_control_repeat_policy not in ('strict', 'verified-requests'):
            raise ValueError('frame_control_repeat_policy must be strict or explicitly selected verified-requests')
        if (self.frame_control_repeat_policy == 'verified-requests'
                and self.frame_control_policy != 'virtual-input'):
            raise ValueError('verified-requests frame_control_repeat_policy requires the explicit virtual-input policy')
        if self.receive_policy not in ('strict', 'virtual-underflow'):
            raise ValueError('receive_policy must be strict or explicitly selected virtual-underflow')
        if self.receive_policy == 'virtual-underflow' and (
                self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or self.frame_control_policy != 'virtual-input' or not self.startup_config
                or not self.advanced_startup or not self.timers):
            raise ValueError('virtual-underflow receive input requires the unlocked virtual-input startup/timer profile')
        if self.deferred_receive_policy not in ('strict', 'virtual-underflow'):
            raise ValueError('deferred_receive_policy must be strict or explicitly selected virtual-underflow')
        if self.deferred_receive_policy == 'virtual-underflow' and (
                self.receive_policy != 'virtual-underflow'
                or self.frame_control_repeat_policy != 'verified-requests'):
            raise ValueError('deferred receive input requires the explicit immediate input and verified frame-request policies')
        if self.receive_job_policy not in ('strict', 'virtual-underflow'):
            raise ValueError('receive_job_policy must be strict or explicitly selected virtual-underflow')
        if self.receive_job_policy == 'virtual-underflow' and (
                self.deferred_receive_policy != 'virtual-underflow'
                or self.frame_control_repeat_policy != 'verified-requests'):
            raise ValueError('receive job input requires the explicit immediate/deferred inputs and verified frame-request policies')
        if self.receive_job2_policy not in ('strict','virtual-underflow-job2'):
            raise ValueError('receive_job2_policy must be strict or explicitly selected virtual-underflow-job2')
        if self.receive_job2_policy == 'virtual-underflow-job2' and self.receive_job_policy != 'virtual-underflow':
            raise ValueError('virtual-underflow-job2 requires the separately selected original finite receive-job policy')
        if self.sim_policy not in ('strict', 'virtual-no-atr', 'virtual-card'):
            raise ValueError('sim_policy must be strict or explicitly selected virtual-no-atr/virtual-card')
        if self.sim is not None:
            sim = LocalSIMProfile.from_settings(self.sim)
            if sim.inserted != (self.sim_policy == 'virtual-card'):
                raise ValueError('sim.inserted must match the selected OT208 SIM controller')
            object.__setattr__(self, 'sim', sim)
        if self.sim_policy == 'virtual-no-atr' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or self.frame_control_policy != 'virtual-input'
                or not self.timers or not self.interrupts):
            raise ValueError('virtual-no-atr SIM requires the unlocked virtual-input profile with timers and interrupts')
        if self.sim_policy == 'virtual-card' and (self.variant != 'alnl1-unlocked'
                or self.mode != 'ui-first' or self.frame_control_policy != 'virtual-input'
                or not self.startup_config or not self.timers or not self.interrupts):
            raise ValueError('virtual-card SIM requires the unlocked virtual-input startup profile with timers and interrupts')
        if self.sim_shutdown_policy not in ('strict', 'virtual-completion'):
            raise ValueError('sim_shutdown_policy must be strict or explicitly selected virtual-completion')
        if self.sim_shutdown_policy == 'virtual-completion' and self.sim_policy != 'virtual-no-atr':
            raise ValueError('virtual-completion SIM shutdown requires the explicit virtual-no-atr SIM policy')
        if self.sim_retry_policy not in ('strict', 'virtual-no-response'):
            raise ValueError('sim_retry_policy must be strict or explicitly selected virtual-no-response')
        if self.sim_retry_policy == 'virtual-no-response' and (
                self.sim_policy != 'virtual-no-atr' or self.sim_shutdown_policy != 'virtual-completion'):
            raise ValueError('virtual-no-response SIM retries require both explicit initial SIM policies')
        if self.fm_serial_policy not in ('strict', 'virtual-no-ack'):
            raise ValueError('fm_serial_policy must be strict or explicitly selected virtual-no-ack')
        if self.fm_serial_policy == 'virtual-no-ack' and (
                self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or self.frame_control_policy != 'virtual-input' or not self.gpio or not self.startup_config):
            raise ValueError('virtual-no-ack FM serial input requires the unlocked virtual-input GPIO/startup profile')
        if self.adc_policy not in ('strict', 'virtual-battery'):
            raise ValueError('adc_policy must be strict or explicitly selected virtual-battery')
        for name in ('adc_voltage_raw', 'adc_temperature_raw'):
            value = getattr(self, name)
            if value is not None and (type(value) is not int or not 0 <= value <= 0x3FF):
                raise ValueError(f'{name} must be null or an explicit unsigned 10-bit ADC input')
        if self.adc_policy == 'virtual-battery' and (self.frame_control_policy != 'virtual-input'
                or not self.timers or self.adc_voltage_raw is None or self.adc_temperature_raw is None):
            raise ValueError('virtual-battery adc_policy requires the unlocked virtual-input profile, timers and both explicit raw inputs')
        if self.headset_adc_policy not in ('strict', 'virtual-headset-raw400'):
            raise ValueError('headset_adc_policy must be strict or explicitly selected virtual-headset-raw400')
        if self.headset_adc_policy == 'virtual-headset-raw400' and (
                self.variant != 'alnl1-unlocked' or self.mode != 'ui-first'
                or not self.boot_inputs or not self.interrupts or not self.timers
                or self.adc_policy != 'virtual-battery'):
            raise ValueError('Virtual headset ADC requires the unlocked interactive virtual-battery board')
        from .sim_call_audio_idle import IDLE_POLICIES, GAME_POLICY, PREVIEW_POLICY
        if self.voice_audio_off_policy not in ('strict', 'virtual-post-voice-zero', *IDLE_POLICIES):
            raise ValueError('Unsupported voice_audio_off_policy')
        if self.voice_audio_off_policy != 'strict' and (
                self.variant!='alnl1-unlocked' or self.mode!='ui-first'):
            raise ValueError('Virtual audio idle inputs require the unlocked interactive board')
        if self.voice_audio_off_policy in IDLE_POLICIES and self.voice_audio_off_policy != PREVIEW_POLICY and self.sim_policy != 'virtual-card':
            raise ValueError('Virtual SIM call and game-start idle inputs require the local TEST SIM')
        if self.voice_audio_off_policy in (GAME_POLICY, PREVIEW_POLICY) and self.audio_cycle_policy != 'virtual-request-cycles':
            raise ValueError('Virtual game and preview idle inputs require the interactive audio cycle policy')
        if self.analog_revision is not None:
            if type(self.analog_revision) is not int or not 0 <= self.analog_revision <= 0xFFFF:
                raise ValueError('analog_revision must be null or an explicit unsigned halfword')
            if self.variant != 'alnl1-unlocked' or self.mode != 'ui-first' or not self.startup_config:
                raise ValueError('Explicit analog_revision requires alnl1-unlocked, ui-first and startup configuration')
        if any(getattr(self, n) > 0xFFFF for n in ('hardware_code', 'software_revision', 'boot_flags', 'reset_reason', 'manufacturer_id', 'device_id', 'seed_low', 'seed_high', 'gpio_input0', 'gpio_input1', 'power_cause', 'external_pin_levels', 'coordinate_bias', 'feature_flags')):
            raise ValueError('board identity values must be halfwords')
        if self.entry & 3 or self.image_base & 0xFFF or self.ram_base & 0xFFF:
            raise ValueError('entry must be ARM aligned and memory bases page aligned')
        if any(getattr(self, n) <= 0 for n in ('quantum', 'poll_limit', 'ram_size', 'low_ram_size', 'boot_window_size', 'instructions_per_tick', 'frame_width', 'frame_height', 'timestamp_divisor', 'tdma_divisor')):
            raise ValueError('sizes and execution/poll budgets must be positive')
        if self.frame_width * self.frame_height * 2 > 8 * 1024 * 1024:
            raise ValueError('display canvas must fit the supported capture byte bound')
        if self.ram_size & 0xFFF or self.low_ram_size & 0xFFF or self.boot_window_size & 0xFFF:
            raise ValueError('memory sizes must be page aligned')
        if not 0x1000 <= self.boot_window_size < self.low_ram_size <= self.image_base:
            raise ValueError('low RAM must contain the boot window without overlapping the runtime image')
        if self.ram_base + self.ram_size > 0x100000000:
            raise ValueError('RAM must fit the 32-bit address space')

    def snapshot(self):
        settings = asdict(self)
        if self.sim is None:
            # Historical profiles keep their exact state identity and test card.
            del settings['sim']
        return settings


def _sim_policies(policy, inserted):
    if inserted:
        return dict(sim_policy='virtual-card', sim_shutdown_policy='strict', sim_retry_policy='strict')
    if policy == 'virtual-card':
        return dict(sim_policy='virtual-no-atr', sim_shutdown_policy='virtual-completion',
                    sim_retry_policy='virtual-no-response')
    return {}


def sim_selection_available(profile):
    return (profile.variant == 'alnl1-unlocked' and profile.startup_config
            and profile.sim_policy in ('virtual-no-atr', 'virtual-card'))


def select_sim(profile, inserted):
    """Select the local card controller for the next cold reset."""
    if type(inserted) is not bool or not sim_selection_available(profile):
        raise ValueError('SIM selection requires the unlocked virtual SIM startup profile')
    if inserted == (profile.sim_policy == 'virtual-card'):
        return profile
    card = replace(profile.sim or LocalSIMProfile(), inserted=inserted)
    options = _sim_policies(profile.sim_policy, inserted)
    if not inserted:
        from .sim_call_audio_idle import IDLE_POLICIES, PREVIEW_POLICY
        if profile.voice_audio_off_policy in IDLE_POLICIES and profile.voice_audio_off_policy != PREVIEW_POLICY:
            options['voice_audio_off_policy'] = 'strict'
    return replace(profile, sim=card, **options)


def load_profile(path=None, overrides=(), *, sim_inserted=None, operator_name=None):
    values = {}
    if path:
        path = Path(path)
        if path.suffix.lower() == '.toml':
            import tomllib
            values = tomllib.loads(path.read_text(encoding='utf8'))
        else:
            values = json.loads(path.read_text(encoding='utf8'))
        if not isinstance(values, dict):
            raise ValueError('profile must be an object')
    allowed = {f.name for f in fields(OT208Profile)}
    for assignment in overrides:
        key, separator, value = assignment.partition('=')
        if not separator:
            raise ValueError('profile overrides require key=value')
        try:
            value = json.loads(value)
        except ValueError:
            try:
                value = int(value, 0)
            except ValueError:
                pass
        if key.startswith('sim.'):
            sim = values.setdefault('sim', {})
            if type(sim) is not dict:
                raise ValueError('sim settings must be an object')
            sim[key[4:]] = value
        else:
            values[key] = value
    unknown = set(values) - allowed
    if unknown:
        raise ValueError(f'Unknown OT-208 settings: {", ".join(sorted(unknown))}')
    if 'sim' in values or sim_inserted is not None or operator_name is not None:
        sim = values.get('sim', {})
        if type(sim) is not dict:
            raise ValueError('sim settings must be an object')
        if sim_inserted is not None:
            sim['inserted'] = sim_inserted
        if operator_name is not None:
            sim['operator_name'] = operator_name
        sim.setdefault('inserted', values.get('sim_policy') == 'virtual-card')
        values['sim'] = card = LocalSIMProfile.from_settings(sim)
        values.update(_sim_policies(values.get('sim_policy'), card.inserted))
    return OT208Profile(**values)
