"""LCD archive ownership/compatibility fixtures; no boot or pixel claims."""
from copy import deepcopy
import json
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.lcd import DATA_BASE, SELECTOR_BASE, VIRTUAL_PROBE_ID
from ot756.machine import OT756Machine
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401


def at(machine, pc):
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    machine.cpu.branch(pc | 1)


@pytest.fixture
def probed_lcd(firmware, tmp_path):
    """Arrange original probe context explicitly; never represents native boot."""
    machine = OT756Machine(firmware, output=tmp_path/'session', fresh=True, read_only=True)
    machine.board.configuration[0x06008058] = 3
    machine.cpu.set_reg(13, 0x2A14)
    machine.cpu.set_reg(14, 0x03BBAFAD)
    at(machine, 0x03BBAF5E)
    machine.board.write(SELECTOR_BASE, 2, 0)
    at(machine, 0x03BBAF64)
    assert machine.board.read(DATA_BASE, 2) == VIRTUAL_PROBE_ID
    machine.board.lcd.validate_state()
    return machine


def live_state(machine):
    return (export_context(machine.cpu.save(), machine.cpu),
            deepcopy(machine.board.lcd.summary()), machine.flash.snapshot(),
            machine.read(0, 0x1000), tuple(machine.board.lcd.gram_pixels),
            tuple(machine.board.lcd.gram_formats))


def test_lcd_probe_archive_rebinds_cache_and_reset_clears_probe_history(probed_lcd, tmp_path):
    machine = probed_lcd
    before = live_state(machine)
    path = tmp_path/'probed.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert live_state(restored) == before
    assert restored.board.lcd.machine is restored
    assert restored.board.lcd.firmware is restored.firmware
    at(restored, 0x03BBAF64)
    assert restored.board.read(DATA_BASE, 2) == VIRTUAL_PROBE_ID
    assert restored.board.lcd.id_read_count == 2
    assert live_state(machine) == before
    reset = restored.reset()
    assert reset.board.lcd.id_read_count == 0
    assert reset.board.lcd.selected is None and not reset.board.lcd.transactions
    assert reset.cpu.reg(15) == 0 and not reset.flash.path.exists()


def test_partial_nonuniform_gram_roundtrip_preserves_pixels_and_continuation(probed_lcd, tmp_path):
    """Controlled endpoint traffic tests state, not native blit or boot."""
    machine = probed_lcd
    at(machine, 0x03BBB4B8)
    for index,value in ((5,0x1230),(0x16,0x0201),(0x17,0x0403),(0x21,0x0301)):
        machine.board.write(SELECTOR_BASE,2,index)
        machine.board.write(DATA_BASE,2,value)
    machine.board.write(SELECTOR_BASE,2,0x22)
    machine.board.write(DATA_BASE,4,0x07E0F800)
    machine.board.write(DATA_BASE+4,4,0xFFFF001F)
    machine.board.lcd.validate_state()
    expected = tuple(machine.board.lcd.gram_pixels)
    assert expected[3*128+1:3*128+3] == (0xF800,0x07E0)
    assert expected[4*128+1:4*128+3] == (0x001F,0xFFFF)
    path = tmp_path/'partial-gram.ppst'
    save_state(machine,path)
    restored = load_state(machine,path)
    assert tuple(restored.board.lcd.gram_pixels) == expected
    assert restored.board.lcd.gram_formats == machine.board.lcd.gram_formats
    assert restored.board.lcd.gram_cursor == (1,3)
    assert restored.board.lcd.projection()['available'] is False
    for session in (machine,restored):
        session.board.write(DATA_BASE,2,0x1234)
    assert restored.board.lcd.gram_pixels == machine.board.lcd.gram_pixels
    assert restored.board.lcd.gram_cursor == machine.board.lcd.gram_cursor
    assert restored.board.lcd.summary() == machine.board.lcd.summary()


def test_pending_18bit_wire_pair_restores_and_completes_without_losing_precision(probed_lcd,tmp_path):
    """Controlled endpoint transaction; no native task/boot continuation claim."""
    machine = probed_lcd
    machine.remap()
    machine.memory.write_code(0x13B8C,machine.firmware.data[0xFD30E8:0xFD31AC])
    at(machine,0x13BFC)
    machine.board.write(0x06008058,2,0x8003)
    at(machine,0x03BBB4B8)
    for index,value in ((5,0x9230),(0x16,0),(0x17,0),(0x21,0)):
        machine.board.write(SELECTOR_BASE,2,index)
        machine.board.write(DATA_BASE,2,value)
    machine.board.write(SELECTOR_BASE,2,0x22)
    machine.board.write(DATA_BASE,2,0xFC00)
    assert machine.board.lcd.pending_sample == 0x1F8
    assert machine.board.lcd.gram_written_count == 0
    path = tmp_path/'pending-wire.ppst'
    save_state(machine,path)
    restored = load_state(machine,path)
    assert live_state(restored) == live_state(machine)
    for session in (machine,restored):
        session.board.write(DATA_BASE,2,0)
        session.board.lcd.validate_state()
        assert session.board.lcd.pending_sample is None
        assert session.board.lcd.gram_pixels[0] == 0x3F000
        assert session.board.lcd.gram_formats[0] == 18
    assert live_state(restored) == live_state(machine)
    reset = restored.reset()
    assert reset.board.lcd.pending_sample is None and reset.board.lcd.gram_written_count == 0
    assert all(value is None for value in reset.board.lcd.gram_formats)


@pytest.mark.parametrize('corruption', ['owner', 'selector', 'negative-count', 'gram-cell', 'gram-count'])
def test_bad_lcd_archive_rejects_before_live_session_effects(probed_lcd, tmp_path, corruption):
    machine = probed_lcd
    path = tmp_path/'valid.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name:archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    nodes = manifest['graph']['nodes']
    lcd = next(node for node in nodes if node.get('cls') == 'ot756.lcd.LCDController')
    if corruption == 'owner':
        board = next(index for index,node in enumerate(nodes) if node.get('cls') == 'ot756.board.Board')
        lcd['attrs']['machine'] = {'ref':board}
    elif corruption == 'selector':
        lcd['attrs']['selected'] = 0xFFFF
    elif corruption == 'negative-count':
        lcd['attrs']['id_read_count'] = -1
    elif corruption == 'gram-cell':
        nodes[lcd['attrs']['gram_pixels']['ref']]['items'][0] = 0x10000
    else:
        lcd['attrs']['gram_written_count'] = 1
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path/'bad.ppst'
    with zipfile.ZipFile(bad,'w') as archive:
        for name,data in members.items():
            archive.writestr(name,data)
    before = live_state(machine)
    with pytest.raises(ValueError, match='LCD|GRAM'):
        load_state(machine,bad)
    assert live_state(machine) == before and not machine.flash.path.exists()


def test_old_lcd_policy_rejects_before_construction(probed_lcd, tmp_path, monkeypatch):
    import ot756.lcd as lcd_module
    import ot756.state as state_module
    machine = probed_lcd
    path = tmp_path/'old.ppst'
    save_state(machine,path)
    monkeypatch.setattr(lcd_module,'POLICY',lcd_module.POLICY+'-incompatible')
    def forbidden_construct(_):
        pytest.fail('Foreign LCD policy reached replacement construction')
    monkeypatch.setattr(state_module,'construct',forbidden_construct)
    before = live_state(machine)
    with pytest.raises(ValueError,match='different device'):
        load_state(machine,path)
    assert live_state(machine) == before and not machine.flash.path.exists()
