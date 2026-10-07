"""Virtual data, original battery math/stores, and retained state.

Isolated resource tests declare their RAM/mutex boundary; fresh reset evidence
is recorded separately. Fixture input is not a whole-phone claim.
"""
import pytest

from ot715 import state
from ot715.battery import POLICY, VirtualBattery
from ot715.factory_resources import ANALOG_BATTERY_SAMPLE, ANALOG_TYPE_GLOBAL, ANALOG_CACHE_BASE
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.serial import SerialFIFO
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot715_analog_resources import initialize_analog
from test_ot715_factory_resources import abi, firmware, open_tag, assert_virtual_nor_views  # noqa: F401


RECORD = 0x03010000


def initialize_component(machine, call, record=RECORD):
    machine.write(record, bytes(24))
    call(0x03D42490, record)
    assert machine.cpu.reg(0) == record
    assert machine.u32(record) == VirtualBattery.COMPONENT_VTABLE
    assert machine.read(record+4, 3) == b'\6\0\0'


def notification_hook(machine):
    def published(uc, address, size, data):
        # Only the absent component publication queue is a fixture boundary.
        assert machine.cpu.reg(1) == VirtualBattery.COMPONENT_TYPE
        machine.cpu.return_call(0)
    return machine._code_hook(published, 0x03D0B028)


def original_report(machine, record=RECORD):
    hook = notification_hook(machine)
    try:
        machine.call(0x03D42BCE,record,1)
    finally: machine.uc.hook_del(hook)


def native_cached_sample(machine, sample):
    """Execute original percentage/status calls and both native STRB stores."""
    machine.write(0x001000A0, sample.to_bytes(2, 'little'))
    for register, value in ((0,sample),(4,VirtualBattery.STATE),
                            (5,VirtualBattery.CACHE),(6,0x001000A0)):
        machine.cpu.set_reg(register, value)
    def stored(uc, address, size, data):
        machine.pending = ('stop', 'native sample cached')
        uc.emu_stop()
    hook = machine._code_hook(stored, 0x03C081DC)
    try:
        machine.cpu.branch(0x03C081C7)
        assert machine.run(1, quantum=10000) == 'native sample cached'
    finally:
        machine.uc.hook_del(hook)


@pytest.fixture
def battery(abi):
    abi.call(0x03C1C390,quantum=100000)  # Original checksum owns the validity STRB.
    assert abi.read(VirtualBattery.VALIDITY,1) == b'\1'
    assert open_tag(abi,0x11) == 0
    initialize_analog(abi)
    abi.serial = SerialFIFO(adc_samples={0:800,2:128,6:1023})
    abi.virtual_battery = VirtualBattery(abi)
    abi.write(ANALOG_TYPE_GLOBAL,b'\1')  # Isolated selected-curve input.
    native_cached_sample(abi,ANALOG_BATTERY_SAMPLE)
    assert abi.read(VirtualBattery.CACHE,1) == b'\x64'
    assert abi.read(VirtualBattery.STATE,1) == b'\0'
    initialize_component(abi,abi.call)
    hook = notification_hook(abi)
    try:
        abi.call(0x03D42540,RECORD,1)
    finally:
        abi.uc.hook_del(hook)
    abi.write(RECORD+13,b'\1')
    yield abi
    abi.virtual_battery.close()


@pytest.mark.parametrize('battery_type',range(4))
def test_original_caller_stores_native_full_percentage_without_report_override(battery,battery_type):
    initialize_component(battery,battery.call)
    battery.write(ANALOG_TYPE_GLOBAL,bytes((battery_type,)))
    native_cached_sample(battery,800)
    hook = notification_hook(battery)
    seen = []
    def observe(uc,address,size,data):
        seen.append(battery.cpu.reg(1))
    source = battery._code_hook(observe,VirtualBattery.STORE_PC)
    try:
        battery.call(0x03D42BCE,RECORD,1)
    finally:
        battery.uc.hook_del(source)
        battery.uc.hook_del(hook)
    assert seen == [100]
    assert battery.read(RECORD+12,1) == b'\x64'
    assert battery.virtual_battery.reports == 1
    assert battery.read(VirtualBattery.CACHE,1) == b'\x64'
    assert battery.read(VirtualBattery.STATE,1) == b'\0'
    assert battery.read(VirtualBattery.VALIDITY,1) == b'\1'
    assert_virtual_nor_views(battery)


@pytest.mark.parametrize('point,status',[('full',0),('below-upper',0),('at-upper',1)])
def test_virtual_upper_voltage_margin_preserves_native_threshold_and_hysteresis(battery,point,status):
    upper = int.from_bytes(battery.read(ANALOG_CACHE_BASE+88+2,2),'little')
    assert upper > 800
    sample = 800 if point == 'full' else upper-1 if point == 'below-upper' else upper
    native_cached_sample(battery,sample)
    assert battery.read(VirtualBattery.STATE,1)[0] == status


@pytest.mark.parametrize('analog_state,classification',[(1,1),(6,1),(7,4),(9,3)])
def test_original_presence_classification_is_preserved_for_every_native_family(battery,analog_state,classification):
    battery.write(VirtualBattery.ANALOG_STATE,bytes((analog_state,)))
    battery.call(0x03C0779A,RECORD+12)
    assert battery.read(RECORD+12,1)[0] == classification
    assert battery.virtual_battery.presence_reports == 0
    battery.cpu.branch(VirtualBattery.PRESENCE_PC|1)
    battery.cpu.set_reg(0,RECORD+12)
    battery.cpu.set_reg(1,classification)
    battery.cpu.set_reg(14,VirtualBattery.PRESENCE_CALLER)
    before = battery.cpu.snapshot(),battery.read(RECORD,24)
    battery.virtual_battery.presence(battery.uc,VirtualBattery.PRESENCE_PC,2,None)
    assert before == (battery.cpu.snapshot(),battery.read(RECORD,24))


@pytest.mark.parametrize('mutation',['native-code','adc','source','output','not-ready'])
def test_report_observer_rejects_changed_source_before_native_store(battery,mutation):
    battery.cpu.branch(VirtualBattery.STORE_PC|1)
    battery.cpu.set_reg(0,RECORD+12)
    battery.cpu.set_reg(1,100)
    battery.cpu.set_reg(14,VirtualBattery.CALLER)
    if mutation == 'native-code': battery.write(0x03C077B4,b'\0')
    elif mutation == 'adc': battery.serial.endpoint.adc_samples[0] = 763
    elif mutation == 'source': battery.cpu.set_reg(1,255)
    elif mutation == 'output': battery.cpu.set_reg(0,0x04000000)
    else: battery.factory_fallback.analog_ready = False
    before = battery.cpu.snapshot(),battery.read(RECORD,24)
    with pytest.raises(Trap):
        battery.virtual_battery.report(battery.uc,VirtualBattery.STORE_PC,2,None)
    assert before == (battery.cpu.snapshot(),battery.read(RECORD,24))
    assert battery.virtual_battery.reports == 0


@pytest.mark.parametrize('compatible',[False,True])
def test_battery_observation_and_archive_policy_are_ot_fallback_local(firmware,tmp_path,compatible):
    machine = OT715Machine(firmware,native_hooks='python',output_dir=tmp_path,
        profile=OT715Profile(factory_resource_fallback=compatible,auto_power_on=False))
    try:
        assert (machine.virtual_battery is not None) == compatible
        configuration = state.configuration(machine)
        if compatible:
            assert configuration['virtual_battery']['policy'] == POLICY
        else:
            assert 'virtual_battery' not in configuration
    finally: state.dispose(machine)


def test_adc_inflight_roundtrip_preserves_deadline_mask_overlay_and_clone_hooks(firmware,tmp_path):
    machine = OT715Machine(firmware,native_hooks='python',output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False),audio_config={'playback':False})
    clone = reset = None
    try:
        endpoint = machine.serial.endpoint
        endpoint.exchange(b'\xcc\1')
        endpoint.exchange(b'\xce\x10')
        endpoint.advance(1)
        before = endpoint.snapshot()
        path = tmp_path/'calibrated-adc-busy.ppst'
        save_state(machine,path)
        clone = load_state(machine,path)
        assert clone.serial.endpoint.snapshot() == before
        assert clone.virtual_battery.machine is clone
        assert len(clone.virtual_battery.hooks) == 2
        clone.serial.endpoint.advance(1)
        assert clone.serial.endpoint.adc_ready and clone.serial.endpoint.adc_due is None
        assert clone.serial.endpoint.adc_interrupt_pending and not clone.serial.endpoint.adc_irq_asserted
        assert clone.serial.endpoint.exchange(b'\xa8\0\0') == b'\0\x03\x20'
        assert endpoint.snapshot() == before
        reset = state.construct(machine)
        assert reset.virtual_battery.reports == reset.virtual_battery.presence_reports == 0
        assert reset.serial.endpoint.adc_due is None
        assert_virtual_nor_views(clone)
        assert_virtual_nor_views(reset)
    finally:
        for phone in (clone,reset,machine):
            if phone is not None: state.dispose(phone)


def test_previous_factory_policy_rejects_before_constructing_replacement(firmware,tmp_path,monkeypatch):
    machine = OT715Machine(firmware,native_hooks='python',output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False),audio_config={'playback':False})
    try:
        current = state.configuration
        def previous(phone):
            value = current(phone)
            value.pop('factory_integrity_policy')
            return value
        path = tmp_path/'invalid-factory-policy.ppst'
        with monkeypatch.context() as old:
            old.setattr(state,'configuration',previous)
            save_state(machine,path)
        monkeypatch.setattr(state,'construct',lambda _:pytest.fail('must reject before construction'))
        with pytest.raises(ValueError,match='different device, firmware, CPU/backend version or configuration'):
            load_state(machine,path)
        assert machine.serial.endpoint.adc_samples[0] == 800
        assert machine.virtual_battery.reports == 0
    finally: state.dispose(machine)
