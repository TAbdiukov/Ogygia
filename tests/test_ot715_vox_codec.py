"""Independent HR engine, verified original packing and strict provenance."""
import ctypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest

from ot715 import vox_codec as codec
from ot715.vox_resources import VoxResources, _frames


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('build_ot715_vox_codec', ROOT / 'scripts/build_ot715_vox_codec.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
HASHES = json.loads((ROOT / 'tests/fixtures/ot715_vox_preview_hashes.json').read_text())


@pytest.fixture(scope='module')
def native():
    if not any(path.is_file() for path in codec._candidate_paths()):
        pytest.skip('Build the independent OT715 VOX codec with scripts/build_ot715_vox_codec.py')
    return codec._load_library()


@pytest.fixture(scope='module')
def original():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original image')
    return VoxResources(Path(filename).read_bytes())


@pytest.mark.parametrize('frame,flag', [(b'',0x0200),(bytes(13),0x0200),
    (bytes(15),0x0200),(bytearray(14),0x0200),(bytes(14),0),(bytes(14),0x0210),
    (bytes(14),0x8200),(bytes(14),True),(bytes(14),'512')])
def test_rejects_unverified_frame_shapes_and_flags(frame, flag):
    with pytest.raises(ValueError):
        codec.unpack_frame(frame, flag)


def test_unpacked_taf_is_independent_of_speech_parameters():
    assert codec.unpack_frame(bytes(14),0x0200) == (0,) * 22
    assert codec.unpack_frame(bytes(14),0x4200) == (0,) * 21 + (1,)


def test_native_importance_voicing_bits_are_93_and_94():
    frame = bytearray(14)
    frame[11] = 0x20
    assert codec.unpack_frame(bytes(frame),0x0200)[5] == 1
    frame[11] = 0x40
    assert codec.unpack_frame(bytes(frame),0x0200)[5] == 2
    frame[11] = 0x60
    assert codec.unpack_frame(bytes(frame),0x0200)[5] == 3


@pytest.mark.parametrize('frames,flags', [([],[]),([bytes(14)],[]),([], [0x0200]),
    ([bytes(14)],[0x0200,0x0200])])
def test_decode_rejects_inconsistent_extents_before_native_loading(frames,flags):
    with pytest.raises(ValueError):
        codec.decode(frames,flags)


def test_standard_homing_and_full_precision_have_reproducible_reset(native):
    # Public standard decoder homing parameters from GSM06.06, not firmware.
    parameters = (0,0x371,0x15E,0xC3,1,0,0x47,0x4A,0,0x09,0x26,0x07,0,0,0,0,0,0)
    params = [parameters + (0,0,0,0)] * 3
    assert codec._decode_parameters(params,full_precision=False) == b'\x08\x00' * 480
    assert codec._decode_parameters(params,full_precision=True) == b'\x08\x00' * 480


@pytest.mark.parametrize('values', [(-1,), (65536,), (True,), ('1',)])
def test_parameters_cannot_wrap_across_ctypes_boundary(values):
    with pytest.raises(ValueError):
        codec._decode_parameters([values + (0,) * 21])


def test_native_abi_rejects_invalid_input_before_allocating(native):
    parameters = (ctypes.c_int16 * 22)()
    pcm = (ctypes.c_int16 * 160)()
    assert native.ot715_vox_decode_parameters(parameters,0,pcm,1) == -1
    parameters[0] = 32
    assert native.ot715_vox_decode_parameters(parameters,1,pcm,1) == -1


@pytest.mark.parametrize('expected', HASHES['clips'], ids=lambda row: row['filename'])
def test_original_resource_pcm_matches_independent_original_preview(native, original, expected):
    resource = next(row for row in original.resources if row.filename == expected['filename'])
    _,_,frames,flags = _frames(resource.data)
    pcm = codec.decode(frames,flags)
    assert len(frames) == expected['frames']
    assert pcm.sample_rate == 8000
    assert pcm.sample_count == expected['frames'] * 160
    assert hashlib.sha256(pcm.pcm).hexdigest() == expected['pcm_sha256']
    assert pcm.metadata()['original_dsp_execution'] is False


def test_guest_accepted_prefix_replay_is_identical_and_isolated(native, original):
    resource = next(row for row in original.resources if row.filename == 'shoot_1.vox')
    _,_,frames,flags = _frames(resource.data)
    full = codec.decode(frames,flags).pcm
    for count in (1,2,11,12,13,len(frames)):
        prefix = codec.decode(frames[:count],flags[:count]).pcm
        assert prefix == full[:320 * count]
    other = next(row for row in original.resources if row.filename == 'Cow.VOX')
    _,_,other_frames,other_flags = _frames(other.data)
    codec.decode(other_frames,other_flags)
    assert codec.decode(frames,flags).pcm == full


@pytest.mark.parametrize('expected', HASHES['clips'], ids=lambda row: row['filename'])
def test_incremental_decoder_matches_original_preview_without_prefix_replay(native, original, expected,
                                                                           monkeypatch):
    resource = next(row for row in original.resources if row.filename == expected['filename'])
    _,_,frames,flags = _frames(resource.data)
    def no_replay(*args, **kwargs):
        pytest.fail('Live frame decoding must not replay the accepted prefix')
    monkeypatch.setattr(codec, '_decode_parameters', no_replay)
    with codec.Decoder() as decoder:
        chunks = [decoder.decode(frame, flag) for frame, flag in zip(frames, flags)]
        assert decoder.decoded_frames == len(frames)
    assert all(chunk.sample_rate == 8000 and chunk.sample_count == 160 for chunk in chunks)
    pcm = b''.join(chunk.pcm for chunk in chunks)
    assert hashlib.sha256(pcm).hexdigest() == expected['pcm_sha256']


def test_incremental_instances_and_reconstructed_prefix_keep_independent_predictors(native, original):
    resource = next(row for row in original.resources if row.filename == 'Cuckoo.VOX')
    _,_,frames,flags = _frames(resource.data)
    expected = codec.decode(frames, flags).pcm
    with codec.Decoder() as first, codec.Decoder() as second:
        for index, (frame, flag) in enumerate(zip(frames, flags)):
            assert first.decode(frame, flag).pcm == expected[index*320:(index+1)*320]
            if index < 13:
                assert second.decode(frame, flag).pcm == expected[index*320:(index+1)*320]
        # A retained encoded prefix reconstructs a new disposable predictor.
        for index in range(13, len(frames)):
            assert second.decode(frames[index], flags[index]).pcm == expected[index*320:(index+1)*320]


def test_invalid_incremental_input_does_not_advance_predictor(native, original):
    resource = next(row for row in original.resources if row.filename == 'Yeah.VOX')
    _,_,frames,flags = _frames(resource.data)
    expected = codec.decode(frames[:2], flags[:2]).pcm
    with codec.Decoder() as decoder:
        assert decoder.decode(frames[0], flags[0]).pcm == expected[:320]
        for frame, flag in ((b'',0x0200), (frames[1],0x8200)):
            with pytest.raises(ValueError):
                decoder.decode(frame, flag)
        assert decoder.decoded_frames == 1
        parameters = (ctypes.c_int16 * 22)()
        parameters[0] = 32
        pcm = (ctypes.c_int16 * 160)()
        assert native.ot715_vox_decoder_frame(decoder._state, parameters, pcm) == -1
        assert decoder.decode(frames[1], flags[1]).pcm == expected[320:]


def test_incremental_native_rejects_null_inputs(native):
    parameters = (ctypes.c_int16 * 22)()
    pcm = (ctypes.c_int16 * 160)()
    assert native.ot715_vox_decoder_frame(None, parameters, pcm) == -1
    with codec.Decoder() as decoder:
        assert native.ot715_vox_decoder_frame(decoder._state, None, pcm) == -1
        assert native.ot715_vox_decoder_frame(decoder._state, parameters, None) == -1
    native.ot715_vox_decoder_destroy(None)


def test_incremental_close_is_idempotent_and_live_pointer_cannot_be_saved(native):
    import pickle
    decoder = codec.Decoder()
    with pytest.raises(TypeError, match='not saved'):
        pickle.dumps(decoder)
    decoder.close()
    decoder.close()
    with pytest.raises(ValueError, match='closed'):
        decoder.decode(bytes(14),0x0200)
    with pytest.raises(ValueError, match='closed'):
        decoder.__enter__()
    with codec.Decoder() as fresh:
        assert fresh.decode(bytes(14),0x0200).pcm == codec.decode([bytes(14)],[0x0200]).pcm


def test_incremental_allocation_failure_has_no_decoder_to_free(monkeypatch):
    class Unavailable:
        def ot715_vox_decoder_create(self):
            return None
        def ot715_vox_decoder_destroy(self, state):
            pytest.fail('Failed allocation cannot own a native decoder')
    monkeypatch.setattr(codec, '_load_library', lambda: Unavailable())
    with pytest.raises(MemoryError, match='allocation failed'):
        codec.Decoder()


def test_original_preview_precision_retains_only_the_standard_final_mask_bits(native, original):
    resource = next(row for row in original.resources if row.filename == 'shoot_1.vox')
    _,_,frames,flags = _frames(resource.data)
    parameters = [codec.unpack_frame(frame,flag) for frame,flag in zip(frames,flags)]
    full = codec._decode_parameters(parameters,full_precision=True)
    standard = codec._decode_parameters(parameters,full_precision=False)
    import struct
    samples = struct.unpack('<' + 'H' * (len(full) // 2),full)
    assert full != standard
    assert standard == struct.pack('<' + 'H' * len(samples),*(sample & 0xFFF8 for sample in samples))


def test_original_converter_identity_is_checked_before_creating_a_vm(monkeypatch):
    spec = importlib.util.spec_from_file_location('validate_ot715_vox_codec',ROOT / 'scripts/validate_ot715_vox_codec.py')
    validator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)
    def no_vm(*args,**kwargs):
        pytest.fail('Unverified original converter must not execute')
    monkeypatch.setattr(validator,'Uc',no_vm)
    with pytest.raises(ValueError,match='exact OT-715 CD'):
        validator.OriginalPreview(b'wrong original converter')


def test_build_cache_requires_exact_source_set_and_library(tmp_path):
    source = tmp_path / 'native'
    (source / 'gsmhr').mkdir(parents=True)
    (source / 'vox_decoder.c').write_text('own wrapper')
    (source / 'gsmhr/one.c').write_text('independent decoder')
    (source / 'gsmhr/one.h').write_text('header')
    output = tmp_path / 'build'
    output.mkdir()
    library = output / builder.DLL_NAME
    library.write_bytes(b'known generated library')
    hashes = builder.source_hashes(source)
    metadata = dict(abi=builder.ABI,library=builder.DLL_NAME,sources=hashes,source_sha256=builder.source_digest(hashes),
                    library_sha256=hashlib.sha256(library.read_bytes()).hexdigest(),library_bytes=library.stat().st_size)
    (output / 'build.json').write_text(json.dumps(metadata))
    assert builder.cached_build(source,output) == metadata
    for name in (None,'wrong-codec.dll'):
        changed = dict(metadata)
        if name is None:
            changed.pop('library')
        else:
            changed['library'] = name
        (output / 'build.json').write_text(json.dumps(changed))
        assert builder.cached_build(source,output) is None
    (output / 'build.json').write_text(json.dumps(metadata))
    (source / 'gsmhr/one.h').write_text('changed header')
    assert builder.cached_build(source,output) is None
    (source / 'gsmhr/one.h').write_text('header')
    library.write_bytes(b'modified library')
    assert builder.cached_build(source,output) is None


def test_library_loader_rejects_tampered_identity_before_dll_execution(tmp_path,monkeypatch):
    library = tmp_path / codec.DLL_NAME
    library.write_bytes(b'invalid generated library')
    (tmp_path / 'build.json').write_text(json.dumps(dict(abi=1,library=codec.DLL_NAME,library_sha256='0'*64)))
    codec._load_library.cache_clear()
    monkeypatch.setattr(codec,'_candidate_paths',lambda: iter([library]))
    try:
        with pytest.raises(OSError,match='provenance'):
            codec._load_library()
    finally:
        codec._load_library.cache_clear()
