"""Original reset reaches completed serial ADC conversions without call stubs."""
from ot715.factory_resources import ANALOG_BATTERY_SAMPLE, ANALOG_ID_SAMPLE
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from test_ot715_factory_resources import firmware  # noqa: F401


def test_external_native_boot_polls_adc_busy_then_ready_and_consumes_samples(firmware, tmp_path):
    events = []

    def trace(category, event, **fields):
        if category == 'serial' and event.startswith('adc_'):
            events.append((event, fields))

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          trace=trace, profile=OT715Profile(factory_resource_fallback=True))

    def checkpoint(uc, address, size, data):
        machine.pending = ('stop', 'native_power_inputs_initialized')
        uc.emu_stop()

    # The next platform initializer follows original battery identification,
    # voltage conversion and control writes. Observe its entry without executing
    # or substituting the still-independent revision/DSP initialization.
    machine._code_hook(checkpoint, 0x03C258F8)
    assert machine.run(3000, quantum=1000) == 'native_power_inputs_initialized'
    assert [(row['channel'], row['sample']) for event, row in events if event == 'adc_start'] == [
        (2, ANALOG_ID_SAMPLE), (0, ANALOG_BATTERY_SAMPLE),
    ]
    assert [row['value'] for event, row in events if event == 'adc_status'] == [0, 1, 0, 1]
    assert [row['value'] for event, row in events if event == 'adc_result'] == [
        ANALOG_ID_SAMPLE, ANALOG_BATTERY_SAMPLE,
    ]
    endpoint = machine.serial.endpoint
    assert endpoint.adc_started == endpoint.adc_completed == 2
    assert endpoint.adc_ready and endpoint.adc_due is None
    assert endpoint.board_status0 == 0
    assert machine.factory_fallback.analog_ready
    assert machine.factory_fallback.analog_initializations == 1
    # Native classifier's own final store chooses type one.
    assert machine.read(0x0307FFA4, 1) == b'\x01'
    raw = firmware.read_bytes()
    assert machine.read(0x03A00000, len(raw)) == bytes(machine.flash.data) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]
    assert machine.flash.completed == machine.flash.failed == 0
