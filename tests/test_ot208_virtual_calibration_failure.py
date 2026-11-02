"""Explicit virtual fault inputs: isolated native proof and strict opt-in."""
import hashlib
import os
import struct

import pytest

from ot208 import virtual_calibration_failure as fault
from phoneemu.errors import Trap


def request_metadata(image_hash):
    return dict(requests=1, firmware_sha256=image_hash, sequence_pending=False,
        request=dict(command=7, address=0x5000008A, width=2, pc=0x080EBC20,
                     state=0, external_table=0x08236D54))


@pytest.fixture
def context(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(fault, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    low, sram = bytearray(0x100000), bytearray(0xA000)
    low[0x459EC] = 1
    struct.pack_into('<I', sram, 0x1044, fault.SAVED_RETURN)
    struct.pack_into('<I', sram, 0x106C, fault.OUTER_RETURN)
    sram[fault.CALLER - 0x40000000:fault.CALLER - 0x40000000 + fault.CALLER_SIZE] = image[
        fault.CALLER_SOURCE - 0x08000000:fault.CALLER_SOURCE - 0x08000000 + fault.CALLER_SIZE]
    regs = {0: 0x500000A0, 1: 0, 4: 0x459EC, 5: 0x080EB305, 13: 0x40001000}
    metadata = request_metadata(fault.UNLOCKED_SHA256)
    def read(address, size):
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('fault candidate accessed an unbounded/device source')
    args = dict(memory_read=read, registers=regs.__getitem__, request_snapshot=lambda: metadata)
    policy = fault.VirtualCalibrationFailureInputs(image, enabled=True, **args)
    return dict(image=image, low=low, sram=sram, regs=regs, metadata=metadata, args=args, policy=policy)


def issue(context, index=0, **changes):
    address, pc, _ = fault.READS[index]
    args = dict(address=address, width=2, pc=pc, sp=0x40001000)
    args.update(changes)
    return context['policy'].read_override(**args)


def test_default_is_disabled_and_does_not_consult_or_supply_virtual_inputs(context):
    def unexpected(*args):
        raise AssertionError('disabled review candidate consulted runtime metadata')
    context['policy'] = fault.VirtualCalibrationFailureInputs(context['image'], memory_read=unexpected,
        registers=unexpected, request_snapshot=unexpected)
    for index in range(3):
        assert issue(context, index) is None
    assert context['policy'].snapshot()['issued_test_words'] == 0
    assert 'default strict' in context['policy'].snapshot()['selection']


def test_prior_bootstrap_reads_delegate_until_the_actual_new_request(context):
    context['metadata']['requests'] = 0
    for index in range(3):
        assert issue(context, index) is None
    assert context['policy'].snapshot()['issued_test_words'] == 0


def test_only_three_ordered_explicit_test_words_are_ever_supplied(context):
    policy = context['policy']
    assert issue(context) == 0x7FFF
    context['regs'][1] = 0x459B8
    assert issue(context, 1) == 0 and issue(context, 2) == 0
    assert policy.snapshot()['issued_test_words'] == 3 and not policy.sequence_pending
    with pytest.raises(Trap, match='already consumed'):
        issue(context)
    assert policy.read_override(0x500000D0, 2, pc=0, sp=0x40001000) is None
    assert not policy.write_override(0x5000008A, 2, 7, pc=0)
    state = policy.snapshot()
    assert 'not physical' in state['classification']
    state['values'][0]['value'] = 0
    assert policy.snapshot()['values'][0]['value'] == 0x7FFF


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(pc=0x080EB410), dict(address=0x500000B6), dict(sp=0x40001002), dict(sp=0x40009F94)])
def test_fault_words_require_exact_native_bus_sequence_and_bounded_frame(context, changes):
    with pytest.raises(Trap):
        issue(context, **changes)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('failure', ['request_command', 'source', 'shadow', 'callback',
    'state', 'cancel', 'code', 'dispatcher', 'saved_return'])
def test_unmatched_request_state_caller_and_code_never_receive_test_measurements(context, failure):
    if failure == 'request_command':
        context['metadata']['request']['command'] = 8
    elif failure in ('source', 'shadow', 'callback'):
        context['regs'][{'source': 0, 'shadow': 4, 'callback': 5}[failure]] += 2
    elif failure == 'state':
        context['low'][0x459EC] = 2
    elif failure == 'cancel':
        context['low'][0x459ED] = 1
    elif failure == 'code':
        context['image'][fault.FUNCTION - 0x08000000] ^= 1
    elif failure == 'dispatcher':
        context['sram'][fault.CALLER - 0x40000000] ^= 1
    else:
        context['sram'][0x1044] ^= 2
    with pytest.raises(Trap):
        issue(context)
    assert context['policy'].snapshot()['issued_test_words'] == 0


@pytest.mark.parametrize('option', [dict(enabled=1), dict(memory_read=None), dict(registers=None), dict(request_snapshot=None)])
def test_constructor_options_are_checked(context, option):
    with pytest.raises(ValueError):
        fault.VirtualCalibrationFailureInputs(context['image'], **(context['args'] | option))


@pytest.mark.parametrize('ro_lane', range(8))
def test_external_native_out_of_range_path_sets_state12_without_using_companion_measurements(ro_lane):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from ot208.bfe_config import BFEConfiguration
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, arm_const
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000),
                       (0x50000000, 0x1000), (0x80410000, 0x1000), (0x80500000, 0x1000)):
        cpu.mem_map(base, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(fault.CALLER, image[fault.CALLER_SOURCE - 0x08000000:
                                   fault.CALLER_SOURCE - 0x08000000 + fault.CALLER_SIZE])
    cpu.mem_write(0x40001044, struct.pack('<I', fault.SAVED_RETURN))
    cpu.mem_write(0x4000106C, struct.pack('<I', fault.OUTER_RETURN))
    cpu.mem_write(0x459EC, b'\x01\0')
    # This isolated fixture gives the saved controls explicit known inputs.
    # The live machine's unknown shadow lane is NOT released by this candidate.
    cpu.mem_write(0x45A08, struct.pack('<H', (ro_lane << 13) | 0x123))
    def reg(n):
        return cpu.reg_read(arm_const.UC_ARM_REG_SP if n == 13 else getattr(arm_const, f'UC_ARM_REG_R{n}'))
    policy = fault.VirtualCalibrationFailureInputs(image,
        memory_read=lambda address, size: bytes(cpu.mem_read(address, size)), registers=reg,
        request_snapshot=lambda: request_metadata(hashlib.sha256(image).hexdigest()), enabled=True)
    bfe, measurements, companions_read, stores = BFEConfiguration({}), [], [], []
    def read(cpu, kind, address, width, value, user):
        if address in (0x459B8, 0x459BE):
            companions_read.append((address, width))
        if 0x50000000 <= address < 0x50001000:
            pc = cpu.reg_read(arm_const.UC_ARM_REG_PC)
            result = policy.read_override(address, width, pc=pc, sp=reg(13))
            assert result is not None
            measurements.append((pc, address, width, result))
            cpu.mem_write(address, result.to_bytes(width, 'little'))
    def write(cpu, kind, address, width, value, user):
        stores.append((cpu.reg_read(arm_const.UC_ARM_REG_PC), address, width, value))
        if address >= 0x80000000:
            assert bfe.write_override(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.reg_write(arm_const.UC_ARM_REG_SP, 0x40001000)
    cpu.reg_write(arm_const.UC_ARM_REG_R4, 0x459EC)
    cpu.reg_write(arm_const.UC_ARM_REG_R5, 0x080EB305)
    cpu.reg_write(arm_const.UC_ARM_REG_R12, 0)
    cpu.emu_start(0x080EB407, 0x080EB34C, count=1000)
    assert measurements == [(pc, address, 2, value) for address, pc, value in fault.READS]
    assert bytes(cpu.mem_read(0x459EC, 1)) == b'\x0C'
    assert bytes(cpu.mem_read(0x459C8, 2)) == b'\xFF\x7F'
    assert bytes(cpu.mem_read(0x459B8, 2)) == bytes(cpu.mem_read(0x459BE, 2)) == b'\0\0'
    assert companions_read == []
    assert (0x080EB4B0, 0x80500404, 2, (ro_lane << 13) | 0x123) in stores
    assert bfe.calrcout_control_value() == 0x123
    assert policy.snapshot()['issued_test_words'] == 3
    assert 'default strict' in policy.snapshot()['selection']
