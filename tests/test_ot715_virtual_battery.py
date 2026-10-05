"""Full virtual battery through the unchanged original report store/return."""
import pytest

from ot715 import state
from ot715.battery import POLICY, VirtualBattery
from ot715.factory_resources import ANALOG_BATTERY_SAMPLE, ANALOG_CACHE_BASE, ANALOG_TYPE_GLOBAL
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.serial import SerialFIFO
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot715_analog_resources import initialize_analog
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


RECORD = 0x03010000


def initialize_component(machine, call, record=RECORD):
    machine.write(record, bytes(24))
    call(0x03D42490, record)
    assert machine.cpu.reg(0) == record
    assert machine.u32(record) == VirtualBattery.COMPONENT_VTABLE
    assert machine.read(record + 4, 3) == b'\6\0\0'


def notification_hook(machine):
    def published(uc, address, size, data):
        # Isolated fixture has no component event queue. Leave the original
        # constructor, state setter, caller, summary and getter executing.
        assert machine.cpu.reg(1) == VirtualBattery.COMPONENT_TYPE
        assert machine.cpu.reg(2) == 0 and machine.cpu.reg(3) == 1
        assert machine.u32(machine.cpu.reg(13)) == 1
        machine.cpu.return_call(0)
    return machine._code_hook(published, 0x03D0B028)


@pytest.fixture
def battery(abi):
    assert open_tag(abi, 0x11) == 0
    initialize_analog(abi)
    abi.serial = SerialFIFO(adc_samples={0: ANALOG_BATTERY_SAMPLE, 2: 128, 6: 1023})
    abi.virtual_battery = VirtualBattery(abi)
    initialize_component(abi, abi.call)
    hook = notification_hook(abi)
    try:
        abi.call(0x03D42540, RECORD, 1)
    finally:
        abi.uc.hook_del(hook)
    assert abi.read(RECORD + 5, 2) == b'\2\0'
    abi.write(RECORD + 0xD, b'\1')
    abi.write(VirtualBattery.CACHE, b'\xff')
    abi.write(VirtualBattery.STATE, b'\4')
    abi.write(VirtualBattery.VALIDITY, b'\0')
    abi.write(ANALOG_TYPE_GLOBAL, b'\1')
    yield abi
    abi.virtual_battery.close()


def original_report(machine, record=RECORD, stack=None):
    hook = notification_hook(machine)
    try:
        if stack is None:
            machine.call(0x03D42BCE, record, 1)
        else:
            machine.cpu.set_reg(13, stack)
            machine.cpu.set_reg(14, 0x00100001)
            machine.cpu.set_reg(0, record)
            machine.cpu.set_reg(1, 1)
            machine.cpu.branch(0x03D42BCF)
            assert machine.run(1, quantum=10000) == 'returned'
            assert machine.cpu.reg(13) == stack
    finally:
        machine.uc.hook_del(hook)


def supported_store(machine, record=RECORD):
    cpu = machine.cpu
    cpu.branch(VirtualBattery.STORE_PC | 1)
    for register, value in {0: record + 12, 1: 255, 4: record, 5: 1,
                            13: 0x03030000, 14: VirtualBattery.CALLER}.items():
        cpu.set_reg(register, value)


def original_presence(machine, record=RECORD):
    def queued_power(uc, address, size, data):
        # Isolated ABI lacks the system command queue. The original battery
        # initialization/power-summary code executes; observe its only queued
        # command, not a fabricated battery result.
        assert machine.cpu.reg(14) == 0x03D42B3D
        assert machine.read(0x030008D0, 2) == b'\x40\0'
        machine.cpu.return_call(0)
    hook = machine._code_hook(queued_power, 0x03C38C24)
    try:
        machine.cpu.set_reg(13, 0x03030000)
        machine.cpu.set_reg(14, 0x00100001)
        machine.cpu.set_reg(0, record)
        machine.cpu.branch(0x03D42B5F)
        assert machine.run(10, quantum=10000) == 'returned'
        assert machine.cpu.reg(13) == 0x03030000
    finally:
        machine.uc.hook_del(hook)


def supported_presence(machine, record=RECORD, call=None):
    initialize_component(machine, call or machine.call, record)
    machine.write(record + 0x11, b'\0\2\3\0')
    machine.write(VirtualBattery.ANALOG_STATE, b'\11')
    cpu = machine.cpu
    cpu.branch(VirtualBattery.PRESENCE_PC | 1)
    for register, value in {0: 0x03030004, 1: 3, 4: record, 5: 0, 6: 4, 7: 2,
                            13: 0x03030000, 14: VirtualBattery.PRESENCE_CALLER}.items():
        cpu.set_reg(register, value)


@pytest.mark.parametrize('battery_type', range(4))
@pytest.mark.parametrize('entry_state', [0, 5])
def test_original_caller_stores_curve_full_percentage_without_calibration_or_cache_patch(
        battery, battery_type, entry_state):
    battery.write(ANALOG_TYPE_GLOBAL, bytes((battery_type,)))
    assert battery.call(0x03C07FB2, ANALOG_BATTERY_SAMPLE) == 100
    assert battery.call(0x03C07FB2, 763) == 71
    battery.write(RECORD + 5, bytes((entry_state,)))
    battery.write(RECORD + 13, b'\0')
    raw = battery.firmware.data
    original_report(battery)
    assert battery.read(RECORD + 12, 1) == b'\x64'
    assert battery.read(RECORD + 5, 2) == bytes((2, entry_state))
    assert battery.read(RECORD + 13, 1) == b'\1'
    assert battery.u32(RECORD) == VirtualBattery.COMPONENT_VTABLE
    assert battery.read(RECORD + 4, 1) == b'\6'
    assert battery.read(VirtualBattery.CACHE, 1) == b'\xff'
    assert battery.read(VirtualBattery.STATE, 1) == b'\4'
    assert battery.read(VirtualBattery.VALIDITY, 1) == b'\0'
    assert battery.virtual_battery.reports == 1
    assert battery.read(0x03A00000, len(raw)) == raw


def test_original_initial_component_at_native_boot_address_uses_produced_state(battery):
    record = 0x030D8080
    initialize_component(battery, battery.call, record)
    observed = {}
    def before_store(uc, address, size, data):
        assert battery.cpu.reg(4) == record
        assert battery.cpu.reg(13) == 0x03073A7C
        assert battery.cpu.reg(14) == VirtualBattery.CALLER
        assert battery.read(record + 5, 2) == b'\2\0'
        assert battery.read(record + 13, 1) == b'\1'
        observed['before'] = battery.read(record, 24)
    def after_store(uc, address, size, data):
        observed['after'] = battery.read(record, 24)
    hooks = [battery._code_hook(before_store, VirtualBattery.STORE_PC),
             battery._code_hook(after_store, VirtualBattery.STORE_PC + 2)]
    try:
        original_report(battery, record, stack=0x03073A8C)
    finally:
        for hook in hooks:
            battery.uc.hook_del(hook)
    assert observed['after'] == observed['before'][:12] + b'\x64' + observed['before'][13:]
    assert battery.read(record + 12, 1) == b'\x64'
    assert battery.virtual_battery.reports == 1
    assert battery.virtual_battery.last_output == record + 12
    assert battery.read(VirtualBattery.CACHE, 1) == b'\xff'
    assert battery.read(VirtualBattery.VALIDITY, 1) == b'\0'


@pytest.mark.parametrize('command', [0x82, 0x84, 0x85])
def test_original_battery_query_returns_shared_percentage_and_full_scale(battery, command):
    initialize_component(battery, battery.call)
    battery.write(VirtualBattery.ANALOG_STATE, b'\11')
    original_presence(battery)
    assert battery.read(RECORD + 0x11, 4) == b'\0\12\3\0'
    assert battery.virtual_battery.presence_reports == 1
    original_report(battery)
    request = 0x03010100
    battery.write(request, bytes(20))
    battery.write(request + 19, bytes((command,)))
    replies = []
    def published(uc, address, size, data):
        # The original component constructs its reply. Observe only the
        # isolated RTOS publication boundary, with no AT endpoint emulation.
        assert battery.cpu.reg(14) == 0x03D429D3
        assert battery.cpu.reg(1) == request and battery.cpu.reg(3) == 28
        reply = battery.cpu.reg(2)
        replies.append((battery.read(reply + 19, 1)[0],
                        battery.read(reply + 20, 1)[0],
                        battery.read(reply + 24, 1)[0]))
        battery.cpu.return_call(0)
    hook = battery._code_hook(published, 0x03D0A90A)
    try:
        battery.call(0x03D42974, RECORD, request)
    finally:
        battery.uc.hook_del(hook)
    assert replies == [(0, command, 10 if command == 0x84 else 100)]
    assert battery.read(RECORD + 18, 1)[0] & 3 == 2  # CBC status0, no charging bit0.
    assert battery.read(VirtualBattery.ANALOG_STATE, 1) == b'\11'
    assert battery.virtual_battery.reports == 1
    assert battery.read(VirtualBattery.CACHE, 1) == b'\xff'
    assert battery.read(VirtualBattery.VALIDITY, 1) == b'\0'


def test_other_getter_caller_preserves_native_cached_byte(battery):
    battery.write(VirtualBattery.CACHE, b'\x47')
    battery.call(0x03C077B4, RECORD + 12)
    assert battery.read(RECORD + 12, 1) == b'\x47'
    assert battery.virtual_battery.reports == 0


def test_other_presence_caller_keeps_original_disconnected_classification(battery):
    battery.write(VirtualBattery.ANALOG_STATE, b'\11')
    battery.call(0x03C0779A, RECORD + 12)
    assert battery.read(RECORD + 12, 1) == b'\3'
    assert battery.virtual_battery.presence_reports == 0


@pytest.mark.parametrize('mutation', ['getter', 'literal', 'caller', 'constructor',
    'mode', 'stack', 'output', 'state', 'vtable', 'type', 'enable', 'flags',
    'classification', 'analog-state', 'validity', 'adc-input', 'curve', 'cache', 'r5'])
def test_presence_context_changes_reject_before_original_store(battery, mutation):
    supported_presence(battery)
    if mutation in ('getter', 'literal', 'caller', 'constructor', 'state', 'vtable',
                    'type', 'enable', 'flags', 'analog-state', 'validity', 'cache'):
        pointer = {'getter': 0x03C077A2, 'literal': 0x03C0788C,
            'caller': 0x03D42B82, 'constructor': 0x03D424AC,
            'state': RECORD + 5, 'vtable': RECORD, 'type': RECORD + 4,
            'enable': RECORD + 13, 'flags': RECORD + 18,
            'analog-state': VirtualBattery.ANALOG_STATE, 'validity': VirtualBattery.VALIDITY,
            'cache': ANALOG_CACHE_BASE}[mutation]
        battery.write(pointer, bytes((battery.read(pointer, 1)[0] ^ 1,)))
    elif mutation == 'adc-input':
        battery.serial.endpoint.adc_samples[0] = 763
    elif mutation == 'curve':
        pointer, _ = battery.factory_fallback.analog_fields[0x5F]
        battery.write(pointer, bytes((battery.read(pointer, 1)[0] ^ 1,)))
    elif mutation == 'mode':
        from unicorn.arm_const import UC_ARM_REG_CPSR
        battery.uc.reg_write(UC_ARM_REG_CPSR, battery.cpu.cpsr & ~0x20)
    else:
        register, value = {'stack': (13, 0x03030001), 'output': (0, RECORD + 12),
                           'classification': (1, 4), 'r5': (5, 1)}[mutation]
        battery.cpu.set_reg(register, value)
    before = battery.read(0x03030004, 1)
    with pytest.raises(Trap):
        battery.virtual_battery.presence(battery.uc, VirtualBattery.PRESENCE_PC, 2, None)
    assert battery.read(0x03030004, 1) == before
    assert battery.virtual_battery.presence_reports == 0


def test_unknown_presence_caller_does_not_grant_or_validate_virtual_result(battery):
    supported_presence(battery)
    battery.cpu.set_reg(14, 0x00100001)
    battery.serial.endpoint.adc_samples[0] = 763
    battery.virtual_battery.presence(battery.uc, VirtualBattery.PRESENCE_PC, 2, None)
    assert battery.cpu.reg(1) == 3 and battery.virtual_battery.presence_reports == 0


@pytest.mark.parametrize('mutation', ['not-ready', 'type', 'curve', 'percentages', 'anchor',
    'converted-cache', 'adc-input', 'getter-code', 'getter-literal', 'caller-code',
    'summary-code', 'constructor-code', 'constructor-literal', 'producer-code',
    'state-setter-code', 'mode', 'stack', 'pointer', 'record-state-0',
    'record-state-5', 'record-state-3', 'vtable', 'component-type', 'enable', 'r5', 'source'])
def test_supported_report_mutations_reject_before_original_store(battery, mutation):
    supported_store(battery)
    fallback = battery.factory_fallback
    if mutation == 'not-ready':
        fallback.analog_ready = False
    elif mutation in ('curve', 'percentages', 'anchor'):
        index = {'curve': 0x5F, 'percentages': 0x54, 'anchor': 0}[mutation]
        pointer, _ = fallback.analog_fields[index]
        battery.write(pointer, bytes((battery.read(pointer, 1)[0] ^ 1,)))
    elif mutation in ('type', 'converted-cache', 'getter-code', 'getter-literal',
                      'caller-code', 'summary-code', 'constructor-code',
                      'constructor-literal', 'producer-code', 'state-setter-code',
                      'record-state-0', 'record-state-5', 'record-state-3',
                      'vtable', 'component-type', 'enable'):
        pointer = {'type': ANALOG_TYPE_GLOBAL, 'converted-cache': ANALOG_CACHE_BASE,
                   'getter-code': 0x03C077B4, 'getter-literal': 0x03C078A4,
                   'caller-code': 0x03D42BF8, 'summary-code': 0x03D42614,
                   'constructor-code': 0x03D424AC, 'constructor-literal': 0x03D42888,
                   'producer-code': 0x03D4254A, 'state-setter-code': 0x03D0D47A,
                   'record-state-0': RECORD + 5, 'record-state-5': RECORD + 5,
                   'record-state-3': RECORD + 5, 'vtable': RECORD,
                   'component-type': RECORD + 4, 'enable': RECORD + 13}[mutation]
        value = {'type': 4, 'record-state-0': 0, 'record-state-5': 5,
                 'record-state-3': 3, 'component-type': 5, 'enable': 0}.get(
            mutation, battery.read(pointer, 1)[0] ^ 1)
        battery.write(pointer, bytes((value,)))
    elif mutation == 'adc-input':
        battery.serial.endpoint.adc_samples[0] = 763
    elif mutation == 'mode':
        from unicorn.arm_const import UC_ARM_REG_CPSR
        battery.uc.reg_write(UC_ARM_REG_CPSR, battery.cpu.cpsr & ~0x20)
    else:
        register, value = {'stack': (13, 0x03030001), 'pointer': (0, RECORD + 13),
                           'r5': (5, 0), 'source': (1, 0)}[mutation]
        battery.cpu.set_reg(register, value)
    before = battery.read(RECORD + 12, 1)
    with pytest.raises(Trap):
        battery.virtual_battery.report(battery.uc, VirtualBattery.STORE_PC, 2, None)
    assert battery.read(RECORD + 12, 1) == before
    assert battery.virtual_battery.reports == 0


def test_unknown_caller_does_not_grant_or_validate_virtual_success(battery):
    supported_store(battery)
    battery.cpu.set_reg(14, 0x00100001)
    battery.factory_fallback.analog_ready = False
    battery.virtual_battery.report(battery.uc, VirtualBattery.STORE_PC, 2, None)
    assert battery.cpu.reg(1) == 255 and battery.virtual_battery.reports == 0


@pytest.mark.parametrize('compatible', [False, True])
def test_virtual_report_and_archive_policy_are_ot_fallback_local(firmware, tmp_path, compatible):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
        profile=OT715Profile(factory_resource_fallback=compatible, auto_power_on=False))
    try:
        assert (machine.virtual_battery is not None) == compatible
        configuration = state.configuration(machine)
        assert configuration.get('virtual_battery') == (
            dict(policy=POLICY, sample=800, connected_classification=1) if compatible else None)
    finally:
        state.dispose(machine)


def test_adc_in_flight_roundtrip_preserves_sample_deadline_mask_and_clone_hook(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), audio_config={'playback': False})
    clone = reset = None
    try:
        endpoint = machine.serial.endpoint
        endpoint.exchange(b'\xcc\1')  # Mask ADC delivery during the in-flight save.
        endpoint.exchange(b'\xce\x10')
        endpoint.advance(1)
        before = endpoint.snapshot()
        path = tmp_path / 'full-battery-adc-busy.ppst'
        save_state(machine, path)
        clone = load_state(machine, path)
        assert clone.serial.endpoint.snapshot() == before
        assert clone.virtual_battery is not machine.virtual_battery
        assert clone.virtual_battery.machine is clone
        assert clone.virtual_battery.hook != machine.virtual_battery.hook or clone.uc is not machine.uc
        assert len(clone.virtual_battery.hooks) == 2
        assert clone.virtual_battery.presence_reports == machine.virtual_battery.presence_reports == 0
        clone.serial.endpoint.advance(1)
        assert clone.serial.endpoint.adc_ready and clone.serial.endpoint.adc_due is None
        assert clone.serial.endpoint.adc_interrupt_pending
        assert not clone.serial.endpoint.adc_irq_asserted
        assert clone.serial.endpoint.exchange(b'\xa8\0\0') == b'\0\x03\x20'
        assert endpoint.snapshot() == before
        reset = state.construct(machine)
        assert reset.virtual_battery.reports == 0
        assert reset.virtual_battery.presence_reports == 0
        assert reset.serial.endpoint.adc_samples[0] == 800
        assert reset.serial.endpoint.adc_due is None
    finally:
        for phone in (clone, reset, machine):
            if phone is not None:
                state.dispose(phone)


@pytest.mark.parametrize('phase', ['percentage', 'presence'])
def test_clean_pre_store_archive_rebinds_native_report_only_to_clone(firmware, tmp_path, phase):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), audio_config={'playback': False})
    clone = None
    hooks = []
    try:
        # Isolated resource-ABI setup: native getters, initialization, caller,
        # byte load/store and return execute; only uninitialized RTOS mutexes
        # have fixture stand-ins, as in the existing analog resource tests.
        def mutex(uc, address, size, data):
            machine.cpu.return_call(0)
        for pc in (0x03C41620, 0x03C41630):
            hooks.append(machine._code_hook(mutex, pc))
        def returned(uc, address, size, data):
            machine.pending = ('stop', 'battery fixture returned')
            uc.emu_stop()
        hooks.append(machine._code_hook(returned, 0x030FF000))
        def call(pc, *arguments):
            machine.cpu.set_reg(13, 0x030FEFF0)
            machine.cpu.set_reg(14, 0x030FF001)
            for number, value in enumerate(arguments):
                machine.cpu.set_reg(number, value)
            machine.cpu.branch(pc | 1)
            assert machine.run(20, quantum=10000) == 'battery fixture returned'
        machine.write(0x0308431C, b'\1')
        call(0x03C213DC, 0x11, 0x030FF100)
        machine.write(0x0308464E, machine.read(0x030FF100, 2))
        call(0x03C077EA)
        assert machine.factory_fallback.analog_ready
        initialize_component(machine, call)
        if phase == 'percentage':
            hooks.append(notification_hook(machine))
            call(0x03D42540, RECORD, 1)
            assert machine.read(RECORD + 5, 2) == b'\2\0'
        for hook in hooks:
            machine.uc.hook_del(hook)
        hooks.clear()
        if phase == 'percentage':
            machine.write(RECORD + 13, b'\1')
        machine.write(ANALOG_TYPE_GLOBAL, b'\1')
        machine.write(VirtualBattery.CACHE, b'\xff')
        machine.write(VirtualBattery.STATE, b'\4')
        machine.write(VirtualBattery.VALIDITY, b'\0')
        if phase == 'percentage':
            supported_store(machine)
            pc, output, source, value = VirtualBattery.STORE_PC, RECORD + 12, 255, 100
        else:
            # Original constructor executed above. This symbolic setup is the
            # known pre-store ABI, not an embedded native RAM capture.
            machine.write(RECORD + 0x11, b'\0\2\3\0')
            machine.write(VirtualBattery.ANALOG_STATE, b'\11')
            cpu = machine.cpu
            cpu.branch(VirtualBattery.PRESENCE_PC | 1)
            for register, field in {0: 0x03030004, 1: 3, 4: RECORD, 5: 0, 6: 4, 7: 2,
                                    13: 0x03030000, 14: VirtualBattery.PRESENCE_CALLER}.items():
                cpu.set_reg(register, field)
            pc, output, source, value = VirtualBattery.PRESENCE_PC, 0x03030004, 3, 1
        # Clean CPU boundary before the provider and original STRB.
        original_output = machine.read(output, 1)
        path = tmp_path / ('full-battery-native-' + phase + '-store.ppst')
        save_state(machine, path)
        clone = load_state(machine, path)
        assert clone.cpu.reg(1) == source
        def stored(uc, address, size, data):
            clone.pending = ('stop', 'native battery byte committed')
            uc.emu_stop()
        stop = clone._code_hook(stored, pc + 2)
        try:
            assert clone.run(1, quantum=10) == 'native battery byte committed'
        finally:
            clone.uc.hook_del(stop)
        assert clone.read(output, 1)[0] == value
        assert clone.virtual_battery.reports == (1 if phase == 'percentage' else 0)
        assert clone.virtual_battery.presence_reports == (1 if phase == 'presence' else 0)
        assert machine.read(output, 1) == original_output
        assert machine.virtual_battery.reports == 0
        assert machine.virtual_battery.presence_reports == 0
        assert clone.read(VirtualBattery.CACHE, 1) == b'\xff'
        assert clone.read(VirtualBattery.STATE, 1) == b'\4'
        assert clone.read(VirtualBattery.VALIDITY, 1) == b'\0'
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
        if clone is not None:
            state.dispose(clone)
        state.dispose(machine)


def test_previous_battery_archive_policy_rejects_before_phone_construction(
        firmware, tmp_path, monkeypatch):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), audio_config={'playback': False})
    try:
        current = state.configuration
        def previous(phone):
            value = current(phone)
            value.pop('virtual_battery', None)
            return value
        path = tmp_path / 'previous-battery-policy.ppst'
        with monkeypatch.context() as old:
            old.setattr(state, 'configuration', previous)
            save_state(machine, path)
        def forbidden(_):
            pytest.fail('incompatible battery state must reject before constructing a clone')
        monkeypatch.setattr(state, 'construct', forbidden)
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            load_state(machine, path)
        assert machine.serial.endpoint.adc_samples[0] == 800
        assert machine.virtual_battery.reports == 0
    finally:
        state.dispose(machine)
