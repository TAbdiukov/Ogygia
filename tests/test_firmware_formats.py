"""Image protocols do not dictate the guest CPU or its memory map."""
import hashlib
import struct
import pytest
from phoneemu.cpu import CPUModel, UnicornCPU
from phoneemu.firmware import is_bif, load_firmware, parse_bif, parse_raw
from w5200.loader import Firmware


@pytest.mark.parametrize("data", [b"", b"x", b"\x00\xFF", bytes(range(256))])
def test_explicit_raw_preserves_arbitrary_bytes_without_base_word(data):
    image = parse_raw(data, 0x1234)
    assert image.base == 0x1234  # Mapper, not parser, owns page alignment.
    assert image.data == image.file_data == data
    assert image.payload_offset == 0
    assert image.format == "raw"
    assert image.sha256 == hashlib.sha256(data).hexdigest()


def test_bif_header_is_little_endian_even_for_a_big_endian_guest():
    machine_cpu = UnicornCPU(CPUModel(endianness="big"), arm7_unaligned=False,
                            native_hooks="python")
    before = machine_cpu.snapshot()
    payload = (0xE3A0102A).to_bytes(4, "big")
    image = parse_bif(struct.pack("<II", 0x2000, 0x2004) + payload)
    assert image.base == 0x2000 and image.data == payload
    assert image.word(0) == 0x2000
    assert image.word(8, "big") == 0xE3A0102A
    assert machine_cpu.snapshot() == before
    machine_cpu.uc.mem_map(image.base, 0x1000)
    machine_cpu.uc.mem_write(image.base, image.data)
    machine_cpu.branch(image.base)
    machine_cpu.run(1)
    assert machine_cpu.reg(1) == 42


def test_bif_override_relocates_payload_but_preserves_file_header_and_offsets():
    blob = struct.pack("<II", 0x1000, 0x1004) + b"CODE"
    image = parse_bif(blob, base_override=0x9000)
    assert image.base == 0x9000 and image.word(0) == 0x1000
    assert image.file_address(8) == 0x9000
    assert image.file_address(11) == 0x9003
    for invalid in (-1, 0, 7, 12):
        with pytest.raises(ValueError, match="mapped payload"):
            image.file_address(invalid)


@pytest.mark.parametrize("data", [b"", bytes(7), struct.pack("<II", 0x1000, 0x1005) + b"1234",
    struct.pack("<II", 0x2000, 0x1000), struct.pack(">II", 0x1000, 0x1004) + b"1234"])
def test_bif_rejects_short_reversed_mismatched_and_wrong_endian_headers(data):
    assert not is_bif(data)
    with pytest.raises(ValueError, match="BIF start/end header"):
        parse_bif(data)


@pytest.mark.parametrize("base", [-1, 0x100000000, True, 0.0])
def test_raw_rejects_invalid_guest_bases(base):
    with pytest.raises(ValueError, match="32-bit"):
        parse_raw(b"x", base)


def test_address_extent_is_checked_after_bif_relocation_and_for_raw():
    assert parse_raw(b"x", 0xFFFFFFFF).base == 0xFFFFFFFF
    with pytest.raises(ValueError, match="exceeds"):
        parse_raw(b"xx", 0xFFFFFFFF)
    with pytest.raises(ValueError, match="exceeds"):
        parse_bif(struct.pack("<II", 0x1000, 0x1002) + b"xx", 0xFFFFFFFF)


def test_raw_loading_requires_explicit_base_but_legacy_loader_retains_inference(tmp_path):
    path = tmp_path / "not-a-bif.bif"
    blob = struct.pack("<I", 0x8000) + b"legacy image"
    path.write_bytes(blob)
    with pytest.raises(ValueError, match="explicit image base"):
        load_firmware(path)
    generic = load_firmware(path, format="raw", base=0xA000)
    legacy = Firmware(path, format="raw")
    assert generic.base == 0xA000 and generic.data == blob
    assert legacy.base == 0x8000 and legacy.data == blob


def test_explicit_raw_does_not_strip_a_valid_bif_header(tmp_path):
    path = tmp_path / "opaque.extension"
    blob = struct.pack("<II", 0x4000, 0x4003) + b"abc"
    path.write_bytes(blob)
    raw = load_firmware(path, format="raw", base=0x9000)
    auto = load_firmware(path)
    assert raw.data == blob and raw.payload_offset == 0
    assert auto.data == b"abc" and auto.payload_offset == 8
    assert auto.path == raw.path == path


def test_legacy_alignment_requirement_does_not_leak_into_image_parsing(tmp_path):
    path = tmp_path / "unaligned.raw"
    path.write_bytes(b"abcd")
    assert load_firmware(path, "raw", 0x1234).base == 0x1234
    with pytest.raises(ValueError, match="page aligned"):
        Firmware(path, 0x1234, "raw")
