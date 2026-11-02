"""Finite native parameter stores never become DSP-produced responses."""
import hashlib
import os
import struct

import pytest

from ot208 import dsp_configuration as config
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


def completed_peer():
    return dict(firmware_sha256=config.UNLOCKED_SHA256, phase='complete', completed_control_exchange=True,
                consumed_patch_records=44, post_ready_table_records=129, post_ready_table_applied=129,
                post_ready_table_complete=True, post_ready_table_sha256=config.POST_TABLE_SHA256)


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    values = tuple(0x100 + 17 * index for index in range(12))
    for (_, _, source), value in zip(config.WRITE_CONTRACT, values):
        struct.pack_into('<H', image, source - 0x08000000, value)
    struct.pack_into('<I', image, 0x26DE30, 0xFFEEDDCC)
    struct.pack_into('<H', image, 0x26EA64, 0x1234)
    for index, address in enumerate((0x8030000C, 0x8032000C, 0x58000040)):
        struct.pack_into('<IH2x', image, 0x26DEB8 + 8 * index, address, 0)
    monkeypatch.setattr(config, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    sram = bytearray(0xA000)
    struct.pack_into('<I', sram, 0x1004, 0x0819758F)
    struct.pack_into('<I', sram, 0x102C, 0x0819800F)
    sram[0x2B68:0x2BA8] = image[0x27F0F8:0x27F138]
    low = bytearray(0x100000)
    struct.pack_into('<I', low, 0x7324, 0x12345678)
    low[0xB9E32:0xB9E36] = bytes.fromhex('7799827f')
    state = completed_peer()
    reads = []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('parameter helper attempted a device/unknown memory read')
    helper = config.DSPNativeConfiguration(image, memory_read=read, peer_snapshot=lambda: state)
    return dict(helper=helper, image=image, values=values, low=low, sram=sram, state=state, reads=reads, read=read)


def store(fixture, index=0, **changes):
    pc, destination, _ = config.WRITE_CONTRACT[index]
    arguments = dict(address=destination, width=2, value=fixture['values'][index], pc=pc, r1=0, sp=0x40001000)
    arguments.update(changes)
    return fixture['helper'].write_override(**arguments)


def test_only_complete_ordered_external_parameter_words_are_retained(fixture):
    helper = fixture['helper']
    for index, (_, destination, _) in enumerate(config.WRITE_CONTRACT):
        with pytest.raises(Trap, match='no prior MCU-authored'):
            helper.read_override(destination, 2)
        assert store(fixture, index)
        assert helper.read_override(destination, 2) == fixture['values'][index]
    state = helper.snapshot()
    assert state['writes'] == 12 and state['complete']
    assert state['parameter_sha256'] == hashlib.sha256(struct.pack('<12H', *fixture['values'])).hexdigest()
    assert state['parameter_algorithm_meaning'] == 'UNKNOWN'
    assert state['acknowledgements_and_algorithm_outputs'] == 'unsupported'
    with pytest.raises(Trap, match='repeated'):
        store(fixture)
    assert not any(0x50000000 <= address < 0x70000000 for address, _ in fixture['reads'])


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(value=True),
    dict(value=0x10000), dict(value=0xFFFF), dict(pc=0x08197880), dict(r1=1), dict(r1=None),
    dict(sp=0x40001002), dict(sp=0x50000000), dict(sp=None)])
def test_unknown_widths_values_callers_indices_and_stack_frames_cannot_advance(fixture, changes):
    with pytest.raises(Trap):
        store(fixture, **changes)
    assert fixture['helper'].index == 0 and fixture['helper'].registers == {}


@pytest.mark.parametrize('target', ['helper', 'caller', 'table', 'saved_return', 'peer', 'post_table'])
def test_admission_requires_unchanged_native_sources_and_completed_peer(fixture, target):
    if target in ('helper', 'caller', 'table'):
        offset = dict(helper=0x197868, caller=0x197588, table=0x26E3C0)[target]
        fixture['image'][offset] ^= 1
    elif target == 'saved_return':
        fixture['sram'][0x1004] ^= 2
    elif target == 'peer':
        fixture['state']['phase'] = 'initial_ready'
    else:
        fixture['state']['post_ready_table_applied'] = 128
    with pytest.raises(Trap):
        store(fixture)
    assert fixture['helper'].index == 0


@pytest.mark.parametrize('failure', ['order', 'frame', 'source', 'instruction'])
def test_each_later_word_keeps_the_same_frame_code_and_source_provenance(fixture, failure):
    store(fixture)
    index, changes = 1, {}
    if failure == 'order':
        index = 2
    elif failure == 'frame':
        changes['sp'] = 0x40002000
    elif failure == 'source':
        source = config.WRITE_CONTRACT[1][2] - 0x08000000
        fixture['image'][source] ^= 1
    else:
        instruction = config.WRITE_CONTRACT[1][0] - 0x08000000
        fixture['image'][instruction] ^= 1
    with pytest.raises(Trap):
        store(fixture, index, **changes)
    assert fixture['helper'].index == 1


def test_unknown_status_algorithm_ports_and_unobserved_reset_values_remain_unowned(fixture):
    helper = fixture['helper']
    for address in (0x50000000, 0x58000000, 0x58000002, 0x58000052, 0x60100000):
        assert helper.read_override(address, 2) is None
        assert not helper.write_override(address, 2, 0, pc=0, r1=0, sp=0x40001000)
    with pytest.raises(Trap, match='halfword'):
        helper.read_override(0x5800004A, 4)


def test_image_identity_is_required(fixture):
    with pytest.raises(ValueError, match='identity mismatch'):
        config.DSPNativeConfiguration(fixture['image'][:-1], memory_read=fixture['read'], peer_snapshot=lambda: {})


PARENT_VALUES = (0xDDCC, 0x1234, 0x40, 0x40, 0x5678, 0x1234, 7, 0x9977, 0xFF82,
                 0x7F, 7, 0x9977, 0xFF82, 0x7F, 0, 0, 0, 13)


def initial_helper(fixture):
    for index in range(12):
        store(fixture, index)


def parent_store(fixture, index, *, read=True, **changes):
    helper = fixture['helper']
    sp = 0x40001008 if index < 14 else 0x40001000
    if index == 14:
        struct.pack_into('<I', fixture['sram'], 0x1004, 0x081976A5)
    if read:
        for pc, address, at_index in config.PARENT_READS:
            if at_index == index:
                assert helper.read_override(address, 2, pc=pc, sp=sp) == 0
    pc, address = config.PARENT_STORES[index]
    arguments = dict(address=address, width=2, value=PARENT_VALUES[index], pc=pc, sp=sp)
    arguments.update(changes)
    return helper.write_override(**arguments)


def test_parent_stage_preserves_rom_ram_signed_bytes_and_only_observed_rmw_inputs(fixture):
    initial_helper(fixture)
    helper = fixture['helper']
    for index, (_, address) in enumerate(config.PARENT_STORES):
        assert parent_store(fixture, index)
        assert helper.read_override(address, 2) == PARENT_VALUES[index]
    state = helper.snapshot()
    assert state['parent_configuration_complete'] and state['parent_writes'] == 18
    assert state['parent_rmw_reads'] == 3
    assert helper.read_override(0x60100000, 2) is None
    with pytest.raises(Trap, match='early or repeated'):
        parent_store(fixture, 0)


def test_earlier_peer_table_stores_and_readbacks_delegate_without_consuming_parent_stage(fixture):
    helper = fixture['helper']
    assert not helper.write_override(0x8030000C, 2, 0, pc=0x0819757E)
    assert helper.read_override(0x8030000C, 2, pc=0x0819757E) is None
    assert helper.parent_index == 0
    with pytest.raises(Trap, match='early or repeated'):
        parent_store(fixture, 0)


@pytest.mark.parametrize('failure', ['source', 'caller', 'width', 'value', 'frame', 'order'])
def test_parent_stage_admission_is_bound_to_live_native_sources_and_frame(fixture, failure):
    initial_helper(fixture)
    changes, index = {}, 0
    if failure == 'source':
        fixture['image'][0x26DE30] ^= 1
    elif failure == 'caller':
        fixture['sram'][0x102C] ^= 2
    elif failure == 'width':
        changes['width'] = 4
    elif failure == 'value':
        changes['value'] = 0
    elif failure == 'frame':
        changes['sp'] = 0x40002000
    else:
        index = 1
    with pytest.raises(Trap):
        parent_store(fixture, index, **changes)
    assert fixture['helper'].parent_index == 0


@pytest.mark.parametrize('index', [2, 3, 14])
def test_parent_rmw_needs_its_actual_prior_read_and_cannot_invent_unknown_prior_data(fixture, index):
    initial_helper(fixture)
    for previous in range(index):
        parent_store(fixture, previous)
    with pytest.raises(Trap, match='lacks its read|lack the bounded prior read'):
        parent_store(fixture, index, read=False)
    pc, address, _ = next(item for item in config.PARENT_READS if item[2] == index)
    del fixture['helper']._post_values[address]
    with pytest.raises(Trap, match='no validated prior'):
        fixture['helper'].read_override(address, 2, pc=pc,
            sp=0x40001008 if index < 14 else 0x40001000)


@pytest.mark.parametrize('failure', ['copied_code', 'copied_caller', 'nonzero_mode'])
def test_copied_mode_setter_remains_exact_and_nonzero_modes_stay_unsupported(fixture, failure):
    initial_helper(fixture)
    for index in range(14):
        parent_store(fixture, index)
    struct.pack_into('<I', fixture['sram'], 0x1004, 0x081976A5)
    if failure == 'copied_code':
        fixture['sram'][0x2B68] ^= 1
    elif failure == 'copied_caller':
        fixture['sram'][0x1004] ^= 2
    else:
        fixture['low'][0xBB42A] = 2
    with pytest.raises(Trap):
        fixture['helper'].read_override(0x58000040, 2, pc=0x40002B6C, sp=0x40001000)
    assert fixture['helper'].parent_index == 14


def test_real_external_native_helper_executes_its_twelve_original_stores():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (0x58000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    cpu.reg_write(UC_ARM_REG_R0, 0)
    cpu.reg_write(UC_ARM_REG_SP, 0x40005000)
    cpu.reg_write(UC_ARM_REG_LR, 0x0819758F)
    helper = config.DSPNativeConfiguration(image.data, memory_read=cpu.mem_read, peer_snapshot=completed_peer)
    stores, device_reads = [], []
    def written(cpu, access, address, width, value, user):
        if 0x58000000 <= address < 0x58001000:
            assert helper.write_override(address, width, value, pc=cpu.reg_read(UC_ARM_REG_PC),
                                          r1=cpu.reg_read(UC_ARM_REG_R1), sp=cpu.reg_read(UC_ARM_REG_SP))
            stores.append((address, width, value))
    def read(cpu, access, address, width, value, user):
        if 0x58000000 <= address < 0x58001000:
            device_reads.append((address, width))
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.emu_start(0x08197869, 0x0819758E, count=1000)
    assert helper.snapshot()['complete'] and not device_reads
    assert [value for _, _, value in stores] == [0x7F, 0x7F, 0, 0x6404, 0, 0, 0, 0x7F, 0x7F, 0, 0, 0]
    assert [(destination, 2) for _, destination, _ in config.WRITE_CONTRACT] == [(a, width) for a, width, _ in stores]
    post_destinations = {struct.unpack_from('<I', image.data, 0x26DEB8 + 8 * index)[0] for index in range(129)}
    assert not post_destinations & {address for _, address, _ in config.WRITE_CONTRACT}


def test_real_external_parent_executes_remaining_native_configuration_then_reaches_unknown_read():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_SP, UC_ARM_REG_PC
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000),
                          (0x50000000, 0x1000), (0x58000000, 0x1000),
                          (0x80300000, 0x1000), (0x80320000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_write(0x40002B68, image.data[0x27F0F8:0x27F138])
    cpu.mem_write(0x40005024, struct.pack('<I', 0x0819800F))
    cpu.mem_write(0x7324, struct.pack('<I', 0x12345678))
    cpu.mem_write(0xB9E32, bytes.fromhex('7799827f'))
    cpu.reg_write(UC_ARM_REG_SP, 0x40005000)
    helper = config.DSPNativeConfiguration(image.data, memory_read=cpu.mem_read, peer_snapshot=completed_peer)
    device_reads, device_writes = [], []
    def written(cpu, access, address, width, value, user):
        if address >= 0x50000000:
            assert helper.write_override(address, width, value, pc=cpu.reg_read(UC_ARM_REG_PC),
                r1=cpu.reg_read(UC_ARM_REG_R1), sp=cpu.reg_read(UC_ARM_REG_SP))
            device_writes.append((address, width, value))
    def read(cpu, access, address, width, value, user):
        if address >= 0x50000000:
            expected = helper.read_override(address, width, pc=cpu.reg_read(UC_ARM_REG_PC),
                                            sp=cpu.reg_read(UC_ARM_REG_SP))
            assert int.from_bytes(cpu.mem_read(address, width), 'little') == expected
            device_reads.append((address, width))
    def step(cpu, address, width, user):
        if address == 0x081976A6:
            cpu.emu_stop()  # Stop before executing the unknown DSP data read.
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_CODE, step)
    cpu.emu_start(0x08197589, 0, count=2000)
    assert helper.snapshot()['parent_configuration_complete']
    assert len(device_writes) == 30 and len(device_reads) == 3
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x081976A6


def audio_proofs(image, read):
    """Independent completed-stage fixtures, without device/reset memory."""
    audio = dict(firmware_sha256=config.UNLOCKED_SHA256, writes=18, expected_writes=18,
                 complete=True, native_index=0,
                 parameter_sha256=hashlib.sha256(struct.pack('<H', 2) + image[0x2370D4:0x2370F6]).hexdigest())
    offset = config.BRIDGE_SOURCE - 0x08000000
    bridge = dict(firmware_sha256=config.UNLOCKED_SHA256, writes=31, expected_writes=31, complete=True,
                  source=config.BRIDGE_SOURCE, destination=config.BRIDGE_DESTINATION,
                  captured_sha256_le16=hashlib.sha256(image[offset:offset + 62]).hexdigest(),
                  ram_copies_complete=True, rom_copies_complete=True, total_writes=280)
    bridge['ram_copies'] = [dict(name=name, source=source, destination=destination, writes=45,
        expected_writes=45, complete=True, captured_sha256_le16=hashlib.sha256(read(source, 90)).hexdigest())
        for name, source, destination, _ in config.RAM_COPIES]
    bridge['rom_copies'] = [dict(name=name, source=source, destination=destination, writes=count,
        expected_writes=count, complete=True,
        captured_sha256_le16=hashlib.sha256(image[source - 0x08000000:source - 0x08000000 + 2 * count]).hexdigest())
        for name, source, destination, count, _ in config.ROM_COPIES]
    return audio, bridge


def completed_audio(fixture):
    initial_helper(fixture)
    for index in range(18):
        parent_store(fixture, index)
    struct.pack_into('<I', fixture['sram'], 0x2014, config.AUDIO_RETURN)
    audio, bridge = audio_proofs(fixture['image'], fixture['read'])
    fixture['audio'], fixture['bridge'] = audio, bridge
    fixture['helper'].configure_audio_interrupts(audio_snapshot=lambda: audio, bridge_snapshot=lambda: bridge)
    return fixture['helper']


def audio_store(fixture, index=0, **changes):
    arguments = dict(address=config.AUDIO_INTERRUPT_REGISTER, width=2, value=(0x50, 0x70)[index],
                     pc=config.AUDIO_INTERRUPT_WRITES[index], sp=0x40002000)
    arguments.update(changes)
    return fixture['helper'].write_override(**arguments)


def test_audio_interrupt_controls_retain_two_distinct_causal_enables_without_generating_results(fixture):
    helper = completed_audio(fixture)
    before = helper.snapshot()
    for index, expected in enumerate((0x40, 0x50)):
        assert helper.read_override(config.AUDIO_INTERRUPT_REGISTER, 2,
            pc=config.AUDIO_INTERRUPT_READS[index], sp=0x40002000) == expected
        assert audio_store(fixture, index)
    state = helper.snapshot()
    for key in ('writes', 'complete', 'parent_writes', 'parent_rmw_reads', 'parent_configuration_complete',
                'parameter_sha256'):
        assert state[key] == before[key]
    assert state['audio_interrupt_enable_writes'] == 2
    assert state['audio_interrupt_enable_reads'] == 2
    assert state['audio_interrupt_enables_complete']
    assert helper.read_override(config.AUDIO_INTERRUPT_REGISTER, 2) == 0x70
    for address in (0x80320004, 0x80320008, 0x80320010, 0x60100000):
        assert helper.read_override(address, 2) is None
        assert not helper.write_override(address, 2, 0, pc=0)
    with pytest.raises(Trap, match='repeated/out of order'):
        audio_store(fixture)


def test_audio_first_store_can_use_existing_known_value_when_native_read_already_completed(fixture):
    helper = completed_audio(fixture)
    assert audio_store(fixture)
    assert helper.audio_interrupt_reads == 0 and helper.audio_interrupt_writes == 1


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(value=True),
    dict(value=0x51), dict(value=0x70), dict(sp=None), dict(sp=0x50000000), dict(sp=0x40002002)])
def test_audio_enable_width_value_and_frame_guards_do_not_change_known_state(fixture, changes):
    helper = completed_audio(fixture)
    with pytest.raises(Trap):
        audio_store(fixture, **changes)
    assert helper.audio_interrupt_writes == 0
    assert helper.registers[config.AUDIO_INTERRUPT_REGISTER] == 0x40


@pytest.mark.parametrize('failure', ['bootstrap', 'parent', 'unconfigured', 'audio', 'bridge', 'ram_hash',
    'ram_source', 'rom_hash', 'rom_source', 'helper', 'caller', 'saved_lr', 'prior', 'order'])
def test_audio_enable_requires_all_prior_native_provenance(fixture, failure):
    helper = completed_audio(fixture)
    index = 0
    if failure == 'bootstrap':
        helper.index = 11
    elif failure == 'parent':
        helper.parent_index = 17
    elif failure == 'unconfigured':
        helper._audio_snapshot = None
    elif failure == 'audio':
        fixture['audio']['writes'] = 17
    elif failure == 'bridge':
        fixture['bridge']['total_writes'] = 279
    elif failure in ('ram_hash', 'rom_hash'):
        fixture['bridge']['ram_copies' if failure == 'ram_hash' else 'rom_copies'][0]['captured_sha256_le16'] = '0' * 64
    elif failure == 'ram_source':
        fixture['low'][config.RAM_COPIES[0][1]] ^= 1
    elif failure in ('rom_source', 'helper', 'caller'):
        address = dict(rom_source=config.ROM_COPIES[0][1], helper=config.AUDIO_HELPER[0],
                       caller=config.AUDIO_CALLER[0])[failure]
        fixture['image'][address - 0x08000000] ^= 1
    elif failure == 'saved_lr':
        fixture['sram'][0x2014] ^= 2
    elif failure == 'prior':
        del helper.registers[config.AUDIO_INTERRUPT_REGISTER]
    else:
        index = 1
    with pytest.raises(Trap):
        audio_store(fixture, index)
    assert helper.audio_interrupt_writes == 0


def test_audio_callbacks_are_explicit_and_stable_after_first_access(fixture):
    helper = fixture['helper']
    with pytest.raises(ValueError, match='callbacks'):
        helper.configure_audio_interrupts(audio_snapshot=lambda: {}, bridge_snapshot=None)
    helper = completed_audio(fixture)
    assert audio_store(fixture)
    with pytest.raises(ValueError, match='already started'):
        helper.configure_audio_interrupts(audio_snapshot=lambda: {}, bridge_snapshot=lambda: {})
    with pytest.raises(Trap, match='frame changed'):
        audio_store(fixture, 1, sp=0x40002004)
    with pytest.raises(Trap, match='read is out of order'):
        helper.read_override(config.AUDIO_INTERRUPT_REGISTER, 2, pc=config.AUDIO_INTERRUPT_READS[0], sp=0x40002000)


def test_real_external_audio_control_rmw_enables_do_not_read_a_dsp_status():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R1, UC_ARM_REG_R6, UC_ARM_REG_SP, UC_ARM_REG_PC
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (0x80320000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_write(0x40005014, struct.pack('<I', config.AUDIO_RETURN))
    cpu.mem_write(config.AUDIO_INTERRUPT_REGISTER, struct.pack('<H', 0x40))
    audio, bridge = audio_proofs(image.data, cpu.mem_read)
    helper = config.DSPNativeConfiguration(image.data, memory_read=cpu.mem_read, peer_snapshot=completed_peer,
        audio_snapshot=lambda: audio, bridge_snapshot=lambda: bridge)
    # Prerequisites are independently tested above; execute the original two RMWs only.
    helper.index, helper.parent_index = 12, 18
    helper.registers.update({address: value for (_, address, _), value
                             in zip(config.WRITE_CONTRACT, helper._expected)})
    helper.registers[config.AUDIO_INTERRUPT_REGISTER] = 0x40
    cpu.reg_write(UC_ARM_REG_SP, 0x40005000)
    cpu.reg_write(UC_ARM_REG_R1, 0x20)
    cpu.reg_write(UC_ARM_REG_R6, 0x10)
    reads, writes = [], []
    def read(cpu, access, address, width, value, user):
        if address >= 0x80000000:
            expected = helper.read_override(address, width, pc=cpu.reg_read(UC_ARM_REG_PC),
                                            sp=cpu.reg_read(UC_ARM_REG_SP))
            assert expected == int.from_bytes(cpu.mem_read(address, width), 'little')
            reads.append((address, width, expected))
    def write(cpu, access, address, width, value, user):
        if address >= 0x80000000:
            assert helper.write_override(address, width, value, pc=cpu.reg_read(UC_ARM_REG_PC),
                                          sp=cpu.reg_read(UC_ARM_REG_SP))
            writes.append((address, width, value))
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(0x081851D7, 0x081851E4, count=20)
    assert reads == [(config.AUDIO_INTERRUPT_REGISTER, 2, 0x40), (config.AUDIO_INTERRUPT_REGISTER, 2, 0x50)]
    assert writes == [(config.AUDIO_INTERRUPT_REGISTER, 2, 0x50), (config.AUDIO_INTERRUPT_REGISTER, 2, 0x70)]
    assert helper.snapshot()['audio_interrupt_enables_complete']
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x081851E4


def runtime_fixture(fixture):
    initial_helper(fixture)
    for index in range(18):
        parent_store(fixture, index)
    for destination, source, size in ((config.FRAME_HELPER, config.FRAME_SOURCE, config.FRAME_SIZE),
            (config.FRAME_CALLER, config.FRAME_CALLER_SOURCE, config.FRAME_CALLER_SIZE)):
        fixture['sram'][destination - 0x40000000:destination - 0x40000000 + size] = fixture['image'][
            source - 0x08000000:source - 0x08000000 + size]
    sp = 0x40003000
    for offset, value in ((4, 0x4000320F), (0x1C, 0x400017FB), (0x34, 0x0819A267)):
        struct.pack_into('<I', fixture['sram'], sp - 0x40000000 + offset, value)
    struct.pack_into('<H', fixture['low'], 0xBB544, 0x43)
    known = {0x58000040: 0xD5B7, 0x5000002A: 13}
    fixture.update(runtime_sp=sp, known=known)
    fixture['helper'].configure_runtime_zero_mode(known_word=known.get)
    return fixture['helper']


def runtime_store(fixture, index, **changes):
    pc, address = config.RUNTIME_ZERO_STORES[index]
    prior = fixture['known'].get(0x58000040, 0)
    arguments = dict(address=address, width=2, value=(0, prior & 0xFFFC, 0, 13)[index],
                     pc=pc, sp=fixture['runtime_sp'])
    arguments.update(changes)
    return fixture['helper'].runtime_zero_mode_preflight(**arguments)


def test_repeated_frame_zero_mode_preserves_boot_proof_and_uses_current_authoritative_word(fixture):
    helper = runtime_fixture(fixture)
    before = helper.snapshot()
    for prior in (0xD5B7, 0xA5A3):
        fixture['known'][0x58000040] = prior
        for index, (_, address) in enumerate(config.RUNTIME_ZERO_STORES):
            owned = runtime_store(fixture, index)
            assert owned is (address not in config.RUNTIME_ZERO_SHARED)
            if not owned:
                # Simulate Board's subsequent authoritative SHERIF write.
                fixture['known'][address] = prior & 0xFFFC if index == 1 else 13
        assert fixture['known'][0x58000040] == prior & 0xFFFC
    after = helper.snapshot()
    for key in ('writes', 'complete', 'parent_writes', 'parent_rmw_reads', 'parent_configuration_complete',
                'parameter_sha256', 'audio_interrupt_enable_writes'):
        assert after[key] == before[key]
    assert after['runtime_zero_mode_calls'] == 2
    assert after['runtime_zero_mode_validated_requests'] == 8
    assert after['runtime_zero_mode_pending_index'] == 0
    assert helper.registers[0x500000A2] == helper.registers[0x500000AA] == 0
    # Never overwrite old diagnostic configuration shadows with a new source.
    assert helper.registers[0x58000040] == 0
    assert not any(0x50000000 <= address < 0x70000000 for address, _ in fixture['reads'])


def test_runtime_preflight_does_not_interfere_with_bootstrap_or_unconfigured_calls(fixture):
    helper = fixture['helper']
    before = helper.snapshot()
    assert helper.runtime_zero_mode_preflight(0x500000A2, 2, 0, pc=0x40002B7E, sp=0x40003000) is False
    assert helper.snapshot() == before
    helper = runtime_fixture(fixture)
    helper._runtime_known_word = None
    before = helper.snapshot()
    assert runtime_store(fixture, 0) is False
    assert helper.snapshot() == before
    with pytest.raises(Trap, match='early or repeated'):
        helper.write_override(0x500000A2, 2, 0, pc=0x40002B7E, sp=fixture['runtime_sp'])


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(value=True),
    dict(value=1), dict(value=0x10000), dict(pc=0x40002B80), dict(pc=float(0x40002B7E)),
    dict(address=0x500000A4), dict(sp=None), dict(sp=0x40003002), dict(sp=0x50000000)])
def test_runtime_zero_mode_requires_exact_store_value_width_pc_and_frame(fixture, changes):
    helper = runtime_fixture(fixture)
    before = helper.snapshot()
    with pytest.raises(Trap):
        runtime_store(fixture, 0, **changes)
    assert helper.snapshot() == before


@pytest.mark.parametrize('failure', ['helper', 'frame_helper', 'frame_caller', 'source', 'saved_lr',
    'outer_lr', 'task_lr', 'mode', 'branch', 'unknown_prior', 'bad_prior', 'bootstrap', 'peer'])
def test_runtime_zero_mode_requires_live_sources_callers_mode_and_known_input(fixture, failure):
    helper = runtime_fixture(fixture)
    if failure in ('helper', 'frame_helper', 'frame_caller'):
        address = dict(helper=config.MODE_HELPER, frame_helper=config.FRAME_HELPER,
                       frame_caller=config.FRAME_CALLER)[failure]
        fixture['sram'][address - 0x40000000] ^= 1
    elif failure == 'source':
        fixture['image'][config.MODE_SOURCE - 0x08000000] ^= 1
    elif failure in ('saved_lr', 'outer_lr', 'task_lr'):
        offset = dict(saved_lr=4, outer_lr=0x1C, task_lr=0x34)[failure]
        fixture['sram'][fixture['runtime_sp'] - 0x40000000 + offset] ^= 2
    elif failure == 'mode':
        fixture['low'][0xBB42A] = 2
    elif failure == 'branch':
        fixture['low'][0xBB544] &= ~2
    elif failure == 'unknown_prior':
        del fixture['known'][0x58000040]
    elif failure == 'bad_prior':
        fixture['known'][0x58000040] = True
    elif failure == 'bootstrap':
        helper.index = 11
    else:
        fixture['state']['phase'] = 'initial_ready'
    before = helper.snapshot()
    with pytest.raises(Trap):
        runtime_store(fixture, 0, value=0)
    assert helper.snapshot() == before


def test_runtime_zero_mode_later_stores_keep_order_frame_mode_and_captured_prior(fixture):
    helper = runtime_fixture(fixture)
    assert runtime_store(fixture, 0)
    for index, changes in ((2, {}), (1, {'sp': fixture['runtime_sp'] + 4}), (1, {'value': 0})):
        with pytest.raises(Trap):
            runtime_store(fixture, index, **changes)
    assert helper.runtime_zero_writes == 1
    fixture['known'][0x58000040] = 0x1111
    # RMW validation uses the prior captured at the first store, not a later callback.
    assert runtime_store(fixture, 1, value=0xD5B4) is False
    assert runtime_store(fixture, 2)
    assert runtime_store(fixture, 3) is False
    with pytest.raises(Trap, match='out of order'):
        runtime_store(fixture, 3)
    with pytest.raises(ValueError, match='already started'):
        helper.configure_runtime_zero_mode(known_word=fixture['known'].get)


def test_runtime_zero_mode_callback_must_be_explicit(fixture):
    with pytest.raises(ValueError, match='callback'):
        fixture['helper'].configure_runtime_zero_mode(known_word=None)


@pytest.mark.parametrize('prior', [0, 0xD5B7, 0xFFFF])
@pytest.mark.parametrize('with_share', [False, True])
def test_real_external_frame_caller_repeats_native_zero_mode_without_dsp_responses(prior, with_share):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000),
                          (0x50000000, 0x1000), (0x58000000, 0x1000),
                          (0x80300000, 0x1000), (0x80320000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    for destination, source, size in ((config.MODE_HELPER, config.MODE_SOURCE, config.MODE_SIZE),
            (config.SHARE_HELPER, config.SHARE_SOURCE, config.SHARE_SIZE),
            (config.FRAME_HELPER, config.FRAME_SOURCE, config.FRAME_SIZE),
            (config.FRAME_CALLER, config.FRAME_CALLER_SOURCE, config.FRAME_CALLER_SIZE)):
        cpu.mem_write(destination, image.data[source - 0x08000000:source - 0x08000000 + size])
    cpu.mem_write(0xBB544, struct.pack('<H', 0x43))
    cpu.mem_write(0xB9E32, bytes.fromhex('cdab80ff'))
    cpu.mem_write(0xBB432, bytes((0, 2)))
    cpu.mem_write(0x40005014, struct.pack('<I', 0x0819A267))
    known = {0x58000040: prior, 0x5000002A: 13}
    cpu.mem_write(0x58000040, struct.pack('<H', prior))
    helper = config.DSPNativeConfiguration(image.data, memory_read=cpu.mem_read, peer_snapshot=completed_peer)
    helper.index, helper.parent_index = 12, 18
    helper.registers.update({address: value for (_, address, _), value in zip(config.WRITE_CONTRACT, helper._expected)})
    helper.configure_runtime_zero_mode(known_word=known.get)
    writes, reads = [], []
    def write(cpu, access, address, width, value, user):
        if address >= 0x50000000:
            pc, sp = cpu.reg_read(UC_ARM_REG_PC), cpu.reg_read(UC_ARM_REG_SP)
            if pc in config.RUNTIME_ZERO_PCS:
                owned = helper.runtime_zero_mode_preflight(address, width, value, pc=pc, sp=sp)
                assert owned is (address not in config.RUNTIME_ZERO_SHARED)
            elif address in config.RUNTIME_SHARE_ADDRESSES:
                assert with_share
                owned = helper.write_override(address, width, value, pc=pc, sp=sp)
                assert owned
            else:
                assert with_share and (pc, address) in ((0x40002BF8, 0x50000028), (0x40002BFC, 0x58000022))
                owned = False
            if not owned:
                known[address] = value  # The separate authoritative SHERIF owner.
            writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
    def read(cpu, access, address, width, value, user):
        if address >= 0x50000000:
            assert address == 0x58000040 and width == 2
            assert int.from_bytes(cpu.mem_read(address, width), 'little') == known[address]
            reads.append((address, width, known[address]))
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    for count in (1, 2):
        cpu.reg_write(UC_ARM_REG_SP, 0x40005000)
        cpu.reg_write(UC_ARM_REG_LR, 0x400017FB)
        stop = 0x40003212 if with_share else 0x4000320E
        cpu.emu_start(0x400031F9, stop, count=100)
        assert cpu.reg_read(UC_ARM_REG_PC) == stop
        assert helper.runtime_zero_calls == count
    expected = [(pc, address, 2, value) for (pc, address), value in zip(config.RUNTIME_ZERO_STORES,
                (0, prior & 0xFFFC, 0, 13))]
    if with_share:
        share = [(pc, address, 2, value) for (pc, address), value in zip(config.RUNTIME_SHARE_STORES,
                 (7, 0xABCD, 0xFF80, 0xFFFF) * 2)]
        for index in range(2):
            counters = [(0x40002BF8, 0x50000028, 2, (index + 2) * 256 + index),
                        (0x40002BFC, 0x58000022, 2, (index + 2) * 256 + index)]
            assert writes[14 * index:14 * (index + 1)] == expected + share + counters
        assert helper.runtime_share_calls == 2 and helper.runtime_share_writes == 16
        with pytest.raises(Trap, match='readback is UNKNOWN'):
            helper.read_override(0x80300018, 2)
    else:
        assert writes == expected * 2
    assert reads == [(0x58000040, 2, prior), (0x58000040, 2, prior & 0xFFFC)]
    assert helper.parent_index == 18 and helper.index == 12
    assert helper.snapshot()['runtime_zero_mode_validated_requests'] == 8


def completed_zero_for_share(fixture):
    helper = fixture['helper']
    struct.pack_into('<I', fixture['sram'], fixture['runtime_sp'] - 0x40000000 + 4, 0x4000320F)
    for index, (_, address) in enumerate(config.RUNTIME_ZERO_STORES):
        if not runtime_store(fixture, index):
            fixture['known'][address] = fixture['known'][0x58000040] & 0xFFFC if index == 1 else 13
    for destination, source, size in ((config.SHARE_HELPER, config.SHARE_SOURCE, config.SHARE_SIZE),):
        fixture['sram'][destination - 0x40000000:destination - 0x40000000 + size] = fixture['image'][
            source - 0x08000000:source - 0x08000000 + size]
    struct.pack_into('<I', fixture['sram'], fixture['runtime_sp'] - 0x40000000 + 4, 0x40003213)
    return helper


def share_store(fixture, index, **changes):
    pc, address = config.RUNTIME_SHARE_STORES[index]
    arguments = dict(address=address, width=2, value=(7, 0x9977, 0xFF82, 0x7F)[index % 4],
                     pc=pc, sp=fixture['runtime_sp'])
    arguments.update(changes)
    return fixture['helper'].write_override(**arguments)


def test_runtime_share_records_only_native_requests_and_invalidates_stale_readback(fixture):
    helper = runtime_fixture(fixture)
    before = helper.snapshot()
    for count in (1, 2):
        completed_zero_for_share(fixture)
        for index, (_, address) in enumerate(config.RUNTIME_SHARE_STORES):
            assert share_store(fixture, index)
            assert helper.registers[address] == (7, 0x9977, 0xFF82, 0x7F)[index % 4]
            # Do not turn any request payload or old boot shadow into a response.
            for destination in config.RUNTIME_SHARE_ADDRESSES:
                with pytest.raises(Trap, match='readback is UNKNOWN'):
                    helper.read_override(destination, 2)
        assert helper.runtime_share_calls == count
    after = helper.snapshot()
    for key in ('writes', 'parent_writes', 'parent_rmw_reads', 'parameter_sha256', 'complete',
                'parent_configuration_complete'):
        assert after[key] == before[key]
    assert after['runtime_share_validated_requests'] == 16
    assert after['runtime_share_pending_index'] == 0
    assert after['runtime_share_physical_effects'] == 'UNKNOWN; no DSP response or interrupt generated'
    assert helper.read_override(0x80300004, 2) is None
    with pytest.raises(Trap, match='preceding completed zero-mode'):
        share_store(fixture, 0)


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(value=True),
    dict(value=0), dict(value=0x10000), dict(pc=0x40002BB4), dict(pc=float(0x40002BAE)),
    dict(address=0x8030001A), dict(sp=None), dict(sp=0x40003002), dict(sp=0x50000000)])
def test_runtime_share_first_request_requires_exact_access_and_source(fixture, changes):
    helper = runtime_fixture(fixture)
    completed_zero_for_share(fixture)
    before = helper.snapshot()
    with pytest.raises(Trap):
        share_store(fixture, 0, **changes)
    assert helper.snapshot() == before


@pytest.mark.parametrize('failure', ['helper', 'frame_helper', 'frame_caller', 'source', 'saved_lr',
    'outer_lr', 'task_lr', 'mode', 'branch', 'zero_incomplete', 'zero_missing', 'peer'])
def test_runtime_share_context_rejects_unvalidated_callers_and_sources(fixture, failure):
    helper = runtime_fixture(fixture)
    completed_zero_for_share(fixture)
    if failure in ('helper', 'frame_helper', 'frame_caller'):
        address = dict(helper=config.SHARE_HELPER, frame_helper=config.FRAME_HELPER,
                       frame_caller=config.FRAME_CALLER)[failure]
        fixture['sram'][address - 0x40000000] ^= 1
    elif failure == 'source':
        fixture['image'][config.SHARE_SOURCE - 0x08000000] ^= 1
    elif failure in ('saved_lr', 'outer_lr', 'task_lr'):
        offset = dict(saved_lr=4, outer_lr=0x1C, task_lr=0x34)[failure]
        fixture['sram'][fixture['runtime_sp'] - 0x40000000 + offset] ^= 2
    elif failure == 'mode':
        fixture['low'][0xBB42A] = 1
    elif failure == 'branch':
        fixture['low'][0xBB544] &= ~2
    elif failure == 'zero_incomplete':
        helper._runtime_zero_index = 3
    elif failure == 'zero_missing':
        helper.runtime_zero_calls = 0
    else:
        fixture['state']['phase'] = 'initial_ready'
    before = helper.snapshot()
    with pytest.raises(Trap):
        share_store(fixture, 0)
    assert helper.snapshot() == before


def test_runtime_share_captures_original_native_ram_fields_for_both_banks(fixture):
    helper = runtime_fixture(fixture)
    completed_zero_for_share(fixture)
    assert share_store(fixture, 0)
    fixture['low'][0xB9E32:0xB9E36] = b'\xFF' * 4
    for index in range(1, 8):
        assert share_store(fixture, index)
    assert helper.runtime_share_calls == 1
    with pytest.raises(Trap, match='out of order'):
        share_store(fixture, 7)


def test_held_first_share_initializer_preserves_the_completed_zero_mode_proof(fixture):
    helper = runtime_fixture(fixture)
    completed_zero_for_share(fixture)
    expected = helper.snapshot()
    for name in ('runtime_share_writes', 'runtime_share_calls', '_runtime_share_index',
                 '_runtime_share_sp', '_runtime_share_values', '_runtime_zero_last_sp'):
        delattr(helper, name)
    helper.initialize_runtime_share_requests(last_zero_frame=fixture['runtime_sp'])
    assert helper.snapshot() == expected
    assert share_store(fixture, 0)
    with pytest.raises(ValueError, match='already initialized'):
        helper.initialize_runtime_share_requests(last_zero_frame=fixture['runtime_sp'])


@pytest.mark.parametrize('failure', ['zero_calls', 'zero_writes', 'zero_index', 'frame', 'saved_lr'])
def test_held_share_initializer_cannot_reconstruct_missing_prior_history(fixture, failure):
    helper = runtime_fixture(fixture)
    completed_zero_for_share(fixture)
    del helper.runtime_share_writes
    frame = fixture['runtime_sp']
    if failure == 'zero_calls': helper.runtime_zero_calls = 0
    elif failure == 'zero_writes': helper.runtime_zero_writes = 3
    elif failure == 'zero_index': helper._runtime_zero_index = 1
    elif failure == 'frame': frame += 2
    else: fixture['sram'][frame - 0x40000000 + 4] ^= 2
    with pytest.raises(Trap):
        helper.initialize_runtime_share_requests(last_zero_frame=frame)
    assert not hasattr(helper, 'runtime_share_writes')
