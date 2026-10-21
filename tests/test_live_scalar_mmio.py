"""Live board scalars retain every original load and its observation guards."""
import ctypes
import gc
import struct
import weakref

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R2

from phoneemu.native_hooks import NativeHooks
from test_scalar_mmio import ADDRESS, BASE, PC, Scalar


class LiveScalar(Scalar):
    def __init__(self, *, shift=0, stable=True):
        self.source = ctypes.c_uint32(7 << shift)
        self.shift = shift
        super().__init__(stable=stable)
        if not self.cache.live_scalar_reads_available:
            pytest.skip('optional live scalar-MMIO native extension is unavailable')

    @property
    def value(self):
        return (self.source.value >> self.shift) & 0xFFFF

    @value.setter
    def value(self, value):
        mask = 0xFFFF << self.shift
        self.source.value = (self.source.value & ~mask) | (value << self.shift)

    def proof(self):
        return super().proof() | dict(source=self.source, shift=self.shift)


@pytest.mark.parametrize('shift', [0, 16])
def test_live_source_is_read_fresh_and_journaled_in_exact_order(shift):
    scalar = LiveScalar(shift=shift)
    values = [7, 7, 0xFFFF, 0, 19, 19]
    for value in values:
        scalar.source.value = (0xCAFE << (16-shift)) | (value << shift)
        scalar.value = value
        assert scalar.load() == value
    scalar.flush()
    assert len(scalar.slow_reads) == 1
    assert scalar.rows == [
        ('ordinary' if i == 0 else 'scalar', ADDRESS-BASE, value, repeat)
        for i, (value, repeat) in enumerate(zip(values, [1, 2, 1, 1, 1, 2]))]
    assert scalar.uc.reg_read(UC_ARM_REG_CPSR) == 0xD3


@pytest.mark.parametrize('stable', [False, True])
@pytest.mark.parametrize('native_repeated', [False, True])
def test_live_source_keeps_architectural_write_revocation(stable, native_repeated):
    scalar = LiveScalar(stable=stable)
    if native_repeated:
        scalar.store()
    scalar.load()
    scalar.store()
    scalar.value = 23
    assert scalar.load() == 23
    scalar.flush()
    assert len(scalar.slow_reads) == (1 if stable else 2)
    assert scalar.rows[-1] == ('scalar' if stable else 'ordinary', ADDRESS-BASE, 23, 1)


@pytest.mark.parametrize('change', ['cpsr', 'code', 'address', 'disabled', 'cleared', 'revoked'])
def test_live_source_keeps_original_context_and_owner_proofs(change):
    scalar = LiveScalar()
    scalar.load()
    scalar.learning = False
    scalar.value = 29
    if change == 'cpsr':
        scalar.uc.reg_write(UC_ARM_REG_CPSR, 0x53)
    elif change == 'code':
        scalar.uc.mem_write(PC, struct.pack('<I', 0xE1D010B0))
        scalar.uc.ctl_remove_cache(PC, PC+4)
    elif change == 'address':
        scalar.uc.reg_write(UC_ARM_REG_R0, ADDRESS+2)
    elif change == 'disabled':
        scalar.cache.end_scalar_reads()
    elif change == 'cleared':
        scalar.cache.invalidate_scalar_reads()
    else:
        scalar.cache.clear_scalar_values([ADDRESS-BASE])
    scalar.load()
    assert len(scalar.slow_reads) == 2


def test_live_interval_requires_authorization_then_samples_current_value():
    scalar = LiveScalar()
    scalar.load()
    scalar.cache.end_scalar_reads()
    scalar.cache.begin_scalar_reads()
    scalar.value = 31
    scalar.learning = False
    assert scalar.load() == 31
    assert len(scalar.slow_reads) == 2
    scalar.cache.publish_scalar_values([(ADDRESS-BASE, 31)])
    scalar.value = 37
    assert scalar.load() == 37
    assert len(scalar.slow_reads) == 2


@pytest.mark.parametrize('displacement', [2, 0xA8, 0xAC, 254])
def test_positive_arm_immediate_load_keeps_original_operand_and_live_value(displacement):
    scalar = LiveScalar()
    opcode = 0xE1D020B0 | ((displacement & 0xF0) << 4) | (displacement & 15)
    code = struct.pack('<I', opcode)
    scalar.uc.mem_write(PC, code)
    scalar.uc.reg_write(UC_ARM_REG_R0, ADDRESS-displacement)
    proof = scalar.proof
    scalar.proof = lambda: proof() | dict(code=code, address_addend=displacement)
    assert scalar.load() == 7
    scalar.value = 47
    assert scalar.load() == 47
    assert len(scalar.slow_reads) == 1
    scalar.uc.reg_write(UC_ARM_REG_R0, ADDRESS-displacement+2)
    assert scalar.load() == 47
    assert len(scalar.slow_reads) == 2


@pytest.mark.parametrize('displacement', [0, 2, 62])
def test_live_thumb_halfword_retains_original_load_and_displacement(displacement):
    scalar = LiveScalar()
    code = struct.pack('<H', 0x8802 | ((displacement//2) << 6))
    scalar.uc.mem_write(PC, code)
    scalar.uc.reg_write(UC_ARM_REG_R0, ADDRESS-displacement)
    proof = scalar.proof
    scalar.proof = lambda: proof() | dict(code=code, address_addend=displacement)
    for value in [7, 53]:
        scalar.value = value
        scalar.core.cpu.branch(PC | 1)
        scalar.core.cpu.run(1)
        assert scalar.uc.reg_read(UC_ARM_REG_PC) == PC+2
        assert scalar.uc.reg_read(UC_ARM_REG_R2) == value
    assert len(scalar.slow_reads) == 1


@pytest.mark.parametrize('opcode', [0xE15020B2, 0xE1F020B2, 0xE0D020B2])
def test_live_arm_offset_proof_rejects_subtraction_writeback_and_postindex(opcode):
    scalar = LiveScalar()
    scalar.repeat = 1
    with pytest.raises(ValueError, match='address operand'):
        scalar.cache.learn_scalar_read(**(scalar.proof() |
            dict(code=struct.pack('<I', opcode), address_addend=2)))


def test_relearning_constant_rule_clears_old_source_and_retains_source_lifetime():
    scalar = LiveScalar()
    scalar.load()
    original_source = scalar.source
    reference = weakref.ref(original_source)
    scalar.cache.invalidate_scalar_reads()
    scalar.source = ctypes.c_uint32(11)
    scalar.load()
    scalar.flush()
    assert scalar.cache.learn_scalar_read(**(scalar.proof() | dict(source=None, shift=0)))
    assert scalar.cache.scalar.sources[0] is None
    assert scalar.cache.scalar.shifts[0] == 0
    scalar.value = 41
    assert scalar.load() == 11
    del original_source
    gc.collect()
    assert reference() is not None
    scalar.cache.close()
    gc.collect()
    assert reference() is None


@pytest.mark.parametrize('change', [dict(source=ctypes.c_uint16(7)),
    dict(source=ctypes.c_uint64(7)), dict(source=7), dict(source=ctypes.c_uint32(8)),
    dict(shift=-1), dict(shift=1), dict(shift=32), dict(shift=False),
    dict(source=None, shift=16)])
def test_live_source_proof_rejects_wrong_type_shift_or_value(change):
    scalar = LiveScalar()
    scalar.repeat = 1
    with pytest.raises(ValueError, match='halfword source'):
        scalar.cache.learn_scalar_read(**(scalar.proof() | change))


@pytest.mark.parametrize('repeat', [4095, 65535])
def test_live_source_preserves_ordinary_diagnostic_boundaries(repeat):
    scalar = LiveScalar()
    scalar.load()
    scalar.repeat = repeat
    scalar.cache.counter.polls[0].repeat = repeat
    if repeat == 65535:
        with pytest.raises(ValueError, match='ordinary diagnostic limit'):
            scalar.load()
    else:
        scalar.load()
    assert len(scalar.slow_reads) == 2


def test_live_source_flushes_full_shared_ring_before_next_native_read():
    scalar = LiveScalar()
    for i in range(130):
        scalar.value = i
        assert scalar.load() == i
    scalar.flush()
    assert len(scalar.slow_reads) == 2
    assert [row[2] for row in scalar.rows] == list(range(130))


@pytest.mark.parametrize('outer', ['scalar', 'committed', 'latch'])
def test_live_mapper_selects_each_additive_read_entry_without_prefix_changes(monkeypatch, outer):
    if outer == 'scalar':
        monkeypatch.setattr(NativeHooks, 'committed_poll_available', property(lambda self: False))
    elif outer == 'committed':
        monkeypatch.setattr(NativeHooks, 'request_latch_available', property(lambda self: False))
    scalar = LiveScalar()
    assert scalar.load() == 7
    scalar.value = 43
    assert scalar.load() == 43
    assert len(scalar.slow_reads) == 1
    assert scalar.cache.committed_polls_available == (outer != 'scalar')
    assert scalar.cache.request_latches_available == (outer == 'latch')


def test_helper_without_live_exports_retains_constant_scalar_support(monkeypatch):
    scalar = LiveScalar()
    helper, library = scalar.cache._helper, scalar.cache._helper.library

    class OlderLibrary:
        def __getattr__(self, name):
            if name.startswith('phoneemu_live_'):
                raise AttributeError(name)
            return getattr(library, name)

    helper.library = OlderLibrary()
    assert helper.scalar_mmio_available
    assert not helper.live_scalar_reads_available
    # Construct a fresh mapping through the actual old-export selection path.
    monkeypatch.setattr(NativeHooks, 'live_scalar_reads_available', property(lambda self: False))
    scalar = Scalar(stable=True)
    assert scalar.cache.scalar_reads_available
    assert not scalar.cache.live_scalar_reads_available
    scalar.repeat = 1
    source = ctypes.c_uint32(scalar.value)
    assert not scalar.cache.learn_scalar_read(**(scalar.proof() | dict(source=source)))
    assert scalar.load() == 7
    assert scalar.load() == 7
    assert len(scalar.slow_reads) == 1
