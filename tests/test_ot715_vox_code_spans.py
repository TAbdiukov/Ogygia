"""Batch VOX provenance reads without caching authorization or widening coverage."""
import pytest

from ot715.vox_stream import _merged_code_spans, _merge_checked_code_spans
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_vox_stream import vox  # noqa: F401


def byte_union(proofs):
    result = {}
    for address, expected in proofs:
        for offset, value in enumerate(expected):
            previous = result.setdefault(address + offset, value)
            assert previous == value
    return result


def test_merge_preserves_exact_byte_union_for_overlap_containment_adjacency_and_holes():
    proofs = ((10,b'abcdef'), (12,b'cd'), (15,b'fgh'), (18,b'ij'),
              (30,b'kl'), (30,b'kl'), (31,b'lmn'))
    merged = _merged_code_spans(proofs)
    assert merged == ((10,b'abcdefghij'), (30,b'klmn'))
    assert byte_union(merged) == byte_union(proofs)
    assert 20 not in byte_union(merged)
    assert _merged_code_spans(tuple(reversed(proofs))) == merged


@pytest.mark.parametrize('item', [(), (1,), (1,b'a',2), (-1,b'a'), (True,b'a'),
    ('1',b'a'), (1,b''), (1,bytearray(b'a')), (1,'a'), (1 << 32,b'a'),
    ((1 << 32)-1,b'ab')])
def test_malformed_proof_cannot_be_cached_or_used_for_memory_reads(item):
    with pytest.raises(Trap, match='malformed'):
        _merged_code_spans((item,))


@pytest.mark.parametrize('proofs', [((10,b'abc'),(11,b'Xd')),
                                  ((11,b'Xd'),(10,b'abc')),
                                  ((10,b'abc'),(10,b'Abc'))])
def test_conflicting_overlap_is_rejected_instead_of_selecting_a_proof(proofs):
    with pytest.raises(Trap, match='disagree'):
        _merged_code_spans(proofs)


def test_cached_mapping_uses_current_proof_contents_and_keeps_only_bounded_expected_bytes():
    _merge_checked_code_spans.cache_clear()
    original = [[10,b'abc'], [12,b'cde']]
    assert _merged_code_spans(original) == ((10,b'abcde'),)
    assert _merged_code_spans(original) == ((10,b'abcde'),)
    assert _merge_checked_code_spans.cache_info().hits == 1
    original[0][1] = b'abX'
    with pytest.raises(Trap, match='disagree'):
        _merged_code_spans(original)
    for address in range(100):
        _merged_code_spans(((address,b'x'),))
    assert _merge_checked_code_spans.cache_info().currsize == 16


def test_original_mapping_reads_same_union_on_every_call_with_fewer_backend_crossings(vox, monkeypatch):
    machine, stream = vox
    proofs = stream._code_proofs()
    spans = _merged_code_spans(proofs)
    assert byte_union(spans) == byte_union(proofs)
    assert len(spans) < len(proofs) / 2
    assert sum(map(lambda row: len(row[1]),spans)) <= sum(map(lambda row: len(row[1]),proofs))
    raw_read, calls = machine.read, []
    def read(address, size):
        calls.append((address,size))
        return raw_read(address,size)
    monkeypatch.setattr(machine, 'read', read)
    stream._code()
    stream._code()  # A cached proof still reads and compares every protected byte.
    expected = [(address,len(original)) for address,original in spans]
    assert calls == expected * 2


def test_corruption_at_each_merged_span_start_middle_or_end_is_detected_after_cache_hit(vox):
    machine, stream = vox
    spans = _merged_code_spans(stream._code_proofs())
    stream._code()
    for address, original in spans:
        for offset in sorted({0,len(original)//2,len(original)-1}):
            target = address + offset
            expected = machine.read(target,1)
            try:
                machine.write(target,bytes((expected[0] ^ 1,)))
                with pytest.raises(Trap, match='original code/resource changed'):
                    stream._code()
            finally:
                machine.write(target,expected)
    stream._code()


def test_mapping_cache_adds_no_serialized_stream_fields_and_saved_proofs_are_rebuilt(vox, tmp_path):
    from ot715 import state
    from phoneemu.savestates import save_state, load_state
    from test_ot715_vox_saved_ownership import clear_saved_code_proofs
    machine, stream = vox
    fields = set(vars(stream))
    original = _merged_code_spans(stream._code_proofs())
    stream._code()
    assert set(vars(stream)) == fields
    clear_saved_code_proofs(machine,stream)
    path = tmp_path / 'merged-derived-proofs.ppst'
    save_state(machine,path)
    clone = load_state(machine,path)
    try:
        restored = clone.dsp_mailbox.guard.vox_stream
        assert _merged_code_spans(restored._code_proofs()) == original
        restored._code()
        address, expected = original[0]
        clone.write(address,bytes((expected[0] ^ 1,)))
        with pytest.raises(Trap, match='original code/resource changed'):
            restored._code()
    finally:
        state.dispose(clone)
