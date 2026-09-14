"""Scoped device regressions using synthetic scores, native CPU and no BIF bytes."""
from binascii import crc_hqx
from types import SimpleNamespace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR

from w5200.cpu import UnicornCPU
from w5200.score_device import NativeScoreDevice
from w5200.trace import Trap
from w5200.timing import HostTickClock


def synthetic_score():
    def chunk(tag, content):
        return tag + len(content).to_bytes(4, 'big') + content
    # One synthetic A4, half a second; one active track and four absent slots.
    sequence = bytes.fromhex('00003100000030020000377f0000320000293232ff0000000000')
    tracks = chunk(b'MTR\x01', bytes.fromhex('00001010aaaa') + chunk(b'Mtsq', sequence))
    body = chunk(b'CNTI', bytes(5)) + tracks
    raw = b'MMMD' + (len(body) + 2).to_bytes(4, 'big') + body
    return raw + (crc_hqx(raw, 0xffff) ^ 0xffff).to_bytes(2, 'big')


@pytest.fixture
def rig():
    cpu = UnicornCPU(arm7_unaligned=False, native_hooks='python')
    cpu.uc.mem_map(0x01000000, 0x300000)
    cpu.uc.mem_map(0x08000000, 0x180000)
    cpu.uc.mem_map(0x70000000, 0x10000)
    cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xa00000b3)
    cpu.uc.reg_write(UC_ARM_REG_SPSR, 0x600000d3)
    for index in range(13):
        cpu.set_reg(index, 0x33000000 + index)
    cpu.set_reg(13, 0x08010000)
    info = dict(logical_id=8, tcb=0x08000100)
    m = SimpleNamespace(cpu=cpu, uc=cpu.uc, code_base=0x01000000,
                        config={'audio': {}, 'memory': {'hle_base': 0x70000000, 'hle_size': 0x10000},
                                'timer': {'tick_hz': '650/3'}}, virtual_ticks=100, pending=None,
                        timing_mode='deterministic', host_clock=None)
    m.read = lambda address, size: bytes(cpu.uc.mem_read(address, size))
    m.write = lambda address, data: cpu.uc.mem_write(address, bytes(data))
    m.u32 = lambda address: int.from_bytes(m.read(address, 4), 'little')
    m.trace = lambda *args, **kwargs: None
    m.callbacks = SimpleNamespace(_safe_context=lambda: dict(info))
    m.native = SimpleNamespace(current=lambda: dict(info))
    audio = SimpleNamespace(played=[], stops=[])
    audio.firmware_score = lambda score, **kwargs: audio.played.append((score, kwargs))
    audio.stop = lambda channel: audio.stops.append(channel)
    device = NativeScoreDevice(m, audio)
    for offset, expected in device.SIGNATURES.items():
        m.write(m.code_base + offset, bytes.fromhex(expected))
    resource, pointer = 0x08040000, 0x08050000
    blob = synthetic_score()
    m.write(pointer, blob)
    descriptor = bytearray(64)
    descriptor[:2] = b'\x01\x02'
    descriptor[6] = 1
    descriptor[12] = 1
    descriptor[56:60] = resource.to_bytes(4, 'little')
    m.write(device.CHANNEL_ADDRESS, descriptor)
    m.write(resource + 20, b'\x03')
    m.write(device.CURRENT_CHANNEL, b'\x04')
    m.write(0x08016DB0, pointer.to_bytes(4, 'little'))
    m.write(0x08016DB4, len(blob).to_bytes(4, 'little'))
    m.write(0x08016DE5, b'\x01')
    m.write(cpu.reg(13), (60).to_bytes(4, 'little'))
    cpu.set_reg(0, 3)
    cpu.set_reg(1, pointer)
    cpu.set_reg(2, len(blob))
    cpu.set_reg(3, 1)
    cpu.set_reg(14, (m.code_base + 0x209FF0) | 1)
    cpu.branch((m.code_base + device.START_OFFSET) | 1)
    r = SimpleNamespace(m=m, cpu=cpu, device=device, audio=audio, info=info,
                        blob=blob, pointer=pointer, resource=resource)
    yield r
    device.close()


def accept(r):
    return r.device.observe_asset(3, r.pointer, len(r.blob), 1, 4, 60, r.blob)


def parsed(r):
    d, m = r.device, r.m
    def word(address, value): m.write(address, value.to_bytes(4, 'little'))
    word(d.SEQUENCE, d.MEDIA)
    word(d.SEQUENCE + 4, 1)
    word(d.SEQUENCE + 8, d.CONTEXT)
    word(d.SEQUENCE + 24, (m.code_base + 0x209956) | 1)
    word(d.CONTEXT, d.SEQUENCE)
    word(d.CONTEXT + 4, d.MEDIA)
    m.write(d.MEDIA + 36, b'\x01\x00')
    m.write(d.MEDIA + 40, b'\x01')
    track = d.TRACK_BASE + 64
    word(d.MEDIA + 4, track)
    offset, length = d._sequence_extents(r.blob)[1]
    word(track + 24, r.pointer + offset)
    word(track + 28, length)


def call(r, offset):
    d, cpu = r.device, r.cpu
    cpu.set_reg(0, d.CONTEXT)
    cpu.set_reg(14, (r.m.code_base + d.CALLERS[offset]) | 1)
    cpu.branch((r.m.code_base + offset) | 1)
    d._device_hook(cpu.uc, r.m.code_base + offset, 2, None)


def prepare(r):
    assert accept(r)
    parsed(r)
    call(r, r.device.PREPARE_OFFSET)
    assert r.device.owned is not None


def play(r, repeat=1):
    r.m.write(r.device.SEQUENCE + 12, b'\x02\x01')
    r.m.write(r.device.SEQUENCE + 16, repeat.to_bytes(4, 'little'))
    call(r, r.device.PLAY_OFFSET)
    assert r.device.playing is not None


def test_asset_acceptance_never_plays_or_changes_native_memory_or_cpu(rig):
    r = rig
    before, ram = r.cpu.snapshot(), r.m.read(0x08000000, 0x180000)
    assert accept(r)
    assert r.audio.played == []
    assert r.device.owned is None
    assert r.cpu.snapshot() == before
    assert r.m.read(0x08000000, 0x180000) == ram


def test_prepare_preserves_absent_track_pointers_and_native_sequence_state(rig):
    r = rig
    assert accept(r)
    parsed(r)
    before = r.m.read(r.device.MEDIA, 44), r.m.read(r.device.SEQUENCE, 28)
    call(r, r.device.PREPARE_OFFSET)
    assert r.cpu.reg(0) == 0
    assert r.device.owned is not None
    assert r.m.read(r.device.MEDIA + 8, 16) == bytes(16)
    assert (r.m.read(r.device.MEDIA, 44), r.m.read(r.device.SEQUENCE, 28)) == before
    assert r.audio.played == []


def test_device_start_uses_exact_ticks_and_native_gain_without_modifying_repeat(rig):
    prepare(rig)
    play(rig)
    assert rig.device.playing['duration_ms'] == 500
    assert rig.device.playing['duration_ticks'] == 109
    assert rig.device.playing['deadline_tick'] == 209
    assert rig.m.read(rig.device.CONTEXT + 8, 1) == b'\x01'
    assert rig.m.read(rig.device.SEQUENCE + 12, 2) == b'\x02\x01'
    assert rig.m.u32(rig.device.SEQUENCE + 16) == 1
    assert rig.audio.played[0][1] == {'channel': 4, 'level': 0.6}
    assert not rig.device.pending_completion
    rig.m.virtual_ticks = 209
    assert rig.device.pending_completion


@pytest.mark.parametrize('case', ['disabled', 'other_task', 'unsafe', 'arm', 'caller', 'code',
                                   'pointer', 'length', 'channel', 'level', 'descriptor',
                                   'resource', 'converted_pointer', 'converted_length', 'converted_flag', 'checksum'])
def test_unrecognized_asset_never_changes_cpu_or_claims_ownership(rig, case):
    r, d, m, cpu = rig, rig.device, rig.m, rig.cpu
    if case == 'disabled': d.enabled = False
    elif case == 'other_task': r.info['logical_id'] = 64
    elif case == 'unsafe': m.callbacks._safe_context = lambda: None
    elif case == 'arm': cpu.uc.reg_write(UC_ARM_REG_CPSR, cpu.cpsr & ~0x20)
    elif case == 'caller': cpu.set_reg(14, cpu.reg(14) + 2)
    elif case == 'code': m.write(m.code_base + d.PREPARE_OFFSET, bytes(2))
    elif case == 'pointer': cpu.set_reg(1, r.pointer + 4)
    elif case == 'length': cpu.set_reg(2, len(r.blob) + 1)
    elif case == 'channel': m.write(d.CURRENT_CHANNEL, b'\x03')
    elif case == 'level': m.write(cpu.reg(13), (61).to_bytes(4, 'little'))
    elif case == 'descriptor': m.write(d.CHANNEL_ADDRESS + 6, b'\x02')
    elif case == 'resource': m.write(r.resource + 20, b'\x02')
    elif case == 'converted_pointer': m.write(0x08016DB0, bytes(4))
    elif case == 'converted_length': m.write(0x08016DB4, bytes(4))
    elif case == 'converted_flag': m.write(0x08016DE5, bytes(1))
    elif case == 'checksum': r.blob = r.blob[:-1] + bytes((r.blob[-1] ^ 1,)); m.write(r.pointer, r.blob)
    before = cpu.snapshot()
    assert not accept(r)
    assert cpu.snapshot() == before
    assert d.candidate is d.owned is d.playing is None
    assert r.audio.played == []


@pytest.mark.parametrize('case', ['sequence_media', 'context', 'callback', 'media_mask', 'track_pointer',
                                   'sequence_pointer', 'sequence_length', 'asset_changed', 'caller', 'state'])
def test_prepare_never_accepts_fabricated_or_stale_native_parser_state(rig, case):
    r, d, m = rig, rig.device, rig.m
    assert accept(r)
    parsed(r)
    locations = {'sequence_media': d.SEQUENCE, 'context': d.CONTEXT,
                 'callback': d.SEQUENCE + 24, 'media_mask': d.MEDIA + 36,
                 'track_pointer': d.MEDIA + 4, 'sequence_pointer': d.TRACK_BASE + 64 + 24,
                 'sequence_length': d.TRACK_BASE + 64 + 28, 'asset_changed': r.pointer}
    if case in locations: m.write(locations[case], bytes(4))
    elif case == 'state': m.write(d.SEQUENCE + 12, b'\x02')
    r.cpu.set_reg(0, d.CONTEXT)
    r.cpu.set_reg(14, (m.code_base + d.CALLERS[d.PREPARE_OFFSET]) | 1)
    r.cpu.branch((m.code_base + d.PREPARE_OFFSET) | 1)
    if case == 'caller': r.cpu.set_reg(14, r.cpu.reg(14) + 2)
    before, ram = r.cpu.snapshot(), m.read(0x08000000, 0x180000)
    d._device_hook(r.cpu.uc, r.cpu.reg(15), 2, None)
    assert r.cpu.snapshot() == before
    assert m.read(0x08000000, 0x180000) == ram
    assert d.owned is None
    assert d.counts['contract_rejected'] == 1


def test_stop_cancels_host_playback_but_original_outer_sequence_state_is_untouched(rig):
    prepare(rig)
    play(rig)
    call(rig, rig.device.STOP_OFFSET)
    assert rig.device.playing is None
    assert rig.m.read(rig.device.CONTEXT + 8, 1) == b'\x00'
    assert rig.m.read(rig.device.SEQUENCE + 12, 2) == b'\x02\x01'
    assert rig.audio.stops == [4]
    assert not rig.device.pending_completion


def test_native_close_is_observed_without_skipping_native_free(rig):
    prepare(rig)
    play(rig)
    rig.m.write(rig.device.SEQUENCE + 12, b'\x01\x00')
    call(rig, rig.device.FREE_OFFSET)
    assert rig.cpu.reg(15) == rig.m.code_base + rig.device.FREE_OFFSET
    assert rig.cpu.reg(0) == rig.device.CONTEXT
    assert rig.device.owned is rig.device.playing is None
    assert rig.m.u32(rig.device.CONTEXT) == rig.device.SEQUENCE
    assert rig.device.counts['cancelled'] == 1


def test_completion_borrows_and_restores_entire_cpu_including_cpsr(rig):
    prepare(rig)
    play(rig)
    rig.m.virtual_ticks = rig.device.playing['deadline_tick']
    before, spsr = rig.cpu.snapshot(), rig.cpu.uc.reg_read(UC_ARM_REG_SPSR)
    assert rig.device.maybe_start()
    assert not rig.device.maybe_start()
    assert rig.cpu.reg(0) == rig.device.SEQUENCE
    assert rig.cpu.reg(1) == 1
    assert rig.cpu.reg(15) == rig.m.code_base + rig.device.COMPLETE_OFFSET
    # Stand-in for guest body: architectural context must be fully restored.
    for i in range(13): rig.cpu.set_reg(i, i)
    rig.cpu.uc.reg_write(UC_ARM_REG_CPSR, 0x600000b3)
    rig.cpu.branch(rig.device.sentinel | 1)
    rig.device.on_return()
    assert rig.cpu.snapshot() == before
    assert rig.cpu.uc.reg_read(UC_ARM_REG_SPSR) == spsr
    assert rig.device.active is None
    assert rig.device.counts['completion_returned'] == 1


@pytest.mark.parametrize('case', ['task', 'stack', 'sentinel'])
def test_invalid_completion_preserves_saved_context_for_diagnostics(rig, case):
    prepare(rig)
    play(rig)
    rig.m.virtual_ticks = rig.device.playing['deadline_tick']
    assert rig.device.maybe_start()
    saved = rig.device._saved_context
    rig.cpu.branch(rig.device.sentinel | 1)
    if case == 'task': rig.info['tcb'] += 4
    elif case == 'stack': rig.cpu.set_reg(13, rig.cpu.reg(13) - 4)
    else: rig.cpu.branch(rig.device.sentinel - 3)
    with pytest.raises(Trap): rig.device.on_return()
    assert rig.device._saved_context is saved
    assert rig.device.active is not None


def test_completion_waits_for_safe_context_and_rejects_replaced_sequence(rig):
    prepare(rig)
    play(rig)
    rig.m.virtual_ticks = rig.device.playing['deadline_tick']
    rig.m.callbacks._safe_context = lambda: None
    assert not rig.device.maybe_start()
    rig.m.callbacks._safe_context = lambda: dict(rig.info)
    rig.m.write(rig.device.SEQUENCE, bytes(4))
    before = rig.cpu.snapshot()
    assert not rig.device.maybe_start()
    assert rig.cpu.snapshot() == before
    assert rig.device.owned is rig.device.playing is None


def test_disabled_host_output_does_not_change_native_device_success(rig):
    rig.audio.firmware_score = lambda *args, **kwargs: False
    prepare(rig)
    play(rig)
    assert rig.cpu.reg(0) == 0
    assert rig.device.playing is not None


@pytest.mark.parametrize('repeat', [0, 1])
def test_realtime_start_includes_render_time_without_consuming_timer_ticks(rig, repeat):
    r = rig
    now, samples = [1_000_000_000], []
    def clock_ns():
        samples.append(now[0])
        return now[0]
    clock = HostTickClock('650/3', clock_ns=clock_ns)
    assert clock.advance(ready=True) == 0
    now[0] = 2_000_000_000
    assert clock.advance(ready=True) == 216
    r.m.host_clock, r.m.timing_mode = clock, 'realtime'
    # Preserve a prior deterministic run's offset from host-clock elapsed ticks.
    r.m.virtual_ticks = 1000 + clock.emitted_ticks
    r.m.callbacks.queue = [dict(kind='tick', delta=17)]
    before = clock.snapshot()
    prepare(r)
    def render(score, **kwargs):
        now[0] += 300_000_000
        r.audio.played.append((score, kwargs))
    r.audio.firmware_score = render
    play(r, repeat)
    assert samples == [1_000_000_000, 2_000_000_000, 2_300_000_000]
    assert r.m.virtual_ticks == 1216
    assert clock.snapshot() == before
    assert r.m.callbacks.queue == [dict(kind='tick', delta=17)]
    assert r.device.playing['host_start_adjustment_ticks'] == 66
    assert r.device.playing['started_tick'] == 1282
    assert r.device.playing['deadline_tick'] == 1391
    assert r.m.u32(r.device.SEQUENCE + 16) == repeat
    # Even the fraction of the current tick is covered, preserving 500ms PCM.
    assert (1391 - 1000) * 3 * 1_000_000_000 >= (2_300_000_000 - clock.anchor_ns + 500_000_000) * 650


def test_realtime_start_clamps_a_regressed_clock_without_mutating_it(rig):
    r = rig
    now, samples = [1_000_000_000], []
    def clock_ns():
        samples.append(now[0])
        return now[0]
    clock = HostTickClock('650/3', clock_ns=clock_ns)
    clock.advance(ready=True)
    now[0] = 2_000_000_000
    clock.advance(ready=True)
    r.m.host_clock, r.m.timing_mode = clock, 'realtime'
    r.m.virtual_ticks = 500 + clock.emitted_ticks
    before = clock.snapshot()
    prepare(r)
    now[0] = 1_900_000_000
    play(r)
    assert samples == [1_000_000_000, 2_000_000_000, 1_900_000_000]
    assert clock.snapshot() == before
    assert r.device.playing['host_start_adjustment_ticks'] == 1
    assert r.device.playing['started_tick'] == 717
    assert r.device.playing['deadline_tick'] == 826


@pytest.mark.parametrize('mode,armed', [('deterministic', True), ('realtime', False)])
def test_non_realtime_or_unarmed_start_never_samples_host_clock(rig, mode, armed):
    r = rig
    clock = HostTickClock('650/3', clock_ns=lambda: 1_000_000_000)
    if armed:
        clock.advance(ready=True)
    def forbidden_sample():
        pytest.fail('Score start must not sample this host clock')
    clock.clock_ns = forbidden_sample
    r.m.host_clock, r.m.timing_mode = clock, mode
    before = clock.snapshot()
    prepare(r)
    play(r)
    assert clock.snapshot() == before
    assert r.device.playing['host_start_adjustment_ticks'] == 0
    assert r.device.playing['started_tick'] == 100
    assert r.device.playing['deadline_tick'] == 209
