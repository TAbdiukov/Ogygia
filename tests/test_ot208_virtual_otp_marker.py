"""A disabled one-byte virtual input is separate from real OTP and its transport."""
import copy
import hashlib
import os
import struct

import pytest

from ot208 import virtual_otp_marker as virtual
from ot208.flash import NorFlash
from ot208.variant import load_unlocked, unlocked_virtual_identity
from phoneemu.errors import Trap


SP, CONFIG = 0x25874, 0x25A60
CONFIG_FIELDS = (0x55, 0x40, 10, 10, 10, 0, 0, 0)


def build_context(image, identity):
    low, live = bytearray(0x100000), bytearray(image)
    for destination, source, size in virtual.COPIED_WINDOWS:
        low[destination:destination + size] = image[source - 0x08000000:source - 0x08000000 + size]
    destination = SP + 0x90
    stack = {0x10: 0x0800010A, 0x14: 1, 0x18: 0x2D81, 0x1C: 1,
        0x20: destination, 0x24: 0x2D93, 0x28: 0x35A4, 0x2C: 1, 0x30: 10,
        0x34: destination, 0x38: 0x35A4, 0x3C: 0x081A5CDF, 0x40: 1,
        0x48: 1, 0x4C: 10, 0x50: destination, 0x54: 0x081A5C9D,
        0x5C: destination, 0x60: 1, 0x64: 0x0818DCED, 0x68: 1, 0x6C: 1,
        0x70: 10, 0x74: destination, 0x78: 1, 0x7C: CONFIG, 0x8C: 0x080D2D23}
    for offset, value in stack.items():
        struct.pack_into('<I', low, SP + offset, value)
    low[CONFIG:CONFIG + 8] = bytes(CONFIG_FIELDS)
    regs = {1: 0, 2: 0x0800010A, 3: 0x08000AA0, 4: 0x08000000,
            6: 1, 7: destination, 12: 0x08000540, 13: SP, 14: 0x2A6B, 15: virtual.READ_PC}
    flash = NorFlash(secsi_regions=((0x100, identity),), secsi_policy='independent explicit test identity')
    for offset, value in ((0xAAA, 0xAA), (0x554, 0x55), (0xAAA, 0x88)):
        flash.command(offset, 2, value)
    state, reads = flash.snapshot(), []
    def read(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x08000000, live)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('candidate accessed device/unbounded memory')
    args = dict(memory_read=read, registers=regs.__getitem__, flash_snapshot=lambda: state)
    return dict(model=virtual.VirtualOTPMarkerInput(image, enabled=True, **args), args=args,
                low=low, image=live, regs=regs, flash=flash, state=state, reads=reads, stack=stack)


@pytest.fixture
def context(monkeypatch):
    image, identity = b'\xA5' * 0x400000, b'0123456789'
    monkeypatch.setattr(virtual, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    monkeypatch.setattr(virtual, 'unlocked_virtual_identity', lambda value: identity)
    return build_context(image, identity)


def issue(context, **changes):
    args = dict(offset=virtual.OFFSET, width=1, pc=virtual.READ_PC, sp=SP)
    args.update(changes)
    return context['model'].read_override(**args)


def test_default_disabled_never_consults_runtime_state_or_supplies_a_byte(context):
    def unexpected(*args): raise AssertionError('disabled candidate consulted runtime state')
    model = virtual.VirtualOTPMarkerInput(context['image'], memory_read=unexpected,
                                         registers=unexpected, flash_snapshot=unexpected)
    assert model.read_override(0x10A, 1, pc=virtual.READ_PC, sp=SP) is None
    assert model.snapshot()['issued_test_inputs'] == 0
    assert 'default strict' in model.snapshot()['selection']
    with pytest.raises(AttributeError): model.enabled = True


def test_exact_one_byte_is_known_virtual_input_without_mutating_ram_flash_or_regions(context):
    before = bytes(context['low']), bytes(context['image']), copy.deepcopy(context['state'])
    assert issue(context) == 0xFF
    assert not context['model'].sequence_pending
    assert (bytes(context['low']), bytes(context['image']), context['state']) == before
    snapshot = context['model'].snapshot()
    assert snapshot['issued_test_inputs'] == 1 and snapshot['frame_sp'] == SP
    assert snapshot['physical_otp'] == 'UNKNOWN' and not snapshot['recovered_factory_data']
    assert not snapshot['region_mutation']
    assert all(address < 0x100000 or 0x08000000 <= address < 0x08400000
               for address, size in context['reads'])
    with pytest.raises(Trap, match='only one exact first-use'): issue(context)


@pytest.mark.parametrize('changes', [dict(offset=0x109), dict(offset=0x10B), dict(offset=0x1FF),
                                     dict(pc=virtual.READ_PC - 2), dict(pc=0x080D2D28)])
def test_all_other_bytes_or_callers_delegate_without_runtime_inspection(context, changes):
    assert issue(context, **changes) is None
    assert context['reads'] == [] and context['model'].snapshot()['issued_test_inputs'] == 0
    with pytest.raises(Trap, match='Unknown essential OT208 SecSi byte'):
        context['flash'].read_override(0x10A, 1)


@pytest.mark.parametrize('changes', [dict(width=2), dict(width=4), dict(width=True),
    dict(offset=float(virtual.OFFSET)), dict(pc=float(virtual.READ_PC)), dict(sp=None),
    dict(sp=True), dict(sp=SP + 2), dict(sp=0x50000000), dict(sp=0xFFFF0)])
def test_exact_access_types_width_and_bounded_low_ram_frame_are_required(context, changes):
    with pytest.raises(Trap): issue(context, **changes)
    assert context['model'].snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('register', [1, 2, 3, 4, 6, 7, 12, 13, 14, 15])
def test_loop_register_and_return_provenance_is_exact(context, register):
    context['regs'][register] += 1
    with pytest.raises(Trap): issue(context)
    assert context['model'].snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('offset', [0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C,
    0x30, 0x34, 0x38, 0x3C, 0x40, 0x48, 0x4C, 0x50, 0x54, 0x5C, 0x60, 0x64,
    0x68, 0x6C, 0x70, 0x74, 0x78, 0x8C])
def test_every_saved_device_offset_length_destination_and_caller_word_is_bound(context, offset):
    context['low'][SP + offset] ^= 1
    with pytest.raises(Trap, match='caller-frame chain'): issue(context)
    assert context['model'].snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('address,size', virtual.NATIVE_WINDOWS)
def test_each_live_native_wrapper_and_consumer_including_tail_is_checked(context, address, size):
    context['image'][address - 0x08000000 + size - 1] ^= 1
    with pytest.raises(Trap, match='consumer/wrapper code'): issue(context)


@pytest.mark.parametrize('which', ['copy', 'source'])
@pytest.mark.parametrize('address,source,size', virtual.COPIED_WINDOWS)
def test_copied_reader_and_dispatcher_code_and_literals_stay_native(context, which, address, source, size):
    if which == 'copy': context['low'][address + size - 1] ^= 1
    else: context['image'][source - 0x08000000 + size - 1] ^= 1
    with pytest.raises(Trap, match='copied SecSi'): issue(context)


@pytest.mark.parametrize('failure', ['state', 'exit', 'entries', 'missing_history', 'entry_width',
    'entry_value', 'entry_order', 'extra_region', 'identity_hash', 'local', 'config', 'config_pointer'])
def test_native_entry_prior_identity_and_validation_fields_fail_closed(context, failure):
    if failure == 'state': context['state']['state'] = 'ARRAY'
    elif failure == 'exit': context['state']['state'] = 'AMD_SECSI_EXIT'
    elif failure == 'entries': context['state']['secsi']['entries'] = 0
    elif failure == 'missing_history': context['state']['recent_commands'] = []
    elif failure == 'entry_width': context['state']['recent_commands'][-1]['width'] = True
    elif failure == 'entry_value': context['state']['recent_commands'][-1]['value'] = 0x90
    elif failure == 'entry_order': context['state']['recent_commands'].reverse()
    elif failure == 'extra_region': context['state']['secsi']['regions'].append(dict(offset=0x10A, length=1))
    elif failure == 'identity_hash': context['state']['secsi']['regions'][0]['sha256'] = 'wrong'
    elif failure == 'local': context['low'][SP + 0x90] = 1
    elif failure == 'config': context['low'][CONFIG] ^= 1
    elif failure == 'config_pointer': struct.pack_into('<I', context['low'], SP + 0x7C, 0x50000000)
    with pytest.raises(Trap): issue(context)
    assert context['model'].snapshot()['issued_test_inputs'] == 0


@pytest.mark.parametrize('option,value', [('enabled', 1), ('memory_read', None),
    ('registers', 0), ('flash_snapshot', {})])
def test_constructor_requires_explicit_typed_selection_and_callbacks(context, option, value):
    args = dict(context['args'], enabled=True)
    args[option] = value
    with pytest.raises(ValueError): virtual.VirtualOTPMarkerInput(context['image'], **args)


def test_wrong_image_rejected_before_runtime_callbacks(context):
    image = bytearray(context['image'])
    image[-1] ^= 1
    with pytest.raises(ValueError, match='image identity mismatch'):
        virtual.VirtualOTPMarkerInput(image, **context['args'])


@pytest.fixture
def native_context():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    image = load_unlocked(path)[0].data
    return build_context(image, unlocked_virtual_identity(image))


def test_all_256_explicit_native_consumer_inputs_assert_only_for_zero(native_context):
    """Hypothetical isolated inputs, without running a device or patching code."""
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
    import unicorn.arm_const as arm
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0, 0x100000)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0, bytes(native_context['low']))
    cpu.mem_write(0x08000000, bytes(native_context['image']))
    boundary = [None]
    def stop(cpu, pc, size, user):
        if pc in (0x080D2D6C, 0x080CCAA4):
            boundary[0] = pc
            cpu.emu_stop()
    cpu.hook_add(UC_HOOK_CODE, stop)
    for value in range(256):
        boundary[0] = None
        cpu.mem_write(SP + 0x90, bytes([value]))
        cpu.reg_write(arm.UC_ARM_REG_SP, SP + 0x90)
        cpu.reg_write(arm.UC_ARM_REG_R4, CONFIG)
        cpu.reg_write(arm.UC_ARM_REG_R0, 0)  # Successful transport, actual config unchanged.
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x33)
        cpu.emu_start(0x080D2D23, 0, count=100)
        assert boundary[0] == (0x080CCAA4 if value == 0 else 0x080D2D6C)
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == bytes(native_context['image'])


def test_real_copied_byte_loop_receives_only_ff_and_native_store_does_not_expand_secsi(native_context):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0, 0x100000)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0, bytes(native_context['low']))
    cpu.mem_write(0x08000000, bytes(native_context['image']))
    register_ids = {n: getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)}
    register_ids.update({13: arm.UC_ARM_REG_SP, 14: arm.UC_ARM_REG_LR, 15: arm.UC_ARM_REG_PC})
    for n, value in native_context['regs'].items(): cpu.reg_write(register_ids[n], value)
    model = virtual.VirtualOTPMarkerInput(native_context['image'], memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(register_ids[n]), flash_snapshot=native_context['flash'].snapshot,
        enabled=True)
    original = bytes(cpu.mem_read(0x0800010A, 1))
    restores, writes = [], []
    def read(cpu, access, address, width, value, user):
        assert (address, width) == (0x0800010A, 1)
        result = model.read_override(address - 0x08000000, width,
                                    pc=cpu.reg_read(arm.UC_ARM_REG_PC), sp=SP)
        assert result == 0xFF
        cpu.mem_write(address, bytes([result]))
        restores.append(True)
    def code(cpu, pc, size, user):
        if pc == 0x2A8A:
            cpu.mem_write(0x0800010A, original)  # Same temporary-view restoration as the bus.
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x0800010A, end=0x0800010A)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, access, a, w, v, user: writes.append((a, w, v)))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x800000F3)
    cpu.emu_start(0x2A89, 0x2A92, count=20)
    assert restores == [True] and writes == [(SP + 0x90, 1, 0xFF)]
    assert bytes(cpu.mem_read(SP + 0x90, 1)) == b'\xFF'
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == bytes(native_context['image'])
    assert native_context['flash'].snapshot()['secsi']['regions'] == native_context['state']['secsi']['regions']
    with pytest.raises(Trap, match='Unknown essential OT208 SecSi byte'):
        native_context['flash'].read_override(0x10A, 1)
