"""OT-756 version-2 state adapter with model-owned compatibility policies."""
import sys
from collections import Counter, deque
from .machine import POLICY

MODEL, VERSION = 'alcatel-ot756', 2
CLASSES = ('ot756.machine.OT756Machine', 'ot756.flash.NorFlash', 'ot756.board.Board',
           'ot756.interrupts.InterruptController', 'ot756.timers.Timers',
           'ot756.rom_library.RomLibrary', 'ot756.rom_gif.GifLibrary',
           'ot756.rom_jpeg.JpegLibrary', 'ot756.serial_fifo.SerialFIFO',
           'ot756.serial_material_reply.SerialMaterialReply',
           'ot756.serial_query_reply.SerialQueryReply', 'ot756.serial_adc.SerialAdc',
           'ot756.uart.UartChannels', 'ot756.sound.SoundChip',
           'ot756.dsp_mailbox.DspMailbox',
           'ot756.nor_byte_tail.NorByteTail',
           'ot756.nor_property.NorPropertyService',
           'ot756.keypad.Keypad', 'ot756.power.PowerControl', 'ot756.pwm.PwmConfig',
           'ot756.lcd.LCDController', 'ot756.external_port.ExternalPort',
           'ot756.external_link.ExternalLink', 'ot756.camera.VirtualCamera',
           'ot756.channel_config.ChannelConfig',
           'ot756.interrupt_setup.InterruptSetup',
           'ot756.window_config.WindowConfig',
           'ot756.aux_serial_config.AuxSerialConfig',
           'ot756.card_channel_config.CardChannelConfig',
           'ot756.card_channel_transport.CardChannelTransport',
           'ot756.free_counter_alarm.FreeCounterAlarm',
           'ot756.frame_clock.Source1PeriodicClock',
           'ot756.frame_snapshot.Source1FrameSnapshot',
           'ot756.log_timestamp.LogFrameTimestamp',
           'ot756.error_log_timestamp.ErrorLogFrameTimestamp',
           'ot756.property_word.PropertyWordInput',
           'ot756.deadline_timer.DeadlineTimerCounter18',
           'ot756.queued_timer.QueuedTimerCounter',
           'ot756.source0_timer.Source0TimerIRQ',
           'ot756.frame_power.Source1PowerCommand',
           'ot756.source1_sample.Source1Sample',
           'ot756.source0_sample.Source0Sample',
           'ot756.serial_rx_error.ReceiveError','ot756.platform_services.E2Initialization',
           'ot756.platform_services.StartupSample')
EXCLUDED = {'Timers': ('_machine',),
            'LCDController': ('_projection_cache',),
            'Keypad': ('_host_contacts',),
            'CardChannelConfig': ('_restore_c30c',),
            'OT756Machine': ('_lcd_transport', '_native_transaction_state', '_native_transaction_devices', '_instruction_observer', 'at_interfaces', '_last_cpu_before', 'flash_execute', '_frame_poll_run', '_startup_settings', '_legacy_dsp_restore', '_legacy_queued_ack_restore', '_legacy_queued_latch_restore', '_legacy_battery_restore', '_legacy_window_restore', '_legacy_card_transport_restore', '_java_heap_hooks', '_openwave_heap_hooks', '_wap_udp'),
            'NorFlash': ('path', 'read_only', '_baseline', '_compressed_sectors', '_factory_overlay', '_commit_observer', '_commit_owner')}
# This is a device clock count, rather than the host captures excluded by the
# shared archive field name. Keep the exception scoped to this component.
INCLUDED = {'Source1PeriodicClock': ('frames',)}


def state_adapter():
    return sys.modules[__name__]


def configuration(machine):
    from .interrupts import POLICY as IRQ_POLICY
    from .timers import POLICY as TIMER_POLICY,BANK2_POLICY
    from .flash import POLICY as FLASH_POLICY
    from .rom_library import POLICY as ROM_LIBRARY_POLICY
    from .rom_gif import POLICY as GIF_LIBRARY_POLICY
    from .rom_jpeg import POLICY as JPEG_LIBRARY_POLICY
    from .image_widget import POLICY as IMAGE_WIDGET_LAYOUT_POLICY
    from .nor_byte_tail import POLICY as NOR_BYTE_TAIL_POLICY
    from .nor_property import POLICY as NOR_PROPERTY_POLICY
    from .serial_fifo import POLICY as SERIAL_POLICY
    from .serial_rx_error import POLICY as SERIAL_RX_ERROR_POLICY
    from .serial_material_reply import POLICY as SERIAL_MATERIAL_POLICY
    from .serial_query_reply import POLICY as SERIAL_QUERY_POLICY
    from .dsp_mailbox import POLICY as DSP_MAILBOX_POLICY
    from .board import POLICY as BOARD_POLICY
    from .keypad import POLICY as KEYPAD_POLICY
    from .ui_leaf_type import POLICY as UI_LEAF_TYPE_POLICY
    from .uart import POLICY as UART_POLICY
    from .sound import POLICY as SOUND_POLICY
    from .power import POLICY as POWER_POLICY
    from .pwm import POLICY as PWM_POLICY
    from .lcd import POLICY as LCD_POLICY
    from .external_port import POLICY as EXTERNAL_PORT_POLICY
    from .channel_config import POLICY as CHANNEL_CONFIG_POLICY
    from .interrupt_setup import POLICY as INTERRUPT_SETUP_POLICY
    from .window_config import POLICY as WINDOW_CONFIG_POLICY
    from .aux_serial_config import POLICY as AUX_SERIAL_CONFIG_POLICY
    from .card_channel_config import POLICY as CARD_CHANNEL_CONFIG_POLICY
    from .card_channel_transport import POLICY as CARD_TRANSPORT_POLICY
    from .card_channel_pulse import POLICY as CARD_PULSE_POLICY
    from .card_pin_mode import POLICY as CARD_PIN_POLICY
    from .free_counter_alarm import POLICY as FREE_COUNTER_ALARM_POLICY
    from .frame_clock import policy_for as frame_clock_policy
    from .frame_snapshot import POLICY as FRAME_SNAPSHOT_POLICY
    from .log_timestamp import POLICY as LOG_TIMESTAMP_POLICY
    from .error_log_timestamp import POLICY as ERROR_LOG_TIMESTAMP_POLICY
    from .property_word import POLICY as PROPERTY_WORD_POLICY
    from .deadline_timer import POLICY as DEADLINE_TIMER_POLICY
    from .queued_timer import POLICY as QUEUED_TIMER_POLICY
    from .source0_timer import POLICY as SOURCE0_TIMER_POLICY
    from .frame_power import POLICY as FRAME_POWER_POLICY
    from .source1_sample import POLICY as SOURCE1_SAMPLE_POLICY
    from .source0_sample import POLICY as SOURCE0_SAMPLE_POLICY
    from .flash_execute import POLICY as FLASH_EXECUTE_POLICY
    from .runtime_overlay import POLICY as RUNTIME_OVERLAY_POLICY
    from .platform_services import E2_POLICY,SAMPLE_POLICY
    result = dict(profile=machine.profile.snapshot(), policy=POLICY,
                coverage='reset-scatter-general-services-lcd-probe-v4', gate_policy=IRQ_POLICY,
                timer_policy=TIMER_POLICY, bank2_timer_policy=BANK2_POLICY,
                flash_policy=FLASH_POLICY, rom_library_policy=ROM_LIBRARY_POLICY,
                gif_library_policy=GIF_LIBRARY_POLICY, jpeg_library_policy=JPEG_LIBRARY_POLICY,
                image_widget_layout_policy=IMAGE_WIDGET_LAYOUT_POLICY,
                nor_byte_tail_policy=NOR_BYTE_TAIL_POLICY,
                nor_property_policy=NOR_PROPERTY_POLICY,
                serial_policy=SERIAL_POLICY, serial_rx_error_policy=SERIAL_RX_ERROR_POLICY, board_policy=BOARD_POLICY,
                serial_material_policy=SERIAL_MATERIAL_POLICY,
                serial_query_policy=SERIAL_QUERY_POLICY,
                dsp_mailbox_policy=DSP_MAILBOX_POLICY,
                keypad_policy=KEYPAD_POLICY, ui_leaf_type_policy=UI_LEAF_TYPE_POLICY,
                uart_policy=UART_POLICY, sound_policy=SOUND_POLICY,
                power_policy=POWER_POLICY, pwm_policy=PWM_POLICY,
                lcd_policy=LCD_POLICY, external_port_policy=EXTERNAL_PORT_POLICY,
                channel_config_policy=CHANNEL_CONFIG_POLICY,
                interrupt_setup_policy=INTERRUPT_SETUP_POLICY,
                window_config_policy=WINDOW_CONFIG_POLICY,
                aux_serial_config_policy=AUX_SERIAL_CONFIG_POLICY,
                card_channel_config_policy=CARD_CHANNEL_CONFIG_POLICY,
                card_channel_transport_policy=CARD_TRANSPORT_POLICY,
                card_channel_pulse_policy=CARD_PULSE_POLICY,card_pin_mode_policy=CARD_PIN_POLICY,
                free_counter_alarm_policy=FREE_COUNTER_ALARM_POLICY,
                frame_clock_policy=frame_clock_policy(machine.profile),
                frame_snapshot_policy=FRAME_SNAPSHOT_POLICY,
                log_timestamp_policy=LOG_TIMESTAMP_POLICY,
                error_log_timestamp_policy=ERROR_LOG_TIMESTAMP_POLICY,
                property_word_policy=PROPERTY_WORD_POLICY,
                deadline_timer_policy=DEADLINE_TIMER_POLICY,
                queued_timer_policy=QUEUED_TIMER_POLICY,
                source0_timer_policy=SOURCE0_TIMER_POLICY,
                frame_power_policy=FRAME_POWER_POLICY,
                source1_sample_policy=SOURCE1_SAMPLE_POLICY,
                source0_sample_policy=SOURCE0_SAMPLE_POLICY,
                flash_execute_policy=FLASH_EXECUTE_POLICY,
                runtime_overlay_policy=RUNTIME_OVERLAY_POLICY,
                e2_init_policy=E2_POLICY,startup_sample_policy=SAMPLE_POLICY)
    if getattr(machine.profile, 'virtual_external_port', False):
        from .external_link import POLICY as EXTERNAL_LINK_POLICY
        result['external_link_policy'] = EXTERNAL_LINK_POLICY
        from .camera import POLICY as CAMERA_POLICY
        result['camera_policy'] = CAMERA_POLICY
    from .serial_adc import POLICY as SERIAL_ADC_POLICY, enabled as adc_enabled
    if adc_enabled(machine.profile):
        result['serial_adc_policy'] = SERIAL_ADC_POLICY
    if machine.profile.virtual_full_battery:
        from .battery_factory import POLICY as BATTERY_FACTORY_POLICY
        result['battery_factory_policy'] = BATTERY_FACTORY_POLICY
    return result


def before_save(machine):
    if machine._wap_udp is not None and machine._wap_udp.callback is not None:
        raise ValueError('Wait for the OT756 WDP indication to return before saving')
    from .java_heap import validate_cache
    validate_cache(machine)
    if machine._startup_settings is not None and machine._startup_settings.work is not None:
        raise ValueError('Wait for the phone to finish applying startup settings before saving')
    from .file_transfer import before_save as file_before_save
    file_before_save(machine)
    from .native_at import before_save as at_before_save
    at_before_save(machine)
    from .text_input import before_save as typing_before_save
    typing_before_save(machine)
    from .openwave_heap import validate as validate_openwave_heap
    validate_openwave_heap(machine)
    _sound_live_state(machine,payloads=True)
    if getattr(machine,'_legacy_camera_video_restore',False) is not False:
        raise ValueError('OT756 cannot save an unfinished camera video-policy adoption')
    _source0_sample_live_state(machine)
    _uart_live_state(machine)
    _bank_timer_live_state(machine)
    if getattr(machine, '_legacy_card_transport_restore', False) is not False:
        raise ValueError('OT756 cannot save an unfinished SIM clock-origin adoption')
    from .card_channel_config import CardChannelConfig
    card = machine.board.card_channel_config
    if type(card) is not CardChannelConfig or card.machine is not machine:
        raise ValueError('OT756 live card-channel configuration ownership mismatch')
    # This validates scalar bank state without seeding it or reopening a frame.
    card.validate_state()
    _card_transport_live_state(machine)
    if getattr(machine, '_legacy_window_restore', False) is not False:
        raise ValueError('OT756 cannot save an unfinished address-field schema migration')
    _gif_live_state(machine)
    _jpeg_live_state(machine)
    _battery_live_state(machine)
    if getattr(machine, '_legacy_battery_restore', False) is not False:
        raise ValueError('OT756 cannot save an unfinished battery policy adoption')
    if getattr(machine, '_legacy_queued_ack_restore', False) is not False:
        raise ValueError('OT756 cannot save an unfinished queued ACK schema migration')
    if getattr(machine, '_legacy_queued_latch_restore', False) is not False:
        raise ValueError('OT756 cannot save an unfinished queued latch schema migration')
    if getattr(machine, '_legacy_dsp_restore', False) is not False:
        raise ValueError('OT756 cannot save an unfinished mailbox schema migration')
    if getattr(machine, '_frame_poll_run', None) is not None:
        raise ValueError('OT756 cannot save inside an active native frame poll budget')
    machine.flash_execute.assert_clean()
    _keypad_live_state(machine)
    if getattr(machine.board.keypad, '_host_contacts', {}):
        raise ValueError('Release OT756 host keys before saving state')
    if getattr(machine.profile, 'virtual_external_port', False):
        machine.board.external_link.validate_state()
        _camera_clock(machine.board.external_link.camera,machine.board.timers.elapsed_ticks)
    if machine.device_transaction is not None or machine.pending and machine.pending[0] in ('remap', 'rom_hle', 'nor_execute_retry', 'nor_byte_tail', 'nor_property', 'debug_channel', 'rom_gif', 'rom_jpeg', 'image_widget_layout'):
        raise ValueError('OT756 cannot save inside an unfinished bus/remap/import transaction')


def construct(machine):
    from .machine import OT756Machine
    from .sound import host_settings
    return OT756Machine(machine.firmware.path, machine.profile, trace=machine.trace,
                        output=machine.output, nvram=machine.flash.path,
                        read_only=machine.flash.read_only, fresh=True, stop_at=machine.stop_at,
                        audio_config=host_settings(machine),
                        sparse_code_hooks=machine.cpu.native_hooks.sparse_code is not None)



_SOURCE0_SAMPLE_CLASS='ot756.source0_sample.Source0Sample'
_SOURCE0_SAMPLE_PATH=[['attr','board'],['attr','source0_sample']]
_SOURCE0_POWER_PREVIOUS_POLICY='ot756-general-mailbox-source0-status-frame-v9'
_SOURCE0_POWER_CURRENT_POLICY='ot756-general-mailbox-source0-status-frame-v10'
_REQUEST_BOARD_PREVIOUS_POLICY='ot756-general-services-board-storage-v9'
_REQUEST_BOARD_CURRENT_POLICY='ot756-general-services-board-storage-v10'
_REQUEST_VALUES={0x060028DC:frozenset((0,3)),0x06003000:frozenset((0,1))}
_EXTERNAL_RESET_PREVIOUS_POLICY='ot756-external-link-available-service-v1'
_EXTERNAL_RESET_CURRENT_POLICY='ot756-external-link-available-service-v2'
_EXTERNAL_SHADOW_PREVIOUS_POLICY='ot756-external-link-available-service-v2'
_EXTERNAL_SHADOW_CURRENT_POLICY='ot756-external-link-available-service-v3'
_JPEG_PREVIOUS_POLICY='ot756-jpeg-blank-catalog-library-v1'
_JPEG_ABORT_POLICY='ot756-jpeg-blank-catalog-library-v2'
_JPEG_BASELINE_POLICY='ot756-jpeg-baseline-library-v3'
_CAMERA_VIDEO_PREVIOUS_POLICY='ot756-virtual-camera-static-rgb565-black-jpeg-v1'
_CAMERA_VIDEO_CURRENT_POLICY='ot756-virtual-camera-static-rgb565-yuv420-black-jpeg-v2'


def _before_camera_video_configuration(config):
    """Retain the complete RGB-only core, including the shared layout guard."""
    result=_before_baseline_jpeg_configuration(config)
    if result.get('camera_policy')==_CAMERA_VIDEO_CURRENT_POLICY:
        result['camera_policy']=_CAMERA_VIDEO_PREVIOUS_POLICY
    return result


def _before_baseline_jpeg_configuration(config):
    """Retain the complete catalog-only core, including all newer devices."""
    result=dict(config)
    if result.get('jpeg_library_policy')==_JPEG_BASELINE_POLICY:
        result['jpeg_library_policy']=_JPEG_ABORT_POLICY
    return result


def _before_image_widget_layout_configuration(config):
    """The shared layout assist has no saved fields or resource adoption."""
    result=_before_camera_video_configuration(config);result.pop('image_widget_layout_policy',None)
    return result


def _before_jpeg_abort_configuration(config):
    """Keep the complete v1 JPEG identity and its unchanged raw session shape."""
    result=_before_image_widget_layout_configuration(config)
    if result.get('jpeg_library_policy')==_JPEG_ABORT_POLICY:
        result['jpeg_library_policy']=_JPEG_PREVIOUS_POLICY
    return result


def _before_jpeg_configuration(config):
    """The complete preceding core has no JPEG adapter or active sessions."""
    result=_before_image_widget_layout_configuration(config)
    result.pop('jpeg_library_policy',None)
    return result


def _before_external_shadow_configuration(config):
    """Drop only the zero-shadow write capability; raw state is unchanged."""
    result=_before_jpeg_configuration(config)
    if result.get('external_link_policy')==_EXTERNAL_SHADOW_CURRENT_POLICY:
        result['external_link_policy']=_EXTERNAL_SHADOW_PREVIOUS_POLICY
    return result


def _before_external_reset_configuration(config):
    """Retain the exact pre-reset-completion capability, without touching data."""
    result=_before_external_shadow_configuration(config)
    if result.get('external_link_policy')==_EXTERNAL_RESET_CURRENT_POLICY:
        result['external_link_policy']=_EXTERNAL_RESET_PREVIOUS_POLICY
    return result


def _before_board_request_configuration(config):
    """Project the new write-only request endpoints to the complete old core."""
    result=_before_external_reset_configuration(config)
    if result.get('board_policy')==_REQUEST_BOARD_CURRENT_POLICY:
        result['board_policy']=_REQUEST_BOARD_PREVIOUS_POLICY
    return result


def _before_source0_power_configuration(config):
    result=_before_board_request_configuration(config)
    if result.get('source0_timer_policy')==_SOURCE0_POWER_CURRENT_POLICY:
        result['source0_timer_policy']=_SOURCE0_POWER_PREVIOUS_POLICY
    return result


def _before_source0_sample_configuration(config):
    result=_before_source0_power_configuration(config);result.pop('source0_sample_policy',None)
    return result


def _board_request_saved_schema(manifest,*,old):
    """Old identities cannot retain the new latch or its MMIO activity."""
    nodes=manifest['graph']['nodes']
    for node in nodes:
        if node.get('kind')!='dict' or type(node.get('items'))is not list:
            continue
        values={}
        for pair in node['items']:
            if type(pair)is not list or len(pair)!=2:
                continue  # The owning typed schema diagnoses malformed pairs.
            key,value=pair
            if type(key)is int and key in _REQUEST_VALUES:
                if old:
                    raise ValueError('Historical OT756 Board identity contains request storage')
                if type(value)is not int or value not in _REQUEST_VALUES[key]:
                    raise ValueError('Invalid OT756 stored write-only request')
            if type(key)is str:
                values[key]=value
        address=values.get('address')
        if type(address)is int and address in _REQUEST_VALUES:
            if old:
                raise ValueError('Historical OT756 Board identity contains request activity')
            if (values.get('operation')!='write' or type(values.get('width'))is not int
                    or values['width']!=2 or type(values.get('value'))is not int
                    or values['value']not in _REQUEST_VALUES[address]):
                raise ValueError('Invalid OT756 write-only request receipt')
    if old and any(['key',address]in node.get('path',[])
                   for node in nodes for address in _REQUEST_VALUES):
        raise ValueError('Historical OT756 Board identity contains hidden request storage')


def _source0_power_saved_schema(manifest,*,old):
    """Missing native pre-read bytes retain the exact legacy packet meaning."""
    from .source0_timer import HANDLER_FIELDS,NATIVE_HANDLER_FIELDS,GEOMETRY_FIELDS
    nodes=manifest['graph']['nodes'];counts=_encoded_reference_counts(nodes);handlers=set()
    def ref(value):
        if(type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):raise ValueError('Invalid Source0 power witness reference')
        return value['ref']
    def object_attrs(value,cls,path):
        index=ref(value);node=nodes[index]
        if(node.get('kind')!='object' or node.get('cls')!=cls or node.get('path')!=path
                or type(node.get('attrs'))is not dict
                or sum(n.get('cls')==cls for n in nodes)!=1):
            raise ValueError('Invalid Source0 power witness owner')
        return node['attrs']
    m=object_attrs(manifest['graph']['root'],'ot756.machine.OT756Machine',[])
    board=object_attrs(m.get('board'),'ot756.board.Board',[['attr','board']])
    path=[['attr','board'],['attr','source0_timer']]
    source=object_attrs(board.get('source0_timer'),'ot756.source0_timer.Source0TimerIRQ',path)
    def packet(value,expected_path,*,handler=False,geometry=False):
        index=ref(value);node=nodes[index]
        if(set(node)!={'kind','path','items'} or node['kind']!='dict' or node['path']!=expected_path
                or type(node['items'])is not list or counts[index]!=1):
            raise ValueError('Aliased or foreign Source0 power witness packet')
        values={}
        for pair in node['items']:
            if(type(pair)is not list or len(pair)!=2 or type(pair[0])is not str or pair[0]in values):
                raise ValueError('Invalid Source0 power witness packet key')
            values[pair[0]]=pair[1]
        if handler:
            native='power_native_before'in values
            expected=NATIVE_HANDLER_FIELDS if native else HANDLER_FIELDS
            if geometry and (set(values)&(GEOMETRY_FIELDS|{'irq_frame'})):
                expected=expected|GEOMETRY_FIELDS|{'irq_frame'}
            if(set(values)!=expected or old and native
                    or type(values.get('power_before'))is not int or not 0<=values['power_before']<=255
                    or native and(type(values['power_native_before'])is not int
                                  or not 0<=values['power_native_before']<=255)):
                raise ValueError('Source0 power witness policy, shape or byte disagrees')
            handlers.add(index)
        return values
    live=None
    if source.get('handler')is not None:
        live=packet(source['handler'],path+[['attr','handler']],handler=True,geometry=True)
    if 'source0_sample'in board:
        sample=object_attrs(board['source0_sample'],_SOURCE0_SAMPLE_CLASS,_SOURCE0_SAMPLE_PATH)
        if sample.get('owner')is not None:
            owner_path=_SOURCE0_SAMPLE_PATH+[['attr','owner']]
            owner=packet(sample['owner'],owner_path)
            copied=packet(owner.get('source0_handler'),owner_path+[['key','source0_handler']],handler=True)
            if (live is None or set(live)!=set(copied)
                    or any(live.get(k)!=copied.get(k)for k in('power_before','power_native_before'))):
                raise ValueError('Copied Source0 power witness differs from its live handler')
    for index,node in enumerate(nodes):
        owned=(type(node.get('path'))is list and (node['path'][:len(path)]==path
                or node['path'][:len(_SOURCE0_SAMPLE_PATH)]==_SOURCE0_SAMPLE_PATH))
        if(owned and node.get('kind')=='dict' and type(node.get('items'))is list
                and any(type(pair)is list and pair and pair[0]=='power_native_before'for pair in node['items'])
                and index not in handlers):
            raise ValueError('Hidden unattached Source0 native power witness')


def _source0_sample_live_state(machine,*,pristine=False):
    from .source0_sample import Source0Sample,FIELDS
    sample=getattr(machine.board,'source0_sample',None)
    if type(sample)is not Source0Sample or sample.machine is not machine or set(vars(sample))!=FIELDS:
        raise ValueError('Invalid OT756 Source0 sample owner or fields')
    if pristine and (sample.phase!='idle' or sample.last_ticks!=0 or sample.last_epoch!=0
            or sample.owner is not None or sample.pending is not None or sample.receipt is not None
            or sample.observed is not False or type(sample.calls)is not int or sample.calls!=0
            or type(sample.history)is not deque or sample.history.maxlen!=32 or sample.history):
        raise ValueError('Old Source0 sample adoption requires a pristine dormant constructor')
    sample.validate_state()
    return sample


def _source0_sample_saved_schema(machine,manifest,blobs,*,old):
    """Validate this dedicated graph before memory preparation or hydration."""
    from types import SimpleNamespace
    from phoneemu.errors import Trap
    from .source0_sample import Source0Sample,FIELDS,SP,LR,START
    graph=manifest.get('graph')
    if (type(graph)is not dict or set(graph)!={'root','nodes'} or type(graph['nodes'])is not list
            or any(type(n)is not dict for n in graph['nodes'])):
        raise ValueError('Invalid OT756 Source0 sample graph')
    nodes=graph['nodes'];counts=_encoded_reference_counts(nodes);seen=set()
    def ref(value):
        if (type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 Source0 sample reference')
        return value['ref']
    def obj(value,cls,path):
        index=ref(value);node=nodes[index]
        if (set(node)!={'kind','cls','path','attrs'} or node['kind']!='object'
                or node['cls']!=cls or node['path']!=path or type(node['attrs'])is not dict
                or sum(n.get('cls')==cls for n in nodes)!=1 or sum(n.get('path')==path for n in nodes)!=1):
            raise ValueError('Foreign or duplicate OT756 Source0 sample owner')
        return index,node['attrs']
    root,m=obj(graph['root'],'ot756.machine.OT756Machine',[])
    _,board=obj(m.get('board'),'ot756.board.Board',[['attr','board']])
    if ref(board.get('machine'))!=root:raise ValueError('Foreign OT756 Source0 sample Board')
    _,timer=obj(board.get('timers'),'ot756.timers.Timers',[['attr','board'],['attr','timers']])
    ticks,epoch,entries=timer.get('elapsed_ticks'),timer.get('epochs'),m.get('instruction_entries')
    if (type(ticks)is not int or ticks<0 or type(epoch)is not int or not 0<=epoch<=ticks
            or type(entries)is not int or entries<0):
        raise ValueError('Invalid OT756 Source0 sample clock/work origin')
    owned={i for i,n in enumerate(nodes)if n.get('cls')==_SOURCE0_SAMPLE_CLASS
        or type(n.get('path'))is list and n['path'][:len(_SOURCE0_SAMPLE_PATH)]==_SOURCE0_SAMPLE_PATH}
    if old:
        if 'source0_sample'in board or owned:
            raise ValueError('Old OT756 identity contains hidden Source0 sample work')
        cpu=manifest.get('cpu',{});banks=cpu.get('banks');svc=None if type(banks)is not dict else banks.get('19')
        registers=None if type(svc)is not dict else svc.get('registers')
        if (type(registers)is not list or len(registers)!=7
                or any(type(v)is not int for v in registers)
                or type(cpu.get('pc'))is not int or type(cpu.get('cpsr'))is not int):
            raise ValueError('Invalid archived OT756 Source0 sample CPU banks')
        _,clock=obj(board.get('frame_clock'),'ot756.frame_clock.Source1PeriodicClock',
                    [['attr','board'],['attr','frame_clock']])
        _,source1=obj(board.get('source1_sample'),'ot756.source1_sample.Source1Sample',
                      [['attr','board'],['attr','source1_sample']])
        _,source0=obj(board.get('source0_timer'),'ot756.source0_timer.Source0TimerIRQ',
                      [['attr','board'],['attr','source0_timer']])
        inputs=(_battery_graph_value(nodes,source0.get('inputs'))
                if source0.get('kind')=='mailbox-tx'and source0.get('phase')=='ack-ready'else None)
        cleanup_source=(clock.get('handler')is None and source1.get('owner')is None
            and source1.get('pending')is None and source1.get('phase')=='idle'
            and source0.get('handler')is not None and source0.get('event')is not None
            and type(inputs)is dict and inputs.get('body_done')is True
            and type(inputs.get('header'))is int and inputs['header']==3 and inputs.get('last30')is False)
        if (cleanup_source and cpu['cpsr']&0x3F==0x33 and registers[5]==SP and registers[6]==LR
                and START<cpu['pc']<START+0x28):
            raise ValueError('Old OT756 identity hides a post-request Source0 sample window')
        _source0_sample_live_state(machine,pristine=True)
        return ticks,epoch
    index,attrs=obj(board.get('source0_sample'),_SOURCE0_SAMPLE_CLASS,_SOURCE0_SAMPLE_PATH)
    if counts[index]!=1 or set(attrs)!=FIELDS or ref(attrs.get('machine'))!=root:
        raise ValueError('Current OT756 Source0 sample fields must be explicit and dedicated')
    seen.add(index)
    def decode(value,path,depth=0):
        if depth>12:raise ValueError('OT756 Source0 sample container nesting exceeds its bound')
        if value is None or type(value)in(bool,int,str):return value
        if type(value)is dict and set(value)=={'blob','mutable'}:
            name=value['blob']
            if (type(name)is not str or type(value['mutable'])is not bool or value['mutable']
                    or type(blobs.get(name))is not bytes or len(blobs[name])>0x400):
                raise ValueError('Invalid OT756 Source0 sample immutable frame blob')
            return blobs[name]
        target=ref(value);node=nodes[target];kind=node.get('kind')
        expected={'kind','path','items','maxlen'}if kind=='deque'else{'kind','path','items'}
        if (target in seen or counts[target]!=1 or len(seen)>256 or set(node)!=expected
                or node.get('path')!=path or kind not in('dict','list','tuple','deque')
                or type(node.get('items'))is not list or len(node['items'])>32
                or kind=='deque'and(type(node['maxlen'])is not int or node['maxlen']!=32)):
            raise ValueError('Aliased, unbounded or foreign OT756 Source0 sample storage')
        seen.add(target)
        if kind=='dict':
            result={}
            for pair in node['items']:
                if(type(pair)is not list or len(pair)!=2 or type(pair[0])not in(str,int)
                        or pair[0]in result):raise ValueError('Invalid OT756 Source0 sample dictionary key')
                key,item=pair;result[key]=decode(item,path+[['key',key]],depth+1)
            return result
        result=[decode(item,path+[['index',i]],depth+1)for i,item in enumerate(node['items'])]
        return deque(result,maxlen=32)if kind=='deque'else tuple(result)if kind=='tuple'else result
    values={k:decode(v,_SOURCE0_SAMPLE_PATH+[['attr',k]])for k,v in attrs.items()if k!='machine'}
    if seen!=owned:raise ValueError('Unattached hidden OT756 Source0 sample graph data')
    temporary=Source0Sample(SimpleNamespace(instruction_entries=entries,context=machine.context))
    vars(temporary).update(values)
    try:temporary._structure()
    except Trap as error:raise ValueError(str(error))from error
    if temporary.last_ticks>ticks or temporary.last_epoch>epoch:
        raise ValueError('OT756 Source0 sample clock exceeds its saved Board')
    return ticks,epoch


_CAMERA_CLASS='ot756.camera.VirtualCamera'
_CAMERA_PATH=[['attr','board'],['attr','external_link'],['attr','camera']]


def _camera_adoption_deadline(values,ticks):
    from .camera import PREVIEW_PERIOD_TICKS
    return ticks+PREVIEW_PERIOD_TICKS if (
        values.get('phase')=='preview' and values.get('frame_kind')=='preview'
        and values.get('frame_ready') is True and values.get('frame_offset')==values.get('frame_size')
        and values.get('pending_ack') is False and values.get('read_cursor') is None
        and values.get('read_limit') is None and values.get('chunk_read_bytes')==0
        and values.get('cancel_mask') is None and values.get('response_words')==[]) else None


def _camera_clock(controller,ticks):
    from .camera import PREVIEW_PERIOD_TICKS
    if(type(ticks)is not int or ticks<0 or controller.next_frame_ticks is not None
            and controller.next_frame_ticks>ticks+PREVIEW_PERIOD_TICKS):
        raise ValueError('OT756 camera next-frame deadline exceeds saved board clock')


def _complete_legacy_camera_video_restore(machine):
    marker=getattr(machine,'_legacy_camera_video_restore',False)
    if marker is False:return
    if marker is not True:raise ValueError('Invalid camera video-policy adoption marker')
    camera=machine.board.external_link.camera
    if camera.next_frame_ticks is not None:
        raise ValueError('Old RGB-only camera cannot own a new deadline')
    camera.next_frame_ticks=_camera_adoption_deadline(vars(camera),machine.board.timers.elapsed_ticks)
    del machine._legacy_camera_video_restore


def _camera_saved_schema(machine,manifest,*,old,legacy_v1=False):
    """Only a declared old identity may omit the wholly unused camera."""
    from .camera import VirtualCamera,FIELDS
    nodes=manifest['graph']['nodes'];counts=_encoded_reference_counts(nodes)
    def ref(value):
        if(type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):raise ValueError('Invalid camera graph reference')
        return value['ref']
    root=ref(manifest['graph']['root'])
    owned={i for i,n in enumerate(nodes) if n.get('cls')==_CAMERA_CLASS
           or type(n.get('path'))is list and n['path'][:3]==_CAMERA_PATH}
    links=[n for n in nodes if n.get('cls')=='ot756.external_link.ExternalLink']
    if not machine.profile.virtual_external_port:
        if links or owned:raise ValueError('Unavailable processor cannot own camera state')
        return
    if len(links)!=1:raise ValueError('Camera requires one original processor link')
    attrs=links[0].get('attrs',{})
    if old:
        if 'camera'in attrs or owned:raise ValueError('Old processor identity contains hidden camera work')
        from .camera import COMMANDS,EVENTS,BUFFER_BASES,BUFFER_WORDS
        # A missing component cannot launder camera wire activity through the
        # older link schema. Check committed packets and retired provenance
        # before any saved RAM is mapped or a replacement is hydrated.
        values={key:_battery_graph_value(nodes,attrs.get(key)) for key in
                ('reply','event','pending','response_code','history','index')}
        pending,history=values['pending'],values['history']
        if type(pending)is not list or type(history)is not list:
            raise ValueError('Invalid old processor camera provenance')
        def camera_packet(packet):
            return type(packet)is dict and packet.get('code')in(*COMMANDS,*EVENTS)
        if (camera_packet(values['reply']) or camera_packet(values['event'])
                or any(camera_packet(packet)for packet in pending)
                or values['response_code']in EVENTS
                or any(type(row)is dict and (row.get('opcode')in COMMANDS
                       or row.get('code')in(*COMMANDS,*EVENTS))for row in history)
                or type(values['index'])is int and any(base<=values['index']<base+BUFFER_WORDS
                                                      for base in BUFFER_BASES)):
            raise ValueError('Old OT756 processor identity contains camera activity')
        return
    index=ref(attrs.get('camera'));node=nodes[index]
    if(set(node)!={'kind','cls','path','attrs'} or node['kind']!='object'
            or node['cls']!=_CAMERA_CLASS or node['path']!=_CAMERA_PATH
            or counts[index]!=1 or set(node['attrs'])!=(FIELDS-{'next_frame_ticks'} if legacy_v1 else FIELDS)
            or ref(node['attrs'].get('machine'))!=root):
        raise ValueError('Invalid dedicated camera attachment or fields')
    seen={index}
    def value(encoded,path):
        if encoded is None or type(encoded)in(bool,int,str):return encoded
        target=ref(encoded);item=nodes[target]
        if(target in seen or counts[target]!=1 or item.get('kind')not in('tuple','list')
                or set(item)!={'kind','path','items'} or item['path']!=path
                or type(item['items'])is not list or len(item['items'])>4
                or any(v is not None and type(v)not in(bool,int,str)for v in item['items'])):
            raise ValueError('Foreign, aliased or nonprimitive camera storage')
        seen.add(target)
        return tuple(item['items']) if item['kind']=='tuple' else list(item['items'])
    values={k:value(v,_CAMERA_PATH+[['attr',k]]) for k,v in node['attrs'].items() if k!='machine'}
    if seen!=owned:raise ValueError('Unattached hidden camera graph data')
    board=nodes[ref(nodes[root]['attrs'].get('board'))]
    timer=nodes[ref(board.get('attrs',{}).get('timers'))]
    if board.get('cls')!='ot756.board.Board' or timer.get('cls')!='ot756.timers.Timers':
        raise ValueError('Foreign camera saved board clock')
    ticks=timer.get('attrs',{}).get('elapsed_ticks')
    if type(ticks)is not int or ticks<0:raise ValueError('Invalid camera saved board clock')
    if legacy_v1:values['next_frame_ticks']=_camera_adoption_deadline(values,ticks)
    temporary=VirtualCamera(machine);vars(temporary).update(values)
    temporary.validate_state()
    _camera_clock(temporary,ticks)
    if legacy_v1:
        configuration=values['configuration'];response=values['response_words']
        if(configuration is not None and len(configuration)>2 and configuration[2]==2
                or len(response)>2 and response[2]==2):
            raise ValueError('Old RGB-only camera identity contains YUV camera work')
        wire={key:_battery_graph_value(nodes,attrs.get(key))for key in('reply','event','pending','history')}
        if type(wire['pending'])is not list or type(wire['history'])is not list:
            raise ValueError('Invalid old RGB-only camera protocol provenance')
        packets=[wire['reply'],wire['event'],*wire['pending'],*wire['history']]
        for packet in packets:
            if type(packet)is not dict:continue
            words=packet.get('words');arguments=packet.get('arguments')
            if(packet.get('code')==0x23 and type(words)is list and len(words)>2 and words[2]==2
                    or packet.get('opcode')==0x20 and type(arguments)is list
                       and len(arguments)>2 and arguments[2]==2):
                raise ValueError('Old RGB-only camera identity contains YUV protocol provenance')

_SOUND_CLASS='ot756.sound.SoundChip'
_SOUND_PATH=[['attr','board'],['attr','sound']]


def _before_sound_configuration(config):
    result=_before_factory_configuration(config);result.pop('sound_policy',None);result.pop('camera_policy',None)
    return result


def _sound_clock(controller,ticks,epoch,link,entries):
    from .sound import link_inactive
    if (type(ticks)is not int or type(epoch)is not int or not 0<=epoch<=ticks
            or (ticks==0)!=(epoch==0) or type(entries)is not int or entries<0
            or controller.last_ticks>ticks or controller.last_epoch>epoch
            or (controller.last_ticks==ticks)!=(controller.last_epoch==epoch)
            or (controller.last_ticks,controller.last_epoch)!=(ticks,epoch)
                and not(controller.pristine() and link_inactive(link))
            or not controller.pristine() and link is None
            or any(r['pending']is not None and r['pending']['entries']>entries
                   for r in controller.channels)):
        raise ValueError('OT756 sound clock/buffer does not join the actual board epoch')


def _sound_live_state(machine,*,payloads=False,pristine=False):
    from .sound import SoundChip
    controller=getattr(machine.board,'sound',None)
    if type(controller)is not SoundChip or controller.machine is not machine:
        raise ValueError('Invalid OT756 sound controller attachment')
    controller.validate_state()
    link=getattr(machine.board,'external_link',None)
    _sound_clock(controller,machine.board.timers.elapsed_ticks,machine.board.timers.epochs,
                 link,machine.instruction_entries)
    controller.validate_transfer(None if link is None else link.transfer)
    if payloads:controller.validate_archive_payloads()
    if pristine and (not controller.pristine() or controller.last_ticks or controller.last_epoch):
        raise ValueError('Old sound adoption requires a pristine replacement controller')
    return controller


def _sound_saved_schema(machine,manifest,blobs,*,old):
    """Check the dedicated sound graph and bytes before mapping or hydration.

    The old complete identity can only add an unused controller. Its origin is
    the archived board clock, never a replay of bytes, events or host audio.
    """
    from types import SimpleNamespace
    from .sound import SoundChip,FIELDS,LAYOUT,BUFFERS,link_inactive
    from .sound_formats import MAX_BYTES
    graph=manifest.get('graph')
    if (type(graph)is not dict or set(graph)!={'root','nodes'}
            or type(graph['nodes'])is not list or any(type(n)is not dict for n in graph['nodes'])):
        raise ValueError('Invalid OT756 sound graph')
    nodes=graph['nodes'];counts=_encoded_reference_counts(nodes);seen=set();blob_names=set()
    blob_uses=Counter()
    def count_blobs(value):
        if type(value)is dict:
            if set(value)=={'blob','mutable'} and type(value['blob'])is str:blob_uses[value['blob']]+=1
            else:
                for child in value.values():count_blobs(child)
        elif type(value)is list:
            for child in value:count_blobs(child)
    count_blobs(nodes)
    def ref(value):
        if (type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 sound reference')
        return value['ref']
    def obj(value,cls,path):
        index=ref(value);n=nodes[index]
        if (set(n)!={'kind','cls','path','attrs'} or n['kind']!='object' or n['cls']!=cls
                or n['path']!=path or type(n['attrs'])is not dict
                or sum(x.get('cls')==cls for x in nodes)!=1
                or sum(x.get('path')==path for x in nodes)!=1):
            raise ValueError('Foreign or duplicate OT756 sound attachment')
        return index,n['attrs']
    root,m=obj(graph['root'],'ot756.machine.OT756Machine',[])
    _,board=obj(m.get('board'),'ot756.board.Board',[['attr','board']])
    _,timer=obj(board.get('timers'),'ot756.timers.Timers',_BANK_TIMER_PATH)
    ticks,epoch=timer.get('elapsed_ticks'),timer.get('epochs')
    entries=m.get('instruction_entries')
    # External-link values used here are ordinary bounded protocol data, not
    # objects, callbacks or handles. The link's complete schema is checked by
    # its existing adapter and live validator as well.
    def plain(value,active=()):
        if value is None or type(value)in(bool,int,str):return value
        index=ref(value);n=nodes[index]
        if (index in active or len(active)>12 or n.get('kind')not in('dict','list','tuple')
                or set(n)!={'kind','path','items'} or type(n['items'])is not list
                or len(n['items'])>64):
            raise ValueError('Nonprimitive OT756 sound link provenance')
        items=n['items'];active=(*active,index)
        if n['kind']=='dict':
            result={}
            for pair in items:
                if (type(pair)is not list or len(pair)!=2 or type(pair[0])not in(int,str)
                        or pair[0]in result):raise ValueError('Invalid OT756 sound link dictionary')
                result[pair[0]]=plain(pair[1],active)
            return result
        values=[plain(v,active) for v in items]
        return tuple(values) if n['kind']=='tuple' else values
    link=None
    if 'external_link'in board:
        from .external_link import FIELDS as LINK_FIELDS
        _,a=obj(board['external_link'],'ot756.external_link.ExternalLink',
                [['attr','board'],['attr','external_link']])
        if set(a) not in (LINK_FIELDS-{'firmware'},LINK_FIELDS-{'firmware','camera'}) or ref(a.get('machine'))!=root:
            raise ValueError('Foreign OT756 sound link machine or fields')
        link=SimpleNamespace(**{k:plain(a[k]) for k in
            ('transfer','reply','event','pending','response_code','history','index','configuration')})
    owned={i for i,n in enumerate(nodes) if n.get('cls')==_SOUND_CLASS
           or type(n.get('path'))is list and n['path'][:2]==_SOUND_PATH}
    if old:
        _sound_live_state(machine,pristine=True)
        if (getattr(machine.profile,'virtual_sound',True)is not True or 'sound'in board or owned
                or not link_inactive(link)):
            raise ValueError('Old OT756 sound omission contains new sound activity')
        if link is not None and (type(link.configuration)is not dict or type(link.history)is not list
                or any(type(r)is not dict for r in link.history)):
            raise ValueError('Invalid old OT756 sound layout/history provenance')
        if link is not None and (
                link.index in (*LAYOUT,*(v-1 for v in BUFFERS.values()))
                or any(link.configuration.get(k,0)!=0 for k in LAYOUT)
                or any(r.get('kind')=='command' and r.get('opcode')in(0x40,0x44)
                    or r.get('kind')in('notification','reply_consumed') and r.get('code')in(0x40,0x44,0x46)
                    for r in link.history)):
            raise ValueError('Old OT756 sound omission contains a sound layout or receipt')
        temporary=SoundChip.__new__(SoundChip);vars(temporary).update(vars(machine.board.sound))
        _sound_clock(temporary,ticks,epoch,link,entries)
        return ticks,epoch
    index,a=obj(board.get('sound'),_SOUND_CLASS,_SOUND_PATH)
    if counts[index]!=1 or set(a)!=FIELDS-{'firmware'} or ref(a.get('machine'))!=root:
        raise ValueError('Invalid OT756 saved sound owner or fields')
    def data(value,path,active=()):
        if value is None or type(value)in(bool,int,str):return value
        if type(value)is dict and set(value)=={'blob','mutable'}:
            name=value['blob']
            if (type(name)is not str or not name.startswith('blobs/')
                or value['mutable']is not False or name in blob_names
                or blob_uses[name]!=1 or name not in blobs or type(blobs[name])is not bytes or len(blobs[name])>MAX_BYTES):
                raise ValueError('Invalid OT756 sound payload storage')
            blob_names.add(name);return blobs[name]
        target=ref(value);n=nodes[target];kind=n.get('kind')
        # Python's immutable empty tuple is shared with other model defaults.
        # Only this payload-free arguments value may cross the sound subtree.
        empty_arguments=(kind=='tuple' and n.get('items')==[] and path[-1:]==[['key','arguments']])
        if empty_arguments and type(n.get('path'))is list and n['path'][:2]==_SOUND_PATH:
            empty_arguments=(len(n['path'])==5 and n['path'][:3]==_SOUND_PATH+[['attr','channels']]
                and n['path'][3]in([['index',i] for i in range(3)]) and n['path'][4]==['key','arguments'])
        if (target in active or len(active)>12 or kind not in('dict','list','tuple')
                or set(n)!={'kind','path','items'} or type(n['path'])is not list
                or type(n['items'])is not list or len(n['items'])>64
                or not empty_arguments and(n['path']!=path or counts[target]!=1 or target in seen)):
            raise ValueError('Foreign or aliased OT756 sound storage')
        seen.add(target);items=n['items'];active=(*active,target)
        if kind=='dict':
            result={}
            for pair in items:
                if (type(pair)is not list or len(pair)!=2 or type(pair[0])is not str
                        or pair[0]in result):raise ValueError('Invalid OT756 sound dictionary')
                result[pair[0]]=data(pair[1],path+[['key',pair[0]]],active)
            return result
        values=[data(v,path+[['index',i]],active) for i,v in enumerate(items)]
        return tuple(values) if kind=='tuple' else values
    values={k:data(v,_SOUND_PATH+[['attr',k]]) for k,v in a.items() if k!='machine'}
    sound_seen={i for i in seen if nodes[i].get('path',[])[:2]==_SOUND_PATH}
    if owned!={index,*sound_seen}:raise ValueError('Hidden unattached OT756 sound graph data')
    temporary=SoundChip.__new__(SoundChip)
    vars(temporary).update(values,machine=SimpleNamespace(profile=machine.profile),firmware=None)
    temporary.validate_archive_payloads()
    temporary.validate_transfer(None if link is None else link.transfer)
    _sound_clock(temporary,ticks,epoch,link,entries)
    return ticks,epoch


_UART_POLICY = 'ot756-two-native-uart-byte-fifo-irq-v1'
_UART_CLASS = 'ot756.uart.UartChannels'
_UART_PATH = [['attr','board'],['attr','uart']]


def _before_uart_configuration(config):
    """Project only the preceding complete core, with its old stored UART bytes."""
    result=_before_bank2_configuration(config)
    if result.get('uart_policy')==_UART_POLICY:del result['uart_policy']
    return result


def _uart_clock(controller,ticks,epoch):
    if (type(ticks)is not int or ticks<0 or type(epoch)is not int or not 0<=epoch<=ticks
            or controller.last_ticks>ticks or controller.last_epoch>epoch
            or (controller.last_ticks==ticks)!=(controller.last_epoch==epoch)
            or any(p['armed'] for p in controller.ports)
                and (controller.last_ticks,controller.last_epoch)!=(ticks,epoch)):
        raise ValueError('OT756 UART clock does not join the actual board epoch')


def _uart_live_state(machine,*,pristine=False):
    from .uart import UartChannels
    controller=getattr(machine.board,'uart',None)
    if type(controller)is not UartChannels or controller.machine is not machine:
        raise ValueError('Invalid OT756 UART controller attachment')
    controller.validate_state()  # Pure scalar/configuration/IRQ proof; no wire or image access.
    _uart_clock(controller,machine.board.timers.elapsed_ticks,machine.board.timers.epochs)
    if pristine and (controller.last_ticks!=0 or controller.last_epoch!=0
            or any(p['armed'] for p in controller.ports)):
        raise ValueError('Old UART adoption requires a pristine replacement controller')
    return controller


def _uart_saved_schema(machine,manifest,*,old):
    """Prove dedicated byte queues, clock and IRQ joins before any RAM adoption."""
    from types import SimpleNamespace
    from .board import Board
    from .interrupts import InterruptController
    from .uart import UartChannels,PORT_FIELDS,BASES
    graph=manifest.get('graph')
    if (type(graph)is not dict or set(graph)!={'root','nodes'}
            or type(graph['nodes'])is not list or any(type(n)is not dict for n in graph['nodes'])):
        raise ValueError('Invalid OT756 UART state graph')
    nodes=graph['nodes'];counts=_encoded_reference_counts(nodes);seen=set()
    def ref(value):
        if (type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 UART reference')
        return value['ref']
    def obj(value,cls,path):
        index=ref(value);n=nodes[index]
        if (set(n)!={'kind','cls','path','attrs'} or n['kind']!='object' or n['cls']!=cls
                or n['path']!=path or type(n['attrs'])is not dict
                or sum(x.get('cls')==cls for x in nodes)!=1
                or sum(x.get('path')==path for x in nodes)!=1):
            raise ValueError('Foreign or duplicate OT756 UART attachment')
        return index,n['attrs']
    def container(value,path,kind,*,limit=None):
        index=ref(value);n=nodes[index]
        if (index in seen or counts[index]!=1
                or set(n)!=({'kind','path','items','maxlen'} if kind=='deque' else {'kind','path','items'})
                or n['kind']!=kind or n['path']!=path or type(n['items'])is not list
                or kind=='deque' and (type(n['maxlen'])is not int or n['maxlen']!=limit)):
            raise ValueError('Aliased or invalid OT756 UART storage')
        seen.add(index)
        return n['items']
    def dictionary(value,path):
        result={}
        for pair in container(value,path,'dict'):
            if (type(pair)is not list or len(pair)!=2 or type(pair[0])is not int
                    or pair[0] in result or type(pair[1])not in (int,str)):
                raise ValueError('Invalid OT756 UART configuration or IRQ scalar')
            result[pair[0]]=pair[1]
        return result
    root,m=obj(graph['root'],'ot756.machine.OT756Machine',[])
    _,board=obj(m.get('board'),'ot756.board.Board',[['attr','board']])
    if ref(board.get('machine'))!=root:raise ValueError('Foreign OT756 UART Board machine')
    if any('at_interfaces' in n.get('attrs',{})
            or ['attr','at_interfaces'] in n.get('path',[]) for n in nodes):
        raise ValueError('OT756 archive contains host UART interfaces')
    configuration_values=dictionary(board.get('configuration'),[['attr','board'],['attr','configuration']])
    if any(type(v)is not int for v in configuration_values.values()):
        raise ValueError('Invalid OT756 UART Board configuration value')
    _,irq=obj(board.get('interrupts'),'ot756.interrupts.InterruptController',
              [['attr','board'],['attr','interrupts']])
    owners=dictionary(irq.get('owners'),[['attr','board'],['attr','interrupts'],['attr','owners']])
    causes=irq.get('causes')
    if (any(not 0<=k<28 or type(v)is not str or not v for k,v in owners.items())
            or type(causes)is not int or not 0<=causes<(1<<28)):
        raise ValueError('Invalid OT756 UART IRQ scalar storage')
    _,timer=obj(board.get('timers'),'ot756.timers.Timers',[['attr','board'],['attr','timers']])
    ticks,epoch=timer.get('elapsed_ticks'),timer.get('epochs')
    if type(ticks)is not int or ticks<0 or type(epoch)is not int or not 0<=epoch<=ticks:
        raise ValueError('Invalid OT756 UART archived clock origin')
    owned={i for i,n in enumerate(nodes) if n.get('cls')==_UART_CLASS
        or type(n.get('path'))is list and n['path'][:len(_UART_PATH)]==_UART_PATH}
    if old:
        if ('uart' in board or owned or any(source in owners or causes&(1<<source) for source in range(24,28))
                or any(BASES[0]<=key<=BASES[0]+0x20 for key in configuration_values)
                or BASES[1]+0x20 in configuration_values):
            raise ValueError('Old OT756 UART policy cannot contain new controller, bank0 or IRQ work')
        _uart_live_state(machine,pristine=True)
        controller=UartChannels(None)
        controller.last_ticks,controller.last_epoch=ticks,epoch
    else:
        index,a=obj(board.get('uart'),_UART_CLASS,_UART_PATH)
        if (counts[index]!=1 or set(a)!={'machine','last_ticks','last_epoch','ports'}
                or ref(a.get('machine'))!=root):
            raise ValueError('Current OT756 UART fields must be explicit and correctly owned')
        port_refs=container(a['ports'],_UART_PATH+[['attr','ports']],'tuple')
        if len(port_refs)!=2:raise ValueError('OT756 UART must contain exactly two port banks')
        ports=[]
        for number,value in enumerate(port_refs):
            path=_UART_PATH+[['attr','ports'],['index',number]]
            items=container(value,path,'dict');p={}
            for pair in items:
                if (type(pair)is not list or len(pair)!=2 or type(pair[0])is not str
                        or pair[0] in p or pair[0] not in PORT_FIELDS):
                    raise ValueError('Invalid OT756 UART port key')
                key,value=pair
                if key in ('tx','rx','wire','output'):
                    limit=16 if key in ('tx','rx') else 4096
                    values=container(value,path+[['key',key]],'deque',limit=limit)
                    if len(values)>limit or any(type(v)is not int or not 0<=v<=255 for v in values):
                        raise ValueError('Invalid OT756 UART archived byte queue')
                    value=deque(values,maxlen=limit)
                elif value is not None and type(value)not in (bool,int):
                    raise ValueError('Nonprimitive OT756 UART port scalar')
                p[key]=value
            if set(p)!=PORT_FIELDS:raise ValueError('Missing OT756 UART port fields')
            ports.append(p)
        controller=UartChannels.__new__(UartChannels)
        controller.firmware=None;controller.last_ticks=a['last_ticks'];controller.last_epoch=a['last_epoch']
        controller.ports=tuple(ports)
        subtree={i for i in seen if nodes[i]['path'][:len(_UART_PATH)]==_UART_PATH}
        if owned!={index,*subtree}:raise ValueError('Hidden unattached OT756 UART data')
    # A detached exact Board/IRQ pair lets the production pure validator prove
    # all scalar/framing/accounting/level joins without touching the replacement.
    shadow=SimpleNamespace(profile=machine.profile);shadow.board=Board.__new__(Board)
    shadow.board.machine=shadow;shadow.board.uart=controller
    shadow.board.configuration=configuration_values
    shadow.board.interrupts=InterruptController.__new__(InterruptController)
    shadow.board.interrupts.owners=owners;shadow.board.interrupts.causes=causes
    controller.machine=shadow;controller.validate_state();_uart_clock(controller,ticks,epoch)
    return ticks,epoch


_UI_LEAF_TYPE_POLICY = 'ot756-native-menu-leaf-child-type-zero-v1'


def _before_ui_leaf_type_configuration(config):
    """Omit only the preceding complete core's new stateless response policy."""
    result=_before_uart_configuration(config)
    if result.get('ui_leaf_type_policy')==_UI_LEAF_TYPE_POLICY:
        del result['ui_leaf_type_policy']
    return result


_KEYPAD_PREVIOUS_POLICY = 'ot756-polling-contact-matrix-v1'
_KEYPAD_CURRENT_POLICY = 'ot756-matrix-contact-edge-irq2-v2'
_KEYPAD_CLASS = 'ot756.keypad.Keypad'
_KEYPAD_PATH = [['attr','board'],['attr','keypad']]
_KEYPAD_OLD_FIELDS = frozenset(('machine','drive_latch','contacts'))
_KEYPAD_FIELDS = _KEYPAD_OLD_FIELDS | {'irq_armed','irq_latch'}


def _before_keypad_configuration(config):
    result=_before_ui_leaf_type_configuration(config)
    if result.get('keypad_policy')==_KEYPAD_CURRENT_POLICY:
        result['keypad_policy']=_KEYPAD_PREVIOUS_POLICY
    return result


def _keypad_live_state(machine,*,pristine=False):
    from .keypad import Keypad
    keypad=machine.board.keypad
    if (type(keypad)is not Keypad or keypad.machine is not machine
            or set(vars(keypad)) not in ({'firmware',*_KEYPAD_FIELDS},
                                        {'firmware','_host_contacts',*_KEYPAD_FIELDS})):
        raise ValueError('Invalid OT756 keypad attachment or fields')
    if pristine and (keypad.irq_armed is not False or type(keypad.irq_latch)is not int
                     or keypad.irq_latch!=0):
        raise ValueError('Old keypad adoption requires pristine replacement IRQ fields')
    if not pristine:keypad.validate_state()
    return keypad


def _encoded_reference_counts(nodes):
    """Count encoded edges once, without following refs or changing nodes.

    Exact dictionaries/lists and exact integer ref payloads match the archive
    alias checks. A validator keeps this result local to its immutable graph.
    """
    counts = Counter()
    def visit(value):
        if type(value) is dict:
            if set(value) == {'ref'}:
                index = value['ref']
                if type(index) is int:
                    counts[index] += 1
            else:
                for item in value.values():
                    visit(item)
        elif type(value) is list:
            for item in value:
                visit(item)
    for node in nodes:
        visit(node.get('attrs', node.get('items')))
    return counts


def _keypad_saved_schema(machine,manifest,*,old):
    """Prove stored contacts and IRQ2 ownership before mapping; never replay edges."""
    graph=manifest.get('graph')
    if (type(graph)is not dict or set(graph)!={'root','nodes'}
            or type(graph['nodes'])is not list or any(type(n)is not dict for n in graph['nodes'])):
        raise ValueError('Invalid OT756 keypad state graph')
    nodes=graph['nodes']
    def ref(value):
        if (type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 keypad reference')
        return value['ref']
    def refs(value,index):
        if type(value)is dict:
            if set(value)=={'ref'}:return int(type(value['ref'])is int and value['ref']==index)
            return sum(refs(v,index) for v in value.values())
        if type(value)is list:return sum(refs(v,index) for v in value)
        return 0
    def uses(index):return sum(refs(n.get('attrs',n.get('items')),index) for n in nodes)
    def obj(value,cls,path):
        index=ref(value);n=nodes[index]
        if (set(n)!={'kind','cls','path','attrs'} or n['kind']!='object'
                or n['cls']!=cls or n['path']!=path or type(n['attrs'])is not dict
                or sum(x.get('cls')==cls for x in nodes)!=1
                or sum(x.get('path')==path for x in nodes)!=1):
            raise ValueError('Foreign or duplicate OT756 keypad attachment')
        return index,n['attrs']
    root,m=obj(graph['root'],'ot756.machine.OT756Machine',[])
    _,board=obj(m.get('board'),'ot756.board.Board',[['attr','board']])
    if ref(board.get('machine'))!=root:raise ValueError('Foreign OT756 keypad Board machine')
    index,a=obj(board.get('keypad'),_KEYPAD_CLASS,_KEYPAD_PATH)
    if (uses(index)!=1 or set(a)!=(_KEYPAD_OLD_FIELDS if old else _KEYPAD_FIELDS)
            or ref(a.get('machine'))!=root):
        raise ValueError('OT756 keypad fields must be explicit and correctly owned')
    contacts_index=ref(a['contacts']);contact_node=nodes[contacts_index]
    if (set(contact_node)!={'kind','path','items'} or contact_node['kind']!='list'
            or contact_node['path']!=_KEYPAD_PATH+[['attr','contacts']]
            or type(contact_node['items'])is not list or uses(contacts_index)!=1):
        raise ValueError('Aliased or invalid OT756 keypad contacts')
    contacts=contact_node['items']
    if (type(a['drive_latch'])is not int or not 0<=a['drive_latch']<=0xFFFF
            or any(type(v)is not int or not 0<=v<25 for v in contacts)
            or contacts!=sorted(set(contacts))):
        raise ValueError('Invalid OT756 keypad drive/contact scalars')
    owned={i for i,n in enumerate(nodes) if n.get('cls')==_KEYPAD_CLASS
        or type(n.get('path'))is list and n['path'][:len(_KEYPAD_PATH)]==_KEYPAD_PATH}
    if owned!={index,contacts_index}:raise ValueError('Hidden OT756 keypad host or contact state')
    _,irq=obj(board.get('interrupts'),'ot756.interrupts.InterruptController',
              [['attr','board'],['attr','interrupts']])
    owners_index=ref(irq.get('owners'));owner_node=nodes[owners_index]
    if (set(owner_node)!={'kind','path','items'} or owner_node['kind']!='dict'
            or owner_node['path']!=[['attr','board'],['attr','interrupts'],['attr','owners']]
            or type(owner_node['items'])is not list or uses(owners_index)!=1):
        raise ValueError('Invalid OT756 keypad IRQ owner storage')
    owners={}
    for pair in owner_node['items']:
        if (type(pair)is not list or len(pair)!=2 or type(pair[0])is not int
                or not 0<=pair[0]<28 or pair[0] in owners
                or type(pair[1])is not str or not pair[1]):
            raise ValueError('Invalid OT756 keypad IRQ owner scalar')
        owners[pair[0]]=pair[1]
    causes=irq.get('causes')
    if type(causes)is not int or not 0<=causes<(1<<28):
        raise ValueError('Invalid OT756 keypad IRQ causes')
    if old:
        if 2 in owners or causes&4:
            raise ValueError('Old keypad policy cannot own a source2 event')
        # Hydration replaces only the old three fields. These constructor-only
        # defaults remain false/zero, even for installed wiring or held contacts.
        _keypad_live_state(machine,pristine=True)
    elif (type(a['irq_armed'])is not bool or type(a['irq_latch'])is not int
            or not 0<=a['irq_latch']<=3 or not a['irq_armed'] and a['irq_latch']!=0
            or owners.get(2) not in (None,'contact-matrix')
            or (owners.get(2)=='contact-matrix')!=a['irq_armed']
            or bool(causes&4)!=bool(a['irq_latch'])):
        raise ValueError('Incoherent OT756 keypad IRQ owner/cause/latch')


_SOURCE1_FAMILY_PREVIOUS_POLICIES = {
    'frame_clock_policy':'ot756-source1-fixed1024-native-pair-periodic-delayed-ack-v1',
    'frame_snapshot_policy':'ot756-source1-native-latched-frame-number-297000-v1',
    'frame_power_policy':'ot756-source1-native-80-write-observation-v1',
    'source1_sample_policy':'ot756-source1-owned-positive-epoch-quiet-sample-v1',
    'deadline_timer_policy':'ot756-owned-native-deadline18-absolute-frame-program-v4',
    'queued_timer_policy':'ot756-source1-inclusive-framegrid-queued25-counter-v3'}
_SOURCE1_FAMILY_CURRENT_POLICIES = {
    'frame_clock_policy':'ot756-source1-fixed1024-native-pair-periodic-delayed-ack-v2',
    'frame_snapshot_policy':'ot756-source1-native-latched-frame-number-297000-v2',
    'frame_power_policy':'ot756-source1-native-80-write-observation-v2',
    'source1_sample_policy':'ot756-source1-owned-positive-epoch-quiet-sample-v2',
    'deadline_timer_policy':'ot756-owned-native-deadline18-absolute-frame-program-v5',
    'queued_timer_policy':'ot756-source1-inclusive-framegrid-queued25-counter-v4'}


def _before_source1_family_configuration(config):
    result=_before_keypad_configuration(config)
    if all(result.get(k)==v for k,v in _SOURCE1_FAMILY_CURRENT_POLICIES.items()):
        result.update(_SOURCE1_FAMILY_PREVIOUS_POLICIES)
    return result


def _source1_saved_geometry(manifest,*,old):
    """An older complete policy cannot carry new nested Source1 provenance."""
    if not old:return
    graph=manifest.get('graph')
    if (type(graph)is not dict or type(graph.get('nodes'))is not list
            or any(type(n)is not dict for n in graph['nodes'])):
        raise ValueError('Invalid OT756 historical Source1 geometry graph')
    nodes=graph['nodes']
    def ref(value):
        if (type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 historical Source1 reference')
        return value['ref']
    def obj(value,cls,path):
        n=nodes[ref(value)]
        if (set(n)!={'kind','cls','path','attrs'} or n['kind']!='object' or n['cls']!=cls
                or n['path']!=path or type(n['attrs'])is not dict
                or sum(x.get('cls')==cls for x in nodes)!=1):
            raise ValueError('Invalid OT756 historical Source1 component')
        return n['attrs']
    def dictionary(value):
        n=nodes[ref(value)]
        if n.get('kind')!='dict' or type(n.get('items'))is not list:
            raise ValueError('Invalid OT756 historical Source1 dictionary')
        result={}
        for pair in n['items']:
            if (type(pair)is not list or len(pair)!=2 or type(pair[0])is not str or pair[0] in result):
                raise ValueError('Invalid OT756 historical Source1 record keys')
            result[pair[0]]=pair[1]
        return result
    def history(component):
        n=nodes[ref(component.get('history'))]
        if n.get('kind')!='deque' or type(n.get('items'))is not list:
            raise ValueError('Invalid OT756 historical Source1 history')
        return [dictionary(v) for v in n['items']]
    def flat(row,sp):
        if (set(row)&{'irq_depth','irq_frame','handler_sp'}
                or type(row.get('sp'))is not int or row['sp']!=sp):
            raise ValueError('Historical Source1 policy contains translated IRQ geometry')
    root=obj(graph.get('root'),'ot756.machine.OT756Machine',[])
    board=obj(root.get('board'),'ot756.board.Board',[['attr','board']])
    def component(name,cls):return obj(board.get(name),cls,[['attr','board'],['attr',name]])
    clock=component('frame_clock','ot756.frame_clock.Source1PeriodicClock')
    handler_fields={'generation','sp','frame','tcb','stack_kind','stack_base','stack_size',
        'interrupted_sp','interrupted_frame','read_ticks','read_epoch'}
    history_fields={'generation','tcb','stack_kind','stack_base','stack_size','interrupted_sp','sp',
        'first_ticks','first_epoch','retired_ticks','retired_epoch','status_first','status_final'}
    if clock.get('handler') is not None:
        row=dictionary(clock['handler'])
        if set(row)!=handler_fields:raise ValueError('Historical Source1 handler has new geometry fields')
        flat(row,0x3C2E8)
    for row in history(clock):
        if set(row)!=history_fields:raise ValueError('Historical Source1 history has new geometry fields')
        flat(row,0x3C2E8)
    for name,cls,sp,fields in (
            ('frame_snapshot','ot756.frame_snapshot.Source1FrameSnapshot',0x3C2D8,('pending',)),
            ('frame_power','ot756.frame_power.Source1PowerCommand',0x3C2D8,('receipt',)),
            ('source1_sample','ot756.source1_sample.Source1Sample',0x3C2C0,('owner',))):
        part=component(name,cls)
        for row in history(part):flat(row,sp)
        for field in fields:
            if part.get(field) is not None:
                row=dictionary(part[field]);flat(row,sp)
                if name=='source1_sample' and row.get('command') is not None:
                    flat(dictionary(row['command']),0x3C2D8)
        if name=='source1_sample' and part.get('receipt') is not None:
            if set(dictionary(part['receipt']))&{'sp','irq_depth','irq_frame','handler_sp'}:
                raise ValueError('Historical Source1 sample receipt has new geometry')
    queued=component('queued_timer','ot756.queued_timer.QueuedTimerCounter')
    rows=history(queued)
    for field in ('pending','completed','active'):
        if queued.get(field) is not None:rows.append(dictionary(queued[field]))
    for row in rows:
        flat(row,0x3C2D0)
        if row.get('program') is not None:flat(dictionary(row['program']),0x3C2D0)
    deadline=component('deadline_timer','ot756.deadline_timer.DeadlineTimerCounter18')
    rows=history(deadline)
    for field in ('pending','completed','active','counter_event'):
        if deadline.get(field) is not None:rows.append(dictionary(deadline[field]))
    for row in rows:
        if row.get('origin')=='source1' or row.get('gate')==1:flat(row,0x3C2C8)
        if row.get('program') is not None:
            program=dictionary(row['program'])
            if program.get('origin')=='source1':flat(program,0x3C2C8)
    source0=component('source0_timer','ot756.source0_timer.Source0TimerIRQ')
    if source0.get('counter_program') is not None:
        program=dictionary(source0['counter_program'])
        if program.get('origin')=='source1':flat(program,0x3C2C8)


_BANK_TIMER_PREVIOUS_POLICY = 'ot756-keyed-service-explicit-epoch-bank-config-v1'
_BANK_TIMER_CURRENT_POLICY = 'ot756-gated-bank0-downcounter-compare-v2'
_BANK_TIMER_CLASS = 'ot756.timers.Timers'
_BANK_TIMER_PATH = [['attr','board'],['attr','timers']]
_BANK_TIMER_OLD_FIELDS = frozenset(('service_word','service_payload','service_writes',
    'counter','elapsed_ticks','epochs','configuration'))
_BANK_TIMER_BANK0_FIELDS = _BANK_TIMER_OLD_FIELDS | {'bank_ticks','bank_status','bank_programs'}
_BANK_TIMER_FIELDS = _BANK_TIMER_BANK0_FIELDS | {'bank2_ticks','bank2_status','bank2_programs'}


def _before_bank2_configuration(config):
    result=_before_sound_configuration(config);result.pop('bank2_timer_policy',None)
    return result


def _before_bank_timer_configuration(config):
    result=_before_bank2_configuration(_before_source1_family_configuration(config))
    if result.get('timer_policy')==_BANK_TIMER_CURRENT_POLICY:
        result['timer_policy']=_BANK_TIMER_PREVIOUS_POLICY
    return result


def _bank_timer_live_state(machine,*,pristine=False):
    from .timers import Timers
    from phoneemu.errors import Trap
    timer=machine.board.timers
    if (type(timer)is not Timers or timer._machine is not machine
            or set(vars(timer))!={'trace','_machine',*_BANK_TIMER_FIELDS}):
        raise ValueError('Invalid OT756 bank timer attachment or fields')
    timer.validate_state()
    if pristine and (type(timer.bank_ticks)is not int or timer.bank_ticks!=0
            or type(timer.bank_status)is not int or timer.bank_status!=0
            or type(timer.bank_programs)is not dict or timer.bank_programs):
        raise ValueError('Old timer adoption requires pristine replacement bank fields')
    try:timer.validate_live()
    except Trap as error:raise ValueError(f'Invalid OT756 bank timer ownership: {error}') from error
    return timer


def _bank_timer_saved_schema(machine,manifest,blobs,*,old,old_bank2):
    """Validate dedicated scalar storage before mapping, without observing time."""
    from .timers import Timers,BANK0,BANK_SOURCE,BANK_OWNER,BANK2,BANK2_SOURCE,BANK2_OWNER
    from phoneemu.errors import Trap
    graph=manifest.get('graph')
    if (type(graph)is not dict or set(graph)!={'root','nodes'}
            or type(graph['nodes'])is not list or any(type(n)is not dict for n in graph['nodes'])):
        raise ValueError('Invalid OT756 bank timer graph')
    nodes=graph['nodes'];seen=set()
    def ref(value):
        if (type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 bank timer reference')
        return value['ref']
    def refs(value,index):
        if type(value)is dict:
            if set(value)=={'ref'}:return int(type(value['ref'])is int and value['ref']==index)
            return sum(refs(v,index) for v in value.values())
        if type(value)is list:return sum(refs(v,index) for v in value)
        return 0
    def uses(index):return sum(refs(n.get('attrs',n.get('items')),index) for n in nodes)
    def obj(value,cls,path):
        index=ref(value);n=nodes[index]
        if (set(n)!={'kind','cls','path','attrs'} or n['kind']!='object' or n['cls']!=cls
                or n['path']!=path or type(n['attrs'])is not dict
                or sum(x.get('cls')==cls for x in nodes)!=1
                or sum(x.get('path')==path for x in nodes)!=1):
            raise ValueError('Foreign or duplicate OT756 bank timer attachment')
        return index,n['attrs']
    def dictionary(value,path,*,programs=False,owners=False):
        index=ref(value);n=nodes[index]
        if (index in seen or uses(index)!=1 or set(n)!={'kind','path','items'}
                or n['kind']!='dict' or n['path']!=path or type(n['items'])is not list
                or len(n['items'])>(28 if owners else 12 if not programs else 2)):
            raise ValueError('Aliased or invalid OT756 bank timer storage')
        seen.add(index);result={}
        for pair in n['items']:
            if (type(pair)is not list or len(pair)!=2 or type(pair[0])is not int
                    or pair[0] in result):
                raise ValueError('Invalid OT756 bank timer dictionary key')
            key,value=pair
            if programs:
                record_index=ref(value);record=nodes[record_index]
                if (record_index in seen or uses(record_index)!=1
                        or set(record)!={'kind','path','items'} or record['kind']!='dict'
                        or record['path']!=path+[['key',key]] or type(record['items'])is not list
                        or len(record['items'])!=6):
                    raise ValueError('Invalid OT756 bank timer program storage')
                seen.add(record_index);value={}
                for item in record['items']:
                    if (type(item)is not list or len(item)!=2 or type(item[0])is not str
                            or item[0] in value or type(item[1])is not int):
                        raise ValueError('Invalid OT756 bank timer program scalar')
                    value[item[0]]=item[1]
            elif owners:
                if type(value)is not str:raise ValueError('Invalid OT756 IRQ owner scalar')
            elif type(value)is not int:
                raise ValueError('Invalid OT756 timer configuration scalar')
            result[key]=value
        return result
    root,attrs=obj(graph['root'],'ot756.machine.OT756Machine',[])
    _,board=obj(attrs.get('board'),'ot756.board.Board',[['attr','board']])
    index,values=obj(board.get('timers'),_BANK_TIMER_CLASS,_BANK_TIMER_PATH)
    expected=_BANK_TIMER_OLD_FIELDS if old else _BANK_TIMER_BANK0_FIELDS if old_bank2 else _BANK_TIMER_FIELDS
    if uses(index)!=1 or set(values)!=expected:
        raise ValueError('OT756 bank timer schema must be exact and explicit')
    configuration_values=dictionary(values['configuration'],_BANK_TIMER_PATH+[['attr','configuration']])
    temporary=Timers.__new__(Timers);temporary.trace=None;temporary._machine=None
    for key in _BANK_TIMER_OLD_FIELDS-{'configuration'}:setattr(temporary,key,values[key])
    temporary.configuration=configuration_values
    if old:
        temporary.bank_ticks=temporary.bank_status=0;temporary.bank_programs={}
    else:
        temporary.bank_ticks=values['bank_ticks'];temporary.bank_status=values['bank_status']
        temporary.bank_programs=dictionary(values['bank_programs'],_BANK_TIMER_PATH+[['attr','bank_programs']],programs=True)
    if old_bank2:
        temporary.bank2_ticks=temporary.bank2_status=0;temporary.bank2_programs={}
    else:
        temporary.bank2_ticks=values['bank2_ticks'];temporary.bank2_status=values['bank2_status']
        temporary.bank2_programs=dictionary(values['bank2_programs'],_BANK_TIMER_PATH+[['attr','bank2_programs']],programs=True)
    temporary.validate_state()  # No image, RAM, callback, counter advance or IRQ mutation.
    _,irq=obj(board.get('interrupts'),'ot756.interrupts.InterruptController',[['attr','board'],['attr','interrupts']])
    owners=dictionary(irq.get('owners'),[['attr','board'],['attr','interrupts'],['attr','owners']],owners=True)
    causes=irq.get('causes');requested=board.get('requested_clock_mask');entry=attrs.get('instruction_entries')
    if (type(causes)is not int or not 0<=causes<(1<<28) or type(requested)is not int
            or not 0<=requested<=0xFFFF or type(entry)is not int or entry<0):
        raise ValueError('Invalid OT756 bank timer clock/IRQ scalars')
    try:temporary._validate_bank_clock(requested)
    except Trap as error:raise ValueError(f'Invalid OT756 bank timer clock policy: {error}') from error
    if old:
        if (requested&0x20 or any(configuration_values.get(base,0)&0x4800 for base in Timers.BANKS)
                or any(source in owners or causes&(1<<source) for source in (21,22,23))):
            raise ValueError('Old timer state must have clock5 off and no active compare/source owner')
        _bank_timer_live_state(machine,pristine=True)
    elif (22 in owners or causes&(1<<22)
            or owners.get(BANK_SOURCE) not in (None,BANK_OWNER)
            or (temporary.bank_programs or temporary.bank_status) and owners.get(BANK_SOURCE)!=BANK_OWNER
            or bool(causes&(1<<BANK_SOURCE))!=bool(temporary.bank_status)
            or any(p['entry']>entry or temporary.bank_status&(2 if offset==0x10 else 4)
                and p['entry']>=entry for offset,p in temporary.bank_programs.items())):
        raise ValueError('Archived OT756 bank timer receipt/cause ownership differs')
    if old_bank2:
        if (configuration_values.get(BANK2,0)&0x4800
                or BANK2_SOURCE in owners or causes&(1<<BANK2_SOURCE)):
            raise ValueError('Old bank2 adoption needs no active compare/source23')
        # Earlier configurations never implemented this bank. Admit only the
        # dormant native callback/armed flags, not an interrupted old request.
        address=0x03163D8C;size=7
        regions=[r for r in manifest.get('memory',[]) if type(r)is dict
            and type(r.get('base'))is int and type(r.get('size'))is int
            and r['base']<=address and address+size<=r['base']+r['size']]
        if (len(regions)!=1 or type(blobs.get(regions[0].get('blob')))is not bytes):
            raise ValueError('Old bank2 adoption lacks bounded native callback storage')
        region=regions[0];data=blobs[region['blob']];offset=address-region['base']
        if len(data)<offset+size or data[offset:offset+size]!=bytes(size):
            raise ValueError('Old bank2 adoption requires dormant native callback/flags')
        replacement=machine.board.timers
        if (type(replacement.bank2_ticks)is not int or replacement.bank2_ticks!=0
                or type(replacement.bank2_status)is not int or replacement.bank2_status!=0
                or type(replacement.bank2_programs)is not dict or replacement.bank2_programs):
            raise ValueError('Old bank2 adoption requires pristine replacement fields')
    elif (owners.get(BANK2_SOURCE) not in (None,BANK2_OWNER)
            or (temporary.bank2_programs or temporary.bank2_status) and owners.get(BANK2_SOURCE)!=BANK2_OWNER
            or bool(causes&(1<<BANK2_SOURCE))!=bool(temporary.bank2_status)
            or any(p['entry']>entry or temporary.bank2_status&(2 if offset==0x10 else 4)
                and p['entry']>=entry for offset,p in temporary.bank2_programs.items())):
        raise ValueError('Archived OT756 bank2 receipt/cause ownership differs')
    owned={i for i,n in enumerate(nodes) if n.get('cls')==_BANK_TIMER_CLASS
        or type(n.get('path'))is list and n['path'][:len(_BANK_TIMER_PATH)]==_BANK_TIMER_PATH}
    subtree={i for i in seen if nodes[i]['path'][:len(_BANK_TIMER_PATH)]==_BANK_TIMER_PATH}
    if owned!={index,*subtree}:raise ValueError('Hidden unattached OT756 bank timer data')


_F804_PREVIOUS_POLICIES = {'rom_library_policy': 'ot756-memory-imports-general-abi-v10',
                            'property_word_policy': 'ot756-task1002-owned-f804-input-v1'}
_F804_CURRENT_POLICIES = {'rom_library_policy': 'ot756-memory-imports-general-abi-v11',
                           'property_word_policy': 'ot756-general-f804-halfword-input-v2'}


_NESTED_IRQ_PREVIOUS_POLICIES = {
    'source0_timer_policy': 'ot756-general-mailbox-source0-status-frame-v8',
    'deadline_timer_policy': 'ot756-owned-native-deadline18-absolute-frame-program-v2'}
_NESTED_IRQ_CURRENT_POLICIES = {
    'source0_timer_policy': 'ot756-general-mailbox-source0-status-frame-v9',
    'deadline_timer_policy': 'ot756-owned-native-deadline18-absolute-frame-program-v3'}


_NOR_LANE_PREVIOUS_POLICY = 'ot756-owned-ft17-byte-lanes-ec40-v6'
_NOR_LANE_CURRENT_POLICY = 'ot756-general-ft17-byte-lanes-v7'


def _before_nor_lane_configuration(config):
    """Project the complete old byte-lane policy without changing records."""
    result = _before_card_transport_configuration(config)
    if result.get('nor_byte_tail_policy') == _NOR_LANE_CURRENT_POLICY:
        result['nor_byte_tail_policy'] = _NOR_LANE_PREVIOUS_POLICY
    return result


_DEADLINE_LATCH_PREVIOUS_POLICY = 'ot756-owned-native-deadline18-absolute-frame-program-v3'
_DEADLINE_LATCH_CURRENT_POLICY = 'ot756-owned-native-deadline18-absolute-frame-program-v4'


def _before_deadline_latch_configuration(config):
    """Preserve the exact prior IRQ geometry and single-latch policy."""
    result = _before_nor_lane_configuration(config)
    if (result.get('source0_timer_policy') == _NESTED_IRQ_CURRENT_POLICIES['source0_timer_policy']
            and result.get('deadline_timer_policy') == _DEADLINE_LATCH_CURRENT_POLICY):
        result['deadline_timer_policy'] = _DEADLINE_LATCH_PREVIOUS_POLICY
    return result


def _before_nested_irq_configuration(config):
    """Project only the complete current geometry pair to its prior contract."""
    result = _before_deadline_latch_configuration(config)
    if all(result.get(k) == v for k,v in _NESTED_IRQ_CURRENT_POLICIES.items()):
        result.update(_NESTED_IRQ_PREVIOUS_POLICIES)
    return result


_WINDOW_PREVIOUS_POLICY = 'ot756-native-startup-address-fields-v1'
_WINDOW_CURRENT_POLICY = 'ot756-general-address-field-storage-v2'


def _before_window_configuration(config):
    result = _before_nested_irq_configuration(config)
    if result.get('window_config_policy') == _WINDOW_CURRENT_POLICY:
        result['window_config_policy'] = _WINDOW_PREVIOUS_POLICY
    return result


def _before_f804_configuration(config):
    """Project trusted current settings to the complete preceding service pair."""
    result = _before_window_configuration(config)
    if all(result.get(k) == v for k, v in _F804_CURRENT_POLICIES.items()):
        result.update(_F804_PREVIOUS_POLICIES)
    return result


def _before_battery_configuration(config):
    """The complete old identity, including its omitted profile option."""
    result=dict(_before_f804_configuration(config),profile=dict(config['profile']))
    result['profile'].pop('virtual_full_battery',None)
    result.pop('serial_adc_policy',None)
    result.pop('battery_factory_policy',None)
    return result


_ADC_CLASS='ot756.serial_adc.SerialAdc'
_ADC_PATH=[['attr','board'],['attr','serial'],['attr','adc']]
_SERIAL_FIELDS=frozenset(('machine','initialized','phase','tx_queue','rx_tokens','owner',
    'pending','elapsed_ticks','epochs','transfer_count','total_bytes','cancelled_transfers',
    'history','receive_error','material_reply','query_reply'))


def _battery_live_state(machine,*,pristine=False):
    from .battery_factory import build_overlay
    from .serial_adc import SerialAdc,FIELDS,enabled as adc_enabled
    machine.flash.validate_factory_overlay()
    if machine.flash._factory_overlay!=build_overlay(machine.firmware.data,machine.profile.virtual_full_battery):
        raise ValueError('OT756 factory overlay disagrees with the selected battery policy')
    serial=machine.board.serial
    if not adc_enabled(machine.profile):
        if hasattr(serial,'adc'):raise ValueError('Legacy battery policy contains an ADC component')
        return
    adc=getattr(serial,'adc',None)
    if type(adc) is not SerialAdc or adc.machine is not machine or adc.transport is not serial or set(vars(adc))!=FIELDS:
        raise ValueError('OT756 battery ADC ownership or fields mismatch')
    if pristine and (adc.phase!='idle' or adc.tx_bytes or adc.rx_bytes or adc.pending is not None
            or adc.registers!={0xC:0xFF} or adc.conversion is not None
            or any(type(getattr(adc,k)) is not int or getattr(adc,k)!=0
                   for k in ('calls','conversion_count','completed_count','last_ticks','last_epoch'))
            or type(adc.history) is not deque or adc.history.maxlen!=32 or adc.history
            or adc.interrupt_pending is not False):
        raise ValueError('Legacy battery adoption requires a pristine replacement ADC')
    adc.validate_state()


def _battery_graph_value(nodes,value,active=()):
    if value is None or type(value) in (bool,int,str):return value
    if (type(value) is not dict or set(value)!={'ref'} or type(value['ref']) is not int
            or not 0<=value['ref']<len(nodes) or value['ref'] in active or len(active)>12):
        raise ValueError('Invalid OT756 battery scalar graph reference')
    index=value['ref'];node=nodes[index];kind=node.get('kind');items=node.get('items')
    if kind not in ('dict','tuple','list','deque') or type(items) is not list or len(items)>256:
        raise ValueError('Invalid OT756 battery scalar graph container')
    active=(*active,index)
    if kind=='dict':
        result={}
        for pair in items:
            if type(pair) is not list or len(pair)!=2 or type(pair[0]) not in (str,int):
                raise ValueError('Invalid OT756 battery dictionary key')
            if pair[0] in result:raise ValueError('Duplicate OT756 battery dictionary key')
            result[pair[0]]=_battery_graph_value(nodes,pair[1],active)
        return result
    result=[_battery_graph_value(nodes,item,active) for item in items]
    return tuple(result) if kind=='tuple' else result


def _legacy_battery_registers(serial,error):
    """Replay only completely retained non-converting wire writes."""
    from .serial_adc import WRITE_WIDTHS
    integer=lambda v:type(v) is int and v>=0
    if (serial.get('phase') not in ('idle','uninitialized')
            or any(serial.get(k) is not None for k in ('owner','pending'))
            or serial.get('tx_queue') or serial.get('rx_tokens')
            or not all(integer(serial.get(k)) for k in ('elapsed_ticks','epochs','transfer_count','total_bytes','cancelled_transfers'))
            or serial['epochs']>serial['elapsed_ticks'] or serial['cancelled_transfers']!=0
            or type(serial.get('history')) not in (list,deque)
            or serial['transfer_count']!=len(serial['history']) or len(serial['history'])>32
            or error.get('phase')!='idle'
            or any(type(error.get(k)) is not int or error[k]!=0 for k in ('attempt_count','cleanup_count','error_count'))
            or error.get('error_observed') is not False
            or any(error.get(k) is not None for k in ('owner','pending','queued_first'))
            or any(error.get(k) for k in ('history','queued_history','tx_bytes','rx_tokens'))):
        raise ValueError('Legacy full-battery adoption requires an inactive pre-ADC serial transport')
    registers={0xC:0xFF};total=0;previous=0
    fields={'data','count','source','sp','started_epoch','started_ticks','completed_epoch',
            'completed_ticks','cleanup_ticks','cleanup_epoch'}
    for record in serial['history']:
        if type(record) is not dict or set(record)!=fields:
            raise ValueError('Legacy ADC replay requires complete old serial records')
        data=record['data']
        if (type(data) not in (list,tuple) or not data
                or any(type(v) is not int or not 0<=v<=255 for v in data)
                or data[0] not in WRITE_WIDTHS or len(data)!=WRITE_WIDTHS[data[0]]+1
                or data[0]==0xCE and data[1]&0x10
                or any(not integer(record[k]) for k in fields-{'data'})
                or record['count']!=len(data)
                or not previous<=record['started_epoch']<record['completed_epoch']<=record['cleanup_epoch']<=serial['epochs']
                or not record['started_ticks']<record['completed_ticks']<=record['cleanup_ticks']<=serial['elapsed_ticks']
                or any(record[k+'_epoch']>record[k+'_ticks'] for k in ('started','completed','cleanup'))):
            raise ValueError('Legacy battery adoption cannot infer missing or converting SPI history')
        registers[data[0]&0x1F]=int.from_bytes(bytes(data[1:]),'big')
        total+=len(data);previous=record['cleanup_epoch']
    if total!=serial['total_bytes']:raise ValueError('Legacy battery replay byte count mismatch')
    return registers


def _archive_ram(manifest,blobs,address,size):
    candidates=[]
    for region in manifest.get('memory',[]):
        base,length=region.get('base'),region.get('size')
        if (type(base) is int and type(length) is int and length>0
                and base<=address<address+size<=base+length
                and (0<=base<base+length<=0x60000 or 0x03000000<=base<base+length<=0x03800000)
                and type(region.get('permissions')) is str and 'w' in region['permissions']):
            data=blobs.get(region.get('blob'))
            if type(data) is not bytes or len(data)!=length:raise ValueError('Invalid archived battery RAM backing')
            candidates.append(data[address-base:address-base+size])
    if len(candidates)!=1:raise ValueError('Missing or ambiguous archived pre-calibration RAM')
    return candidates[0]


_FACTORY_CURRENT_POLICIES={
    'flash_policy':'ot756-status-volume-factory-slots-v2',
    'flash_execute_policy':'ot756-protected-nor-tail-factory-array-retry-v6'}
_FACTORY_PREVIOUS_POLICIES={
    'flash_policy':'ot756-status-volume-v1',
    'flash_execute_policy':'ot756-protected-nor-tail-interworking-idle-array-retry-v5'}

_QUEUED_LATCH_PREVIOUS_POLICY='ot756-source1-inclusive-framegrid-queued25-counter-v4'
_QUEUED_LATCH_CURRENT_POLICY='ot756-source1-inclusive-framegrid-queued25-counter-v5'
_QUEUED_LATCH_PATH=[['attr','board'],['attr','queued_timer']]


def _before_queued_latch_configuration(config):
    """Project only the complete preceding queued-counter schema."""
    result=_before_source0_sample_configuration(config)
    if result.get('queued_timer_policy')==_QUEUED_LATCH_CURRENT_POLICY:
        result['queued_timer_policy']=_QUEUED_LATCH_PREVIOUS_POLICY
    return result


def _before_factory_configuration(config):
    """Retain every preceding complete identity without factory-write authority."""
    result=_before_queued_latch_configuration(config)
    if all(result.get(k)==v for k,v in _FACTORY_CURRENT_POLICIES.items()):
        result.update(_FACTORY_PREVIOUS_POLICIES)
    return result


def _factory_saved_schema(machine,manifest,blobs,*,old):
    """A historical identity may retain protected errors, never factory work."""
    nodes=manifest['graph']['nodes']
    host={'_commit_observer','_commit_owner'}
    if any(host.intersection(n.get('attrs',{}))
           or any(part in (['attr','_commit_observer'],['attr','_commit_owner'])
                  for part in n.get('path',[]))for n in nodes):
        raise ValueError('OT756 archive contains excluded NOR commit attachment')
    if not old:return
    from .flash import BASE,SECTOR_COUNT,FACTORY_START,FACTORY_END
    rows=[n for n in nodes if n.get('cls')=='ot756.flash.NorFlash'
          or n.get('path')==[['attr','flash']]]
    if (len(rows)!=1 or rows[0].get('kind')!='object'
            or rows[0].get('cls')!='ot756.flash.NorFlash'
            or rows[0].get('path')!=[['attr','flash']]
            or type(rows[0].get('attrs'))is not dict):
        raise ValueError('Invalid historical OT756 NOR attachment')
    attrs=rows[0]['attrs']
    if set(attrs)!=set(vars(machine.flash))-set(EXCLUDED['NorFlash']):
        raise ValueError('Invalid historical OT756 NOR fields')
    def container(key,kind):
        value=attrs.get(key)
        if (type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid historical OT756 NOR storage reference')
        node=nodes[value['ref']]
        if (node.get('kind')!=kind or node.get('path')!=[['attr','flash'],['attr',key]]
                or type(node.get('items'))is not list):
            raise ValueError('Invalid historical OT756 NOR storage container')
        return node['items']
    sectors=container('sectors','dict');unlocked=container('unlocked','set')
    if (len(sectors)>SECTOR_COUNT or len(unlocked)>SECTOR_COUNT
            or any(type(row)is not list or len(row)!=2 or type(row[0])is not int
                   or not 0<=row[0]<SECTOR_COUNT for row in sectors)
            or any(type(unit)is not int or not 0<=unit<SECTOR_COUNT for unit in unlocked)):
        raise ValueError('Old OT756 NOR identity contains factory activity')
    if len({row[0]for row in sectors})!=len(sectors) or len(set(unlocked))!=len(unlocked):
        raise ValueError('Invalid historical OT756 NOR storage keys')
    pending=_battery_graph_value(nodes,attrs.get('pending'))
    if pending is not None and (type(pending)is not dict
            or set(pending)!={'kind','address','value','remaining','suspended'}
            or type(pending.get('address'))is not int):
        raise ValueError('Invalid historical OT756 NOR pending operation')
    if ((pending is not None and FACTORY_START<=pending['address']<FACTORY_END)
            or (attrs.get('phase')is not None and type(attrs.get('phase_address'))is int
                and FACTORY_START<=attrs['phase_address']<FACTORY_END)):
        raise ValueError('Old OT756 NOR identity contains factory activity')
    # A current mutable ARRAY alias cannot be smuggled under an old identity
    # with its committed sector map omitted. Battery projection is outside this
    # interval, so both historical calibration policies share these bytes.
    regions=[r for r in manifest.get('memory',[]) if type(r.get('base'))is int
             and type(r.get('size'))is int
             and r['base']<=FACTORY_START<FACTORY_END<=r['base']+r['size']]
    if len(regions)!=1:raise ValueError('Missing historical OT756 factory ARRAY alias')
    region=regions[0];data=blobs.get(region.get('blob'))
    if (type(data)is not bytes or len(data)!=region['size']
            or data[FACTORY_START-region['base']:FACTORY_END-region['base']]
               !=machine.firmware.data[FACTORY_START-BASE:FACTORY_END-BASE]):
        raise ValueError('Old OT756 NOR identity contains factory activity')


def validate_archive(machine,manifest,blobs):
    """Validate new attachment and old calibration bytes before mapping/adoption."""
    from hashlib import sha256
    from phoneemu.savestates import _json
    from .serial_adc import FIELDS
    saved=manifest.get('identity',{}).get('configuration_sha256')
    matched=next((c for c in (configuration(machine),*configuration_variants(machine))
                  if sha256(_json(c)).hexdigest()==saved),None)
    if matched is None:raise ValueError('Unrecognized OT756 battery component configuration')
    nodes=manifest['graph']['nodes']
    root=nodes[manifest['graph']['root']['ref']]['attrs']
    pending=_battery_graph_value(nodes,root.get('pending'))
    if type(pending)in(tuple,list)and pending and pending[0]=='image_widget_layout':
        raise ValueError('OT756 archive contains unfinished host image-widget work')
    _jpeg_saved_schema(machine,manifest,old='jpeg_library_policy'not in matched,
        legacy_v1=matched.get('jpeg_library_policy')==_JPEG_PREVIOUS_POLICY,
        legacy_catalog=matched.get('jpeg_library_policy')in(_JPEG_PREVIOUS_POLICY,_JPEG_ABORT_POLICY))
    _board_request_saved_schema(manifest,
        old=matched.get('board_policy')!=_REQUEST_BOARD_CURRENT_POLICY)
    _source0_power_saved_schema(manifest,old=matched.get('source0_timer_policy')!=_SOURCE0_POWER_CURRENT_POLICY)
    _source0_sample_saved_schema(machine,manifest,blobs,old='source0_sample_policy'not in matched)
    _queued_latch_saved_schema(machine,manifest,
        old=matched.get('queued_timer_policy')!=_QUEUED_LATCH_CURRENT_POLICY)
    _factory_saved_schema(machine,manifest,blobs,
        old=matched.get('flash_policy')!=_FACTORY_CURRENT_POLICIES['flash_policy'])
    _camera_saved_schema(machine,manifest,old='camera_policy'not in matched,
        legacy_v1=matched.get('camera_policy')==_CAMERA_VIDEO_PREVIOUS_POLICY)
    _sound_saved_schema(machine,manifest,blobs,old='sound_policy' not in matched)
    _uart_saved_schema(machine,manifest,old='uart_policy' not in matched)
    _keypad_saved_schema(machine,manifest,old=matched.get('keypad_policy')!=_KEYPAD_CURRENT_POLICY)
    from .frame_clock import policy_for as frame_clock_policy
    current_geometry=dict(_SOURCE1_FAMILY_CURRENT_POLICIES,frame_clock_policy=frame_clock_policy(machine.profile))
    geometry_config=_before_queued_latch_configuration(matched)
    _source1_saved_geometry(manifest,old=any(geometry_config.get(k)!=v for k,v in current_geometry.items()))
    _bank_timer_saved_schema(machine,manifest,blobs,old=matched.get('timer_policy')!=_BANK_TIMER_CURRENT_POLICY,
        old_bank2='bank2_timer_policy' not in matched)
    _card_transport_saved_schema(machine,manifest,blobs,
        old=matched.get('card_channel_transport_policy')!=_SIM_POLICIES['card_channel_transport_policy'])
    _nor_lane_saved_schema(machine,manifest,old=matched.get('nor_byte_tail_policy')!=_NOR_LANE_CURRENT_POLICY)
    _window_saved_schema(machine,manifest,blobs,old=matched.get('window_config_policy')==_WINDOW_PREVIOUS_POLICY)
    _source0_saved_geometry(manifest,old=matched.get('source0_timer_policy')not in(
        _NESTED_IRQ_CURRENT_POLICIES['source0_timer_policy'],_SOURCE0_POWER_CURRENT_POLICY))
    nodes=manifest['graph']['nodes']
    def ref(value):
        if (type(value) is not dict or set(value)!={'ref'} or type(value['ref']) is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 ADC attachment reference')
        return value['ref']
    root=ref(manifest['graph']['root'])
    def obj(cls,path):
        found=[(i,n) for i,n in enumerate(nodes) if n.get('cls')==cls or n.get('path')==path]
        if len(found)!=1:raise ValueError('Foreign or aliased OT756 battery object attachment')
        index,node=found[0]
        if (set(node)!={'kind','cls','path','attrs'} or node['kind']!='object'
                or node['cls']!=cls or node['path']!=path or type(node['attrs']) is not dict):
            raise ValueError('Invalid OT756 battery object schema')
        return index,node['attrs']
    _,m=obj('ot756.machine.OT756Machine',[])
    serial_index,s=obj('ot756.serial_fifo.SerialFIFO',[['attr','board'],['attr','serial']])
    if ref(s.get('machine'))!=root:raise ValueError('Foreign OT756 ADC transport machine')
    if any('_factory_overlay' in n.get('attrs',{}) or '_legacy_battery_restore' in n.get('attrs',{})
           or any(part in (['attr','_factory_overlay'],['attr','_legacy_battery_restore']) for part in n.get('path',[])) for n in nodes):
        raise ValueError('OT756 archive contains excluded battery host state')
    old='virtual_full_battery' not in matched['profile']
    enabled=not old and (matched['profile']['virtual_full_battery'] is True
                        or matched['profile'].get('virtual_voltage_adc') is not None)
    owned=[i for i,n in enumerate(nodes) if n.get('cls')==_ADC_CLASS or n.get('path',[])[:3]==_ADC_PATH]
    if set(s)!=_SERIAL_FIELDS|({'adc'} if enabled else set()):
        raise ValueError('OT756 serial schema disagrees with battery policy')
    if not enabled:
        if owned:raise ValueError('Legacy battery archive contains hidden ADC state')
    else:
        index,a=obj(_ADC_CLASS,_ADC_PATH)
        if ref(s.get('adc'))!=index or set(a)!=FIELDS or ref(a['machine'])!=root or ref(a['transport'])!=serial_index:
            raise ValueError('OT756 current ADC component must be explicit and correctly owned')
        visited=set()
        reference_counts = None
        def uses(target):
            nonlocal reference_counts
            if reference_counts is None:
                reference_counts = _encoded_reference_counts(nodes)
            return reference_counts[target]
        if uses(index)!=1:raise ValueError('Aliased OT756 ADC component')
        def data(value,active=()):
            if value is None or type(value) in (bool,int,str):return
            target=ref(value);n=nodes[target];kind=n.get('kind')
            if (target in active or n.get('path',[])[:3]!=_ADC_PATH or kind not in ('list','tuple','dict','deque')
                    or set(n)!=({'kind','path','items','maxlen'} if kind=='deque' else {'kind','path','items'})
                    or type(n['items']) is not list or kind!='tuple' and uses(target)!=1):
                raise ValueError('Foreign, aliased or nonprimitive OT756 ADC data')
            visited.add(target)
            for item in n['items']:
                if kind=='dict':
                    if type(item) is not list or len(item)!=2:raise ValueError('Invalid ADC dictionary')
                    data(item[0],(*active,target));data(item[1],(*active,target))
                else:data(item,(*active,target))
        for k,v in a.items():
            if k not in ('machine','transport'):data(v)
        if set(owned)!={index,*visited}:raise ValueError('Hidden unattached OT756 ADC graph data')
    if old and machine.profile.virtual_full_battery:
        _battery_live_state(machine,pristine=True)
        if m.get('pending') is not None or m.get('device_transaction') is not None:
            raise ValueError('Legacy full-battery adoption requires no host bus work')
        _,e=obj('ot756.serial_rx_error.ReceiveError',[['attr','board'],['attr','serial'],['attr','receive_error']])
        _,flash=obj('ot756.flash.NorFlash',[['attr','flash']])
        if flash.get('mode')!='array' or any(flash.get(k) is not None for k in ('phase','pending','phase_address')):
            raise ValueError('Legacy battery adoption requires idle ARRAY flash')
        sd={k:_battery_graph_value(nodes,v) for k,v in s.items() if k not in ('machine','receive_error','material_reply','query_reply')}
        ed={k:_battery_graph_value(nodes,v) for k,v in e.items() if k not in ('machine','transport')}
        _legacy_battery_registers(sd,ed)
        for name in ('material_reply','query_reply'):
            attrs=nodes[ref(s[name])]['attrs']
            if (attrs.get('phase')!='idle' or any(attrs.get(k) is not None for k in ('owner','pending'))
                    or any(_battery_graph_value(nodes,attrs[k]) for k in ('tx_bytes','rx_bytes'))):
                raise ValueError('Legacy battery adoption overlaps a serial reply owner')
        for address,size in ((0x03167FE4,1),(0x03163D69,2),(0x5808,6),(0x5868,4)):
            if _archive_ram(manifest,blobs,address,size)!=bytes(size):
                raise ValueError('Legacy full-battery adoption requires untouched native calibration caches')
        # This immutable ARRAY alias is reconstructed from the new declared
        # factory policy, after proving the entire saved old view was original.
        # Guest RAM and committed NOR sector bytes are never altered here.
        from .flash_execute import EXEC_BASE,EXEC_SIZE
        from .flash import BASE
        regions=[r for r in manifest['memory'] if r.get('base')==EXEC_BASE and r.get('size')==EXEC_SIZE]
        if len(regions)!=1:raise ValueError('Missing protected old battery ARRAY mapping')
        name=regions[0]['blob'];physical=machine.firmware.data[EXEC_BASE-BASE:EXEC_BASE-BASE+EXEC_SIZE]
        if blobs.get(name)!=physical:raise ValueError('Legacy battery ARRAY alias is not original backing')
        blobs[name]=machine.flash.protected_backing_bytes(EXEC_BASE,EXEC_SIZE)
        machine._legacy_battery_restore=True


def _complete_legacy_battery_restore(machine):
    marker=getattr(machine,'_legacy_battery_restore',False)
    if marker is False:return
    if marker is not True:raise ValueError('Invalid OT756 battery adoption marker')
    serial=machine.board.serial;adc=serial.adc
    adc.registers=_legacy_battery_registers(vars(serial),vars(serial.receive_error))
    adc.last_ticks,adc.last_epoch=serial.elapsed_ticks,serial.epochs
    del machine._legacy_battery_restore


_MAILBOX_OLD_POLICIES={
    'dsp_mailbox_policy':'ot756-source0-native-resource-mailbox-tx-v1',
    'source0_timer_policy':'ot756-owned-dual-timer-source0-status-frame-packet-v3'}
_MAILBOX_CURRENT_POLICIES={
    'dsp_mailbox_policy':'ot756-native-resource-and-selector-txready-mailbox-v2',
    'source0_timer_policy':'ot756-owned-timers-mailbox-ready-source0-status-frame-v4'}
_MAILBOX_RX_POLICIES={
    'dsp_mailbox_policy':'ot756-native-resource-selector-and-a8-rx-mailbox-v3',
    'source0_timer_policy':'ot756-owned-timers-mailbox-tx-rx-source0-status-frame-v5'}
_MAILBOX_GENERIC_POLICIES={
    'dsp_mailbox_policy':'ot756-general-mailbox-transport-v4',
    'source0_timer_policy':'ot756-general-mailbox-source0-status-frame-v6'}
_QUEUED_ACK_OLD_POLICIES={
    'queued_timer_policy':'ot756-source1-inclusive-framegrid-queued25-counter-v2',
    'source0_timer_policy':'ot756-general-mailbox-source0-status-frame-v6'}
_QUEUED_ACK_CURRENT_POLICIES={
    'queued_timer_policy':'ot756-source1-inclusive-framegrid-queued25-counter-v3',
    'source0_timer_policy':'ot756-general-mailbox-source0-status-frame-v7'}
_SOURCE0_MULTIPLEX_CURRENT_POLICIES={
    'queued_timer_policy':'ot756-source1-inclusive-framegrid-queued25-counter-v3',
    'source0_timer_policy':'ot756-general-mailbox-source0-status-frame-v8'}
_NOR_PROPERTY_PREVIOUS_POLICY='ot756-task1002-owned-nor-property-entry-input-v1'
_NOR_PROPERTY_GENERAL_POLICY='ot756-general-nor-property-eight-byte-input-v2'
_SOURCE0_QUEUED_ACK_FIELD='queued_acknowledged_generation'
_QUEUED_TIMER_FIELDS={'machine','pending','completed','writes','reads','history','active','due','acknowledged_generation'}
_DSP_TRANSPORT_FIELDS={'bank','demand_word','demand_pending','legacy_published','legacy_ready','rx_requests'}
_DSP_RX_FIELDS={'rx_generation','rx_serviced','rx_phase','rx_trigger','rx_event','rx_owner',
                'rx_cursor','rx_receipt','rx_history'}
_SOURCE0_RX_FIELDS={'rx_generation','rx_serviced','rx_acknowledged_generation'}
_DSP_OLD_FIELDS={'machine','phase','owner','staged','read_cursor','header','control',
                 'sequence','published','history','receipt'}
_DSP_ADDED_FIELDS={'ready_generation','ready_serviced','ready_trigger','ready_event','ready_history'}
_SOURCE0_OLD_FIELDS={'machine','last_ticks','last_epoch','generation','serviced','phase','event',
    'handler','inputs','ack','history','receipt','kind','counter_program','counter_generation',
    'counter_serviced','counter_acknowledged_generation'}
_SOURCE0_ADDED_FIELDS={'mailbox_generation','mailbox_serviced','mailbox_acknowledged_generation'}


_PRE_GENERAL_POLICIES = {
    'coverage': 'reset-scatter-memory-imports-strict-board-lcd-probe-v3',
    'board_policy': 'ot756-bounded-config-virtual-revision-clock-pin-v8',
    'rom_library_policy': 'ot756-memory-imports-owned-task1002-hash-tail-v9',
    'pwm_policy': 'ot756-stored-pwm-config-virtual-reset-v2',
}


def configuration_variants(machine):
    """Keep every preceding catalog byte-for-byte, then its complete core."""
    current=configuration(machine)
    previous=_before_baseline_jpeg_configuration(current)
    retained=_before_baseline_jpeg_variants(machine,previous)
    return (*retained,previous)if previous!=current else retained


def _before_baseline_jpeg_variants(machine,current):
    # Explicit ADC inputs and nondefault UART clocks start an exact lineage;
    # historical archives cannot silently supply different hardware inputs.
    if (getattr(machine.profile, 'virtual_voltage_adc', None) is not None
            or getattr(machine.profile, 'virtual_uart_clock_multiplier', 1) != 1):
        return ()
    previous=_before_camera_video_configuration(current)
    retained=_before_camera_video_variants(machine,previous)
    return (*retained,previous)if previous!=current else retained


def _before_camera_video_variants(machine,current):
    previous=_before_image_widget_layout_configuration(current)
    retained=_before_image_widget_layout_variants(machine,previous)
    return (*retained,previous)if previous!=current else retained


def _before_image_widget_layout_variants(machine,current):
    previous=_before_jpeg_abort_configuration(current)
    retained=_before_jpeg_abort_variants(machine,previous)
    return (*retained,previous)if previous!=current else retained


def _before_jpeg_abort_variants(machine,current):
    previous=_before_jpeg_configuration(current)
    retained=_before_jpeg_variants(machine,previous)
    return (*retained,previous)if previous!=current else retained


def _before_jpeg_variants(machine,current):
    previous=_before_external_shadow_configuration(current)
    retained=_before_external_shadow_variants(machine,previous)
    return (*retained,previous)if previous!=current else retained


def _before_external_shadow_variants(machine,current):
    previous=_before_external_reset_configuration(current)
    retained=_before_external_reset_variants(machine,previous)
    return (*retained,previous)if previous!=current else retained


def _before_external_reset_variants(machine,current):
    previous=_before_board_request_configuration(current)
    retained=_before_board_request_variants(machine,previous)
    return (*retained,previous)if previous!=current else retained


def _before_board_request_variants(machine,current):
    before_power=_before_source0_power_configuration(current)
    retained=_before_source0_power_variants(machine,before_power)
    return (*retained,before_power)if before_power!=current else retained


def _before_source0_power_variants(machine,current):
    before_sample=_before_source0_sample_configuration(current)
    previous=_before_queued_latch_configuration(before_sample)
    variants=_before_queued_latch_variants(machine,previous)
    retained=(*variants,previous)if previous!=before_sample else variants
    return (*retained,before_sample)if before_sample!=current else retained


def _before_queued_latch_variants(machine,current):
    """The complete historical catalog uses the preceding queued schema."""
    from .time_grid import corrected
    previous_factory=_before_factory_configuration(current)
    factory_variants=(previous_factory,) if previous_factory!=current else ()
    current=previous_factory
    previous_camera=dict(current);previous_camera.pop('camera_policy',None)
    camera_variants=(previous_camera,) if previous_camera!=current else ()
    current=previous_camera
    if getattr(machine.profile,'virtual_sound',True)is not True:return (*camera_variants,*factory_variants)
    previous_sound=_before_sound_configuration(current)
    previous_bank2=_before_bank2_configuration(current)
    if corrected(machine.profile):
        # Only the same corrected grid with a provably unused bank2 may adopt
        # this extension. No legacy1024 or earlier Source1 geometry identities.
        return (previous_bank2,previous_sound,*camera_variants,*factory_variants)
    current=previous_bank2
    if current.get('uart_policy')!=_UART_POLICY:return factory_variants
    previous=_before_uart_configuration(current)
    return (*_ui_leaf_type_configuration_variants(machine,previous),previous,current,previous_sound,*camera_variants,*factory_variants)


def _ui_leaf_type_configuration_variants(machine,current):
    if current.get('ui_leaf_type_policy')!=_UI_LEAF_TYPE_POLICY:return ()
    previous=_before_ui_leaf_type_configuration(current)
    return (*_keypad_configuration_variants(machine,previous),previous)


def _keypad_configuration_variants(machine,current):
    if current.get('keypad_policy')!=_KEYPAD_CURRENT_POLICY:return ()
    previous=_before_keypad_configuration(current)
    return (*_source1_family_configuration_variants(machine,previous),previous)


def _source1_family_configuration_variants(machine,current):
    if any(current.get(k)!=v for k,v in _SOURCE1_FAMILY_CURRENT_POLICIES.items()):return ()
    previous=_before_source1_family_configuration(current)
    return (*_bank_timer_configuration_variants(machine,previous),previous)


def _bank_timer_configuration_variants(machine,current):
    if current.get('timer_policy')!=_BANK_TIMER_CURRENT_POLICY:return ()
    previous=_before_bank_timer_configuration(current)
    return (*_card_transport_configuration_variants(machine,previous),previous)


def _card_transport_configuration_variants(machine,current):
    if any(current.get(k)!=v for k,v in _SIM_POLICIES.items()):return ()
    previous=_before_card_transport_configuration(current)
    return (*_nor_lane_configuration_variants(machine,previous),previous)


def _nor_lane_configuration_variants(machine,current):
    """The preceding twenty-three/twelve identities retain exact order."""
    if (current.get('nor_byte_tail_policy') != _NOR_LANE_CURRENT_POLICY
            or current.get('source0_timer_policy') != _NESTED_IRQ_CURRENT_POLICIES['source0_timer_policy']
            or current.get('deadline_timer_policy') != _DEADLINE_LATCH_CURRENT_POLICY):
        return ()
    previous = _before_nor_lane_configuration(current)
    return (*_deadline_latch_configuration_variants(machine, previous), previous)


def _deadline_latch_configuration_variants(machine, current):
    """The preceding twenty-two/eleven identities retain their exact order."""
    if (current.get('source0_timer_policy') != _NESTED_IRQ_CURRENT_POLICIES['source0_timer_policy']
            or current.get('deadline_timer_policy') != _DEADLINE_LATCH_CURRENT_POLICY):
        return ()
    previous = _before_deadline_latch_configuration(current)
    return (*_nested_irq_configuration_variants(machine, previous), previous)


def _nested_irq_configuration_variants(machine, current):
    """The preceding twenty-one/ten identities retain their exact order."""
    if any(current.get(k) != v for k,v in _NESTED_IRQ_CURRENT_POLICIES.items()):
        return ()
    previous = _before_nested_irq_configuration(current)
    return (*_window_configuration_variants(machine, previous), previous)


def _window_configuration_variants(machine, current):
    """The preceding twenty/nine identities retain their exact composition."""
    if current.get('window_config_policy') != _WINDOW_CURRENT_POLICY:
        return ()
    previous = _before_window_configuration(current)
    return (*_f804_configuration_variants(machine, previous), previous)


def _f804_configuration_variants(machine, current):
    """The preceding nineteen/eight identities, in their original order."""
    if any(current.get(k) != v for k, v in _F804_CURRENT_POLICIES.items()):
        return ()
    previous = _before_f804_configuration(current)
    return (*_before_f804_variants(machine, previous), previous)


def _before_f804_variants(machine, config):
    """Historical compositions, preserving their omitted battery defaults."""
    current=_before_battery_configuration(config)
    previous_battery=dict(current)
    if current.get('nor_property_policy')!=_NOR_PROPERTY_GENERAL_POLICY:return ()
    # The service schema/effects are unchanged. Every previous complete
    # composition retains its historical NORv1 policy, including v8 Source0.
    previous_nor=dict(current,nor_property_policy=_NOR_PROPERTY_PREVIOUS_POLICY)
    current=previous_nor
    from .rom_gif import POLICY as GIF_LIBRARY_POLICY
    if (current.get('gif_library_policy')!=GIF_LIBRARY_POLICY
            or any(current.get(k)!=v for k,v in _SOURCE0_MULTIPLEX_CURRENT_POLICIES.items())):return ()
    # v8 changes only unselected arbitration. Retain every complete older
    # composition, then append the immediately preceding v7 GIF-enabled core.
    previous_gif=dict(current);previous_gif.update(_QUEUED_ACK_CURRENT_POLICIES)
    current=dict(previous_gif);del current['gif_library_policy']
    old_transport=dict(current);old_transport.update(_QUEUED_ACK_OLD_POLICIES)
    old_rx=dict(old_transport);old_rx.update(_MAILBOX_RX_POLICIES)
    previous=dict(old_rx);previous.update(_PRE_GENERAL_POLICIES)
    # An available device must start with native reset/initialization. A late
    # unavailable checkpoint can never silently adopt the available policy.
    if (current.get('dsp_mailbox_policy')!=_MAILBOX_GENERIC_POLICIES['dsp_mailbox_policy']
            or any(current.get(k)!=v for k,v in _QUEUED_ACK_CURRENT_POLICIES.items())):return ()
    expected = dict(coverage='reset-scatter-general-services-lcd-probe-v4',
                    board_policy='ot756-general-services-board-storage-v9',
                    rom_library_policy='ot756-memory-imports-general-abi-v10',
                    pwm_policy='ot756-stored-pwm-config-uint16-v3')
    if any(current.get(k) != v for k,v in expected.items()):return ()
    if getattr(machine.profile, 'virtual_external_port', False):
        return (previous,old_rx,old_transport,current,previous_gif,previous_nor,previous_battery)
    # Historical card projections existed only with the preceding mailbox pair.
    # Do not synthesize additional RX/pre-card/old-four combinations.
    preceding=dict(previous);preceding.update(_MAILBOX_CURRENT_POLICIES)
    legacy=dict(preceding);legacy.update(_MAILBOX_OLD_POLICIES)
    pre_card = dict(preceding)
    del pre_card['card_channel_config_policy']
    pre_card_legacy = dict(pre_card)
    pre_card_legacy.update(_MAILBOX_OLD_POLICIES)
    old_four = dict(preceding)
    old_four['card_channel_config_policy'] = 'ot756-native-card-channel-stored-bank-v1'
    variants = (legacy, pre_card, pre_card_legacy, old_four, preceding)
    # The omitted historical option is exactly False. No guest state or
    # hardware result is changed by spelling that default in a newer profile.
    older = []
    for candidate in (previous, *variants):
        candidate = dict(candidate, profile=dict(candidate['profile']))
        candidate['profile'].pop('virtual_external_port', None)
        older.append(candidate)
    return (*variants, *older, previous, old_rx, old_transport, current, previous_gif, previous_nor,previous_battery)


# Card transport is explicit in current graphs; exact older identities may
# omit only a dormant provider, whose clock origin is bound after hydration.
_SIM_POLICIES = {
    'card_channel_config_policy': 'ot756-general-card-channel-stored-bank-v3',
    'card_channel_transport_policy': 'ot756-card-byte-transport-v1',
    'card_channel_pulse_policy': 'ot756-card-channel-power-pulse-v3',
    'card_pin_mode_policy': 'ot756-general-card-pin81c-storage-v2',
}
_SIM_OLD_BANK_POLICY = 'ot756-native-card-channel-stored-bank-v2'
_SIM_CLASS = 'ot756.card_channel_transport.CardChannelTransport'
_SIM_CARD_CLASS = 'phoneemu.sim_card.SimCard'
_SIM_PATH = [['attr','board'],['attr','card_channel_transport']]
_SIM_MARKER = '_legacy_card_transport_restore'


def _before_card_transport_configuration(config):
    result = _before_bank_timer_configuration(config)
    if all(result.get(k) == v for k,v in _SIM_POLICIES.items()):
        for key in _SIM_POLICIES:
            if key != 'card_channel_config_policy': result.pop(key)
        result['card_channel_config_policy'] = _SIM_OLD_BANK_POLICY
    return result


def _card_transport_live_state(machine, *, pristine=False, clock_origin=False):
    from .card_channel_transport import CardChannelTransport,FIELDS,CARD_CONFIG
    from .card_channel_config import CardChannelConfig,C300,CLOCK8
    from .interrupts import InterruptController
    from phoneemu.sim_card import SimCard
    b=machine.board;t=getattr(b,'card_channel_transport',None)
    if (type(t) is not CardChannelTransport or set(vars(t)) != FIELDS
            or t.machine is not machine or type(t.bank) is not CardChannelConfig
            or t.bank is not b.card_channel_config or t.bank.machine is not machine
            or type(b.interrupts) is not InterruptController):
        raise ValueError('Invalid OT756 card transport attachment')
    t.validate_state()
    if pristine or clock_origin:
        baseline=SimCard(CARD_CONFIG)
        expected={k:v for k,v in vars(baseline).items() if k not in ('config','trace')}
        actual={k:v for k,v in vars(t.card).items() if k not in ('config','trace')}
        if (actual != expected or t.powered is not False or t.reset_phase != 'off'
                or t.tx or t.tx_started is not False or t.pending is not None
                or t.event is not None or t.receipt is not None or t.history
                or t.irq_owned is not False or any(type(getattr(t,k)) is not int
                    or getattr(t,k) != 0 for k in ('last_ticks','last_epoch','last_entry',
                        'reset_generation','tx_generation','serviced'))):
            raise ValueError('Legacy SIM omission requires a pristine absent transport')
        if 8 in b.interrupts.owners or b.interrupts.causes & (1<<8):
            raise ValueError('Legacy SIM omission cannot own source8')
        if clock_origin and t.bank.initialized and (
                t.bank.configuration.get(CLOCK8) != 0 or t.bank.configuration.get(C300,0) & 3):
            raise ValueError('Legacy SIM omission requires a closed clock/reset bank')
        return t
    if ((t.last_ticks,t.last_epoch) != (b.timers.elapsed_ticks,b.timers.epochs)
            or not 0 <= t.last_entry <= machine.instruction_entries):
        raise ValueError('OT756 card transport clock/entry differs from the restored machine')
    t.validate_live()
    return t


def _card_transport_saved_schema(machine,manifest,blobs,*,old):
    """Validate only typed graph data; never load, reset or observe the card."""
    from .card_channel_transport import CardChannelTransport,FIELDS,CARD_FIELDS,CARD_CONFIG
    from .card_channel_config import CardChannelConfig,C300,CLOCK8
    from .aux_serial_config import AuxSerialConfig,OPERATIONS,PRIMARY_SP,OUTER_SP
    from phoneemu.sim_card import SimCard
    graph=manifest.get('graph')
    if (type(graph) is not dict or set(graph) != {'root','nodes'}
            or type(graph['nodes']) is not list or any(type(n) is not dict for n in graph['nodes'])):
        raise ValueError('Invalid OT756 card transport graph')
    nodes=graph['nodes'];seen=set()
    def ref(value):
        if (type(value) is not dict or set(value) != {'ref'} or type(value['ref']) is not int
                or not 0 <= value['ref'] < len(nodes)):
            raise ValueError('Invalid OT756 card transport reference')
        return value['ref']
    reference_counts = None
    def uses(target):
        nonlocal reference_counts
        if reference_counts is None:
            reference_counts = _encoded_reference_counts(nodes)
        return reference_counts[target]
    def obj(value,cls,path):
        index=ref(value);n=nodes[index]
        if (set(n) != {'kind','cls','path','attrs'} or n['kind'] != 'object'
                or n['cls'] != cls or n['path'] != path or type(n['attrs']) is not dict
                or sum(x.get('cls')==cls for x in nodes) != 1
                or sum(x.get('path')==path for x in nodes) != 1):
            raise ValueError('Foreign or duplicate OT756 card transport object')
        return index,n['attrs']
    def decode(value,path,depth=0):
        if type(value) in (type(None),str,int,bool): return value
        if type(value) is not dict or depth>12:
            raise ValueError('Nonprimitive OT756 card transport data')
        if set(value)=={'blob','mutable'}:
            data=blobs.get(value['blob']) if type(value['blob']) is str else None
            if (type(value['mutable']) is not bool or type(data) is not bytes or len(data)>4096):
                raise ValueError('Invalid OT756 card transport byte payload')
            return bytearray(data) if value['mutable'] else data
        index=ref(value);n=nodes[index];kind=n.get('kind')
        # Python interns the immutable empty tuple. A reset's empty data can
        # therefore legitimately share the DSP's constructor empty tuple.
        if (kind=='tuple' and set(n)=={'kind','path','items'} and n['items']==[]
                and type(n['path']) is list):
            if n['path'][:len(_SIM_PATH)]==_SIM_PATH: seen.add(index)
            return ()
        expected={'kind','path','items'}|({'maxlen'} if kind=='deque' else set())
        if (index in seen or uses(index)!=1 or set(n)!=expected or n['path'] != path
                or kind not in ('dict','list','tuple','set','deque')
                or type(n['items']) is not list or len(n['items'])>1024):
            raise ValueError('Aliased, cyclic or invalid OT756 card transport container')
        seen.add(index)
        if kind=='dict':
            result={}
            for pair in n['items']:
                if (type(pair) is not list or len(pair)!=2 or type(pair[0]) not in (int,str)
                        or pair[0] in result):
                    raise ValueError('Invalid OT756 card transport dictionary key')
                result[pair[0]]=decode(pair[1],path+[['key',pair[0]]],depth+1)
            return result
        items=[decode(v,path+[['index',i]],depth+1) for i,v in enumerate(n['items'])]
        if kind=='deque':
            maximum=n['maxlen']
            if maximum is not None and (type(maximum) is not int or not 0<=maximum<=1024):
                raise ValueError('Invalid OT756 card transport deque bound')
            if maximum is not None and len(items)>maximum:
                raise ValueError('Truncated OT756 card transport deque')
            return deque(items,maxlen=maximum)
        if kind=='tuple': return tuple(items)
        if kind=='set':
            if any(type(v) is not int for v in items) or len(set(items))!=len(items):
                raise ValueError('Invalid OT756 card transport integer set')
            return set(items)
        return items
    root,attrs=obj(graph['root'],'ot756.machine.OT756Machine',[])
    board_index,board=obj(attrs.get('board'),'ot756.board.Board',[['attr','board']])
    if ref(board.get('machine'))!=root:
        raise ValueError('Foreign OT756 card transport Board owner')
    if any(_SIM_MARKER in n.get('attrs',{}) or ['attr',_SIM_MARKER] in n.get('path',[]) for n in nodes):
        raise ValueError('Archive attempts to restore a host SIM migration marker')
    timer_path=[['attr','board'],['attr','timers']]
    _,timers=obj(board.get('timers'),'ot756.timers.Timers',timer_path)
    ticks,epoch,entry=timers.get('elapsed_ticks'),timers.get('epochs'),attrs.get('instruction_entries')
    if (any(type(v) is not int or v<0 for v in (ticks,epoch,entry))
            or epoch>ticks or (epoch==0)!=(ticks==0)):
        raise ValueError('Invalid archived OT756 SIM clock origin')
    irq_path=[['attr','board'],['attr','interrupts']]
    _,irq=obj(board.get('interrupts'),'ot756.interrupts.InterruptController',irq_path)
    owners=decode(irq.get('owners'),irq_path+[['attr','owners']]);causes=irq.get('causes')
    if (type(owners) is not dict or any(type(k) is not int or type(v) is not str for k,v in owners.items())
            or type(causes) is not int or not 0<=causes<(1<<28)):
        raise ValueError('Invalid archived OT756 SIM interrupt ownership')
    bank_path=[['attr','board'],['attr','card_channel_config']]
    bank_index=None;bank_values={};initialized=False
    if 'card_channel_config' in board:
        bank_index,bank=obj(board['card_channel_config'],'ot756.card_channel_config.CardChannelConfig',bank_path)
        if set(bank) != {'machine','initialized','configuration'} or ref(bank.get('machine'))!=root:
            raise ValueError('Invalid archived OT756 SIM shared bank fields')
        initialized=bank['initialized']
        bank_values=decode(bank['configuration'],bank_path+[['attr','configuration']])
        allowed={0x0600C300,0x0600C30C,0x0600C310,0x0600C31C,0x06000008}
        # The preexisting four-word migration validates and derives C30C later.
        if (type(initialized) is not bool or type(bank_values) is not dict
                or any(type(k) is not int or k not in allowed or type(v) is not int
                       or not 0<=v<=65535 for k,v in bank_values.items())
                or (not initialized and bool(bank_values))
                or initialized and set(bank_values) not in (allowed,allowed-{0x0600C30C})):
            raise ValueError('Invalid archived OT756 SIM shared bank values')
    owned={i for i,n in enumerate(nodes) if n.get('cls') in (_SIM_CLASS,_SIM_CARD_CLASS)
           or type(n.get('path')) is list and n['path'][:len(_SIM_PATH)]==_SIM_PATH}
    if old:
        board_values=decode(board.get('configuration'),[['attr','board'],['attr','configuration']])
        if type(board_values) is not dict or 0x0600081C in board_values:
            raise ValueError('Historical SIM identity cannot contain new PIN81C storage')
        if ('card_channel_transport' in board or owned or 8 in owners or causes&(1<<8)
                or attrs.get('device_transaction') is not None or attrs.get('pending') is not None
                or initialized and (bank_values.get(CLOCK8)!=0 or bank_values.get(C300,0)&3)):
            raise ValueError('Legacy SIM omission requires a closed absent bank/source8 boundary')
        aux_path=[['attr','board'],['attr','aux_serial_config']]
        _,aux=obj(board.get('aux_serial_config'),'ot756.aux_serial_config.AuxSerialConfig',aux_path)
        step=aux.get('step')
        if (set(aux) != {'machine','configuration','step','owner','retired_primary_sp','retired_outer_sp'}
                or ref(aux.get('machine'))!=root or type(step) is not int
                or not 0<=step<=len(OPERATIONS) or initialized and step!=len(OPERATIONS)
                or decode(aux['configuration'],aux_path+[['attr','configuration']])
                    != AuxSerialConfig.expected_configuration(step)):
            raise ValueError('Invalid historical Aux phase/configuration for dormant SIM adoption')
        if step in (0,len(OPERATIONS)):
            valid=(aux['owner'] is None and (aux['retired_primary_sp'],aux['retired_outer_sp']) ==
                   ((None,None) if step==0 else (PRIMARY_SP,OUTER_SP)))
        else:
            owner=decode(aux['owner'],aux_path+[['attr','owner']])
            valid=(type(owner) is dict and set(owner)==
                {'tcb','primary_sp','outer_sp','primary_frame','outer_frame'}
                and type(owner['tcb']) is int and 0x1A3C<=owner['tcb']<0x26BC
                and (owner['tcb']-0x1A3C)%0x40==0
                and type(owner['primary_sp']) is int and owner['primary_sp']==PRIMARY_SP
                and type(owner['outer_sp']) is int and owner['outer_sp']==OUTER_SP
                and type(owner['outer_frame']) is bytes and len(owner['outer_frame'])==0x68
                and int.from_bytes(owner['outer_frame'][0xC:0x10],'little')==0x03B3D769
                and int.from_bytes(owner['outer_frame'][0x64:0x68],'little')==0x03B80EF3
                and aux['retired_outer_sp'] is None)
            if step<26:
                valid=valid and (aux['retired_primary_sp'] is None
                    and type(owner.get('primary_frame')) is bytes and len(owner['primary_frame'])==0x18
                    and int.from_bytes(owner['primary_frame'][0x14:0x18],'little')==0x03B45FE9)
            else:
                valid=valid and (type(aux['retired_primary_sp']) is int
                    and aux['retired_primary_sp']==PRIMARY_SP and owner.get('primary_frame') is None)
        if not valid:
            raise ValueError('Invalid historical Aux owner/retirement for dormant SIM adoption')
        # Active Aux retains its exclusive native route and complete live lease.
        # Its existing validator proves the captured RAM/code after hydration;
        # the new transport stays off and never replays these initializer stores.
        _card_transport_live_state(machine,pristine=True)
        setattr(machine,_SIM_MARKER,(ticks,epoch,entry))
        return
    index,values=obj(board.get('card_channel_transport'),_SIM_CLASS,_SIM_PATH)
    if (set(values)!=FIELDS or uses(index)!=1 or ref(values.get('machine'))!=root
            or bank_index is None or ref(values.get('bank'))!=bank_index or uses(bank_index)!=2
            or initialized and len(bank_values)!=5):
        raise ValueError('Current OT756 SIM transport must be explicit and share the authoritative bank')
    card_path=_SIM_PATH+[['attr','card']]
    card_index,card_values=obj(values.get('card'),_SIM_CARD_CLASS,card_path)
    if set(card_values)!=CARD_FIELDS-{'config','trace'} or uses(card_index)!=1:
        raise ValueError('Current OT756 SIM card fields must be explicit and dedicated')
    backend=SimCard(CARD_CONFIG,trace=machine.trace)
    for key,value in card_values.items():
        setattr(backend,key,decode(value,card_path+[['attr',key]]))
    temporary_bank=CardChannelConfig.__new__(CardChannelConfig)
    temporary_bank.machine=machine;temporary_bank.initialized=initialized
    temporary_bank.configuration=bank_values;temporary_bank._restore_c30c=False
    temporary=CardChannelTransport.__new__(CardChannelTransport)
    temporary.machine=machine;temporary.bank=temporary_bank;temporary.card=backend
    for key,value in values.items():
        if key not in ('machine','bank','card'):
            setattr(temporary,key,decode(value,_SIM_PATH+[['attr',key]]))
    temporary.validate_state()  # Scalars/files only; never current maps or device observation.
    if ((temporary.last_ticks,temporary.last_epoch)!=(ticks,epoch)
            or temporary.last_entry>entry
            or (owners.get(8)=='card-byte-transport') != temporary.irq_owned
            or 8 in owners and owners[8]!='card-byte-transport'
            or bool(causes&(1<<8)) != (temporary.irq_asserted if temporary.irq_owned else False)):
        raise ValueError('Archived OT756 SIM clock/cause/owner differs from its retained wire state')
    subtree={i for i in seen if nodes[i]['path'][:len(_SIM_PATH)]==_SIM_PATH}
    if owned != {index,card_index,*subtree}:
        raise ValueError('Hidden unattached OT756 SIM data or foreign card object')


def _complete_legacy_card_transport_restore(machine):
    marker=getattr(machine,_SIM_MARKER,False)
    if marker is False:return
    if (type(marker) is not tuple or len(marker)!=3
            or any(type(v) is not int or v<0 for v in marker)
            or marker != (machine.board.timers.elapsed_ticks,machine.board.timers.epochs,machine.instruction_entries)):
        raise ValueError('Invalid replacement-only OT756 SIM clock-origin marker')
    transport=_card_transport_live_state(machine,clock_origin=True)
    transport.last_ticks,transport.last_epoch,transport.last_entry=marker
    delattr(machine,_SIM_MARKER)


_NOR_LANE_CLASS = 'ot756.nor_byte_tail.NorByteTail'
_NOR_LANE_PATH = [['attr','nor_byte_tail']]
_NOR_LANE_FIELDS = frozenset(('machine','calls','history'))


def _nor_lane_saved_schema(machine, manifest, *, old):
    """Validate isolated retired lane receipts before any memory adoption."""
    from .nor_byte_tail import NorByteTail
    nodes = manifest['graph']['nodes']
    def ref(value):
        if (type(value) is not dict or set(value) != {'ref'} or type(value['ref']) is not int
                or not 0 <= value['ref'] < len(nodes)):
            raise ValueError('Invalid OT756 NOR byte-lane attachment reference')
        return value['ref']
    root = ref(manifest['graph']['root'])
    def obj(index, cls, path):
        node = nodes[index]
        if (set(node) != {'kind','cls','path','attrs'} or node['kind'] != 'object'
                or node['cls'] != cls or node['path'] != path or type(node['attrs']) is not dict
                or sum(n.get('cls') == cls for n in nodes) != 1
                or sum(n.get('path') == path for n in nodes) != 1):
            raise ValueError('Foreign or aliased OT756 NOR byte-lane object')
        return node['attrs']
    saved_machine = obj(root, 'ot756.machine.OT756Machine', [])
    index = ref(saved_machine.get('nor_byte_tail'))
    attrs = obj(index, _NOR_LANE_CLASS, _NOR_LANE_PATH)
    if set(attrs) != _NOR_LANE_FIELDS or ref(attrs.get('machine')) != root:
        raise ValueError('OT756 NOR byte-lane schema or machine attachment mismatch')
    calls = attrs['calls']
    if type(calls) is not int or calls < 0:
        raise ValueError('Invalid OT756 NOR byte-lane saved count')
    reference_counts = None
    def uses(target):
        nonlocal reference_counts
        if reference_counts is None:
            reference_counts = _encoded_reference_counts(nodes)
        return reference_counts[target]
    if uses(index) != 1:
        raise ValueError('Aliased OT756 NOR byte-lane component')
    history_index = ref(attrs['history'])
    history_node = nodes[history_index]
    history_path = _NOR_LANE_PATH + [['attr','history']]
    if (set(history_node) != {'kind','path','items','maxlen'}
            or history_node['kind'] != 'deque' or history_node['path'] != history_path
            or type(history_node['maxlen']) is not int or history_node['maxlen'] != 32
            or type(history_node['items']) is not list
            or len(history_node['items']) != min(calls,32) or uses(history_index) != 1):
        raise ValueError('Invalid dedicated OT756 NOR byte-lane history')
    visited = {history_index}
    history = []
    for position, value in enumerate(history_node['items']):
        row_index = ref(value); row = nodes[row_index]
        if (row_index in visited or uses(row_index) != 1
                or set(row) != {'kind','path','items'} or row['kind'] != 'dict'
                or row['path'] != history_path + [['index',position]]
                or type(row['items']) is not list):
            raise ValueError('Foreign or aliased OT756 NOR byte-lane record')
        visited.add(row_index); decoded = {}
        for pair in row['items']:
            if (type(pair) is not list or len(pair) != 2 or type(pair[0]) is not str
                    or pair[0] in decoded or pair[1] is not None and type(pair[1]) not in (int,str)):
                raise ValueError('Non-scalar OT756 NOR byte-lane record')
            decoded[pair[0]] = pair[1]
        history.append(decoded)
    owned = {i for i,node in enumerate(nodes) if node.get('cls') == _NOR_LANE_CLASS
             or node.get('path', [])[:1] == _NOR_LANE_PATH}
    if owned != {index,*visited}:
        raise ValueError('Hidden unattached OT756 NOR byte-lane data')
    temporary = NorByteTail.__new__(NorByteTail)
    vars(temporary).update(machine=machine, firmware=None, calls=calls, history=deque(history,maxlen=32))
    # Both validators inspect retired scalar receipts only. The old grammar
    # rejects new rows even if a forged archive substitutes an old family name.
    if old:temporary._legacy_validate_state()
    else:temporary.validate_state()


_SOURCE0_LEGACY_HANDLER_FIELDS = frozenset(('tcb','stack_kind','stack_base','stack_size',
    'interrupted_sp','interrupted_frame','frame','first_ticks','first_epoch','frame_count',
    'frame_number','power_before','flag_before'))
_SOURCE0_LEGACY_HISTORY_FIELDS = frozenset(('kind','deadline_generation','generation','tcb',
    'frame_count','frame_number','first_ticks','first_epoch','retired_ticks','retired_epoch',
    'status_first','status_final'))


def _source0_saved_geometry(manifest, *, old):
    """Old policy labels cannot admit the newer nested-handler provenance."""
    if not old:return
    nodes=manifest['graph']['nodes']
    def ref(value):
        if (type(value) is not dict or set(value)!={'ref'} or type(value['ref']) is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 historical IRQ geometry reference')
        return value['ref']
    def obj(value, cls, path):
        n=nodes[ref(value)]
        if (set(n)!={'kind','cls','path','attrs'} or n['kind']!='object' or n['cls']!=cls
                or n['path']!=path or type(n['attrs']) is not dict
                or sum(x.get('cls')==cls for x in nodes)!=1):
            raise ValueError('Invalid OT756 historical IRQ geometry attachment')
        return n['attrs']
    def dictionary(value):
        n=nodes[ref(value)]
        if n.get('kind')!='dict' or type(n.get('items')) is not list:
            raise ValueError('Invalid OT756 historical IRQ geometry dictionary')
        result={}
        for pair in n['items']:
            if (type(pair) is not list or len(pair)!=2 or type(pair[0]) is not str
                    or pair[0] in result):
                raise ValueError('Invalid OT756 historical IRQ geometry keys')
            result[pair[0]]=pair[1]
        return result
    machine=obj(manifest['graph']['root'],'ot756.machine.OT756Machine',[])
    board=obj(machine.get('board'),'ot756.board.Board',[['attr','board']])
    path=[['attr','board'],['attr','source0_timer']]
    source=obj(board.get('source0_timer'),'ot756.source0_timer.Source0TimerIRQ',path)
    if source.get('handler') is not None and set(dictionary(source['handler']))!=_SOURCE0_LEGACY_HANDLER_FIELDS:
        raise ValueError('Historical Source0 identity contains nonlegacy handler geometry')
    history=nodes[ref(source.get('history'))]
    if history.get('kind')!='deque' or type(history.get('items')) is not list:
        raise ValueError('Invalid historical Source0 history storage')
    for item in history['items']:
        if set(dictionary(item))!=_SOURCE0_LEGACY_HISTORY_FIELDS:
            raise ValueError('Historical Source0 identity contains nonlegacy history geometry')
    if source.get('receipt') is not None:
        receipt=dictionary(source['receipt']);pc=receipt.get('pc');sp=receipt.get('sp')
        fixed={0x16BD8:0x3C2E8,0x16BEE:0x3C2E8,0x16C48:0x3C2C8,0x16DE2:0x3C2C8,
               0x03B7248C:0x3C2A0,0x03B7248E:0x3C2A0,0x03B72494:0x3C2A0}
        if (type(pc) is not int or type(sp) is not int
                or pc in fixed and sp!=fixed[pc]
                or pc not in fixed and (pc not in (0x03B72062,0x03B72064)
                    or (receipt.get('lr'),sp) not in ((0x03B78523,0x3C2D8),(0x03B7885F,0x3C2C0)))):
            raise ValueError('Historical Source0 identity contains noncanonical input geometry')
    deadline_path=[['attr','board'],['attr','deadline_timer']]
    obj(board.get('deadline_timer'),'ot756.deadline_timer.DeadlineTimerCounter18',deadline_path)
    for index,node in enumerate(nodes):
        if node.get('kind')=='dict' and node.get('path',[])[:2]==deadline_path:
            values=dictionary({'ref':index})
            if (set(values)&{'handler_sp','irq_depth'} or 'sp' in values
                    and (type(values['sp']) is not int or values['sp'] not in (0x3C2C8,0x3C2B0))):
                raise ValueError('Historical Deadline identity contains nested collector geometry')


_WINDOW_CLASS = 'ot756.window_config.WindowConfig'
_WINDOW_PATH = [['attr','board'],['attr','window_config']]
_WINDOW_FIELDS = frozenset(('machine','configuration'))
_WINDOW_OLD_FIELDS = _WINDOW_FIELDS | frozenset(('phase','step','pending','owner',
    'control_token','retired_control_sp','retired_range_sp'))


def _window_legacy_values(machine, values):
    """Validate retired scalar metadata without reopening captured RAM frames."""
    from .window_config import WindowConfig
    if set(values) != _WINDOW_OLD_FIELDS - {'machine'}:
        raise ValueError('Invalid OT756 legacy address-field attributes')
    for field in ('retired_control_sp','retired_range_sp'):
        if values[field] is not None and type(values[field]) is not int:
            raise ValueError('Invalid OT756 legacy address-field stack scalar')
    owner = values['owner']
    if owner is not None and (type(owner) is not dict or type(owner.get('sp')) is not int):
        raise ValueError('Invalid OT756 legacy address-field owner scalar')
    temporary = WindowConfig.__new__(WindowConfig)
    vars(temporary).update(values, machine=machine, firmware=None)
    temporary._legacy_shape()


def _window_saved_schema(machine, manifest, blobs, *, old):
    """Reject foreign/aliased or mixed window schemas before memory adoption."""
    from .window_config import REGISTERS, ENABLE, WindowConfig
    nodes = manifest['graph']['nodes']
    def ref(value):
        if (type(value) is not dict or set(value) != {'ref'} or type(value['ref']) is not int
                or not 0 <= value['ref'] < len(nodes)):
            raise ValueError('Invalid OT756 address-field attachment reference')
        return value['ref']
    root = ref(manifest['graph']['root'])
    def obj(index, cls, path):
        n = nodes[index]
        if (set(n) != {'kind','cls','path','attrs'} or n['kind'] != 'object'
                or n['cls'] != cls or n['path'] != path or type(n['attrs']) is not dict
                or sum(x.get('cls') == cls for x in nodes) != 1
                or sum(x.get('path') == path for x in nodes) != 1):
            raise ValueError('Foreign or aliased OT756 address-field object')
        return n['attrs']
    saved_machine = obj(root, 'ot756.machine.OT756Machine', [])
    board_index = ref(saved_machine.get('board'))
    board = obj(board_index, 'ot756.board.Board', [['attr','board']])
    index = ref(board.get('window_config'))
    values = obj(index, _WINDOW_CLASS, _WINDOW_PATH)
    if (ref(board.get('machine')) != root or ref(values.get('machine')) != root
            or set(values) != (_WINDOW_OLD_FIELDS if old else _WINDOW_FIELDS)):
        raise ValueError('OT756 address-field schema or machine attachment mismatch')
    if any('_legacy_window_restore' in n.get('attrs', {})
           or ['attr','_legacy_window_restore'] in n.get('path', []) for n in nodes):
        raise ValueError('Archive cannot contain an address-field migration marker')
    def count(value, target):
        if type(value) is dict:
            if set(value) == {'ref'}:
                return int(type(value['ref']) is int and value['ref'] == target)
            return sum(count(v, target) for v in value.values())
        if type(value) is list:return sum(count(v, target) for v in value)
        return 0
    def uses(target):
        return sum(count(n.get('attrs', n.get('items')), target) for n in nodes)
    if uses(index) != 1:
        raise ValueError('Aliased OT756 address-field attachment')
    visited = set()
    def data(value, depth=0):
        if value is None or type(value) in (int, bool, str):return value
        if type(value) is not dict or depth > 3:
            raise ValueError('Nonprimitive OT756 address-field saved data')
        if set(value) == {'blob','mutable'}:
            name = value['blob']
            if (type(name) is not str or value['mutable'] is not False
                    or type(blobs.get(name)) is not bytes or len(blobs[name]) not in (0x10,0x50)):
                raise ValueError('Invalid OT756 address-field captured bytes')
            return blobs[name]
        target = ref(value); n = nodes[target]
        if (target in visited or uses(target) != 1 or n.get('path', [])[:2] != _WINDOW_PATH
                or set(n) != {'kind','path','items'} or n['kind'] != 'dict'
                or type(n['items']) is not list or len(n['items']) > 18):
            raise ValueError('Foreign, aliased or cyclic OT756 address-field data')
        visited.add(target); result = {}
        for pair in n['items']:
            if (type(pair) is not list or len(pair) != 2 or type(pair[0]) not in (int,str)
                    or pair[0] in result):
                raise ValueError('Invalid OT756 address-field dictionary')
            result[pair[0]] = data(pair[1], depth+1)
        return result
    config_node = nodes[ref(values['configuration'])]
    if config_node.get('path') != _WINDOW_PATH + [['attr','configuration']]:
        raise ValueError('Invalid OT756 dedicated address-field backing')
    decoded = {key:data(value) for key,value in values.items() if key != 'machine'}
    owned = {i for i,n in enumerate(nodes) if n.get('cls') == _WINDOW_CLASS
             or n.get('path', [])[:2] == _WINDOW_PATH}
    if owned != {index, *visited}:
        raise ValueError('Hidden unattached OT756 address-field data')
    config = decoded['configuration']
    if (type(config) is not dict or ENABLE not in config
            or any(type(a) is not int or a not in REGISTERS or type(v) is not int
                   or not 0 <= v <= 0xFFFF for a,v in config.items())):
        raise ValueError('Invalid OT756 address-field stored halfwords')
    if old:
        _window_legacy_values(machine, decoded)
        box = machine.board.window_config
        if (type(box) is not WindowConfig or box.machine is not machine
                or set(vars(box)) != {'machine','firmware','configuration'}
                or box.configuration != {ENABLE:0}):
            raise ValueError('Legacy address fields require a pristine replacement')
        # The shared hydrator admits constructor fields only. These validated
        # replacement-local attributes authorize the exact old data fields;
        # after_load removes them before any current device validator runs.
        vars(box).update((key, decoded[key]) for key in _WINDOW_OLD_FIELDS - _WINDOW_FIELDS)
        machine._legacy_window_restore = True


def _complete_legacy_window_restore(machine):
    marker = getattr(machine, '_legacy_window_restore', False)
    if marker is False:return
    if marker is not True:
        raise ValueError('Invalid OT756 address-field migration marker')
    from .window_config import WindowConfig
    box = machine.board.window_config
    if (type(box) is not WindowConfig or box.machine is not machine
            or set(vars(box)) != _WINDOW_OLD_FIELDS | {'firmware'}):
        raise ValueError('Invalid hydrated legacy address-field attachment')
    _window_legacy_values(machine, {k:v for k,v in vars(box).items() if k not in ('machine','firmware')})
    for field in _WINDOW_OLD_FIELDS - _WINDOW_FIELDS:delattr(box, field)
    box.firmware = None
    del machine._legacy_window_restore


_GIF_CLASS='ot756.rom_gif.GifLibrary'
_GIF_FIELDS=frozenset(('machine','calls','bytes_read','sessions','active','history'))
_GIF_PATH=[['attr','gif_library']]


def _gif_live_state(machine,*,pristine=False):
    from .rom_gif import GifLibrary
    box=getattr(machine,'gif_library',None)
    if (type(box) is not GifLibrary or box.machine is not machine
            or set(vars(box))!=_GIF_FIELDS):
        raise ValueError('OT756 GIF library ownership or fields mismatch')
    if box.active is not None:
        raise ValueError('OT756 cannot save/restore an active GIF native continuation')
    if pristine:
        if (type(box.calls) is not int or box.calls!=0
                or type(box.bytes_read) is not int or box.bytes_read!=0
                or type(box.sessions) is not dict or box.sessions
                or type(box.history) is not deque or box.history.maxlen!=32 or box.history):
            raise ValueError('Legacy OT756 state requires a pristine replacement GIF library')
    else:box.validate_state()


def _gif_saved_schema(machine,manifest,*,old):
    """No hidden component or executable/context data enters before hydration."""
    graph=manifest['graph'];nodes=graph['nodes']
    def ref(value):
        if (type(value) is not dict or set(value)!={'ref'} or type(value['ref']) is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 GIF attachment reference')
        return value['ref']
    root=ref(graph['root']);node=nodes[root]
    if (node.get('kind')!='object' or node.get('cls')!='ot756.machine.OT756Machine'
            or node.get('path')!=[] or type(node.get('attrs')) is not dict):
        raise ValueError('Invalid OT756 GIF machine attachment')
    attrs=node['attrs']
    pending=attrs.get('pending')
    if pending is not None:
        pending=_transport_graph_value(nodes,pending)
        if type(pending) not in (tuple,list) or not pending or pending[0]=='rom_gif':
            raise ValueError('OT756 archive contains unfinished host GIF work')
    owned=[i for i,n in enumerate(nodes) if n.get('cls')==_GIF_CLASS
           or type(n.get('path')) is list and n['path'][:1]==_GIF_PATH]
    if old:
        if ('gif_library' in attrs or owned or attrs.get('pending') is not None
                or attrs.get('device_transaction') is not None):
            raise ValueError('Pre-GIF OT756 state contains a GIF component or unfinished host work')
        _gif_live_state(machine,pristine=True)
        return
    index=ref(attrs.get('gif_library'));box=nodes[index]
    if (set(box)!={'kind','cls','path','attrs'} or box['kind']!='object'
            or box['cls']!=_GIF_CLASS or box['path']!=_GIF_PATH
            or type(box['attrs']) is not dict or set(box['attrs'])!=_GIF_FIELDS
            or sum(n.get('cls')==_GIF_CLASS for n in nodes)!=1
            or sum(n.get('path')==_GIF_PATH for n in nodes)!=1):
        raise ValueError('OT756 current GIF library schema must be explicit and unique')
    values=box['attrs']
    if (ref(values['machine'])!=root or values['active'] is not None
            or any(type(values[k]) is not int or values[k]<0 for k in ('calls','bytes_read'))):
        raise ValueError('Invalid OT756 GIF scalar state or unfinished native continuation')
    reference_counts = None
    def uses(target):
        nonlocal reference_counts
        if reference_counts is None:
            reference_counts = _encoded_reference_counts(nodes)
        return reference_counts[target]
    if uses(index)!=1:raise ValueError('Aliased OT756 GIF component attachment')
    visited=set()
    def data(value):
        if value is None or type(value) in (bool,int,str):return
        if type(value) is not dict:raise ValueError('Nonprimitive OT756 GIF saved data')
        if set(value)=={'blob','mutable'}:
            if (type(value['blob']) is not str or not value['blob'].startswith('blobs/')
                    or value['mutable'] is not False):
                raise ValueError('Invalid OT756 GIF byte payload')
            return
        target=ref(value);n=nodes[target]
        if target in visited or n.get('path',[])[:1]!=_GIF_PATH or uses(target)!=1:
            raise ValueError('Foreign, aliased or cyclic OT756 GIF data')
        visited.add(target)
        kind=n.get('kind')
        expected={'kind','path','items'}|({'maxlen'} if kind=='deque' else set())
        if set(n)!=expected or kind not in ('dict','list','tuple','deque') or type(n['items']) is not list:
            raise ValueError('Invalid OT756 GIF data container')
        if kind=='dict':
            for pair in n['items']:
                if type(pair) is not list or len(pair)!=2:raise ValueError('Invalid OT756 GIF dictionary')
                data(pair[0]);data(pair[1])
        else:
            for item in n['items']:data(item)
    for field,kind in (('sessions','dict'),('history','deque')):
        target=ref(values[field]);n=nodes[target]
        if (n.get('kind')!=kind or n.get('path')!=_GIF_PATH+[['attr',field]]
                or kind=='deque' and n.get('maxlen')!=32):
            raise ValueError('Invalid OT756 GIF dedicated sessions/history storage')
        data(values[field])
    if set(owned)!={index,*visited}:
        raise ValueError('OT756 GIF state contains hidden unattached data')


_JPEG_CLASS='ot756.rom_jpeg.JpegLibrary'
_JPEG_FIELDS=frozenset(('machine','calls','bytes_read','sessions','active','history'))
_JPEG_PATH=[['attr','jpeg_library']]


def _jpeg_live_state(machine,*,pristine=False):
    from .rom_jpeg import JpegLibrary
    box=getattr(machine,'jpeg_library',None)
    if (type(box) is not JpegLibrary or box.machine is not machine
            or set(vars(box))!=_JPEG_FIELDS):
        raise ValueError('OT756 JPEG library ownership or fields mismatch')
    if box.active is not None:
        raise ValueError('OT756 cannot save/restore an active JPEG native continuation')
    if pristine:
        if (type(box.calls) is not int or box.calls!=0
                or type(box.bytes_read) is not int or box.bytes_read!=0
                or type(box.sessions) is not dict or box.sessions
                or type(box.history) is not deque or box.history.maxlen!=32 or box.history):
            raise ValueError('Legacy OT756 state requires a pristine replacement JPEG library')
    else:box.validate_state()


def _jpeg_saved_schema(machine,manifest,*,old,legacy_v1=False,legacy_catalog=False):
    """No hidden component or executable/context data enters before hydration."""
    graph=manifest['graph'];nodes=graph['nodes']
    def ref(value):
        if (type(value) is not dict or set(value)!={'ref'} or type(value['ref']) is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 JPEG attachment reference')
        return value['ref']
    root=ref(graph['root']);node=nodes[root]
    if (node.get('kind')!='object' or node.get('cls')!='ot756.machine.OT756Machine'
            or node.get('path')!=[] or type(node.get('attrs')) is not dict):
        raise ValueError('Invalid OT756 JPEG machine attachment')
    attrs=node['attrs']
    pending=attrs.get('pending')
    if pending is not None:
        pending=_transport_graph_value(nodes,pending)
        if type(pending) not in (tuple,list) or not pending or pending[0]=='rom_jpeg':
            raise ValueError('OT756 archive contains unfinished host JPEG work')
    owned=[i for i,n in enumerate(nodes) if n.get('cls')==_JPEG_CLASS
           or type(n.get('path')) is list and n['path'][:1]==_JPEG_PATH]
    if old:
        if ('jpeg_library' in attrs or owned or attrs.get('pending') is not None
                or attrs.get('device_transaction') is not None):
            raise ValueError('Pre-JPEG OT756 state contains a JPEG component or unfinished host work')
        _jpeg_live_state(machine,pristine=True)
        return
    index=ref(attrs.get('jpeg_library'));box=nodes[index]
    if (set(box)!={'kind','cls','path','attrs'} or box['kind']!='object'
            or box['cls']!=_JPEG_CLASS or box['path']!=_JPEG_PATH
            or type(box['attrs']) is not dict or set(box['attrs'])!=_JPEG_FIELDS
            or sum(n.get('cls')==_JPEG_CLASS for n in nodes)!=1
            or sum(n.get('path')==_JPEG_PATH for n in nodes)!=1):
        raise ValueError('OT756 current JPEG library schema must be explicit and unique')
    values=box['attrs']
    if (ref(values['machine'])!=root or values['active'] is not None
            or any(type(values[k]) is not int or values[k]<0 for k in ('calls','bytes_read'))):
        raise ValueError('Invalid OT756 JPEG scalar state or unfinished native continuation')
    reference_counts = None
    def uses(target):
        nonlocal reference_counts
        if reference_counts is None:
            reference_counts = _encoded_reference_counts(nodes)
        return reference_counts[target]
    if uses(index)!=1:raise ValueError('Aliased OT756 JPEG component attachment')
    visited=set()
    def data(value):
        if value is None or type(value) in (bool,int,str):return
        if type(value) is not dict:raise ValueError('Nonprimitive OT756 JPEG saved data')
        if set(value)=={'blob','mutable'}:
            if (type(value['blob']) is not str or not value['blob'].startswith('blobs/')
                    or value['mutable'] is not False):
                raise ValueError('Invalid OT756 JPEG byte payload')
            return
        target=ref(value);n=nodes[target]
        if target in visited or n.get('path',[])[:1]!=_JPEG_PATH or uses(target)!=1:
            raise ValueError('Foreign, aliased or cyclic OT756 JPEG data')
        visited.add(target)
        kind=n.get('kind')
        expected={'kind','path','items'}|({'maxlen'} if kind=='deque' else set())
        if set(n)!=expected or kind not in ('dict','list','tuple','deque') or type(n['items']) is not list:
            raise ValueError('Invalid OT756 JPEG data container')
        if kind=='dict':
            for pair in n['items']:
                if type(pair) is not list or len(pair)!=2:raise ValueError('Invalid OT756 JPEG dictionary')
                data(pair[0]);data(pair[1])
        else:
            for item in n['items']:data(item)
    for field,kind in (('sessions','dict'),('history','deque')):
        target=ref(values[field]);n=nodes[target]
        if (n.get('kind')!=kind or n.get('path')!=_JPEG_PATH+[['attr',field]]
                or kind=='deque' and n.get('maxlen')!=32):
            raise ValueError('Invalid OT756 JPEG dedicated sessions/history storage')
        data(values[field])
    if set(owned)!={index,*visited}:
        raise ValueError('OT756 JPEG state contains hidden unattached data')
    if legacy_catalog:
        # A historical catalog identity cannot smuggle in a new external
        # source. Check encoded session records before blob hydration.
        sessions=nodes[ref(values['sessions'])]
        for _,value in sessions['items']:
            session=nodes[ref(value)]
            if session.get('kind')!='dict':
                raise ValueError('Invalid catalog-only JPEG session')
            for key,value in session['items']:
                if key=='resolution'and value is not None and type(value)is not int:
                    raise ValueError('Catalog-only JPEG identity contains an external source')
    if legacy_v1:
        history=_transport_graph_value(nodes,values['history'])
        if any(type(row)is dict and row.get('operation')=='abort'for row in history):
            raise ValueError('OT756 v1 JPEG identity contains v2 abort provenance')


def _mailbox_saved_schema(manifest,*,legacy,pre_rx=False,pre_transport=False,pre_queued_ack=False):
    """Check old missing fields before remap; full runtime validators follow."""
    graph=manifest.get('graph')
    if (type(graph) is not dict or set(graph)!={'root','nodes'} or type(graph['nodes']) is not list
            or any(type(n) is not dict for n in graph['nodes'])):
        raise ValueError('Invalid OT756 mailbox state graph')
    nodes=graph['nodes']
    def ref(value):
        if (type(value) is not dict or set(value)!={'ref'} or type(value['ref']) is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid OT756 mailbox attachment reference')
        return value['ref']
    def obj(index,cls,path):
        n=nodes[index]
        if (set(n)!={'kind','cls','path','attrs'} or n['kind']!='object' or n['cls']!=cls
                or n['path']!=path or type(n['attrs']) is not dict
                or sum(x.get('cls')==cls for x in nodes)!=1
                or sum(x.get('path')==path for x in nodes)!=1):
            raise ValueError('OT756 mailbox state has foreign or aliased object ownership')
        return n['attrs']
    def references(value,index):
        if type(value) is dict:
            if set(value)=={'ref'}:return int(type(value['ref']) is int and value['ref']==index)
            return sum(references(v,index) for v in value.values())
        if type(value) is list:return sum(references(v,index) for v in value)
        return 0
    root=ref(graph['root']);machine=obj(root,'ot756.machine.OT756Machine',[])
    board=obj(ref(machine.get('board')),'ot756.board.Board',[['attr','board']])
    if ref(board.get('machine'))!=root:raise ValueError('OT756 saved Board has a foreign machine')
    if any(key in machine for key in ('_legacy_dsp_restore','_legacy_queued_ack_restore')):
        raise ValueError('Archive cannot contain a host mailbox migration marker')
    dsp_path=[['attr','board'],['attr','dsp_mailbox']]
    s0_path=[['attr','board'],['attr','source0_timer']]
    dsp=obj(ref(board.get('dsp_mailbox')),'ot756.dsp_mailbox.DspMailbox',dsp_path)
    source=obj(ref(board.get('source0_timer')),'ot756.source0_timer.Source0TimerIRQ',s0_path)
    dsp_fields=_DSP_OLD_FIELDS if legacy else _DSP_OLD_FIELDS|_DSP_ADDED_FIELDS
    source_fields=_SOURCE0_OLD_FIELDS if legacy else _SOURCE0_OLD_FIELDS|_SOURCE0_ADDED_FIELDS
    if not legacy and not pre_rx:
        dsp_fields=dsp_fields|_DSP_RX_FIELDS
        source_fields=source_fields|_SOURCE0_RX_FIELDS
    if not (legacy or pre_rx or pre_transport):dsp_fields=dsp_fields|_DSP_TRANSPORT_FIELDS
    if not pre_queued_ack:source_fields=source_fields|{_SOURCE0_QUEUED_ACK_FIELD}
    if (set(dsp)!=dsp_fields or set(source)!=source_fields
            or ref(dsp.get('machine'))!=root or ref(source.get('machine'))!=root):
        raise ValueError('OT756 mailbox policy and serialized component fields disagree')
    # New identities must never fill an omitted RX attribute from defaults.
    # Old identities must not hide serialized RX containers as orphan nodes.
    for path,fields in ((dsp_path,_DSP_RX_FIELDS),(s0_path,_SOURCE0_RX_FIELDS)):
        if legacy or pre_rx:
            if any(type(n.get('path')) is list and len(n['path'])>len(path)
                   and n['path'][:len(path)]==path
                   and n['path'][len(path)] in [['attr',field] for field in fields]
                   for n in nodes):
                raise ValueError('Pre-RX OT756 graph contains hidden RX data')
    if not legacy:
        if pre_rx:
            if machine.get('pending') is not None or machine.get('device_transaction') is not None:
                raise ValueError('Pre-RX compatibility requires a completed core/bus boundary')
        else:
            index=ref(dsp['rx_history']);n=nodes[index]
            expected_path=dsp_path+[['attr','rx_history']]
            if (set(n)!={'kind','path','items','maxlen'} or n['kind']!='deque'
                    or n['path']!=expected_path or type(n['maxlen']) is not int or n['maxlen']!=32
                    or type(n['items']) is not list
                    or sum(x.get('path')==expected_path for x in nodes)!=1
                    or sum(references(x.get('attrs',x.get('items')),index) for x in nodes)!=1):
                raise ValueError('Current OT756 RX history must be explicit, dedicated and correctly typed')
        return
    if (machine.get('pending') is not None or machine.get('device_transaction') is not None
            or dsp['phase']!='idle' or any(dsp[k] is not None for k in ('owner','header','control','receipt'))
            or any(type(dsp[k]) is not int or dsp[k]!=0 for k in ('read_cursor','sequence','published'))
            or source['phase']!='idle'
            or any(source[k] is not None for k in ('kind','event','handler','inputs','ack','counter_program'))):
        raise ValueError('Legacy OT756 mailbox compatibility requires inactive DSP and source0')
    for field,kind in (('staged','dict'),('history','deque')):
        index=ref(dsp[field]);node=nodes[index]
        expected=dict(kind=kind,path=dsp_path+[['attr',field]],items=[])
        if kind=='deque':expected['maxlen']=32
        if (node!=expected or any(type(v) is not int for v in ([node['maxlen']] if kind=='deque' else []))
                or sum(references(n.get('attrs',n.get('items')),index) for n in nodes)!=1):
            raise ValueError('Legacy OT756 DSP containers must be dedicated, empty and correctly typed')
    # Preserve the old timer counters, receipt and history verbatim. Their
    # ordinary validators prove queued/deadline chronology after hydration.
    # Constructor-owned ready_history and all eight new idle fields are
    # retained only because the exact legacy schema excludes all of them.


def _mailbox_pristine_rx_defaults(machine):
    """Old omitted attributes retain only independent constructor-zero state."""
    from .dsp_mailbox import DspMailbox
    from .source0_timer import Source0TimerIRQ
    box=machine.board.dsp_mailbox;source=machine.board.source0_timer
    if (type(box) is not DspMailbox or box.machine is not machine
            or type(source) is not Source0TimerIRQ or source.machine is not machine
            or set(vars(box))!=_DSP_OLD_FIELDS|_DSP_ADDED_FIELDS|_DSP_RX_FIELDS|_DSP_TRANSPORT_FIELDS
            or set(vars(source))!=_SOURCE0_OLD_FIELDS|_SOURCE0_ADDED_FIELDS|_SOURCE0_RX_FIELDS|{'firmware',_SOURCE0_QUEUED_ACK_FIELD}
            or any(type(getattr(box,k)) is not int or getattr(box,k)!=0
                   for k in ('rx_generation','rx_serviced','rx_cursor'))
            or type(box.rx_phase) is not str or box.rx_phase!='idle'
            or any(getattr(box,k) is not None for k in ('rx_trigger','rx_event','rx_owner','rx_receipt'))
            or type(box.rx_history) is not deque or box.rx_history.maxlen!=32 or box.rx_history
            or box.rx_history is box.history or box.rx_history is box.ready_history
            or any(type(getattr(source,k)) is not int or getattr(source,k)!=0 for k in _SOURCE0_RX_FIELDS)):
        raise ValueError('Pre-RX OT756 compatibility requires pristine constructor RX state')



def _transport_graph_value(nodes,value,active=()):
    """Decode only bounded scalar containers, never graph objects or blobs."""
    if type(value) in (str,int,bool,type(None)):return value
    if (type(value) is not dict or set(value)!={'ref'} or type(value['ref']) is not int
            or not 0<=value['ref']<len(nodes) or value['ref'] in active or len(active)>8):
        raise ValueError('Invalid OT756 mailbox scalar container reference')
    index=value['ref'];node=nodes[index];kind=node.get('kind');items=node.get('items')
    if type(items) is not list or len(items)>256 or kind not in ('dict','deque','tuple'):
        raise ValueError('Invalid OT756 mailbox scalar container')
    active=(*active,index)
    if kind=='dict':
        result={}
        for pair in items:
            if type(pair) is not list or len(pair)!=2 or type(pair[0]) not in (str,int):
                raise ValueError('Invalid OT756 mailbox scalar dictionary key')
            if pair[0] in result:raise ValueError('Duplicate OT756 mailbox scalar key')
            result[pair[0]]=_transport_graph_value(nodes,pair[1],active)
        return result
    result=[_transport_graph_value(nodes,item,active) for item in items]
    return tuple(result) if kind=='tuple' else result


def _legacy_mailbox_values(dsp,source):
    """Replay only a closed old transport; no CPU/RAM/device operation occurs."""
    integer=lambda v,limit=(1<<63)-1:type(v) is int and 0<=v<=limit
    published=dsp.get('published');ready=dsp.get('ready_generation',0)
    history=dsp.get('history');staged=dsp.get('staged')
    ready_history=dsp.get('ready_history',())
    rx=dsp.get('rx_generation',0);rx_phase=dsp.get('rx_phase','idle')
    if (not integer(published,32) or not integer(ready,31)
            or dsp.get('phase') not in ('idle','published') or dsp.get('owner') is not None
            or not integer(dsp.get('ready_serviced',0),31) or dsp.get('ready_serviced',0)!=ready
            or any(dsp.get(k) is not None for k in ('ready_trigger','ready_event','rx_trigger','rx_event','rx_owner'))
            or type(history) not in (list,deque) or len(history)!=published
            or type(staged) is not dict or type(ready_history) not in (list,tuple,deque)
            or len(ready_history)!=ready or (published!=ready+1 if published else ready!=0)
            or any(not integer(dsp.get(k,0),2) for k in ('rx_generation','rx_serviced'))
            or dsp.get('rx_serviced',0)!=rx
            or rx_phase not in ('idle','retired')
            or rx_phase=='idle' and (rx or dsp.get('rx_cursor',0) or dsp.get('rx_receipt') is not None)
            or rx_phase=='retired' and (not 1<=rx<=2 or dsp.get('rx_cursor')!=2 or dsp.get('rx_receipt') is None)
            or type(dsp.get('rx_history',())) not in (list,tuple,deque) or len(dsp.get('rx_history',()))!=rx
            or source.get('phase')!='idle'
            or any(source.get(k) is not None for k in ('event','handler','inputs','ack','kind','counter_program'))
            or any(not integer(source.get(k,0),31) or source.get(k,0)!=ready
                   for k in ('mailbox_generation','mailbox_serviced','mailbox_acknowledged_generation'))
            or any(not integer(source.get(k,0),2) or source.get(k,0)!=rx
                   for k in ('rx_generation','rx_serviced','rx_acknowledged_generation'))):
        raise ValueError('Legacy OT756 mailbox migration requires fully retired independent owners')
    bank=[0]*127;requests=[];previous=None
    keys={'sequence','generation','tcb','frame_number','frame_count','packet','header','control',
          'first_ticks','first_epoch','published_ticks','published_epoch','kind'}
    initial=((0x045D,4,0x03BE,0xB000),(0x012B,0x027C,0xFF06),(0x027C,0xFF06),(0x035E,0x0300,0))
    for index,record in enumerate(history,1):
        if type(record) is not dict or set(record)!=keys:
            raise ValueError('Legacy OT756 publication is not the old scalar grammar')
        packet=record['packet'];before=0 if index==1 else 1 if index==2 else 3 if index==3 else index+1
        if type(packet) is not tuple or any(not integer(v,0xFFFF) for v in packet):
            raise ValueError('Invalid legacy OT756 publication payload type')
        valid=(packet==initial[index-1] if index<=4 else
               type(packet) is tuple and (len(packet)==3 and packet[0]==0x035E
                    or len(packet)==2 and packet[0]==0x0243 and packet[1]>>8 in (0xE0,0xE1)))
        if (type(packet) is not tuple or not 1<=len(packet)<=127
                or any(not integer(v,0xFFFF) for v in packet) or not valid
                or any(not integer(record[k]) for k in keys-{'kind','packet'})
                or record['kind']!=('deadline18' if index==1 else 'mailbox-tx')
                or record['generation']<=0 or index>1 and record['generation']!=index-1
                or record['sequence']!=before+1 or record['header']!=(len(packet)<<8)|before
                or record['control']!=(0x102 if index==2 else 0x101)
                or not 0<record['first_ticks']<=record['published_ticks']
                or not 0<record['first_epoch']<=record['published_epoch']<=record['published_ticks']
                or previous is not None and (record['first_ticks']<previous['published_ticks']
                                            or record['first_epoch']<previous['published_epoch'])):
            raise ValueError('Legacy OT756 publication cannot seed the new bank')
        bank[:len(packet)]=packet
        if index in (2,3):
            requests.append(dict(format='legacy-v3',publication=index,header=record['header'],
                control=record['control'],packet=tuple(v for v in packet),command_index=1 if index==2 else 0,
                published_ticks=record['published_ticks'],published_epoch=record['published_epoch']))
        previous=record
    ready_keys={'generation','trigger_ticks','trigger_epoch','retired_ticks','retired_epoch','publication_sequence'}
    for generation,r in enumerate(ready_history,1):
        keys=ready_keys|({'packet'} if generation>=4 else set())
        publication=history[generation];prior=history[generation-1]
        if (type(r) is not dict or set(r)!=keys or r['generation']!=generation
                or any(not integer(r[k]) for k in ready_keys)
                or r['publication_sequence']!=publication['sequence']
                or not prior['published_ticks']<=r['trigger_ticks']<r['retired_ticks']
                or not prior['published_epoch']<=r['trigger_epoch']<r['retired_epoch']
                or r['retired_ticks']<publication['published_ticks']
                or r['retired_epoch']<publication['published_epoch']
                or generation>=4 and r['packet']!=publication['packet']):
            raise ValueError('Legacy OT756 ready journal disagrees with retired publications')
    if rx>len(requests):raise ValueError('Legacy OT756 RX retirement lacks its known publication')
    if (any(type(k) is not int or not 0<=k<127 or not integer(v,0xFFFF) for k,v in staged.items())
            or set(staged)!=set(range(len(staged)))
            or published and (dsp.get('phase')!='published'
                or tuple(staged[k] for k in range(len(staged)))!=history[-1]['packet']
                or dsp.get('header')!=history[-1]['header'] or dsp.get('control')!=history[-1]['control']
                or dsp.get('sequence')!=history[-1]['sequence'] or dsp.get('read_cursor')!=len(staged))
            or not published and (dsp.get('phase')!='idle' or staged or dsp.get('header') is not None
                or dsp.get('control') is not None or dsp.get('sequence')!=0 or dsp.get('read_cursor')!=0)):
        raise ValueError('Legacy OT756 staged bank disagrees with its last closed publication')
    for index,value in staged.items():bank[index]=value
    return dict(bank=tuple(bank),demand_word=None,demand_pending=None,
                legacy_published=published,legacy_ready=ready,rx_requests=tuple(requests))


def _mailbox_pristine_transport_defaults(machine):
    from .dsp_mailbox import DspMailbox
    box=getattr(getattr(machine,'board',None),'dsp_mailbox',None)
    if (type(box) is not DspMailbox or box.machine is not machine
            or type(box.bank) is not tuple or len(box.bank)!=127
            or any(type(v) is not int or v!=0 for v in box.bank)
            or box.demand_word is not None or box.demand_pending is not None
            or type(box.legacy_published) is not int or box.legacy_published!=0
            or type(box.legacy_ready) is not int or box.legacy_ready!=0
            or type(box.rx_requests) is not tuple or box.rx_requests):
        raise ValueError('Legacy OT756 transport requires pristine replacement-only defaults')


def _mailbox_transport_schema(machine,manifest,*,old):
    nodes=manifest['graph']['nodes']
    dsp=next(n['attrs'] for n in nodes if n.get('cls')=='ot756.dsp_mailbox.DspMailbox')
    source=next(n['attrs'] for n in nodes if n.get('cls')=='ot756.source0_timer.Source0TimerIRQ')
    root=next(n['attrs'] for n in nodes if n.get('cls')=='ot756.machine.OT756Machine')
    path=[['attr','board'],['attr','dsp_mailbox']]
    if old:
        if (root.get('pending') is not None or root.get('device_transaction') is not None
                or any(type(n.get('path')) is list and n['path'][:2]==path and len(n['path'])>2
                       and n['path'][2] in [['attr',field] for field in _DSP_TRANSPORT_FIELDS] for n in nodes)):
            raise ValueError('Legacy OT756 transport has hidden new fields or unfinished host work')
        values=dict(dsp)
        for key in ('staged','history','ready_history','rx_history'):
            if key in values:values[key]=_transport_graph_value(nodes,values[key])
        _legacy_mailbox_values(values,source)
        _mailbox_pristine_transport_defaults(machine)
        return
    values={k:_transport_graph_value(nodes,dsp[k]) for k in _DSP_TRANSPORT_FIELDS}
    if (type(values['bank']) is not tuple or len(values['bank'])!=127
            or any(type(v) is not int or not 0<=v<=0xFFFF for v in values['bank'])
            or values['demand_word'] is not None and (type(values['demand_word']) is not int or not 0<=values['demand_word']<=0xFFFF)
            or values['demand_pending'] is not None and type(values['demand_pending']) is not dict
            or any(type(values[k]) is not int or values[k]<0 for k in ('legacy_published','legacy_ready'))
            or type(values['rx_requests']) is not tuple or len(values['rx_requests'])>2):
        raise ValueError('Invalid OT756 explicit current transport fields')


def _complete_legacy_mailbox_restore(machine):
    marker=getattr(machine,'_legacy_dsp_restore',False)
    if marker is False:return
    if marker is not True:raise ValueError('Invalid OT756 host mailbox migration marker')
    _mailbox_pristine_transport_defaults(machine)
    box=machine.board.dsp_mailbox;source=machine.board.source0_timer
    # Both schema and the replacement's typed values are checked before any
    # derived field is adopted. Old records, CPU, memory and causes are retained.
    values=_legacy_mailbox_values(vars(box),vars(source))
    vars(box).update(values)
    del machine._legacy_dsp_restore

def _legacy_queued_ack_value(source,queued):
    """The exact closed old owner already stores its completed generation."""
    ack=queued.get('acknowledged_generation');generation=source.get('generation')
    serviced=source.get('serviced');writes=queued.get('writes')
    if (source.get('phase')!='idle'
            or any(source.get(k) is not None for k in ('event','handler','inputs','ack','kind','counter_program'))
            or queued.get('pending') is not None or queued.get('due') is not None
            or any(type(v) is not int or v<0 for v in (ack,generation,serviced,writes))
            or not serviced<=ack==generation<=writes or (serviced==0)!=(ack==0)):
        raise ValueError('Legacy queued ACK migration requires closed matching source0/queued owners')
    return ack


def _legacy_queued_latch_value(queued):
    """Old due events already name their exact still-active program."""
    from copy import deepcopy
    from .queued_timer import PROGRAM_KEYS,MAX_LOADED,SLOT_BASE,SLOT_END,SLOT_SIZE
    due,active=queued.get('due'),queued.get('active')
    if due is None:return None
    keys=set(PROGRAM_KEYS)|({'irq_depth'} if type(active)is dict and 'irq_depth'in active else set())
    event_keys={'generation','due_frame','due_ticks','observed_ticks','observed_epoch'}
    if (type(active)is not dict or set(active)!=keys or type(due)is not dict or set(due)!=event_keys
            or any(type(v)is not int or v<0 for v in (*active.values(),*due.values()))
            or type(queued.get('writes'))is not int or type(queued.get('acknowledged_generation'))is not int
            or not 0<=queued['acknowledged_generation']<due['generation']==active['generation']==queued['writes']
            or (due['due_frame'],due['due_ticks'])!=(active['due_frame'],active['due_ticks'])
            or not 0<=active['loaded']<=MAX_LOADED or not 0<=active['prior_delta']<=MAX_LOADED+1
            or active['loaded']!=max(active['prior_delta']-1,0)
            or active['duration_frames']!=active['loaded']+1
            or active['due_frame']!=active['commit_frame']+active['duration_frames']
            or not SLOT_BASE<=active['node']<SLOT_END or (active['node']-SLOT_BASE)%SLOT_SIZE
            or not 0<=active['handle']<=0xFFFF or active['handle']&0xFF!=(active['node']-SLOT_BASE)//SLOT_SIZE
            or not active['commit_epoch']<=due['observed_epoch']<=due['observed_ticks']
            or not active['commit_ticks']<=due['due_ticks']<=due['observed_ticks']):
        raise ValueError('Old queued latch requires its exact due/active program')
    return deepcopy(active)


def _queued_latch_saved_schema(machine,manifest,*,old):
    """Reject missing/new latch authority before saved memory is prepared."""
    nodes=manifest['graph']['nodes'];marker='_legacy_queued_latch_restore'
    if any(marker in n.get('attrs',{}) or ['attr',marker]in n.get('path',[]) for n in nodes):
        raise ValueError('Archive cannot contain a queued latch migration marker')
    rows=[(i,n)for i,n in enumerate(nodes)if n.get('cls')=='ot756.queued_timer.QueuedTimerCounter'
          or n.get('path')==_QUEUED_LATCH_PATH]
    if len(rows)!=1:raise ValueError('Invalid dedicated queued latch attachment')
    index,node=rows[0];attrs=node.get('attrs')
    root=manifest['graph']['root'];board=next(n.get('attrs',{})for n in nodes if n.get('cls')=='ot756.board.Board')
    expected=_QUEUED_TIMER_FIELDS if old else _QUEUED_TIMER_FIELDS|{'counter_event'}
    if (set(node)!={'kind','cls','path','attrs'} or node['kind']!='object'
            or node['cls']!='ot756.queued_timer.QueuedTimerCounter' or node['path']!=_QUEUED_LATCH_PATH
            or type(attrs)is not dict or set(attrs)!=expected
            or attrs['machine']!=root or board.get('machine')!=root or board.get('queued_timer')!={'ref':index}):
        raise ValueError('Queued latch fields or machine owner disagree with saved identity')
    def primitive(field):
        value=attrs.get(field)
        if value is None:return None
        if (type(value)is not dict or set(value)!={'ref'} or type(value['ref'])is not int
                or not 0<=value['ref']<len(nodes)):
            raise ValueError('Invalid queued latch scalar reference')
        n=nodes[value['ref']]
        if (set(n)!={'kind','path','items'} or n['kind']!='dict'
                or n['path']!=_QUEUED_LATCH_PATH+[['attr',field]]
                or type(n['items'])is not list or len(n['items'])>32):
            raise ValueError('Invalid dedicated queued latch scalar storage')
        result={}
        for pair in n['items']:
            if (type(pair)is not list or len(pair)!=2 or type(pair[0])is not str or pair[0]in result
                    or type(pair[1])is not int or pair[1]<0):
                raise ValueError('Nonprimitive or duplicate queued latch scalar')
            result[pair[0]]=pair[1]
        return result
    owned=[i for i,n in enumerate(nodes)if n.get('path',[])[:3]==_QUEUED_LATCH_PATH+[['attr','counter_event']]]
    if old:
        if owned:raise ValueError('Old queued identity contains hidden counter event')
        values=dict(active=primitive('active'),due=primitive('due'),writes=attrs['writes'],
                    acknowledged_generation=attrs['acknowledged_generation'])
        _legacy_queued_latch_value(values)
        if values['due']is not None and attrs['pending']is not None:
            reference=attrs['pending']
            if (type(reference)is not dict or set(reference)!={'ref'} or type(reference['ref'])is not int
                    or not 0<=reference['ref']<len(nodes)):
                raise ValueError('Invalid old queued pending reference')
            pending=nodes[reference['ref']]
            if (pending.get('kind')!='dict' or pending.get('path')!=_QUEUED_LATCH_PATH+[['attr','pending']]
                    or type(pending.get('items'))is not list or len(pending['items'])>32):
                raise ValueError('Invalid old queued pending storage')
            operations=[pair[1]for pair in pending.get('items',[])if type(pair)is list and len(pair)==2 and pair[0]=='operation']
            if operations!=['active-read']:
                raise ValueError('Old queued due identity cannot contain a staged reprogram')
    else:
        event=primitive('counter_event')
        if (event is None)!=(attrs['due']is None):raise ValueError('Queued counter event/due presence differs')
        expected_nodes=[] if event is None else [attrs['counter_event']['ref']]
        if owned!=expected_nodes:raise ValueError('Hidden queued counter event storage')
        if event is not None:
            target=attrs['counter_event']['ref']
            def count(value):
                if type(value)is dict:
                    if set(value)=={'ref'}:return int(value['ref']==target)
                    return sum(count(v)for v in value.values())
                return sum(count(v)for v in value)if type(value)is list else 0
            if sum(count(n.get('attrs',n.get('items')))for n in nodes)!=1:
                raise ValueError('Aliased queued counter event storage')


def _complete_legacy_queued_latch_restore(machine):
    marker=getattr(machine,'_legacy_queued_latch_restore',False)
    if marker is False:return
    from .queued_timer import QueuedTimerCounter
    queued=machine.board.queued_timer
    if (marker is not True or type(queued)is not QueuedTimerCounter or queued.machine is not machine
            or queued.counter_event is not None):
        raise ValueError('Invalid replacement-only queued latch migration')
    queued.counter_event=_legacy_queued_latch_value(vars(queued))
    del machine._legacy_queued_latch_restore


def _queued_ack_saved_schema(machine,manifest,*,old,old_counter_event=False):
    nodes=manifest['graph']['nodes']
    root=next(n['attrs'] for n in nodes if n.get('cls')=='ot756.machine.OT756Machine')
    source=next(n['attrs'] for n in nodes if n.get('cls')=='ot756.source0_timer.Source0TimerIRQ')
    board=next(n['attrs'] for n in nodes if n.get('cls')=='ot756.board.Board')
    reference=board.get('queued_timer')
    if (type(reference) is not dict or set(reference)!={'ref'} or type(reference['ref']) is not int
            or not 0<=reference['ref']<len(nodes)):
        raise ValueError('Invalid OT756 queued counter attachment')
    node=nodes[reference['ref']];path=[['attr','board'],['attr','queued_timer']]
    if (set(node)!={'kind','cls','path','attrs'} or node['kind']!='object'
            or node['cls']!='ot756.queued_timer.QueuedTimerCounter' or node['path']!=path
            or type(node['attrs']) is not dict or set(node['attrs'])!=(_QUEUED_TIMER_FIELDS if old_counter_event else _QUEUED_TIMER_FIELDS|{'counter_event'})
            or sum(n.get('cls')==node['cls'] for n in nodes)!=1
            or sum(n.get('path')==path for n in nodes)!=1
            or type(node['attrs']['machine']) is not dict or set(node['attrs']['machine'])!={'ref'}
            or type(node['attrs']['machine']['ref']) is not int
            or node['attrs']['machine']['ref']!=board['machine']['ref']):
        raise ValueError('OT756 queued counter has a foreign saved schema/owner')
    if old:
        if root.get('device_transaction') is not None:
            raise ValueError('Legacy queued ACK migration cannot own a live bus transaction')
        _legacy_queued_ack_value(source,node['attrs'])
        from .source0_timer import Source0TimerIRQ
        peer=machine.board.source0_timer
        if (type(peer) is not Source0TimerIRQ or peer.machine is not machine
                or type(getattr(peer,_SOURCE0_QUEUED_ACK_FIELD,None)) is not int
                or getattr(peer,_SOURCE0_QUEUED_ACK_FIELD)!=0):
            raise ValueError('Legacy queued ACK requires a pristine replacement-only scalar')
    elif type(source[_SOURCE0_QUEUED_ACK_FIELD]) is not int or source[_SOURCE0_QUEUED_ACK_FIELD]<0:
        raise ValueError('Current queued ACK scalar must be explicit and typed')


def _complete_legacy_queued_ack_restore(machine):
    marker=getattr(machine,'_legacy_queued_ack_restore',False)
    if marker is False:return
    if marker is not True:raise ValueError('Invalid host queued ACK migration marker')
    from .source0_timer import Source0TimerIRQ
    from .queued_timer import QueuedTimerCounter
    source=machine.board.source0_timer;queued=machine.board.queued_timer
    if (type(source) is not Source0TimerIRQ or source.machine is not machine
            or type(queued) is not QueuedTimerCounter or queued.machine is not machine
            or type(getattr(source,_SOURCE0_QUEUED_ACK_FIELD,None)) is not int
            or getattr(source,_SOURCE0_QUEUED_ACK_FIELD)!=0):
        raise ValueError('Invalid replacement-only queued ACK default/attachment')
    value=_legacy_queued_ack_value(vars(source),vars(queued))
    setattr(source,_SOURCE0_QUEUED_ACK_FIELD,value)
    del machine._legacy_queued_ack_restore


def _mailbox_prepare_schema(machine,manifest):
    from hashlib import sha256
    from phoneemu.savestates import _json
    saved=manifest.get('identity',{}).get('configuration_sha256')
    matched = next((c for c in (configuration(machine), *configuration_variants(machine))
                    if saved == sha256(_json(c)).hexdigest()), None)
    if matched is None:raise ValueError('Unrecognized OT756 saved component configuration')
    legacy = all(matched.get(k) == v for k, v in _MAILBOX_OLD_POLICIES.items())
    pre_rx = all(matched.get(k) == v for k, v in _MAILBOX_CURRENT_POLICIES.items())
    # DSP schema is unchanged by the independent source0 ACK policy bump.
    pre_transport=matched.get('dsp_mailbox_policy')!=_MAILBOX_GENERIC_POLICIES['dsp_mailbox_policy']
    # Source0 v7/v8/v9 and queued v3/v4 retain the same stable ACK scalar.
    # The complete saved configuration has already matched an exact identity.
    pre_queued_ack=not (matched.get('queued_timer_policy') in (
            _QUEUED_ACK_CURRENT_POLICIES['queued_timer_policy'],
            _SOURCE1_FAMILY_CURRENT_POLICIES['queued_timer_policy'],_QUEUED_LATCH_CURRENT_POLICY)
        and matched.get('source0_timer_policy') in (_QUEUED_ACK_CURRENT_POLICIES['source0_timer_policy'],
                                                  _SOURCE0_MULTIPLEX_CURRENT_POLICIES['source0_timer_policy'],
                                                  _NESTED_IRQ_CURRENT_POLICIES['source0_timer_policy'],
                                                  _SOURCE0_POWER_CURRENT_POLICY))
    _mailbox_saved_schema(manifest,legacy=legacy,pre_rx=pre_rx,pre_transport=pre_transport,pre_queued_ack=pre_queued_ack)
    _gif_saved_schema(machine,manifest,old='gif_library_policy' not in matched)
    old_counter_event=matched.get('queued_timer_policy')!=_QUEUED_LATCH_CURRENT_POLICY
    _queued_ack_saved_schema(machine,manifest,old=pre_queued_ack,old_counter_event=old_counter_event)
    _mailbox_transport_schema(machine,manifest,old=pre_transport)
    if legacy or pre_rx:
        _mailbox_pristine_rx_defaults(machine)
    old_four = matched.get('card_channel_config_policy') == 'ot756-native-card-channel-stored-bank-v1'
    link = getattr(machine.board, 'external_link', None)
    link_fields = None if link is None else set(vars(link)) - {'firmware'}
    if link_fields is not None and 'camera_policy'not in matched:link_fields.discard('camera')
    _card_saved_schema(manifest, legacy='card_channel_config_policy' not in matched,
                       old_four=old_four, external_link_fields=link_fields,
                       uart='uart_policy' in matched, sound='sound_policy' in matched,
                       card_transport=matched.get('card_channel_transport_policy')==_SIM_POLICIES['card_channel_transport_policy'],
                       source0_sample='source0_sample_policy'in matched)
    if pre_queued_ack:machine._legacy_queued_ack_restore=True
    if old_counter_event:machine._legacy_queued_latch_restore=True
    if pre_transport:machine._legacy_dsp_restore=True
    if old_four:
        from .card_channel_config import CardChannelConfig
        card = machine.board.card_channel_config
        if (type(card) is not CardChannelConfig or card.machine is not machine
                or card.initialized is not False or card.configuration != {} or card._restore_c30c is not False):
            raise ValueError('Legacy card-bank receipt requires a pristine replacement')
        # The archive cannot supply this excluded host-only marker. It remains
        # unsaveable until after_load consumes it following normal Aux validation.
        card._restore_c30c = True


# Missing new constructor data is admitted only for the declared pre-bank
# configuration. Current archives must carry the component explicitly.
_CARD_OLD_BOARD_FIELDS = frozenset(('machine', 'configuration', 'requested_clock_mask',
    'signal_pin_mode', 'transactions', 'interrupts', 'timers', 'free_counter_alarm',
    'frame_clock', 'frame_snapshot', 'log_timestamp', 'error_log_timestamp',
    'property_word', 'deadline_timer', 'queued_timer', 'source0_timer', 'frame_power',
    'serial', 'dsp_mailbox', 'keypad', 'lcd', 'power', 'pwm', 'external_port',
    'channel_config', 'interrupt_setup', 'window_config', 'aux_serial_config',
    'e2_init', 'startup_sample', 'source1_sample'))


def _card_saved_schema(manifest, *, legacy, old_four=False, external_link_fields=None, card_transport=False, uart=False,sound=False,source0_sample=False):
    from .aux_serial_config import AuxSerialConfig, OPERATIONS, PRIMARY_SP, OUTER_SP
    graph = manifest.get('graph')
    if (type(graph) is not dict or set(graph) != {'root', 'nodes'}
            or type(graph['nodes']) is not list or any(type(n) is not dict for n in graph['nodes'])):
        raise ValueError('Invalid OT756 card-channel state graph')
    nodes = graph['nodes']
    def ref(value):
        if (type(value) is not dict or set(value) != {'ref'} or type(value['ref']) is not int
                or not 0 <= value['ref'] < len(nodes)):
            raise ValueError('Invalid OT756 card-channel reference')
        return value['ref']
    def obj(index, cls, path):
        n = nodes[index]
        if (set(n) != {'kind', 'cls', 'path', 'attrs'} or n['kind'] != 'object'
                or n['cls'] != cls or n['path'] != path or type(n['attrs']) is not dict
                or sum(x.get('cls') == cls for x in nodes) != 1
                or sum(x.get('path') == path for x in nodes) != 1):
            raise ValueError('OT756 card-channel object is foreign or aliased')
        return n['attrs']
    def count_refs(value, index):
        if type(value) is dict:
            if set(value) == {'ref'}:return int(type(value['ref']) is int and value['ref'] == index)
            return sum(count_refs(v, index) for v in value.values())
        if type(value) is list:return sum(count_refs(v, index) for v in value)
        return 0
    def dedicated_dict(value, path):
        index = ref(value); n = nodes[index]
        if (set(n) != {'kind', 'path', 'items'} or n['kind'] != 'dict' or n['path'] != path
                or type(n['items']) is not list
                or any(type(pair) is not list or len(pair) != 2 for pair in n['items'])
                or sum(count_refs(x.get('attrs', x.get('items')), index) for x in nodes) != 1):
            raise ValueError('OT756 card-channel configuration has foreign/aliased storage')
        keys = [pair[0] for pair in n['items']]
        if (any(type(k) is not int for k in keys) or len(set(keys)) != len(keys)
                or any(type(v) is not int or not 0 <= v <= 0xFFFF for _, v in n['items'])):
            raise ValueError('Invalid OT756 card-channel stored register types')
        return dict(n['items'])
    root = ref(graph['root']); machine = obj(root, 'ot756.machine.OT756Machine', [])
    board = obj(ref(machine.get('board')), 'ot756.board.Board', [['attr', 'board']])
    expected = _CARD_OLD_BOARD_FIELDS if legacy else _CARD_OLD_BOARD_FIELDS | {'card_channel_config'}
    if card_transport:expected=expected|{'card_channel_transport'}
    if uart:expected=expected|{'uart'}
    if sound:expected=expected|{'sound'}
    if source0_sample:expected=expected|{'source0_sample'}
    link_cls = 'ot756.external_link.ExternalLink'
    link_path = [['attr', 'board'], ['attr', 'external_link']]
    if external_link_fields is not None:
        if legacy or old_four:
            raise ValueError('Available OT756 link requires its current complete state schema')
        expected = expected | {'external_link'}
        link_index = ref(board.get('external_link'))
        link = obj(link_index, link_cls, link_path)
        if (set(link) != external_link_fields or ref(link.get('machine')) != root
                or sum(count_refs(x.get('attrs', x.get('items')), link_index) for x in nodes) != 1):
            raise ValueError('Invalid OT756 external-link state ownership or fields')
    elif any(n.get('cls') == link_cls or type(n.get('path')) is list
             and n['path'][:2] == link_path for n in nodes):
        raise ValueError('Unavailable OT756 state contains an external-link service')
    if set(board) != expected or ref(board.get('machine')) != root:
        raise ValueError('OT756 card-channel policy and Board schema disagree')
    card_cls = 'ot756.card_channel_config.CardChannelConfig'
    card_path = [['attr', 'board'], ['attr', 'card_channel_config']]
    if legacy:
        if (any(n.get('cls') == card_cls or type(n.get('path')) is list and n['path'][:2] == card_path for n in nodes)
                or machine.get('pending') is not None or machine.get('device_transaction') is not None):
            raise ValueError('Pre-bank OT756 state must have no card-channel object or live bus lease')
        aux_path = [['attr', 'board'], ['attr', 'aux_serial_config']]
        aux = obj(ref(board.get('aux_serial_config')), 'ot756.aux_serial_config.AuxSerialConfig', aux_path)
        if (set(aux) != {'machine', 'configuration', 'step', 'owner', 'retired_primary_sp', 'retired_outer_sp'}
                or ref(aux.get('machine')) != root or type(aux['step']) is not int
                or not 0 <= aux['step'] <= len(OPERATIONS)
                or dedicated_dict(aux['configuration'], aux_path + [['attr', 'configuration']])
                    != AuxSerialConfig.expected_configuration(aux['step'])):
            raise ValueError('Pre-bank OT756 state has an invalid auxiliary snapshot schema')
        step = aux['step']
        if step == 0:
            valid = all(aux[k] is None for k in ('owner', 'retired_primary_sp', 'retired_outer_sp'))
        elif step < 26:
            ref(aux['owner'])
            valid = aux['retired_primary_sp'] is None and aux['retired_outer_sp'] is None
        elif step < len(OPERATIONS):
            ref(aux['owner'])
            valid = (type(aux['retired_primary_sp']) is int and aux['retired_primary_sp'] == PRIMARY_SP
                     and aux['retired_outer_sp'] is None)
        else:
            valid = (aux['owner'] is None and type(aux['retired_primary_sp']) is int
                     and aux['retired_primary_sp'] == PRIMARY_SP
                     and type(aux['retired_outer_sp']) is int and aux['retired_outer_sp'] == OUTER_SP)
        if not valid:
            raise ValueError('Pre-bank OT756 auxiliary retirement disagrees with its phase')
        # Active old leases are not promoted into bank ownership. The unchanged
        # AuxSerialConfig validator proves their full live frames after hydration.
        # Hydration leaves only the new constructor's pristine bank attached.
        # No archive bytes, guest memory, CPU, clock or old snapshot are changed.
        return
    index = ref(board['card_channel_config']); card = obj(index, card_cls, card_path)
    if (set(card) != {'machine', 'initialized', 'configuration'} or ref(card.get('machine')) != root
            or type(card['initialized']) is not bool
            or sum(count_refs(x.get('attrs', x.get('items')), index) for x in nodes) != (2 if card_transport else 1)):
        raise ValueError('Invalid OT756 card-channel component schema')
    registers = dedicated_dict(card['configuration'], card_path + [['attr', 'configuration']])
    keys = {0x0600C300, 0x0600C310, 0x0600C31C, 0x06000008}
    if not old_four: keys.add(0x0600C30C)
    expected_keys = keys if card['initialized'] else set()
    if set(registers) != expected_keys:
        raise ValueError('OT756 card-channel initialization disagrees with its stored bank')
    if old_four and card['initialized']:
        aux_path = [['attr', 'board'], ['attr', 'aux_serial_config']]
        aux = obj(ref(board.get('aux_serial_config')), 'ot756.aux_serial_config.AuxSerialConfig', aux_path)
        if (set(aux) != {'machine', 'configuration', 'step', 'owner', 'retired_primary_sp', 'retired_outer_sp'}
                or ref(aux.get('machine')) != root or type(aux['step']) is not int
                or aux['step'] != len(OPERATIONS) or aux['owner'] is not None
                or type(aux['retired_primary_sp']) is not int or aux['retired_primary_sp'] != PRIMARY_SP
                or type(aux['retired_outer_sp']) is not int or aux['retired_outer_sp'] != OUTER_SP
                or dedicated_dict(aux['configuration'], aux_path + [['attr', 'configuration']])
                    != AuxSerialConfig.expected_configuration(len(OPERATIONS))):
            raise ValueError('Initialized four-register bank requires the completed auxiliary snapshot')


def prepare_memory(machine, manifest):
    from hashlib import sha256
    from phoneemu.savestates import _json
    # Archives written before usage tracking cannot prove an unused allocator.
    # If present, the saved usage flags replace these defaults during hydration.
    machine.java_heap_used = machine.openwave_heap_used = True
    saved=manifest.get('identity',{}).get('configuration_sha256')
    matched=next((c for c in (configuration(machine),*configuration_variants(machine))
                  if sha256(_json(c)).hexdigest()==saved),None)
    if matched is None:raise ValueError('Unrecognized OT756 UART component configuration')
    if matched.get('camera_policy')==_CAMERA_VIDEO_PREVIOUS_POLICY:
        machine._legacy_camera_video_restore=True
    if 'source0_sample_policy'not in matched:
        ticks,epoch=_source0_sample_saved_schema(machine,manifest,{},old=True)
        sample=machine.board.source0_sample
        sample.last_ticks,sample.last_epoch=ticks,epoch
    if 'sound_policy' not in matched:
        ticks,epoch=_sound_saved_schema(machine,manifest,{},old=True)
        machine.board.sound.adopt_empty_origin(ticks,epoch)
    if 'uart_policy' not in matched:
        ticks,epoch=_uart_saved_schema(machine,manifest,old=True)
        # Graph hydration updates the old Board's stored fields; its new empty
        # constructor controller remains attached. Adopt only the proven clock
        # origin, without executing an epoch, transferring bytes or arming IRQs.
        machine.board.uart.last_ticks,machine.board.uart.last_epoch=ticks,epoch
    _mailbox_prepare_schema(machine, manifest)
    regions = manifest.get('memory', [])
    low = [region for region in regions if region.get('base') == 0]
    if len(low) != 1:
        raise ValueError('OT756 saved low mapping missing or duplicated')
    if low[0].get('name') == 'OT756 remapped low RAM':
        machine.remap()


def new_object(cls, machine):
    from .camera import VirtualCamera
    return VirtualCamera(machine) if cls is VirtualCamera else cls.__new__(cls)


def after_load(machine):
    if type(machine.java_heap_used) is not bool or type(machine.openwave_heap_used) is not bool:
        raise ValueError('Invalid OT756 heap usage in save state')
    from .java_heap import validate_cache
    validate_cache(machine)
    from .openwave_heap import validate as validate_openwave_heap
    validate_openwave_heap(machine)
    from .startup_settings import attach as attach_startup_settings
    attach_startup_settings(machine)
    # Consume the replacement-local scalar before any peer validator can join it.
    _complete_legacy_camera_video_restore(machine)
    _complete_legacy_window_restore(machine)
    _complete_legacy_queued_ack_restore(machine)
    _complete_legacy_queued_latch_restore(machine)
    _complete_legacy_battery_restore(machine)
    machine.board.uart.firmware=None
    machine.board.sound.firmware=None
    _sound_live_state(machine,payloads=True)
    _uart_live_state(machine)
    _battery_live_state(machine)
    if getattr(machine, '_frame_poll_run', None) is not None:
        raise ValueError('OT756 archive cannot restore a host frame poll budget')
    from .machine import MILESTONES, ROM_BASE, ROM_OFFSET, ROM_SIZE
    if machine.pending and machine.pending[0] in ('nor_execute_retry', 'nor_byte_tail', 'nor_property'):
        raise ValueError('OT756 archive contains unfinished host NOR work')
    if machine.pending and machine.pending[0]=='rom_gif':
        raise ValueError('OT756 archive contains unfinished host GIF work')
    if machine.pending and machine.pending[0]=='rom_jpeg':
        raise ValueError('OT756 archive contains unfinished host JPEG work')
    if machine.pending and machine.pending[0]=='image_widget_layout':
        raise ValueError('OT756 archive contains unfinished host image-widget work')
    if machine.pending and machine.pending[0] == 'debug_channel':
        raise ValueError('OT756 archive contains unfinished host debug-channel work')
    if (type(machine.milestones) is not dict or set(machine.milestones) - set(MILESTONES)
            or any(value is not True for value in machine.milestones.values())):
        raise ValueError('Invalid OT756 saved milestones')
    if any(type(getattr(machine, field)) is not int or getattr(machine, field) < 0
           for field in ('quanta', 'requested_instructions', 'instruction_entries', 'irq_entries')):
        raise ValueError('Invalid OT756 saved core counters')
    if (not isinstance(machine.recent_instructions, deque)
            or machine.recent_instructions.maxlen != 32):
        raise ValueError('Invalid OT756 saved instruction history')
    for record in machine.recent_instructions:
        if (type(record) is not dict or set(record) != {'address', 'width', 'state'}
                or type(record['address']) is not int or not 0 <= record['address'] <= 0xFFFFFFFF
                or type(record['width']) is not int or record['width'] not in (2, 4)
                or record['state'] not in ('ARM', 'Thumb')):
            raise ValueError('Invalid OT756 saved instruction record')
    machine.board.validate_state()
    from .property_word import PropertyWordInput
    if (type(machine.board.property_word) is not PropertyWordInput
            or machine.board.property_word.machine is not machine):
        raise ValueError('OT756 property-word input ownership mismatch')
    machine.board.property_word.validate_state()
    from .nor_property import NorPropertyService
    if (type(machine.nor_property) is not NorPropertyService
            or machine.nor_property.machine is not machine):
        raise ValueError('OT756 NOR-property input ownership mismatch')
    machine.nor_property.validate_state()
    if machine.read(ROM_BASE, ROM_SIZE) != machine.firmware.data[ROM_OFFSET:]:
        raise ValueError('OT756 state modifies protected original NOR')
    if machine.flash.firmware_sha256 != machine.firmware.sha256:
        raise ValueError('OT756 saved NOR firmware identity mismatch')
    machine.flash.restore(machine.flash.snapshot())
    from .flash_execute import FlashExecute
    if type(machine.flash_execute) is not FlashExecute or machine.flash_execute.machine is not machine:
        raise ValueError('OT756 protected NOR execute-view ownership mismatch')
    machine.flash_execute.validate_state()
    from .runtime_overlay import validate_state as validate_runtime_overlay
    validate_runtime_overlay(machine)
    if type(machine.remapped) is not bool or machine.board.machine is not machine:
        raise ValueError('OT756 state has invalid mapping/board ownership')
    low = next(region for region in machine.memory.descriptors if region.base == 0)
    if machine.remapped != (low.name == 'OT756 remapped low RAM'):
        raise ValueError('OT756 state remap phase disagrees with its backing')
    if not machine.remapped and machine.read(0, 0x1000) != machine.read(0x03C00000, 0x1000):
        raise ValueError('OT756 state reset alias is incoherent')
    machine.board.interrupts.restore(machine.board.interrupts.snapshot())
    _bank_timer_live_state(machine)
    from .free_counter_alarm import FreeCounterAlarm
    if (type(machine.board.free_counter_alarm) is not FreeCounterAlarm
            or machine.board.free_counter_alarm.machine is not machine):
        raise ValueError('OT756 free-counter alarm ownership mismatch')
    machine.board.free_counter_alarm.firmware = None
    machine.board.free_counter_alarm.validate_state()
    if machine.rom_library.machine is not machine:
        raise ValueError('OT756 ROM HLE ownership mismatch')
    machine.rom_library.validate_state()
    _gif_live_state(machine)
    _jpeg_live_state(machine)
    from .dsp_mailbox import DspMailbox
    if (type(machine.board.dsp_mailbox) is not DspMailbox
            or machine.board.dsp_mailbox.machine is not machine):
        raise ValueError('OT756 DSP mailbox ownership mismatch')
    _complete_legacy_mailbox_restore(machine)
    # No independent image cache: the mailbox uses the restored RomLibrary.
    # Establish its typed graph before source0 can delegate a nonquiet body.
    from .nor_byte_tail import NorByteTail
    if type(machine.nor_byte_tail) is not NorByteTail or machine.nor_byte_tail.machine is not machine:
        raise ValueError('OT756 discarded NOR-tail load ownership mismatch')
    machine.nor_byte_tail.firmware = None
    machine.nor_byte_tail.validate_state()
    if machine.board.serial.machine is not machine:
        raise ValueError('OT756 serial FIFO ownership mismatch')
    # Reconstruct the excluded immutable-image cache after archive identity has
    # been checked, including graph nodes allocated without a constructor.
    machine.board.serial.firmware = machine.firmware
    machine.board.serial.receive_error.firmware = None
    machine.board.serial.validate_state()
    if machine.board.keypad.machine is not machine or machine.board.power.machine is not machine:
        raise ValueError('OT756 keypad/power ownership mismatch')
    machine.board.keypad.firmware = machine.firmware
    machine.board.power.firmware = machine.firmware
    _keypad_live_state(machine)
    machine.board.power.validate_state()
    from .aux_serial_config import AuxSerialConfig
    if (type(machine.board.aux_serial_config) is not AuxSerialConfig
            or machine.board.aux_serial_config.machine is not machine):
        raise ValueError('OT756 auxiliary configuration ownership mismatch')
    machine.board.aux_serial_config.firmware = None
    machine.board.aux_serial_config.validate_state()
    from .card_channel_config import CardChannelConfig
    card = machine.board.card_channel_config
    if type(card) is not CardChannelConfig or card.machine is not machine:
        raise ValueError('OT756 live card-channel configuration ownership mismatch')
    # Restore only the new register default after the original Aux validator;
    # the saved four live values and all guest CPU/memory/time remain untouched.
    card._complete_legacy_restore()
    card.validate_state()
    _complete_legacy_card_transport_restore(machine)
    _card_transport_live_state(machine)
    if machine.board.e2_init.machine is not machine or machine.board.startup_sample.machine is not machine:
        raise ValueError('OT756 platform-service ownership mismatch')
    machine.board.e2_init.firmware=machine.board.startup_sample.firmware=None
    machine.board.e2_init.validate_state()
    machine.board.startup_sample.validate_state()
    if machine.board.pwm.machine is not machine:
        raise ValueError('OT756 PWM configuration ownership mismatch')
    machine.board.pwm.firmware = machine.firmware
    machine.board.pwm.validate_state()
    if machine.board.lcd.machine is not machine:
        raise ValueError('OT756 LCD probe ownership mismatch')
    machine.board.lcd.firmware = machine.firmware
    machine.board.lcd._projection_cache = None
    machine.board.lcd.validate_state()
    if machine.board.external_port.machine is not machine:
        raise ValueError('OT756 external port ownership mismatch')
    machine.board.external_port.firmware = None
    machine.board.external_port.validate_state()
    if getattr(machine.profile, 'virtual_external_port', False):
        machine.board.external_link.firmware = None
        machine.board.external_link.validate_state()
        _camera_clock(machine.board.external_link.camera,machine.board.timers.elapsed_ticks)
    from .channel_config import ChannelConfig
    if type(machine.board.channel_config) is not ChannelConfig or machine.board.channel_config.machine is not machine:
        raise ValueError('OT756 channel configuration ownership mismatch')
    machine.board.channel_config.firmware=None
    machine.board.channel_config.validate_state()
    from .interrupt_setup import InterruptSetup
    if type(machine.board.interrupt_setup) is not InterruptSetup or machine.board.interrupt_setup.machine is not machine:
        raise ValueError('OT756 interrupt setup ownership mismatch')
    machine.board.interrupt_setup.firmware=None
    machine.board.interrupt_setup.validate_state()
    from .frame_clock import Source1PeriodicClock
    if (type(machine.board.frame_clock) is not Source1PeriodicClock
            or machine.board.frame_clock.machine is not machine):
        raise ValueError('OT756 periodic clock ownership mismatch')
    machine.board.frame_clock.firmware = None
    machine.board.frame_clock.validate_state()
    # The shared timestamp leaf may belong to source0 or the task1002
    # logger. Their exact pending-owner proofs can run during source1
    # validation; reconstruct typed peer caches before that proof.
    from .queued_timer import QueuedTimerCounter
    from .source0_timer import Source0TimerIRQ
    if (type(machine.board.queued_timer) is not QueuedTimerCounter
            or machine.board.queued_timer.machine is not machine
            or type(machine.board.source0_timer) is not Source0TimerIRQ
            or machine.board.source0_timer.machine is not machine):
        raise ValueError('OT756 queued timer/source0 ownership mismatch')
    machine.board.queued_timer.firmware = machine.board.source0_timer.firmware = None
    from .log_timestamp import LogFrameTimestamp
    if (type(machine.board.log_timestamp) is not LogFrameTimestamp
            or machine.board.log_timestamp.machine is not machine):
        raise ValueError('OT756 task1002 log timestamp ownership mismatch')
    machine.board.log_timestamp.firmware = None
    from .error_log_timestamp import ErrorLogFrameTimestamp
    if (type(machine.board.error_log_timestamp) is not ErrorLogFrameTimestamp
            or machine.board.error_log_timestamp.machine is not machine):
        raise ValueError('OT756 task1008 error-log timestamp ownership mismatch')
    # This owner has no separate image cache. Its code proof uses the typed
    # RomLibrary rebuilt above; register it before the shared LOW-site check.
    from .frame_snapshot import Source1FrameSnapshot
    if (type(machine.board.frame_snapshot) is not Source1FrameSnapshot
            or machine.board.frame_snapshot.machine is not machine):
        raise ValueError('OT756 frame snapshot ownership mismatch')
    machine.board.frame_snapshot.firmware = None
    machine.board.frame_snapshot.validate_state()
    from .deadline_timer import DeadlineTimerCounter18
    if (type(machine.board.deadline_timer) is not DeadlineTimerCounter18
            or machine.board.deadline_timer.machine is not machine):
        raise ValueError('OT756 deadline timer ownership mismatch')
    machine.board.deadline_timer.firmware = None
    machine.board.deadline_timer.validate_state()
    from .queued_timer import QueuedTimerCounter
    if (type(machine.board.queued_timer) is not QueuedTimerCounter
            or machine.board.queued_timer.machine is not machine):
        raise ValueError('OT756 queued timer ownership mismatch')
    machine.board.queued_timer.firmware = None
    machine.board.queued_timer.validate_state()
    machine.board.source0_timer.validate_state()
    machine.board.dsp_mailbox.validate_state()
    from .frame_power import Source1PowerCommand
    if (type(machine.board.frame_power) is not Source1PowerCommand
            or machine.board.frame_power.machine is not machine):
        raise ValueError('OT756 source1 power-command ownership mismatch')
    machine.board.frame_power.firmware = None
    machine.board.frame_power.validate_state()
    from .source1_sample import Source1Sample
    if (type(machine.board.source1_sample) is not Source1Sample
            or machine.board.source1_sample.machine is not machine):
        raise ValueError('OT756 source1 sample ownership mismatch')
    machine.board.source1_sample.validate_state()
    _source0_sample_live_state(machine)
    machine.board.log_timestamp.validate_state()
    machine.board.error_log_timestamp.validate_state()
    from .window_config import WindowConfig
    if type(machine.board.window_config) is not WindowConfig or machine.board.window_config.machine is not machine:
        raise ValueError('OT756 address-field configuration ownership mismatch')
    machine.board.window_config.firmware=None
    machine.board.window_config.validate_state()
    if machine.startup_contact_phase not in ('unused', 'held', 'released-native-admission') or (
            (machine.startup_contact_phase != 'unused') != machine.profile.hold_startup_contact):
        raise ValueError('OT756 saved startup-contact ownership mismatch')
    admitted = machine.milestones.get('STARTUP_ADMISSION', False)
    if (machine.startup_contact_phase == 'released-native-admission' and not admitted
            or admitted and machine.startup_contact_phase == 'held'):
        raise ValueError('OT756 saved startup-contact admission mismatch')
    if machine.milestones.get('POWER_OFF') and (machine.board.power.phase != 'off'
            or machine.cpu.reg(15) != 0x03B427B0 or machine.cpu.cpsr & 0x3F != 0x33):
        raise ValueError('OT756 saved native power-off boundary mismatch')


def dispose(machine):
    from . import boot_progress, java_exceptions
    boot_progress.detach(machine)
    java_exceptions.detach(machine)
    if machine._startup_settings is not None:
        machine._startup_settings.close()
    from .sound import close_host
    close_host(machine)
    observer = getattr(machine, '_instruction_observer', None)
    if observer is not None:
        observer.close()
