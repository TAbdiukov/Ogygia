"""Passive diagnostics must distinguish native file offsets and caller returns."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def tool(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root/'scripts'))
    spec = importlib.util.spec_from_file_location('preview_probe_tool', root/'scripts/trace_ot715_ringtone_preview.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Phone:
    """Read-only observer fixture; no guest write or execution API is supplied."""
    def __init__(self):
        self.ram = bytearray(0x200000)
        self.rom = bytearray(0x600000)
        self.registers = [0]*16
        self.cpu = SimpleNamespace(cpsr=0x33, reg=lambda i: self.registers[i])
        self.firmware = SimpleNamespace(data=self.rom)
        self.time, self.hooks, self.deleted = 17, [], []
        self.host_audio = SimpleNamespace(snapshot=lambda: {'frames_written': 0})
        self.dsp_mailbox = SimpleNamespace(snapshot=lambda: {'sound_due': None})
        self.reads = []
        self.put(0x03C458E4, bytes([6]))
        self.put(0x0307EC1C, b'\1')
        self.word(0x030E2244, 0x03C45844)
        self.word(0x03C4584C, 0x03007F30)
        self.word(0x03007F38, 0x0300AD28)
        self.word(0x030989AC, 0x03080000)
        self.word(0x030989A8, 0x03080200)
        self.put(0x030989EE, b'\x01')
        self.put(0x030989E4, b'\x04')
        self.word(0x03098888+24*4+0x14, 0x03080200)
        self.word(0x03098888+24*4+0x0c, 0x03080000)

    def put(self, address, value):
        data, offset = (self.ram, address-0x03000000) if address < 0x03200000 else (self.rom, address-0x03A00000)
        data[offset:offset+len(value)] = value

    def word(self, address, value):
        self.put(address, value.to_bytes(4, 'little'))

    def read(self, address, length):
        self.reads.append((address, length))
        if address == 0x25D4:
            return (0x03000080).to_bytes(4, 'little')
        if 0x03000000 <= address <= 0x03200000-length:
            return bytes(self.ram[address-0x03000000:address-0x03000000+length])
        if 0x03A00000 <= address <= 0x04000000-length:
            return bytes(self.rom[address-0x03A00000:address-0x03A00000+length])
        raise AssertionError(f'Diagnostic read escaped memory: {address:#x}')

    def u32(self, address):
        return int.from_bytes(self.read(address, 4), 'little')

    def context(self):
        return dict(pc=self.registers[15], state='Thumb', mode=19, emulated_time=self.time)

    def _code_hook(self, callback, pc):
        self.hooks.append((pc, callback))
        return len(self.hooks)

    @property
    def uc(self):
        return SimpleNamespace(hook_del=self.deleted.append)

    def invoke(self, pc):
        for address, callback in list(self.hooks):
            if address == pc:
                callback(self.uc, address, 2, None)


def identity(phone):
    return bytes(phone.ram), bytes(phone.rom), tuple(phone.registers), phone.cpu.cpsr, phone.time


def test_entity_descriptor_control_and_object_remain_distinct(tool):
    phone = Phone()
    before = identity(phone)
    result = tool.sound_state(phone)
    assert result['entity'] == 0x03C45844
    assert result['control'] == 0x03007F30
    assert result['component'] == 0x0300AD28
    assert identity(phone) == before


def test_unknown_entity_handle_is_reported_without_following_a_pointer(tool):
    phone = Phone()
    phone.put(0x0307EC1C, b'\xff')
    result = tool.sound_state(phone)
    assert result['entity'] is result['control'] is result['component'] is None


def test_preview_identity_survives_bounded_event_log_without_mutating_phone(tool):
    phone = Phone()
    probe = tool.PreviewProbe(phone)
    probe.events[:] = [None] * 10000
    phone.registers[1] = 0x90A3A326
    before = identity(phone)
    phone.invoke(0x03DC8C8E)
    assert probe.last_preview_start == dict(count=1, source=0x90A3A326, time=17)
    phone.registers[1] = 0x90A3A327
    phone.time = 18
    phone.invoke(0x03DC8C8E)
    assert probe.last_preview_start == dict(count=2, source=0x90A3A327, time=18)
    assert before[:2] == identity(phone)[:2]
    probe.close()


@pytest.mark.parametrize('kind', [0, 1])
def test_section_parser_offsets_are_not_treated_as_ram_payloads(tool, kind):
    phone = Phone()
    probe = tool.PreviewProbe(phone)
    pointer = 0x03001000 if kind == 0 else 32
    phone.word(0x0307EBBC, pointer)
    phone.word(0x0307EBC8, 4)
    phone.put(0x0307EBE0, bytes([kind]))
    phone.put(0x03001000, b'\x00\x01\x02\x03')
    before = identity(phone)
    phone.invoke(0x03C041A4)
    event = probe.events[-1]
    assert event['section_bytes'] == 4 and event['status'] == 0
    if kind == 1:
        assert event['section_offset'] == 32 and event['section_sha256'] is None
        assert (32, 4) not in phone.reads
    else:
        assert event['section_address'] == pointer
        assert event['section_sha256'] == tool.digest(b'\x00\x01\x02\x03')
    assert identity(phone) == before
    probe.close()
    assert len(phone.deleted) == len(phone.hooks)


def test_file_completion_requires_same_native_caller_stack_and_task(tool):
    phone = Phone()
    probe = tool.PreviewProbe(phone)
    phone.registers[0:4] = [7, 0x03001000, 4, 0x03002000]
    phone.registers[13:15] = [0x03003000, 0x03C03FAD]
    phone.invoke(0x03C1510A)
    assert len(probe.pending_reads) == 1
    phone.registers[0] = 0
    phone.registers[13] += 4
    phone.invoke(0x03C03FAC)
    assert len(probe.pending_reads) == 1
    phone.registers[13] -= 4
    phone.word(0x03002000, 4)
    phone.put(0x03001000, b'\x2eSEQ')
    before = identity(phone)
    phone.invoke(0x03C03FAC)
    completed = next(event for event in probe.events if event['name'] == 'file_read_completed')
    assert completed['actual_bytes'] == 4 and completed['bytes_hex'] == '2e534551'
    assert completed['status'] == 0 and not probe.pending_reads
    assert identity(phone) == before


def test_native_sounds_indices_are_linked_to_catalogue_rows(tool):
    phone = Phone()
    header = 0x03080200
    phone.word(header+0x1c, 0x03D5B4C9)
    phone.put(header+0x2c, (27).to_bytes(2, 'little'))
    phone.put(header+0x36, (46).to_bytes(2, 'little'))
    catalogue = dict(resources=[dict(filename=str(i), encoded_source_id=0x90A3A302+i,
                                    address=0x03AF0000+i, bytes=42) for i in range(46)])
    result = tool.selected_ringtone(phone, catalogue)
    assert result['index'] == 27 and result['encoded_source_id'] == 0x90A3A31D
    phone.put(header+0x36, (47).to_bytes(2, 'little'))
    with pytest.raises(RuntimeError, match='count differs'):
        tool.selected_ringtone(phone, catalogue)


def test_sounds_selection_uses_retained_user_view_during_other_controller_dispatch(tool):
    phone = Phone()
    header = 0x03080200
    phone.word(header+0x1c, 0x03D5B4C9)
    phone.put(header+0x2c, (27).to_bytes(2, 'little'))
    phone.put(header+0x36, (46).to_bytes(2, 'little'))
    catalogue = dict(resources=[dict(filename=str(i), encoded_source_id=0x90A3A302+i,
                                    address=0x03AF0000+i, bytes=42) for i in range(46)])
    phone.word(0x030989A8, 0x03090000)
    phone.word(0x030989AC, 0x03090200)
    before = identity(phone)
    result = tool.selected_ringtone(phone, catalogue)
    assert result['index'] == 27 and result['header'] == header
    assert result['context'] == 0x03080000 and result['controller'] == 4
    assert result['view_stack'] == [4]
    assert identity(phone) == before


@pytest.mark.parametrize('depth,controller,message', [
    (0, 4, 'stack depth'), (11, 4, 'stack depth'), (1, 10, 'controller')])
def test_sounds_selection_rejects_missing_or_invalid_user_view(tool, depth, controller, message):
    phone = Phone()
    phone.put(0x030989EE, bytes([depth]))
    phone.put(0x030989E4, bytes([controller]))
    before = identity(phone)
    with pytest.raises(RuntimeError, match=message):
        tool.sounds_view(phone)
    assert identity(phone) == before


@pytest.mark.parametrize('pc,mode,column,flags', [
    (0x03C04DF2, 11, 7, 0x8a), (0x03C03C2E, 11, 7, 0),
    (0x03C045C2, 11, 0, 0), (0x03C02ED4, 11, 7, 0x8a),
    (0x03C02EF2, 11, 7, 0x8a), (0x03C02F6C, 11, 8, 0x8a),
    (0x03C02F72, 11, 10, 0)])
def test_mode_refresh_diagnostics_capture_native_row_and_packet_without_changing_guest(tool, pc, mode, column, flags):
    phone = Phone()
    phone.registers[0:2] = [mode, column]
    phone.registers[4:6] = [mode, column]
    if pc in (0x03C02F6C, 0x03C02F72):
        phone.registers[3] = column
    phone.registers[13:16] = [0x03003000, 0x03C04DF7, pc]
    phone.put(0x0307EB98, bytes([mode]))
    phone.put(0x0307EBA2, b'\x07')
    phone.put(0x0307EBE1, b'\x01')
    phone.put(0x0307EBA5, bytes([flags]))
    packet = bytes.fromhex('10b0000300801300510014000f1900000006030000007a04f0ae000300001400')
    phone.put(0x0300AD28, packet)
    probe = tool.PreviewProbe(phone)
    before = identity(phone)
    phone.invoke(pc)
    event = probe.events[-1]
    expected_mode = None if pc in (0x03C02F6C, 0x03C02F72) else mode
    assert event['mode_refresh'] == dict(mode=expected_mode, column=column,
        saved_mode=mode, saved_level=7, cached_format=1, parameter_flags=flags,
        component_packet_hex=packet.hex())
    assert event['registers'][14] == 0x03C04DF7
    assert event['stack_hex'] == bytes(64).hex()
    assert identity(phone) == before


def test_no_probe_control_installs_no_extra_hooks_or_mutates_guest(tool):
    phone = Phone()
    before = identity(phone)
    probe = tool.PreviewProbe(phone, enabled=False)
    assert not phone.hooks and not probe.counts
    probe.snapshot()
    assert identity(phone) == before


def test_changed_probe_code_stops_observation_without_changing_guest(tool):
    phone = Phone()
    probe = tool.PreviewProbe(phone)
    phone.put(0x03C0592E, b'\xff')
    before = identity(phone)
    with pytest.raises(RuntimeError, match='code/state'):
        phone.invoke(0x03C0592E)
    assert identity(phone) == before


@pytest.mark.parametrize('opened', [False, True])
def test_resumed_capture_reports_the_actual_open_writer_path(tool, opened, tmp_path):
    old = tmp_path / 'loader'
    audio = SimpleNamespace(_writer=object() if opened else None,
                            output=old, wav_path=old / 'audio.wav')
    output = tmp_path / 'trial'
    tool.route_capture(audio, output)
    assert audio.output == (old if opened else output)
    assert audio.wav_path == (old if opened else output) / 'audio.wav'
