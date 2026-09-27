"""Original two-sample classifier with bounded provisional factory data."""
import struct

import pytest

from ot715.detection_resources import (
    CLASSIFIER_RETURN, DETECTION_FIELDS, FIELD_ORDER, LOAD_PCS, RANGES,
    SAMPLES, WRAPPER_RETURN,
)
from ot715.factory_resources import ALLOWED_FIELDS, FactoryResourceFallback
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.memory import MemoryRegion
from test_ot715_adc_channel6 import native_consumer
from test_ot715_factory_resources import ResourceAbiMachine, abi, firmware, open_tag  # noqa: F401


@pytest.fixture(params=['python', 'native'])
def classifier(request, firmware):
    machine = ResourceAbiMachine(CPUModel('TI925T'),
        reset_state=ResetState(cpsr=0xD3), native_hooks=request.param)
    machine.load_image(firmware, format='raw', base=0x03A00000)
    machine.map_image(permissions='rx')
    machine.memory.map(MemoryRegion(0x03000000, 0x100000, 'classifier fixture RAM', 'rw', 0))
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'classifier fixture stack', 'rwx', 0))
    machine.write(0x0308431C, b'\1')
    machine.factory_fallback = FactoryResourceFallback(machine)

    def mutex(uc, address, size, data): machine.cpu.return_call(0)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'classifier fixture returned')
        uc.emu_stop()

    # Only uninitialized RTOS mutex boundaries are fixture stand-ins. Native
    # resource lookup, sample arithmetic, classifier and removal all execute.
    for pc in (0x03C41620, 0x03C41630): machine._code_hook(mutex, pc)
    machine._code_hook(returned, 0x00100000)

    def call(entry, *args):
        machine.cpu.set_reg(13, 0x00100FF0)
        machine.cpu.set_reg(14, 0x00100001)
        for register, value in enumerate(args): machine.cpu.set_reg(register, value)
        machine.cpu.branch(entry | 1)
        assert machine.run(1, quantum=10000) == 'classifier fixture returned'
        assert machine.cpu.reg(13) == 0x00100FF0
        return machine.cpu.reg(0)

    machine.call = call
    yield machine
    machine.factory_fallback.close()


def prepared(machine):
    handle = open_tag(machine, 0x11)
    machine.write(0x0308464E, handle.to_bytes(2, 'little'))
    machine.write(0x030842BE, b'\1')
    machine.write(0x030842C2, b'\0')
    return handle


def pair(machine, first=1023, second=1023, *, stop=0x03C20286):
    assert native_consumer(machine, first, stop=0x03C202B4) == 'original first ADC sample stored'
    return native_consumer(machine, second, stop=stop)


def test_original_classifier_repeats_complete_native_lower_bound_sequence(classifier):
    abi = classifier
    prepared(abi)
    guard = abi.factory_fallback.detection_resources
    for count in (1, 2):
        assert pair(abi) == 'original first ADC sample stored'
        assert abi.read(0x00100FC0, 1) == b'\x15'
        assert abi.read(SAMPLES, 4) == struct.pack('<HH', 1023, 1023)
        assert abi.read(0x030842C2, 1) == b'\0'
        assert guard.classifications == count
        assert guard.reads == {index: count for index in FIELD_ORDER}
        assert guard._call is None
        assert abi.cpu.reg(13) == 0x00100FC0
    assert abi.read(0x03A00000, len(abi.firmware.data)) == abi.firmware.data


def test_original_unmatched_result_takes_twenty_to_twenty_one_removal_path(classifier):
    abi = classifier
    prepared(abi)
    assert pair(abi) == 'original first ADC sample stored'
    result = abi.read(0x00100FC0, 1)[0]
    abi.write(0x0308419D, b'\x14')
    abi.w32(0x030842FC, 0x400)
    abi.w32(0x03084300, 0x400)
    visited = []

    def observe(uc, address, size, data): visited.append(address)

    hooks = [abi._code_hook(observe, pc) for pc in (0x03C2086C, 0x03C208DC, 0x03C209FA)]
    try: abi.call(0x03C20842, result, 3)
    finally:
        for hook in hooks: abi.uc.hook_del(hook)
    assert visited == [0x03C2086C, 0x03C209FA]
    assert abi.read(0x0308419D, 1) == b'\x15'
    assert abi.u32(0x030842FC) == abi.u32(0x03084300) == 0x400
    assert abi.factory_fallback.detection_resources.classifications == 1
    assert abi.read(0x03A00000, len(abi.firmware.data)) == abi.firmware.data


@pytest.mark.parametrize('selector', [0, 1, 2, 4])
def test_other_original_selectors_do_not_borrow_the_threshold_policy(abi, selector):
    prepared(abi)
    abi.write(SAMPLES, struct.pack('<HH', 1023, 1023))
    if selector == 2:
        # The different native analogue path first requests116B, still unknown.
        with pytest.raises(Trap, match='no typed value for resource 0x116b'):
            abi.call(0x03C209FE, 1023, 0x00100080, selector)
    else:
        abi.call(0x03C209FE, 1023, 0x00100080, selector)
        assert abi.read(0x00100080, 1) == b'\x15'
    guard = abi.factory_fallback.detection_resources
    assert guard.classifications == 0
    assert guard._call is None
    assert not any(guard.reads.values())


def test_strict_profile_does_not_install_synthetic_detection_policy(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False, auto_power_on=False))
    try:
        assert machine.factory_fallback is None
        assert machine.serial.endpoint.adc_samples is None
        assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data
    finally:
        if machine.power_idle is not None: machine.power_idle.close()


@pytest.mark.parametrize('first,second', [(0, 1023), (1022, 1023), (1023, 1022), (1023, 1024)])
def test_other_native_sample_pairs_stop_before_authorizing_bounds(abi, first, second):
    prepared(abi)
    with pytest.raises(Trap, match='requires its exact native'):
        pair(abi, first, second)
    assert abi.factory_fallback.detection_resources.classifications == 0
    assert not any(abi.factory_fallback.detection_resources.reads.values())


def getter_context(machine, index=0x63):
    """Negative guard tests only: native positive execution is tested above."""
    stack = 0x00100FA0
    machine.cpu.branch(0x03C215BD)
    for register, value in {1: 0x1100 + index, 2: stack, 4: stack + 32,
                            5: 1023, 6: 21, 7: 0x1169, 13: stack,
                            14: WRAPPER_RETURN}.items():
        machine.cpu.set_reg(register, value)
    machine.w32(stack + 4, LOAD_PCS[index] + 1)
    machine.w32(stack + 28, CLASSIFIER_RETURN)
    machine.write(SAMPLES, struct.pack('<HH', 1023, 1023))
    return stack


@pytest.mark.parametrize('mutation', ['inactive', 'data', 'metadata', 'code', 'arm',
    'caller', 'load-return', 'outer-return', 'mean', 'output', 'stack', 'identifier', 'samples'])
def test_guard_rejects_changed_profile_data_code_or_native_caller(abi, mutation):
    guard = abi.factory_fallback.detection_resources
    stack = getter_context(abi)
    if mutation == 'inactive': abi.factory_fallback.active = False
    elif mutation == 'data': abi.write(guard.fields[0x63][0], b'\xff\3')
    elif mutation == 'metadata':
        address, expected = abi.factory_fallback._metadata_guards[0x11]
        abi.write(address, bytes([expected[0] ^ 1]))
    elif mutation == 'code':
        address = RANGES[0][0]
        abi.write(address, bytes([abi.read(address, 1)[0] ^ 1]))
    elif mutation == 'arm': abi.cpu.branch(0x03C215BC)
    elif mutation == 'caller': abi.cpu.set_reg(14, WRAPPER_RETURN + 2)
    elif mutation == 'load-return': abi.w32(stack + 4, LOAD_PCS[0x63] + 3)
    elif mutation == 'outer-return': abi.w32(stack + 28, CLASSIFIER_RETURN + 2)
    elif mutation == 'mean': abi.cpu.set_reg(5, 1022)
    elif mutation == 'output': abi.cpu.set_reg(4, stack + 36)
    elif mutation == 'stack': abi.cpu.set_reg(13, stack + 2)
    elif mutation == 'identifier': abi.cpu.set_reg(1, 0x1161)
    elif mutation == 'samples': abi.write(SAMPLES, struct.pack('<HH', 1022, 1024))
    with pytest.raises(Trap): guard.field(0x63, length=False)
    assert guard.classifications == 0
    assert not any(guard.reads.values())


@pytest.mark.parametrize('index', [0x61, 0x69])
def test_lower_bounds_cannot_be_started_out_of_order(abi, index):
    getter_context(abi, index)
    with pytest.raises(Trap, match='lower-bound order'):
        abi.factory_fallback.detection_resources.field(index, length=False)


def test_length_metadata_does_not_authorize_consumption(abi):
    guard = abi.factory_fallback.detection_resources
    for index in FIELD_ORDER:
        guard.field(index, length=True)
    assert guard._call is None
    assert not any(guard.reads.values())
    getter_context(abi, 0x61)
    with pytest.raises(Trap, match='lower-bound order'): guard.field(0x61, length=False)


@pytest.mark.parametrize('index', [0x62, 0x60, 0x68])
def test_original_getter_still_rejects_unknown_upper_bounds(abi, index):
    handle = prepared(abi)
    abi.cpu.set_reg(13, 0x00100FC0)
    abi.cpu.set_reg(14, 0x00100001)
    abi.cpu.set_reg(0, handle)
    abi.cpu.set_reg(1, 0x1100 + index)
    abi.cpu.set_reg(2, 0x00100080)
    abi.cpu.branch(0x03C215BD)
    with pytest.raises(Trap, match=f'no typed value for resource {0x1100 + index:#06x}'):
        abi.run(1, quantum=2000)
    assert index not in ALLOWED_FIELDS[0x11]
    assert index not in DETECTION_FIELDS


@pytest.mark.parametrize('mutation', ['pointer', 'field-order', 'samples', 'output', 'result'])
def test_native_consumer_and_result_guard_detect_mid_call_corruption(abi, mutation):
    prepared(abi)
    # The guard is registered first, so corrupt at the preceding instruction.
    preceding = 0x03C20ACA if mutation in ('output', 'result') else 0x03C2185A

    def corrupt(uc, address, size, data):
        guard = abi.factory_fallback.detection_resources
        if mutation == 'pointer':
            # Wrapper POP runs next and does not replace R0.
            abi.cpu.set_reg(0, guard.fields[0x63][0] + 2)
        elif mutation == 'field-order': guard._call['pending'] = 0x61
        elif mutation == 'samples': abi.write(SAMPLES, struct.pack('<HH', 1022, 1024))
        elif mutation == 'output': abi.cpu.set_reg(4, abi.cpu.reg(4) + 1)
        elif mutation == 'result': abi.cpu.set_reg(6, 20)

    hook = abi._code_hook(corrupt, preceding)
    try:
        with pytest.raises(Trap, match='OT715 detection'): pair(abi)
    finally: abi.uc.hook_del(hook)
    assert abi.factory_fallback.detection_resources.classifications == 0
