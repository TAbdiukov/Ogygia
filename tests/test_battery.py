"""Native battery ADC scope, architecture and external-firmware regressions."""
import os
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR

from w5200.battery import NativeBatteryAdc
from w5200.cpu import UnicornCPU


@pytest.fixture
def rig():
    cpu = UnicornCPU(arm7_unaligned=False, native_hooks='python')
    base = 0x01000000
    cpu.uc.mem_map(base, 0x60000)
    cpu.uc.mem_map(0x08000000, 0x200000)
    for offset, data in ((NativeBatteryAdc.REQUEST_OFFSET, NativeBatteryAdc.REQUEST_BYTES),
                         (NativeBatteryAdc.CALLER_OFFSET, NativeBatteryAdc.CALLER_BYTES),
                         (NativeBatteryAdc.COMPLETION_OFFSET, NativeBatteryAdc.COMPLETION_BYTES),
                         (NativeBatteryAdc.GAUGE_OFFSET, NativeBatteryAdc.GAUGE_BYTES)):
        cpu.uc.mem_write(base + offset, data)
    cpu.uc.mem_write(NativeBatteryAdc.CALIBRATION_ADDRESS,
                     b''.join(value.to_bytes(2, 'little') for value in (509, 368, 338, 302)))
    pointer = 0x0804000c
    header = bytearray(12)
    header[4:6] = bytes((9, 8))
    header[8:12] = bytes.fromhex('04002f1a')
    cpu.uc.mem_write(pointer - 12, bytes(header) + bytes.fromhex('090b0008'))
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xa00000b3)
    cpu.uc.reg_write(UC_ARM_REG_SPSR, 0x600000d3)
    for index in range(13):
        cpu.set_reg(index, 0x77000000 + index)
    cpu.set_reg(0, pointer)
    cpu.set_reg(13, 0x08010000)
    cpu.uc.mem_write(cpu.reg(13) - 256, bytes([0xa5]) * 512)
    cpu.set_reg(14, (base + NativeBatteryAdc.RETURN_OFFSET) | 1)
    start = base + NativeBatteryAdc.REQUEST_OFFSET
    cpu.branch(start | 1)
    events = []
    machine = SimpleNamespace(cpu=cpu, uc=cpu.uc, code_base=base, milestones={},
                              read=lambda address, size: bytes(cpu.uc.mem_read(address, size)),
                              callbacks=SimpleNamespace(_safe_context=lambda: {'logical_id': 8}),
                              config={'battery': {'full': True},
                                      'memory': {'ram_base': 0x08000000, 'ram_size': 0x200000}},
                              trace=lambda category, event, **fields: events.append((category, event, fields)))
    policy = NativeBatteryAdc(machine)
    result = SimpleNamespace(cpu=cpu, machine=machine, policy=policy, start=start,
                             pointer=pointer, events=events)
    yield result
    policy.close()


@pytest.mark.parametrize('recipient,token', [(9, 2048), (8, 0)])
def test_battery_tail_call_preserves_stack_flags_and_native_return(rig, recipient, token):
    cpu, m = rig.cpu, rig.machine
    cpu.uc.mem_write(rig.pointer - 8, bytes([recipient]))
    cpu.uc.mem_write(rig.pointer, bytes([recipient, 11]) + token.to_bytes(2, 'little'))
    before = cpu.snapshot()
    memory = m.read(0x08000000, 0x200000)
    stores = []
    cpu.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, address, size, value, user: stores.append(address))
    completion = m.code_base + NativeBatteryAdc.COMPLETION_OFFSET
    cpu.uc.hook_add(UC_HOOK_CODE, lambda uc, address, size, user: uc.emu_stop(),
                    begin=completion, end=completion)
    cpu.run(8)
    expected = dict(registers=list(before['registers']), cpsr=before['cpsr'])
    expected['registers'][:4] = [509, 11, recipient, token]
    expected['registers'][15] = completion
    assert cpu.snapshot() == expected
    assert cpu.uc.reg_read(UC_ARM_REG_SPSR) == 0x600000d3
    assert stores == [] and m.read(0x08000000, 0x200000) == memory
    assert rig.policy.snapshot()['counts'] == {'battery_samples': 1}


def test_full_sample_uses_external_image_calibration(rig):
    rig.cpu.uc.mem_write(NativeBatteryAdc.CALIBRATION_ADDRESS, (600).to_bytes(2, 'little'))
    rig.policy._request(rig.cpu.uc, rig.start, 2, None)
    assert rig.cpu.reg(0) == 600


def test_disabled_battery_executes_original_request_prologue(rig):
    rig.policy.enabled = False
    sp = rig.cpu.reg(13)
    rig.cpu.run(1)
    assert rig.cpu.reg(15) == rig.start + 2
    assert rig.cpu.reg(13) == sp - 16
    assert rig.policy.snapshot()['counts'] == {}


@pytest.mark.parametrize('mutation', [
    'arm', 'caller', 'request_code', 'caller_code', 'completion_code', 'gauge_code',
    'unsafe_context', 'other_task', 'non_ram_pointer', 'other_channel',
    'other_recipient', 'other_token', 'message_source', 'message_destination',
    'message_event', 'message_length', 'zero_calibration', 'reversed_thresholds',
    'sample_below_full', 'sample_outside_adc',
])
def test_other_requests_and_invalid_fingerprints_execute_original_code(rig, mutation):
    cpu, m = rig.cpu, rig.machine
    if mutation == 'arm': cpu.uc.reg_write(UC_ARM_REG_CPSR, cpu.cpsr & ~0x20)
    elif mutation == 'caller': cpu.set_reg(14, cpu.reg(14) + 2)
    elif mutation.endswith('_code'):
        offset = {'request_code': NativeBatteryAdc.REQUEST_OFFSET,
                  'caller_code': NativeBatteryAdc.CALLER_OFFSET,
                  'completion_code': NativeBatteryAdc.COMPLETION_OFFSET,
                  'gauge_code': NativeBatteryAdc.GAUGE_OFFSET}[mutation]
        cpu.uc.mem_write(m.code_base + offset, bytes(2))
    elif mutation == 'unsafe_context': m.callbacks._safe_context = lambda: None
    elif mutation == 'other_task': m.callbacks._safe_context = lambda: {'logical_id': 64}
    elif mutation == 'non_ram_pointer': cpu.set_reg(0, 0xfffffff0)
    elif mutation == 'other_channel': cpu.uc.mem_write(rig.pointer + 1, b'\x01')
    elif mutation == 'other_recipient': cpu.uc.mem_write(rig.pointer, b'\x40')
    elif mutation == 'other_token': cpu.uc.mem_write(rig.pointer + 2, b'\x01')
    elif mutation == 'message_source': cpu.uc.mem_write(rig.pointer - 8, b'\x08')
    elif mutation == 'message_destination': cpu.uc.mem_write(rig.pointer - 7, b'\x09')
    elif mutation == 'message_event': cpu.uc.mem_write(rig.pointer - 2, b'\x30')
    elif mutation == 'message_length': cpu.uc.mem_write(rig.pointer - 4, b'\x08')
    elif mutation == 'zero_calibration': cpu.uc.mem_write(NativeBatteryAdc.CALIBRATION_ADDRESS, bytes(8))
    elif mutation == 'reversed_thresholds': cpu.uc.mem_write(NativeBatteryAdc.CALIBRATION_ADDRESS + 4, (400).to_bytes(2, 'little'))
    elif mutation == 'sample_below_full': cpu.uc.mem_write(NativeBatteryAdc.CALIBRATION_ADDRESS, (370).to_bytes(2, 'little'))
    elif mutation == 'sample_outside_adc': cpu.uc.mem_write(NativeBatteryAdc.CALIBRATION_ADDRESS, (1024).to_bytes(2, 'little'))
    before = cpu.snapshot()
    memory = m.read(0x08000000, 0x200000)
    rig.policy._request(cpu.uc, rig.start, 2, None)
    assert cpu.snapshot() == before and m.read(0x08000000, 0x200000) == memory
    assert rig.policy.snapshot()['counts'] == {'outside_policy': 1}


@pytest.mark.skipif(not os.environ.get('W5200_FIRMWARE'),
                    reason='Set W5200_FIRMWARE to an external runtime firmware image')
def test_original_firmware_averages_full_battery_and_updates_its_gui(tmp_path):
    from w5200.config import load_config
    from w5200.machine import Machine
    from w5200.trace import Trace
    config = load_config()
    config['nvram'].update(path=None, fresh=True)
    config['sim']['inserted'] = True
    config['battery'] = {'full': True}
    trace = Trace(tmp_path, 'battery,lcd')
    machine = Machine(os.environ['W5200_FIRMWARE'], config, trace)
    assert isinstance(machine.battery, NativeBatteryAdc)
    observations = []
    original = machine.native_message_received
    def received(task, message):
        if task in (9, 64) and message.get('event') in (0x1a30, 0x1a6c):
            observations.append(dict(task=task, **message))
        original(task, message)
    machine.native_message_received = received
    try:
        for _ in range(75):
            assert machine.run(100) == 'budget_exhausted'
            if machine.battery.snapshot()['native_gauge_level'] == 3:
                break
        state = machine.battery.snapshot()
        assert state['native_gauge_level'] == 3
        assert state['counts']['battery_samples'] >= 18
        assert machine.virtual_ticks < 750
        assert int.from_bytes(machine.read(0x080082d4, 2), 'little') >= 371
        assert machine.read(0x080082de, 1) == b'\x03'
        assert any(row['task'] == 9 and row['event'] == 0x1a30
                   and row['payload_prefix'][0:2] == '0b'
                   and row['payload_prefix'][4:8] == 'fd01' for row in observations)
        assert any(row['task'] == 64 and row['event'] == 0x1a6c
                   and row['payload_prefix'][:4] == '0903' for row in observations)
        assert machine.milestones['scatterload'] and machine.milestones['gui_loop']
        assert not machine.battery.snapshot()['counts'].get('outside_policy')
    finally:
        machine.snapshot('battery_regression')
        machine.audio.close()
        trace.close()
