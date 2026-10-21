"""Original-data OT-715 VOX decoding through an independent GSM-HR library.

The original PC Suite identifies codec2 as GSM-HR, reads little-endian words
least-significant-bit first and supplies the importance-ordered parameters.
Its preview retains full16 PCM precision. This module reproduces that boundary;
it does not emulate the unidentified original DSP or admit other VOX codecs.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys


ENGINE_POLICY = 'ot715-gsmhr-r5-preview16-v1'
PACKING = 'ot715-gsmhr-lsb16-importance-v1'
SAMPLE_RATE = 8000
SAMPLES_PER_FRAME = 160
MAX_FRAMES = 65535
ABI = 2
DLL_NAME = 'ot715_vox.dll' if sys.platform == 'win32' else 'libot715_vox.dylib' if sys.platform == 'darwin' else 'libot715_vox.so'

# Canonical parameter-bit indices for original importance order. These factual
# codec mappings were independently checked against the original producer.
# The unvoiced LPC2 positions78/80 retain the original OT-715 producer ordering.
_UNVOICED = (
    3,25,52,71,90,109,15,19,20,21,22,23,26,27,28,29,30,31,61,62,63,64,65,66,
    67,68,74,75,76,77,78,79,80,81,82,83,84,32,4,33,60,59,58,57,56,55,49,48,
    47,46,45,44,43,42,41,40,39,38,37,36,111,92,73,54,24,110,91,72,53,14,
    13,12,11,10,108,89,70,51,18,17,16,107,88,69,50,9,8,7,6,2,5,1,0,35,34,
    106,105,104,103,102,101,100,99,98,97,96,95,94,93,87,86,85,
)
_VOICED = (
    13,14,18,19,20,53,71,89,107,54,72,90,108,55,73,91,109,44,45,46,47,48,
    49,50,51,52,62,63,64,65,68,69,70,80,66,67,56,74,92,110,57,75,93,111,
    33,24,32,97,31,23,96,79,61,43,95,78,60,42,30,29,28,22,27,26,21,4,25,
    15,94,77,59,41,3,76,58,40,39,17,16,12,11,10,9,2,38,37,36,8,7,6,5,1,
    0,35,34,106,105,104,103,102,101,100,99,98,88,87,86,85,84,83,82,81,
)


@dataclass(frozen=True)
class VoxPCM:
    pcm: bytes
    sample_rate: int = SAMPLE_RATE
    codec: str = 'GSM-HR'
    packing: str = PACKING
    engine_policy: str = ENGINE_POLICY

    @property
    def sample_count(self):
        return len(self.pcm) // 2

    def metadata(self):
        return dict(codec=self.codec, packing=self.packing, engine_policy=self.engine_policy,
                    sample_rate=self.sample_rate, sample_count=self.sample_count,
                    channels=1, sample_bits=16, samples_per_frame=SAMPLES_PER_FRAME,
                    original_dsp_execution=False, original_pc_preview_precision=True)


def unpack_frame(frame: bytes, flag: int) -> tuple[int, ...]:
    """Return the verified no-DTX HR parameters, BFI/UFI/SID/TAF included."""
    if not isinstance(frame, bytes) or len(frame) != 14:
        raise ValueError('OT715 GSM-HR requires fourteen encoded bytes per frame')
    if type(flag) is not int or flag not in (0x0200, 0x4200):
        raise ValueError('OT715 GSM-HR admits only original good-speech HR frame flags')
    voiced = bool(frame[11] & 0x60)  # Original bit93/94, not canonical order.
    widths = (5,11,9,8,1,2) + ((8,9,5,4,9,5,4,9,5,4,9,5) if voiced else (7,7,5)*4)
    canonical = [0] * 112
    for index, position in enumerate(_VOICED if voiced else _UNVOICED):
        canonical[position] = (frame[index // 8] >> (index % 8)) & 1
    parameters, offset = [], 0
    for width in widths:
        value = 0
        for bit in canonical[offset:offset + width]:
            value = (value << 1) | bit
        parameters.append(value)
        offset += width
    # The supported original catalogue is encoded without DTX. Other producer
    # policies require their own SID classification evidence before admission.
    if parameters[4] == 1 and all(value == (1 << width) - 1
                                 for value, width in zip(parameters[5:], widths[5:])):
        raise ValueError('OT715 VOX SID frames require a separately verified DTX policy')
    return tuple(parameters) + (0, 0, 0, (flag >> 14) & 1)


def _candidate_paths():
    package = Path(__file__).resolve().parent
    yield package / 'native' / DLL_NAME
    if not getattr(sys, 'frozen', False):
        yield package.parents[1] / 'build' / 'ot715-vox' / DLL_NAME


def _source_digest(source):
    files = [source / 'vox_decoder.c', *sorted((source / 'gsmhr').glob('*.c')),
             *sorted((source / 'gsmhr').glob('*.h'))]
    hashes = {path.relative_to(source).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in files}
    return hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@lru_cache(maxsize=1)
def _load_library():
    library_path = next((path for path in _candidate_paths() if path.is_file()), None)
    if library_path is None:
        raise OSError('OT715 VOX decoder is absent; run python scripts/build_ot715_vox_codec.py --zig PATH (or --cc PATH)')
    try:
        metadata = json.loads(library_path.with_name('build.json').read_text())
        if (metadata.get('abi') != ABI or metadata.get('library') != DLL_NAME
                or metadata.get('library_sha256') != hashlib.sha256(library_path.read_bytes()).hexdigest()
                or metadata.get('library_bytes') != library_path.stat().st_size):
            raise ValueError('generated library identity differs')
        if not getattr(sys, 'frozen', False):
            source = Path(__file__).resolve().parent / 'native'
            if metadata.get('source_sha256') != _source_digest(source):
                raise ValueError('generated decoder source differs')
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise OSError('OT715 VOX decoder provenance failed; rebuild the decoder') from error
    library = ctypes.CDLL(str(library_path))
    library.ot715_vox_abi.argtypes = []
    library.ot715_vox_abi.restype = ctypes.c_uint32
    if library.ot715_vox_abi() != ABI:
        raise OSError('OT715 VOX decoder ABI differs; rebuild the decoder')
    library.ot715_vox_decode_parameters.argtypes = [ctypes.POINTER(ctypes.c_int16), ctypes.c_uint32,
                                                  ctypes.POINTER(ctypes.c_int16), ctypes.c_uint32]
    library.ot715_vox_decode_parameters.restype = ctypes.c_int
    library.ot715_vox_decoder_create.argtypes = []
    library.ot715_vox_decoder_create.restype = ctypes.c_void_p
    library.ot715_vox_decoder_destroy.argtypes = [ctypes.c_void_p]
    library.ot715_vox_decoder_destroy.restype = None
    library.ot715_vox_decoder_frame.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16),
                                              ctypes.POINTER(ctypes.c_int16)]
    library.ot715_vox_decoder_frame.restype = ctypes.c_int
    return library


def _pcm16le(pcm):
    # ctypes scalar storage is native endian. The output contract is PCM16LE.
    if sys.byteorder == 'little':
        return bytes(pcm)
    import struct
    return struct.pack('<' + 'h' * len(pcm), *pcm)


class Decoder:
    """One live GSM-HR predictor, advanced by accepted native frames only.

    This disposable output cache is not guest state. Replaying an accepted
    encoded prefix into a new instance reconstructs it after a saved-state load.
    Retaining the predictor avoids decoding a growing prefix on every 20ms frame.
    """

    def __init__(self):
        self._state = None
        self._library = _load_library()
        self._state = self._library.ot715_vox_decoder_create()
        if self._state is None:
            raise MemoryError('OT715 GSM-HR decoder allocation failed')
        self.decoded_frames = 0

    def decode(self, frame: bytes, flag: int) -> VoxPCM:
        if self._state is None:
            raise ValueError('OT715 GSM-HR decoder is closed')
        parameters = unpack_frame(frame, flag)
        native = (ctypes.c_int16 * 22)(*parameters)
        pcm = (ctypes.c_int16 * SAMPLES_PER_FRAME)()
        if self._library.ot715_vox_decoder_frame(self._state, native, pcm):
            raise ValueError('OT715 GSM-HR decoder rejected frame parameters')
        self.decoded_frames += 1
        return VoxPCM(_pcm16le(pcm))

    def close(self):
        state = self._state
        if state is not None:
            self._state = None
            self._library.ot715_vox_decoder_destroy(state)

    def __enter__(self):
        if self._state is None:
            raise ValueError('OT715 GSM-HR decoder is closed')
        return self

    def __exit__(self, *unused):
        self.close()

    def __del__(self):
        self.close()

    def __getstate__(self):
        raise TypeError('OT715 live decoder is not saved; retain accepted encoded frames')


def _decode_parameters(parameters, *, full_precision=True):
    count = len(parameters)
    if (type(full_precision) is not bool or not 1 <= count <= MAX_FRAMES
            or any(len(frame) != 22 or any(type(value) is not int or not 0 <= value <= 32767
                                          for value in frame) for frame in parameters)):
        raise ValueError('OT715 GSM-HR parameter extent differs')
    flat = (ctypes.c_int16 * (22 * count))(*(value for frame in parameters for value in frame))
    pcm = (ctypes.c_int16 * (SAMPLES_PER_FRAME * count))()
    result = _load_library().ot715_vox_decode_parameters(flat, count, pcm, int(full_precision))
    if result == -2:
        raise MemoryError('OT715 GSM-HR decoder allocation failed')
    if result:
        raise ValueError('OT715 GSM-HR decoder rejected frame parameters')
    return _pcm16le(pcm)


def decode(encoded_frames, frame_flags) -> VoxPCM:
    """Deterministically replay an accepted frame prefix from decoder reset.

    No host handle or opaque native state is retained. Callers may replay their
    guest-owned accepted history after load and append only the newest PCM.
    """
    frames, flags = tuple(encoded_frames), tuple(frame_flags)
    if not 1 <= len(frames) <= MAX_FRAMES or len(frames) != len(flags):
        raise ValueError('OT715 VOX frame/flag extent differs')
    parameters = tuple(unpack_frame(frame, flag) for frame, flag in zip(frames, flags))
    return VoxPCM(_decode_parameters(parameters))
