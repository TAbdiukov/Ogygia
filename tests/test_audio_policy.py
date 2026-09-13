"""Instruction-level and contract regressions for unsupported score failure."""
from binascii import crc_hqx
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR

from w5200.audio import HostAudio
from w5200.audio_policy import AudioStartPolicy, score_tracks
from w5200.cpu import UnicornCPU


def chunk(tag, payload):
    return tag + len(payload).to_bytes(4, 'big') + payload


def container(body):
    data = b'MMMD' + (len(body) + 2).to_bytes(4, 'big') + body
    return data + (crc_hqx(data, 0xffff) ^ 0xffff).to_bytes(2, 'big')


def score(*, tag=b'MTR\x01', header=b'\x00\x00\x02\x02\xaa\xaa', subchunks=None):
    if subchunks is None:
        subchunks = chunk(b'Mtsq', b'\x00\x37\x01\xff\x00\x00\x00\x00\x00')
    return container(chunk(b'CNTI', bytes(5)) + chunk(tag, header + subchunks))


@pytest.fixture
def rig():
    cpu = UnicornCPU(arm7_unaligned=False, native_hooks='python')
    base = 0x01000000
    cpu.uc.mem_map(base + 0x209000, 0x2000)
    cpu.uc.mem_map(0x08000000, 0x200000)
    start = base + AudioStartPolicy.START_OFFSET
    ret = base + AudioStartPolicy.RETURN_OFFSET
    cpu.uc.mem_write(start, AudioStartPolicy.START_BYTES)
    cpu.uc.mem_write(base + AudioStartPolicy.CALL_BYTES_OFFSET, AudioStartPolicy.CALL_BYTES)
    resource = 0x08120000
    asset = score()
    header = bytearray(28)
    header[20] = 2
    header[26:28] = len(asset).to_bytes(2, 'little')
    cpu.uc.mem_write(resource, bytes(header) + asset)
    descriptor_address = AudioStartPolicy.CHANNEL_BASE + 4 * AudioStartPolicy.CHANNEL_STRIDE
    descriptor = bytearray(64)
    descriptor[:2] = b'\x01\x02'
    descriptor[6] = 1
    descriptor[12] = 1
    descriptor[56:60] = resource.to_bytes(4, 'little')
    cpu.uc.mem_write(descriptor_address, bytes(descriptor))
    cpu.uc.mem_write(AudioStartPolicy.CURRENT_CHANNEL, b'\x04')
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xa00000b3)
    cpu.uc.reg_write(UC_ARM_REG_SPSR, 0x600000d3)
    for index in range(13):
        cpu.set_reg(index, 0x77000000 + index)
    cpu.set_reg(0, 2)
    cpu.set_reg(1, resource + 28)
    cpu.set_reg(2, len(asset))
    cpu.set_reg(3, 1)
    cpu.set_reg(13, 0x08010000)
    cpu.uc.mem_write(cpu.reg(13) - 256, bytes([0xa5]) * 512)
    cpu.uc.mem_write(cpu.reg(13), (60).to_bytes(4, 'little'))
    cpu.set_reg(14, ret | 1)
    cpu.branch(start | 1)
    events = []
    machine = SimpleNamespace(cpu=cpu, uc=cpu.uc, code_base=base,
                              read=lambda address, size: bytes(cpu.uc.mem_read(address, size)),
                              callbacks=SimpleNamespace(_safe_context=lambda: {'logical_id': 8}),
                              config={'mmio': {'unsupported_smaf_failure': True}},
                              trace=lambda category, event, **fields: events.append((category, event, fields)))
    policy = AudioStartPolicy(machine)
    result = SimpleNamespace(cpu=cpu, machine=machine, policy=policy, start=start, ret=ret,
                             resource=resource, descriptor=descriptor_address, events=events)
    yield result
    policy.close()


def test_failure_return_cancels_original_prologue_and_preserves_architecture(rig):
    before = rig.cpu.snapshot()
    stack_before = rig.machine.read(before['registers'][13] - 256, 512)
    stores = []
    rig.cpu.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, access, address, size, value, user: stores.append((address, size)))
    rig.cpu.uc.hook_add(UC_HOOK_CODE, lambda uc, address, size, user: uc.emu_stop(),
                       begin=rig.ret, end=rig.ret)
    rig.cpu.run(8)
    after = rig.cpu.snapshot()
    expected = dict(registers=list(before['registers']), cpsr=before['cpsr'])
    expected['registers'][0] = 0xffffffff
    expected['registers'][15] = rig.ret
    assert after == expected
    assert rig.cpu.uc.reg_read(UC_ARM_REG_SPSR) == 0x600000d3
    assert rig.machine.read(before['registers'][13] - 256, 512) == stack_before
    assert stores == []
    assert rig.policy.snapshot()['counts'] == {'unsupported_score_failures': 1}
    assert rig.events[-1][1] == 'unsupported_score_start_failed'
    assert rig.events[-1][2]['result'] == 0xffffffff


def test_disabled_policy_executes_original_push_instead_of_returning_failure(rig):
    rig.policy.enabled = False
    before = rig.cpu.snapshot()
    rig.cpu.run(1)
    assert rig.cpu.reg(15) == rig.start + 2
    assert rig.cpu.reg(13) == before['registers'][13] - 20
    assert rig.cpu.reg(0) == 2
    assert rig.policy.snapshot()['counts'] == {}


@pytest.mark.parametrize('mutation', [
    'arm', 'caller', 'entry_bytes', 'caller_bytes', 'unsafe_context', 'other_task',
    'format', 'zero_length', 'oversized', 'wrapped', 'repeat', 'channel',
    'descriptor_state', 'descriptor_format', 'request_stop_only', 'repeat_disagreement',
    'resource_pointer', 'resource_format', 'resource_length', 'level', 'bad_checksum',
])
def test_unrelated_or_invalid_request_never_fabricates_a_result(rig, mutation):
    cpu, m = rig.cpu, rig.machine
    if mutation == 'arm': cpu.uc.reg_write(UC_ARM_REG_CPSR, cpu.cpsr & ~0x20)
    elif mutation == 'caller': cpu.set_reg(14, rig.ret + 3)
    elif mutation == 'entry_bytes': cpu.uc.mem_write(rig.start, b'\x00\x00')
    elif mutation == 'caller_bytes': cpu.uc.mem_write(rig.ret, b'\x00\x00')
    elif mutation == 'unsafe_context': m.callbacks._safe_context = lambda: None
    elif mutation == 'other_task': m.callbacks._safe_context = lambda: {'logical_id': 64}
    elif mutation == 'format': cpu.set_reg(0, 3)
    elif mutation == 'zero_length': cpu.set_reg(2, 0)
    elif mutation == 'oversized': cpu.set_reg(2, 65536)
    elif mutation == 'wrapped': cpu.set_reg(1, 0xfffffff0)
    elif mutation == 'repeat': cpu.set_reg(3, 256)
    elif mutation == 'channel': cpu.uc.mem_write(AudioStartPolicy.CURRENT_CHANNEL, b'\x03')
    elif mutation == 'descriptor_state': cpu.uc.mem_write(rig.descriptor, b'\x00')
    elif mutation == 'descriptor_format': cpu.uc.mem_write(rig.descriptor + 1, b'\x03')
    elif mutation == 'request_stop_only': cpu.uc.mem_write(rig.descriptor + 6, b'\x02')
    elif mutation == 'repeat_disagreement': cpu.uc.mem_write(rig.descriptor + 12, b'\x02')
    elif mutation == 'resource_pointer': cpu.uc.mem_write(rig.descriptor + 56, bytes(4))
    elif mutation == 'resource_format': cpu.uc.mem_write(rig.resource + 20, b'\x03')
    elif mutation == 'resource_length': cpu.uc.mem_write(rig.resource + 26, b'\x00\x00')
    elif mutation == 'level': cpu.uc.mem_write(cpu.reg(13), (101).to_bytes(4, 'little'))
    elif mutation == 'bad_checksum': cpu.uc.mem_write(cpu.reg(1) + cpu.reg(2) - 1, b'\x00')
    before = cpu.snapshot()
    rig.policy._start(cpu.uc, rig.start, 2, None)
    assert cpu.snapshot() == before
    assert rig.policy.snapshot()['counts'] == {'outside_policy': 1}
    assert rig.events[-1][1] == 'smaf_failure_policy_not_applied'


def test_score_framing_checksum_and_track_identity():
    assert score_tracks(score()) == (1,)
    assert score_tracks(score(tag=b'MTR\x04')) == (4,)
    raw = score()
    with pytest.raises(ValueError, match='checksum'):
        score_tracks(raw[:-1] + bytes([raw[-1] ^ 1]))


@pytest.mark.parametrize('data', [
    b'', b'MMMD' + bytes(14), score() + b'\x00',
    score(tag=b'ATR\x00'), score(tag=b'MTR\x05'),
    score(header=b'\x01\x00\x02\x02\xaa\xaa'),
    score(subchunks=chunk(b'Mtsu', b'\x00')),
    score(subchunks=chunk(b'Mtsq', b'\x00')),
    score(subchunks=chunk(b'Mtsq', b'\x00\xff\x00\x00\x00\x00\x00') * 2),
    score(subchunks=chunk(b'NOPE', b'\x00')),
    score(subchunks=b'Mtsq\x00\x00\xff\xff'),
])
def test_malformed_unknown_and_atr_containers_stay_outside_policy(data):
    with pytest.raises(ValueError):
        score_tracks(data)


@pytest.mark.parametrize('audio_options', [{'enabled': False}, {'volume': 0}, {'playback': True}])
def test_host_mute_and_output_failure_do_not_select_guest_policy(rig, tmp_path, audio_options):
    # The policy does not consult these host output settings or availability.
    audio = HostAudio(dict(playback=False, **{k: v for k, v in audio_options.items() if k != 'playback'}),
                      rig.machine.trace, tmp_path)
    audio.config.update(audio_options)
    audio.backend = 'unavailable'
    audio.errors.append({'stage': 'playback', 'reason': 'test device absent'})
    try:
        rig.policy._start(rig.cpu.uc, rig.start, 2, None)
        assert rig.cpu.reg(0) == 0xffffffff
        assert rig.policy.snapshot()['counts'] == {'unsupported_score_failures': 1}
        assert audio.snapshot()['frames_written'] == 0
    finally:
        audio.close()


def test_combined_start_stop_request_uses_same_explicit_failure(rig):
    rig.cpu.uc.mem_write(rig.descriptor + 6, b'\x03')
    rig.policy._start(rig.cpu.uc, rig.start, 2, None)
    assert rig.cpu.reg(0) == 0xffffffff
    assert rig.policy.recent[-1]['original_request'] == 3
    assert rig.machine.read(rig.descriptor + 6, 1) == b'\x03'


def test_atr_wave_keeps_original_guest_start_prologue(rig):
    track = (b'\x00\x00\x11\x00\x02\x02'
             + chunk(b'Atsq', b'\x00\x01\x05\x05\xff\x00\x00\x00\x00\x00')
             + chunk(b'Awa\x01', b'\x00\x08\x77'))
    asset = container(chunk(b'CNTI', bytes(5)) + chunk(b'ATR\x00', track))
    rig.cpu.uc.mem_write(rig.resource + 26, len(asset).to_bytes(2, 'little'))
    rig.cpu.uc.mem_write(rig.resource + 28, asset)
    rig.cpu.set_reg(2, len(asset))
    sp = rig.cpu.reg(13)
    rig.cpu.run(1)
    assert rig.cpu.reg(15) == rig.start + 2
    assert rig.cpu.reg(13) == sp - 20
    assert rig.cpu.reg(0) == 2
    assert rig.policy.snapshot()['counts'] == {'outside_policy': 1}
    assert 'mixed top-level track' in rig.events[-1][2]['reason']
