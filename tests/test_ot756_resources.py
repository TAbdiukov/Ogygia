"""Synthetic resource ABI checks; original-image checks require OT756_FIRMWARE."""
from __future__ import annotations

import os
from pathlib import Path
import struct

import pytest

from ot756.resources import (
    NativeResourceDescriptor, ResourceError, ResourceImage, ResourceMapping,
    inspect_directory, supported_resource_image,
)


def image_with_record(*, kind=0x1000, next_address=0, offsets=None):
    raw = bytearray(0x200)
    struct.pack_into("<IHHH", raw, 0, next_address, 0x15, kind, 2)
    if kind == 0x1003:
        struct.pack_into("<III", raw, 12, *(offsets or (20, 22, 25)))
        raw[24:29] = b"abcde"
    else:
        struct.pack_into("<HHH", raw, 10, *(offsets or (12, 14, 17)))
        raw[16:21] = b"abcde"
    return ResourceImage(bytes(raw), (ResourceMapping(0, 0x1000, len(raw), "synthetic"),))


@pytest.mark.parametrize("kind,width,pointer", [(0x1000, 2, 0x1010), (0x1003, 4, 0x1018)])
def test_inline_and_wide_layouts(kind, width, pointer):
    image = image_with_record(kind=kind)
    inventory = inspect_directory(image, anchor=0x1000)
    assert inventory.termination == "null"
    layout = inventory.layout(0x15)
    assert layout.offset_width == width
    assert [field.length for field in layout.fields] == [2, 3]
    assert layout.fields[0].address == pointer
    assert image.read(pointer, 5) == b"abcde"


@pytest.mark.parametrize("first_kind", [0x1001, 0x1002])
def test_split_metadata_resolves_both_native_orders(first_kind):
    raw = bytearray(0x100)
    kinds = (first_kind, 0x1001 if first_kind == 0x1002 else 0x1002)
    for offset, kind, next_address in [(0, kinds[0], 0x1040), (0x40, kinds[1], 0)]:
        struct.pack_into("<IHH", raw, offset, next_address, 0x22, kind)
        if kind == 0x1001:
            raw[offset + 8:offset + 13] = b"abcde"
        else:
            struct.pack_into("<HHHH", raw, offset + 8, 2, 4, 6, 9)
    image = ResourceImage(bytes(raw), (ResourceMapping(0, 0x1000, len(raw), "synthetic"),))
    layout = inspect_directory(image, anchor=0x1000).layout(0x22)
    assert [field.length for field in layout.fields] == [2, 3]
    assert b"".join(image.read(field.address, field.length) for field in layout.fields) == b"abcde"


@pytest.mark.parametrize("next_address,termination", [
    (0xFFFFFFFF, "erased_link"), (0x1000, "cycle"),
    (0x1200, "unbacked_link"), (0x1001, "unaligned_link"),
])
def test_bad_links_preserve_observed_records(next_address, termination):
    inventory = inspect_directory(image_with_record(next_address=next_address), anchor=0x1000)
    assert inventory.termination == termination
    assert inventory.terminal_address == next_address
    assert len(inventory.records) == 1
    assert inventory.diagnostic


def test_record_limit_is_not_success():
    inventory = inspect_directory(image_with_record(next_address=0x1040), anchor=0x1000, max_records=1)
    assert inventory.termination == "record_limit"
    with pytest.raises(ResourceError, match="positive"):
        inspect_directory(inventory.image, max_records=0)


@pytest.mark.parametrize("offsets,reason", [
    ((12, 14, 13), "descending"), ((0, 14, 17), "metadata"),
    ((12, 14, 0x300), "unbacked"),
])
def test_layout_rejects_invalid_field_extents(offsets, reason):
    inventory = inspect_directory(image_with_record(offsets=offsets), anchor=0x1000)
    with pytest.raises(ResourceError, match=reason):
        inventory.layout(0x15)


def test_unknown_kind_and_missing_split_have_diagnostics():
    inventory = inspect_directory(image_with_record(kind=0x1004), anchor=0x1000)
    with pytest.raises(ResourceError, match="unsupported resource kind"):
        inventory.layout(0x15)
    inventory = inspect_directory(image_with_record(kind=0x1001), anchor=0x1000)
    with pytest.raises(ResourceError, match="missing or duplicate"):
        inventory.layout(0x15)


def test_inline_payload_may_not_overlap_the_following_record():
    inventory = inspect_directory(image_with_record(next_address=0x1014), anchor=0x1000)
    with pytest.raises(ResourceError, match="payload overlaps"):
        inventory.layout(0x15)


@pytest.mark.parametrize("tag", [0, 256, -1])
def test_invalid_tag_rejected(tag):
    inventory = inspect_directory(image_with_record(), anchor=0x1000)
    with pytest.raises(ResourceError, match="tag must"):
        inventory.layout(tag)


def test_absent_tag_is_not_manufactured():
    inventory = inspect_directory(image_with_record(), anchor=0x1000)
    with pytest.raises(ResourceError, match="absent"):
        inventory.layout(0x16)


def test_separate_data_mappings_do_not_create_global_alias():
    image = ResourceImage(b"a" * 16 + b"b" * 16, (
        ResourceMapping(0, 0x1000, 16, "first"),
        ResourceMapping(16, 0x9000, 16, "second"),
    ))
    assert image.read(0x9000, 16) == b"b" * 16
    assert image.raw_offset(0x100F) == 15
    with pytest.raises(ResourceError):
        image.read(0x2000, 1)
    with pytest.raises(ResourceError):
        image.read(0x100F, 2)


@pytest.mark.parametrize("mapping", [
    ResourceMapping(-1, 0, 2, "negative"), ResourceMapping(0, 0, 33, "outside"),
    ResourceMapping(0, 0, 0, "empty"), ResourceMapping(0, 0xFFFFFFFF, 2, "overflow"),
])
def test_invalid_backing_ranges(mapping):
    with pytest.raises(ResourceError, match="invalid backing"):
        ResourceImage(bytes(32), (mapping,))


def test_ambiguous_address_mapping_rejected():
    with pytest.raises(ResourceError, match="ambiguous"):
        ResourceImage(bytes(32), (ResourceMapping(0, 0x1000, 16, "a"), ResourceMapping(16, 0x100F, 16, "b")))


def test_native_descriptor_uses_twenty_byte_stride_and_owns_no_references():
    raw = bytearray(20)
    struct.pack_into("<H2xIII", raw, 0, 0x90, 0x0381C68C, 0x0381C694, 47)
    raw[16:18] = b"\x02\x01"
    before = bytes(raw)
    descriptor = NativeResourceDescriptor.decode(49, raw)
    assert descriptor.tag == 0x90
    assert descriptor.data_base == 0x0381C68C
    assert descriptor.index_table == 0x0381C694
    assert descriptor.reference_count == 2
    assert descriptor.wide_offsets
    assert bytes(raw) == before


@pytest.mark.parametrize("index,size,flag", [(50, 20, 0), (-1, 20, 0), (0, 16, 0), (0, 20, 2)])
def test_invalid_native_descriptor(index, size, flag):
    raw = bytearray(size)
    if size > 17:
        raw[17] = flag
    with pytest.raises(ResourceError):
        NativeResourceDescriptor.decode(index, raw)


def test_wrong_image_cannot_select_known_resource_mapping():
    with pytest.raises(ResourceError, match="unsupported OT-756 image identity"):
        supported_resource_image(b"not firmware")


@pytest.fixture
def resource_inspector(monkeypatch):
    import importlib.util
    from ot756.resources import RESOURCE_ANCHOR

    script = Path(__file__).resolve().parents[1] / "scripts" / "inspect_ot756_resources.py"
    specification = importlib.util.spec_from_file_location("ot756_resource_inspector_test", script)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    # Exercise the real CLI/output path with hand-authored bytes. Image identity
    # remains guarded in production and is covered separately above.
    monkeypatch.setattr(module, "supported_resource_image", lambda raw: ResourceImage(
        raw, (ResourceMapping(0, RESOURCE_ANCHOR, len(raw), "synthetic"),)))
    return module


@pytest.mark.parametrize("alias", ["same_path", "normalized_path", "hardlink", "symlink", "directory_symlink"])
def test_resource_inspector_rejects_output_alias_before_creating_directories(resource_inspector, tmp_path, monkeypatch, capsys, alias):
    firmware = tmp_path / "input.bin"
    original = image_with_record().raw
    firmware.write_bytes(original)
    if alias == "same_path":
        output = firmware
    elif alias == "normalized_path":
        output = tmp_path / "uncreated" / ".." / firmware.name
    elif alias == "hardlink":
        output = tmp_path / "report.json"
        output.hardlink_to(firmware)
    elif alias == "symlink":
        output = tmp_path / "report.json"
        try:
            output.symlink_to(firmware)
        except OSError as exc:
            pytest.skip(f"host cannot create file symlinks: {exc}")
    else:
        directory = tmp_path / "input-directory-link"
        try:
            directory.symlink_to(tmp_path, target_is_directory=True)
        except OSError as exc:
            pytest.skip(f"host cannot create directory symlinks: {exc}")
        output = directory / firmware.name
    directory_creations = []
    original_mkdir = Path.mkdir

    def record_mkdir(path, *args, **kwargs):
        directory_creations.append(path)
        return original_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", record_mkdir)
    assert resource_inspector.main([str(firmware), "--output", str(output)]) == 1
    assert "output aliases the firmware input" in capsys.readouterr().err
    assert directory_creations == []
    assert firmware.read_bytes() == original
    assert not (tmp_path / "uncreated").exists()


def test_resource_inspector_writes_separate_metadata_without_changing_firmware(resource_inspector, tmp_path):
    import json

    firmware = tmp_path / "input.bin"
    original = image_with_record().raw
    firmware.write_bytes(original)
    output = tmp_path / "new-output" / "report.json"
    assert resource_inspector.main([str(firmware), "--output", str(output)]) == 0
    assert firmware.read_bytes() == original
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["record_count"] == 1
    assert result["termination"] == "null"
    assert [field["length"] for field in result["layouts"][0]["fields"]] == [2, 3]
    assert "abcde" not in output.read_text(encoding="utf-8")


def test_resource_inspector_standalone_source_import_from_another_directory(tmp_path):
    import subprocess
    import sys

    script = Path(__file__).resolve().parents[1] / "scripts" / "inspect_ot756_resources.py"
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    # -S excludes editable-install/site-package path hooks, proving that the
    # source script finds its adjacent src tree independently of installation.
    completed = subprocess.run([sys.executable, "-S", str(script), "--help"], cwd=tmp_path,
                               env=environment, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
    assert "--output" in completed.stdout


@pytest.fixture
def external_image():
    configured = os.environ.get("OT756_FIRMWARE")
    if configured is None:
        pytest.skip("OT756_FIRMWARE is unset; external OT-756 resource coverage not run")
    path = Path(configured)
    assert path.is_file(), f"OT756_FIRMWARE is not an existing file: {path}"
    return supported_resource_image(path.read_bytes())


def test_external_directory_and_all_native_kind_layouts(external_image):
    inventory = inspect_directory(external_image)
    assert inventory.termination == "null"
    assert len(inventory.records) == 92
    assert len({record.tag for record in inventory.records}) == 86
    kinds = [record.kind for record in inventory.records]
    assert {kind: kinds.count(kind) for kind in set(kinds)} == {0x1000: 64, 0x1001: 6, 0x1002: 6, 0x1003: 16}
    assert inventory.records[77].address == 0x02FFC034
    assert inventory.records[77].raw_offset == 0x7FC034
    layouts = [inventory.layout(tag) for tag in sorted({record.tag for record in inventory.records} - {0x7B})]
    assert len(layouts) == 85
    assert sum(len(layout.fields) for layout in layouts) == 2002
    with pytest.raises(ResourceError, match="descending"):
        inventory.layout(0x7B)


def test_external_startup_and_lcd_profile_extents(external_image):
    inventory = inspect_directory(external_image)
    startup = inventory.layout(0x15)
    expected = {1: (0x7FDCB0, b"\x19"), 2: (0x7FDCB1, b"\x87"), 8: (0x7FDCB9, b"\x17")}
    for index, (raw_offset, value) in expected.items():
        field = startup.fields[index]
        assert field.raw_offset == raw_offset
        assert field.length == 1
        assert external_image.read(field.address, field.length) == value
    other_factory_field = inventory.layout(0x1A).fields[0]
    assert (other_factory_field.address, other_factory_field.raw_offset, other_factory_field.length) == (0x02FFCD18, 0x7FCD18, 156)
    panel = inventory.layout(0x1B).fields[0]
    assert (panel.address, panel.raw_offset, panel.length) == (0x02FFDD80, 0x7FDD80, 132)
    raw = external_image.raw
    assert struct.unpack_from("<I", raw, 0xB87128)[0] == 0x03BBBC4C
    assert struct.unpack_from("<H", raw, 0xB8712C)[0] == 0x1B00
    assert struct.unpack_from("<I", raw, 0xBBBC4C + 44)[0] == 0x03BBAF91
    assert struct.unpack_from("<HH", raw, 0xBBBC4C + 128) == (128, 160)
    ports = struct.unpack_from("<I", raw, 0xBBBC4C + 124)[0]
    assert ports == 0x03BBBC44
    assert struct.unpack_from("<II", raw, 0xBBBC44) == (0x02400000, 0x02480000)


def test_external_startup_contact_and_original_halfword_accesses(external_image):
    raw = external_image.raw
    table = raw[0xB86F92:0xB86FAB]
    positions = [index for index, key in enumerate(table) if key == 0x17]
    assert positions == [22]
    sense_index, drive_index = divmod(positions[0], 5)
    assert (sense_index, drive_index) == (4, 2)
    assert raw[0xB86F88 + drive_index] == 0x1B
    # These are original Thumb STRH/LDRH instructions, not decompiler widths.
    assert raw[0xB483D2:0xB483D4] == bytes.fromhex("a980")
    assert raw[0xB483DA:0xB483DC] == bytes.fromhex("2888")
    assert raw[0xB47DE0:0xB47DE2] == bytes.fromhex("b080")
    assert raw[0xB47DE8:0xB47DEA] == bytes.fromhex("3088")
    assert raw[0xBBAF5E:0xBBAF60] == bytes.fromhex("1180")
    assert raw[0xBBAF64:0xBBAF66] == bytes.fromhex("0988")
    inhibit = inspect_directory(external_image).layout(0x17).fields[2]
    assert (inhibit.raw_offset, inhibit.length) == (0xADFF40, 2)
    assert external_image.read(inhibit.address, 2) == bytes(2)


@pytest.fixture
def native_resource_fixture(external_image):
    """Manual-entry ABI fixture, not a boot or initialized native RTOS.

    Only four original mutex wrapper boundaries return success in this isolated
    fixture. Directory traversal, descriptor choice, refcounts and getters run
    original instructions. The production board installs no such substitutions.
    """
    from phoneemu.cpu import ResetState, UnicornCPU
    from unicorn import UC_HOOK_CODE, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC

    cpu = UnicornCPU(reset_state=ResetState(cpsr=0xD3), native_hooks="python")
    for mapping in external_image.mappings:
        cpu.uc.mem_map(mapping.address_start, mapping.size)
        cpu.uc.mem_write(mapping.address_start, external_image.raw[mapping.raw_start:mapping.raw_start + mapping.size])
        permissions = UC_PROT_READ | (UC_PROT_EXEC if mapping.raw_start == 0x800000 else 0)
        cpu.uc.mem_protect(mapping.address_start, mapping.size, permissions)
    cpu.uc.mem_map(0x03163000, 0x2000, UC_PROT_READ | UC_PROT_WRITE)
    cpu.uc.mem_map(0x00100000, 0x1000)
    cpu.uc.mem_write(0x03163590, b"\x01")
    returned = []

    def mutex(uc, address, size, data):
        cpu.return_call(0)

    for entry in (0x03FD12B0, 0x03FD12C0, 0x03B7BF28, 0x03B7BF04):
        cpu.uc.hook_add(UC_HOOK_CODE, mutex, begin=entry, end=entry)

    def sentinel(uc, address, size, data):
        returned.append(True)
        uc.emu_stop()

    cpu.uc.hook_add(UC_HOOK_CODE, sentinel, begin=0x00100000, end=0x00100000)

    def call(entry, *arguments):
        returned.clear()
        cpu.set_reg(13, 0x00100FF0)
        cpu.set_reg(14, 0x00100001)
        for index, value in enumerate(arguments):
            cpu.set_reg(index, value)
        cpu.branch(entry | 1)
        cpu.run(10000)
        assert returned == [True], f"ABI call did not return; pc={cpu.reg(15):#x}"
        assert cpu.reg(13) == 0x00100FF0
        return cpu.reg(0)

    return cpu, call


@pytest.mark.parametrize("tag,field_index", [(0x15, 8), (0x12, 1), (0x23, 1), (0x90, 46)])
def test_external_original_resource_open_getter_length_and_close(native_resource_fixture, external_image, tag, field_index):
    cpu, call = native_resource_fixture
    metadata = inspect_directory(external_image).layout(tag)
    expected = metadata.fields[field_index]
    assert call(0x03FD6600, tag, 0x00100080) == 0
    handle = struct.unpack("<H", bytes(cpu.uc.mem_read(0x00100080, 2)))[0]
    assert 0 <= handle < 50
    descriptor_address = 0x031635A0 + 20 * handle
    descriptor = NativeResourceDescriptor.decode(handle, bytes(cpu.uc.mem_read(descriptor_address, 20)))
    assert descriptor.tag == tag
    assert descriptor.data_base == metadata.data_record.address + 4
    assert descriptor.reference_count == 1
    assert descriptor.wide_offsets == (metadata.offset_width == 4)
    assert call(0x03FD6600, tag, 0x00100080) == 0
    assert cpu.uc.mem_read(descriptor_address + 16, 1) == b"\x02"
    assert call(0x03FD67B4, handle, (tag << 8) | field_index, 0x00100084) == 0
    assert struct.unpack("<I", bytes(cpu.uc.mem_read(0x00100084, 4)))[0] == expected.address
    assert call(0x03B7775C, handle, field_index, 0x00100088) == 0
    assert struct.unpack("<I", bytes(cpu.uc.mem_read(0x00100088, 4)))[0] == expected.length
    assert call(0x03FD67B4, handle, len(metadata.fields), 0x00100084) != 0
    assert call(0x03B77520, handle) == 0
    assert cpu.uc.mem_read(descriptor_address + 16, 1) == b"\x01"
    assert call(0x03B77520, handle) == 0
    assert cpu.uc.mem_read(descriptor_address, 2) == b"\x00\x00"
    assert cpu.uc.mem_read(descriptor_address + 4, 8) == bytes(8)
    assert call(0x03FD67B4, handle, field_index, 0x00100084) != 0
