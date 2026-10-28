"""Synthetic reader tests; these do not establish a native phone protocol."""
from hashlib import sha256
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def acquisition(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    return importlib.import_module('uart_acquisition')


def manifest(directory):
    return json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))


def test_all_byte_values_repeated_reads_and_short_final_block(acquisition, tmp_path):
    source = bytes(range(256)) + b'\x10\x03\x00\xfftail'
    calls = []
    def reader(address, count):
        calls.append((address, count))
        return source[address-0x2800000:address-0x2800000+count]
    output = tmp_path / 'dump'
    result = acquisition.acquire(reader, output,
        acquisition.AcquisitionConfig(0x2800000, len(source), block_size=64))
    assert (output / 'firmware.bin').read_bytes() == source
    assert not (output / 'firmware.bin.part').exists()
    assert result == manifest(output)
    assert result['complete'] and result['completed_bytes'] == len(source)
    assert result['sha256'] == sha256(source).hexdigest()
    assert len(calls) == len(result['blocks'])*3
    assert all(block['attempts'] == 3 and block['matching_reads'] == 3
               for block in result['blocks'])


def test_transient_corruption_selects_complete_observed_majority(acquisition, tmp_path):
    samples = iter((b'bad!', b'good', b'good'))
    output = tmp_path / 'dump'
    result = acquisition.acquire(lambda *_: next(samples), output,
        acquisition.AcquisitionConfig(0, 4))
    assert (output / 'firmware.bin').read_bytes() == b'good'
    assert result['blocks'][0]['matching_reads'] == 2
    events = [json.loads(line) for line in (output / 'attempts.jsonl').read_text().splitlines()]
    assert [row['status'] for row in events] == ['sample']*3 + ['accepted']


def test_errors_and_short_replies_are_not_votes(acquisition, tmp_path):
    calls = 0
    def reader(*_):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise TimeoutError('Synthetic missing target reply')
        if calls == 2:
            return b'\0'
        return b'data'
    output = tmp_path / 'dump'
    result = acquisition.acquire(reader, output, acquisition.AcquisitionConfig(0, 4))
    assert calls == 5
    assert result['blocks'][0]['attempts'] == 5
    assert result['blocks'][0]['valid_reads'] == 3
    assert (output / 'firmware.bin').read_bytes() == b'data'


def test_two_valid_matches_below_required_reads_never_complete(acquisition, tmp_path):
    calls = 0
    def reader(*_):
        nonlocal calls
        calls += 1
        if calls <= 2:
            return b'data'
        raise TimeoutError('Synthetic missing replies')
    output = tmp_path / 'dump'
    with pytest.raises(acquisition.AcquisitionError, match='No whole-block agreement'):
        acquisition.acquire(reader, output, acquisition.AcquisitionConfig(0, 4))
    assert calls == 5 and not (output / 'firmware.bin').exists()
    assert (output / 'firmware.bin.part').read_bytes() == b''
    result = manifest(output)
    assert result['status'] == 'failed' and not result['complete']
    assert result['current_block']['valid_reads'] == 2


def test_disagreement_never_fabricates_per_byte_majority(acquisition, tmp_path):
    # Each byte has a majority, but no whole block does.
    samples = iter((b'100', b'010', b'001', b'111', b'000'))
    output = tmp_path / 'dump'
    with pytest.raises(acquisition.AcquisitionError):
        acquisition.acquire(lambda *_: next(samples), output, acquisition.AcquisitionConfig(0, 3))
    assert (output / 'firmware.bin.part').read_bytes() == b''
    assert not (output / 'firmware.bin').exists()
    assert manifest(output)['total_attempts'] == 5


def test_keyboard_interrupt_preserves_verified_prefix_only(acquisition, tmp_path):
    def reader(address, count):
        if address >= 4:
            raise KeyboardInterrupt()
        return b'abcd'
    output = tmp_path / 'dump'
    with pytest.raises(KeyboardInterrupt):
        acquisition.acquire(reader, output, acquisition.AcquisitionConfig(0, 8, block_size=4))
    assert (output / 'firmware.bin.part').read_bytes() == b'abcd'
    assert not (output / 'firmware.bin').exists()
    result = manifest(output)
    assert not result['complete'] and result['status'] == 'interrupted'
    assert result['completed_bytes'] == 4
    assert result['blocks'][0]['sha256'] == sha256(b'abcd').hexdigest()


def test_existing_directory_is_refused_without_modifying_it(acquisition, tmp_path):
    output = tmp_path / 'dump'
    output.mkdir()
    (output / 'firmware.bin').write_bytes(b'Existing user data')
    with pytest.raises(FileExistsError):
        acquisition.acquire(lambda *_: b'x', output, acquisition.AcquisitionConfig(0, 1))
    assert (output / 'firmware.bin').read_bytes() == b'Existing user data'
    assert list(output.iterdir()) == [output / 'firmware.bin']


def test_local_saved_corruption_rejects_promotion(acquisition, tmp_path):
    output = tmp_path / 'dump'
    def corrupt(_):
        (output / 'firmware.bin.part').write_bytes(b'bad!')
    with pytest.raises(acquisition.AcquisitionError, match='block hash verification'):
        acquisition.acquire(lambda *_: b'good', output,
            acquisition.AcquisitionConfig(0, 4), progress=corrupt)
    assert not (output / 'firmware.bin').exists()
    assert not manifest(output)['complete']


def test_interrupt_immediately_after_promotion_restores_partial_and_manifest(
        acquisition, tmp_path, monkeypatch):
    output = tmp_path / 'dump'
    part, final = output / 'firmware.bin.part', output / 'firmware.bin'
    replace = acquisition.os.replace
    interrupted = False
    def replace_then_interrupt(source, destination):
        nonlocal interrupted
        replace(source, destination)
        if Path(source) == part and Path(destination) == final and not interrupted:
            interrupted = True
            raise KeyboardInterrupt('Synthetic signal after successful promotion')
    monkeypatch.setattr(acquisition.os, 'replace', replace_then_interrupt)
    with pytest.raises(KeyboardInterrupt, match='successful promotion'):
        acquisition.acquire(lambda *_: b'good', output,
                            acquisition.AcquisitionConfig(0, 4))
    assert interrupted and part.read_bytes() == b'good'
    assert not final.exists()
    result = manifest(output)
    assert result['complete'] is False and result['status'] == 'interrupted'
    assert result['output'] == part.name and result['completed_bytes'] == 4
    assert result['sha256'] == sha256(b'good').hexdigest()


def test_failed_completion_manifest_rolls_back_final_output(
        acquisition, tmp_path, monkeypatch):
    output = tmp_path / 'dump'
    save = acquisition._save_manifest
    def fail_complete(path, document):
        if document['complete']:
            raise OSError('Synthetic failure recording completion')
        return save(path, document)
    monkeypatch.setattr(acquisition, '_save_manifest', fail_complete)
    with pytest.raises(OSError, match='recording completion'):
        acquisition.acquire(lambda *_: b'good', output,
                            acquisition.AcquisitionConfig(0, 4))
    assert (output / 'firmware.bin.part').read_bytes() == b'good'
    assert not (output / 'firmware.bin').exists()
    result = manifest(output)
    assert result['complete'] is False and result['status'] == 'failed'
    assert result['output'] == 'firmware.bin.part'


@pytest.mark.parametrize('kwargs', (
    dict(start=-1, length=1), dict(start=2**32-1, length=2),
    dict(start=0, length=0), dict(start=True, length=1),
    dict(start=0, length=1, reads=1), dict(start=0, length=1, reads=6),
    dict(start=0, length=1, block_size=0),
))
def test_invalid_acquisition_parameters_reject(acquisition, kwargs):
    with pytest.raises(ValueError):
        acquisition.AcquisitionConfig(**kwargs)
